"""자체 방문 통계 저장·집계 (2026-11-28).

- 저장소는 서버의 SQLite 파일 1개다. Supabase(페이지 동시 접속 병목)에 쓰기를 늘리지 않는다.
- IP·전체 User-Agent·이메일·회원 id 는 저장하지 않는다. 남기는 것: 익명 방문자 id(브라우저가 만든 난수),
  화면 경로(쿼리·해시·식별자 제거), 유입 사이트 주소의 호스트, utm 값, 브라우저·OS·기기 종류, 로그인 여부, 국가 코드.
- RETENTION_DAYS 가 지난 기록은 지운다.
- 방문(세션) = 같은 방문자의 기록이 SESSION_GAP_SECONDS 이상 끊기면 새 방문.
"""

import logging
import os
import re
import sqlite3
import statistics
import threading
import time
from collections import Counter, defaultdict
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote, urlsplit

_logger = logging.getLogger("aeolab")

KST = timezone(timedelta(hours=9))
RETENTION_DAYS = int(os.getenv("VISIT_RETENTION_DAYS", "90"))
MAX_ROWS_PER_DAY = int(os.getenv("VISIT_MAX_ROWS_PER_DAY", "20000"))
MAX_EXTRA_ROWS_PER_DAY = int(os.getenv("VISIT_MAX_EXTRA_ROWS_PER_DAY", "40000"))
BACKUP_KEEP_DAYS = 7
SESSION_GAP_SECONDS = 30 * 60
# 행동은 화면 기록(로그인 확인 때문에 늦게 도착할 수 있음)보다 조금 먼저 올 수 있다
EARLY_EVENT_SECONDS = 120
MAX_DWELL_SECONDS = 30 * 60
OWN_HOSTS = {"aeolab.co.kr", "www.aeolab.co.kr"}

_lock = threading.Lock()
_last_purge_day: str | None = None


def db_path() -> Path:
    return Path(os.getenv("VISIT_DB_PATH") or Path(__file__).resolve().parent.parent / "data" / "visits" / "visits.db")


_SCHEMA = """
CREATE TABLE IF NOT EXISTS visit_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts INTEGER NOT NULL,
  visitor_id TEXT NOT NULL,
  path TEXT NOT NULL,
  ref_host TEXT,
  utm_source TEXT,
  utm_medium TEXT,
  utm_campaign TEXT,
  is_entry INTEGER NOT NULL DEFAULT 0,
  logged_in INTEGER NOT NULL DEFAULT 0,
  device TEXT NOT NULL,
  browser TEXT NOT NULL,
  os TEXT NOT NULL,
  country TEXT
);
CREATE INDEX IF NOT EXISTS idx_visit_events_ts ON visit_events(ts);
CREATE INDEX IF NOT EXISTS idx_visit_events_visitor ON visit_events(visitor_id, ts);
CREATE TABLE IF NOT EXISTS visitors (visitor_id TEXT PRIMARY KEY, first_ts INTEGER NOT NULL, last_ts INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS visit_actions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER NOT NULL, visitor_id TEXT NOT NULL,
  name TEXT NOT NULL, detail TEXT, path TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_visit_actions_ts ON visit_actions(ts);
CREATE TABLE IF NOT EXISTS page_times (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER NOT NULL, visitor_id TEXT NOT NULL,
  path TEXT NOT NULL, seconds INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_page_times_ts ON page_times(ts);
CREATE TABLE IF NOT EXISTS excluded_visitors (visitor_id TEXT PRIMARY KEY, ts INTEGER NOT NULL);
"""


@contextmanager
def _connect():
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=3)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(_SCHEMA)
        with conn:
            yield conn
    finally:
        conn.close()


# ── 입력 정리 ────────────────────────────────────────────────────────────
_UUID_RE = re.compile(r"^[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}$", re.I)
# 한국 전화번호 형식만(0으로 시작·+82·대표번호). 날짜(2026-11-28)·글 번호는 걸리지 않아야 한다
_PHONE_RE = re.compile(
    r"(?<!\d)(?:0\d{1,2}[\- .]?\d{3,4}[\- .]?\d{4}|\+?82[\- .]?1\d[\- .]?\d{3,4}[\- .]?\d{4}|1[568]\d{2}[\- .]\d{4})(?!\d)"
)

