"""무료 체험 첫 화면 — 직접 잰 값(주변 가게 비교)이 먼저, 재지 않은 길은 한 줄로 (2026-12-06).

익명 방문자는 대부분 소개글·소식·순위를 못 읽어 '재 보지 않았어요' 카드가 늘어서 정보 없는 화면이 된다.
방문자가 늘 얻는 실측(주변 가게 블로그 글 수 비교)을 한 줄 진단 바로 아래로 올리고, 재지 않은 길은 카드가 아닌 한 줄 목록으로 둔다.
"""
import re
from pathlib import Path

FRONT = Path(__file__).resolve().parents[2] / "frontend"
STEP = FRONT / "app" / "(public)" / "trial" / "components" / "TrialResultStep.tsx"
WAYS = FRONT / "components" / "trial" / "TrialWaysCard.tsx"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_compare_verdict_is_above_channel_ways_and_outside_tabs():
    src = _read(STEP)
    body = src[src.index("<TrialVerdictCard"):]
    i_compare = body.index("<CompareVerdictCard")
    i_ways = body.index("<ChannelWaysCard")
    i_tabs = body.index("<ResultTabs")
    assert i_compare < i_ways < i_tabs, "주변 가게 비교는 5개 길 카드보다 위, 탭보다 위에 있어야 한다"
    # 한 곳에서만 쓴다(탭 안에 중복으로 남기지 않는다)
    assert src.count("<CompareVerdictCard") == 1


def test_unmeasured_ways_are_a_compact_list_not_cards():
    ways = _read(WAYS)
    card = re.search(r"export function ChannelWaysCard[\s\S]*?\n}\n", ways)
    assert card
    card = card.group(0)
    assert "measuredWays.map" in card and "laterWays.map" in card
    # 카드 목록(ul)은 직접 잰 길만 그린다 — 전체(considered)를 카드로 그리면 재지 않은 길이 카드로 늘어선다
    assert "considered.map((w) => (\n          <li" not in card
    assert "아직 재지 않은 길" in card


def test_blog_compare_does_not_rank_a_popular_shop_last():
    """유명 가게는 블로그 상위 100건 기준 집계에서 적게 잡힌다 — '6곳 중 6번째' 순위 문구로 저평가해 보이게 하지 않는다(어니언 성수 실제 응답, 2026-12-06)."""
    ways = _read(WAYS)
    assert "번째로 집계됐어요" not in ways
    assert "유명한 가게일수록 실제 글 수보다 적게 잡힐 수 있어요" in ways
    # 앞선 경우의 긍정 문구는 그대로
    assert "주변 ${total}곳 중 가장 많아요" in ways
