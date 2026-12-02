"""자체 방문 통계 — 수집(공개)과 조회(관리자). 저장·집계는 services/visit_store.py.

수집은 어떤 실패에도 사이트 이용에 영향을 주지 않도록 항상 204 를 돌려준다(저장 실패는 경고 로그).
VISIT_TRACKING_ENABLED=false 이면 저장하지 않는다.
"""

import asyncio
import hashlib
import json
import logging
import os
import re
import time
from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from middleware.plan_gate import get_current_user
from services import visit_store
from utils.admin_auth import verify_admin

_logger = logging.getLogger("aeolab")

router = APIRouter()
admin_router = APIRouter()

_VID_RE = re.compile(r"^[A-Za-z0-9\-]{16,40}$")
_MAX_BODY = 6000
_RATE_PER_MIN = 120
_AUTH_TTL = 600
# IP 는 분당 횟수 제한에만 메모리에서 쓰고 저장하지 않는다(워커 1개 전제)
_rate: dict[str, tuple[int, int]] = {}
_auth_memo: dict[str, tuple[float, str | None]] = {}
# 수집 상태(서버 재시작 이후, 메모리) — '0건'이 방문 없음인지 고장인지 관리자 화면에서 가르기 위한 값
_started_at = int(time.time())
_stats: Counter = Counter()
_last_error: dict = {}


def _note(result: str) -> None:
    _stats[result] += 1


def _enabled() -> bool:
    return os.getenv("VISIT_TRACKING_ENABLED", "true").lower() != "false"


def _excluded_emails() -> set[str]:
    raw = f"{os.getenv('ADMIN_EMAILS', '')},{os.getenv('VISIT_EXCLUDE_EMAILS', '')}"
    return {e.strip().lower() for e in raw.split(",") if e.strip()}