# ── 행동 기록 허용 목록 ──────────────────────────────────────────────────
# 이름: (화면 표시, 함께 저장하는 값 하나의 키). 검색어·입력한 답·식별번호·점수는 받지 않는다.
# frontend/lib/visit.ts 의 VISIT_ACTIONS 와 같아야 한다(tests/test_visit_stats.py 가 대조)
ACTIONS: dict[str, tuple[str, str | None]] = {
    "trial_start": ("체험 시작", "industry"),
    "trial_complete": ("체험 결과 확인", "category"),
    "trial_scan_abort": ("체험 진행 중 이탈", "step_index"),
    "signup_complete": ("가입 신청(인증 메일 발송)", "method"),
    "subscription_active": ("결제 완료 화면", "plan"),
    "cta_click": ("무료 체험 버튼 클릭", "location"),
    "trial_signup_cta_click": ("체험 결과에서 가입 버튼 클릭", "location"),
    "trial_tab_view": ("체험 결과 탭 보기", "tab"),
    "trial_board_open": ("체험 결과 상세 열기", "board"),
    # 12-06: 결과 화면의 버튼 선택(정해진 항목) — 입력한 답(소개글·소식·리뷰 수)은 받지 않는다
    "trial_priority_more_click": ("체험 결과 '먼저 고칠 것' 더 보기", None),
    "trial_direct_check": ("체험 결과 '직접 확인' 버튼", "channel"),
    "trial_helpful": ("체험 결과 도움 여부 선택", "answer"),
    "claim_gate_shown": ("결과 받기 입력창 노출", None),
    "claim_submitted": ("결과 받기 이메일 제출", None),
    "claim_success": ("결과 받기 접수", None),
    "claim_attached": ("체험 결과 계정 연결", None),
    "plan_recommend_select": ("요금제 추천 선택", "plan"),
    "plan_recommender_cta_click": ("추천 요금제 버튼 클릭", "plan"),
    "pricing_anchor_view": ("가격 안내 도달", None),
    "mobile_floating_cta_click": ("모바일 하단 버튼 클릭", "page"),
    "kakao_share_click": ("카카오 공유 클릭", None),
    "calculator_used": ("사장님 계산기 사용", "tool"),
    "onboarding_action_business_registered": ("사업장 등록", None),
    "onboarding_action_onboarding_completed": ("시작 설정 완료", None),
    "trial_input_step": ("체험 입력 단계", "step"),
    "trial_link_click": ("체험 화면으로 가는 링크 클릭", "from"),
    "scroll_depth": ("첫 화면 스크롤", "percent"),
    "landing_section_view": ("첫 화면 구역 도달", "section_index"),
}
_DETAIL_RE = re.compile(r"^[A-Za-z0-9_\-/]{1,40}$")
FUNNEL_STEPS = ("trial_start", "trial_complete", "signup_complete", "subscription_active")


def clean_detail(value) -> str | None:
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        return None
    text = str(value)
    if not _DETAIL_RE.match(text) or re.search(r"\d{7,}", text) or _PHONE_RE.search(text) or _UUID_RE.match(text):
        return None
    return text


def clean_path(raw: str) -> str | None:
    """화면 경로만 남긴다 — 쿼리·해시 제거, 식별자처럼 보이는 조각은 ':id'."""
    if not isinstance(raw, str) or not raw.startswith("/") or raw.startswith("//"):
        return None
    path = unquote(raw.split("?")[0].split("#")[0])
    parts = []
    for seg in path.split("/"):
        if not seg:
            continue
        looks_token = len(seg) >= 20 and re.fullmatch(r"[A-Za-z0-9_\-.=]+", seg) and re.search(r"\d", seg) and re.search(r"[A-Z]|[0-9a-f]{12}", seg)
        if _UUID_RE.match(seg) or seg.isdigit() or looks_token or "@" in seg or _PHONE_RE.search(seg):
            seg = ":id"
        parts.append(seg[:60])
    return ("/" + "/".join(parts[:6]))[:200]


def clean_ref_host(raw: str | None) -> str | None:
    """유입 주소는 호스트만 저장한다(검색어·개인 값이 든 경로·쿼리는 버림). 우리 사이트 안 이동은 None."""
    if not raw or not isinstance(raw, str):
        return None
    try:
        parts = urlsplit(raw)
        host = (parts.hostname or "").lower()
    except ValueError:
        return None
    if not host or host in OWN_HOSTS or parts.scheme not in ("http", "https", "android-app"):
        return None
    if not re.fullmatch(r"[a-z0-9.\-_]+", host):
        return None
    return host[:100]


def clean_utm(raw: str | None) -> str | None:
    if not raw or not isinstance(raw, str):
        return None
    value = raw.strip()[:60]
    if not value or "@" in value or _PHONE_RE.search(value):
        return None
    return value


_BOT_RE = re.compile(
    r"bot|crawl|spider|slurp|headless|lighthouse|pagespeed|uptime|monitor|curl|wget|python|httpclient|axios|node-fetch|"
    r"facebookexternalhit|kakaotalk-scrap|yeti|daumoa|preview|scan|phantom|selenium|playwright|puppeteer",
    re.I,
)


def is_bot(ua: str) -> bool:
    return not ua or len(ua) < 20 or bool(_BOT_RE.search(ua))


