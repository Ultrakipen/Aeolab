import asyncio
import json
import logging
import os
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from models.schemas import ScanRequest, TrialScanRequest, TrialClaimRequest, TrialAttachRequest
from services.ai_scanner.multi_scanner import MultiAIScanner
from services.score_engine import calculate_score
from services.keyword_taxonomy import build_ai_scan_queries as _build_ai_scan_queries
from db.supabase_client import get_client, execute
from middleware.plan_gate import get_current_user
from utils.scan_errors import make_scan_error, classify_exception
import utils.cache as _cache
from services.competitor_ai_exposure import compact_for_storage
from services.briefing_smoothing import attach_prior_naver
from services.ai_scanner.gemini_scanner import interactive_sample_count

_logger = logging.getLogger("aeolab")


# 순위 비교에 쓰는 점수의 최대 연령(일). 이보다 오래 측정되지 않은 사업장은 "지금 비교할 값이 없는 곳"이라 모집단에서 뺀다.
_RANK_WINDOW_DAYS = 14


async def _calc_rank_in_category(supabase, category: str, my_business_id: str, my_score: float) -> tuple[int, int]:
    """카테고리 내 순위 계산 — 각 사업장의 최근(_RANK_WINDOW_DAYS일 이내) 최신 score_history 기준.
    당일에 스캔한 업체끼리만 비교하면 자동 스캔(새벽 일괄) 미대상 업체가 전부 빠져 표본이 부당하게 좁아지므로,
    카테고리 내 전 사업장의 가장 최근 점수와 비교한다.

    2026-10-31: 이전에는 limit(사업장 수 × 3)으로 읽어 두 가지가 틀렸다. ①서버는 `.limit()`과 무관하게 1,000행에서 자르므로 사업장이 334곳을 넘으면
    조용히 잘렸다. ②"사업장당 최근 3행"을 가정했지만 정렬이 날짜순이라, 매일 스캔하는 사업장이 앞쪽 행을 채우면 주 2회 스캔하는 사업장은
    모집단에서 통째로 빠졌다(total_in_category가 실제보다 작게 나옴). 이제 기간 안의 행을 모두 읽는다."""
    from datetime import date as _date
    from services.db_paging import fetch_all_rows, fetch_all_in_chunks

    biz_rows, _ = await fetch_all_rows(
        lambda: supabase.table("businesses").select("id").eq("category", category).eq("is_active", True).order("id"),
        max_rows=100_000,
    )
    same_cat_biz_ids = [b["id"] for b in biz_rows]
    if not same_cat_biz_ids:
        return 1, 1
    since = (_date.today() - timedelta(days=_RANK_WINDOW_DAYS)).isoformat()
    scores_raw, _ = await fetch_all_in_chunks(
        lambda part: supabase.table("score_history")
        .select("business_id, total_score")
        .in_("business_id", part)
        .gte("score_date", since)
        .order("score_date", desc=True).order("id"),
        same_cat_biz_ids,
        max_rows=100_000,
    )
    latest: dict = {}
    for r in scores_raw:
        bid = r["business_id"]
        if bid not in latest and r.get("total_score") is not None:
            latest[bid] = float(r["total_score"])
    latest[my_business_id] = my_score  # 방금 저장한 내 최신 점수로 갱신 (읽기 지연 대비)
    total_in_category = len(latest)
    rank_in_category = sum(1 for v in latest.values() if v > my_score) + 1
    return rank_in_category, total_in_category

# 업종 value → 한국어 검색 키워드 매핑
_CATEGORY_KO: dict[str, str] = {
    "restaurant": "음식점", "cafe": "카페", "chicken": "치킨", "bbq": "고기집",
    "seafood": "횟집", "bakery": "베이커리", "bar": "술집", "snack": "분식",
    "delivery": "배달음식", "health_food": "건강식",
    "medical": "병원", "dental": "치과", "oriental": "한의원", "pharmacy": "약국",
    "eye": "안과", "mental": "심리상담", "rehab": "물리치료",
    "checkup": "건강검진", "fitness": "헬스장", "yoga": "요가 필라테스", "swimming": "수영장",
    "academy": "학원", "language": "영어학원", "coding": "코딩학원", "daycare": "어린이집",
    "tutoring": "과외", "music_edu": "음악학원", "art_studio": "미술학원",
    "art_edu": "미술공예학원", "sports_edu": "태권도학원", "driving": "운전학원",
    "legal": "법률사무소", "tax": "세무회계", "realestate": "부동산", "architecture": "건축설계",
    "insurance": "보험", "it": "IT개발", "design": "디자인", "marketing": "마케팅",
    "photo": "사진·영상", "photo_wedding": "웨딩 스튜디오", "video": "영상제작",
    "consulting": "컨설팅", "translation": "번역통역", "funeral": "장례",
    "beauty": "미용실", "nail": "네일샵", "makeup": "메이크업", "spa": "마사지 스파",
    "massage": "마사지", "skincare": "피부관리", "accounting": "세무사",
    "study": "스터디카페",
    "clothing": "의류", "shoes": "신발", "eyewear": "안경", "sportswear": "스포츠웨어",
    "shopping": "쇼핑몰", "grocery": "식자재", "electronics": "전자제품", "furniture": "가구",
    "stationery": "문구", "book": "서점", "instrument": "악기", "supplement": "건강식품",
    "baby": "유아용품", "interior": "인테리어", "auto": "자동차정비", "auto_trade": "중고차",
    "laundry": "세탁소", "pet": "반려동물", "vet": "동물병원", "cleaning": "청소대행",
    "moving": "이사", "repair": "가전수리", "locksmith": "열쇠", "flower": "꽃집",
    "funeral_supp": "장례용품", "music_live": "라이브공연", "music_cafe": "뮤직카페",
    "recording": "녹음실", "perform_plan": "공연기획", "instrument_lesson": "악기레슨",
    "karaoke_pro": "노래방", "wedding_hall": "웨딩홀 예식장", "wedding_plan": "웨딩플래너",
    "event_plan": "이벤트 행사기획", "party_room": "파티룸", "catering": "케이터링",
    "photo_event": "행사 사진촬영", "flower_event": "플라워 꽃장식", "mc_dj": "MC DJ",
    "accommodation": "숙박 펜션", "guesthouse": "게스트하우스", "camping": "캠핑 글램핑",
    "travel": "여행사", "sports": "스포츠 레저", "jjimjil": "찜질방", "entertainment": "노래방 PC방",
    "kids": "키즈카페", "study_cafe": "스터디카페", "workshop": "공방 클래스",
    "culture": "공연 전시", "agriculture": "농업", "manufacturing": "제조", "other": "",
}

# 업종별 AI 질의 접미어 — 속성 키워드 단독으로는 업종 맥락 없음 → 접미어로 보완
# "창원 단체 예약 가능 추천" → "창원 단체 예약 가능 맛집 추천"
_CATEGORY_QUERY_SUFFIX: dict[str, str] = {
    "restaurant": "맛집", "cafe": "카페", "bakery": "빵집",
    "bar": "술집", "beauty": "미용실", "nail": "네일샵",
    "medical": "병원", "pharmacy": "약국", "fitness": "헬스장",
    "yoga": "요가원", "pet": "반려동물", "education": "학원",
    "tutoring": "과외", "legal": "법무사", "realestate": "부동산",
    "interior": "인테리어", "auto": "자동차", "cleaning": "청소",
    "shopping": "쇼핑", "fashion": "의류", "photo": "스튜디오",
    "video": "영상제작", "design": "디자인", "accommodation": "숙박",
}

_PLATFORM_LABELS = {
    "gemini": "Gemini", "chatgpt": "ChatGPT",
    "naver": "Naver AI 브리핑", "google": "Google 검색",
}


def _int_or_none(v):
    """scan_analytics.smart_place_score 는 INTEGER 컬럼 — 소수(예: 23.5)를 넣으면 22P02로 행 전체가 저장 실패한다
    (2026-10-26 첫 분석 시험에서 발견, trial_scans 의 INTEGER 실수 저장 실패와 같은 유형). 반올림한 정수로 변환."""
    if v is None:
        return None
    try:
        return int(round(float(v)))
    except (TypeError, ValueError):
        return None

router = APIRouter()

# ── 무료 체험 IP 레이트 리밋 설정 ─────────────────────────────────────────
# 개발 중 무제한: DEV_TRIAL_UNLIMITED=true 환경변수로 제어
_DEV_TRIAL_UNLIMITED = os.getenv("DEV_TRIAL_UNLIMITED", "false").lower() == "true"
_TRIAL_LIMIT_PER_DAY = int(os.getenv("TRIAL_DAY_LIMIT", "3"))
_TRIAL_WINDOW_SEC    = 86_400     # 24시간

# 관리자 우회: ADMIN_IPS 환경변수 (쉼표 구분) 또는 X-Admin-Key 헤더
_ADMIN_IPS: set[str] = {
    ip.strip()
    for ip in os.getenv("ADMIN_IPS", "127.0.0.1,::1").split(",")
    if ip.strip()
}


def _get_client_ip(request: Request) -> str:
    """실제 클라이언트 IP 추출 (Nginx X-Real-IP 우선 — 스푸핑 방지)"""
    real_ip = request.headers.get("X-Real-IP")
    if real_ip:
        return real_ip.strip()
    return request.client.host if request.client else "unknown"


def _is_admin_request(request: Request) -> bool:
    """관리자 요청 여부 확인: IP 화이트리스트 또는 Admin 헤더 키 일치"""
    ip = _get_client_ip(request)
    if ip in _ADMIN_IPS:
        return True
    admin_key = request.headers.get("X-Admin-Key", "")
    secret = os.getenv("ADMIN_SECRET_KEY", "")
    if not secret:
        return False  # ADMIN_SECRET_KEY 미설정 시 빈 문자열 헤더로 우회 방지
    if admin_key and secrets.compare_digest(admin_key, secret):
        return True
    return False


async def _recover_naver_place_id(business_name: str, region: str) -> str:
    """네이버 Local Search API로 place_id 복구 + 이름 유사도 검증.

    trial-search와 동일 API 사용 — 모바일 HTML 스크래핑 대비 오인식 방지.
    이름 유사도 0.6 미만이고 부분 포함도 아니면 "" 반환 (잘못된 가게 차단).
    """
    import re as _re
    import difflib
    if not business_name:
        return ""

    client_id = os.getenv("NAVER_CLIENT_ID", "")
    client_secret = os.getenv("NAVER_CLIENT_SECRET", "")
    if not client_id or not client_secret:
        return ""

    # 행정구역 정밀 파싱 — naver_visibility._build_region_prefix 동일 로직
    _parts = (region or "").strip().split()
    if not _parts:
        region_prefix = ""
    else:
        _city = _re.sub(r"(특별시|광역시|특별자치시|특별자치도|시|도)$", "", _parts[0]).strip()
        if len(_parts) == 1:
            region_prefix = _city
        elif len(_parts) == 2:
            region_prefix = f"{_city} {_parts[1]}".strip()
        elif len(_parts) == 3:
            region_prefix = f"{_parts[1]} {_parts[2]}".strip()
        else:  # 4파트 이상 (도+시+구+동): "경상남도 창원시 성산구 상남동" → "성산구 상남동"
            region_prefix = f"{_parts[2]} {_parts[3]}".strip()

    query = f"{region_prefix} {business_name}".strip() if region_prefix else business_name.strip()
    if not query:
        return ""

    def _strip_html(t: str) -> str:
        t = _re.sub(r"<[^>]+>", "", t or "")
        return (
            t.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
             .replace("&quot;", '"').replace("&#39;", "'").strip()
        )

    try:
        import aiohttp as _aiohttp
        from services.naver_api_hub import search_request
        _url, api_headers = search_request("local")
        timeout = _aiohttp.ClientTimeout(total=5)
        async with _aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(
                _url,
                params={"query": query, "display": 5, "sort": "comment"},
                headers=api_headers,
            ) as res:
                if res.status != 200:
                    _logger.debug(f"_recover_naver_place_id: API HTTP {res.status} for '{business_name}'")
                    return ""
                data = await res.json(content_type=None)
    except Exception as _e:
        _logger.debug(f"_recover_naver_place_id failed for '{business_name}': {_e}")
        return ""

    _name_clean = _re.sub(r"\s+", "", business_name).lower()

    for item in (data.get("items") or []):
        title = _strip_html(item.get("title", ""))
        if not title:
            continue
        link = item.get("link") or ""
        m = _re.search(r"place/(\d+)", link)
        if not m:
            continue
        place_id = m.group(1)
        title_clean = _re.sub(r"\s+", "", title).lower()

        # 이름 포함 검사 (체인점 접미사 처리 포함)
        if _name_clean in title_clean or title_clean in _name_clean:
            _logger.info(
                f"[trial] place_id recovered via Local API: "
                f"'{business_name}' → '{title}' place_id={place_id}"
            )
            return place_id

        # 유사도 검사
        ratio = difflib.SequenceMatcher(None, _name_clean, title_clean).ratio()
        if ratio >= 0.6:
            _logger.info(
                f"[trial] place_id recovered via Local API (ratio={ratio:.2f}): "
                f"'{business_name}' → '{title}' place_id={place_id}"
            )
            return place_id

    _logger.debug(f"_recover_naver_place_id: no name match for '{business_name}' in region '{region}'")
    return ""


def _check_trial_rate_limit(ip: str) -> None:
    """IP 기반 무료 체험 횟수 초과 시 429 반환"""
    if _DEV_TRIAL_UNLIMITED:
        return
    key = f"trial_ip:{ip}"
    count: int = _cache.get(key) or 0
    if count >= _TRIAL_LIMIT_PER_DAY:
        raise HTTPException(
            status_code=429,
            detail={
                "code": "TRIAL_LIMIT",
                "message": f"하루 {_TRIAL_LIMIT_PER_DAY}회 무료 체험 한도에 도달했습니다. 내일 다시 시도하거나 회원가입 후 이용하세요.",
                "retry_after": _TRIAL_WINDOW_SEC,
            },
        )
    # 첫 요청이면 TTL=24h로 신규 생성, 이후엔 카운트만 증가 (TTL 유지)
    if count == 0:
        _cache.set(key, 1, _TRIAL_WINDOW_SEC)
    else:
        _cache.set(key, count + 1, _TRIAL_WINDOW_SEC)


async def _enforce_trial_limit(request: Request) -> None:
    """무료 체험 호출 한도 (API 비용 보호).

    로그인 사용자는 **검증된 user id** 기준 일 5회, 그 외(헤더가 없거나 검증 실패)는 IP 기준 일 3회.
    2026-11-10 이전에는 `Authorization: Bearer ...`로 시작하기만 하면 토큰을 검증하지 않고 헤더 전체의 해시를 한도 키로 써서,
    요청마다 값을 바꾸면 한도가 매번 새로 시작되고 IP 제한도 건너뛰었다. 검증에 실패한 토큰은 비로그인으로 보고 IP 한도를 건다.
    """
    import hashlib
    if _is_admin_request(request) or _DEV_TRIAL_UNLIMITED:
        return
    auth_header = request.headers.get("Authorization", "")
    user_id: str | None = None
    if auth_header.startswith("Bearer "):
        try:
            user = await get_current_user(auth_header)
            user_id = (user or {}).get("id")
        except Exception:
            user_id = None   # 위조·만료·검증 장애 — 더 엄격한 IP 한도로 처리
    if user_id:
        _auth_key = f"trial_user:{hashlib.sha256(str(user_id).encode()).hexdigest()[:16]}"
        _auth_count: int = _cache.get(_auth_key) or 0
        if _auth_count >= 5:
            raise HTTPException(
                status_code=429,
                detail={
                    "code": "TRIAL_LIMIT",
                    "message": "오늘 무료 체험 한도(5회)에 도달했습니다. 내일 다시 시도하세요.",
                    "retry_after": _TRIAL_WINDOW_SEC,
                },
            )
        _cache.set(_auth_key, _auth_count + 1, _TRIAL_WINDOW_SEC)
    else:
        _check_trial_rate_limit(_get_client_ip(request))


# ── SSE stream 단기 OTP 토큰 저장소 (실운영은 Redis 권장) ──────────────────
_stream_tokens: dict[str, dict] = {}

# ── 진행 중 스캔 추적 (중복 실행 방지, 실운영은 Redis 권장) ────────────────
_active_scans: set[str] = set()

# 가입 후 1회 무료 측정(basic-trial)의 실행 상태 — 요청 안에서 끝까지 기다리지 않고(nginx 120초 한도·504 방지, 탭을 닫아도 계속) 백그라운드로 돌린다.
# 프로세스 메모리(워커 1개)라 서버가 재시작되면 사라지며, 상태 조회가 "중단"을 감지해 체험을 복구한다(get_basic_trial_status).
_basic_trial_runs: dict[str, dict] = {}
_BASIC_TRIAL_RUN_TTL_SEC = 600          # 끝난 실행 정보를 보관하는 시간
_BASIC_TRIAL_INTERRUPT_WINDOW_SEC = 900  # 이 시간 안에 시작했는데 실행 정보도 결과도 없으면 중단으로 본다
_bg_tasks: set = set()


def cleanup_expired_stream_tokens() -> int:
    """만료된 SSE 토큰 정리. 삭제된 수 반환 (스케줄러에서 주기 호출)"""
    now = datetime.now(timezone.utc)
    expired = [t for t, d in list(_stream_tokens.items()) if d["expires_at"] < now]
    for t in expired:
        _stream_tokens.pop(t, None)
    if expired:
        _logger.debug(f"Cleaned up {len(expired)} expired stream tokens")
    return len(expired)


def _josa(word: str, josa_pair: tuple) -> str:
    """종성 여부에 따라 조사 선택. josa_pair = (받침있음, 받침없음)"""
    if not word:
        return josa_pair[0]
    last = word[-1]
    code = ord(last) - 0xAC00
    if 0 <= code < 11172:
        has_jongseong = (code % 28) != 0
        return josa_pair[0] if has_jongseong else josa_pair[1]
    return josa_pair[0]  # 한글 아닌 경우 받침 있음으로 기본 처리



_TRIAL_TEST_NAME_RE = re.compile(r"테스트|_test_|_테스트_|test\d+", re.IGNORECASE)


def trial_rows_since(rows: list, start) -> list:
    """scanned_at 이 start(시간대 있는 datetime) 이후인 행. 문자열이 아니라 시각으로 비교한다(UTC·+09:00 혼용 안전)."""
    from services.scan_scheduling import parse_ts
    out = []
    for r in rows or []:
        ts = parse_ts(r.get("scanned_at"))
        if ts is not None and ts >= start:
            out.append(r)
    return out


def count_distinct_trial_places(rows: list) -> int:
    """체험 기록에서 서로 다른 가게(이름+지역) 수 — 테스트 이름과 이름 없는 행은 제외, 같은 가게 반복은 1곳."""
    seen: set = set()
    for r in rows or []:
        name = re.sub(r"\s+", "", str(r.get("business_name") or "")).lower()
        if not name or _TRIAL_TEST_NAME_RE.search(name):
            continue
        seen.add((name, re.sub(r"\s+", "", str(r.get("region") or "")).lower()))
    return len(seen)


# 소셜 프루프에서 제외할 '다량 사용 IP' 기준 — 한 IP의 누적 체험이 이 횟수를 넘으면 개발·운영 테스트로 본다.
# 비로그인 공개 한도는 IP당 하루 3회라 정상 방문자는 보통 1~3회다(2026-11-01 실데이터: IP 47개 중 평생 1회 30·2회 4·3회 6, 나머지는
# 4~73회 — 가장 많은 IP는 개발자 본인으로 확인됨). 넘으면 제외하는 쪽이 실제보다 적게 세는 방향(보수적)이다. 환경변수로 조정.
def _trial_count_max_runs_per_ip() -> int:
    try:
        v = int(os.getenv("TRIAL_COUNT_MAX_RUNS_PER_IP", "3"))
        return v if v > 0 else 3
    except ValueError:
        return 3


def exclude_heavy_ip_rows(rows: list, max_runs: int | None = None) -> list:
    """누적 체험 횟수가 max_runs를 넘는 ip_hash의 행을 뺀다(개발·운영 테스트로 추정). ip_hash가 없는 행은 판단할 수 없어 남긴다."""
    limit = max_runs if max_runs is not None else _trial_count_max_runs_per_ip()
    per_ip: dict = {}
    for r in rows or []:
        h = r.get("ip_hash")
        if h:
            per_ip[h] = per_ip.get(h, 0) + 1
    heavy = {h for h, n in per_ip.items() if n > limit}
    return [r for r in (rows or []) if not (r.get("ip_hash") and r.get("ip_hash") in heavy)]


@router.get("/trial-count")
async def get_trial_count(request: Request):
    """무료 체험 누적 건수 (공개, 캐시 5분) — 랜딩 페이지 소셜 프루프용.

    Rate limit: IP당 분당 30회 (5분 캐시이므로 일반 사용에는 충분, 남용 방지) — 2026-05-19 P1
    """
    if not _is_admin_request(request):
        ip = _get_client_ip(request)
        key = f"trial_count_ip:{ip}"
        count: int = _cache.get(key) or 0
        if count >= 30:
            raise HTTPException(
                status_code=429,
                detail={"code": "TRIAL_COUNT_RATE_LIMIT", "message": "잠시 후 다시 시도해 주세요.", "retry_after": 60},
            )
        _cache.set(key, count + 1, 60)
    cached = _cache.get("trial_count_public")
    if cached:
        return cached
    supabase = get_client()
    try:
        # "오늘"은 한국 시간 0시 기준(서버 로컬 날짜를 UTC 0시로 취급하면 한국 0~9시 체험이 오늘에서 빠졌다)
        today_start = datetime.now(timezone(timedelta(hours=9))).replace(hour=0, minute=0, second=0, microsecond=0)
        # 랜딩의 "N개 가게 분석 완료"는 체험 행 수가 아니라 서로 다른 가게 수여야 한다(2026-10-28):
        # 같은 가게를 69번 돌린 개발자 테스트까지 세면 실제보다 몇 배 부풀려 보인다(254행 중 서로 다른 가게 약 64곳).
        # Supabase는 한 번에 1000행까지만 돌려주므로 페이지를 나눠 읽는다.
        rows: list = []
        for page in range(20):
            chunk = (await execute(
                supabase.table("trial_scans").select("business_name, region, scanned_at, ip_hash")
                .order("scanned_at", desc=True).range(page * 1000, page * 1000 + 999)
            )).data or []
            rows.extend(chunk)
            if len(chunk) < 1000:
                break
        rows = exclude_heavy_ip_rows(rows)   # 개발·운영 테스트로 보이는 다량 사용 IP는 소셜 프루프에서 뺀다(2026-11-01)
        count = count_distinct_trial_places(rows)
        today_count = count_distinct_trial_places(trial_rows_since(rows, today_start))
        result = {"count": count, "today": today_count}
        _cache.set("trial_count_public", result, ttl=300)
        return result
    except Exception as e:
        _logger.warning(f"trial_count fetch error: {e}")
        return {"count": 0, "today": 0}

# ── 트라이얼 가게 검색 (v3.3 — 신뢰도 강화 1라운드) ─────────────────────────
# IP당 분당 10회 제한 — 입력 자동완성 용도로 다회 호출되므로 일별 한도가 아닌 분당 한도 사용
_TRIAL_SEARCH_LIMIT_PER_MIN = 10
_TRIAL_SEARCH_WINDOW_SEC    = 60


def _check_trial_search_rate_limit(ip: str) -> None:
    """무료 체험 가게 검색: IP당 분당 10회 제한"""
    key = f"trial_search_ip:{ip}"
    count: int = _cache.get(key) or 0
    if count >= _TRIAL_SEARCH_LIMIT_PER_MIN:
        raise HTTPException(
            status_code=429,
            detail={
                "code": "SEARCH_RATE_LIMIT",
                "message": "잠시 후 다시 시도해 주세요 (분당 10회 제한).",
                "retry_after": _TRIAL_SEARCH_WINDOW_SEC,
            },
        )
    if count == 0:
        _cache.set(key, 1, _TRIAL_SEARCH_WINDOW_SEC)
    else:
        _cache.set(key, count + 1, _TRIAL_SEARCH_WINDOW_SEC)


