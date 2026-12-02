"""미수집 기본값 2단계(백엔드) — A6 블로그 벤치마크, A7 창업 경쟁사 준비도, A9 리뷰 팁 (2026-12-02)."""
import asyncio
import os

os.environ.setdefault("GEMINI_API_KEY", "test-key-not-used")
os.environ.setdefault("OPENAI_API_KEY", "test-key-not-used")

import pytest  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ── A6 ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_a6_zero_counts_are_left_out_of_bars_and_average():
    from routers.blog import _blog_mention_benchmark

    got = _blog_mention_benchmark(40, [{"name": "A", "blog_mention_count": 100}, {"name": "B", "blog_mention_count": 0}, {"name": "C", "blog_mention_count": None}])
    assert got == {"my_count": 40, "competitors": [{"name": "A", "blog_mention_count": 100}], "avg_count": 70.0}   # 0 이 평균을 끌어내리지 않는다


def test_a6_my_zero_is_unknown_so_the_chart_is_hidden_and_average_ignores_it():
    from routers.blog import _blog_mention_benchmark

    got = _blog_mention_benchmark(0, [{"name": "A", "blog_mention_count": 30}, {"name": "B", "blog_mention_count": 10}])
    assert got["my_count"] is None and got["avg_count"] == 20.0
    assert _blog_mention_benchmark(None, []) == {"my_count": None, "competitors": [], "avg_count": 0}
    assert _blog_mention_benchmark("abc", [{"blog_mention_count": "x"}])["competitors"] == []


def test_a6_fetch_only_reads_active_competitors():
    from routers import blog

    calls = []

    class Q:
        def __init__(self, table):
            self.table = table

        def select(self, *a, **k):
            return self

        def eq(self, col, val):
            calls.append((self.table, col, val))
            return self

        def single(self):
            return self

    class SB:
        def table(self, name):
            return Q(name)

    class R:
        def __init__(self, data):
            self.data = data

    async def fake_execute(q):
        return R({"blog_mention_count": 12} if q.table == "businesses" else [{"name": "A", "blog_mention_count": 50}])

    orig = blog.execute
    blog.execute = fake_execute
    try:
        out = asyncio.run(blog._fetch_competitor_blog_mentions("b1", SB()))
    finally:
        blog.execute = orig
    assert ("competitors", "is_active", True) in calls                         # 삭제한(is_active=False) 경쟁사를 거른다
    assert out["my_count"] == 12 and out["avg_count"] == 31.0


# ── A9 ─────────────────────────────────────────────────────────────────────────────────────────────────
def _biz(**over):
    return {"review_count": 0, "avg_rating": None, "receipt_review_count": 0, "naver_place_id": "123", **over}


def test_a9_no_place_id_and_nothing_collected_is_unknown_not_no_reviews():
    from services.review_tip import review_tip_text

    reason, badge = review_tip_text(_biz(naver_place_id=""), {})
    assert badge == "리뷰 수 확인 전" and "아직 리뷰가 없습니다" not in reason and "리뷰 0건" not in badge


def test_a9_zero_reviews_with_a_place_id_is_a_measured_zero_per_the_existing_decision():
    from services.review_tip import review_tip_text

    reason, badge = review_tip_text(_biz(), {})
    assert badge == "리뷰 0건" and "아직 리뷰가 없습니다" in reason


def test_a9_missing_review_quality_is_not_read_as_low_quality():
    from services.review_tip import review_tip_text

    for breakdown in ({}, {"review_quality": None}, {"review_quality": "x"}, None):
        reason, badge = review_tip_text(_biz(review_count=80), breakdown)
        assert "낮은" not in reason and "보통 수준" not in reason, breakdown
        assert badge == "답변 커버리지"


def test_a9_real_quality_still_drives_the_message():
    from services.review_tip import review_tip_text

    low = review_tip_text(_biz(review_count=80), {"review_quality": 30})
    mid = review_tip_text(_biz(review_count=80), {"review_quality": 50})
    high = review_tip_text(_biz(review_count=80), {"review_quality": 80})
    assert "낮은 수준" in low[0] and low[1] == "리뷰 80건"
    assert "보통 수준" in mid[0]
    assert high[1] == "답변 커버리지"


def test_a9_route_uses_the_module_and_selects_the_columns_it_needs():
    src = open(os.path.join(ROOT, "routers", "report.py"), encoding="utf-8").read()
    body = src[src.index('@router.get("/conversion-tips/{biz_id}")'):]
    body = body[:body.index("\n@router.", 10)]
    assert "review_tip_text(biz_row, breakdown)" in body
    assert "avg_rating" in body.split(".select(")[1].split(")")[0] and "receipt_review_count" in body.split(".select(")[1].split(")")[0]
    assert 'breakdown.get("review_quality", 0)' not in body


# ── A7 ─────────────────────────────────────────────────────────────────────────────────────────────────
class _Res:
    def __init__(self, data):
        self.data = data


class _SB:
    def table(self, name):
        return self

    def select(self, *a, **k):
        return self

    def eq(self, *a, **k):
        return self

    def ilike(self, *a, **k):
        return self

    @property
    def not_(self):
        return self

    def is_(self, *a, **k):
        return self