def parse_user_agent(ua: str) -> dict:
    """브라우저·OS·기기 종류 추정. 앱 안 브라우저를 먼저 본다(Chrome/Safari 문자열을 같이 갖고 있음)."""
    rules = [
        ("카카오톡 앱", r"KAKAOTALK"), ("네이버 앱", r"NAVER\("), ("인스타그램 앱", r"Instagram"),
        ("페이스북 앱", r"FBAN|FBAV|FB_IAB"), ("라인 앱", r"\bLine/"), ("다음 앱", r"DaumApps"),
        ("웨일", r"Whale/"), ("삼성 인터넷", r"SamsungBrowser/"), ("엣지", r"Edg(e|A|iOS)?/"), ("오페라", r"OPR/|Opera"),
        ("파이어폭스", r"Firefox/|FxiOS/"), ("크롬", r"Chrome/|CriOS/"), ("사파리", r"Version/[\d.]+.*Safari/"),
    ]
    browser = next((name for name, pat in rules if re.search(pat, ua)), "기타")
    if re.search(r"iPad|Tablet|Android(?!.*Mobile)", ua):
        device = "태블릿"
    elif re.search(r"Mobile|iPhone|iPod|Android", ua):
        device = "모바일"
    else:
        device = "PC"
    if re.search(r"iPhone|iPad|iPod", ua):
        os_name = "iOS"
    elif "Android" in ua:
        os_name = "안드로이드"
    elif "Windows" in ua:
        os_name = "윈도우"
    elif re.search(r"Mac OS X|Macintosh", ua):
        os_name = "맥"
    elif "Linux" in ua:
        os_name = "리눅스"
    else:
        os_name = "기타"
    return {"browser": browser, "device": device, "os": os_name}


_SOURCE_RULES = [
    ("네이버 검색", r"(^|\.)search\.naver\.com$"), ("네이버 블로그", r"(^|\.)blog\.naver\.com$"),
    ("네이버 카페", r"(^|\.)cafe\.naver\.com$"), ("네이버 기타", r"(^|\.)naver\.(com|me)$"),
    ("제미나이", r"^gemini\.google\.com$"), ("구글", r"(^|\.)google\.[a-z.]+$|googlequicksearchbox"),
    ("다음", r"(^|\.)daum\.net$"), ("빙", r"(^|\.)bing\.com$"), ("카카오", r"(^|\.)kakao(talk)?\.(com|co\.kr)$"),
    ("ChatGPT", r"(^|\.)(chatgpt\.com|chat\.openai\.com)$"), ("퍼플렉시티", r"(^|\.)perplexity\.ai$"),
    ("인스타그램", r"(^|\.)instagram\.com$"), ("페이스북", r"(^|\.)facebook\.com$"),
    ("유튜브", r"(^|\.)youtube\.com$|^youtu\.be$"), ("아이보스", r"(^|\.)i-boss\.co\.kr$"),
]


def classify_source(ref_host: str | None, utm_source: str | None) -> str:
    """utm 이 있으면 그 값(우리가 붙인 표시), 없으면 유입 사이트, 둘 다 없으면 '직접·알 수 없음'."""
    # ChatGPT 는 답변 속 링크에 utm_source=chatgpt.com 을 붙인다 — 우리가 만든 홍보 링크가 아니다
    if utm_source and utm_source.lower() == "chatgpt.com":
        return "ChatGPT"
    if utm_source:
        return f"링크표시: {utm_source}"
    if not ref_host:
        return "직접·알 수 없음"
    return next((name for name, pat in _SOURCE_RULES if re.search(pat, ref_host)), ref_host)


# ── 저장 ─────────────────────────────────────────────────────────────────
def _day_start(ts: float) -> int:
    return int(datetime.fromtimestamp(ts, KST).replace(hour=0, minute=0, second=0, microsecond=0).timestamp())


def _purge(conn: sqlite3.Connection, now: float) -> None:
    cutoff = int(now) - RETENTION_DAYS * 86400
    conn.execute("DELETE FROM visit_events WHERE ts < ?", (cutoff,))
    conn.execute("DELETE FROM visit_actions WHERE ts < ?", (cutoff,))
    conn.execute("DELETE FROM page_times WHERE ts < ?", (cutoff,))
    conn.execute("DELETE FROM visitors WHERE last_ts < ?", (cutoff,))
    conn.execute("DELETE FROM excluded_visitors WHERE ts < ?", (cutoff,))


def _purge_once_a_day(conn: sqlite3.Connection, now: float) -> None:
    global _last_purge_day
    day = datetime.fromtimestamp(now, KST).strftime("%Y-%m-%d")
    if _last_purge_day != day:
        _purge(conn, now)
        _last_purge_day = day


def _blocked(conn: sqlite3.Connection, table: str, cap: int, vid: str, now: float) -> str | None:
    """table 은 이 모듈이 정한 이름만 넘긴다."""
    if conn.execute("SELECT 1 FROM excluded_visitors WHERE visitor_id = ?", (vid,)).fetchone():
        return "excluded"
    if conn.execute(f"SELECT COUNT(*) FROM {table} WHERE ts >= ?", (_day_start(now),)).fetchone()[0] >= cap:
        _logger.warning(f"[visits] {table} 하루 저장 상한 {cap}건 도달 — 이후 기록 생략")
        return "cap"
    return None