@router.get("/trial-search")
async def trial_search(request: Request, query: str, region: str = ""):
    """비로그인 무료 체험: 네이버 지역검색으로 실제 가게 후보 최대 5개 반환.

    트라이얼 신뢰도 강화: 사용자가 텍스트로 입력한 가게명을 실제 네이버 등록 데이터와
    매칭해 "내 가게가 진단됐다"는 증거를 제공한다.
    """
    import re as _re

    if not _is_admin_request(request):
        ip = _get_client_ip(request)
        _check_trial_search_rate_limit(ip)

    q = (query or "").strip()
    if not q:
        return {"items": [], "fallback_to_manual": True}

    client_id = os.getenv("NAVER_CLIENT_ID", "")
    client_secret = os.getenv("NAVER_CLIENT_SECRET", "")
    if not client_id or not client_secret:
        _logger.warning("trial_search: NAVER_CLIENT_ID/SECRET not configured")
        return {"items": [], "fallback_to_manual": True}

    # 행정구역 정밀 파싱 — naver_visibility._build_region_prefix 동일 로직
    _r_parts = (region or "").strip().split()
    if not _r_parts:
        region_prefix = ""
    else:
        _r_city = _re.sub(r"(특별시|광역시|특별자치시|특별자치도|시|도)$", "", _r_parts[0]).strip()
        if len(_r_parts) == 1:
            region_prefix = _r_city
        elif len(_r_parts) == 2:
            region_prefix = f"{_r_city} {_r_parts[1]}".strip()
        elif len(_r_parts) == 3:
            region_prefix = f"{_r_parts[1]} {_r_parts[2]}".strip()
        else:  # 4파트 이상 (도+시+구+동): "경상남도 창원시 성산구 상남동" → "성산구 상남동"
            region_prefix = f"{_r_parts[2]} {_r_parts[3]}".strip()
    search_q = f"{region_prefix} {q}".strip() if region_prefix else q

    from services.naver_api_hub import search_request
    url, headers = search_request("local")

    try:
        import aiohttp as _aiohttp
        timeout = _aiohttp.ClientTimeout(total=6)
        async with _aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(
                url,
                params={"query": search_q, "display": 5, "sort": "comment"},
                headers=headers,
            ) as res:
                if res.status != 200:
                    _logger.warning(f"trial_search naver API HTTP {res.status}")
                    return {"items": [], "fallback_to_manual": True}
                data = await res.json(content_type=None)
    except Exception as e:
        _logger.warning(f"trial_search naver API error: {e}")
        return {"items": [], "fallback_to_manual": True}

    def _strip_html(t: str) -> str:
        t = _re.sub(r"<[^>]+>", "", t or "")
        return (
            t.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
             .replace("&quot;", '"').replace("&#39;", "'").strip()
        )

    import urllib.parse as _urlparse

    _TEST_PATTERNS = _re.compile(r"테스트|_test_|_테스트_|test\d+", _re.IGNORECASE)

    items_out: list[dict] = []
    for item in (data.get("items") or [])[:5]:
        link = item.get("link") or ""
        m = _re.search(r"place/(\d+)", link)
        place_id = m.group(1) if m else ""
        title = _strip_html(item.get("title", ""))
        if not title:
            continue
        if _TEST_PATTERNS.search(title):
            continue
        # mapx/mapy: WGS84 × 1e7 (네이버 표준)
        try:
            mapx = int(item["mapx"]) / 1e7 if item.get("mapx") else None
            mapy = int(item["mapy"]) / 1e7 if item.get("mapy") else None
        except (ValueError, TypeError):
            mapx, mapy = None, None
        # naver_place_url 우선순위:
        #   1) 응답 link가 m.place.naver.com / map.naver.com place 경로면 그대로
        #   2) place_id 추출 가능하면 entry URL
        #   3) 그 외(체인점 홈페이지 등) → 지역+상호명 검색 URL (사용자가 가게를 식별할 수 있게)
        if "place" in link and ("naver.com" in link):
            naver_place_url = link
        elif place_id:
            naver_place_url = f"https://map.naver.com/p/entry/place/{place_id}"
        else:
            search_q = f"{region_prefix} {title}".strip() if region_prefix else title
            naver_place_url = "https://map.naver.com/v5/search/" + _urlparse.quote(search_q)
        items_out.append({
            "title":            title,
            "address":          item.get("roadAddress") or item.get("address", ""),
            "jibun_address":    item.get("address", ""),  # 동·가 이름이 들어 있는 지번 주소 — 동네·역 이름 기본값 추출용
            "phone":            item.get("telephone") or None,
            "category":         item.get("category", ""),
            "naver_place_id":   place_id,
            "naver_place_url":  naver_place_url,
            "mapx":             mapx,
            "mapy":             mapy,
        })

    return {
        "items": items_out,
        "fallback_to_manual": len(items_out) == 0,
    }


