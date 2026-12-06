"""체험 결과 화면의 버튼 선택 계측 3종 + '도움이 됐나요' 질문 (2026-12-06).

- 서버에 남기는 값은 정해진 항목뿐(방침 2항 '버튼·탭 선택'). 사장님이 입력한 답(소개글·소식·리뷰 수)은 허용 목록에 넣지 않는다.
- 도움 여부는 good/ok/no 세 가지 선택만, 자유 입력 없음.
"""
from pathlib import Path

from services import visit_store

FRONT = Path(__file__).resolve().parents[2] / "frontend"
STEP = FRONT / "app" / "(public)" / "trial" / "components" / "TrialResultStep.tsx"
CARD = FRONT / "components" / "trial" / "TrialHelpfulCard.tsx"
VISIT_TS = FRONT / "lib" / "visit.ts"


def test_new_button_actions_are_allowed_with_one_detail_key():
    assert visit_store.ACTIONS["trial_priority_more_click"][1] is None
    assert visit_store.ACTIONS["trial_direct_check"][1] == "channel"
    assert visit_store.ACTIONS["trial_helpful"][1] == "answer"


def test_user_typed_answers_are_never_stored():
    # 사장님이 누른/입력한 답은 방침상 제외 — 허용 목록에 있으면 안 된다
    for name in ("trial_diag_fix_answer", "trial_review_input"):
        assert name not in visit_store.ACTIONS, name
        assert name not in VISIT_TS.read_text(encoding="utf-8"), name


def test_helpful_choices_are_a_fixed_three_and_valid_details():
    for v in ("good", "ok", "no"):
        assert visit_store.clean_detail(v) == v
    src = CARD.read_text(encoding="utf-8")
    for v in ('"good"', '"ok"', '"no"'):
        assert v in src
    # 자유 입력(textarea/input) 없음
    assert "<textarea" not in src and "<input" not in src


def test_result_screen_sends_helpful_with_only_the_choice():
    src = STEP.read_text(encoding="utf-8")
    assert "<TrialHelpfulCard" in src
    assert 'trackEvent("trial_helpful"' in src


# ── 수집 API 끝까지(임시 DB — 운영 통계를 건드리지 않는다) ─────────────────────
from tests.test_visit_stats import client, send, tmp_db  # noqa: E402,F401  (tmp_db: 격리 fixture)
from tests.test_visit_stats_extras import table  # noqa: E402


def test_helpful_and_click_actions_are_stored_with_only_the_choice():
    c = client()
    send(c, kind="action", name="trial_helpful", detail="good", path="/trial")
    send(c, kind="action", name="trial_helpful", detail="우리 가게는 별로", path="/trial")   # 자유 입력 형태 → 값만 버린다
    send(c, kind="action", name="trial_direct_check", detail="chatgpt", path="/trial")
    send(c, kind="action", name="trial_priority_more_click", detail="어니언 성수", path="/trial")  # 값을 받지 않는 행동
    got = {(r["name"], r["detail"]) for r in table("visit_actions")}
    assert ("trial_helpful", "good") in got
    assert ("trial_helpful", None) in got
    assert ("trial_direct_check", "chatgpt") in got
    assert ("trial_priority_more_click", None) in got
    assert not any(d and "어니언" in d for _, d in got)
