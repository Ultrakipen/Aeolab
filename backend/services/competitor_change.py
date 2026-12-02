"""경쟁사 변화 감지(주 1회) 판단 — 순수 함수 (2026-12-02).

이전 문제: 이전 값이 없으면 0·False 로 보고 비교해, 경쟁사를 **처음 수집하면** "리뷰 120개 증가·메뉴 신규 등록"이 앱 알림으로 나갔다.
또 한 번도 수집하지 않은 경쟁사에도 DB 기본값(0·False)을 이전 값으로 기록해 두어, 나중에 수집되면 같은 오알림이 났다.

규칙
- 수집된 경쟁사(detail_synced_at 있음)만 비교한다. 수집 전이면 비교하지 않고, 이전 값도 기록하지 않는다(None 으로 초기화).
- 이전 값이 None 이면 비교하지 않는다(첫 기록).
- 리뷰 수 0 은 수집 실패와 구분할 수 없어 확인 전이다(place_compare 와 같은 규칙).
- 사진 수는 알리지 않는다: 크롤러가 사진 탭에서 읽은 이미지 개수라 등록된 사진 수가 아니다(place_compare 에서 사진 행을 뺀 이유와 같다).
"""
from __future__ import annotations

from typing import Any, Optional

REVIEW_DIFF_MIN = 5   # 기존 기준 유지


def _positive(value: Any) -> Optional[int]:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def detect_changes(comp: dict) -> tuple[list[str], dict]:
    """(변화 문구 목록, competitors 행에 저장할 prev_* 갱신값)"""
    synced = bool(comp.get("detail_synced_at"))
    if not synced:
        # 아직 수집하지 않았다 — 기본값을 "이전 값"으로 남기지 않는다
        return [], {"prev_has_faq": None, "prev_has_menu": None, "prev_has_recent_post": None, "prev_review_count": None}

    changes: list[str] = []
    for key, prev_key, label in (("has_faq", "prev_has_faq", "FAQ"), ("has_menu", "prev_has_menu", "메뉴"), ("has_recent_post", "prev_has_recent_post", "소식")):
        cur, prev = comp.get(key), comp.get(prev_key)
        if cur is not None and prev is not None and bool(cur) != bool(prev):
            changes.append(f"{label} {'신규 등록' if cur else '삭제'}")

    cur_reviews = _positive(comp.get("naver_review_count"))
    prev_reviews = _positive(comp.get("prev_review_count"))
    if cur_reviews is not None and prev_reviews is not None:
        diff = cur_reviews - prev_reviews
        if abs(diff) >= REVIEW_DIFF_MIN:
            changes.append(f"리뷰 {abs(diff)}개 {'증가' if diff > 0 else '감소'}")

    update = {
        "prev_has_faq": comp.get("has_faq"),
        "prev_has_menu": comp.get("has_menu"),
        "prev_has_recent_post": comp.get("has_recent_post"),
        "prev_review_count": cur_reviews,
    }
    return changes, update
