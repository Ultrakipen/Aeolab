"""자체 방문 통계 — 개인정보를 저장하지 않는지, 관리자·봇이 빠지는지, 집계가 맞는지."""

import sqlite3

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from routers import visits
from services import visit_store

CHROME_PC = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
IPHONE_KAKAO = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 KAKAOTALK 11.0.0"
ANDROID_SAMSUNG = "Mozilla/5.0 (Linux; Android 14; SM-S921N) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/25.0 Chrome/121.0.0.0 Mobile Safari/537.36"
VID = "a1b2c3d4-0000-4000-8000-000000000001"
VID2 = "b1b2c3d4-0000-4000-8000-000000000002"
NOW = 1_800_000_000.0


@pytest.fixture(autouse=True)
def tmp_db(tmp_path, monkeypatch):
    monkeypatch.setenv("VISIT_DB_PATH", str(tmp_path / "visits.db"))
    monkeypatch.setenv("ADMIN_EMAILS", "Boss@example.com")
    monkeypatch.setenv("ADMIN_SECRET_KEY", "k" * 32)
    monkeypatch.delenv("VISIT_TRACKING_ENABLED", raising=False)
    visit_store._last_purge_day = None
    visits._rate.clear()
    visits._auth_memo.clear()
    visits._stats.clear()
    visits._last_error.clear()

    async def fake_user(authorization):
        token = authorization.removeprefix("Bearer ")
        if token.startswith("admin"):
            return {"id": "1", "email": "boss@example.com"}
        if token.startswith("member"):
            return {"id": "2", "email": "owner@example.com"}
        raise ValueError("invalid")

    monkeypatch.setattr(visits, "get_current_user", fake_user)


def client():
    app = FastAPI()
    app.include_router(visits.router, prefix="/api/visit")
    app.include_router(visits.admin_router, prefix="/admin/visitors")
    return TestClient(app)


def send(c, ua=CHROME_PC, origin="https://aeolab.co.kr", headers=None, **body):
    payload = {"vid": VID, "path": "/", **body}
    return c.post("/api/visit", json=payload, headers={"user-agent": ua, "origin": origin, **(headers or {})})


def rows():
    conn = sqlite3.connect(visit_store.db_path())
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM visit_events ORDER BY id")]
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()


def event(vid=VID, path="/", ref=None, logged_in=False, device="PC", utm=None):
    return {"visitor_id": vid, "path": path, "ref_host": ref, "utm_source": utm, "utm_medium": None,
            "utm_campaign": None, "logged_in": logged_in, "device": device, "browser": "크롬", "os": "윈도우"}


def test_stores_no_ip_email_query_or_full_referrer():
    c = client()
    token = "member" + "x" * 40
    r = send(c, path="/pricing?email=a@b.com&token=SECRET#x", ref="https://search.naver.com/search.naver?query=비밀검색어",
             token=token, headers={"x-real-ip": "203.0.113.77", "cf-ipcountry": "KR"})
    assert r.status_code == 204
    (row,) = rows()
    assert row["path"] == "/pricing" and row["ref_host"] == "search.naver.com" and row["logged_in"] == 1
    assert row["country"] == "KR"
    dumped = " ".join(str(v) for v in row.values())
    for secret in ("203.0.113.77", "owner@example.com", "SECRET", "비밀검색어", token, "Mozilla"):
        assert secret not in dumped


def test_identifiers_in_path_are_masked():
    assert visit_store.clean_path("/admin-x/550e8400-e29b-41d4-a716-446655440000") == "/admin-x/:id"
    assert visit_store.clean_path("/support/1234") == "/support/:id"
    assert visit_store.clean_path("/s/Ab3dEf6hIj9lMn2pQr5tUv8x") == "/s/:id"
    assert visit_store.clean_path("/u/a%40b.com") == "/u/:id"
    # 읽을 수 있는 긴 주소와 한글 지역 주소는 그대로
    assert visit_store.clean_path("/blog/naver-ai-briefing-guide-2026") == "/blog/naver-ai-briefing-guide-2026"
    assert visit_store.clean_path("/area/%EC%84%9C%EC%9A%B8/restaurant") == "/area/서울/restaurant"
    assert visit_store.clean_path("//evil.com") is None
    assert visit_store.clean_utm("010-1234-5678") is None
    assert visit_store.clean_ref_host("https://aeolab.co.kr/pricing") is None


