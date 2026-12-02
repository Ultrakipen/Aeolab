"""대시보드 맞춤 팁 중 '리뷰 답변' 문구 결정 — 순수 함수 (2026-12-02, A9).

이전 문제 두 가지
- 플레이스 ID 가 없어 리뷰를 수집할 길이 없는 사업장의 DB 기본값 0 을 "아직 리뷰가 없습니다 / 리뷰 0건"이라고 말했다
  (`score_engine._is_review_unmeasured` 는 "플레이스 ID 가 있으면 0 은 실측"으로 두는 기존 결정을 따른다).
- 점수에서 제외된 항목(breakdown 에 review_quality 없음)을 0 으로 읽어 "답변 품질이 낮은 수준"이라고 말했다.
"""
from __future__ import annotations

from typing import Optional

from services.score_engine import _is_review_unmeasured


def _quality(breakdown: Optional[dict]) -> Optional[float]:
    v = (breakdown or {}).get("review_quality")
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def review_tip_text(biz_row: dict, breakdown: Optional[dict]) -> tuple[str, str]:
    """(reason, evidence_badge)"""
    if _is_review_unmeasured(biz_row):
        return (
            "리뷰 수를 아직 확인하지 못했습니다. 받은 리뷰에 목표 키워드를 자연스럽게 넣어 답하면 별도 콘텐츠 없이 신호가 쌓입니다.",
            "리뷰 수 확인 전",
        )
    review_count = int(biz_row.get("review_count") or 0)
    quality = _quality(breakdown)
    if review_count > 0 and quality is not None and quality < 60:
        level = "낮은" if quality < 40 else "보통"
        return (
            f"리뷰 {review_count}건이 쌓여 있는데 답변 품질이 {level} 수준입니다. 답변에 키워드를 자연스럽게 포함하면 AI 신호가 강화됩니다.",
            f"리뷰 {review_count}건",
        )
    if review_count == 0:
        return ("아직 리뷰가 없습니다. 단골에게 리뷰 1건만 요청하고, 받은 리뷰에 즉시 키워드 답변을 다세요.", "리뷰 0건")
    return ("사장님 답변 텍스트도 AI 브리핑이 읽습니다. 답변에 목표 키워드를 포함하면 별도 콘텐츠 없이 신호가 쌓입니다.", "답변 커버리지")