def record_action(visitor_id: str, name: str, detail: str | None, path: str, now: float | None = None) -> str:
    now = time.time() if now is None else now
    with _lock, _connect() as conn:
        _purge_once_a_day(conn, now)
        reason = _blocked(conn, "visit_actions", MAX_EXTRA_ROWS_PER_DAY, visitor_id, now)
        if reason:
            return reason
        conn.execute("INSERT INTO visit_actions (ts, visitor_id, name, detail, path) VALUES (?,?,?,?,?)",
                     (int(now), visitor_id, name, detail, path))
    return "saved"


def record_time(visitor_id: str, path: str, seconds: int, now: float | None = None) -> str:
    """화면이 실제로 보이던 시간 한 토막. 한 번에 MAX_DWELL_SECONDS 까지만."""
    now = time.time() if now is None else now
    with _lock, _connect() as conn:
        _purge_once_a_day(conn, now)
        reason = _blocked(conn, "page_times", MAX_EXTRA_ROWS_PER_DAY, visitor_id, now)
        if reason:
            return reason
        conn.execute("INSERT INTO page_times (ts, visitor_id, path, seconds) VALUES (?,?,?,?)",
                     (int(now), visitor_id, path, max(1, min(int(seconds), MAX_DWELL_SECONDS))))
    return "saved"


def record(event: dict, now: float | None = None) -> str:
    """event: visitor_id, path, ref_host, utm_*, is_entry, logged_in, device, browser, os, country.
    돌려주는 값: saved | excluded | cap"""
    now = time.time() if now is None else now
    vid = event["visitor_id"]
    with _lock, _connect() as conn:
        _purge_once_a_day(conn, now)
        reason = _blocked(conn, "visit_events", MAX_ROWS_PER_DAY, vid, now)
        if reason:
            return reason
        conn.execute(
            "INSERT INTO visit_events (ts, visitor_id, path, ref_host, utm_source, utm_medium, utm_campaign, is_entry,"
            " logged_in, device, browser, os, country) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (int(now), vid, event["path"], event.get("ref_host"), event.get("utm_source"), event.get("utm_medium"),
             event.get("utm_campaign"), int(bool(event.get("is_entry"))), int(bool(event.get("logged_in"))),
             event["device"], event["browser"], event["os"], event.get("country")),
        )
        conn.execute(
            "INSERT INTO visitors (visitor_id, first_ts, last_ts) VALUES (?,?,?) "
            "ON CONFLICT(visitor_id) DO UPDATE SET last_ts = excluded.last_ts",
            (vid, int(now), int(now)),
        )
    return "saved"


def backup(now: float | None = None) -> Path | None:
    """하루 한 번 같은 서버에 복사본을 만든다(파일 손상·실수 삭제 대비 — 서버 자체를 잃는 경우는 막지 못한다).

    복사본은 BACKUP_KEEP_DAYS 일 뒤 지우므로, 복사본에는 (보관 기간 - 그 일수)보다 오래된 기록을 넣지 않는다.
    그래야 어떤 기록도 보관 기간(RETENTION_DAYS)을 넘겨 남지 않는다.
    """
    now = time.time() if now is None else now
    if not db_path().exists():
        return None
    folder = db_path().parent / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    today = datetime.fromtimestamp(now, KST).date()
    target = folder / f"visits_{today:%Y%m%d}.db"
    partial = folder / f"{target.name}.partial"
    partial.unlink(missing_ok=True)
    cutoff = int(now) - max(RETENTION_DAYS - BACKUP_KEEP_DAYS, 0) * 86400
    with _lock, _connect() as source:
        _purge(source, now)
        source.commit()
        dest = sqlite3.connect(partial)
        try:
            source.backup(dest)
            with dest:
                for table in ("visit_events", "visit_actions", "page_times", "excluded_visitors"):
                    dest.execute(f"DELETE FROM {table} WHERE ts < ?", (cutoff,))
                dest.execute("DELETE FROM visitors WHERE last_ts < ?", (cutoff,))
            dest.execute("PRAGMA journal_mode=DELETE")
            dest.execute("VACUUM")
        finally:
            dest.close()
    partial.replace(target)
    prune_backups(now)
    return target


def prune_backups(now: float) -> None:
    folder = db_path().parent / "backups"
    today = datetime.fromtimestamp(now, KST).date()
    oldest_allowed = f"visits_{today - timedelta(days=BACKUP_KEEP_DAYS - 1):%Y%m%d}.db"
    for old in folder.glob("visits_*.db"):
        if old.name < oldest_allowed:
            old.unlink(missing_ok=True)


