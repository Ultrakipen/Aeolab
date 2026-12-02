"""방문자가 고른 장점 키워드("이런 점이 좋았어요") 파싱·저장 (2026-12-02).

픽스처는 2026-12-02 실제 네이버 리뷰 탭 본문에서 읽은 문구를 그대로 쓴다(식당·마사지·음악 스튜디오).
실제 화면은 항목 사이가 줄바꿈이고, 공백으로 이어 붙여 읽은 경우도 같이 확인한다.
"""
import asyncio
import os

os.environ.setdefault("GEMINI_API_KEY", "test-key-not-used")
os.environ.setdefault("OPENAI_API_KEY", "test-key-not-used")

import pytest  # noqa: E402

from services.review_voted_keywords import SMALL_SAMPLE, parse_voted_keywords  # noqa: E402

RESTAURANT = (
    "이전 페이지\n하라식당 본점\n저장\n홈\n소식\n메뉴\n리뷰\n사진\n정보\n방문자 리뷰\n블로그 리뷰\n"
    "이런 점이 좋았어요\n안내\n5,439회4,407명 참여\n"
    "\"음식이 맛있어요\"\n이 키워드를 선택한 인원\n5260\n"
)
# 실제 본문은 "…" 와 "이 키워드를 선택한 인원" 사이가 줄바꿈일 수도, 공백일 수도 있어 둘 다 읽는다
RESTAURANT_INLINE = (
    "방문자 리뷰 블로그 리뷰 이런 점이 좋았어요 안내 5,439회4,407명 참여 "
    "\"음식이 맛있어요\" 이 키워드를 선택한 인원 5260 \"재료가 신선해요\" 이 키워드를 선택한 인원 3573 "
    "\"양이 많아요\" 이 키워드를 선택한 인원 2048 \"친절해요\" 이 키워드를 선택한 인원 1573 "
    "\"특별한 메뉴가 있어요\" 이 키워드를 선택한 인원 1091 더보기 4.881,650개 평점(1,500명 참여) 안내 사진·영상 리뷰"
)
MASSAGE = (
    "이런 점이 좋았어요 안내 594회556명 참여 \"친절해요\" 이 키워드를 선택한 인원 446 \"맞춤 케어를 잘해줘요\" 이 키워드를 선택한 인원 384 "
    "\"시술이 꼼꼼해요\" 이 키워드를 선택한 인원 322 \"마사지가 시원해요\" 이 키워드를 선택한 인원 309 "
    "\"분위기가 편안해요\" 이 키워드를 선택한 인원 302 더보기"
)
STUDIO = (
    "이런 점이 좋았어요 안내 55회47명 참여 \"시설이 깔끔해요\" 이 키워드를 선택한 인원 39 \"연습공간이 잘 되어있어요\" 이 키워드를 선택한 인원 36 "
    "\"선생님이 열정적이에요\" 이 키워드를 선택한 인원 28 \"맞춤 지도를 잘해줘요\" 이 키워드를 선택한 인원 25 "
    "\"가격이 합리적이에요\" 이 키워드를 선택한 인원 21 더보기"
)


def test_restaurant_real_text_with_commas_and_participation():
    got = parse_voted_keywords(RESTAURANT_INLINE)
    assert [(i["keyword"], i["count"]) for i in got["items"]] == [
        ("음식이 맛있어요", 5260), ("재료가 신선해요", 3573), ("양이 많아요", 2048), ("친절해요", 1573), ("특별한 메뉴가 있어요", 1091)]
    assert got["votes"] == 5439 and got["participants"] == 4407


def test_newline_separated_text_is_read_too():
    got = parse_voted_keywords(RESTAURANT)
    assert got["items"] == [{"keyword": "음식이 맛있어요", "count": 5260}]
    assert got["participants"] == 4407


def test_other_industries_real_text():
    m = parse_voted_keywords(MASSAGE)
    assert m["items"][0] == {"keyword": "친절해요", "count": 446} and len(m["items"]) == 5 and m["participants"] == 556
    s = parse_voted_keywords(STUDIO)
    assert s["items"][-1] == {"keyword": "가격이 합리적이에요", "count": 21} and s["participants"] == 47 and s["participants"] < SMALL_SAMPLE


def test_unread_is_none_not_empty():
    assert parse_voted_keywords(None) is None
    assert parse_voted_keywords("") is None
    assert parse_voted_keywords("리뷰 100 사진 20") is None                          # 섹션이 없다
    assert parse_voted_keywords("이런 점이 좋았어요 안내 3회2명 참여") is None            # 섹션은 있는데 항목을 못 읽었다
    assert parse_voted_keywords("이런 점이 좋았어요 \"친절해요\" 이 키워드를 선택한 인원 0") is None   # 0 은 값으로 치지 않는다


