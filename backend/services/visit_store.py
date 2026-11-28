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
SESSION_GAP_SECONDS = 30 * 60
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
_PHONE_RE = re.compile(r"\d[\d\- ]{7,}\d")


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
    conn.execute("DELETE FROM visitors WHERE last_ts < ?", (cutoff,))
    conn.execute("DELETE FROM excluded_visitors WHERE ts < ?", (cutoff,))


def record(event: dict, now: float | None = None) -> bool:
    """event: visitor_id, path, ref_host, utm_*, is_entry, logged_in, device, browser, os, country. 저장했으면 True."""
    global _last_purge_day
    now = time.time() if now is None else now
    vid = event["visitor_id"]
    with _lock, _connect() as conn:
        day = datetime.fromtimestamp(now, KST).strftime("%Y-%m-%d")
        if _last_purge_day != day:
            _purge(conn, now)
            _last_purge_day = day
        if conn.execute("SELECT 1 FROM excluded_visitors WHERE visitor_id = ?", (vid,)).fetchone():
            return False
        today = conn.execute("SELECT COUNT(*) FROM visit_events WHERE ts >= ?", (_day_start(now),)).fetchone()[0]
        if today >= MAX_ROWS_PER_DAY:
            _logger.warning(f"[visits] 하루 저장 상한 {MAX_ROWS_PER_DAY}건 도달 — 이후 기록 생략")
            return False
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
    return True


def exclude_visitor(visitor_id: str, now: float | None = None) -> None:
    """관리자·시험 브라우저: 이미 쌓인 기록을 지우고 이후에도 저장하지 않는다."""
    now = time.time() if now is None else now
    with _lock, _connect() as conn:
        conn.execute("INSERT OR REPLACE INTO excluded_visitors (visitor_id, ts) VALUES (?,?)", (visitor_id, int(now)))
        conn.execute("DELETE FROM visit_events WHERE visitor_id = ?", (visitor_id,))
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


def summarize(days: int = 7, audience: str = "all", device: str = "all", recent_limit: int = 100,
              now: float | None = None, max_rows: int = 200_000) -> dict:
    """days=1 이면 오늘(KST 0시부터). audience: all|member|guest (방문 단위), device: all|PC|모바일|태블릿."""
    now = time.time() if now is None else now
    since = _day_start(now) - (days - 1) * 86400
    with _lock, _connect() as conn:
        _purge(conn, now)
    with _connect() as conn:
        conn.row_factory = sqlite3.Row
        fetched = conn.execute(
            "SELECT * FROM visit_events WHERE ts >= ? ORDER BY ts DESC LIMIT ?", (since, max_rows + 1)
        ).fetchall()
        truncated = len(fetched) > max_rows
        rows = sorted((dict(r) for r in fetched[:max_rows]), key=lambda r: (r["visitor_id"], r["ts"], r["id"]))
        first_seen = dict(conn.execute("SELECT visitor_id, first_ts FROM visitors").fetchall())
        first_event = conn.execute("SELECT MIN(ts) FROM visit_events").fetchone()[0]

    sessions = build_sessions(rows)
    if audience in ("member", "guest"):
        sessions = [s for s in sessions if s["logged_in"] == (audience == "member")]
    if device != "all":
        sessions = [s for s in sessions if s["device"] == device]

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
    sources: dict = defaultdict(lambda: {"sessions": 0, "visitors": set(), "reach": {k: set() for k, _, _ in REACH_STEPS}})
    breakdown = {k: Counter() for k in ("device", "browser", "os", "country", "entry", "exit", "campaign")}

    for s in sessions:
        start = datetime.fromtimestamp(s["start"], KST)
        hourly[start.hour] += 1
        d = daily.get(start.strftime("%Y-%m-%d"))
        if d:
            d["sessions"] += 1
            d["pageviews"] += len(s["pages"])
            d["member" if s["logged_in"] else "guest"].add(s["visitor_id"])
        src = sources[s["source"]]
        src["sessions"] += 1
        src["visitors"].add(s["visitor_id"])
        for p in s["pages"]:
            pages[p["path"]] += 1
            page_visitors[p["path"]].add(s["visitor_id"])
        for key, _, prefix in REACH_STEPS:
            if any(_under(p["path"], prefix) for p in s["pages"]):
                src["reach"][key].add(s["visitor_id"])
        for key in ("device", "browser", "os"):
            breakdown[key][s[key]] += 1
        breakdown["country"][s["country"] or "확인 불가"] += 1
        breakdown["entry"][s["pages"][0]["path"]] += 1
        breakdown["exit"][s["pages"][-1]["path"]] += 1
        if s["utm_campaign"]:
            breakdown["campaign"][s["utm_campaign"]] += 1

    recent = sorted(sessions, key=lambda s: s["start"], reverse=True)[:recent_limit]
    pageviews = sum(len(s["pages"]) for s in sessions)
    return {
        "days": days,
        "since": since,
        "generated_at": int(now),
        "collecting_since": first_event,
        "retention_days": RETENTION_DAYS,
        "truncated": truncated,
        "totals": {
            "visitors": len(visitors),
            "member_visitors": len(member_visitors),
            # 기간 중 한 번이라도 로그인 상태였던 방문자는 로그인 쪽으로만 센다(합 = 전체)
            "guest_visitors": len(visitors - member_visitors),
            "new_visitors": len(visitors - returning),
            "returning_visitors": len(returning),
            "sessions": len(sessions),
            "member_sessions": sum(1 for s in sessions if s["logged_in"]),
            "pageviews": pageviews,
            "single_page_sessions": sum(1 for s in sessions if len(s["pages"]) == 1),
            "active_now": len({s["visitor_id"] for s in sessions if s["end"] >= now - 300}),
        },
        "daily": [{**d, "member": len(d["member"]), "guest": len(d["guest"] - d["member"])} for d in daily.values()],
        "hourly": [{"hour": h, "sessions": n} for h, n in enumerate(hourly)],
        "sources": sorted(
            ({"name": name, "sessions": v["sessions"], "visitors": len(v["visitors"]),
              "reach": {k: len(ids) for k, ids in v["reach"].items()}} for name, v in sources.items()),
            key=lambda x: (-x["sessions"], x["name"]),
        )[:30],
        "reach_steps": [{"key": k, "label": label} for k, label, _ in REACH_STEPS],
        "pages": [{"name": p, "count": n, "visitors": len(page_visitors[p])} for p, n in pages.most_common(30)],
        "devices": _top(breakdown["device"]),
        "browsers": _top(breakdown["browser"]),
        "os": _top(breakdown["os"]),
        "countries": _top(breakdown["country"]),
        "entry_pages": _top(breakdown["entry"]),
        "exit_pages": _top(breakdown["exit"]),
        "campaigns": _top(breakdown["campaign"]),
        "recent": [
            {**{k: s[k] for k in ("start", "end", "logged_in", "source", "ref_host", "utm_medium", "utm_campaign",
                                  "device", "browser", "os", "country")},
             # 화면에는 익명 id 앞 6자리만(같은 방문자의 재방문을 알아보는 용도)
             "visitor": s["visitor_id"][:6], "is_returning": s["visitor_id"] in returning,
             "page_count": len(s["pages"]), "pages": s["pages"][:50]}
            for s in recent
        ],
    }