def _latest_backup() -> int | None:
    files = sorted((db_path().parent / "backups").glob("visits_*.db"))
    return int(files[-1].stat().st_mtime) if files else None


def exclude_visitor(visitor_id: str, now: float | None = None) -> None:
    """관리자·시험 브라우저: 이미 쌓인 기록을 지우고 이후에도 저장하지 않는다."""
    now = time.time() if now is None else now
    with _lock, _connect() as conn:
        conn.execute("INSERT OR REPLACE INTO excluded_visitors (visitor_id, ts) VALUES (?,?)", (visitor_id, int(now)))
        conn.execute("DELETE FROM visit_events WHERE visitor_id = ?", (visitor_id,))
        conn.execute("DELETE FROM visit_actions WHERE visitor_id = ?", (visitor_id,))
        conn.execute("DELETE FROM page_times WHERE visitor_id = ?", (visitor_id,))
        conn.execute("DELETE FROM visitors WHERE visitor_id = ?", (visitor_id,))


# ── 집계 ─────────────────────────────────────────────────────────────────
# 화면 '도달'만 센다 — 체험 완료·가입 완료·결제 완료가 아니다(완료 수는 성장 퍼널 화면).
REACH_STEPS = [("trial", "무료 체험 화면", "/trial"), ("pricing", "요금제 화면", "/pricing"),
               ("signup", "가입 화면", "/signup"), ("dashboard", "대시보드", "/dashboard")]


def _under(path: str, prefix: str) -> bool:
    return path == prefix or path.startswith(prefix + "/")


def build_sessions(rows: list[dict]) -> list[dict]:
    """rows 는 (visitor_id, ts) 순으로 정렬돼 있어야 한다."""
    sessions: list[dict] = []
    current = None
    for r in rows:
        if current is None or r["visitor_id"] != current["visitor_id"] or r["ts"] - current["end"] >= SESSION_GAP_SECONDS:
            current = {
                "visitor_id": r["visitor_id"], "start": r["ts"], "end": r["ts"], "logged_in": False, "pages": [],
                "source": classify_source(r["ref_host"], r["utm_source"]), "ref_host": r["ref_host"],
                "utm_medium": r["utm_medium"], "utm_campaign": r["utm_campaign"],
                "device": r["device"], "browser": r["browser"], "os": r["os"], "country": r["country"],
            }
            sessions.append(current)
        current["end"] = r["ts"]
        current["logged_in"] = current["logged_in"] or bool(r["logged_in"])
        current["pages"].append({"ts": r["ts"], "path": r["path"], "logged_in": bool(r["logged_in"])})
    return sessions


def _top(counter: Counter, limit: int = 15) -> list[dict]:
    return [{"name": k, "count": v} for k, v in counter.most_common(limit)]


def attach_extras(sessions: list[dict], actions: list[dict], times: list[dict]) -> int:
    """행동·머문 시간을 같은 방문자의 방문에 붙인다. 어느 방문에도 못 붙인 행동 수를 돌려준다."""
    by_visitor: dict = defaultdict(list)
    for s in sessions:
        s["actions"], s["dwell"] = [], defaultdict(int)
        by_visitor[s["visitor_id"]].append(s)

    def find(row):
        # 뒤 방문부터 — 두 방문 경계에 걸리면 나중 방문에 붙인다
        for s in reversed(by_visitor.get(row["visitor_id"], [])):
            if s["start"] - EARLY_EVENT_SECONDS <= row["ts"] < s["end"] + SESSION_GAP_SECONDS + MAX_DWELL_SECONDS:
                return s
        return None

    unmatched = 0
    for row in sorted(actions, key=lambda r: (r["ts"], r.get("id", 0))):
        s = find(row)
        if s:
            s["actions"].append({"ts": row["ts"], "name": row["name"], "detail": row["detail"], "path": row["path"]})
        else:
            unmatched += 1
    for row in times:
        s = find(row)
        # 그 방문에서 본 화면의 시간만 센다
        if s and any(p["path"] == row["path"] for p in s["pages"]):
            s["dwell"][row["path"]] += row["seconds"]
    return unmatched


def suspicious_reason(session: dict) -> str | None:
    """사람이 하기 어려운 속도·양. 표시만 하고 통계에서 빼지 않는다(기준은 실측 전의 잠정값)."""
    stamps = [p["ts"] for p in session["pages"]]
    if len(stamps) >= 100:
        return "한 방문에 100화면 이상"
    if any(stamps[i + 14] - stamps[i] <= 60 for i in range(len(stamps) - 14)):
        return "1분 안에 15화면 이상"
    return None


BURST_WINDOW_SECONDS = 180
BURST_MIN_VISITORS = 4


