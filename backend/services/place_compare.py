"""스마트플레이스 경쟁사 비교표 계산 (순수 함수 — 외부 호출·DB 접근 없음).

원칙(2026-12-02): **확인하지 못한 값은 None("확인 전")** 이다. 0·False 로 바꾸지 않고, 평균·"개선 필요"·앞선 항목 판정에서 뺀다.
이전에는 아직 수집하지 않은 경쟁사가 DB 기본값(0·False) 그대로 "리뷰 0·사진 0·전부 ✗"로 보이고 그 0이 평균까지 끌어내렸다.

0 의 처리: 리뷰 수·사진 수·블로그 글 수는 수집 실패와 실제 0 을 저장값으로 구분할 수 없어(크롤러가 못 읽어도 0) 0 은 "확인 전"이다.
(예외: 내 가게 리뷰 수는 review_stats_source == "measured" 면 0 도 측정값.)
한계: 크롤러의 일부 탭 실패가 has_* False 로 저장되는 경우는 저장값만으로 구분할 수 없다.

2026-12-02 추가 규칙:
- 내 가게 점검 결과의 `*_measured`(실제 측정 여부) 플래그가 False 면 그 항목의 False 는 "없음"이 아니라 확인 전이다(`sp_flag`).
- 점검한 지 MAX_SP_AGE_DAYS(제안값 30일)가 넘었거나 점검 시각을 알 수 없으면 점검 결과 전체를 확인 전으로 본다.
  기준 시각은 businesses.smart_place_auto_checked_at 이다 — 저장된 결과의 스캔 시각은 이전 점검 결과를 복사해 둔 것일 수 있어 쓰지 않는다.
  (사장님이 직접 체크해 둔 값 True 는 시각과 무관하게 인정한다.)
- "사진 수" 행은 뺐다: 내 가게는 읽을 수 없어 항상 확인 전이고, 경쟁사는 사진 탭에서 읽힌 이미지 개수(보통 2~16)라 등록된 사진 수가 아니다.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

MAX_SP_AGE_DAYS = 30   # 제안값 — 경쟁사 갱신 주기(2주)보다 길게 잡았다. 바꾸면 화면 안내 문구는 이 값을 응답으로 받아 쓴다.

# 저장된 점검 결과에서 "실제로 읽었는가"를 나타내는 플래그(있을 때만). False 면 값은 측정값이 아니다.
MEASURED_KEY = {"has_recent_post": "recent_post_measured", "has_intro": "intro_measured", "has_menu": "menu_measured"}

FIELDS: list[dict] = [
    {"key": "review_count",       "label": "리뷰 수",       "type": "number", "action": "리뷰를 더 받기 위해 '가이드 → 리뷰 유도 문구'에서 고객용 안내 카드를 인쇄해 카운터에 붙여두세요"},
    {"key": "avg_rating",         "label": "평균 평점",     "type": "rating", "action": "낮은 평점 리뷰에 키워드 담은 답변을 달면 개선됩니다"},
    {"key": "has_faq",            "label": "소개글 Q&A",    "type": "bool",   "action": "소개글 하단에 고객 자주 묻는 질문과 답변 3개를 추가하세요"},
    {"key": "has_intro",          "label": "소개글 등록",   "type": "bool",   "action": "기본정보 탭에 키워드 포함 소개글을 작성하세요"},
    {"key": "has_recent_post",    "label": "최근 소식",     "type": "bool",   "action": "소식 탭에 주 1회 이상 게시물을 올리세요"},
    {"key": "has_menu",           "label": "메뉴/상품 등록", "type": "bool",  "action": "메뉴 탭에 대표 상품을 최소 3개 이상 등록하세요"},
    {"key": "blog_mention_count", "label": "블로그 언급 수", "type": "number", "action": "네이버 블로그에 내 가게를 소개하는 글을 늘려 언급 수를 높이세요"},
]


def _parse_ts(value: Any) -> Optional[datetime]:
    if not value:
        return None
    try:
        d = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def sp_flag(sp: Optional[dict], key: str) -> Optional[bool]:
    """점검 결과의 항목 하나 — 읽지 못했거나(측정 플래그 False·값 None) 항목이 없으면 None(확인 전)."""
    if not sp or sp.get(key) is None:
        return None
    mk = MEASURED_KEY.get(key)
    if mk and sp.get(mk) is False:
        return None
    if key == "has_recent_post" and sp.get("recent_post_state") == "unmeasured":
        return None
    return bool(sp[key])


def usable_sp(sp: Optional[dict], checked_at: Any = None, now: Optional[datetime] = None) -> tuple[dict, str]:
    """(사용할 점검 결과, 상태). 상태: fresh | stale | unknown_age | error | none"""
    if not sp:
        return {}, "none"
    if sp.get("error"):
        return {}, "error"           # 점검 실패 결과의 False 는 측정값이 아니다
    when = _parse_ts(checked_at)
    if when is None:
        return {}, "unknown_age"     # 언제 점검했는지 모르면 최신이라고 말할 수 없다
    now = now or datetime.now(timezone.utc)
    if now - when > timedelta(days=MAX_SP_AGE_DAYS):
        return {}, "stale"
    return sp, "fresh"


def my_check_info(sp: Optional[dict], checked_at: Any = None, now: Optional[datetime] = None) -> dict:
    """화면 안내용: 내 가게 점검 결과를 쓸 수 있는지, 언제 점검했는지."""
    _, state = usable_sp(sp, checked_at, now)
    when = _parse_ts(checked_at)
    now = now or datetime.now(timezone.utc)
    return {
        "state": state,
        "checked_at": when.isoformat() if when else None,
        "age_days": (now - when).days if when else None,
        "max_age_days": MAX_SP_AGE_DAYS,
    }


def _positive_int(value: Any) -> Optional[int]:
    """0·None·읽을 수 없는 값은 확인 전."""
    try:
        n = int(value)
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def _positive_float(value: Any) -> Optional[float]:
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def build_my_values(biz: dict, sp_auto: Optional[dict], sp_checked_at: Any = None, now: Optional[datetime] = None) -> dict:
    """내 가게 값. sp_auto = 최신 스캔의 smart_place_completeness_result(자동 점검 결과),
    sp_checked_at = businesses.smart_place_auto_checked_at(실제 점검 시각)."""
    sp, _state = usable_sp(sp_auto, sp_checked_at, now)

    review = _positive_int(biz.get("review_count"))
    if review is None and biz.get("review_stats_source") == "measured" and biz.get("review_count") == 0:
        review = 0

    def _flag(key: str) -> Optional[bool]:
        # 자동 점검 또는 사장님 체크 중 하나라도 True 면 True. False 는 자동 점검이 실제로 읽은 경우만
        # (businesses 의 False 는 "체크 안 함" 기본값이라 "없음"이 아니다).
        seen = sp_flag(sp, key)
        if seen or biz.get(key):
            return True
        return seen   # False(읽고 없음) 또는 None(확인 전)

    return {
        "review_count": review,
        "avg_rating": _positive_float(biz.get("avg_rating")) if review else None,
        "has_faq": _flag("has_faq"),
        "has_intro": _flag("has_intro"),
        "has_recent_post": _flag("has_recent_post"),
        "has_menu": sp_flag(sp, "has_menu"),
        "blog_mention_count": _positive_int(biz.get("blog_mention_count")),
    }


def build_competitor_values(row: dict) -> dict:
    """경쟁사 값. detail_synced_at 이 없으면 플레이스 항목은 전부 DB 기본값이므로 확인 전."""
    synced = bool(row.get("detail_synced_at"))

    def _flag(key: str) -> Optional[bool]:
        if not synced or row.get(key) is None:
            return None
        return bool(row.get(key))

    return {
        "review_count": _positive_int(row.get("naver_review_count")),
        "avg_rating": _positive_float(row.get("naver_avg_rating")),
        "has_faq": _flag("has_faq"),
        "has_intro": _flag("has_intro"),
        "has_recent_post": _flag("has_recent_post"),
        "has_menu": _flag("has_menu"),
        # 블로그 글 수는 플레이스 동기화와 별개 경로로도 채워지므로 양수면 확인된 값
        "blog_mention_count": _positive_int(row.get("blog_mention_count")),
    }


def compare(my: dict, competitors: list[dict]) -> dict:
    """competitors: [{id, name, synced_at, data(build_competitor_values 결과)}] → {rows, gaps, strengths}"""
    rows: list[dict] = []
    gaps: list[dict] = []
    strengths: list[dict] = []

    for field in FIELDS:
        key, kind = field["key"], field["type"]
        mine = my.get(key)
        entries = [
            {"id": c.get("id", ""), "name": c.get("name", ""), "value": c["data"].get(key), "synced": bool(c.get("synced_at"))}
            for c in competitors
        ]
        measured = [e["value"] for e in entries if e["value"] is not None]

        # 업종에 따라 없는 항목: 아무도 True 가 아니고, 실제로 False 로 확인된 곳이 있을 때만 뺀다(전부 확인 전이면 남긴다)
        if kind == "bool" and not mine and not any(measured) and any(v is False for v in measured):
            continue

        needs_action = False
        ahead = False
        if mine is not None and measured:
            if kind == "bool":
                needs_action = mine is False and any(measured)
                ahead = mine is True and any(v is False for v in measured)
            else:
                # "개선 필요"·"앞섬" 모두 확인된 경쟁사 평균 기준(2026-09-02 평균 기준 유지)
                average = sum(float(v) for v in measured) / len(measured)
                needs_action = float(mine) < average
                ahead = float(mine) > average

        hint = field["action"] if needs_action else None
        if kind == "rating" and mine is None and not measured:
            hint = "경쟁사 카드에서 '네이버 데이터 동기화' 버튼을 눌러 평점 데이터를 가져오세요."
        rows.append({
            "field": key, "label": field["label"], "type": kind, "mine": mine,
            "competitors": entries, "needs_action": needs_action, "action_hint": hint,
        })
        if needs_action:
            gaps.append({"field": key, "label": field["label"], "needs_action": True, "hint": field["action"]})
        if ahead:
            strengths.append({"field": key, "label": field["label"], "type": kind, "compared": len(measured), "total": len(entries)})

    return {"rows": rows, "gaps": gaps, "strengths": strengths}
