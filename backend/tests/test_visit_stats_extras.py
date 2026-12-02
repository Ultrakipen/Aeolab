"""방문 통계 11-29 추가분 — 행동·머문 시간·이전 기간 비교·백업·수집 상태."""

import re
import sqlite3
from pathlib import Path

import pytest

from routers import visits
from services import visit_store
from tests.test_visit_stats import NOW, VID, VID2, client, event, rows, send, tmp_db  # noqa: F401  (tmp_db: 격리 fixture)

ADMIN = {"x-admin-key": "k" * 32}


def table(name):
    conn = sqlite3.connect(visit_store.db_path())
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(f"SELECT * FROM {name} ORDER BY id")]
    finally:
        conn.close()


@pytest.mark.parametrize("value", ["post-2026-11-28", "2026-11-28", "20261128", "첫글-2026.11.28"])
def test_dates_are_not_treated_as_phone_numbers(value):
    # 11-28 배포판 결함: 날짜가 전화번호로 판정돼 캠페인 이름이 버려졌다
    assert visit_store.clean_utm(value) == value
    assert visit_store.clean_path(f"/blog/update-{value}") == f"/blog/update-{value}"


@pytest.mark.parametrize("value", ["010-1234-5678", "01012345678", "02-123-4567", "+82-10-1234-5678", "call-055 123 4567", "1588-1234"])
def test_phone_numbers_are_still_removed(value):
    assert visit_store.clean_utm(value) is None
    assert visit_store.clean_path(f"/u/{value}") == "/u/:id"


def test_actions_only_allowlisted_names_and_safe_values():
    c = client()
    token = "member" + "x" * 40
    send(c, kind="action", name="trial_start", detail="restaurant", path="/trial", token=token)
    send(c, kind="action", name="help_search_query", detail="secret", path="/")            # 목록에 없음
    send(c, kind="action", name="trial_tab_view", detail="우리 가게 이름", path="/trial")    # 자유 입력 형태
    send(c, kind="action", name="cta_click", detail="01012345678", path="/")
    send(c, kind="action", name="calculator_used", detail="a@b.com", path="/tools")
    send(c, kind="action", name="kakao_share_click", detail="abc", path="/")              # 값을 받지 않는 행동
    send(c, kind="action", name=["x"], path="/")
    send(c, kind="unknown", path="/")
    saved = table("visit_actions")
    assert [(r["name"], r["detail"]) for r in saved] == [
        ("trial_start", "restaurant"), ("trial_tab_view", None), ("cta_click", None),
        ("calculator_used", None), ("kakao_share_click", None)]
    assert token not in " ".join(str(v) for r in saved for v in r.values())
    # 행동·알 수 없는 종류의 요청이 화면 조회로 저장되면 안 된다
    assert rows() == []
    # 거절은 '형식 오류'로 세야 한다 — '저장 실패'로 세면 상태 화면에 거짓 장애 경고가 뜬다
    assert (visits._stats["invalid"], visits._stats["error"]) == (3, 0)


def test_time_is_capped_and_bad_values_ignored():
    c = client()
    for seconds in (40, 99999, 0, -5, "30", True, 1.5, None):
        send(c, kind="time", seconds=seconds, path="/pricing")
    assert [r["seconds"] for r in table("page_times")] == [40, visit_store.MAX_DWELL_SECONDS]
    assert rows() == []


def test_excluding_browser_also_removes_actions_and_times():
    c = client()
    send(c)
    send(c, kind="action", name="trial_start", path="/trial")
    send(c, kind="time", seconds=5, path="/")
    send(c, exclude=True, token="admin" + "x" * 40)
    send(c, kind="action", name="trial_start", path="/trial")
    send(c, kind="time", seconds=5, path="/")
    assert rows() == [] and table("visit_actions") == [] and table("page_times") == []


def test_funnel_actions_dwell_and_timeline():
    visit_store.record(event(path="/", ref="search.naver.com"), now=NOW - 1000)
    # 화면 기록보다 조금 먼저 도착한 행동도 같은 방문에 붙는다
    visit_store.record_action(VID, "cta_click", "hero", "/", now=NOW - 1001)
    visit_store.record(event(path="/trial"), now=NOW - 900)
    visit_store.record_action(VID, "trial_start", "cafe", "/trial", now=NOW - 890)
    visit_store.record_action(VID, "trial_start", "cafe", "/trial", now=NOW - 880)
    visit_store.record_time(VID, "/trial", 30, now=NOW - 870)
    visit_store.record_time(VID, "/trial", 12, now=NOW - 860)
    visit_store.record_time(VID, "/never-seen", 500, now=NOW - 860)                    # 본 적 없는 화면
    visit_store.record_action(VID2, "trial_start", "cafe", "/trial", now=NOW - 800)    # 화면 기록 없는 방문자

    s = visit_store.summarize(days=1, now=NOW)
    assert s["funnel"]["total"]["trial_start"] == 1 and s["funnel"]["total"]["trial_complete"] == 0
    start = next(a for a in s["actions"] if a["name"] == "trial_start")
    assert (start["count"], start["visitors"], start["details"]) == (2, 1, [{"name": "cafe", "count": 2}])
    assert [a["name"] for a in s["recent"][0]["actions"]] == ["cta_click", "trial_start", "trial_start"]
    trial = next(p for p in s["pages"] if p["name"] == "/trial")
    assert (trial["median_seconds"], trial["timed_visits"], trial["visits"]) == (42, 1, 1)
    home = next(p for p in s["pages"] if p["name"] == "/")
    assert (home["median_seconds"], home["timed_visits"]) == (None, 0)
    assert s["recent"][0]["seconds"] == 42
    assert s["health"]["unmatched_actions"] == 1