def mark_bursts(sessions: list[dict], first_seen: dict, now: float) -> None:
    """짧은 시간에 서로 다른 새 방문자가 한 화면씩 직접 접속하고 본 시간·행동이 전혀 없는 묶음(11-29 실기록에서 확인한 모양).
    표시용이며 기준은 잠정값이다. 본 시간이 아직 도착하지 않았을 수 있는 최근 5분 방문은 판정하지 않는다."""
    quiet = sorted(
        (s for s in sessions
         if s["source"] == "직접·알 수 없음" and not s["actions"] and not s["dwell"] and not s["logged_in"]
         and len({p["path"] for p in s["pages"]}) == 1 and s["end"] < now - 300
         and first_seen.get(s["visitor_id"], s["start"]) >= s["start"]),
        key=lambda s: s["start"],
    )
    left = 0
    for right, last in enumerate(quiet):
        while last["start"] - quiet[left]["start"] > BURST_WINDOW_SECONDS:
            left += 1
        group = quiet[left:right + 1]
        if len({s["visitor_id"] for s in group}) >= BURST_MIN_VISITORS:
            for s in group:
                s["suspicious"] = "짧은 시간에 몰린 반응 없는 새 직접 접속"


def has_no_signal(session: dict, now: float) -> bool:
    """화면 하나만 열렸고 본 시간·행동 기록이 없는 비로그인 방문. 자동 접속일 수도, 기록이 못 온 사람일 수도 있어
    따로 세기만 하고 의심으로 표시하거나 빼지 않는다. 본 시간이 도착하기 전인 최근 5분 방문은 세지 않는다."""
    return (len(session["pages"]) == 1 and not session["actions"] and not session["dwell"]
            and not session["logged_in"] and session["end"] < now - 300)


def _flag(sessions: list[dict], first_seen: dict, now: float, exclude: bool) -> list[dict]:
    for s in sessions:
        s["suspicious"] = suspicious_reason(s)
    mark_bursts(sessions, first_seen, now)
    return [s for s in sessions if not s["suspicious"]] if exclude else sessions


def _filter(sessions: list[dict], audience: str, device: str) -> list[dict]:
    if audience in ("member", "guest"):
        sessions = [s for s in sessions if s["logged_in"] == (audience == "member")]
    if device != "all":
        sessions = [s for s in sessions if s["device"] == device]
    return sessions


def _compare_numbers(sessions: list[dict]) -> dict:
    def visitors_who(name: str) -> int:
        return len({s["visitor_id"] for s in sessions if any(a["name"] == name for a in s["actions"])})

    return {
        "visitors": len({s["visitor_id"] for s in sessions}),
        "member_visitors": len({s["visitor_id"] for s in sessions if s["logged_in"]}),
        "sessions": len(sessions),
        "pageviews": sum(len(s["pages"]) for s in sessions),
        **{name: visitors_who(name) for name in FUNNEL_STEPS},
    }


def _read(conn: sqlite3.Connection, table: str, since: int, until: int | None, limit: int) -> tuple[list[dict], bool]:
    """table 은 이 모듈이 정한 이름만. 최신순으로 limit 까지 읽고 잘렸는지 알려준다."""
    sql, args = f"SELECT * FROM {table} WHERE ts >= ?", [since]
    if until is not None:
        sql, args = sql + " AND ts < ?", args + [until]
    fetched = conn.execute(sql + " ORDER BY ts DESC LIMIT ?", args + [limit + 1]).fetchall()
    return [dict(r) for r in fetched[:limit]], len(fetched) > limit


def _load_sessions(conn, since: int, until: int | None, max_rows: int) -> tuple[list[dict], bool, int]:
    pages, cut_pages = _read(conn, "visit_events", since, until, max_rows)
    actions, cut_actions = _read(conn, "visit_actions", since, until, max_rows)
    times, cut_times = _read(conn, "page_times", since, until, max_rows)
    sessions = build_sessions(sorted(pages, key=lambda r: (r["visitor_id"], r["ts"], r["id"])))
    unmatched = attach_extras(sessions, actions, times)
    return sessions, cut_pages or cut_actions or cut_times, unmatched


def _health(conn: sqlite3.Connection, now: float) -> dict:
    today = _day_start(now)

    def one(sql: str, *args):
        return conn.execute(sql, args).fetchone()[0]

    return {
        "last_pageview": one("SELECT MAX(ts) FROM visit_events"),
        "last_action": one("SELECT MAX(ts) FROM visit_actions"),
        "today_pageviews": one("SELECT COUNT(*) FROM visit_events WHERE ts >= ?", today),
        "today_actions": one("SELECT COUNT(*) FROM visit_actions WHERE ts >= ?", today),
        "today_times": one("SELECT COUNT(*) FROM page_times WHERE ts >= ?", today),
        "page_cap": MAX_ROWS_PER_DAY,
        "extra_cap": MAX_EXTRA_ROWS_PER_DAY,
        "excluded_browsers": one("SELECT COUNT(*) FROM excluded_visitors"),
        "last_backup": _latest_backup(),
    }


