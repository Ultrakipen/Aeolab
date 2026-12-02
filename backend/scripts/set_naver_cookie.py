"""네이버 로그인 쿠키(NID_SES·NID_AUT) 교체 도구 — 값은 화면·로그에 절대 출력하지 않는다 (2026-12-02).

사용(서버, backend/ 에서):
    cat 쿠키파일.txt | /var/www/aeolab/venv/bin/python scripts/set_naver_cookie.py            # 적용
    cat 쿠키파일.txt | /var/www/aeolab/venv/bin/python scripts/set_naver_cookie.py --dry-run  # 형식만 검사(쓰기 없음)

입력(표준입력, 줄마다):
    NID_SES=<값>        또는   NID_SES<탭><값>[<탭>...]  (Chrome 개발자도구 Cookies 표에서 행을 복사한 형태)
    NID_AUT=<값>        (선택 — 있을 때만 교체)
    <값 하나만 있는 한 줄>  → NID_SES 로 본다

동작:
  1. 형식 검사(쿠키에 쓸 수 없는 문자·너무 짧은 값은 거부) — 실패하면 아무것도 쓰지 않는다.
  2. `.env` 를 /root/backend_env_backup_<시각>_cookie 로 백업(600).
  3. `NAVER_COOKIE_NID_SES`(와 있으면 `NAVER_COOKIE_NID_AUT`)를 교체하고 `*_ISSUED` 날짜를 오늘로 갱신 — 다른 줄·순서는 그대로.
     `*_BACKUP` 쿠키는 건드리지 않는다. 쓰기는 utils.secure_write(600, 원자적 교체)만 쓴다.
  4. 출력은 이름·길이·지문(sha256 앞 8자)·날짜뿐이다.
교체한 뒤에는 백엔드 재시작이 필요하다(환경변수를 시작 때 읽는다).
"""
from __future__ import annotations

import hashlib
import os
import re
import sys
import time
from datetime import datetime
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

KEYS = {"NID_SES": ("NAVER_COOKIE_NID_SES", "NAVER_COOKIE_NID_SES_ISSUED"),
        "NID_AUT": ("NAVER_COOKIE_NID_AUT", "NAVER_COOKIE_NID_AUT_ISSUED")}
CR = chr(13)   # 줄바꿈 문자 — 리터럴로 쓰면 편집 도구에 따라 깨지기 쉬워 chr 로 만든다
_VALUE = re.compile(r"^[A-Za-z0-9%_\-.~+/=|:!*()@$&,]{20,3000}$")   # 쿠키 값에 쓰이는 문자(공백·따옴표·세미콜론 불가)


_NAME_PREFIX = re.compile(r"^[A-Za-z][A-Za-z0-9_]{2,30}=")      # 'NAME=값' 모양(쿠키 값 자체는 이 모양으로 시작하지 않는다)


class CookieInputError(ValueError):
    pass


def fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:8]


def parse_input(text: str) -> dict[str, str]:
    """표준입력 문자열 → {"NID_SES": 값, "NID_AUT": 값(있을 때)}. 형식이 틀리면 CookieInputError."""
    found: dict[str, str] = {}
    for raw in text.replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if not line:
            continue
        name, value = None, None
        if "\t" in line:
            parts = [p.strip() for p in line.split("\t")]
            name, value = parts[0], (parts[1] if len(parts) > 1 else "")
        elif "=" in line and line.split("=", 1)[0].strip() in KEYS:
            name, value = line.split("=", 1)[0].strip(), line.split("=", 1)[1].strip()
        elif _NAME_PREFIX.match(line):
            raise CookieInputError(f"지원하지 않는 쿠키 이름입니다: {line.split('=', 1)[0][:20]}")   # 'NID_XYZ=값' 이 값 하나로 오인되지 않게
        elif " " not in line and ";" not in line:
            name, value = "NID_SES", line               # 값 하나만 — NID_SES 로 본다
        else:
            raise CookieInputError("알 수 없는 줄 형식입니다(값은 따옴표·공백·세미콜론 없이 한 덩어리여야 합니다)")
        if name not in KEYS:
            raise CookieInputError(f"지원하지 않는 쿠키 이름입니다: {name[:20]}")
        if not value or not _VALUE.match(value):
            raise CookieInputError(f"{name} 값 형식이 올바르지 않습니다(길이 {len(value or '')}, 20자 이상·쿠키에 쓰는 문자만)")
        if name in found:
            raise CookieInputError(f"{name} 이(가) 두 번 들어 있습니다")
        found[name] = value
    if "NID_SES" not in found:
        raise CookieInputError("NID_SES 가 없습니다")
    return found