def test_comparison_waits_for_a_complete_previous_period():
    day = visit_store._day_start(NOW)
    now = day + 12 * 3600
    visit_store.record(event(path="/"), now=day - 86400 + 3600)    # 어제 01시 — 어제 0시부터의 기록은 없음
    visit_store.record(event(path="/"), now=now - 60)
    s = visit_store.summarize(days=1, now=now)
    assert s["comparison"]["previous"] is None and s["comparison"]["note"]

    visit_store.record(event(vid=VID2), now=day - 2 * 86400 + 100)         # 그제 기록이 있으면 어제는 온전
    visit_store.record(event(vid=VID2), now=day - 86400 + 20 * 3600)       # 어제 20시 — '같은 시각까지'라 제외
    visit_store.record_action(VID, "trial_start", None, "/trial", now=day - 86400 + 3700)
    c = visit_store.summarize(days=1, now=now)["comparison"]
    assert c["previous"]["visitors"] == 1 and c["previous"]["pageviews"] == 1 and c["previous"]["trial_start"] == 1
    assert c["current"]["visitors"] == 1 and c["current"]["trial_start"] == 0
    assert "90" in visit_store.summarize(days=90, now=now)["comparison"]["note"]


def test_suspicious_is_flagged_but_still_counted():
    for i in range(15):
        visit_store.record(event(path=f"/p{i}"), now=NOW - 100 + i)
    for i in range(14):
        visit_store.record(event(vid=VID2, path=f"/p{i}"), now=NOW - 100 + i)
    s = visit_store.summarize(days=1, now=NOW)
    assert s["totals"]["suspicious_sessions"] == 1 and s["totals"]["visitors"] == 2
    assert sorted(bool(r["suspicious"]) for r in s["recent"]) == [False, True]


def test_backup_never_keeps_rows_past_retention():
    keep, retention = visit_store.BACKUP_KEEP_DAYS, visit_store.RETENTION_DAYS
    old = NOW - (retention - keep + 1) * 86400     # 복사본에 넣으면 보관 기간을 넘겨 남게 되는 기록
    visit_store.record(event(path="/old"), now=old)
    visit_store.record_action(VID, "trial_start", None, "/old", now=old)
    visit_store.record_time(VID, "/old", 5, now=old)
    visit_store._last_purge_day = None
    visit_store.record(event(vid=VID2, path="/new"), now=NOW - 10)

    folder = visit_store.db_path().parent / "backups"
    folder.mkdir()
    for offset in (keep - 1, keep, keep + 5):
        name = visit_store.datetime.fromtimestamp(NOW - offset * 86400, visit_store.KST).strftime("visits_%Y%m%d.db")
        (folder / name).write_bytes(b"x")

    target = visit_store.backup(now=NOW)
    assert target and target.exists()
    conn = sqlite3.connect(target)
    assert [r[0] for r in conn.execute("SELECT path FROM visit_events")] == ["/new"]
    assert conn.execute("SELECT COUNT(*) FROM visit_actions").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM page_times").fetchone()[0] == 0
    conn.close()
    assert len(list(folder.glob("visits_*.db"))) == 2        # 오늘 것 + (keep-1)일 전 것
    assert not list(folder.glob("*.partial"))
    # 원본은 보관 기간 안이면 그대로
    assert [r["path"] for r in rows()] == ["/old", "/new"]


def test_backup_without_data_does_nothing():
    assert visit_store.backup(now=NOW) is None and not visit_store.db_path().exists()


def test_health_shows_cap_errors_and_admin_setting(monkeypatch):
    c = client()
    send(c)
    send(c, ua="curl/8.0")
    send(c, vid="short")

    def boom(*args, **kwargs):
        raise OSError("disk full")

    with monkeypatch.context() as m:
        m.setattr(visit_store, "MAX_ROWS_PER_DAY", 1)
        send(c)
        m.setattr(visit_store, "record_action", boom)
        assert send(c, kind="action", name="trial_start", path="/trial").status_code == 204
    h = c.get("/admin/visitors/summary", headers=ADMIN).json()["health"]
    got = {k: h["counts"].get(k, 0) for k in ("received", "saved", "bot", "invalid", "cap", "error")}
    assert got == {"received": 5, "saved": 1, "bot": 1, "invalid": 1, "cap": 1, "error": 1}
    assert h["last_error"]["type"] == "OSError" and h["admin_email_configured"] is True
    assert "boss@example.com" not in str(h).lower()
    monkeypatch.setenv("ADMIN_EMAILS", "")
    assert c.get("/admin/visitors/summary", headers=ADMIN).json()["health"]["admin_email_configured"] is False