def summarize(days: int = 7, audience: str = "all", device: str = "all", recent_limit: int = 100,
              now: float | None = None, max_rows: int = 200_000, exclude_suspicious: bool = False) -> dict:
    """days=1 이면 오늘(KST 0시부터). audience: all|member|guest (방문 단위), device: all|PC|모바일|태블릿."""
    now = time.time() if now is None else now
    since = _day_start(now) - (days - 1) * 86400
    # 이전 기간 = 시작과 끝을 같은 길이만큼 앞당긴다(오늘은 '어제 같은 시각까지'와 비교)
    prev_since, prev_until = since - days * 86400, int(now) - days * 86400
    with _lock, _connect() as conn:
        _purge(conn, now)
    with _connect() as conn:
        conn.row_factory = sqlite3.Row
        sessions, truncated, unmatched = _load_sessions(conn, since, None, max_rows)
        first_seen = dict(conn.execute("SELECT visitor_id, first_ts FROM visitors").fetchall())
        first_event = conn.execute("SELECT MIN(ts) FROM visit_events").fetchone()[0]
        previous, compare_note = None, None
        if days * 2 > RETENTION_DAYS:
            compare_note = f"보관 기간({RETENTION_DAYS}일)이 짧아 이 길이는 비교하지 않습니다."
        elif first_event is None or first_event > prev_since:
            # 일부만 모은 기간과 비교하면 늘어난 것처럼 보인다
            compare_note = "이전 기간 전체의 기록이 아직 없어 비교하지 않습니다."
        else:
            prev_sessions, prev_cut, _ = _load_sessions(conn, prev_since, prev_until, max_rows)
            if prev_cut or truncated:
                compare_note = "기록이 너무 많아 비교하지 않습니다."
            else:
                prev_sessions = _flag(prev_sessions, first_seen, now, exclude_suspicious)
                previous = _compare_numbers(_filter(prev_sessions, audience, device))
        health = _health(conn, now)
    health["unmatched_actions"] = unmatched

    # 의심 표시는 기기·로그인 조건으로 거르기 전에 전체를 보고 정한다
    suspicious_total = sum(bool(s["suspicious"]) for s in _flag(sessions, first_seen, now, False))
    if exclude_suspicious:
        sessions = [s for s in sessions if not s["suspicious"]]
    sessions = _filter(sessions, audience, device)
    current = _compare_numbers(sessions)
    for s in sessions:
        # 의심 표시와 겹치지 않게 센다('의심 포함·제외'를 바꿔도 이 수는 같다)
        s["no_signal"] = not s["suspicious"] and has_no_signal(s, now)

    visitors = {s["visitor_id"] for s in sessions}
    member_visitors = {s["visitor_id"] for s in sessions if s["logged_in"]}
    returning = {v for v in visitors if first_seen.get(v, since) < since}

    daily: dict = {}
    for i in range(days):
        key = datetime.fromtimestamp(since + i * 86400, KST).strftime("%Y-%m-%d")
        daily[key] = {"date": key, "member": set(), "guest": set(), "sessions": 0, "pageviews": 0}
    hourly = [0] * 24
    pages: Counter = Counter()
    page_visitors: dict = defaultdict(set)
    page_visits: Counter = Counter()
    dwell: dict = defaultdict(list)
    sources: dict = defaultdict(lambda: {"sessions": 0, "visitors": set()})
    # 방문자별: 이 기간 첫 방문의 유입 경로, 도달한 화면, 한 행동
    first_source: dict = {}
    reached: dict = defaultdict(set)
    done: dict = defaultdict(set)
    action_count: Counter = Counter()
    action_visitors: dict = defaultdict(set)
    action_details: dict = defaultdict(Counter)
    breakdown = {k: Counter() for k in ("device", "browser", "os", "country", "entry", "exit", "campaign")}

    for s in sorted(sessions, key=lambda x: x["start"]):
        vid = s["visitor_id"]
        first_source.setdefault(vid, s["source"])
        start = datetime.fromtimestamp(s["start"], KST)
        hourly[start.hour] += 1
        d = daily.get(start.strftime("%Y-%m-%d"))
        if d:
            d["sessions"] += 1
            d["pageviews"] += len(s["pages"])
            d["member" if s["logged_in"] else "guest"].add(vid)
        sources[s["source"]]["sessions"] += 1
        sources[s["source"]]["visitors"].add(vid)
        for p in s["pages"]:
            pages[p["path"]] += 1
            page_visitors[p["path"]].add(vid)
        for path in {p["path"] for p in s["pages"]}:
            page_visits[path] += 1
            if s["dwell"].get(path):
                dwell[path].append(s["dwell"][path])
        for key, _, prefix in REACH_STEPS:
            if any(_under(p["path"], prefix) for p in s["pages"]):
                reached[vid].add(key)
        for a in s["actions"]:
            done[vid].add(a["name"])
            action_count[a["name"]] += 1
            action_visitors[a["name"]].add(vid)
            if a["detail"] is not None:
                action_details[a["name"]][a["detail"]] += 1
        for key in ("device", "browser", "os"):
            breakdown[key][s[key]] += 1
        if s["country"]:
            breakdown["country"][s["country"]] += 1
        breakdown["entry"][s["pages"][0]["path"]] += 1
        breakdown["exit"][s["pages"][-1]["path"]] += 1
        if s["utm_campaign"]:
            breakdown["campaign"][s["utm_campaign"]] += 1

    # 유입 경로별 단계: 방문자 1명은 '이 기간에 처음 들어온 경로' 하나에만 센다(각 단계는 따로 센 값)
    by_first: dict = defaultdict(list)
    for vid, name in first_source.items():
        by_first[name].append(vid)

    def stage_counts(ids) -> dict:
        return {
            "visitors": len(ids),
            **{f"reach_{k}": sum(1 for v in ids if k in reached.get(v, ())) for k, _, _ in REACH_STEPS},
            **{name: sum(1 for v in ids if name in done.get(v, ())) for name in FUNNEL_STEPS},
        }

    recent = sorted(sessions, key=lambda s: s["start"], reverse=True)[:recent_limit]
    return {
        "days": days,
        "since": since,
        "generated_at": int(now),
        "collecting_since": first_event,
        "retention_days": RETENTION_DAYS,
        "truncated": truncated,
        "health": health,
        "totals": {
            "visitors": len(visitors),
            "member_visitors": len(member_visitors),
            # 기간 중 한 번이라도 로그인 상태였던 방문자는 로그인 쪽으로만 센다(합 = 전체)
            "guest_visitors": len(visitors - member_visitors),
            "new_visitors": len(visitors - returning),
            "returning_visitors": len(returning),
            "sessions": len(sessions),
            "member_sessions": sum(1 for s in sessions if s["logged_in"]),
            "pageviews": current["pageviews"],
            "single_page_sessions": sum(1 for s in sessions if len(s["pages"]) == 1),
            "no_signal_sessions": sum(1 for s in sessions if s["no_signal"]),
            "active_now": len({s["visitor_id"] for s in sessions if s["end"] >= now - 300}),
            # 빼고 보는 중이면 '뺀 수', 아니면 조건에 맞는 방문 중 의심 표시 수
            "suspicious_sessions": suspicious_total if exclude_suspicious else sum(bool(s["suspicious"]) for s in sessions),
            "suspicious_excluded": exclude_suspicious,
        },
        "comparison": {"current": current, "previous": previous, "note": compare_note,
                       "previous_from": prev_since, "previous_to": prev_until},
        "daily": [{**d, "member": len(d["member"]), "guest": len(d["guest"] - d["member"])} for d in daily.values()],
        "hourly": [{"hour": h, "sessions": n} for h, n in enumerate(hourly)],
        "funnel": {
            "total": stage_counts(list(first_source)),
            "by_source": sorted(
                ({"name": name, **stage_counts(ids)} for name, ids in by_first.items()),
                key=lambda x: (-x["visitors"], x["name"]),
            )[:30],
        },
        "sources": sorted(
            ({"name": name, "sessions": v["sessions"], "visitors": len(v["visitors"])} for name, v in sources.items()),
            key=lambda x: (-x["sessions"], x["name"]),
        )[:30],
        "actions": [
            {"name": name, "label": ACTIONS.get(name, (name, None))[0], "count": n,
             "visitors": len(action_visitors[name]), "details": _top(action_details[name], 20)}
            for name, n in action_count.most_common()
        ],
        "action_labels": {name: label for name, (label, _) in ACTIONS.items()},
        "pages": [
            {"name": p, "count": n, "visitors": len(page_visitors[p]), "visits": page_visits[p],
             "timed_visits": len(dwell[p]),
             "median_seconds": round(statistics.median(dwell[p])) if dwell[p] else None}
            for p, n in pages.most_common(30)
        ],
        "devices": _top(breakdown["device"]),
        "browsers": _top(breakdown["browser"]),
        "os": _top(breakdown["os"]),
        "countries": _top(breakdown["country"]),
        "entry_pages": _top(breakdown["entry"]),
        "exit_pages": _top(breakdown["exit"]),
        "campaigns": _top(breakdown["campaign"]),
        "recent": [
            {**{k: s[k] for k in ("start", "end", "logged_in", "source", "ref_host", "utm_medium", "utm_campaign",
                                  "device", "browser", "os", "country", "suspicious", "no_signal", "actions")},
             # 화면에는 익명 id 앞 6자리만(같은 방문자의 재방문을 알아보는 용도)
             "visitor": s["visitor_id"][:6], "is_returning": s["visitor_id"] in returning,
             "page_count": len(s["pages"]), "pages": s["pages"][:50],
             "seconds": sum(s["dwell"].values()) or None}
            for s in recent
        ],
    }
