"""스마트플레이스 점검의 '측정된 값'을 사업장에 따로 저장한다 (businesses.smart_place_measured, 2026-12-03).

왜 따로 두는가: businesses.has_intro / has_recent_post 는 사용자가 직접 체크한 값과 측정값이 섞여 있고 기본값이 False 라서
"측정으로 없음이 확인됨"과 "아직 모름"을 구분할 수 없다. 이 컬럼은 **측정에 성공한 항목만** 값과 측정 시각을 함께 담는다.
  예) {"measured_at": "2026-12-03T00:10:00+00:00", "has_intro": true, "has_recent_post": false}
측정하지 못한 항목은 키 자체를 넣지 않는다(= 모름). 모두 못 읽었으면 저장하지 않는다(이전 측정값을 지우지 않는다).
화면(frontend pageHelpers.buildSmartPlaceStatus)이 측정 시각이 오래되지 않았을 때만 이 값을 측정값으로 인정한다.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

_logger = logging.getLogger(__name__)

# 측정값 항목 → 점검 결과의 '실제로 읽었는가' 키 (naver_place_stats.check_smart_place_completeness 가 항상 채운다)
_ITEMS = {"has_intro": "intro_measured", "has_recent_post": "recent_post_measured"}


def build_smart_place_measured(raw: Optional[dict], now: Optional[datetime] = None) -> Optional[dict]:
    """점검 결과(raw)에서 측정에 성공한 항목만 모은다. 하나도 없으면 None.

    표시 플래그가 True 인 것만 인정한다 — 키가 없거나 None/False 면 읽지 못한 것으로 본다(없음으로 단정하지 않는다).
    """
    if not isinstance(raw, dict) or raw.get("error"):
        return None
    out: dict = {}
    for value_key, measured_key in _ITEMS.items():
        if raw.get(measured_key) is True:
            out[value_key] = bool(raw.get(value_key))
    if not out:
        return None
    stamp = (now or datetime.now(timezone.utc)).isoformat()
    return {"measured_at": stamp, **out}


async def save_smart_place_measured(supabase, execute, biz_id: str, raw: Optional[dict]) -> bool:
    """측정값을 businesses.smart_place_measured 에 저장. 저장했으면 True.

    새 컬럼이 없거나 DB 오류여도 호출한 점검·스캔을 깨뜨리지 않는다(경고 로그만) — 기존 has_* 동기화와 분리된 별도 갱신이다.
    """
    payload = build_smart_place_measured(raw)
    if not payload or not biz_id:
        return False
    try:
        await execute(supabase.table("businesses").update({"smart_place_measured": payload}).eq("id", biz_id))
        return True
    except Exception as e:  # noqa: BLE001 - 보조 저장이라 실패해도 본 작업은 계속
        _logger.warning("smart_place_measured 저장 실패 [%s]: %s", biz_id, e)
        return False