def test_bots_foreign_origin_admin_path_and_disabled_are_not_stored(monkeypatch):
    c = client()
    for ua in ("Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
               "Mozilla/5.0 (compatible; Yeti/1.1; +https://naver.me/spd)", "curl/8.0", ""):
        send(c, ua=ua)
    send(c, origin="https://evil.example")
    send(c, path="/admin/visitors")
    send(c, vid="short")
    assert c.post("/api/visit", content=b"not json", headers={"user-agent": CHROME_PC, "origin": "https://aeolab.co.kr"}).status_code == 204
    monkeypatch.setenv("VISIT_TRACKING_ENABLED", "false")
    send(c)
    assert rows() == []


def test_admin_login_removes_earlier_rows_and_blocks_later():
    c = client()
    send(c, path="/pricing")
    assert len(rows()) == 1
    send(c, path="/dashboard", token="admin" + "x" * 40)
    send(c, path="/")  # 로그아웃 뒤 같은 브라우저
    assert rows() == []


def test_admin_browser_exclude_request_only_removes_own_rows():
    c = client()
    send(c)
    send(c, vid=VID2)
    send(c, exclude=True, token="admin" + "x" * 40)
    send(c)
    assert [r["visitor_id"] for r in rows()] == [VID2]


def test_exclude_request_without_admin_proof_is_rejected_and_stores_nothing():
    # 2026-12-02 보안 점검: 로그인 없이·일반 회원 토큰·위조 토큰으로는 제외 목록에 행을 만들 수 없다
    c = client()
    send(c)
    for extra in ({}, {"token": "member" + "x" * 40}, {"token": "forged" + "x" * 40}, {"token": 123}, {"token": "short"}):
        for i in range(3):
            send(c, vid=f"c1b2c3d4-0000-4000-8000-00000000010{i}", exclude=True, **extra)
    send(c, vid=VID, exclude=True)
    conn = sqlite3.connect(visit_store.db_path())
    try:
        assert conn.execute("SELECT COUNT(*) FROM excluded_visitors").fetchone()[0] == 0
    finally:
        conn.close()
    assert [r["visitor_id"] for r in rows()] == [VID]                      # 기존 기록도 그대로
    assert visits._stats["exclude_rejected"] == 16 and visits._stats["excluded"] == 0


def test_exclude_request_with_admin_token_is_recorded():
    c = client()
    send(c, exclude=True, token="admin" + "x" * 40)
    conn = sqlite3.connect(visit_store.db_path())
    try:
        assert [r[0] for r in conn.execute("SELECT visitor_id FROM excluded_visitors")] == [VID]
    finally:
        conn.close()


def test_invalid_token_is_recorded_as_guest():
    send(client(), token="forged" + "x" * 40)
    assert [r["logged_in"] for r in rows()] == [0]


def test_rate_limit_and_daily_cap(monkeypatch):
    monkeypatch.setattr(visits, "_RATE_PER_MIN", 3)
    c = client()
    for _ in range(6):
        send(c, headers={"x-real-ip": "198.51.100.1"})
    assert len(rows()) <= 6 and len(rows()) >= 3
    monkeypatch.setattr(visit_store, "MAX_ROWS_PER_DAY", len(rows()))
    visits._rate.clear()
    before = len(rows())
    send(c)
    assert len(rows()) == before