def test_export_limit_is_bounded():
    c = client()
    assert c.get("/admin/visitors/summary?limit=5000", headers=ADMIN).status_code == 200
    assert c.get("/admin/visitors/summary?limit=5001", headers=ADMIN).status_code == 422


def test_backup_job_is_scheduled():
    source = (Path(__file__).resolve().parent.parent / "scheduler" / "jobs.py").read_text(encoding="utf-8")
    assert re.search(r'visit_stats_backup_job, "cron", hour=5, minute=40,\s*\n\s*id="visit_stats_backup"', source)


def test_chatgpt_utm_is_chatgpt_not_our_link():
    f = visit_store.classify_source
    assert f(None, "chatgpt.com") == "ChatGPT"
    assert f(None, "ChatGPT.com") == "ChatGPT"
    assert f(None, "kakao_share") == "링크표시: kakao_share"


def _visit(n, at, path="/help", ref=None):
    visit_store.record(event(vid=f"burst-visitor-{n:04d}", path=path, ref=ref), now=at)


def test_burst_of_silent_new_direct_visitors_is_flagged_and_can_be_excluded():
    # 몰린 4명(묶음) + 반응(본 시간)이 있는 1명 + 같은 시간대 검색 유입 1명
    for i in range(4):
        _visit(i, NOW - 4000 + i * 20, path=f"/guide/{i}")
    _visit(10, NOW - 3990)
    visit_store.record_time("burst-visitor-0010", "/help", 12, now=NOW - 3970)
    _visit(11, NOW - 3980, ref="www.google.com")
    s = visit_store.summarize(days=1, now=NOW)
    assert (s["totals"]["suspicious_sessions"], s["totals"]["sessions"]) == (4, 6)
    kept = visit_store.summarize(days=1, now=NOW, exclude_suspicious=True)
    assert (kept["totals"]["sessions"], kept["totals"]["suspicious_sessions"], kept["totals"]["suspicious_excluded"]) == (2, 4, True)


@pytest.mark.parametrize("count,gap", [(3, 20), (4, 120)])
def test_few_or_spread_out_direct_visits_are_not_flagged(count, gap):
    for i in range(count):
        _visit(i, NOW - 4000 + i * gap)
    assert visit_store.summarize(days=1, now=NOW)["totals"]["suspicious_sessions"] == 0


def test_recent_visits_wait_for_time_records_before_judging():
    for i in range(4):
        _visit(i, NOW - 200 + i * 10)
    assert visit_store.summarize(days=1, now=NOW)["totals"]["suspicious_sessions"] == 0


def test_new_funnel_actions_keep_their_step():
    c = client()
    send(c, kind="action", name="trial_input_step", detail="home/results", path="/")
    send(c, kind="action", name="trial_link_click", detail="body/tools", path="/tools/vat")
    assert [(r["name"], r["detail"]) for r in table("visit_actions")] == [
        ("trial_input_step", "home/results"), ("trial_link_click", "body/tools")]


def test_silent_single_page_visits_are_counted_separately_and_never_removed():
    _visit(1, NOW - 4000)                                                       # 반응 기록 없음
    _visit(2, NOW - 3000)                                                       # 본 시간 있음
    visit_store.record_time("burst-visitor-0002", "/help", 12, now=NOW - 2980)
    _visit(3, NOW - 2000, path="/")                                             # 행동 있음
    visit_store.record_action("burst-visitor-0003", "pricing_anchor_view", None, "/", now=NOW - 1990)
    _visit(4, NOW - 1500, path="/help")                                         # 두 화면
    _visit(4, NOW - 1480, path="/faq")
    _visit(5, NOW - 100)                                                        # 아직 본 시간이 안 왔을 수 있는 방문
    for exclude in (False, True):
        s = visit_store.summarize(days=1, now=NOW, exclude_suspicious=exclude)
        assert (s["totals"]["no_signal_sessions"], s["totals"]["sessions"], s["totals"]["suspicious_sessions"]) == (1, 5, 0)
    assert [r["visitor"] for r in s["recent"] if r["no_signal"]] == ["burst-"]
    assert sum(r["no_signal"] for r in s["recent"]) == 1


def test_flagged_visits_are_not_counted_twice_as_silent():
    for i in range(4):
        _visit(i, NOW - 4000 + i * 20, path=f"/guide/{i}")
    s = visit_store.summarize(days=1, now=NOW)
    assert (s["totals"]["suspicious_sessions"], s["totals"]["no_signal_sessions"]) == (4, 0)