def apply_to_env(env_text: str, cookies: dict[str, str], today: str) -> str:
    """`.env` 텍스트에서 해당 줄만 교체(없으면 끝에 추가)하고 ISSUED 날짜를 갱신. 다른 줄은 그대로."""
    lines = env_text.split("\n")
    updates: dict[str, str] = {}
    for name, value in cookies.items():
        env_key, issued_key = KEYS[name]
        updates[env_key] = value
        updates[issued_key] = today
    done: set[str] = set()
    out: list[str] = []
    for line in lines:
        key = line.split("=", 1)[0].strip() if "=" in line and not line.lstrip().startswith("#") else None
        if key in updates:
            if key in done:
                continue                              # 같은 키가 중복돼 있으면 첫 줄만 남긴다
            out.append(f"{key}={updates[key]}" + (CR if line.endswith(CR) else ""))   # 그 줄의 원래 줄바꿈(CRLF)은 유지
            done.add(key)
        else:
            out.append(line)
    missing = [k for k in updates if k not in done]
    if missing:
        while out and out[-1] == "":
            out.pop()
        out.extend(f"{k}={updates[k]}" for k in missing)
        out.append("")
    return "\n".join(out)


def _current_value(env_text: str, key: str) -> str:
    for line in env_text.split("\n"):
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip()
    return ""


def main(argv: list[str]) -> int:
    for stream in (sys.stdin, sys.stdout, sys.stderr):      # 윈도 기본(cp949)에서도 같은 인코딩으로 읽고 쓴다
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    dry = "--dry-run" in argv
    try:
        cookies = parse_input(sys.stdin.read())
    except CookieInputError as e:
        print(f"[거부] {e} — 아무것도 쓰지 않았습니다.")
        return 2
    env_path = os.environ.get("NAVER_COOKIE_ENV_PATH") or os.path.join(os.path.dirname(HERE), ".env")
    with open(env_path, "r", encoding="utf-8", newline="") as f:      # 줄바꿈 문자를 바꾸지 않고 그대로 읽는다(백업이 원본과 같아야 한다)
        before = f.read()
    today = datetime.now(ZoneInfo("Asia/Seoul")).date().isoformat()
    for name, value in cookies.items():
        env_key = KEYS[name][0]
        old = _current_value(before, env_key)
        same = " (현재 값과 같음 — 교체되지 않습니다)" if old and old == value else ""
        print(f"[입력] {name}: 길이 {len(value)} · 지문 {fingerprint(value)} · 현재 지문 {fingerprint(old) if old else '없음'}{same}")
    if all(_current_value(before, KEYS[n][0]) == v for n, v in cookies.items()):
        print("[중단] 입력한 쿠키가 현재 값과 모두 같습니다 — 새로 발급받은 값인지 확인하세요. 아무것도 쓰지 않았습니다.")
        return 3
    if dry:
        print("[dry-run] 형식 검사 통과 — 쓰기 없음")
        return 0
    from utils.secure_write import atomic_write_secret_file
    backup = f"/root/backend_env_backup_{time.strftime('%Y%m%d_%H%M%S')}_cookie"
    atomic_write_secret_file(backup, before)           # 600 으로 백업
    atomic_write_secret_file(env_path, apply_to_env(before, cookies, today))
    print(f"[완료] 교체: {', '.join(cookies)} · 발급일 기록 {today} · 백업 {backup} · 백엔드 재시작 필요")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