def _patch_competitor_rows(monkeypatch, rows):
    import db.supabase_client as dbc

    async def fake_execute(q):
        return _Res(rows)

    monkeypatch.setattr(dbc, "get_client", lambda: _SB())
    monkeypatch.setattr(dbc, "execute", fake_execute)


def test_a7_unsynced_row_from_another_customer_is_not_a_survey_result(monkeypatch):
    import services.startup_competitor_readiness as r

    row = {"name": "그린카페", "address": "서울 성동구 1", "has_intro": False, "has_recent_post": False, "naver_photo_count": 0, "naver_review_count": 0, "detail_synced_at": None}
    _patch_competitor_rows(monkeypatch, [row])
    assert asyncio.run(r._lookup_existing_competitor("그린카페", "서울 성동구 1")) is r._UNSYNCED


def test_a7_synced_row_is_used_and_zero_reviews_are_unknown(monkeypatch):
    import services.startup_competitor_readiness as r

    row = {"name": "그린카페", "address": "서울 성동구 1", "has_intro": True, "has_recent_post": False, "naver_photo_count": 16, "naver_review_count": 0, "detail_synced_at": "2026-11-30T00:00:00+00:00"}
    _patch_competitor_rows(monkeypatch, [row])
    got = asyncio.run(r._lookup_existing_competitor("그린카페", "서울 성동구 1"))
    assert got["has_intro"] is True and got["has_recent_post"] is False and got["review_count"] is None


def test_a7_unsynced_match_neither_crawls_naver_nor_gets_cached(monkeypatch):
    import services.local_search as ls
    import services.startup_competitor_readiness as r
    from utils import cache as _cache

    async def fake_lookup(name, address):
        return r._UNSYNCED

    async def must_not_run(*a, **k):
        raise AssertionError("수집 전 행 때문에 네이버 실조회가 일어나면 안 된다")

    monkeypatch.setattr(r, "_lookup_existing_competitor", fake_lookup)
    monkeypatch.setattr(ls, "find_naver_place_id", must_not_run)
    got = asyncio.run(r._check_one({"name": "캐시확인카페", "address": "서울 어딘가 9"}, "서울"))
    assert got is None
    assert _cache.get(_cache._make_key("startup_competitor_readiness", ls.dedup_key("캐시확인카페", "서울 어딘가 9"))) is None


def test_a7_crawler_partial_failures_become_unknown_and_are_not_counted_as_missing(monkeypatch):
    import services.competitor_place_crawler as cpc
    import services.local_search as ls
    import services.startup_competitor_readiness as r

    async def no_row(name, address):
        return None

    async def place_id(name, address, region):
        return "999"

    data = {"has_intro": False, "has_recent_post": False, "photo_count": 3, "review_count": 0, "partial_failures": ["info_intro"], "error": None}

    async def fetch(pid, max_age_sec=None):
        return data

    monkeypatch.setattr(r, "_lookup_existing_competitor", no_row)
    monkeypatch.setattr(r, "_check_isolated_quota", lambda: True)
    monkeypatch.setattr(ls, "find_naver_place_id", place_id)
    monkeypatch.setattr(cpc, "fetch_competitor_place_data", fetch)
    item = asyncio.run(r._check_one({"name": "부분실패카페", "address": "서울 부분 1"}, "서울"))
    assert item["has_intro"] is None and item["has_recent_post"] is False and item["review_count"] is None


def test_a7_summary_counts_only_what_was_read(monkeypatch):
    import services.startup_competitor_readiness as r

    items = {
        "a": {"name": "a", "has_intro": False, "has_recent_post": True, "review_count": 10},
        "b": {"name": "b", "has_intro": None, "has_recent_post": False, "review_count": None},
        "c": {"name": "c", "has_intro": True, "has_recent_post": None, "review_count": 5},
    }

    async def fake_check(s, region):
        return items[s["name"]]

    monkeypatch.setattr(r, "_check_one", fake_check)
    out = asyncio.run(r.check_competitors_readiness([{"name": "a"}, {"name": "b"}, {"name": "c"}], "서울"))
    assert out["checked"] == 3
    assert (out["intro_known"], out["no_intro_count"]) == (2, 1)           # 소개글: 읽은 2곳 중 없음 1곳(b 는 분모에서 제외)
    assert (out["post_known"], out["no_recent_post_count"]) == (2, 1)      # 소식: 읽은 2곳 중 없음 1곳(c 는 분모에서 제외)


def test_a7_prompt_and_screen_use_the_known_counts():
    prompt = open(os.path.join(ROOT, "services", "startup_report.py"), encoding="utf-8").read()
    assert "확인된 {intro_known}곳 중 없음 {no_intro}곳" in prompt and "확인되지 않은 곳은 판단에 넣지 말 것" in prompt
    view = open(os.path.join(os.path.dirname(ROOT), "frontend", "app", "(dashboard)", "startup", "StartupReportView.tsx"), encoding="utf-8").read()
    assert "확인된 {report.competitor_readiness.intro_known" in view and '"확인 전"' in view