def _to_int_or_none(value) -> Optional[int]:
    """INTEGER 컬럼 저장용 — 실수(9.0)·None·비정상 값을 안전하게 정수/None으로 변환."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return int(round(value))
    except (ValueError, OverflowError):
        return None


async def _verify_places_on_naver(places: list, region: str) -> None:
    """ChatGPT가 추천한 가게(top_places)가 네이버 지역검색에 실제로 있는지 대조해 on_naver를 채운다.

    AI는 없는 가게 이름을 지어내기도 하고, 실제 브랜드의 지점명을 다르게 말하기도 한다
    ("리안헤어 장유점" ↔ 실제 "리안헤어 김해장유율하점"). 그래서 3단계로 구분한다:
      "exact"   = 이름이 같은 가게(지점 표기 차이만 허용)가 해당 지역에 있음
      "similar" = 같은 브랜드(이름의 핵심 단어)의 다른 지점이 해당 지역에 있음
      "none"    = 지역검색에서 확인되지 않음 (지어낸 이름이라고 단정하지는 않는다)
      None      = 검증 불가(API 오류 등) — 있다/없다 단정 금지
    places의 각 dict를 제자리에서 수정한다 (실패해도 체험 본 응답에는 영향 없음).
    """
    import re as _re
    from services.naver_visibility import _get as _naver_get
    from services.ai_scanner.chatgpt_scanner import names_match

    def _norm(s: str) -> str:
        return _re.sub(r"[\s\-·.,()\[\]'\"“”‘’]+", "", _re.sub(r"<[^>]+>", "", s or "")).lower()

    first = (region or "").split()[0] if (region or "").split() else ""
    city = _re.sub(r"(특별시|광역시|특별자치시|특별자치도|시|군|도)$", "", first).strip()

    def _brand(name: str) -> str:
        toks = [t for t in _re.split(r"\s+", (name or "").strip()) if len(_norm(t)) >= 3]
        return _norm(toks[0]) if toks else _norm(name)

    async def _one(p: dict) -> None:
        name = (p.get("name") or "").strip()
        pn = _norm(name)
        if not pn:
            p["on_naver"] = None
            return
        brand = _brand(name)
        saw_items = False
        result = "none"
        for q in (f"{region} {name}".strip(), name):
            data = await _naver_get("local", {"query": q, "display": 5})
            items = data.get("items") if isinstance(data, dict) else None
            if items is None:
                continue  # 이 질의는 API 실패 — 다른 질의로 계속
            saw_items = True
            in_region = [
                it for it in items
                if not city or city in (it.get("roadAddress") or it.get("address") or "")
            ]
            if any(names_match(pn, _norm(it.get("title", ""))) for it in in_region):
                result = "exact"
                break
            if result != "similar" and brand and any(brand in _norm(it.get("title", "")) for it in in_region):
                result = "similar"
        p["on_naver"] = result if saw_items else None

    await asyncio.gather(*[_one(p) for p in places if isinstance(p, dict)], return_exceptions=True)


# 체험 경쟁사 블로그 비교용 이종 업종 제외 규칙 — naver_visibility.get_naver_visibility()의 1위 경쟁사
# 선정 규칙과 동일(그 함수의 지역 상수라 재사용 불가하여 복제). 바꿀 때는 양쪽을 함께 수정할 것.
_TRIAL_COMP_SKIP_CATEGORIES = {
    "의원", "병원", "클리닉", "건강검진", "한의원", "치과", "약국", "헌혈", "혈액원", "요양", "노인",
    "정신건강", "상담센터", "심리상담", "복지관", "사회복지", "학원", "교습", "유치원", "어린이집",
    "협회", "재단", "공공기관", "관공서", "주민센터", "부동산", "법무", "세무", "교회", "성당", "사찰", "종교",
}
_TRIAL_COMP_SKIP_NAME_FRAGMENTS = {
    "건강관리협회", "헌혈의집", "마음건강", "청년마음", "사회복지", "주민센터", "동사무소", "보건소", "정신건강", "심리지원",
}


async def _verified_blog_count(name: str, region: str) -> Optional[dict]:
    """가게 이름이 제목·요약에 실제로 나오고 **지역이 확인되는** 블로그 글 수 (상위 100건 기준).

    검증 방식·근거·한계는 `services/blog_mention_verifier.py` 참조(네이버 블로그 API total은 따옴표를 무시해 무관한 글이
    섞이고, 같은 이름·같은 동네 이름의 다른 지역 글도 섞인다). 조회 실패는 None(0으로 오판 금지).
    """
    from services.naver_visibility import _get as _naver_get
    from services.blog_mention_verifier import fetch_verified_blog
    return await fetch_verified_blog(name, region or "", _naver_get)


async def _competitor_blog_counts(competitors: list, business_name: str, region: str, limit: int = 5) -> list:
    """경쟁 가게별 블로그 언급 글 수(가게 이름이 제목·요약에 실제 나온 글, `_verified_blog_count`) — 체험 '경쟁 비교' 막대 차트용.

    내 가게와 동일한 방식으로 집계해 공정 비교한다. 조회 실패한 가게는 결과에서 뺀다(0으로 오판 금지).
    이종 업종·다른 구 가게는 naver_visibility의 1위 경쟁사 선정과 같은 규칙으로 제외.
    """
    import re as _re
    from services.naver_visibility import _build_region_prefix
    from services.ai_scanner.chatgpt_scanner import names_match

    def _norm(s: str) -> str:
        return _re.sub(r"[\s\-·.,()]+", "", s or "").lower()

    prefix = _build_region_prefix(region or "")
    gu = next((p for p in prefix.split() if p.endswith("구")), "")
    my = _norm(business_name)
    picked = []
    for c in competitors or []:
        name = (c.get("name") or "").strip()
        if not name or names_match(my, _norm(name)):
            continue
        cat = c.get("category") or ""
        if any(k in cat for k in _TRIAL_COMP_SKIP_CATEGORIES) or any(f in name for f in _TRIAL_COMP_SKIP_NAME_FRAGMENTS):
            continue
        addr = c.get("address") or ""
        if gu and addr and gu not in addr:
            continue
        picked.append(c)
        if len(picked) >= limit:
            break

    async def _one(c: dict):
        v = await _verified_blog_count(c["name"], region)
        if v is None:
            return None
        return {"rank": c.get("rank"), "name": c["name"], "count": v["count"], "sampled": v["sampled"],
                "api_total": v["api_total"], "region_excluded": v.get("region_excluded"), "capped": v.get("capped")}

    res = await asyncio.gather(*[_one(c) for c in picked], return_exceptions=True)
    return [r for r in res if isinstance(r, dict)]


def _build_trial_ai_evidence(gemini_data: Optional[dict], query_text: str) -> Optional[dict]:
    """Gemini 10회 evidence를 trial 응답용 ai_evidence 객체로 빌드.

    선정 규칙:
        - 미언급 쿼리 우선 최대 3개 + 언급 쿼리 최대 2개 = 총 최대 5개
        - 미언급이 부족하면 언급으로, 언급이 부족하면 미언급으로 채움
        - 동일 query 텍스트는 1개만 (중복 제거)
    """
    if not gemini_data:
        return None
    items = gemini_data.get("evidence_items") or []
    if not isinstance(items, list) or not items:
        return None

    # 동일 query 텍스트 중복 제거 (첫 번째 발생만 유지)
    seen_queries: set[str] = set()
    deduped: list[dict] = []
    for it in items:
        q = (it.get("query") or "").strip()
        if not q or q in seen_queries:
            continue
        seen_queries.add(q)
        deduped.append(it)

    not_mentioned = [it for it in deduped if not it.get("mentioned")]
    mentioned = [it for it in deduped if it.get("mentioned")]

    # 우선: 미언급 3개 + 언급 2개
    pick_not = not_mentioned[:3]
    pick_yes = mentioned[:2]

    # 부족분 보충
    remaining_slots = 5 - len(pick_not) - len(pick_yes)
    if remaining_slots > 0:
        # 미언급 더 채우기
        extra_not = not_mentioned[3:3 + remaining_slots]
        pick_not.extend(extra_not)
        remaining_slots = 5 - len(pick_not) - len(pick_yes)
    if remaining_slots > 0:
        extra_yes = mentioned[2:2 + remaining_slots]
        pick_yes.extend(extra_yes)

    selected = (pick_not + pick_yes)[:5]
    queries_out = [
        {
            "query": (it.get("query") or query_text or "").strip(),
            "mentioned": bool(it.get("mentioned")),
            "excerpt": (it.get("excerpt") or "").strip(),
        }
        for it in selected
    ]
    mentioned_total = sum(1 for it in deduped if it.get("mentioned"))
    return {
        "platform": "Gemini 2.0 Flash",
        "total_queries": len(items),
        "mentioned_count": mentioned_total,
        "queries": queries_out,
    }


@router.post("/trial")
async def trial_scan(req: TrialScanRequest, request: Request, bg: BackgroundTasks):
    """랜딩 무료 체험: ChatGPT + (location: 네이버+카카오 / non_location: 웹사이트) 병렬 스캔
    도메인 모델 v2.1 § 10.1 — ScanContext별 분기
    """
    import asyncio, hashlib
    _endpoint = "trial"

    await _enforce_trial_limit(request)

    from services.naver_usage_meter import note_user_scan
    note_user_scan("trial")   # 비로그인 무료 체험 계측(기록만)
    scanner = MultiAIScanner(mode="trial")
    # 키워드 우선순위: keywords 리스트[0] > keyword 단일(추가 입력) > 카테고리 한글명
    # keywords = 사용자가 선택한 개별 태그, keyword = 추가 직접 입력
    _trial_kw_list = [k.strip() for k in (req.keywords or []) if k.strip() and len(k.strip()) >= 2]
    if _trial_kw_list:
        keyword_ko = _trial_kw_list[0]
    elif req.keyword and req.keyword.strip():
        keyword_ko = req.keyword.strip().split()[0]  # 복합 문자열 방지: 첫 토큰만
    else:
        keyword_ko = _CATEGORY_KO.get(req.category, req.category)
    # keyword_ko가 req.region의 일부 접미사로 시작하면 제거 (이중 지역 방지)
    # 예: region="경상남도 창원시 성산구 상남동", keyword_ko="창원시 성산구 상남동 베이커리카페"
    # → keyword_ko="베이커리카페"
    if req.region and keyword_ko:
        _region_parts = req.region.strip().split()
        for _rlen in range(len(_region_parts), 0, -1):
            _prefix = " ".join(_region_parts[-_rlen:])
            if keyword_ko.startswith(_prefix + " "):
                keyword_ko = keyword_ko[len(_prefix) + 1:].strip()
                break
            elif keyword_ko == _prefix:
                keyword_ko = _CATEGORY_KO.get(req.category, req.category)
                break

    is_non_location = (req.business_type == "non_location") or not req.region

    # 속성 키워드(공백 포함)일 때 업종 접미어 추가로 AI 질의 현실화
    # 예: "창원 단체 예약 가능 추천" → "창원 단체 예약 가능 맛집 추천"
    _cat_ko_base = _CATEGORY_KO.get(req.category, "")
    _cat_suffix = _CATEGORY_QUERY_SUFFIX.get(req.category or "", "")
    _is_attribute_kw = bool(_trial_kw_list) and " " in keyword_ko and keyword_ko != _cat_ko_base
    _suffix = f" {_cat_suffix}" if (_cat_suffix and _is_attribute_kw and _cat_suffix not in keyword_ko) else ""

    if is_non_location:
        query = f"{keyword_ko}{_suffix} 추천"
    else:
        query = f"{req.region} {keyword_ko}{_suffix} 추천"

    # ── ChatGPT 질문 목록 (2026-10-10) ───────────────────────────────
    # 유료 스캔과 같은 5가지 말투(첫 요소 == 위 query). 한 질문을 50번 반복하면 "손님처럼 50번 물었다"는 설명이 과장이었음.
    _ai_kw = f"{keyword_ko}{_suffix}".strip()
    _ai_queries = _build_ai_scan_queries("" if is_non_location else (req.region or ""), _ai_kw)
    # 동네·역 이름 질문 — 위치 기반이고 값이 있으며 지역 이름과 겹치지 않을 때만. 구 이름만으로는 중심 동(성수 등)의
    # 가게 위주로 추천돼 다른 동의 가게가 0번으로 과소 측정됨(서버 실험: 왕십리역점 구 0/50 vs 왕십리 11/50).
    _nb = (req.neighborhood or "").strip()
    _nb_queries = None
    if _nb and not is_non_location:
        _region_tokens = set((req.region or "").split())
        if not all(t in _region_tokens for t in _nb.split()):  # "성동구"처럼 지역과 같은 값이면 중복이라 생략
            _nb_queries = _build_ai_scan_queries(_nb, _ai_kw)
        else:
            _nb = ""
    _nb_result = None

    # ── context별 병렬 실행 ──────────────────────────────────────────
    if is_non_location:
        # non_location: ChatGPT 50회 + 웹사이트 체크 (naver/kakao 생략)
        # 2026-09-28: 체험에서 Gemini 호출 제거 — 무료 티어 한도(일 20회·분당 5회) 초과로 대부분 실패했고
        # 그 실패가 화면에 "미노출"로 표시됐다. Gemini 실측은 가입 후 1회 체험(scan_all)에서 제공한다.
        coros = [
            scanner.scan_trial(_ai_queries, req.business_name),
        ]
        if req.website_url:
            from services.website_checker import check_website_seo
            coros.append(check_website_seo(req.website_url))
        else:
            coros.append(asyncio.sleep(0))  # placeholder

        results = await asyncio.gather(*coros, return_exceptions=True)
        _ai_exc = results[0] if isinstance(results[0], Exception) else None
        ai_result = results[0] if not isinstance(results[0], Exception) else {}
        gemini_evidence_data = None  # 체험에서 Gemini 미측정 (위 주석 참조)
        website_data = results[1] if (req.website_url and not isinstance(results[1], Exception)) else None
        naver_data = None
        kakao_data = None
        google_places_data = None

        # AI 완전 실패(ChatGPT + Gemini 모두 예외) 시 503 반환
        if _ai_exc and not ai_result and gemini_evidence_data is None:
            raise make_scan_error(
                classify_exception(_ai_exc),
                endpoint=_endpoint,
                biz_id=None,
                original_exc=_ai_exc,
            )
    else:
        # location_based: Gemini + 네이버(멀티쿼리) + 카카오
        from services.naver_visibility import get_naver_visibility_multi as _naver_multi
        from services.kakao_visibility import get_kakao_visibility
        from services.google_places_visibility import get_google_places_visibility

        # trial: 등록 키워드 최대 3개 + 카테고리 fallback → 최대 4개 병렬
        # normalize_category로 alias 정규화 후 한국어 변환 (e.g. "professional" → "photo" → "사진·영상")
        from services.keyword_taxonomy import normalize_category as _norm_cat
        _cat_canonical = _norm_cat(req.category)
        _cat_ko_fallback = _CATEGORY_KO.get(_cat_canonical, _CATEGORY_KO.get(req.category, req.category))
        _trial_multi_kws = list(dict.fromkeys(
            _trial_kw_list[:3] + [_cat_ko_fallback]
        ))[:4]
        # 경쟁사 검색 키워드: 단어형(공백 없음) 키워드 우선 사용
        # 우선순위: 1) 단어형 사용자 키워드 → 2) 가게명에서 음식 종류 추출 → 3) 업종 카테고리 fallback
        # 예) "대호흑돼지" + "단체 예약 가능" → "흑돼지" (가게명 힌트) → "창원 흑돼지" 검색
        _BIZ_NAME_FOOD_HINTS = [
            "흑돼지", "삼겹살", "항정살", "갈매기살", "목살", "갈비", "곱창", "막창", "대창",
            "순대", "국밥", "설렁탕", "곰탕", "냉면", "막국수", "칼국수", "수제비",
            "치킨", "피자", "파스타", "라멘", "초밥", "스시", "횟집", "회",
            "족발", "보쌈", "감자탕", "해물", "낙지", "꼼장어", "장어", "오리",
            "닭갈비", "불고기", "육회", "쭈꾸미", "오징어", "두부", "순두부",
        ]
        _name_hint = next(
            (p for p in _BIZ_NAME_FOOD_HINTS if req.business_name and p in req.business_name),
            "",
        )
        _comp_category_ko = next(
            (kw for kw in _trial_kw_list if " " not in kw and len(kw) >= 2),
            _name_hint or _cat_ko_fallback,
        )
        _gather_results = await asyncio.gather(
            scanner.scan_trial(_ai_queries, req.business_name, _nb_queries),
            _naver_multi(req.business_name, _trial_multi_kws, req.region or "", category_ko=_comp_category_ko),
            get_kakao_visibility(req.business_name, keyword_ko, req.region or ""),
            get_google_places_visibility(req.business_name, keyword_ko, req.region or ""),
            return_exceptions=True,
        )
        ai_result, naver_data, kakao_data, google_places_data = _gather_results
        if isinstance(google_places_data, Exception):
            _logger.warning("[scan/trial] google_places exception: %s", google_places_data)
            google_places_data = None
        gemini_evidence_data = None  # 체험에서 Gemini 미측정 (non_location 분기 주석 참조)
        # 동네 이름 질문 결과는 점수 계산 입력(ai_result)과 분리해 별도 필드로만 내보낸다(점수는 구 이름 결과 기준 유지)
        if isinstance(ai_result, dict):
            _nb_result = ai_result.pop("chatgpt_neighborhood", None)
        # AI가 추천한 가게가 네이버 지역검색에 실제 있는지 대조 (지어낸 이름 걸러내기)
        try:
            _tp = ((ai_result.get("chatgpt") or {}).get("top_places")) if isinstance(ai_result, dict) else None
            if _tp:
                await _verify_places_on_naver(_tp, req.region or "")
            _nbp = (_nb_result or {}).get("top_places")
            if _nbp:
                await _verify_places_on_naver(_nbp, req.region or "")
        except Exception as _vpe:
            _logger.warning(f"[scan/trial] top_places naver verify failed: {_vpe}")
        # 경쟁 가게별 블로그 건수 (막대 차트용) — 실패해도 체험 본 응답에는 영향 없음
        try:
            if isinstance(naver_data, dict) and naver_data.get("naver_competitors"):
                _ccounts, _my_blog_v = await asyncio.wait_for(
                    asyncio.gather(
                        _competitor_blog_counts(naver_data["naver_competitors"], req.business_name, req.region or ""),
                        _verified_blog_count(req.business_name, req.region or ""),
                    ),
                    timeout=12.0,
                )
                naver_data = {**naver_data, "competitor_blog_counts": _ccounts}
                if _my_blog_v is not None:
                    naver_data["blog_verified_my"] = _my_blog_v
        except Exception as _cbe:
            _logger.warning(f"[scan/trial] competitor blog counts failed: {_cbe}")
        _ai_exc_loc = ai_result if isinstance(ai_result, Exception) else None
        if isinstance(ai_result, Exception):
            _logger.warning("[scan/trial] location_based AI scan exception: %s", ai_result)
            ai_result = {}
        if isinstance(gemini_evidence_data, Exception):
            gemini_evidence_data = None
        if isinstance(naver_data, Exception):
            _logger.warning("[scan/trial] naver_visibility exception: %s", naver_data)
            naver_data = None
        if isinstance(kakao_data, Exception):
            _logger.warning("[scan/trial] kakao_visibility exception: %s", kakao_data)
            kakao_data = None

        # AI 완전 실패(ChatGPT + Gemini 모두 예외) 시 503 반환
        if _ai_exc_loc and not ai_result and gemini_evidence_data is None:
            raise make_scan_error(
                classify_exception(_ai_exc_loc),
                endpoint=_endpoint,
                original_exc=_ai_exc_loc,
            )

        website_data = None

        # 사용자 직접 체크 → Naver API 결과보다 우선 적용
        if req.is_smart_place is True and isinstance(naver_data, dict):
            naver_data = {**naver_data, "is_smart_place": True}
            _logger.debug(f"[trial] is_smart_place overridden by user input for '{req.business_name}'")

    # ── v3.3: naver_place_id가 있으면 스마트플레이스 자동 진단 ──────────────
    # 자동 진단 결과는 사용자 자가체크(req.has_faq/has_recent_post/has_intro/is_smart_place)를
    # **덮어쓴다** — 신뢰도 강화 1라운드의 핵심.
    smart_place_check_data: Optional[dict] = None
    # Local Search API가 place_id를 못 가져온 경우(체인점·신규 등록 가게 등) 모바일 검색 HTML로 2차 복구
    _place_id_recovered = False
    if not req.naver_place_id and req.business_name:
        _recovered = await _recover_naver_place_id(req.business_name, req.region or "")
        if _recovered:
            req.naver_place_id = _recovered
            _place_id_recovered = True
            _logger.info(
                f"[trial] naver_place_id recovered via m.search fallback: "
                f"name='{req.business_name}' place_id={_recovered}"
            )
    if req.naver_place_id:
        try:
            from services.smart_place_auto_check import auto_check_smart_place
            smart_place_check_data = await auto_check_smart_place(req.naver_place_id)
            if smart_place_check_data and not smart_place_check_data.get("error"):
                # 스코어 엔진에 전달할 biz_ctx에 자동 진단 결과 반영
                req.is_smart_place = bool(smart_place_check_data.get("is_smart_place"))
                req.has_faq        = bool(smart_place_check_data.get("has_faq"))
                _v_hr = smart_place_check_data.get("has_recent_post")
                req.has_recent_post = bool(_v_hr) if _v_hr is not None else req.has_recent_post
                _v_hi = smart_place_check_data.get("has_intro")
                req.has_intro = bool(_v_hi) if _v_hi is not None else req.has_intro
                # naver_data의 is_smart_place도 자동 진단 값으로 동기화
                if isinstance(naver_data, dict):
                    naver_data = {**naver_data, "is_smart_place": req.is_smart_place}
                _logger.info(
                    f"[trial] smart_place_auto_check: place_id={req.naver_place_id} "
                    f"is_smart_place={req.is_smart_place} has_faq={req.has_faq} "
                    f"has_recent_post={req.has_recent_post} has_intro={req.has_intro} "
                    f"has_reservation={smart_place_check_data.get('has_reservation')} "
                    f"photo_count={smart_place_check_data.get('photo_count', 0)}"
                )
            else:
                _logger.warning(
                    f"[trial] smart_place_auto_check failed: place_id={req.naver_place_id} "
                    f"error={smart_place_check_data.get('error') if smart_place_check_data else 'unknown'}"
                )
        except Exception as e:
            _logger.warning(f"[trial] smart_place_auto_check exception: {e}")
            smart_place_check_data = None

    # 카카오 결과 병합 (채널 점수 계산용)
    combined_result = {**ai_result}
    # trial Gemini 10회 evidence → 점수 계산 및 breakdown.exposure_freq에 반영
    # gemini_evidence_data는 exposure_freq/sample_size 필드를 포함하므로 calc_multi_ai_exposure 호환
    if gemini_evidence_data and isinstance(gemini_evidence_data, dict):
        combined_result["gemini"] = gemini_evidence_data
    if kakao_data:
        combined_result["kakao"] = kakao_data
    if website_data:
        combined_result["website_check"] = website_data

    biz_ctx = {
        "category": req.category or "",   # dual_track_ratio 업종 비율 계산에 필요
        "business_type": req.business_type or "location_based",
        "website_url": req.website_url,
        "has_faq": req.has_faq,
        "has_recent_post": req.has_recent_post,
        "has_intro": req.has_intro,
        "review_text": req.review_text or "",
        "description": getattr(req, "description", None) or "",
        "is_franchise": bool(getattr(req, "is_franchise", False)),
    }
    score = calculate_score(
        combined_result,
        biz=biz_ctx,
        naver_data=naver_data or {"blog_checked": False},   # 가시성 조회 실패는 블로그 "모름"(0건 아님)
        context=req.business_type or "location_based",
    )

    # 이메일 수집 (대기자 명단)
    if req.email:
        try:
            supabase = get_client()
            await execute(
                supabase.table("waitlist").upsert(
                    {"email": req.email, "business_name": req.business_name, "category": req.category}
                )
            )
        except Exception as e:
            # 이메일 마스킹: 개인정보 로그 노출 방지
            _email = req.email or ""
            _parts = _email.split("@")
            _masked = (_email[:3] + "***@" + _parts[1]) if len(_parts) == 2 and len(_parts[0]) > 3 else "***"
            _logger.warning(f"Waitlist upsert failed for {_masked}: {e}")

    # ── v3.3-fix: place_match 객체 빌드 (임의 매칭 금지) ─────────────────
    # 원칙: 사용자가 명시적으로 검색 후보를 선택한 경우(req.place_match)에만 채운다.
    # naver_competitors에서 my_rank 기반 자동 매칭은 금지 (전혀 다른 가게 표시 위험).
    # req.place_match가 없으면 응답 place_match도 None → 프론트에서 카드 자체 미렌더링.
    place_match_data: Optional[dict] = None
    # 복구된 place_id가 있고 사용자가 후보 미선택 상태라면 최소 정보로 place_match 구성
    if _place_id_recovered and req.naver_place_id and not (isinstance(req.place_match, dict) and req.place_match):
        place_match_data = {
            "name":             req.business_name,
            "address":          "",
            "phone":            None,
            "rating":           None,
            "review_count":     None,
            "category":         req.category or "",
            "business_status":  None,
            "naver_place_id":   req.naver_place_id,
            "naver_place_url":  f"https://map.naver.com/p/entry/place/{req.naver_place_id}",
            "recovered":        True,
        }
    if isinstance(req.place_match, dict) and req.place_match:
        _pm = req.place_match
        _pid = (_pm.get("naver_place_id") or req.naver_place_id or "").strip()
        _link = _pm.get("naver_place_url") or (
            f"https://map.naver.com/p/entry/place/{_pid}" if _pid else ""
        )
        place_match_data = {
            "name":             _pm.get("title") or _pm.get("name") or "",
            "address":          _pm.get("address") or "",
            "phone":            _pm.get("phone") or _pm.get("telephone") or None,
            "rating":           None,
            "review_count":     None,
            "category":         _pm.get("category") or "",
            "business_status":  None,
            "naver_place_id":   _pid,
            "naver_place_url":  _link,
        }
        _logger.info(
            f"[trial] place_match from user selection: name='{place_match_data['name']}' "
            f"place_id={_pid or '(none)'}"
        )

    # ── v3.4: Gemini 10회 evidence → ai_evidence 응답 객체 빌드 ─────────
    ai_evidence_data = _build_trial_ai_evidence(gemini_evidence_data, query)

    # ── v3.6: trial_id 사전 생성 (응답 + claim 깔때기 매칭용)
    trial_id = str(uuid.uuid4())

    # trial_scans DB 저장 (백그라운드)
    async def _save():
        try:
            ip = _get_client_ip(request)
            ip_hash = hashlib.sha256(ip.encode()).hexdigest()[:16]
            naver = naver_data or {}
            kakao = kakao_data or {}
            ai_mentioned = bool(ai_result.get("chatgpt", {}).get("mentioned"))
            supabase = get_client()
            await execute(supabase.table("trial_scans").insert({
                "id": trial_id,
                "business_name": req.business_name,
                "category": req.category,
                "region": req.region,
                "keyword": keyword_ko,
                "email": req.email,
                "is_smart_place": naver.get("is_smart_place"),
                "is_franchise": bool(getattr(req, "is_franchise", False)),
                "naver_rank": naver.get("my_rank"),
                "blog_mentions": naver.get("blog_mentions"),
                "search_query": naver.get("search_query") or query,
                "naver_competitors": naver.get("naver_competitors"),
                "top_competitor_name": naver.get("top_competitor_name"),
                "top_competitor_blog_count": naver.get("top_competitor_blog_count"),
                "kakao_rank": kakao.get("my_rank"),
                "is_on_kakao": kakao.get("is_on_kakao"),
                "kakao_competitors": kakao.get("kakao_competitors"),
                "ai_mentioned": ai_mentioned,
                "total_score": score.get("total_score"),
                "grade": score.get("grade"),
                "score_breakdown": score.get("breakdown"),
                "ip_hash": ip_hash,
                # v3.0 듀얼트랙 필드
                "track1_score": score.get("track1_score"),
                "track2_score": score.get("track2_score"),
                "unified_score": score.get("unified_score"),
                "naver_weight": score.get("naver_weight"),
                "global_weight": score.get("global_weight"),
                "growth_stage": score.get("growth_stage"),
                # top_missing_keywords는 score dict에 없고 별도 로컬 변수 — 클로저로 접근
                "top_missing_keywords": (top_missing_keywords if isinstance(top_missing_keywords, list) else []),
                "keyword_coverage": score.get("breakdown", {}).get("keyword_gap_score", 0.0) / 100,
                "naver_result": naver if isinstance(naver, dict) and naver else None,
                "kakao_result": kakao if isinstance(kakao, dict) and kakao else None,
                "website_check_result": website_data if isinstance(website_data, dict) else None,
                # trial_scans.smart_place_completeness는 INTEGER 컬럼(supabase_schema.sql) — 점수 엔진이
                # 9.0 같은 실수를 주면 PostgREST가 22P02(invalid input syntax for type integer: "9.0")로
                # insert 전체를 거부해 체험 결과가 저장되지 않고 즉시 이메일도 발송되지 않았다(2026-09-28 발견).
                "smart_place_completeness": _to_int_or_none(score.get("breakdown", {}).get("smart_place_completeness")),
                # smart_place_auto_check 실측값 우선 (req는 자동진단 결과로 이미 업데이트됨)
                "has_faq": getattr(req, "has_faq", None),
                "has_recent_post": getattr(req, "has_recent_post", None),
                "has_intro": getattr(req, "has_intro", None),
                # v3.3 — 트라이얼 신뢰도 강화 (place 매칭 + 자동 진단)
                "place_data": place_match_data,
                "smart_place_check": smart_place_check_data,
                # v3.4 — 트라이얼 신뢰도 강화 2라운드 (Gemini 10회 evidence)
                "ai_evidence": ai_evidence_data,
            }))
            # 스캔 완료 즉시 1회 이메일 발송
            if req.email:
                try:
                    from services.email_sender import send_trial_followup as _send_result_email
                    await _send_result_email(
                        email=req.email,
                        business_name=req.business_name or "",
                        category=req.category or "",
                        region=req.region or "",
                        score=float(score.get("total_score") or 0),
                        day=1,
                        naver_rank=naver.get("my_rank"),
                        blog_mentions=naver.get("blog_mentions"),
                        top_competitor_name=naver.get("top_competitor_name"),
                        ai_mentioned=ai_mentioned,
                        top_missing_keywords=top_missing_keywords if isinstance(top_missing_keywords, list) else [],
                        has_recent_post=getattr(req, "has_recent_post", None),
                        has_intro=getattr(req, "has_intro", None),
                        track1_score=score.get("track1_score"),
                        track2_score=score.get("track2_score"),
                        growth_stage=score.get("growth_stage"),
                        smart_place_completeness=score.get("breakdown", {}).get("smart_place_completeness"),
                        place_measured=bool(smart_place_check_data and not smart_place_check_data.get("error")),
                    )
                except Exception as _e:
                    _logger.warning(f"trial 즉시 이메일 발송 실패: {_e}")
        except Exception as e:
            _logger.warning(f"trial_scans save failed: {e}")

        # scan_analytics 저장 (익명화 통계)
        try:
            platform_mentioned = {
                "ChatGPT": bool((ai_result.get("chatgpt") or {}).get("mentioned"))
            }
            await execute(supabase.table("scan_analytics").insert({
                "scan_type": "trial",
                "category": req.category,
                "region": req.region,
                "track1_score": score.get("track1_score"),
                "track2_score": score.get("track2_score"),
                "unified_score": score.get("unified_score"),
                "naver_weight": score.get("naver_weight"),
                "global_weight": score.get("global_weight"),
                "growth_stage": score.get("growth_stage"),
                "top_missing_keywords": score.get("top_missing_keywords") or [],
                "keyword_coverage": score.get("breakdown", {}).get("keyword_gap_score", 0.0) / 100,
                "platform_mentioned": platform_mentioned,
                "smart_place_score": _int_or_none(score.get("breakdown", {}).get("smart_place_completeness")),
            }))
        except Exception as e:
            _logger.warning(f"scan_analytics insert failed (trial): {e}")
    bg.add_task(_save)

    competitors = ai_result.get("chatgpt", {}).get("competitors", [])

    # ── v3.0 필드: 키워드 갭 + 성장 단계를 최상위 응답에 노출 ──────────────
    # 성장 단계 전체 객체 빌드 (trial 체크박스 반영)
    try:
        from services.gap_analyzer import _build_growth_stage as _bgs
        _biz_data_stage = {
            "is_smart_place": True,
            "review_count": 1 if (req.review_text and req.review_text.strip()) else 0,
            "has_faq": req.has_faq,
            "has_intro": req.has_intro,
            "has_recent_post": req.has_recent_post,
        }
        _gs_obj = _bgs(
            total_score=score.get("unified_score") or score.get("total_score") or 0,
            track1_score=score.get("track1_score"),
            biz_data=_biz_data_stage,
        )
        _growth_stage_full = _gs_obj.model_dump()
    except Exception as _gse:
        _logger.warning(f"trial growth_stage build failed: {_gse}")
        _growth_stage_full = None

    _intro_analyzed: bool = False  # 소개글 분석 여부 — try 블록 전 초기화 (except/응답 참조용)
    try:
        from services.keyword_taxonomy import get_all_keywords_flat, analyze_keyword_coverage, _CATEGORY_ALIASES
        import re as _re

        # 카테고리 정확도 보정: 사용자 선택 서비스 태그에서 더 정확한 업종 유추
        _tag_hints = [t.lower().replace(" ", "") for t in (_trial_kw_list or []) + [keyword_ko]]
        _inferred_cat = _CATEGORY_ALIASES.get((req.category or "").lower(), None)
        if not _inferred_cat or _inferred_cat == "restaurant":
            # 서비스 태그로 재추론 — "웨딩스냅"→photo, "영상"→video 등
            for _hint in _tag_hints:
                _alt = _CATEGORY_ALIASES.get(_hint)
                if _alt and _alt != "restaurant":
                    _inferred_cat = _alt
                    break
        _effective_cat = _inferred_cat or "restaurant"

        all_kws = get_all_keywords_flat(_effective_cat)

        # 소개글 텍스트 수집 — 4계층 폴백
        # 1순위: 스마트플레이스 크롤링 결과 (smart_place_check_data)
        # 2순위: req.description (trial 폼 사업 설명)
        # 3순위: req.review_text (사용자 수동 입력 리뷰)
        # 4순위: 없음 (evidence only)
        _intro_text_raw: str = ""
        _intro_analyzed: bool = False  # 소개글 실제 분석 여부 플래그
        if smart_place_check_data and smart_place_check_data.get("intro_text"):
            _intro_text_raw = smart_place_check_data["intro_text"]
            _intro_analyzed = True
        elif getattr(req, "description", None) and str(req.description).strip():
            _intro_text_raw = str(req.description).strip()
            _intro_analyzed = True
        elif req.review_text and req.review_text.strip():
            _intro_text_raw = req.review_text.strip()
            # review_text는 소개글이 아니므로 intro_analyzed=False 유지

        # review_text를 문장 단위로 분리해 발췌문 리스트 생성 (cold start 방지)
        _review_excerpts: list = []
        # 소개글 텍스트를 covered 분석에 포함 (가장 중요한 신호)
        if _intro_text_raw:
            _intro_sentences = _re.split(r"[.\n!?]+", _intro_text_raw)
            _review_excerpts.extend([s.strip() for s in _intro_sentences if len(s.strip()) > 5])
        # 리뷰 텍스트가 별도로 있으면 추가 (소개글과 중복 허용)
        if req.review_text and req.review_text.strip() and req.review_text.strip() != _intro_text_raw:
            _sentences = _re.split(r"[.\n!?]+", req.review_text)
            _review_excerpts.extend([s.strip() for s in _sentences if len(s.strip()) > 5])
        # 사용자가 선택/직접 입력한 키워드는 가게가 보유한 핵심 강점 키워드로 간주
        # → 분석 시 covered로 인식되도록 review_excerpts 끝에 합류 (cold start 시 유일한 신호)
        _user_keyword_evidence: list[str] = []
        if _trial_kw_list:
            _user_keyword_evidence.extend(_trial_kw_list)
        if req.keyword and req.keyword.strip():
            _user_keyword_evidence.append(req.keyword.strip())
        if _user_keyword_evidence:
            _review_excerpts.append(" ".join(_user_keyword_evidence))
        kw_analysis = analyze_keyword_coverage(
            _effective_cat,
            _review_excerpts,
            business_keywords=_user_keyword_evidence or None,
        )
        # 사용자 입력 태그 기반 관련도 정렬: 태그와 문자 겹치는 키워드 우선
        _all_missing = kw_analysis.get("missing", all_kws[:8])
        if _user_keyword_evidence and _all_missing:
            def _kw_relevance(kw: str) -> int:
                for tag in _user_keyword_evidence:
                    if tag in kw or kw in tag:
                        return 2
                    if len(tag) >= 2 and any(tag[i:i+2] in kw for i in range(len(tag)-1)):
                        return 1
                return 0
            _all_missing = sorted(_all_missing, key=_kw_relevance, reverse=True)

        # 키워드 → 서브카테고리·weight 메타 빌드 (추천 근거 표시용)
        # KEYWORD_TAXONOMY를 직접 조회하지 않고, 동일 모듈의 industry dict를 활용
        try:
            from services.keyword_taxonomy import KEYWORD_TAXONOMY as _TAXONOMY
            _industry = _TAXONOMY.get(_effective_cat, _TAXONOMY.get("restaurant", {}))
        except Exception as _e:
            _logger.warning(f"[scan] KEYWORD_TAXONOMY import failed — {_e}")
            _industry = {}
        _kw_to_meta: dict[str, dict] = {}
        for _sub_name, _sub_data in (_industry or {}).items():
            _sub_weight = _sub_data.get("weight", 0)
            for _kw in _sub_data.get("keywords", []):
                if _kw not in _kw_to_meta:
                    _kw_to_meta[_kw] = {
                        "subcategory": _sub_name,
                        "weight": _sub_weight,
                        "source": "업종_표준",
                    }

        # 다양성 보강: 사용자 신호 없을 때 weight 1·2순위 서브카테고리에서 골고루 추출
        # → 동일 카테고리(예: 단체모임)만으로 8개가 채워지는 편향 방지
        if not _user_keyword_evidence and _all_missing and _industry:
            _by_subcat: dict[str, list[str]] = {}
            for _kw in _all_missing:
                _sub = _kw_to_meta.get(_kw, {}).get("subcategory", "_etc")
                _by_subcat.setdefault(_sub, []).append(_kw)
            # weight 내림차순으로 서브카테고리 순회하며 1개씩 round-robin
            _sorted_subs = sorted(
                _by_subcat.keys(),
                key=lambda s: _industry.get(s, {}).get("weight", 0),
                reverse=True,
            )
            _diversified: list[str] = []
            _max_rounds = max((len(v) for v in _by_subcat.values()), default=0)
            for _round in range(_max_rounds):
                for _sub in _sorted_subs:
                    _lst = _by_subcat.get(_sub) or []
                    if _round < len(_lst):
                        _diversified.append(_lst[_round])
                if len(_diversified) >= 8:
                    break
            if _diversified:
                _all_missing = _diversified

        # 서브카테고리별 최대 2개 제한 — 동일 카테고리 편향 방지
        # _etc(taxonomy 미등록 커스텀 키워드)는 제한 없이 통과
        _subcat_count: dict[str, int] = {}
        _capped: list[str] = []
        for _kw in _all_missing:
            _sub = _kw_to_meta.get(_kw, {}).get("subcategory", "_etc")
            if _sub == "_etc" or _subcat_count.get(_sub, 0) < 2:
                _capped.append(_kw)
                if _sub != "_etc":
                    _subcat_count[_sub] = _subcat_count.get(_sub, 0) + 1
        _all_missing = _capped

        # 사업장명 기반 안전 필터: 빵/제과류 업체에 공간·뷰 관련 키워드 제거
        # taxonomy alias가 잘못 분류됐을 때 최후 방어선
        _BAKERY_NAME_SIGNALS = {"빵", "제과", "베이커리", "케이크", "마카롱", "스콘", "타르트", "크루아상"}
        _VENUE_AMBIANCE_KWS = {"뷰 좋음", "루프탑 있음", "야외석 있음", "인스타 감성", "포토존", "루프탑"}
        _biz_lower = (req.business_name or "").replace(" ", "")
        if any(s in _biz_lower for s in _BAKERY_NAME_SIGNALS):
            _all_missing = [kw for kw in _all_missing if kw not in _VENUE_AMBIANCE_KWS]

        top_missing_keywords = _all_missing[:8]
        pioneer_keywords = kw_analysis.get("pioneer", [])[:2]
        # 응답에 함께 내려보낼 키워드 메타 (해당 키워드만)
        keyword_meta = {
            kw: _kw_to_meta[kw] for kw in top_missing_keywords if kw in _kw_to_meta
        }
    except Exception as _e:
        _logger.warning(f"trial keyword analysis failed: {_e}")
        top_missing_keywords = []
        pioneer_keywords = []
        keyword_meta = {}
        _intro_analyzed = False  # 예외 시 False 확정


    # 추천 키워드의 월간 검색량(네이버 검색광고 키워드도구, 7일 DB 캐시) — "왜 이 키워드인가"의 실측 근거.
    # 키 미설정·API 오류·타임아웃이면 빈 dict(그레이스풀 — 있는 값만 표시, 없는 값은 만들지 않는다).
    keyword_volumes: dict = {}
    if top_missing_keywords:
        try:
            from services.naver_searchad import get_searchad_client
            _vols = await asyncio.wait_for(
                get_searchad_client().get_volumes_with_cache(
                    list(top_missing_keywords[:8]), req.category or "", get_client()
                ),
                timeout=8.0,
            )
            # 검색광고 키워드도구는 요청 키워드 외 연관 키워드 수백 개도 함께 반환한다 — 요청한 것만 담는다.
            # 값 0은 "월 10회 미만"(API가 '< 10' 문자열을 주면 0으로 파싱) 또는 측정 불가를 뜻한다.
            for _kw in list(top_missing_keywords[:8]):
                _mt = ((_vols or {}).get(_kw) or {}).get("monthly_total")
                if isinstance(_mt, (int, float)) and not isinstance(_mt, bool):
                    keyword_volumes[_kw] = int(_mt)
        except Exception as _kve:
            _logger.warning(f"[scan/trial] keyword volumes failed: {_kve}")

    # FAQ 복사 텍스트 -- 업종 1순위 키워드 기반 기본 템플릿
    # kw1은 top_missing_keywords(갭분석상 "미보유 추정" 키워드) — "전문으로 합니다"/"강점으로 하고 있습니다"처럼
    # 단정 서술하면 사실 지어내기가 된다(2026-07-08 guide_generator intro 사고와 동일 계열, 2026-08-22 발견·수정).
    # 프론트 TodayOneAction.tsx의 안전한 fallback 문구(안내드립니다 톤)와 동일한 원칙으로 맞춤.
    faq_copy_text = ""
    if top_missing_keywords:
        kw1 = top_missing_keywords[0]
        biz_nm = req.business_name
        q_line = "Q: " + kw1 + "에 대해 궁금한 점이 있어요."
        # 2026-09-28: 내용 없는 "안내드립니다" 문구 대신 [ ] 빈칸으로 사장님이 실제 특징을 채우게 함
        # (미보유 추정 키워드를 단정 서술하지 않으면서 붙여넣기 즉시 쓸 수 있는 형태)
        a_line = "A: 저희 " + biz_nm + _josa(biz_nm, ("은", "는")) + " [" + kw1 + " 관련 실제 특징을 입력하세요]. 자세한 내용은 방문하시거나 문의해 주세요."
        faq_copy_text = q_line + "\n" + a_line

    # 리뷰 요청 메시지 생성 (briefing_engine 모듈 함수 직접 사용)
    review_copy_text = ""
    try:
        from services.briefing_engine import _make_review_response_content
        _review_kws = list(top_missing_keywords[:2]) if top_missing_keywords else []
        review_copy_text = _make_review_response_content(
            target_keywords=_review_kws,
            business_name=req.business_name,
            category=req.category or "restaurant",
        )
    except Exception as _rce:
        _logger.warning(f"trial review_copy_text build failed: {_rce}")

    # 측정 쿼리 리스트 — trial: 실제 사용 1개 + 구독 변형 미리보기 포함
    _trial_scan_queries = _build_ai_scan_queries(req.region or "", keyword_ko)

    # 응답용 블로그 수치 — 가게 이름이 제목·요약에 실제 나온 글 수(`_verified_blog_count`)로 표시한다.
    # 네이버 블로그 검색 total은 흔한 단어 이름에서 무관한 글이 섞여 과대집계된다(실측 "안민 중동" 2,336건 → 실제 1건).
    # 점수 계산·DB 저장은 기존 API total 그대로 두고(유료 스캔과 기준 통일), 화면 표시값만 바꾼다.
    _naver_resp = naver_data
    try:
        if isinstance(naver_data, dict) and isinstance(naver_data.get("blog_verified_my"), dict):
            _bv = naver_data["blog_verified_my"]
            _cc = [c for c in (naver_data.get("competitor_blog_counts") or []) if isinstance(c, dict)]
            _top_v = max(_cc, key=lambda c: c.get("count", 0)) if _cc else None
            _naver_resp = {
                **naver_data,
                "blog_mentions": _bv["count"],
                "blog_mentions_api_total": naver_data.get("blog_mentions"),
                "top_competitor_name": _top_v["name"] if _top_v else None,
                "top_competitor_blog_count": _top_v["count"] if _top_v else 0,
                "top_competitor_by_local_rank": naver_data.get("top_competitor_name"),
                "blog_count_method": "name_in_title_or_snippet_top100",
            }
    except Exception as _nre:
        _logger.warning(f"[scan/trial] verified blog display override failed: {_nre}")
        _naver_resp = naver_data

    return {
        # v3.6: trial_id (claim 깔때기에서 사용)
        "trial_id": trial_id,
        # 측정 시각(UTC) — 결과는 브라우저에 저장됐다가 다시 보일 수 있어 화면에 "언제 잰 값인지"를 보여 준다(2026-12-02)
        "measured_at": datetime.now(timezone.utc).isoformat(),
        # v3.0 핵심 필드 (프론트엔드 trial/page.tsx에서 직접 참조)
        "track1_score": score.get("track1_score"),
        "track2_score": score.get("track2_score"),
        "unified_score": score.get("unified_score"),
        "naver_weight": score.get("naver_weight"),
        "global_weight": score.get("global_weight"),
        # growth_stage: GrowthStage 객체 전체 반환 (trial/page.tsx에서 stage_label, focus_message 등 직접 사용)
        "growth_stage": _growth_stage_full if _growth_stage_full else score.get("growth_stage"),
        "growth_stage_label": (_growth_stage_full or {}).get("stage_label") or score.get("growth_stage_label"),
        "top_missing_keywords": top_missing_keywords,
        "keyword_meta": keyword_meta,
        "keyword_volumes": keyword_volumes,
        "pioneer_keywords": pioneer_keywords,
        "intro_analyzed": _intro_analyzed,
        "faq_copy_text": faq_copy_text,
        "review_copy_text": review_copy_text,
        # AI 플랫폼별 결과 (프론트엔드 플랫폼 카드에서 직접 참조)
        "chatgpt_result": compact_for_storage(ai_result.get("chatgpt")),
        # 동네·역 이름으로 물은 ChatGPT 결과(없으면 null) — 구 이름 결과와 나란히 보여 주기 위한 별도 필드
        "chatgpt_neighborhood": ({**compact_for_storage(_nb_result), "neighborhood": _nb} if _nb_result else None),
        # 기존 필드 (하위호환)
        "score": score,
        "result": ai_result,
        "query": query,
        "competitors": competitors,
        "naver": _naver_resp,
        "keyword_ranks": (naver_data or {}).get("keyword_ranks", []),
        # 키워드별 블로그 비교는 API total(따옴표 무시로 과대집계, 위 _verified_blog_count 주석 참조) 기반이라
        # 이름이 검증된 수치로 바뀐 체험 화면에서는 내보내지 않는다(검증 안 된 수치를 "실측"으로 보여주지 않음).
        "keyword_blog_comparison": (
            [] if (_naver_resp is not naver_data)
            else (naver_data or {}).get("keyword_blog_comparison", [])
        ),
        "kakao": kakao_data,
        # 구글 지도 상위 10곳 노출·평점·리뷰 수(체험 전용, 점수에는 반영하지 않음)
        "google_places": google_places_data,
        "website_health": website_data,
        "context": req.business_type or "location_based",
        # v3.3 — 신뢰도 강화 1라운드 (둘 다 nullable)
        "place_match": place_match_data,
        "smart_place_check": smart_place_check_data,
        # v3.4 — 신뢰도 강화 2라운드 (Gemini 10회 AI 응답 evidence, nullable)
        "ai_evidence": ai_evidence_data,
        # gemini_result: 프론트엔드 ScanConclusionCard가 읽는 키 (gemini_evidence_data 직접 전달)
        "gemini_result": gemini_evidence_data,
        "scan_queries": _trial_scan_queries,
        "message": "무료 원샷 체험 결과입니다. 100회 측정 전체 분석은 구독 후 이용 가능합니다.",
    }


class _TrialEmailRequest(BaseModel):
    email: str = Field(..., max_length=200)


@router.post("/trial/{trial_id}/save-email")
async def trial_save_email(trial_id: str, req: _TrialEmailRequest, request: Request):
    """무료 체험 결과 이메일 저장 — 개선 플랜 발송 + 14일 후 재측정 링크용"""
    import re
    if not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', req.email):
        raise HTTPException(status_code=400, detail="이메일 형식이 올바르지 않습니다")
    try:
        supabase = get_client()
        res = await execute(
            supabase.table("trial_scans")
            .select(
                "id, email, business_name, category, region, total_score, unified_score, naver_rank, "
                "blog_mentions, top_competitor_name, ai_mentioned, top_missing_keywords, has_recent_post, "
                "has_intro, track1_score, track2_score, growth_stage, smart_place_completeness, smart_place_check"
            )
            .eq("id", trial_id)
            .limit(1)
        )
        if not (res and res.data):
            raise HTTPException(status_code=404, detail="체험 결과를 찾을 수 없습니다")
        row = res.data[0]
        first_email = not row.get("email")
        await execute(
            supabase.table("trial_scans").update({"email": req.email}).eq("id", trial_id)
        )
        # 결과 요약 메일은 체험당 최초 이메일 등록 때만 1회 발송 (엔드포인트 반복 호출로 임의 주소에 메일을 보내는 남용 차단)
        sent = False
        if first_email:
            try:
                from services.email_sender import send_trial_followup as _send_result_email
                _spc = row.get("smart_place_check")
                sent = await _send_result_email(
                    email=req.email,
                    business_name=row.get("business_name") or "",
                    category=row.get("category") or "",
                    region=row.get("region") or "",
                    score=float(row.get("unified_score") or row.get("total_score") or 0),
                    day=1,
                    naver_rank=row.get("naver_rank"),
                    blog_mentions=row.get("blog_mentions"),
                    top_competitor_name=row.get("top_competitor_name"),
                    ai_mentioned=row.get("ai_mentioned"),
                    top_missing_keywords=row.get("top_missing_keywords") or [],
                    has_recent_post=row.get("has_recent_post"),
                    has_intro=row.get("has_intro"),
                    track1_score=row.get("track1_score"),
                    track2_score=row.get("track2_score"),
                    growth_stage=row.get("growth_stage"),
                    smart_place_completeness=row.get("smart_place_completeness"),
                    place_measured=bool(isinstance(_spc, dict) and _spc and not _spc.get("error")),
                )
            except Exception as _e:
                _logger.warning("trial_save_email 결과 메일 발송 실패 trial_id=%s: %s", trial_id, _e)
        return {"ok": True, "sent": bool(sent)}
    except HTTPException:
        raise
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning("trial_save_email error trial_id=%s: %s", trial_id, e)
        raise HTTPException(status_code=500, detail="저장 중 오류가 발생했습니다")


def _is_full_scan_plan(plan: str) -> bool:
    """수동 스캔은 전 플랜 quick scan으로 통일 (자동 스캔만 full)
    biz 정책 변경: 수동 스캔은 quick scan, 자동 스캔(scheduler)만 full scan 유지
    """
    return False  # 수동 스캔은 전 플랜 quick scan으로 통일


async def _get_user_plan(user_id: str, supabase) -> str:
    """사용자 구독 플랜 조회 — middleware.plan_gate.get_user_plan()에 위임.
    해지(cancelled) 후 end_at 이전 잔여기간에도 기존 플랜을 유지하는 로직을 이 파일에서
    직접 중복 구현하지 않고 단일 소스를 그대로 재사용한다(2026-07-06 competitor.py와 동일 원칙)."""
    from middleware.plan_gate import get_user_plan
    return await get_user_plan(user_id, supabase)


# ── Basic 1회 무료 체험 (회원가입 후 결제 없이 Full Scan + 가이드 1회) ─────────
class BasicTrialRequest(BaseModel):
    business_id: str


@router.get("/basic-trial/status")
async def get_basic_trial_status(user=Depends(get_current_user)):
    """Basic 체험 사용 가능 여부 조회.
    활성 구독자는 정식 API 사용 경로가 있으므로 can_use=False 반환.
    """
    supabase = get_client()
    user_id = str(user["id"])

    prof, sub = await asyncio.gather(
        execute(
            supabase.table("profiles")
            .select("basic_trial_used, basic_trial_used_at, basic_trial_business_id")
            .eq("user_id", user_id)
            .maybe_single()
        ),
        execute(
            supabase.table("subscriptions")
            .select("status")
            .eq("user_id", user_id)
            .in_("status", ["active", "grace_period"])
            .maybe_single()
        ),
    )
    prof_data = prof.data if (prof and prof.data) else {}
    used = bool(prof_data.get("basic_trial_used"))
    used_at = prof_data.get("basic_trial_used_at")
    has_active_subscription = bool(sub and sub.data)

    # 백그라운드 실행 상태(진행 중·완료·오류) — 끝난 지 오래된 정보는 정리한다
    import time as _time
    _now = _time.time()
    for _uid in [k for k, v in _basic_trial_runs.items() if v.get("status") != "running" and _now - v.get("finished_at", _now) > _BASIC_TRIAL_RUN_TTL_SEC]:
        _basic_trial_runs.pop(_uid, None)
    _run = _basic_trial_runs.get(user_id)
    run_info = ({"status": _run["status"], "scan_id": _run.get("scan_id"), "elapsed_sec": int(_now - _run["started_at"]), "error": _run.get("error")}
                if _run else None)

    # 중단 감지: 체험을 시작했다고 기록돼 있는데 실행 정보도 결과도 없으면(서버가 측정 도중 재시작) 체험을 되돌려 다시 시도할 수 있게 한다
    interrupted = False
    if used and not _run and used_at and not has_active_subscription:
        try:
            from datetime import datetime as _dt, timezone as _tz
            _started = _dt.fromisoformat(str(used_at).replace("Z", "+00:00"))
            if _started.tzinfo is None:
                _started = _started.replace(tzinfo=_tz.utc)
            _age = (_dt.now(_tz.utc) - _started).total_seconds()
            _biz = prof_data.get("basic_trial_business_id")
            if _biz and 0 <= _age <= _BASIC_TRIAL_INTERRUPT_WINDOW_SEC:
                _has_scan = await execute(
                    supabase.table("scan_results").select("id").eq("business_id", _biz).gte("scanned_at", _started.isoformat()).limit(1)
                )
                if not (_has_scan and _has_scan.data):
                    await execute(supabase.table("profiles").update({
                        "basic_trial_used": False, "basic_trial_used_at": None, "basic_trial_business_id": None,
                    }).eq("user_id", user_id))
                    interrupted, used = True, False
        except Exception as _ie:
            _logger.warning(f"basic_trial interrupted check failed user={user_id}: {_ie}")

    return {
        "used": used,
        "used_at": None if interrupted else used_at,
        "can_use": (not used) and (not has_active_subscription),
        "has_active_subscription": has_active_subscription,
        "run": run_info,
        "interrupted": interrupted,
    }


@router.post("/basic-trial")
async def run_basic_trial(req: BasicTrialRequest, user=Depends(get_current_user)):
    """Basic 1회 무료 Full Scan 체험 (백그라운드 실행 — 즉시 응답하고 진행은 /basic-trial/status로 조회, 보통 5분 안팎 — 2026-11-04 실측 296·311초. 가이드는 그 뒤 3~4분 더).

    - 활성 구독자 차단 (정식 API 경로 사용 유도)
    - profiles.basic_trial_used=True 이면 차단
    - business_id 소유권 검증
    - 동시 요청 방지 (scan_key 기반 409)
    - 내부적으로 _run_full_scan() 재사용 → DB 저장·가이드 자동생성까지 완료
    - rate_limit / manual_scan_daily 체크 우회 (체험은 별도 카운터)
    """
    from services.playwright_slot import mark_interactive
    mark_interactive()   # 가입자가 한 요청 안에서 기다리는 첫 측정 — Playwright 대기에 상한(15초)을 두고 정기 배치는 양보한다
    supabase = get_client()
    user_id = str(user["id"])
    biz_id = req.business_id

    # 활성 구독자 차단
    sub = await execute(
        supabase.table("subscriptions")
        .select("status")
        .eq("user_id", user_id)
        .in_("status", ["active", "grace_period"])
        .maybe_single()
    )
    if sub and sub.data:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "ALREADY_SUBSCRIBED",
                "message": "이미 구독 중입니다. 정상 측정 기능을 사용하세요.",
            },
        )

    # 체험 이미 사용 여부
    prof = await execute(
        supabase.table("profiles")
        .select("basic_trial_used")
        .eq("user_id", user_id)
        .maybe_single()
    )
    if prof and prof.data and prof.data.get("basic_trial_used"):
        raise HTTPException(
            status_code=403,
            detail={
                "code": "BASIC_TRIAL_USED",
                "message": "Basic 무료 체험을 이미 사용했습니다. 구독 후 이용하세요.",
                "upgrade_url": "/pricing",
            },
        )

    # 소유권 검증 + 사업장 정보 조회
    biz = (await execute(
        supabase.table("businesses")
        .select("id, name, category, region, keywords")
        .eq("id", biz_id)
        .eq("user_id", user_id)
        .maybe_single()
    )).data
    if not biz:
        raise HTTPException(status_code=404, detail="사업장을 찾을 수 없습니다")

    # 탈퇴 후 재가입으로 무료 체험(네이버·AI 호출 비용)을 반복하는 것 방지 — 같은 사업장·이메일의 이전 체험 기록(비식별 해시)이 있으면 차단.
    # 기본 꺼짐(services/discount_guard), 조회 실패는 통과(fail-open). 어조는 사용자를 의심하지 않는다.
    from services.discount_guard import prior_use_conflict, record_use, PURPOSE_TRIAL
    if await prior_use_conflict(PURPOSE_TRIAL, user_id, user.get("email")):
        raise HTTPException(
            status_code=403,
            detail={
                "code": "BASIC_TRIAL_USED",
                "message": "이 사업장(또는 이메일·연락처)으로 Basic 무료 체험을 이미 이용하셨습니다. 구독하시면 바로 이용하실 수 있어요.",
                "upgrade_url": "/pricing",
            },
        )

    # 동시 실행 차단
    scan_key = f"{user_id}:{biz_id}"
    if scan_key in _active_scans:
        raise HTTPException(
            status_code=409,
            detail={"code": "SCAN_IN_PROGRESS", "message": "이미 측정이 진행 중입니다"},
        )

    # trial 선사용 마킹 (실패 시 롤백) — 중복 호출 방지
    from datetime import datetime as _dt, timezone as _tz
    now_iso = _dt.now(_tz.utc).isoformat()
    await execute(supabase.table("profiles").upsert({
        "user_id": user_id,
        "basic_trial_used": True,
        "basic_trial_used_at": now_iso,
        "basic_trial_business_id": biz_id,
    }))
    await record_use(PURPOSE_TRIAL, user_id, user.get("email"))   # 체험 이용 사실을 비식별 해시로(기본 꺼짐·실패해도 계속)

    _active_scans.add(scan_key)
    scan_id = str(uuid.uuid4())
    from services.naver_usage_meter import note_user_scan
    note_user_scan("basic_trial", biz_id)   # 가입 후 1회 무료체험 계측(기록만)
    req_scan = ScanRequest(
        business_name=biz["name"],
        category=biz.get("category") or "",
        region=biz.get("region") or "",
        business_id=biz_id,
        keywords=biz.get("keywords") or [],
    )
    import time as _time
    _basic_trial_runs[user_id] = {"status": "running", "scan_id": scan_id, "business_id": biz_id, "started_at": _time.time()}
    _task = asyncio.create_task(_run_basic_trial_worker(user_id, biz_id, scan_id, req_scan, scan_key))
    _bg_tasks.add(_task)
    _task.add_done_callback(_bg_tasks.discard)   # 태스크 참조를 잡아 두지 않으면 실행 도중 회수될 수 있다

    return {
        "scan_id": scan_id,
        "business_id": biz_id,
        "status": "running",
        "message": "Basic 무료 체험 측정을 시작했습니다. 보통 5분 안팎 걸리고 개선 가이드는 그 뒤 몇 분 더 걸려 만들어집니다. 창을 닫아도 측정은 계속됩니다.",
    }


async def _run_basic_trial_worker(user_id: str, biz_id: str, scan_id: str, req_scan, scan_key: str) -> None:
    """체험 측정 본체(백그라운드). 성공·실패 상태를 _basic_trial_runs에 남기고, 실패하면 체험 사용 기록을 되돌려 재시도할 수 있게 한다."""
    import time as _time
    from services.playwright_slot import mark_interactive
    mark_interactive()   # 가입자가 화면에서 기다리는 첫 측정 — Playwright 대기에 상한(15초)을 두고 정기 배치는 양보한다
    supabase = get_client()
    run = _basic_trial_runs.setdefault(user_id, {"started_at": _time.time(), "scan_id": scan_id})
    try:
        await _run_full_scan(scan_id, req_scan)
        run.update(status="done", finished_at=_time.time())
    except Exception as e:
        # 실패 시 체험 상태 롤백 (사용자가 재시도 가능하도록)
        _logger.error(f"basic_trial scan failed user={user_id} biz={biz_id}: {e}")
        try:
            await execute(supabase.table("profiles").update({
                "basic_trial_used": False,
                "basic_trial_used_at": None,
                "basic_trial_business_id": None,
            }).eq("user_id", user_id))
        except Exception as rollback_e:
            _logger.warning(f"basic_trial rollback failed: {rollback_e}")
        run.update(status="error", finished_at=_time.time(), error="체험 측정 중 오류가 발생했습니다. 체험 횟수는 차감되지 않았으니 잠시 후 다시 시도해 주세요.")
    finally:
        _active_scans.discard(scan_key)


@router.post("/full")
async def full_scan(req: ScanRequest, bg: BackgroundTasks, user=Depends(get_current_user)):
    """수동 AI 스캔 (구독자 전용, 백그라운드)
    - 전 플랜 quick scan으로 통일 (Gemini 10회 + 네이버, 비용 ~3원)
    - 자동 스캔(scheduler)만 full scan 유지
    """
    _endpoint = "full"
    if not req.business_id:
        raise make_scan_error(
            "BUSINESS_NOT_FOUND",
            message="business_id가 필요합니다.",
            endpoint=_endpoint,
        )

    x_user_id = str(user["id"])
    supabase = get_client()

    # 사업장 소유권 검증
    _biz_check = (await execute(
        supabase.table("businesses").select("id").eq("id", req.business_id).eq("user_id", x_user_id).maybe_single()
    )).data
    if not _biz_check:
        raise make_scan_error(
            "BUSINESS_NOT_FOUND",
            endpoint=_endpoint,
            biz_id=req.business_id,
        )

    try:
        from middleware.rate_limit import check_monthly_scan_limit
        await check_monthly_scan_limit(x_user_id, supabase)
    except HTTPException as e:
        _logger.warning("[scan/full] rate_limit blocked: user=%s detail=%s", x_user_id, e.detail)
        raise make_scan_error(
            "PLAN_LIMIT_EXCEEDED",
            message="이번 달 측정 한도에 도달했습니다.",
            endpoint=_endpoint,
            biz_id=req.business_id,
        )

    try:
        from middleware.plan_gate import check_manual_scan_limit
        await check_manual_scan_limit(x_user_id, supabase, business_id=req.business_id)
    except HTTPException as e:
        _logger.warning("[scan/full] manual_scan_limit blocked: user=%s detail=%s", x_user_id, e.detail)
        raise make_scan_error(
            "PLAN_LIMIT_EXCEEDED",
            message="오늘 측정 한도에 도달했습니다. 내일 다시 시도해 주세요.",
            endpoint=_endpoint,
            biz_id=req.business_id,
        )

    # 중복 스캔 방지
    scan_key = f"{x_user_id}:{req.business_id}"
    if scan_key in _active_scans:
        raise make_scan_error(
            "SCAN_IN_PROGRESS",
            endpoint=_endpoint,
            biz_id=req.business_id,
        )

    _active_scans.add(scan_key)
    scan_id = str(uuid.uuid4())
    from services.naver_usage_meter import note_user_scan
    note_user_scan("full", req.business_id)   # 사용자 수동 스캔 계측(기록만)

    async def _scan_and_cleanup():
        try:
            await _run_quick_scan(scan_id, req)
        except Exception as e:
            _logger.error(
                "[scan/full] background scan failed: endpoint=%s biz_id=%s scan_id=%s exc=%s",
                _endpoint, req.business_id, scan_id, repr(e),
            )
        finally:
            _active_scans.discard(scan_key)

    bg.add_task(_scan_and_cleanup)
    return {"scan_id": scan_id, "status": "started", "scan_mode": "quick", "scan_type": "quick"}


async def _rollback_free_scan(user_id: str, reason: str) -> None:
    """free 플랜 월 스캔 슬롯 롤백 (완전 실패 시만).

    /stream/prepare에서 마킹한 free_scan_monthly_count=1을 0으로 되돌린다.
    부분 성공(1개 채널이라도 결과 있음)에는 호출하지 말 것 — 부분 결과도 사용자에게 가치 있음.
    DB 호출 실패해도 예외를 전파하지 않음 — 추가 오류로 사용자 경험을 막지 말 것.
    """
    try:
        await execute(
            get_client().table("profiles")
            .update({"free_scan_monthly_count": 0})
            .eq("user_id", user_id)
        )
        _logger.info(
            "[scan/stream] free 스캔 슬롯 롤백 완료: user_id=%s reason=%s", user_id, reason
        )
    except Exception as _rb_exc:
        _logger.warning(
            "[scan/stream] free 스캔 슬롯 롤백 실패(로그만 남김): user_id=%s exc=%s", user_id, _rb_exc
        )


@router.post("/stream/prepare")
async def prepare_stream(biz_id: str, selected_keyword: str = "", user=Depends(get_current_user)):
    """SSE 스트림 시작 전 단기 토큰 발급 (60초 유효) — Bearer 인증"""
    # 만료된 토큰 정리
    now = datetime.now(timezone.utc)
    expired = [t for t, d in _stream_tokens.items() if d["expires_at"] < now]
    for t in expired:
        _stream_tokens.pop(t, None)

    supabase = get_client()
    user_id = str(user["id"])

    # 사업장 소유권 확인
    biz_check = (await execute(
        supabase.table("businesses").select("id").eq("id", biz_id).eq("user_id", user_id).maybe_single()
    )).data
    if not biz_check:
        raise HTTPException(
            status_code=404,
            detail={"code": "BIZ_NOT_FOUND", "message": "사업장을 찾을 수 없습니다"},
        )

    # 중복 스캔 확인 (SSE 연결 전에 확인)
    scan_key = f"{user_id}:{biz_id}"
    if scan_key in _active_scans:
        raise HTTPException(
            status_code=409,
            detail={"code": "SCAN_IN_PROGRESS", "message": "이미 측정이 진행 중입니다"},
        )

    # 월간 한도 체크
    from middleware.rate_limit import check_monthly_scan_limit
    await check_monthly_scan_limit(user_id, supabase)

    # 일별 수동 스캔 한도 체크
    from middleware.plan_gate import check_manual_scan_limit
    await check_manual_scan_limit(user_id, supabase, business_id=biz_id)

    _plan_lookup_failed = False
    try:
        plan = await _get_user_plan(user_id, supabase)
    except Exception as e:
        _logger.warning(
            f"_get_user_plan 실패 — plan 조회 실패로 인한 폴백, 실제 plan 불명: user_id={user_id} exc={e}"
        )
        plan = "free"
        _plan_lookup_failed = True
    _effective_kw = selected_keyword.strip()

    token = secrets.token_urlsafe(32)
    _stream_tokens[token] = {
        "user_id": user["id"],
        "biz_id": biz_id,
        "plan": plan,
        "plan_lookup_failed": _plan_lookup_failed,
        "selected_keyword": _effective_kw,
        "expires_at": datetime.now(timezone.utc) + timedelta(seconds=60),
    }
    return {"stream_token": token, "expires_in": 60}


@router.get("/stream")
async def stream_scan(stream_token: str):
    """SSE 실시간 진행률 스트리밍 — /stream/prepare 발급 토큰 필수"""
    token_data = _stream_tokens.get(stream_token)
    if not token_data or datetime.now(timezone.utc) > token_data["expires_at"]:
        _logger.warning(
            f"Stream token not found or expired: {stream_token[:10]}... "
            f"(tokens_count={len(_stream_tokens)})"
        )
        _stream_tokens.pop(stream_token, None)
        raise HTTPException(status_code=401, detail="Invalid or expired stream token")
    _stream_tokens.pop(stream_token, None)

    user_id = token_data["user_id"]
    biz_id = token_data["biz_id"]
    _stream_selected_kw = token_data.get("selected_keyword", "")
    # free 플랜: /stream/prepare에서 이미 한도 체크+마킹 완료 → SSE gen()에서 재확인 생략
    # free 이외: gen() 내부에서 재확인 (belt-and-suspenders)
    _plan_from_token = token_data.get("plan", "free")
    # plan_lookup_failed=True 시: _get_user_plan 조회 실패로 실제 플랜 불명.
    # 유료 사용자를 free로 강등하지 않도록 scan_quick_with_progress(전 채널)를 유지한다.
    _plan_lookup_failed = token_data.get("plan_lookup_failed", False)

    # 사업장 정보 조회
    supabase = get_client()
    biz = (await execute(supabase.table("businesses").select("id, name, category, region, business_type, website_url, keywords").eq("id", biz_id).eq("user_id", user_id).maybe_single())).data
    if not biz:
        raise HTTPException(status_code=404, detail="사업장을 찾을 수 없습니다")

    _biz_keywords = biz.get("keywords") or []
    if _stream_selected_kw:
        # 선택 키워드를 첫 번째로 배치 → multi_scanner가 valid_kw[0]으로 쿼리 구성
        _rest_kws = [k for k in _biz_keywords if k.strip() != _stream_selected_kw.strip()]
        _biz_keywords = [_stream_selected_kw] + _rest_kws

    req = ScanRequest(
        business_name=biz["name"],
        category=biz["category"],
        region=biz.get("region") or "",
        business_id=biz_id,
        keywords=_biz_keywords,
    )

    async def gen():
        _stream_endpoint = "stream"
        # 중복 스캔 방지
        scan_key = f"{user_id}:{biz_id}"
        if scan_key in _active_scans:
            _err = {"code": "SCAN_IN_PROGRESS", "message": "이미 측정이 진행 중입니다. 완료 후 다시 시도해 주세요.", "support": "support@aeolab.co.kr"}
            yield f"data: {json.dumps({'error': _err}, ensure_ascii=False)}\n\n"
            return
        _active_scans.add(scan_key)

        try:
            from middleware.rate_limit import check_monthly_scan_limit
            try:
                await check_monthly_scan_limit(user_id, get_client())
            except HTTPException as e:
                _logger.warning("[scan/stream] rate_limit blocked: user=%s detail=%s", user_id, e.detail)
                _err = {"code": "PLAN_LIMIT_EXCEEDED", "message": "이번 달 측정 한도에 도달했습니다.", "support": "support@aeolab.co.kr"}
                yield f"data: {json.dumps({'error': _err}, ensure_ascii=False)}\n\n"
                return
            # free 플랜은 /stream/prepare에서 이미 check_manual_scan_limit 호출 + 마킹 완료.
            # 여기서 재호출하면 "이번 달 이미 사용됨" 으로 즉시 차단되므로 생략.
            # non-free 플랜은 belt-and-suspenders 재확인 유지.
            if _plan_from_token != "free":
                from middleware.plan_gate import check_manual_scan_limit
                try:
                    await check_manual_scan_limit(user_id, get_client(), business_id=biz_id)
                except HTTPException as e:
                    _logger.warning("[scan/stream] manual_limit blocked: user=%s detail=%s", user_id, e.detail)
                    _err = {"code": "PLAN_LIMIT_EXCEEDED", "message": "오늘 측정 한도에 도달했습니다. 내일 다시 시도해 주세요.", "support": "support@aeolab.co.kr"}
                    yield f"data: {json.dumps({'error': _err}, ensure_ascii=False)}\n\n"
                    return

            from services.naver_usage_meter import note_user_scan
            note_user_scan("stream", biz_id)   # 사용자 수동 스캔 계측(기록만)
            scanner = MultiAIScanner(mode="quick")
            scan_results: dict = {}
            # free 플랜: Trial 수준 (ChatGPT 5회 + 네이버만, Gemini·Google 제외) — 비용 절감
            # plan 조회 실패(plan_lookup_failed) 시에는 full 채널(scan_quick_with_progress) 유지
            # — 유료 사용자를 무료 스캔 품질로 조용히 강등하지 않도록 보호
            # 그 외 플랜: Gemini 10회 + ChatGPT 5회 + 네이버 + Google
            if _plan_from_token == "free" and not _plan_lookup_failed:
                progress_iter = scanner.scan_free_with_progress(req)
            else:
                progress_iter = scanner.scan_quick_with_progress(req)

            try:
                async for progress in progress_iter:
                    if progress.get("step") == "complete":
                        # complete는 DB 저장 완료 후 전송 — 먼저 넘어가지 않음
                        continue
                    yield f"data: {json.dumps(progress, ensure_ascii=False)}\n\n"
                    if progress.get("status") == "done" and "result" in progress:
                        scan_results[progress["step"]] = progress["result"]
            except Exception as scan_exc:
                _err_code = classify_exception(scan_exc)
                _logger.error(
                    "[scan/stream] scanner exception: endpoint=%s biz_id=%s code=%s exc=%s",
                    _stream_endpoint, biz_id, _err_code, repr(scan_exc),
                )
                # free 플랜 완전 실패: 월 슬롯 롤백.
                # plan_lookup_failed(실제 플랜 불명) 시에는 마킹 자체가 없었을 수 있으므로 롤백 제외.
                if _plan_from_token == "free" and not _plan_lookup_failed:
                    await _rollback_free_scan(user_id, f"scanner_exception:{_err_code}")
                _msg_map = {
                    "PLAYWRIGHT_TIMEOUT": "네이버·Google 페이지 로딩 시간이 초과됐습니다. 잠시 후 다시 시도해 주세요.",
                    "AI_SERVICE_UNAVAILABLE": "AI 서비스 일시 응답 지연입니다. 잠시 후 다시 시도해 주세요.",
                    "INTERNAL_ERROR": "측정 중 일시적인 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.",
                }
                _err = {
                    "code": _err_code,
                    "message": _msg_map.get(_err_code, "일시적인 오류가 발생했습니다."),
                    "support": "support@aeolab.co.kr",
                }
                yield f"data: {json.dumps({'error': _err}, ensure_ascii=False)}\n\n"
                return

            # free 플랜: 모든 채널 오류(scan_results 비어있음) 시 월 슬롯 롤백.
            # 예외 없이 스캔 루프가 끝났지만 모든 채널이 error 상태로 결과를 못 모은 경우 해당.
            # plan_lookup_failed 시에는 롤백 대상 아님 (마킹 경로가 다름).
            if _plan_from_token == "free" and not _plan_lookup_failed and not scan_results:
                await _rollback_free_scan(user_id, "no_channel_results")
                _err = {
                    "code": "SCAN_FAILED",
                    "message": "측정 중 오류가 발생했습니다. 이번 달 무료 측정 기회가 복원됩니다. 잠시 후 다시 시도해 주세요.",
                    "support": "support@aeolab.co.kr",
                }
                yield f"data: {json.dumps({'error': _err}, ensure_ascii=False)}\n\n"
                return

            # DB 저장 중 표시 (progress 90%)
            yield f"data: {json.dumps({'step': 'saving', 'status': 'running', 'message': '결과를 저장하는 중...', 'progress': 90}, ensure_ascii=False)}\n\n"

            # DB 저장 완료 후 complete 전송 (결과가 반드시 DB에 있음을 보장)
            if biz_id and scan_results:
                try:
                    await _save_scan_results(biz_id, req, scan_results, selected_keyword=_stream_selected_kw)
                except Exception as e:
                    _logger.error(
                        "[scan/stream] save failed: endpoint=%s biz_id=%s exc=%s",
                        _stream_endpoint, biz_id, repr(e),
                    )

            # complete 이벤트 전송
            yield f"data: {json.dumps({'step': 'complete', 'status': 'done', 'progress': 100, 'scan_type': 'quick'}, ensure_ascii=False)}\n\n"
        finally:
            _active_scans.discard(scan_key)

    headers = {
        "Cache-Control": "no-cache",
        "X-Accel-Buffering": "no",
    }
    return StreamingResponse(gen(), media_type="text/event-stream", headers=headers)




# -- ClaimGate 소셜 프루프 통계 (공개, 30분 캐시) --

_claim_stats_cache: dict = {"data": None, "updated_at": None}
_CLAIM_STATS_CACHE_SEC = 1800  # 30분

_CLAIM_STATS_RATE_LIMIT_PER_MIN = 30
_CLAIM_STATS_WINDOW_SEC = 60


def _check_claim_stats_rate_limit(ip: str) -> None:
    key = f"claim_stats_ip:{ip}"
    count: int = _cache.get(key) or 0
    if count >= _CLAIM_STATS_RATE_LIMIT_PER_MIN:
        raise HTTPException(
            status_code=429,
            detail={
                "code": "RATE_LIMIT",
                "message": "잠시 후 다시 시도해 주세요.",
                "retry_after": _CLAIM_STATS_WINDOW_SEC,
            },
        )
    if count == 0:
        _cache.set(key, 1, _CLAIM_STATS_WINDOW_SEC)
    else:
        _cache.set(key, count + 1, _CLAIM_STATS_WINDOW_SEC)


@router.get("/claim-stats")
async def get_claim_stats(request: Request):
    """ClaimGate 소셜 프루프용 공개 통계 (인증 불필요, 분당 30회 제한).

    trial_scans 테이블에서 claimed_at IS NOT NULL인 행 수를 반환한다.
    30분 메모리 캐시 적용. 에러 시 graceful 기본값 반환.
    """
    if not _is_admin_request(request):
        ip = _get_client_ip(request)
        _check_claim_stats_rate_limit(ip)

    now = datetime.now(timezone.utc)

    # 캐시 유효 여부 확인
    if (
        _claim_stats_cache["data"] is not None
        and _claim_stats_cache["updated_at"] is not None
        and (now - _claim_stats_cache["updated_at"]).total_seconds() < _CLAIM_STATS_CACHE_SEC
    ):
        return _claim_stats_cache["data"]

    supabase = get_client()
    try:
        res = await execute(
            supabase.table("trial_scans")
            .select("id", count="exact")
            .not_.is_("claimed_at", "null")
        )
        total = res.count if (res and hasattr(res, "count") and res.count is not None) else 0
        result = {
            "total_claims": total,
            "last_updated": now.isoformat(),
        }
        _claim_stats_cache["data"] = result
        _claim_stats_cache["updated_at"] = now
        return result
    except Exception as e:
        _logger.warning(f"claim_stats fetch error: {e}")
        return {
            "total_claims": 0,
            "last_updated": None,
        }


@router.get("/{scan_id}")
async def get_scan(scan_id: str, user: dict = Depends(get_current_user)):
    """스캔 결과 조회 (인증 + 소유권 검증)"""
    supabase = get_client()
    result = await execute(supabase.table("scan_results").select("id, business_id, scanned_at, query_used, exposure_freq, total_score, score_breakdown, naver_channel_score, global_channel_score, gemini_result, chatgpt_result, naver_result, google_result, kakao_result, website_check_result, competitor_scores, rank_in_query").eq("id", scan_id).single())
    if not result.data:
        raise HTTPException(status_code=404, detail="Scan not found")
    # 소유권 검증: scan이 속한 business의 user_id 확인
    biz_check = await execute(supabase.table("businesses").select("user_id").eq("id", result.data["business_id"]).single())
    if not biz_check.data or biz_check.data.get("user_id") != user["id"]:
        raise HTTPException(status_code=403, detail="접근 권한 없음")
    return result.data


async def _save_scan_results(business_id: str, req: ScanRequest, results: dict, selected_keyword: str = ""):
    """스트림 스캔 완료 후 DB 저장 — 빠른 경로 (~3~5초) + 느린 백그라운드 분리

    빠른 경로: kakao + website_check 병렬 → 점수 계산 → scan_results INSERT →
               ai_citations → keyword_diversity → score_history → review_snapshots →
               rank_in_category → 카카오 알림 (create_task)

    느린 백그라운드: smart_place Playwright, competitor Gemini 스캔, query_exposure,
                   competitor_snapshots, scan_analytics → scan_results / score_history UPDATE
    """
    import asyncio as _asyncio
    from datetime import date as _date
    from services.kakao_visibility import get_kakao_visibility
    from services.website_checker import check_website_seo

    supabase = get_client()
    biz = (await execute(supabase.table("businesses").select(
        "id, name, user_id, category, region, business_type, website_url, naver_place_url, "
        "keywords, naver_place_id, google_place_id, kakao_place_id, "
        "review_count, avg_rating, keyword_diversity, receipt_review_count, "
        "has_faq, has_recent_post, has_intro, review_sample, "
        "blog_keyword_coverage, blog_analysis_json, blog_latest_post_date, blog_analyzed_at, blog_url"
    ).eq("id", business_id).single())).data

    keyword_ko = _CATEGORY_KO.get((biz or {}).get("category", req.category), req.category)
    naver_place_url = (biz or {}).get("naver_place_url", "") or ""
    naver_place_id_val = (biz or {}).get("naver_place_id", "") or ""
    # place_url이 없으면 place_id로 URL 자동 구성
    if not naver_place_url and naver_place_id_val:
        naver_place_url = f"https://map.naver.com/p/entry/place/{naver_place_id_val}"

    # ── 빠른 경로: kakao + website_check + naver_visibility(멀티쿼리) 병렬 ──
    from services.naver_visibility import get_naver_visibility_multi as _get_naver_vis

    _biz_data = biz or {}

    # 스트림 스캔용 멀티쿼리 키워드 구성 (최대 4개)
    _stream_biz_keywords = (_biz_data.get("keywords") or [])
    _stream_valid_kw = [k.strip() for k in _stream_biz_keywords if k.strip() and len(k.strip()) >= 2]
    _stream_keyword_ko = _CATEGORY_KO.get((_biz_data.get("category") or req.category), req.category)

    # Pro+ 선택 키워드 반영
    _selected_kw = (selected_keyword or "").strip()
    _logger.info(f"stream scan: selected_keyword={_selected_kw!r}, biz_id={business_id}")
    if _selected_kw:
        _stream_keyword_ko = _selected_kw
        _rest = [k for k in _stream_valid_kw if k != _selected_kw]
        _stream_multi_kws = list(dict.fromkeys([_selected_kw] + _rest))[:4]
    else:
        _stream_multi_kws = list(dict.fromkeys(_stream_valid_kw[:3] + [_stream_keyword_ko]))[:4]

    gather_results = await _asyncio.gather(
        get_kakao_visibility(req.business_name, _stream_keyword_ko, req.region),
        check_website_seo(_biz_data.get("website_url", "")),
        _get_naver_vis(req.business_name, _stream_multi_kws, req.region or "", category_ko=_stream_keyword_ko),
        return_exceptions=True,
    )
    kakao_data, website_check, naver_visibility = gather_results

    if isinstance(kakao_data, Exception):
        _logger.warning(f"kakao_visibility failed (stream): {kakao_data}")
        kakao_data = None
    if isinstance(website_check, Exception):
        _logger.warning(f"website_checker failed (stream): {website_check}")
        website_check = None
    if isinstance(naver_visibility, Exception):
        _logger.warning(f"naver_visibility failed (stream): {naver_visibility}")
        naver_visibility = {}

    # naver_data: naver_visibility API 결과(is_smart_place, blog_mentions) + AI 브리핑 스캔 결과 병합
    # 캡챠 차단 시 mentioned/in_briefing을 False로 덮어쓰면 실제 미노출로 오집계됨 — captcha_detected 시 제거
    # 2026-08-08: 일일 상한(quota_skipped) 도달 시에도 동일하게 적용 — 측정 스킵을 "미노출"로 오집계 금지
    # 2026-10-25: 페이지 접속 실패(error="page_load_failed")도 동일하게 취급
    # 2026-10-29: 병합 규칙을 정기 스캔과 공용으로(build_naver_data) — 가시성 조회 실패는 블로그 "모름"으로 표시
    from services.naver_visibility import build_naver_data
    naver_scanner_result = results.get("naver") or {}
    if (naver_scanner_result.get("captcha_detected") or naver_scanner_result.get("quota_skipped")
            or naver_scanner_result.get("error") in ("page_load_failed", "briefing_unrecognized")):
        _logger.warning("naver_scanner: captcha/quota/page_load skip — skipping mentioned/in_briefing override to prevent false-negative")
    naver_data = build_naver_data(naver_visibility, naver_scanner_result)

    # 카카오·웹사이트 결과를 scan_results에 병합해 채널 점수 계산
    combined_results = {
        **results,
        "kakao": kakao_data or {},
        "website_check": website_check or {},
    }
    # 블로그 분석 covered 키워드를 biz에 병합해 score_engine cold start 개선
    _blog_json_calc = (biz or {}).get("blog_analysis_json") or {}
    _blog_kw_cov_calc = _blog_json_calc.get("keyword_coverage")
    _blog_covered_calc = (_blog_kw_cov_calc.get("present") if isinstance(_blog_kw_cov_calc, dict) else None) or []
    if isinstance(_blog_covered_calc, list) and _blog_covered_calc:
        biz = {**(biz or {}), "blog_covered_keywords": " ".join(_blog_covered_calc)}
    _blog_kw_cov = float((biz or {}).get("blog_keyword_coverage") or 0)
    _stream_kw_rate = _blog_kw_cov / 100 if _blog_kw_cov >= 10 else None
    await attach_prior_naver(combined_results, business_id)   # AI 브리핑 점수를 최근 스캔과 평활화(깜빡임 완화)
    score = calculate_score(combined_results, biz or {}, naver_data=naver_data, keyword_coverage_rate=_stream_kw_rate)

    # 쿼리 생성: 선택 키워드가 있으면 우선 반영 (_stream_multi_kws[0] = 선택 or 등록 첫번째)
    # _stream_keyword_ko: 선택 키워드가 있으면 해당 값으로 이미 교체됨
    if _stream_multi_kws:
        query = f"{req.region} {_stream_multi_kws[0]} 추천" if req.region else f"{_stream_multi_kws[0]} 추천"
    else:
        query = f"{req.region} {_stream_keyword_ko} 추천" if req.region else f"{_stream_keyword_ko} 추천"

    # 이전 score_history로 weekly_change 계산
    # 같은 날 재스캔(예: Biz 플랜 "직접 스캔 하루 10회")이면 prev_history가 오늘자 자기 자신의
    # 이전 스캔이 되어 AI 샘플링 노이즈가 "주간 변화"로 둔갑함 — 같은 날짜면 비교 보류(0.0)
    # (2026-08-09 점검: /history "전주 대비 ↓하락" 오경보로 재현, growth 헤드라인 버그와 동일 원인).
    prev_history = (
        await execute(
            supabase.table("score_history")
            .select("total_score, score_date")
            .not_.is_("total_score", "null")  # 순위 측정만 기록한 행(total_score NULL)은 비교 대상 아님
            .eq("business_id", business_id)
            .order("score_date", desc=True)
            .limit(1)
        )
    ).data
    # 오늘 또는 직전 스캔의 네이버 측정이 빠졌다면 점수 차이는 변화가 아니다 — 항목이 제외·재정규화돼 척도가 다르다(services/change_signal_guard,
    # 실측 64.5 ↔ 54.6). 변화로 보여 주지 않고(0.0=비교 보류) 스캔 완료 알림도 보내지 않는다.
    from services.change_signal_guard import comparable_to_previous_scan as _cmp_prev
    _cmp_ok = await _cmp_prev(supabase, business_id, results.get("naver"))
    weekly_change = round(
        score["total_score"] - prev_history[0]["total_score"], 2
    ) if _cmp_ok and prev_history and prev_history[0].get("score_date") != str(_date.today()) else 0.0
    # 스캔 완료 알림 본문의 '등급 변화 메모'용 직전 등급 — 알림이 쓰는 한글 단계명으로 만든다(score["grade"]는 A~D 문자라 비교하면 항상 다르다)
    from services.kakao_notify import _grade as _kn_grade
    _prev_grade_label = (
        _kn_grade(prev_history[0]["total_score"])
        if _cmp_ok and prev_history and prev_history[0].get("score_date") != str(_date.today()) else ""
    )

    # 경쟁사 목록 조회 (스캔은 백그라운드에서 수행) — 크롤링 실측 필드도 함께 조회해
    # compute_competitor_score()가 Gemini "미언급" 판정 시에도 경쟁사별로 차등 점수를 낼 수 있게 함
    competitors = (
        await execute(
            supabase.table("competitors")
            .select(
                "id, name, naver_review_count, naver_avg_rating, has_intro, has_menu, "
                "has_recent_post, blog_mention_count, website_seo_score, comp_keywords, detail_synced_at"
            )
            .eq("business_id", business_id)
            .eq("is_active", True)
        )
    ).data or []

    # ── scan_results DB INSERT (빠른 경로 핵심 — competitor_scores/smart_place는 None으로 먼저 저장) ──
    # top_missing_keywords 계산 — stream scan 경로 (taxonomy 기반)
    _stream_top_missing: list[str] = []
    try:
        _stream_biz_kw_raw = list((biz or {}).get("keywords") or [])

        # taxonomy 기반 분석: 등록 키워드는 covered로 처리되므로 missing에 포함되지 않음
        if True:
            from services.keyword_taxonomy import (
                analyze_keyword_coverage as _akc_stream,
                get_missing_keywords_for_query as _gmkq,
                _infer_taxonomy_key as _itk,
            )
            from services.keyword_resolver import get_user_keyword_prefs as _gkp_stream
            _stream_biz_kw_list = list(_stream_biz_kw_raw)
            if _selected_kw and _selected_kw not in _stream_biz_kw_list:
                _stream_biz_kw_list = [_selected_kw] + _stream_biz_kw_list
            _stream_biz_kw_text = " ".join(_stream_biz_kw_list)
            _stream_review_text = (biz or {}).get("review_sample", "") or ""
            if not _stream_review_text:
                _naver_res_s = results.get("naver") or {}
                _stream_review_text = " ".join(str(b.get("title", "")) for b in (_naver_res_s.get("top_blogs") or []))
            # 블로그 분석 covered 키워드 추가 (blog_analysis_json.keyword_coverage.present)
            _blog_json_s = (biz or {}).get("blog_analysis_json") or {}
            _blog_kw_cov_s = _blog_json_s.get("keyword_coverage")
            _blog_covered_s = (_blog_kw_cov_s.get("present") if isinstance(_blog_kw_cov_s, dict) else None) or []
            _blog_covered_text_s = " ".join(_blog_covered_s) if isinstance(_blog_covered_s, list) else ""
            _intro_draft_s = ((biz or {}).get("naver_intro_draft") or "").strip()
            _stream_combined_text = " ".join(filter(None, [_selected_kw, _stream_biz_kw_text, _stream_review_text, _intro_draft_s, _blog_covered_text_s]))
            # 사용자 맞춤 키워드 prefs 반영 (DB 컬럼 없으면 graceful)
            _stream_excluded_kw: list[str] = []
            _stream_custom_kw: list[str] = list(_stream_biz_kw_list)
            try:
                _p = await _gkp_stream(business_id, supabase)
                _stream_excluded_kw = _p.get("excluded") or []
                for ck in (_p.get("custom") or []):
                    if ck and ck not in _stream_custom_kw:
                        _stream_custom_kw.append(ck)
            except Exception as _e:
                _logger.warning(f"stream keyword_prefs lookup failed: {_e}")
            _stream_kw_analysis = _akc_stream(
                (biz or {}).get("category", req.category),
                [_stream_combined_text] if _stream_combined_text else [],
                business_keywords=_stream_custom_kw,
                excluded_keywords=_stream_excluded_kw or None,
            )
            if _selected_kw:
                _tx_key = _itk((biz or {}).get("category", req.category), _stream_biz_kw_list)
                _stream_top_missing = _gmkq(
                    _selected_kw, _tx_key,
                    _stream_kw_analysis.get("covered", []), max_count=5,
                )
            else:
                _stream_missing_all = _stream_kw_analysis.get("missing", [])
                # 서브카테고리 메타 빌드 (weight 순 이미 정렬돼 있음 — analyze_keyword_coverage가 보장)
                try:
                    from services.keyword_taxonomy import KEYWORD_TAXONOMY as _STREAM_TAX, normalize_category as _stream_norm_cat
                    _stream_industry = _STREAM_TAX.get(
                        _stream_norm_cat((biz or {}).get("category", req.category)), {}
                    )
                    _stream_kw_meta_s: dict[str, str] = {}
                    for _sn_s, _sd_s in (_stream_industry or {}).items():
                        for _k_s in _sd_s.get("keywords", []):
                            if _k_s not in _stream_kw_meta_s:
                                _stream_kw_meta_s[_k_s] = _sn_s
                except Exception as _e:
                    _logger.warning("[stream scan] keyword_taxonomy load failed (keyword_gap_score→0): %s", _e)
                    _stream_industry = {}
                    _stream_kw_meta_s = {}
                # round-robin: 서브카테고리에서 1개씩 순환 — 블록 편향 방지 (dict 삽입 순서 = weight 순)
                if _stream_missing_all:
                    _s_by_sub: dict[str, list[str]] = {}
                    for _kw_s in _stream_missing_all:
                        _s_by_sub.setdefault(_stream_kw_meta_s.get(_kw_s, "_etc"), []).append(_kw_s)
                    _s_div: list[str] = []
                    _s_max = max(len(v) for v in _s_by_sub.values())
                    for _r in range(_s_max):
                        for _sub_s, _lst in _s_by_sub.items():
                            if _r < len(_lst):
                                _s_div.append(_lst[_r])
                        if len(_s_div) >= 8:
                            break
                    _stream_missing_all = _s_div
                # 서브카테고리별 최대 2개 제한 (round-robin 이후 안전망)
                _stream_subcat_count: dict[str, int] = {}
                _stream_capped: list[str] = []
                for _kw_s in _stream_missing_all:
                    _sub_s = _stream_kw_meta_s.get(_kw_s, "_etc")
                    if _sub_s == "_etc" or _stream_subcat_count.get(_sub_s, 0) < 2:
                        _stream_capped.append(_kw_s)
                        if _sub_s != "_etc":
                            _stream_subcat_count[_sub_s] = _stream_subcat_count.get(_sub_s, 0) + 1
                    if len(_stream_capped) >= 8:
                        break
                _stream_top_missing = _stream_capped
    except Exception as e:
        _logger.warning(f"keyword_taxonomy failed (stream): {e}")

    # 이전 스캔의 smart_place_completeness_result를 초기값으로 사용
    # → 재스캔 직후 백그라운드 잡 완료 전 null 상태 방지. 백그라운드 잡이 덮어씀.
    _prev_sp_result = None
    _prev_photo_cats = None
    try:
        _prev_sp_row = (await execute(
            supabase.table("scan_results")
            .select("smart_place_completeness_result, photo_categories")
            .eq("business_id", business_id)
            .not_.is_("smart_place_completeness_result", "null")
            .order("scanned_at", desc=True)
            .limit(1)
            .maybe_single()
        )).data
        if _prev_sp_row:
            _prev_sp_result = _prev_sp_row.get("smart_place_completeness_result")
            _prev_photo_cats = _prev_sp_row.get("photo_categories")
    except Exception as _sp_prev_err:
        _logger.debug(f"prev sp_result lookup failed: {_sp_prev_err}")

    inserted = (await execute(supabase.table("scan_results").insert({
        "business_id": business_id,
        "query_used": query,
        "gemini_result":     compact_for_storage(results.get("gemini")),
        "chatgpt_result":    compact_for_storage(results.get("chatgpt")),
        "naver_result":      results.get("naver"),
        "google_result":     results.get("google"),
        "kakao_result":      kakao_data or None,
        "website_check_result": website_check or None,
        "exposure_freq": (results.get("gemini") or {}).get("exposure_freq", 0),
        "total_score": score["total_score"],
        "score_breakdown": score["breakdown"],
        "naver_channel_score": score.get("naver_channel_score"),
        "global_channel_score": score.get("global_channel_score"),
        "unified_score": score.get("unified_score"),
        "track1_score": score.get("track1_score"),
        "track2_score": score.get("track2_score"),
        "naver_weight": score.get("naver_weight"),
        "global_weight": score.get("global_weight"),
        "keyword_coverage": score.get("breakdown", {}).get("keyword_gap_score", 0.0) / 100,
        "competitor_scores": None,              # 백그라운드 enrich에서 UPDATE
        "smart_place_completeness_result": _prev_sp_result,  # 이전 스캔 폴백, 백그라운드 잡에서 갱신
        "growth_stage": score.get("growth_stage"),
        "growth_stage_label": score.get("growth_stage_label"),
        "is_keyword_estimated": score.get("is_keyword_estimated"),
        "top_missing_keywords": _stream_top_missing or [],
        "photo_categories": _prev_photo_cats,  # 이전 스캔 폴백, 백그라운드 잡에서 갱신
        "blog_post_count": int(_blog_json_calc.get("post_count") or 0) or None,
        "blog_ai_readiness": float(_blog_json_calc.get("ai_readiness_score") or 0) or None,
        "blog_keyword_coverage": _blog_kw_cov or None,
        "blog_platform": _blog_json_calc.get("platform") or None,
        "blog_top_recommendation": (_blog_json_calc.get("top_recommendation") or "")[:500] or None,
    }))).data

    new_scan_id = inserted[0]["id"] if (inserted and inserted[0]) else None
    _cache.delete(f"sentiment:{business_id}")

    # ── v3.1 Shadow 점수 계산 + scan_results v31 컬럼 업데이트 ─────────────
    if new_scan_id:
        try:
            from services.score_engine import calc_shadow_v3_1 as _calc_shadow_v31
            _shadow = _calc_shadow_v31(
                scan_result=results,
                biz=biz or {},
                naver_data=naver_data or {},
                keyword_coverage_rate=_stream_kw_rate,
            )
            await execute(
                supabase.table("scan_results").update({
                    "track1_score_v31": _shadow["track1_score_v31"],
                    "unified_score_v31": _shadow["unified_score_v31"],
                    "user_group_v31": _shadow["user_group_v31"],
                }).eq("id", new_scan_id)
            )
        except Exception as _sh_err:
            _logger.warning(
                f"[scan] v3.1 shadow 저장 실패 biz={business_id}: {_sh_err}"
            )
    # ─────────────────────────────────────────────────────────────────────────

    # ai_citations 저장 (언급 여부 관계없이 모든 플랫폼 저장)
    if new_scan_id:
        # INACTIVE 업종은 naver 인용 저장 안 함 — GET 필터와 이중 방어
        from services.score_engine import get_briefing_eligibility as _get_elig
        _biz_category = (biz or {}).get("category") or "other"
        _biz_franchise = bool((biz or {}).get("is_franchise"))
        _biz_eligibility = _get_elig(_biz_category, _biz_franchise)

        # 2026-07-18 재점검 수정: mention_format 판정을 naver_scanner.extract_my_blog_id()·
        # compute_naver_mention_format() 공유 헬퍼로 통합(3개 호출부 중복 로직 제거 + 테스트 고정)
        from services.ai_scanner.naver_scanner import extract_my_blog_id, compute_naver_mention_format
        _my_blog_id = extract_my_blog_id((biz or {}).get("blog_url") or "")

        citation_rows = []
        for key, label in _PLATFORM_LABELS.items():
            r = results.get(key) or {}
            if not r:
                continue
            # INACTIVE 업종: naver 인용 DB 저장 생략 (잘못된 데이터 누적 방지)
            if key == "naver" and _biz_eligibility == "inactive":
                continue
            # Naver: keyword_results가 있으면 키워드별 개별 저장 (in_briefing 여부 모두)
            if key == "naver" and r.get("keyword_results"):
                for kw_r in r["keyword_results"]:
                    _my_format = compute_naver_mention_format(_my_blog_id, kw_r)
                    citation_rows.append({
                        "scan_id": new_scan_id,
                        "business_id": business_id,
                        "platform": "naver",
                        "query": kw_r.get("_query_used") or query,
                        "mentioned": bool(kw_r.get("in_briefing")),
                        "excerpt": (kw_r.get("excerpt") or "").strip()[:500],
                        "sentiment": "neutral",
                        "mention_type": "information",
                        "source_url": (kw_r.get("source_urls") or [None])[0],
                        "source_blog_id": (kw_r.get("source_blog_ids") or [None])[0],
                        "mention_format": _my_format,
                    })
            elif "mentioned" in r or "exposure_freq" in r:
                # sample_n 결과(exposure_freq) + 단일 호출(mentioned) 모두 호환
                _mentioned = bool(r.get("mentioned")) or (r.get("exposure_freq", 0) > 0)
                _excerpt_src = r.get("excerpt") or r.get("content")
                if not _excerpt_src and r.get("citations"):
                    _excerpt_src = r["citations"][0] if r["citations"] else ""
                _exc_text = (_excerpt_src or "").strip()[:500]
                citation_rows.append({
                    "scan_id": new_scan_id,
                    "business_id": business_id,
                    "platform": key,
                    "query": query,
                    "mentioned": _mentioned,
                    "excerpt": _exc_text,
                    "sentiment": r.get("sentiment") or "neutral",
                    "mention_type": r.get("mention_type") or "information",
                })
        if citation_rows:
            try:
                await execute(supabase.table("ai_citations").insert(citation_rows))
            except Exception as e:
                _logger.warning(f"ai_citations insert failed (biz={business_id}): {e}")

    # keyword_diversity 업데이트 (keywords 중 AI 결과에서 언급된 비율)
    try:
        keywords = (biz or {}).get("keywords") or []
        if keywords:
            all_text = " ".join(
                str((results.get(p) or {}).get("excerpt") or "") +
                str((results.get(p) or {}).get("content") or "")
                for p in _PLATFORM_LABELS
            ).lower()
            matched = sum(1 for kw in keywords if kw.lower() in all_text)
            diversity = round(matched / len(keywords), 2)
            await execute(supabase.table("businesses").update({"keyword_diversity": diversity}).eq("id", business_id))
    except Exception as e:
        _logger.warning(f"keyword_diversity update failed (biz={business_id}): {e}")

    # keyword_coverage → businesses.keyword_diversity 반영 (score_engine calc_review_quality에서 실제 활용)
    try:
        keyword_coverage = score.get("breakdown", {}).get("keyword_gap_score", 0.0)
        if keyword_coverage and keyword_coverage > 0:
            kd_value = round(min(1.0, keyword_coverage / 100), 4)
            await execute(
                supabase.table("businesses").update(
                    {"keyword_diversity": kd_value}
                ).eq("id", business_id)
            )
    except Exception as e:
        _logger.warning(f"keyword_diversity (coverage) update failed (biz={business_id}): {e}")

    # kakao_score 자동 저장 (카카오 가시성 결과에서 계산)
    if kakao_data and isinstance(kakao_data, dict):
        try:
            _ks = 0
            if kakao_data.get("mentioned"):
                _ks += 25
            if kakao_data.get("has_hours"):
                _ks += 15
            if kakao_data.get("has_phone"):
                _ks += 15
            if kakao_data.get("has_photos"):
                _ks += 20
            if _ks > 0:
                await execute(
                    supabase.table("businesses").update({"kakao_score": min(100, _ks)}).eq("id", business_id)
                )
        except Exception as e:
            _logger.warning(f"kakao_score update failed (biz={business_id}): {e}")

    # score_history upsert
    # [2026-05-01] score_breakdown JSONB 추가 — score-attribution 정밀도 강화용.
    # ALTER 미실행 시 graceful fallback: 컬럼 미존재 오류 감지 후 score_breakdown 제외 재시도.
    _sh_payload = {
        "business_id": business_id,
        "score_date": str(_date.today()),
        "total_score": score["total_score"],
        "exposure_freq": (results.get("gemini") or {}).get("exposure_freq", 0),
        "sample_size": (results.get("gemini") or {}).get("sample_size") or None,   # 측정 못 했으면 50으로 꾸미지 않고 비워 둔다
        "rank_in_category": 0,
        "total_in_category": 0,
        "weekly_change": weekly_change,
        "naver_channel_score": score.get("naver_channel_score"),
        "global_channel_score": score.get("global_channel_score"),
        "unified_score": score.get("unified_score"),
        "track1_score": score.get("track1_score"),
        "track2_score": score.get("track2_score"),
        "score_breakdown": score.get("breakdown"),
    }
    try:
        await execute(
            supabase.table("score_history").upsert(_sh_payload, on_conflict="business_id,score_date")
        )
    except Exception as e:
        if "score_breakdown" in str(e) or "sample_size" in str(e):
            _logger.warning(f"score_history 신규 컬럼 미존재 — fallback 저장 (biz={business_id}): {e}")
            _sh_payload.pop("score_breakdown", None)
            _sh_payload.pop("sample_size", None)
            try:
                await execute(
                    supabase.table("score_history").upsert(_sh_payload, on_conflict="business_id,score_date")
                )
            except Exception as e2:
                _logger.warning(f"score_history upsert fallback failed (biz={business_id}): {e2}")
        else:
            _logger.warning(f"score_history upsert failed (biz={business_id}): {e}")

    # 블로그 언급 수 → businesses.blog_mention_count 저장 (스트림 스캔 경로)
    try:
        _blog_mentions_stream = int((naver_data or {}).get("blog_mentions") or 0)
        if _blog_mentions_stream > 0:
            await execute(
                supabase.table("businesses").update({
                    "blog_mention_count": _blog_mentions_stream,
                }).eq("id", business_id)
            )
            _logger.info(f"blog_mention_count updated (stream) [{business_id}]: {_blog_mentions_stream}")
    except Exception as e:
        _logger.warning(f"blog_mention_count update failed (stream biz={business_id}): {e}")

    # review_snapshots 저장 (리뷰 시계열)
    review_count_snap = (biz or {}).get("review_count")
    avg_rating_snap   = (biz or {}).get("avg_rating")
    if review_count_snap is not None:
        try:
            await execute(supabase.table("review_snapshots").insert({
                "business_id": business_id,
                "review_count": review_count_snap,
                "avg_rating": avg_rating_snap,
            }))
        except Exception as e:
            _logger.warning(f"review_snapshots insert failed (stream biz={business_id}): {e}")

    # rank_in_category 계산 (score_history upsert 후) — 카테고리 내 전 사업장 최신 점수 기준
    try:
        if biz:
            rank_in_category, total_in_category = await _calc_rank_in_category(
                supabase, biz.get("category", ""), business_id, score["total_score"],
            )
            await execute(
                supabase.table("score_history").update({
                    "rank_in_category": rank_in_category,
                    "total_in_category": total_in_category,
                }).eq("business_id", business_id).eq("score_date", str(_date.today()))
            )
    except Exception as e:
        _logger.warning(f"rank_in_category update failed (stream biz={business_id}): {e}")

    # 스캔 완료 즉시 카카오톡 알림 (kakao_scan_notify 설정 ON + 전화번호 있는 경우만)
    try:
        biz_user_id = (biz or {}).get("user_id")
        if biz_user_id:
            profile = (
                await execute(
                    supabase.table("profiles")
                    .select("phone, kakao_scan_notify")
                    .eq("user_id", biz_user_id)
                    .maybe_single()
                )
            ).data
            phone = (profile or {}).get("phone")
            notify_on = (profile or {}).get("kakao_scan_notify", False)
            if phone and notify_on and _cmp_ok:
                mention_platforms = [
                    ("Gemini", (results.get("gemini") or {}).get("mentioned", False)),
                    ("ChatGPT", (results.get("chatgpt") or {}).get("mentioned", False)),
                    ("네이버 AI", (results.get("naver") or {}).get("mentioned", False)),
                    ("Claude", (results.get("claude") or {}).get("mentioned", False)),
                ]
                top_platform = next((n for n, m in mention_platforms if m), "없음")
                top_improvement = "개선 가이드 생성을 통해 AI 노출을 높이세요"

                from services.kakao_notify import KakaoNotifier
                notifier = KakaoNotifier()
                import asyncio as _aio
                _aio.create_task(notifier.send_scan_complete(
                    phone=phone,
                    biz_name=(biz or {}).get("name", ""),
                    score=score["total_score"],
                    grade=_prev_grade_label,
                    weekly_change=weekly_change,
                    top_platform=top_platform,
                    top_improvement=top_improvement,
                ))
    except Exception as e:
        _logger.warning(f"kakao scan_complete notify failed (biz={business_id}): {e}")

    # ── 느린 백그라운드 enrich (fire-and-forget) ────────────────────────────
    if new_scan_id:
        _asyncio.ensure_future(_enrich_scan_background(
            scan_id=new_scan_id,
            business_id=business_id,
            biz=biz,
            query=query,
            naver_place_url=naver_place_url,
            req=req,
            score=score,
            results=results,
            competitors=competitors,
            weekly_change=weekly_change,
            selected_keyword=_selected_kw,
        ))


async def _enrich_scan_background(
    scan_id: str,
    business_id: str,
    biz: dict,
    query: str,
    naver_place_url: str,
    req: ScanRequest,
    score: dict,
    results: dict,
    competitors: list,
    weekly_change: float,
    selected_keyword: str = "",
):
    """느린 백그라운드 enrich — smart_place Playwright + competitor Gemini + query_exposure
    scan_results / scan_analytics 테이블을 UPDATE (빠른 경로 INSERT 완료 후 실행)
    """
    import asyncio as _asyncio
    from services.ai_scanner.gemini_scanner import GeminiScanner

    _selected_kw = (selected_keyword or "").strip()
    supabase = get_client()

    # ── 1. smart_place Playwright 체크 ────────────────────────────────────────
    smart_place_check = None
    if naver_place_url:
        try:
            from services.naver_place_stats import check_smart_place_completeness
            smart_place_check = await check_smart_place_completeness(naver_place_url)
        except Exception as e:
            _logger.warning(f"smart_place_completeness failed (bg biz={business_id}): {e}")

    if smart_place_check and not smart_place_check.get("error"):
        try:
            _sp_update_payload: dict = {"smart_place_completeness_result": smart_place_check}
            _pc = smart_place_check.get("photo_categories")
            if _pc is not None:
                _sp_update_payload["photo_categories"] = _pc
            await execute(
                supabase.table("scan_results").update(_sp_update_payload).eq("id", scan_id)
            )
        except Exception as e:
            _logger.warning(f"smart_place UPDATE failed (bg scan_id={scan_id}): {e}")
        try:
            from datetime import datetime, timezone as _tz
            _bg_biz_update: dict = {
                "smart_place_auto_checked_at": datetime.now(_tz.utc).isoformat(),
            }
            if smart_place_check.get("recent_post_measured"):
                _bg_biz_update["has_recent_post"] = smart_place_check["has_recent_post"]
            if smart_place_check.get("intro_measured"):
                _bg_biz_update["has_intro"] = smart_place_check["has_intro"]
            await execute(
                supabase.table("businesses").update(_bg_biz_update).eq("id", business_id)
            )
        except Exception as e:
            _logger.warning(f"smart_place_auto_checked_at update failed (bg): {e}")
        from services.smart_place_measured import save_smart_place_measured
        await save_smart_place_measured(supabase, execute, business_id, smart_place_check)

    # ── 1.5 네이버 플레이스 통계 동기화 (review_count/avg_rating 자동 갱신) ─────
    naver_place_id_bg = (biz or {}).get("naver_place_id", "") or ""
    # naver_place_id 없으면 naver_place_url에서 숫자 ID 추출 시도
    if not naver_place_id_bg:
        import re as _re_bg
        _place_url_bg = (biz or {}).get("naver_place_url", "") or ""
        _m_bg = _re_bg.search(r"place/(\d+)", _place_url_bg)
        if _m_bg:
            naver_place_id_bg = _m_bg.group(1)
    if naver_place_id_bg:
        try:
            from services.naver_place_stats import sync_naver_place_stats as _sync_bg
            await _sync_bg(business_id, naver_place_id_bg)
        except Exception as e:
            _logger.warning(f"sync_naver_place_stats failed (bg biz={business_id}): {e}")

    # ── 1.6 블로그 언급 수 → businesses.blog_mention_count 저장 ────────────
    # 경쟁사와 동일한 측정 방식(업체명+지역 단독 쿼리)으로 정규화해 저장
    # → _advantage_lists 비교 시 측정 기준 일치 보장
    try:
        from services.competitor_place_crawler import fetch_competitor_blog_mentions as _fetch_blog_norm
        _biz_name_bg = (biz or {}).get("name", "")
        _biz_region_bg = (biz or {}).get("region", "")
        _blog_normalized_bg = 0
        if _biz_name_bg:
            _blog_normalized_bg = await _fetch_blog_norm(_biz_name_bg, _biz_region_bg)
        # fallback: naver_visibility multi-query 결과 사용
        if not _blog_normalized_bg:
            _naver_res_bg = results.get("naver") or {}
            _blog_normalized_bg = int(_naver_res_bg.get("blog_mentions") or 0)
        if _blog_normalized_bg > 0:
            await execute(
                supabase.table("businesses").update({
                    "blog_mention_count": _blog_normalized_bg,
                }).eq("id", business_id)
            )
            _logger.info(f"blog_mention_count updated (normalized) [{business_id}]: {_blog_normalized_bg}")
    except Exception as e:
        _logger.warning(f"blog_mention_count update failed (bg biz={business_id}): {e}")

    # ── 2. competitor Gemini 스캔 ──────────────────────────────────────────────
    competitor_scores: dict = {}
    if competitors:
        try:
            from services.competitor_place_crawler import compute_competitor_score
            # 경쟁사 노출은 이름을 따로 묻지 않고(유도형 환각 방지) 이번 스캔의 비유도 추천 표본 목록에서 대조한다.
            from services.competitor_ai_exposure import competitor_exposure, score_fields
            for comp in competitors:
                exp = competitor_exposure(comp["name"], (results or {}).get("gemini"), (results or {}).get("chatgpt"))
                if not exp["_measured"]:
                    _logger.warning(f"competitor exposure skipped for {comp['name']}: {exp['error']}")
                    continue
                base_score, breakdown = compute_competitor_score(comp, exp["mentioned"], exp["exposure_freq"], "")
                competitor_scores[comp["id"]] = {
                    "name": comp["name"],
                    "mentioned": exp["mentioned"],
                    "score": base_score,
                    "excerpt": "",
                    "breakdown": breakdown,
                    **score_fields(exp, comp),
                }
        except Exception as e:
            _logger.warning(f"competitor_scores scan failed (bg biz={business_id}): {e}")

    if competitor_scores:
        try:
            await execute(
                supabase.table("scan_results").update({
                    "competitor_scores": competitor_scores,
                }).eq("id", scan_id)
            )
        except Exception as e:
            _logger.warning(f"competitor_scores UPDATE failed (bg scan_id={scan_id}): {e}")

        # competitor_snapshots INSERT (익명화)
        if biz:
            comp_rows = []
            for comp_id, comp_data in competitor_scores.items():
                comp_rows.append({
                    "category": (biz or {}).get("category", req.category),
                    "region": (biz or {}).get("region", req.region),
                    "mentioned": bool(comp_data.get("mentioned")),
                    "score": int(comp_data["score"]) if comp_data.get("score") is not None else None,
                    "review_count": None,
                    "avg_rating": None,
                })
            if comp_rows:
                try:
                    await execute(supabase.table("competitor_snapshots").insert(comp_rows))
                except Exception as e:
                    _logger.warning(f"competitor_snapshots insert failed (bg biz={business_id}): {e}")

    # ── 2.5 AI 검색 화면 스크린샷 캡처 (백그라운드) ────────────────────────────
    try:
        from services.ai_search_screenshot import capture_ai_search_results as _capture_ai_ss
        _biz_name_ss = (biz or {}).get("name", req.business_name)
        _biz_cat_ss = (biz or {}).get("category", req.category) or ""
        _biz_reg_ss = (biz or {}).get("region", req.region) or ""
        _biz_kws_ss = (biz or {}).get("keywords") or []
        if _biz_name_ss and _biz_reg_ss:
            ai_screenshots = await _capture_ai_ss(
                business_name=_biz_name_ss,
                category=_biz_cat_ss,
                region=_biz_reg_ss,
                biz_id=business_id,
                keywords=_biz_kws_ss or None,
                selected_keyword=_selected_kw or None,
            )
            # Gemini + ChatGPT 듀얼 측정 결과 주입 (스캔 완료 결과 재사용, 추가 API 호출 없음)
            _gemini_r  = results.get("gemini")  or {}
            _chatgpt_r = results.get("chatgpt") or {}
            _g_ok = isinstance(_gemini_r,  dict) and not _gemini_r.get("error")
            _c_ok = isinstance(_chatgpt_r, dict) and not _chatgpt_r.get("error")
            if _g_ok or _c_ok:
                _g_freq   = int(_gemini_r.get("exposure_freq")  or 0) if _g_ok else 0
                _c_freq   = int(_chatgpt_r.get("exposure_freq") or 0) if _c_ok else 0
                _g_sample = int(_gemini_r.get("sample_size")    or 50) if _g_ok else 0
                _c_sample = int(_chatgpt_r.get("sample_size")   or 50) if _c_ok else 0
                # chatgpt(1회) 항목은 제거하고 50회 샘플 합산 결과로 교체
                ai_screenshots = [s for s in ai_screenshots if s.get("platform") != "chatgpt"]
                ai_screenshots.append({
                    "platform": "gemini",
                    "query": query,
                    "is_mentioned": bool(
                        (_gemini_r.get("mentioned") if _g_ok else False)
                        or (_chatgpt_r.get("mentioned") if _c_ok else False)
                    ),
                    "exposure_freq": _g_freq + _c_freq,
                    "sample_size":   _g_sample + _c_sample,
                    "url": None,
                    "captured_at": datetime.today().date().isoformat(),
                    "label": "Gemini·ChatGPT 동시 측정" if (_g_ok and _c_ok) else ("Gemini AI" if _g_ok else "ChatGPT"),
                })
            if ai_screenshots:
                await execute(
                    supabase.table("scan_results").update({
                        "ai_search_screenshots": ai_screenshots,
                    }).eq("id", scan_id)
                )
    except Exception as e:
        _logger.warning(f"ai_search_screenshots failed (bg biz={business_id}): {e}")

    # ── 3. query_exposure ────────────────────────────────────────────────────
    # 질의별 추가 호출(예약·근처·맛집)은 가게 이름을 질문에 넣는 유도형이라 '추천됨'이 부풀 수 있고, 읽는 곳이 없는(scan_analytics 쓰기 전용)
    # 값을 위해 스캔마다 제한 대기열 호출 3회를 쓰고 있었다 — 비유도 본 스캔의 결과(recommend)만 남기고 중단(2026-10-30).
    query_exposure = {
        "recommend": bool((results.get("gemini") or {}).get("mentioned")),
    }

    # ── 4. scan_analytics INSERT (익명화 통계) ────────────────────────────────
    comp_list = list(competitor_scores.values()) if competitor_scores else []
    comp_mentioned = [c for c in comp_list if c.get("mentioned")]
    comp_avg = round(sum(c.get("score", 0) for c in comp_list) / len(comp_list), 2) if comp_list else None
    comp_gap = round(score.get("unified_score", 0) - comp_avg, 2) if comp_avg is not None else None
    try:
        platform_mentioned = {
            label: bool((results.get(key) or {}).get("mentioned"))
            for key, label in _PLATFORM_LABELS.items()
        }
        review_count_snap = (biz or {}).get("review_count")
        avg_rating_snap   = (biz or {}).get("avg_rating")
        await execute(supabase.table("scan_analytics").insert({
            "scan_type": "full",
            "category": (biz or {}).get("category", req.category),
            "region": (biz or {}).get("region", req.region),
            "track1_score": score.get("track1_score"),
            "track2_score": score.get("track2_score"),
            "unified_score": score.get("unified_score"),
            "naver_weight": score.get("naver_weight"),
            "global_weight": score.get("global_weight"),
            "growth_stage": score.get("growth_stage"),
            "top_missing_keywords": score.get("top_missing_keywords") or [],
            "keyword_coverage": score.get("breakdown", {}).get("keyword_gap_score", 0.0) / 100,
            "platform_mentioned": platform_mentioned,
            "smart_place_score": _int_or_none(score.get("breakdown", {}).get("smart_place_completeness")),
            "competitor_count": len(comp_list),
            "competitor_mentioned_count": len(comp_mentioned),
            "competitor_avg_score": comp_avg,
            "my_vs_competitor_gap": comp_gap,
            "query_exposure": query_exposure,
            "review_count": review_count_snap,
            "avg_rating": avg_rating_snap,
        }))
    except Exception as e:
        _logger.warning(f"scan_analytics insert failed (bg full biz={business_id}): {e}")


async def _run_quick_scan(scan_id: str, req: ScanRequest):
    """백그라운드 quick scan 실행 — Gemini(10회) + 네이버
    수동 스캔 전 플랜 공통 경로 (biz 포함), 자동 스캔은 _run_full_scan 사용
    비용: ~3원/회
    """
    import asyncio as _asyncio
    from datetime import date as _date

    try:
        scanner = MultiAIScanner(mode="full")

        supabase = get_client()
        biz = (await execute(
            supabase.table("businesses")
            .select("id, name, category, region, business_type, website_url, naver_place_url, naver_place_id, keywords, review_count, avg_rating, keyword_diversity")
            .eq("id", req.business_id)
            .single()
        )).data

        # 쿼리 생성: DB 등록 키워드 우선, 없으면 카테고리 한글명 (실제 고객 검색 패턴)
        _quick_biz_keywords = (biz or {}).get("keywords") or req.keywords or []
        _quick_valid_kw = [k.strip() for k in _quick_biz_keywords if k.strip() and len(k.strip()) >= 2]
        _quick_keyword_ko = _CATEGORY_KO.get((biz or {}).get("category", req.category), req.category)
        _quick_region = (biz or {}).get("region") or req.region or ""
        if _quick_valid_kw:
            query = f"{_quick_region} {_quick_valid_kw[0]} 추천" if _quick_region else f"{_quick_valid_kw[0]} 추천"
        else:
            query = f"{_quick_region} {_quick_keyword_ko} 추천" if _quick_region else f"{_quick_keyword_ko} 추천"

        # naver_prescan 당일 결과 조회 (GitHub Actions 야간 스캔 재사용 → 프록시 소진 방지)
        _prescan_naver_q: dict = {}
        try:
            _ps_q = supabase.table("naver_prescan").select("naver_result").eq(
                "business_id", req.business_id
            ).eq("scan_date", str(_date.today())).execute()
            if _ps_q and _ps_q.data:
                _prescan_naver_q = _ps_q.data[0].get("naver_result") or {}
                if _prescan_naver_q:
                    _logger.debug("[scan/quick] naver prescan 재사용 biz=%s", req.business_id)
        except Exception as _pe_q:
            _logger.debug("[scan/quick] naver_prescan 조회 실패 (무시): %s", _pe_q)

        # 오늘 사전 스캔이 쓸 만하면 서버가 같은 네이버 브리핑 접속을 또 보내지 않는다(결과는 어차피 아래에서 덮어쓴다).
        from services.naver_prescan import prescan_usable as _prescan_usable
        result = await scanner.scan_quick(query, req.business_name, skip_naver=_prescan_usable(_prescan_naver_q))

        # prescan 결과가 있으면 덮어쓰기
        if _prescan_naver_q:
            result["naver"] = _prescan_naver_q

        # 카카오·웹사이트 결과 없이 점수 계산 (quick scan은 2개 AI만)
        from services.naver_visibility import get_naver_visibility_multi as _naver_multi_q
        try:
            _quick_multi_kws = list(dict.fromkeys(_quick_valid_kw[:3] + [_quick_keyword_ko]))[:4]
            naver_data = await _naver_multi_q(req.business_name, _quick_multi_kws, _quick_region or req.region or "", category_ko=_quick_keyword_ko)
        except Exception as e:
            _logger.warning(f"naver_visibility failed (quick): {e}")
            naver_data = {"blog_checked": False}

        combined_result = {**result}
        await attach_prior_naver(combined_result, req.business_id)   # AI 브리핑 점수를 최근 스캔과 평활화(깜빡임 완화)
        score = calculate_score(combined_result, biz or {}, naver_data=naver_data or {"blog_checked": False})

        # 같은 날 재스캔이면 prev_history가 오늘자 자기 자신이 되어 노이즈가 "주간 변화"로 둔갑함
        # — 같은 날짜면 비교 보류(0.0). (2026-08-09 점검, growth 헤드라인 버그와 동일 원인)
        prev_history = (
            await execute(
                supabase.table("score_history")
                .select("total_score, score_date")
                .not_.is_("total_score", "null")  # 순위 측정만 기록한 행(total_score NULL)은 비교 대상 아님
                .eq("business_id", req.business_id)
                .order("score_date", desc=True)
                .limit(1)
            )
        ).data
        # 네이버 측정이 빠진 스캔이 끼면 점수 차이는 변화가 아니다(services/change_signal_guard) — 비교 보류(0.0)
        from services.change_signal_guard import comparable_to_previous_scan as _cmp_prev
        _cmp_ok = await _cmp_prev(supabase, req.business_id, result.get("naver"))
        weekly_change = round(
            score["total_score"] - prev_history[0]["total_score"], 2
        ) if _cmp_ok and prev_history and prev_history[0].get("score_date") != str(_date.today()) else 0.0

        await execute(
            supabase.table("scan_results").insert({
                "id": scan_id,
                "business_id": req.business_id,
                "query_used": query,
                "gemini_result": compact_for_storage(result.get("gemini")),
                "chatgpt_result": compact_for_storage(result.get("chatgpt")),
                "naver_result": result.get("naver"),
                "exposure_freq": (result.get("gemini") or {}).get("exposure_freq", 0),
                "total_score": score["total_score"],
                "score_breakdown": score["breakdown"],
                "naver_channel_score": score.get("naver_channel_score"),
                "global_channel_score": score.get("global_channel_score"),
                "unified_score": score.get("unified_score"),
                "track1_score": score.get("track1_score"),
                "track2_score": score.get("track2_score"),
                "keyword_coverage": score.get("breakdown", {}).get("keyword_gap_score", 0.0) / 100,
            })
        )

        # score_history upsert (score_breakdown 포함, 미존재 시 graceful fallback)
        _sh_payload_full = {
            "business_id": req.business_id,
            "score_date": str(_date.today()),
            "total_score": score["total_score"],
            "exposure_freq": (result.get("gemini") or {}).get("exposure_freq", 0),
            "sample_size": (result.get("gemini") or {}).get("sample_size") or None,
            "rank_in_category": 0,
            "total_in_category": 0,
            "weekly_change": weekly_change,
            "naver_channel_score": score.get("naver_channel_score"),
            "global_channel_score": score.get("global_channel_score"),
            "unified_score": score.get("unified_score"),
            "track1_score": score.get("track1_score"),
            "track2_score": score.get("track2_score"),
            "score_breakdown": score.get("breakdown"),
        }
        try:
            await execute(
                supabase.table("score_history").upsert(_sh_payload_full, on_conflict="business_id,score_date")
            )
        except Exception as _sh_err:
            if "score_breakdown" in str(_sh_err) or "sample_size" in str(_sh_err):
                _logger.warning(f"score_history 신규 컬럼 미존재 — fallback 저장 (quick): {_sh_err}")
                _sh_payload_full.pop("score_breakdown", None)
                _sh_payload_full.pop("sample_size", None)
                try:
                    await execute(
                        supabase.table("score_history").upsert(_sh_payload_full, on_conflict="business_id,score_date")
                    )
                except Exception as _sh_err2:
                    _logger.warning(f"score_history full-scan fallback failed: {_sh_err2}")
            else:
                _logger.warning(f"score_history full-scan upsert failed (biz={req.business_id}): {_sh_err}")

        _cache.delete(f"sentiment:{req.business_id}")

    except Exception as e:
        _logger.error(f"Quick scan failed (biz={req.business_id}): {e}")


async def _auto_generate_guide(business_id: str, scan_id: str) -> None:
    """풀스캔 완료 후 가이드 자동 생성 백그라운드 태스크.

    - 오늘 날짜에 이미 가이드가 생성된 경우 스킵 (중복 방지)
    - 실패해도 예외를 전파하지 않음 (메인 스캔 결과에 영향 없음)
    """
    try:
        from datetime import date
        from models.schemas import GuideRequest
        from routers.guide import _generate_and_save

        supabase = get_client()

        # 오늘 이미 (개선) 가이드가 생성됐으면 스킵 — context 필터 필수(2026-09-02):
        # 필터 없으면 오늘 ad_defense·faq_draft 등 다른 기능만 썼는데도 "이미 생성됨"으로
        # 오판해 실제 개선 가이드 자동 생성이 스킵됨
        today_start = date.today().isoformat() + "T00:00:00"
        existing = await execute(
            supabase.table("guides")
            .select("id", count="exact")
            .eq("business_id", business_id)
            .in_("context", ["location_based", "non_location"])
            .gte("generated_at", today_start)
        )
        if existing.count and existing.count > 0:
            _logger.info(f"Auto guide skipped (already generated today): biz={business_id}")
            return

        guide_req = GuideRequest(business_id=business_id, scan_id=scan_id)
        # _generate_and_save는 실패를 삼키고 False를 돌려준다 — 실패했는데 "생성됨"으로 기록하지 않는다(2026-11-04 가입 후 체험에서 None 비교 실패 뒤에도 성공 로그가 찍혔다)
        _ok = await _generate_and_save(guide_req)
        if _ok is False:
            _logger.warning(f"Auto guide NOT generated: scan_id={scan_id} biz={business_id} (실패 사유는 'Guide generation failed' 로그 참고)")
        else:
            _logger.info(f"Auto guide generated: scan_id={scan_id}")
    except Exception as e:
        _logger.warning(f"Auto guide generation failed (biz={business_id}, scan={scan_id}): {e}")


async def _run_full_scan(scan_id: str, req: ScanRequest):
    """백그라운드 전체 스캔 실행 — run_basic_trial() 전용(가입 후 1회 무료체험).

    구독자 정기 스캔(jobs.py의 daily_scan_all)과 채널 구성(4~5채널, AI탭 포함)은
    동일하되 표본만 50회로 낮춰 구독 시(100회)와 차별화한다(2026-08-06).
    """
    import asyncio as _asyncio
    from datetime import date as _date
    from services.ai_scanner.gemini_scanner import GeminiScanner
    from services.kakao_visibility import get_kakao_visibility
    from services.website_checker import check_website_seo

    try:
        scanner = MultiAIScanner(mode="full")

        supabase = get_client()
        biz = (await execute(supabase.table("businesses").select("id, name, category, region, address, business_type, website_url, naver_place_url, keywords, naver_place_id, google_place_id, kakao_place_id, review_count, avg_rating, keyword_diversity, receipt_review_count, has_faq, has_recent_post, has_intro, review_sample, blog_keyword_coverage, blog_analysis_json, blog_latest_post_date, blog_analyzed_at, blog_url").eq("id", req.business_id).single())).data

        # AI 스캔 + 카카오 가시성 + 웹사이트 SEO + 스마트플레이스 병렬 실행
        keyword_ko = _CATEGORY_KO.get((biz or {}).get("category", req.category), req.category)

        # 쿼리 생성: 짧은 변형 + 긴 자연어 질의(롱테일 2.5배 대응) 단일 소스
        _full_biz_keywords = (biz or {}).get("keywords") or req.keywords or []
        _full_valid_kw = [k.strip() for k in _full_biz_keywords if k.strip() and len(k.strip()) >= 2]
        _full_region = (biz or {}).get("region") or req.region or ""
        _primary_kw = _full_valid_kw[0] if _full_valid_kw else keyword_ko
        _scan_queries = _build_ai_scan_queries(_full_region, _primary_kw)
        query = _scan_queries[0]  # Playwright·네이버 단일 쿼리용 (짧은 쿼리 유지)
        naver_place_url = (biz or {}).get("naver_place_url", "") or ""
        naver_place_id_biz = (biz or {}).get("naver_place_id", "") or ""
        # 플레이스 ID가 없으면 검색 화면에서 자동 확정(이름 일치 1곳일 때만, businesses에 저장) — 2026-10-26.
        # ID가 없으면 리뷰·소식·소개글·키워드 순위가 수집되지 않아 유명한 가게도 저평가된다.
        # scan_all() 호출 전이라 PLAYWRIGHT_SEMAPHORE를 쥔 상태가 아님(중첩 획득 없음).
        # 위 businesses select에 address가 있어야 한다: 주소가 없으면 resolver가 이름이 1곳과 일치해도 "unverified"로 끝내 ID를 저장하지 않는다
        # (2026-11-04 가입 후 체험에서 어니언 성수가 점검 없이 끝난 원인, tests/test_full_scan_place_resolution.py).
        if not naver_place_id_biz and biz:
            try:
                from services.naver_place_resolver import ensure_naver_place_id, is_naver_place_url, canonical_place_url
                naver_place_id_biz = await ensure_naver_place_id(biz) or ""
                if naver_place_id_biz:
                    biz = {**biz, "naver_place_id": naver_place_id_biz}
                    if not is_naver_place_url(naver_place_url):
                        naver_place_url = canonical_place_url(naver_place_id_biz)
            except Exception as _pr_e:
                _logger.warning(f"[scan/full] 플레이스 ID 자동 확정 실패(무시) biz={req.business_id}: {_pr_e}")
        from services.naver_place_resolver import is_naver_place_url as _is_np_url
        if naver_place_url and not _is_np_url(naver_place_url):
            naver_place_url = ""  # 가게 홈페이지 등 네이버가 아닌 주소로는 스마트플레이스 점검을 하지 않는다
        if not naver_place_url and naver_place_id_biz:
            naver_place_url = f"https://map.naver.com/p/entry/place/{naver_place_id_biz}"
        from services.naver_place_stats import check_smart_place_completeness, sync_naver_place_stats as _sync_place_stats
        from services.naver_visibility import get_naver_visibility_multi as _naver_multi_f
        _full_multi_kws = list(dict.fromkeys(_full_valid_kw[:3] + [keyword_ko]))[:4]

        # naver_prescan 당일 결과 조회 (GitHub Actions 야간 스캔 재사용 → 프록시 소진 방지)
        _prescan_naver_f: dict = {}
        try:
            _ps_f = supabase.table("naver_prescan").select("naver_result").eq(
                "business_id", req.business_id
            ).eq("scan_date", str(_date.today())).execute()
            if _ps_f and _ps_f.data:
                _prescan_naver_f = _ps_f.data[0].get("naver_result") or {}
                if _prescan_naver_f:
                    _logger.debug("[scan/full] naver prescan 재사용 biz=%s", req.business_id)
        except Exception as _pe_f:
            _logger.debug("[scan/full] naver_prescan 조회 실패 (무시): %s", _pe_f)

        # 오늘 사전 스캔이 쓸 만하면 서버가 같은 네이버 브리핑 접속을 또 보내지 않는다(결과는 아래에서 덮어쓴다).
        from services.naver_prescan import prescan_usable as _prescan_usable
        result, kakao_data, website_check, smart_place_check, naver_visibility_full, place_stats_fresh = await _asyncio.gather(
            scanner.scan_all(_scan_queries, req.business_name, sample_size=50,
                             skip_naver=_prescan_usable(_prescan_naver_f),
                             gemini_sample_size=interactive_sample_count(50)),   # 사용자가 기다리는 체험 — Gemini 표본을 시간 예산에 맞춘다
            get_kakao_visibility(req.business_name, keyword_ko, req.region),
            check_website_seo((biz or {}).get("website_url", "")),
            check_smart_place_completeness(naver_place_url) if naver_place_url else _asyncio.sleep(0),
            _naver_multi_f(req.business_name, _full_multi_kws, (biz or {}).get("region") or req.region or "", category_ko=keyword_ko),
            _sync_place_stats(req.business_id, naver_place_id_biz) if naver_place_id_biz else _asyncio.sleep(0),
            return_exceptions=True,
        )
        if isinstance(result, Exception):
            raise result
        # prescan 결과가 있으면 scan_all의 naver 결과 덮어쓰기
        if _prescan_naver_f:
            result["naver"] = _prescan_naver_f
        if isinstance(kakao_data, Exception):
            _logger.warning(f"kakao_visibility failed (full): {kakao_data}")
            kakao_data = None
        if isinstance(website_check, Exception):
            _logger.warning(f"website_checker failed (full): {website_check}")
            website_check = None
        if isinstance(smart_place_check, Exception):
            _logger.warning(f"smart_place_completeness failed (full): {smart_place_check}")
            smart_place_check = None
        elif not naver_place_url:
            smart_place_check = None
        if isinstance(naver_visibility_full, Exception):
            _logger.warning(f"naver_visibility failed (full): {naver_visibility_full}")
            naver_visibility_full = {}
        # 최신 리뷰 수·평점으로 biz 딕셔너리 갱신 (점수 계산에 즉시 반영)
        if isinstance(place_stats_fresh, dict) and not place_stats_fresh.get("error"):
            if place_stats_fresh.get("review_count") is not None:
                biz = {**(biz or {}), "review_count": place_stats_fresh["review_count"]}
            if place_stats_fresh.get("avg_rating"):
                biz = {**biz, "avg_rating": place_stats_fresh["avg_rating"]}
        # SmartPlace 체크 결과를 biz에 즉시 반영 — DB 업데이트(하단) 전에 점수 계산이 먼저 실행되므로
        # has_recent_post/has_intro를 여기서 병합해야 스캔 시점 실측값이 점수에 반영된다
        # 2026-10-27: 측정하지 못한 항목(*_measured=False: 차단·로딩 미완료)은 병합하지 않는다 — 측정 불가(None→False)가
        # 사용자가 직접 체크해 둔 값을 덮어써 점수를 깎지 않게 한다.
        if isinstance(smart_place_check, dict) and not smart_place_check.get("error"):
            if "has_recent_post" in smart_place_check and smart_place_check.get("recent_post_measured", True) is not False:
                biz = {**(biz or {}), "has_recent_post": smart_place_check["has_recent_post"]}
            if "has_intro" in smart_place_check and smart_place_check.get("intro_measured", True) is not False:
                biz = {**(biz or {}), "has_intro": smart_place_check["has_intro"]}

        # AI탭 결과 — scan_all() 내부에서 이미 스캔 완료(_scan_queries[:4], multi_scanner.py 참고).
        # 2026-07-14 수정: 기존엔 이 result를 버리고 별도로 scan_batch()를 다시 호출해
        # Naver AI탭을 스캔당 최대 6회(scan_all 4회 + 중복 2회)까지 조회하고 있었음
        # (호출 그래프 확인: jobs.py의 daily_scan_all은 이미 result["naver_ai_tab"]만 사용 —
        # 이 엔드포인트만 별도로 재스캔하던 것으로, 의도된 재시도가 아니라 중복 구현이었음).
        # 재스캔 제거 후 result["naver_ai_tab"]에서 바로 파생 — Naver 접근 횟수 감소.
        from services.ai_scanner import naver_ai_tab_scanner as _naver_ai_tab
        _ai_tab_visible: "bool | None" = None
        _ai_tab_excerpt: "str | None" = None
        _ai_tab_raw_full = result.get("naver_ai_tab") or {}
        if _ai_tab_raw_full:
            # tab_available=True(AI탭 섹션 DOM 존재) 인 경우만 visible로 인정
            # body fallback(tab_available=False)만으로 mentioned=True 시 거짓 양성 방지
            _ai_tab_visible = any(
                bool((r or {}).get("mentioned")) and bool((r or {}).get("tab_available"))
                for r in _ai_tab_raw_full.values()
            )
            _ai_tab_excerpt = next(
                ((r or {}).get("excerpt") for r in _ai_tab_raw_full.values()
                 if (r or {}).get("excerpt") and (r or {}).get("tab_available")),
                None,
            )

        # 이번 스캔에서 AI탭이 측정되지 않았으면(비활성·차단·타임아웃) 최근 실측값 carry-forward
        # — "측정 예정"으로 되돌아가 보이는 플리커 방지
        if _ai_tab_visible is None:
            _ai_tab_visible, _ai_tab_excerpt = await _naver_ai_tab.get_last_known_visibility(req.business_id)

        # naver_data: naver_visibility_multi 결과 + AI 브리핑 스캔 결과 병합
        naver_scanner_result_full = result.get("naver") or {}
        # 가시성 조회가 실패(예외·빈 결과)했으면 블로그 "모름"으로 표시 — 표시 없이 비면 블로그 0건(최하점)으로 계산된다
        naver_data_full = {**(naver_visibility_full if isinstance(naver_visibility_full, dict) and naver_visibility_full else {"blog_checked": False}), **naver_scanner_result_full}

        # 카카오·웹사이트 결과를 병합해 채널 점수 계산
        combined_result = {**result, "kakao": kakao_data or {}, "website_check": website_check or {}}
        # 블로그 covered 키워드를 biz에 병합해 score_engine cold start 개선
        _blog_json_full = (biz or {}).get("blog_analysis_json") or {}
        _blog_kw_cov_full2 = _blog_json_full.get("keyword_coverage")
        _blog_covered_full = (_blog_kw_cov_full2.get("present") if isinstance(_blog_kw_cov_full2, dict) else None) or []
        if isinstance(_blog_covered_full, list) and _blog_covered_full:
            biz = {**(biz or {}), "blog_covered_keywords": " ".join(_blog_covered_full)}
        _blog_kw_cov_full = float((biz or {}).get("blog_keyword_coverage") or 0)
        _full_kw_rate = _blog_kw_cov_full / 100 if _blog_kw_cov_full >= 10 else None
        await attach_prior_naver(combined_result, req.business_id)   # AI 브리핑 점수를 최근 스캔과 평활화(깜빡임 완화)
        score = calculate_score(combined_result, biz or {}, naver_data=naver_data_full, keyword_coverage_rate=_full_kw_rate)

        # weekly_change 계산 (이전 score_history 기준)
        # 같은 날 재스캔이면 prev_history가 오늘자 자기 자신이 되어 노이즈가 "주간 변화"로 둔갑함
        # — 같은 날짜면 비교 보류(0.0). (2026-08-09 점검, growth 헤드라인 버그와 동일 원인)
        prev_history = (
            await execute(
                supabase.table("score_history")
                .select("total_score, score_date")
                .not_.is_("total_score", "null")  # 순위 측정만 기록한 행(total_score NULL)은 비교 대상 아님
                .eq("business_id", req.business_id)
                .order("score_date", desc=True)
                .limit(1)
            )
        ).data
        # 네이버 측정이 빠진 스캔이 끼면 점수 차이는 변화가 아니다(services/change_signal_guard) — 비교 보류(0.0)
        from services.change_signal_guard import comparable_to_previous_scan as _cmp_prev
        _cmp_ok = await _cmp_prev(supabase, req.business_id, result.get("naver"))
        weekly_change = round(
            score["total_score"] - prev_history[0]["total_score"], 2
        ) if _cmp_ok and prev_history and prev_history[0].get("score_date") != str(_date.today()) else 0.0

        # 경쟁사 단일 스캔으로 competitor_scores 계산 — 크롤링 실측 필드도 함께 조회
        # (compute_competitor_score()가 Gemini "미언급" 판정 시에도 경쟁사별 차등 점수를 내는 데 사용)
        competitors = (
            await execute(
                supabase.table("competitors")
                .select(
                    "id, name, naver_review_count, naver_avg_rating, has_intro, has_menu, "
                    "has_recent_post, blog_mention_count, website_seo_score, comp_keywords, detail_synced_at"
                )
                .eq("business_id", req.business_id)
                .eq("is_active", True)
            )
        ).data or []
        competitor_scores: dict = {}
        comp_by_id: dict = {c["id"]: c for c in competitors}
        if competitors:
            try:
                from services.competitor_place_crawler import compute_competitor_score
                from services.competitor_ai_exposure import competitor_exposure, score_fields
                _scan_res = result if isinstance(result, dict) else {}
                for comp in competitors:
                    exp = competitor_exposure(comp["name"], _scan_res.get("gemini"), _scan_res.get("chatgpt"))
                    if not exp["_measured"]:
                        _logger.warning(f"competitor exposure skipped for {comp['name']}: {exp['error']}")
                        continue
                    base_score, breakdown = compute_competitor_score(comp, exp["mentioned"], exp["exposure_freq"], "")
                    competitor_scores[comp["id"]] = {
                        "name": comp["name"],
                        "mentioned": exp["mentioned"],
                        "score": base_score,
                        "excerpt": "",
                        "breakdown": breakdown,
                        **score_fields(exp, comp),
                    }
            except Exception as e:
                _logger.warning(f"competitor_scores scan failed (full biz={req.business_id}): {e}")

        # 경쟁사별 AI 노출 현황을 competitor_snapshots에 저장 (익명화)
        if competitor_scores and biz:
            comp_rows = []
            for comp_id, comp_data in competitor_scores.items():
                _src = comp_by_id.get(comp_id, {})
                comp_rows.append({
                    "category": (biz or {}).get("category", req.category),
                    "region": (biz or {}).get("region", req.region),
                    "mentioned": bool(comp_data.get("mentioned")),
                    "score": int(comp_data["score"]) if comp_data.get("score") is not None else None,
                    "review_count": _src.get("naver_review_count"),
                    "avg_rating": _src.get("naver_avg_rating"),
                })
            if comp_rows:
                try:
                    await execute(supabase.table("competitor_snapshots").insert(comp_rows))
                except Exception as e:
                    _logger.warning(f"competitor_snapshots insert failed (full biz={req.business_id}): {e}")

        # 경쟁사 통계 계산 (scan_analytics용)
        comp_list_full = list(competitor_scores.values()) if competitor_scores else []
        comp_mentioned_full = [c for c in comp_list_full if c.get("mentioned")]
        comp_avg_full = round(sum(c.get("score", 0) for c in comp_list_full) / len(comp_list_full), 2) if comp_list_full else None
        comp_gap_full = round(score.get("unified_score", 0) - comp_avg_full, 2) if comp_avg_full is not None else None

        # query_exposure — 유도형 추가 호출 3회 중단(위 _enrich 경로와 같은 이유, 2026-10-30)
        query_exposure_full = {
            "recommend": bool((result.get("gemini") or {}).get("mentioned")),  # 기존 결과 재활용
        }

        # 리뷰 스냅샷 변수
        review_count_snap_full = (biz or {}).get("review_count")
        avg_rating_snap_full   = (biz or {}).get("avg_rating")

        # top_missing_keywords 계산 (keyword_taxonomy)
        _full_top_missing: list[str] = []
        try:
            from services.keyword_taxonomy import analyze_keyword_coverage as _akc_full
            from services.keyword_resolver import get_user_keyword_prefs as _gkp_full
            # 등록 키워드 포함: 스마트플레이스에 등록된 키워드는 "있는 것"으로 처리
            _full_biz_kw_list = (biz or {}).get("keywords") or []
            if not isinstance(_full_biz_kw_list, list):
                _full_biz_kw_list = []
            _full_biz_kw_text = " ".join(_full_biz_kw_list)
            _full_review_text = (biz or {}).get("review_sample", "") or ""
            if not _full_review_text:
                _naver_res = result.get("naver") or {}
                _full_review_text = " ".join(str(b.get("title", "")) for b in (_naver_res.get("top_blogs") or []))
            # blog_analysis_json.keyword_coverage.present — 블로그에 실제로 존재하는 키워드는 "있는 것"으로 처리
            _blog_kw_json = (biz or {}).get("blog_analysis_json") or {}
            _blog_kw_cov_f = _blog_kw_json.get("keyword_coverage")
            _blog_covered_kws = (_blog_kw_cov_f.get("present") if isinstance(_blog_kw_cov_f, dict) else None) or []
            _full_blog_kw_text = " ".join(_blog_covered_kws) if isinstance(_blog_covered_kws, list) else ""
            _full_intro_draft = ((biz or {}).get("naver_intro_draft") or "").strip()
            # 등록 키워드 앞에 추가 (우선순위 높음)
            _full_combined_text = " ".join(filter(None, [_full_biz_kw_text, _full_review_text, _full_intro_draft, _full_blog_kw_text]))
            # 사용자 맞춤 키워드 prefs 반영
            _full_excluded_kw: list[str] = []
            _full_custom_kw: list[str] = list(_full_biz_kw_list)
            try:
                _pf = await _gkp_full(req.business_id, supabase)
                _full_excluded_kw = _pf.get("excluded") or []
                for ck in (_pf.get("custom") or []):
                    if ck and ck not in _full_custom_kw:
                        _full_custom_kw.append(ck)
            except Exception as _e:
                _logger.warning(f"full keyword_prefs lookup failed: {_e}")
            _full_kw_analysis = _akc_full(
                req.category,
                [_full_combined_text] if _full_combined_text else [],
                business_keywords=_full_custom_kw,
                excluded_keywords=_full_excluded_kw or None,
            )
            _full_missing_all = _full_kw_analysis.get("missing", [])
            # 서브카테고리 메타 빌드 (weight 순 이미 정렬돼 있음 — analyze_keyword_coverage가 보장)
            try:
                from services.keyword_taxonomy import KEYWORD_TAXONOMY as _FULL_TAX, normalize_category as _full_norm_cat
                _full_industry = _FULL_TAX.get(
                    _full_norm_cat(req.category),
                    {}
                )
                _full_kw_meta: dict[str, str] = {}
                for _sn, _sd in (_full_industry or {}).items():
                    for _k in _sd.get("keywords", []):
                        if _k not in _full_kw_meta:
                            _full_kw_meta[_k] = _sn
            except Exception as _e:
                _logger.warning("[full scan] keyword_taxonomy load failed (keyword_gap_score→0): %s", _e)
                _full_industry = {}
                _full_kw_meta = {}
            # round-robin: 서브카테고리에서 1개씩 순환 — 블록 편향 방지 (dict 삽입 순서 = weight 순)
            if _full_missing_all:
                _f_by_sub: dict[str, list[str]] = {}
                for _kw in _full_missing_all:
                    _f_by_sub.setdefault(_full_kw_meta.get(_kw, "_etc"), []).append(_kw)
                _f_div: list[str] = []
                _f_max = max(len(v) for v in _f_by_sub.values())
                for _r in range(_f_max):
                    for _sub, _lst in _f_by_sub.items():
                        if _r < len(_lst):
                            _f_div.append(_lst[_r])
                    if len(_f_div) >= 8:
                        break
                _full_missing_all = _f_div
            # 서브카테고리별 최대 2개 제한 (round-robin 이후 안전망)
            _full_subcat_count: dict[str, int] = {}
            _full_capped: list[str] = []
            for _kw in _full_missing_all:
                _sub = _full_kw_meta.get(_kw, "_etc")
                if _sub == "_etc" or _full_subcat_count.get(_sub, 0) < 2:
                    _full_capped.append(_kw)
                    if _sub != "_etc":
                        _full_subcat_count[_sub] = _full_subcat_count.get(_sub, 0) + 1
                if len(_full_capped) >= 8:
                    break
            _full_top_missing = _full_capped
        except Exception as e:
            _logger.warning(f"keyword_taxonomy failed (full): {e}")

        # naver_result에 AI탭 측정 결과 주입 — briefing_engine.simulate_ai_tab_answer()가
        # naver_result["in_ai_tab"] 키로 measured/estimated 배지를 판정하므로 필수
        _naver_result_full = {**(result.get("naver") or {})}
        if _ai_tab_visible is not None:
            _naver_result_full["in_ai_tab"] = _ai_tab_visible
        # P3 멀티채널 결과 — NAVER_MULTICH_ENABLED=true 시 naver_result에 포함 (DB 컬럼 추가 없음)
        if result.get("naver_cafe"):
            _naver_result_full["cafe_result"] = result["naver_cafe"]
        if result.get("naver_jisik"):
            _naver_result_full["jisik_result"] = result["naver_jisik"]

        await execute(
            supabase.table("scan_results").insert(
                {
                    "id": scan_id,
                    "business_id": req.business_id,
                    "query_used": query,
                    "gemini_result": compact_for_storage(result.get("gemini")),
                    "chatgpt_result": compact_for_storage(result.get("chatgpt")),
                    "naver_result": _naver_result_full,
                    "google_result": result.get("google"),
                    "kakao_result": kakao_data or None,
                    "website_check_result": website_check or None,
                    "exposure_freq": result.get("gemini", {}).get("exposure_freq", 0),
                    "total_score": score["total_score"],
                    "score_breakdown": score["breakdown"],
                    "naver_channel_score": score.get("naver_channel_score"),
                    "global_channel_score": score.get("global_channel_score"),
                    "unified_score": score.get("unified_score"),
                    "track1_score": score.get("track1_score"),
                    "track2_score": score.get("track2_score"),
                    "naver_weight": score.get("naver_weight"),
                    "global_weight": score.get("global_weight"),
                    "growth_stage": score.get("growth_stage"),
                    "growth_stage_label": score.get("growth_stage_label"),
                    "is_keyword_estimated": score.get("is_keyword_estimated", False),
                    "top_missing_keywords": _full_top_missing or [],
                    "keyword_coverage": score.get("breakdown", {}).get("keyword_gap_score", 0.0) / 100,
                    "competitor_scores": competitor_scores or None,
                    "smart_place_completeness_result": smart_place_check or None,
                    "photo_categories": (smart_place_check.get("photo_categories") if isinstance(smart_place_check, dict) else None) or None,
                    "blog_post_count": int(_blog_json_full.get("post_count") or 0) or None,
                    "blog_ai_readiness": float(_blog_json_full.get("ai_readiness_score") or 0) or None,
                    "blog_keyword_coverage": _blog_kw_cov_full or None,
                    "blog_platform": _blog_json_full.get("platform") or None,
                    "blog_top_recommendation": (_blog_json_full.get("top_recommendation") or "")[:500] or None,
                    "naver_ai_tab_visible": _ai_tab_visible,
                    "naver_ai_tab_excerpt": _ai_tab_excerpt or None,
                    "naver_reservation_linked": (smart_place_check.get("has_reservation") if isinstance(smart_place_check, dict) else None),
                }
            )
        )
        _cache.delete(f"sentiment:{req.business_id}")

        # smart_place 자동 분석 결과 DB 업데이트 (스마트플레이스 URL 있는 경우)
        if naver_place_url and smart_place_check and not smart_place_check.get("error"):
            try:
                from datetime import datetime, timezone as _tz
                sp_update: dict = {
                    "smart_place_auto_checked_at": datetime.now(_tz.utc).isoformat(),
                }
                # has_faq / has_recent_post / has_intro 동기화
                if "has_faq" in smart_place_check:
                    sp_update["has_faq"] = smart_place_check["has_faq"]
                if smart_place_check.get("recent_post_measured"):
                    sp_update["has_recent_post"] = smart_place_check["has_recent_post"]
                if smart_place_check.get("intro_measured"):
                    sp_update["has_intro"] = smart_place_check["has_intro"]
                # sp_completeness_json 전체 저장 (가이드 프롬프트에서 활용)
                try:
                    sp_update["sp_completeness_json"] = smart_place_check
                except Exception as e:
                    _logger.warning("sp_update sp_completeness_json 직렬화 실패: %s", e)
                await execute(
                    supabase.table("businesses").update(sp_update).eq("id", req.business_id)
                )
            except Exception as e:
                _logger.warning(f"smart_place update failed: {e}")
            from services.smart_place_measured import save_smart_place_measured
            await save_smart_place_measured(supabase, execute, req.business_id, smart_place_check)

        # ai_citations 저장 (언급 여부 관계없이 모든 플랫폼 저장)
        # mention_format 판정은 naver_scanner의 공유 헬퍼로 통합(2026-07-18)
        from services.ai_scanner.naver_scanner import extract_my_blog_id, compute_naver_mention_format
        _my_blog_id2 = extract_my_blog_id((biz or {}).get("blog_url") or "")

        citation_rows = []
        for key, label in _PLATFORM_LABELS.items():
            r = result.get(key) or {}
            if not r:
                continue
            # Naver: keyword_results가 있으면 키워드별 개별 저장 (in_briefing 여부 모두)
            if key == "naver" and r.get("keyword_results"):
                for kw_r in r["keyword_results"]:
                    _my_format2 = compute_naver_mention_format(_my_blog_id2, kw_r)
                    citation_rows.append({
                        "scan_id": scan_id,
                        "business_id": req.business_id,
                        "platform": "naver",
                        "query": kw_r.get("_query_used") or query,
                        "mentioned": bool(kw_r.get("in_briefing")),
                        "excerpt": (kw_r.get("excerpt") or "").strip()[:500],
                        "sentiment": "neutral",
                        "mention_type": "information",
                        "source_url": (kw_r.get("source_urls") or [None])[0],
                        "source_blog_id": (kw_r.get("source_blog_ids") or [None])[0],
                        "mention_format": _my_format2,
                    })
            elif "mentioned" in r or "exposure_freq" in r:
                # sample_n 결과(exposure_freq) + 단일 호출(mentioned) 모두 호환
                _mentioned = bool(r.get("mentioned")) or (r.get("exposure_freq", 0) > 0)
                _excerpt_src = r.get("excerpt") or r.get("content")
                if not _excerpt_src and r.get("citations"):
                    _excerpt_src = r["citations"][0] if r["citations"] else ""
                _exc_text = (_excerpt_src or "").strip()[:500]
                citation_rows.append({
                    "scan_id": scan_id,
                    "business_id": req.business_id,
                    "platform": key,
                    "query": query,
                    "mentioned": _mentioned,
                    "excerpt": _exc_text,
                    "sentiment": r.get("sentiment") or "neutral",
                    "mention_type": r.get("mention_type") or "information",
                })
        if citation_rows:
            try:
                await execute(supabase.table("ai_citations").insert(citation_rows))
            except Exception as e:
                _logger.warning(f"ai_citations insert failed (biz={req.business_id}): {e}")

        # keyword_diversity 업데이트
        try:
            keywords = (biz or {}).get("keywords") or []
            if keywords:
                all_text = " ".join(
                    str((result.get(p) or {}).get("excerpt") or "") +
                    str((result.get(p) or {}).get("content") or "")
                    for p in _PLATFORM_LABELS
                ).lower()
                matched = sum(1 for kw in keywords if kw.lower() in all_text)
                diversity = round(matched / len(keywords), 2)
                await execute(supabase.table("businesses").update({"keyword_diversity": diversity}).eq("id", req.business_id))
        except Exception as e:
            _logger.warning(f"keyword_diversity update failed (biz={req.business_id}): {e}")

        # scan_analytics 저장 (익명화 통계)
        try:
            platform_mentioned_full = {
                label: bool((result.get(key) or {}).get("mentioned"))
                for key, label in _PLATFORM_LABELS.items()
            }
            await execute(supabase.table("scan_analytics").insert({
                "scan_type": "full",
                "category": (biz or {}).get("category", req.category),
                "region": (biz or {}).get("region", req.region),
                "track1_score": score.get("track1_score"),
                "track2_score": score.get("track2_score"),
                "unified_score": score.get("unified_score"),
                "naver_weight": score.get("naver_weight"),
                "global_weight": score.get("global_weight"),
                "growth_stage": score.get("growth_stage"),
                "top_missing_keywords": score.get("top_missing_keywords") or [],
                "keyword_coverage": score.get("breakdown", {}).get("keyword_gap_score", 0.0) / 100,
                "platform_mentioned": platform_mentioned_full,
                "smart_place_score": _int_or_none(score.get("breakdown", {}).get("smart_place_completeness")),
                "competitor_count": len(comp_list_full),
                "competitor_mentioned_count": len(comp_mentioned_full),
                "competitor_avg_score": comp_avg_full,
                "my_vs_competitor_gap": comp_gap_full,
                "query_exposure": query_exposure_full,
                "review_count": review_count_snap_full,
                "avg_rating": avg_rating_snap_full,
            }))
        except Exception as e:
            _logger.warning(f"scan_analytics insert failed (full biz={req.business_id}): {e}")

        # review_snapshots 저장 (리뷰 시계열)
        if review_count_snap_full is not None:
            try:
                await execute(supabase.table("review_snapshots").insert({
                    "business_id": req.business_id,
                    "review_count": review_count_snap_full,
                    "avg_rating": avg_rating_snap_full,
                }))
            except Exception as e:
                _logger.warning(f"review_snapshots insert failed (full biz={req.business_id}): {e}")

        # score_history 저장 (30일 추세용)
        try:
            await execute(
                supabase.table("score_history").upsert({
                    "business_id": req.business_id,
                    "score_date": str(_date.today()),
                    "total_score": score["total_score"],
                    "exposure_freq": result.get("gemini", {}).get("exposure_freq", 0),
                    "sample_size": result.get("gemini", {}).get("sample_size") or None,
                    "rank_in_category": 0,
                    "total_in_category": 0,
                    "weekly_change": weekly_change,
                    "naver_channel_score": score.get("naver_channel_score"),
                    "global_channel_score": score.get("global_channel_score"),
                }, on_conflict="business_id,score_date")
            )

            # rank_in_category 계산 — 카테고리 내 전 사업장 최신 점수 기준
            if biz:
                rank_in_category, total_in_category = await _calc_rank_in_category(
                    supabase, biz.get("category", ""), req.business_id, score["total_score"],
                )
                await execute(
                    supabase.table("score_history").update({
                        "rank_in_category": rank_in_category,
                        "total_in_category": total_in_category,
                    }).eq("business_id", req.business_id).eq("score_date", str(_date.today()))
                )
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning(f"score_history save failed: {e}")

        # 풀스캔 완료 후 가이드 자동 생성 (백그라운드, 메인 스캔 흐름에 영향 없음)
        import asyncio as _asyncio_guide
        _asyncio_guide.create_task(_auto_generate_guide(req.business_id, scan_id))

    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"Full scan failed: {e}")


# ── v3.6 — Trial Conversion Funnel (2026-04-24) ──────────────────────────
# /api/scan/trial-claim : 비로그인 trial 사용자가 결과 페이지에서 이메일 입력 →
#                         Supabase Auth 매직 링크 발송 + claimed_at 기록
# /api/scan/trial-attach: 가입 완료된 사용자가 자기 trial_id를 본인 계정에 흡수

# IP 기반 분당 3회 제한 (이메일 폭격 방지)
_TRIAL_CLAIM_LIMIT_PER_MIN = 3
_TRIAL_CLAIM_WINDOW_SEC    = 60


def _check_trial_claim_rate_limit(ip: str) -> None:
    """IP당 분당 3회 trial-claim 제한"""
    key = f"trial_claim_ip:{ip}"
    count: int = _cache.get(key) or 0
    if count >= _TRIAL_CLAIM_LIMIT_PER_MIN:
        raise HTTPException(
            status_code=429,
            detail={
                "code": "CLAIM_RATE_LIMIT",
                "message": "잠시 후 다시 시도해 주세요 (분당 3회 제한).",
                "retry_after": _TRIAL_CLAIM_WINDOW_SEC,
            },
        )
    if count == 0:
        _cache.set(key, 1, _TRIAL_CLAIM_WINDOW_SEC)
    else:
        _cache.set(key, count + 1, _TRIAL_CLAIM_WINDOW_SEC)


@router.post("/trial-claim")
async def trial_claim(req: TrialClaimRequest, request: Request):
    """무료 체험 결과 보관 + 매직 링크 발송 (비로그인 깔때기 진입점).

    Flow:
      1. trial_id 조회 (없으면 404)
      2. 이미 claimed_at 있으면 200 + "이미 처리됨"
      3. services.trial_conversion.claim_trial(...) 호출
      4. trial_scans.claimed_at = now(), claim_email = email 저장
      5. 응답 {"ok": True, "message": "메일을 확인해주세요"}
    """
    if not _is_admin_request(request):
        ip = _get_client_ip(request)
        _check_trial_claim_rate_limit(ip)

    from services.trial_conversion import claim_trial

    supabase = get_client()
    res = await execute(
        supabase.table("trial_scans")
        .select("id, claimed_at, claim_email")
        .eq("id", req.trial_id)
        .maybe_single()
    )
    if not (res and res.data):
        raise HTTPException(status_code=404, detail="진단 결과를 찾을 수 없습니다")

    if res.data.get("claimed_at"):
        # resend=true 파라미터가 있으면 재발송 허용 (메일이 안 와요 → 재발송 버튼)
        if not getattr(req, "resend", False):
            return {
                "ok": True,
                "already_claimed": True,
                "message": "이미 처리된 진단 결과입니다. 이전에 보내드린 메일을 확인해 주세요.",
            }
        # 재발송: claimed_at을 초기화하여 claim_trial이 다시 실행되도록 허용
        supabase2 = get_client()
        await execute(
            supabase2.table("trial_scans")
            .update({"claimed_at": None})
            .eq("id", req.trial_id)
        )

    try:
        await claim_trial(
            trial_id=req.trial_id,
            email=req.email,
            phone=req.phone,
            opt_in=req.marketing_opt_in,
        )
    except ValueError as ve:
        if str(ve) == "trial_not_found":
            raise HTTPException(status_code=404, detail="진단 결과를 찾을 수 없습니다")
        raise HTTPException(status_code=400, detail=str(ve))
    except RuntimeError as re:
        if str(re) == "email_send_failed":
            raise HTTPException(
                status_code=503,
                detail="이메일 발송에 일시적인 문제가 발생했습니다. 잠시 후 다시 시도해 주세요.",
            )
        _logger.error(f"trial_claim RuntimeError: {re}")
        raise HTTPException(status_code=500, detail="처리 중 오류가 발생했습니다.")
    except Exception as e:
        _logger.error(f"trial_claim failed: {e}")
        raise HTTPException(status_code=500, detail="메일 발송에 실패했습니다. 잠시 후 다시 시도해 주세요.")

    return {"ok": True, "message": "메일을 확인해주세요"}


@router.post("/trial-attach")
async def trial_attach(req: TrialAttachRequest, user=Depends(get_current_user)):
    """가입 후 자기 trial_id를 본인 계정에 흡수 (콜백 처리용).

    이미 다른 사용자에게 attached된 경우 409.
    멱등 — 본인 소유 재호출 시 200 with already_owned=True.
    """
    from services.trial_conversion import attach_trial_to_user

    user_id = user["id"]
    try:
        outcome = await attach_trial_to_user(req.trial_id, user_id)
    except ValueError as ve:
        msg = str(ve)
        if msg == "not_found":
            raise HTTPException(status_code=404, detail="진단 결과를 찾을 수 없습니다")
        if msg == "conflict":
            raise HTTPException(
                status_code=409,
                detail="이미 다른 계정에 등록된 진단 결과입니다",
            )
        raise HTTPException(status_code=400, detail=msg)
    except Exception as e:
        _logger.error(f"trial_attach failed: {e}")
        raise HTTPException(status_code=500, detail="처리 중 오류가 발생했습니다")

    return {
        "ok": True,
        "trial_id": req.trial_id,
        "already_owned": outcome == "already_owned",
    }


# ════════════════════════════════════════════════════════════════
# 키워드 순위 측정 (Phase A-2 / service_unification_v1.0.md §4.1)
# ════════════════════════════════════════════════════════════════

class KeywordRankScanRequest(BaseModel):
    biz_id: str
    # 미지정 시 businesses.keywords 사용. 지정 시 그 키워드만 측정.
    keywords: Optional[list[str]] = None


_keyword_rank_calls: dict = {}  # user_id -> 최근 1시간 수동 순위 측정 시각 (프로세스 메모리, resolve-place와 같은 방식)
_KEYWORD_RANK_PER_HOUR = 5


@router.post("/keyword-rank")
async def keyword_rank_scan(
    req: KeywordRankScanRequest,
    user=Depends(get_current_user),
):
    """사장님이 등록한 키워드 3~10개의 네이버 PC/모바일/플레이스 순위 측정.

    절차:
      1. 권한 검증 (사업장 소유자)
      2. naver_keyword_rank.measure_keywords() 호출 (Playwright)
      3. 가장 최근 scan_results 행에 keyword_ranks 업데이트
         (scan_results 없으면 새 행 생성 — 키워드 측정만)
      4. score_history에 keyword_rank_avg 기록 (시계열)

    응답:
      {ok, keyword_ranks, scan_id, measured_at, errors}

    실패 시: keyword_ranks={}, errors=[...]. 가짜 수치 금지.
    """
    supabase = get_client()
    biz_res = await execute(
        supabase.table("businesses")
            .select("id, user_id, name, naver_place_id, keywords, region")
            .eq("id", req.biz_id)
            .single()
    )
    if not (biz_res and biz_res.data):
        raise HTTPException(status_code=404, detail="사업장을 찾을 수 없습니다")
    biz = biz_res.data
    if biz.get("user_id") != user["id"]:
        raise HTTPException(status_code=403, detail="권한이 없습니다")

    # 구독 기능(2026-11-08): 랜딩은 "무료 진단은 1회, 구독하면 재측정·주기 추적"이라 안내하는데 이 수동 측정은 요금제 검사가 없어
    # 구독 없이도 반복 측정이 가능했다. 이 측정은 구독자의 정기 측정과 같은 네이버 전역 상한을 쓰므로 무료 플랜은 막는다.
    # (관리자는 get_user_plan이 biz로 취급, 이미 저장된 순위 표시는 이 라우터를 거치지 않아 그대로 보인다. 시간당 횟수를 소모하기 전에 검사한다.)
    if await _get_user_plan(str(user["id"]), supabase) == "free":
        raise HTTPException(
            status_code=403,
            detail={
                "code": "PLAN_REQUIRED",
                "message": "키워드 순위 다시 측정은 구독(Basic부터)에서 이용할 수 있어요. 이미 측정된 순위는 그대로 볼 수 있습니다.",
                "upgrade_url": "/pricing",
            },
        )

    # 남용 방지: 이 측정은 네이버 자동화 요청(키워드당 2건)을 쓰므로 사용자당 시간당 횟수를 제한한다.
    # 전역 일일 상한만으로는 한 사용자가 반복 호출해 정기 측정 몫을 선점할 수 있다(2026-10-27 점검).
    import time as _time
    _uid = str(user["id"])
    _now = _time.time()
    _calls = [t for t in _keyword_rank_calls.get(_uid, []) if _now - t < 3600]
    if len(_calls) >= _KEYWORD_RANK_PER_HOUR:
        raise HTTPException(
            status_code=429,
            detail=f"순위 측정은 시간당 {_KEYWORD_RANK_PER_HOUR}회까지 가능합니다. 잠시 후 다시 시도해 주세요.",
        )
    _calls.append(_now)
    _keyword_rank_calls[_uid] = _calls

    keywords = req.keywords or biz.get("keywords") or []
    keywords = [k.strip() for k in keywords if isinstance(k, str) and k.strip()]
    keywords = list(dict.fromkeys(keywords))  # 중복 제거 (입력 순서 보존)
    if not keywords:
        raise HTTPException(status_code=400, detail="측정할 키워드가 없습니다 (사업장에 키워드 3개 이상 등록 필요)")

    # 측정 (Playwright + Semaphore + 환경변수 동시성 제어)
    # 사용자가 결과를 기다리는 요청 — 전역 Playwright 대기에 상한(15초)을 두고, 넘으면 '측정 못 함'(timeout)으로 돌려준다(정기 배치 뒤에 무한정 줄 서지 않게)
    from services.playwright_slot import mark_interactive
    mark_interactive()
    from services.naver_keyword_rank import measure_keywords as _measure
    rank_result = await _measure(
        keywords=keywords[:10],  # 안전 한도 10개
        biz_name=biz.get("name") or "",
        place_id=biz.get("naver_place_id"),
        region=biz.get("region") or "",
    )

    # 시계열 평균 순위 계산 (점수 미노출 = 99로 간주)
    rank_values = []
    for kw in keywords[:10]:
        data = rank_result.get(kw) if isinstance(rank_result.get(kw), dict) else None
        if not data or data.get("error"):
            continue  # 측정 실패는 미노출(99)이 아니라 미측정 — 평균에서 제외
        ranks = [data.get("pc_rank"), data.get("mobile_rank"), data.get("place_rank")]
        ranks = [r for r in ranks if isinstance(r, (int, float)) and r > 0]
        rank_values.append(min(ranks) if ranks else 99.0)
    avg_rank = round(sum(rank_values) / len(rank_values), 2) if rank_values else None

    # 가장 최근 scan_results에 업데이트 (없으면 새 행)
    latest = await execute(
        supabase.table("scan_results")
            .select("id, scanned_at")
            .eq("business_id", req.biz_id)
            .order("scanned_at", desc=True)
            .limit(1)
    )
    scan_id: str | None = None
    if latest and latest.data:
        scan_id = latest.data[0]["id"]
        try:
            await execute(
                supabase.table("scan_results").update({
                    "keyword_ranks": rank_result,
                }).eq("id", scan_id)
            )
        except Exception as e:
            _logger.warning(f"keyword_rank scan_results update 실패 [biz={req.biz_id}]: {e}")
    else:
        # scan_results 행이 없으면 신규 생성 (키워드 측정만)
        try:
            ins = await execute(
                supabase.table("scan_results").insert({
                    "business_id": req.biz_id,
                    "query_used": "keyword_rank_only",
                    "keyword_ranks": rank_result,
                }).select("id")
            )
            if ins and ins.data:
                scan_id = ins.data[0]["id"]
        except Exception as e:
            _logger.warning(f"keyword_rank scan_results insert 실패 [biz={req.biz_id}]: {e}")

    # score_history에 시계열 기록 (graceful — 컬럼 미존재 시 무시)
    # score_date NOT NULL + UNIQUE(business_id, score_date) — 당일 풀스캔이 이미
    # score_history 행을 만들어둔 경우가 흔해, 무조건 insert하면 score_date 누락
    # (NOT NULL 위반) 또는 중복(UNIQUE 위반)으로 항상 실패했음(jobs.py의 스케줄 잡
    # 버전과 동일 버그, 동일 패턴으로 수정 — 기존 행 있으면 update, 없으면 score_date
    # 포함 insert).
    if avg_rank is not None:
        try:
            from datetime import date as _date
            _today_str = str(_date.today())
            _existing_sh = await execute(
                supabase.table("score_history")
                    .select("id")
                    .eq("business_id", req.biz_id)
                    .eq("score_date", _today_str)
                    .limit(1)
            )
            if _existing_sh and _existing_sh.data:
                await execute(
                    supabase.table("score_history")
                        .update({"keyword_rank_avg": avg_rank})
                        .eq("id", _existing_sh.data[0]["id"])
                )
            else:
                await execute(
                    supabase.table("score_history").insert({
                        "business_id": req.biz_id,
                        "score_date": _today_str,
                        "context": "keyword_rank",
                        "keyword_rank_avg": avg_rank,
                    })
                )
        except Exception as e:
            _logger.warning(f"keyword_rank score_history insert 실패 [biz={req.biz_id}]: {e}")

    ctx = rank_result.get("_context", {}) if isinstance(rank_result, dict) else {}
    return {
        "ok": True,
        "scan_id": scan_id,
        "keyword_ranks": {k: v for k, v in rank_result.items() if not k.startswith("_")},
        "avg_rank": avg_rank,
        "measured_at": ctx.get("scanned_at"),
        "errors": ctx.get("errors", []),
        "fallback": ctx.get("error") is not None,
    }

