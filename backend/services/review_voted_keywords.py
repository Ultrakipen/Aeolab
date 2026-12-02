"""네이버 플레이스 리뷰 탭의 "이런 점이 좋았어요" — 방문자가 고른 장점 키워드와 선택 인원 (2026-12-02).

경쟁사 수집이 이미 여는 `/review/visitor` 페이지 본문(`inner_text`)에서 읽는다(신규 접속 없음).
실제 화면 문구(식당·마사지·음악·사진 스튜디오에서 확인): 섹션 제목 `이런 점이 좋았어요`, 참여 줄 `5,439회4,407명 참여`,
항목 `"음식이 맛있어요" 이 키워드를 선택한 인원 5260`(항목 사이는 줄바꿈).

원칙: 읽지 못했으면 None(확인 전)이다 — 빈 목록이나 0으로 저장해 "방문자가 고른 장점이 없다"로 읽히게 하지 않는다.
"""
from __future__ import annotations

import re

_SECTION = "이런 점이 좋았어요"
_ITEM = re.compile(r"[\"“”']([^\"“”'\n]{1,40})[\"“”']\s*이 키워드를 선택한 인원\s*([\d,]+)")
_PARTICIPANTS = re.compile(r"([\d,]+)\s*회\s*([\d,]+)\s*명\s*참여")
_WINDOW = 3000          # 섹션 제목 뒤에서 읽는 최대 글자 수(다른 영역의 같은 문구를 끌어오지 않도록)
MAX_ITEMS = 10
SMALL_SAMPLE = 50       # 참여 인원이 이보다 적으면 화면에서 '참고용'으로 표시(제안값 — 실사용 데이터로 조정)


def _to_int(s: str) -> int | None:
    try:
        return int(s.replace(",", ""))
    except ValueError:
        return None


def parse_voted_keywords(text: str | None) -> dict | None:
    """{"items": [{"keyword": str, "count": int}, ...], "votes": int|None, "participants": int|None} 또는 None."""
    if not isinstance(text, str) or _SECTION not in text:
        return None
    body = text[text.index(_SECTION):][:_WINDOW]
    # 다음 큰 구역(리뷰 목록)으로 넘어가면 거기서 끊는다 — "더보기"가 항목 목록의 끝이다
    cut = body.find("더보기")
    if cut > 0:
        body = body[:cut]
    items: list[dict] = []
    seen: set[str] = set()
    for m in _ITEM.finditer(body):
        kw = " ".join(m.group(1).split())
        n = _to_int(m.group(2))
        if not kw or n is None or n <= 0 or kw in seen:
            continue
        seen.add(kw)
        items.append({"keyword": kw, "count": n})
        if len(items) >= MAX_ITEMS:
            break
    if not items:
        return None
    pm = _PARTICIPANTS.search(body)
    votes = _to_int(pm.group(1)) if pm else None
    participants = _to_int(pm.group(2)) if pm else None
    return {"items": items, "votes": votes, "participants": participants}