def test_user_agent_parsing():
    assert visit_store.parse_user_agent(CHROME_PC) == {"browser": "크롬", "device": "PC", "os": "윈도우"}
    assert visit_store.parse_user_agent(IPHONE_KAKAO) == {"browser": "카카오톡 앱", "device": "모바일", "os": "iOS"}
    assert visit_store.parse_user_agent(ANDROID_SAMSUNG) == {"browser": "삼성 인터넷", "device": "모바일", "os": "안드로이드"}


def test_source_classification():
    f = visit_store.classify_source
    assert f("m.search.naver.com", None) == "네이버 검색"
    assert f("m.blog.naver.com", None) == "네이버 블로그"
    assert f("www.google.co.kr", None) == "구글"
    assert f("gemini.google.com", None) == "제미나이"
    assert f("chatgpt.com", None) == "ChatGPT"
    assert f("notgoogle.example", None) == "notgoogle.example"
    assert f(None, None) == "직접·알 수 없음"
    assert f("google.com", "kakao_share") == "링크표시: kakao_share"


def test_summary_sessions_totals_and_reach():
    # 방문자1: 어제 1회(재방문 판정용) → 오늘 방문 2회(30분 넘게 끊김), 두 번째에 로그인
    visit_store.record(event(path="/", ref="search.naver.com"), now=NOW - 86400)
    visit_store.record(event(path="/", ref="search.naver.com"), now=NOW - 4000)
    visit_store.record(event(path="/trial"), now=NOW - 3900)
    visit_store.record(event(path="/dashboard", logged_in=True), now=NOW - 100)
    visit_store.record(event(vid=VID2, path="/pricing", device="모바일"), now=NOW - 50)

    s = visit_store.summarize(days=1, now=NOW)
    t = s["totals"]
    assert (t["visitors"], t["member_visitors"], t["guest_visitors"]) == (2, 1, 1)
    assert (t["sessions"], t["member_sessions"], t["pageviews"]) == (3, 1, 4)
    assert (t["new_visitors"], t["returning_visitors"], t["active_now"]) == (1, 1, 2)
    assert s["daily"][-1]["member"] == 1 and s["daily"][-1]["guest"] == 1
    naver = next(x for x in s["sources"] if x["name"] == "네이버 검색")
    assert naver["sessions"] == 1
    # 단계는 방문자의 '처음 들어온 경로' 하나에만 센다 — 두 번째(직접) 방문의 대시보드 도달도 네이버 몫
    first = next(x for x in s["funnel"]["by_source"] if x["name"] == "네이버 검색")
    assert (first["visitors"], first["reach_trial"], first["reach_dashboard"]) == (1, 1, 1)
    assert sum(x["visitors"] for x in s["funnel"]["by_source"]) == s["funnel"]["total"]["visitors"] == 2
    assert [p["path"] for p in s["recent"][-1]["pages"]] == ["/", "/trial"]
    assert s["recent"][0]["visitor"] == VID2[:6] and "visitor_id" not in s["recent"][0]

    assert visit_store.summarize(days=1, audience="member", now=NOW)["totals"]["sessions"] == 1
    assert visit_store.summarize(days=1, audience="guest", now=NOW)["totals"]["sessions"] == 2
    assert visit_store.summarize(days=1, device="모바일", now=NOW)["totals"]["pageviews"] == 1
    assert visit_store.summarize(days=7, now=NOW)["totals"]["sessions"] == 4


def test_old_rows_are_deleted():
    visit_store.record(event(), now=NOW - (visit_store.RETENTION_DAYS + 1) * 86400)
    visit_store._last_purge_day = None
    visit_store.record(event(vid=VID2), now=NOW)
    assert [r["visitor_id"] for r in rows()] == [VID2]


def test_summary_requires_admin_key():
    c = client()
    assert c.get("/admin/visitors/summary").status_code == 403
    ok = c.get("/admin/visitors/summary", headers={"x-admin-key": "k" * 32})
    assert ok.status_code == 200 and ok.json()["totals"]["visitors"] == 0 and ok.json()["enabled"] is True
    assert c.get("/admin/visitors/summary?days=365", headers={"x-admin-key": "k" * 32}).status_code == 422
