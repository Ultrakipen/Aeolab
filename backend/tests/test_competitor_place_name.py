"""경쟁사 업체명 읽기 — 화면 안내 글자('이전 페이지' 등)가 업체명으로 저장·검색에 쓰이지 않는다 (2026-12-02).

2026-12-02 실제 네이버 페이지에 수집기를 돌렸더니 업체명이 '이전 페이지'(뒤로가기 버튼 글자)로 읽혔다. 같은 종류의 사고가
2026-07-14에도 있었다('페이지 닫기' → 경쟁사 5곳의 블로그 언급 수가 같은 값으로 오염). 금지어 목록만으로는 반복되므로
이름 선택을 견고하게 하고, 읽은 이름이 등록명과 무관하면 버리는 안전망을 둔다.
"""
import asyncio
import os

os.environ.setdefault("GEMINI_API_KEY", "test-key-not-used")
os.environ.setdefault("OPENAI_API_KEY", "test-key-not-used")

import pytest  # noqa: E402

import services.competitor_place_crawler as cpc  # noqa: E402

# 본문 첫 줄들의 실제 구조들
TODAY = "이전 페이지\n하라식당 본점\n저장\n페이지 닫기\n플레이스 플러스\n하라식당 본점\n일식당\n별점 4.88"          # 2026-12-02 실제 화면
OLD = "히든태\n페이지 닫기\n플레이스 플러스\n히든태\n카페"                                              # 07-14 이후 구조(업체명이 첫 줄)
SKIPLINK = "페이지 닫기\n창원음악창작소 플레이스튜디오\n저장\n홈"                                         # 07-14 이전 구조(업체명이 둘째 줄)
EXTRA = "이전 페이지\n저장\n공유\n페이지 닫기\n그린비스냅\n홈"                                          # 안내 줄이 더 늘어난 경우


@pytest.mark.parametrize("body,expected", [
    (TODAY, "하라식당 본점"),
    (OLD, "히든태"),
    (SKIPLINK, "창원음악창작소 플레이스튜디오"),
    (EXTRA, "그린비스냅"),
    ("", ""),
    ("이전 페이지\n저장\n공유\n페이지 닫기\n홈\n뒤로", ""),          # 안내 글자뿐이면 비운다(이름을 지어내지 않는다)
])
def test_pick_place_name_skips_ui_labels(body, expected):
    assert cpc.pick_place_name(body) == expected


def test_labels_are_not_picked_even_when_first():
    for label in ("이전 페이지", "페이지 닫기", "저장", "공유", "뒤로가기", "홈"):
        assert cpc.pick_place_name(label + "\n가게이름") == "가게이름", label


@pytest.mark.parametrize("parsed,registered,ok", [
    ("글래드스냅", "글래드스냅", True),
    ("아이리스넵", "아이리스넵스튜디오", True),                    # 등록명이 더 긴 경우
    ("창원음악창작소 플레이스튜디오", "창원음악창작소 플레이스튜디", True),
    ("홍 스튜디오", "홍스튜디오", True),                            # 공백 차이
    ("이전 페이지", "글래드스냅", False),                           # 화면 글자
    ("다른가게", "글래드스냅", False),
    ("", "글래드스냅", False),
    ("글래드스냅", "", True),                                       # 등록명이 없으면 판단할 수 없어 통과
])
def test_plausible_place_name(parsed, registered, ok):
    assert cpc.plausible_place_name(parsed, registered) is ok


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


def _sync(monkeypatch, parsed_name, registered):
    import db.supabase_client as dbc

    searched = []

    async def fake_fetch(pid, max_age_sec=None):
        return {"place_name": parsed_name, "review_count": 10, "avg_rating": 4.0, "has_faq": False, "has_recent_post": True,
                "has_menu": False, "has_intro": True, "photo_count": 3, "partial_failures": [], "error": None}

    async def fake_execute(q):
        return _Res({"business_id": "b", "region": "창원", "category": "photo"})

    async def fake_blog(name, region):
        searched.append(name)
        return 7

    async def fake_seo(url):
        return {}

    monkeypatch.setattr(cpc, "fetch_competitor_place_data", fake_fetch)
    monkeypatch.setattr(cpc, "fetch_competitor_blog_mentions", fake_blog)
    monkeypatch.setattr(cpc, "fetch_competitor_website_seo", fake_seo)
    monkeypatch.setattr(dbc, "execute", fake_execute)
    sb = _SB()
    asyncio.run(cpc.sync_competitor_place("c1", "123", sb, registered_name=registered))
    return searched, [u for u in sb.updates if isinstance(u, dict)][-1]


def test_unrelated_name_is_neither_saved_nor_used_for_the_blog_search(monkeypatch):
    searched, payload = _sync(monkeypatch, "이전 페이지", "글래드스냅")
    assert searched == ["글래드스냅"]                              # 블로그 검색은 등록명으로
    assert "naver_place_name" not in payload                      # 엉뚱한 이름을 DB에 쓰지 않는다
    assert payload["blog_mention_count"] == 7


def test_related_name_is_saved_and_used(monkeypatch):
    searched, payload = _sync(monkeypatch, "아이리스넵", "아이리스넵스튜디오")
    assert searched == ["아이리스넵"] and payload["naver_place_name"] == "아이리스넵"


def test_registered_name_is_the_fallback_when_nothing_was_read(monkeypatch):
    searched, payload = _sync(monkeypatch, "", "글래드스냅")
    assert searched == ["글래드스냅"] and "naver_place_name" not in payload