def test_stops_at_more_and_does_not_pull_review_text():
    text = MASSAGE + ' 리뷰 본문: "친절해요" 이 키워드를 선택한 인원 99999 "가짜 항목" 이 키워드를 선택한 인원 5'
    got = parse_voted_keywords(text)
    assert [i["keyword"] for i in got["items"]] == ["친절해요", "맞춤 케어를 잘해줘요", "시술이 꼼꼼해요", "마사지가 시원해요", "분위기가 편안해요"]
    assert got["items"][0]["count"] == 446


def test_duplicates_are_dropped_and_the_first_count_wins():
    got = parse_voted_keywords("이런 점이 좋았어요 \"친절해요\" 이 키워드를 선택한 인원 100 \"청결해요\" 이 키워드를 선택한 인원 50 \"친절해요\" 이 키워드를 선택한 인원 1 더보기")
    assert got["items"] == [{"keyword": "친절해요", "count": 100}, {"keyword": "청결해요", "count": 50}]


def test_at_most_ten_items():
    items = " ".join(f"\"항목{i}\" 이 키워드를 선택한 인원 {100 - i}" for i in range(15))
    got = parse_voted_keywords("이런 점이 좋았어요 " + items)
    assert len(got["items"]) == 10 and got["items"][0]["count"] == 100


def test_participation_missing_keeps_items_with_unknown_totals():
    got = parse_voted_keywords("이런 점이 좋았어요 \"친절해요\" 이 키워드를 선택한 인원 12 더보기")
    assert got["items"] == [{"keyword": "친절해요", "count": 12}] and got["votes"] is None and got["participants"] is None


# ── 수집기 연결 ─────────────────────────────────────────────────────────────────────────────────────
def test_crawler_reads_it_from_the_review_tab_it_already_opens():
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "services", "competitor_place_crawler.py"), encoding="utf-8").read()
    assert src.count("/review/visitor") == 1                                   # 새 페이지를 열지 않는다
    assert "parse_voted_keywords(review_body)" in src
    assert '"review_voted_keywords": review_voted_keywords' in src


class _Res:
    def __init__(self, data=None):
        self.data = data


class _Q:
    def __init__(self, sink):
        self.sink = sink

    def select(self, *a, **k):
        return self

    def eq(self, *a, **k):
        return self

    def maybe_single(self):
        return self

    def update(self, payload):
        self.sink.append(payload)
        return self


class _SB:
    def __init__(self):
        self.updates = []

    def table(self, name):
        return _Q(self.updates)


def _sync(monkeypatch, fetched):
    import db.supabase_client as dbc
    import services.competitor_place_crawler as cpc

    async def fake_fetch(pid, max_age_sec=None):
        return fetched

    async def fake_execute(q):
        return _Res({"business_id": "b", "region": "창원", "category": "restaurant"})

    async def fake_blog(name, region):
        return 3

    async def fake_seo(url):
        return {}

    monkeypatch.setattr(cpc, "fetch_competitor_place_data", fake_fetch)
    monkeypatch.setattr(cpc, "fetch_competitor_blog_mentions", fake_blog)
    monkeypatch.setattr(cpc, "fetch_competitor_website_seo", fake_seo)
    monkeypatch.setattr(dbc, "execute", fake_execute)
    sb = _SB()
    asyncio.run(cpc.sync_competitor_place("c1", "123", sb, registered_name="가게"))
    return [u for u in sb.updates if isinstance(u, dict)]


BASE = {"place_name": "가게", "review_count": 10, "avg_rating": 4.5, "has_faq": False, "has_recent_post": True, "has_menu": True,
        "has_intro": True, "photo_count": 3, "partial_failures": [], "error": None}


def test_sync_stores_voted_keywords_with_measurement_time(monkeypatch):
    voted = parse_voted_keywords(MASSAGE)
    updates = _sync(monkeypatch, {**BASE, "review_voted_keywords": voted})
    saved = updates[-1]["review_voted_keywords"]
    assert saved["items"][0] == {"keyword": "친절해요", "count": 446} and saved["participants"] == 556 and saved["measured_at"]


@pytest.mark.parametrize("fetched_extra", [{"review_voted_keywords": None}, {}, {"review_voted_keywords": {"items": []}}])
def test_sync_never_overwrites_with_unread(monkeypatch, fetched_extra):
    # 못 읽었다고 이전에 읽어 둔 값을 지우거나 빈 값으로 덮지 않는다 — payload 에 키 자체가 없어야 한다
    updates = _sync(monkeypatch, {**BASE, **fetched_extra})
    assert "review_voted_keywords" not in updates[-1]