def _rate_limited(ip: str) -> bool:
    minute = int(time.time() // 60)
    if len(_rate) > 5000:
        _rate.clear()
    seen_minute, count = _rate.get(ip, (minute, 0))
    count = count + 1 if seen_minute == minute else 1
    _rate[ip] = (minute, count)
    return count > _RATE_PER_MIN


async def _verified_email(token: str) -> str | None:
    """검증된 로그인이면 이메일(없으면 빈 문자열), 아니면 None. 페이지마다 Supabase 를 부르지 않게 10분 기억."""
    key = hashlib.sha256(token.encode()).hexdigest()
    hit = _auth_memo.get(key)
    if hit and time.time() < hit[0]:
        return hit[1]
    try:
        user = await asyncio.wait_for(get_current_user(f"Bearer {token}"), timeout=5)
    except Exception as e:
        _logger.warning(f"[visits] 로그인 확인 실패(비로그인으로 기록): {type(e).__name__}")
        return None
    if len(_auth_memo) > 2000:
        _auth_memo.clear()
    email = (user.get("email") or "").lower()
    _auth_memo[key] = (time.time() + _AUTH_TTL, email)
    return email


@router.post("", status_code=204)
async def collect_visit(request: Request):
    done = Response(status_code=204)
    try:
        if not _enabled():
            return done
        _note("received")
        ua = request.headers.get("user-agent", "")
        if visit_store.is_bot(ua):
            _note("bot")
            return done
        # 우리 화면에서 보낸 요청만(브라우저는 POST 에 Origin 을 붙인다). 위조는 가능하므로 잡음 제거용이다
        origin_host = (request.headers.get("origin") or "").split("://")[-1].split(":")[0]
        if origin_host not in visit_store.OWN_HOSTS:
            _note("foreign_origin")
            return done
        ip = request.headers.get("x-real-ip") or (request.client.host if request.client else "")
        if _rate_limited(ip):
            _note("rate_limited")
            return done
        if int(request.headers.get("content-length") or 0) > _MAX_BODY:
            _note("invalid")
            return done
        raw = await request.body()
        if len(raw) > _MAX_BODY:
            _note("invalid")
            return done
        try:
            body = json.loads(raw)
        except ValueError:
            body = None
        vid = body.get("vid") if isinstance(body, dict) else None
        if not isinstance(vid, str) or not _VID_RE.match(vid):
            _note("invalid")
            return done
        if body.get("exclude") is True:
            # 관리자 화면을 연 브라우저 — 관리자 이메일로 검증된 로그인에서만 받는다(2026-12-02 보안 점검).
            # 검증이 없으면 누구나 임의의 id 로 제외 목록에 행을 쌓을 수 있다(Origin 은 위조 가능).
            _tok = body.get("token")
            _email = await _verified_email(_tok) if isinstance(_tok, str) and 20 < len(_tok) <= 4096 else None
            if _email and _email in _excluded_emails():
                await asyncio.to_thread(visit_store.exclude_visitor, vid)
                _note("excluded")
            else:
                _note("exclude_rejected")
            return done
        path = visit_store.clean_path(body.get("path"))
        if not path or path == "/admin" or path.startswith("/admin/"):
            _note("invalid")
            return done

        kind = body.get("kind")
        if kind == "action":
            # 행동·머문 시간에는 로그인 토큰을 받지 않는다 — 로그인 여부는 같은 방문의 화면 기록에서 안다
            name = body.get("name")
            if not isinstance(name, str) or name not in visit_store.ACTIONS:
                _note("invalid")
                return done
            detail = visit_store.clean_detail(body.get("detail")) if visit_store.ACTIONS[name][1] else None
            _note(await asyncio.to_thread(visit_store.record_action, vid, name, detail, path))
            return done
        if kind == "time":
            seconds = body.get("seconds")
            if isinstance(seconds, bool) or not isinstance(seconds, int) or seconds < 1:
                _note("invalid")
                return done
            _note(await asyncio.to_thread(visit_store.record_time, vid, path, seconds))
            return done
        if kind is not None:
            _note("invalid")
            return done

        logged_in = False
        token = body.get("token")
        if isinstance(token, str) and 20 < len(token) <= 4096:
            email = await _verified_email(token)
            if email is not None:
                if email and email in _excluded_emails():
                    await asyncio.to_thread(visit_store.exclude_visitor, vid)
                    _note("excluded")
                    return done
                logged_in = True

        country = (request.headers.get("cf-ipcountry") or "").upper()
        _note(await asyncio.to_thread(visit_store.record, {
            "visitor_id": vid,
            "path": path,
            "ref_host": visit_store.clean_ref_host(body.get("ref")),
            "utm_source": visit_store.clean_utm(body.get("utm_source")),
            "utm_medium": visit_store.clean_utm(body.get("utm_medium")),
            "utm_campaign": visit_store.clean_utm(body.get("utm_campaign")),
            "is_entry": body.get("entry") is True,
            "logged_in": logged_in,
            "country": country if re.fullmatch(r"[A-Z]{2}", country) and country != "XX" else None,
            **visit_store.parse_user_agent(ua),
        }))
    except Exception as e:
        _note("error")
        _last_error.update(ts=int(time.time()), type=type(e).__name__)
        _logger.warning(f"[visits] 수집 실패: {type(e).__name__}: {e}")
    return done


@admin_router.get("/summary")
async def visit_summary(
    days: int = Query(7, ge=1, le=90),
    audience: str = Query("all", pattern="^(all|member|guest)$"),
    device: str = Query("all", pattern="^(all|PC|모바일|태블릿)$"),
    limit: int = Query(100, ge=1, le=5000),
    exclude_suspicious: bool = Query(False),
    _=Depends(verify_admin),
):
    try:
        data = await asyncio.to_thread(
            visit_store.summarize, days, audience, device, limit, exclude_suspicious=exclude_suspicious)
    except Exception as e:
        _logger.warning(f"[visits] 집계 실패: {type(e).__name__}: {e}")
        raise HTTPException(status_code=503, detail="방문 기록을 읽지 못했습니다")
    data["health"].update(
        since_restart=_started_at,
        counts=dict(_stats),
        last_error=_last_error or None,
        # 값 자체는 내보내지 않고 설정 여부만
        admin_email_configured=bool(os.getenv("ADMIN_EMAILS", "").strip()),
    )
    return {**data, "enabled": _enabled()}
