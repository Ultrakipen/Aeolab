"""방문 통계 — 화면(frontend)과 서버의 약속 대조. 프런트를 먼저 배포한 뒤 서버에 올린다."""

import re
from pathlib import Path

from services import visit_store

FRONTEND = Path(__file__).resolve().parent.parent.parent / "frontend"


def read(path):
    return (FRONTEND / path).read_text(encoding="utf-8")


def test_action_allowlist_matches_frontend():
    block = re.search(r"VISIT_ACTIONS[^=]*=\s*\{(.*?)\n\};", read("lib/visit.ts"), re.S).group(1)
    front = {name: (None if key == "null" else key.strip('"'))
             for name, key in re.findall(r"^\s*([a-z_0-9]+):\s*(null|\"[a-z_]+\"),", block, re.M)}
    assert front == {name: key for name, (_, key) in visit_store.ACTIONS.items()}


def test_funnel_events_are_actually_called():
    # 11-28: 체험 시작 계측 함수는 정의만 있고 부르는 곳이 없었다
    calls = {
        "app/(public)/trial/page.tsx": "trackTrialStart(selectedCategory)",
        "app/(public)/trial/components/TrialResultStep.tsx": "trackTrialComplete({",
        "app/(auth)/signup/page.tsx": "trackSignupComplete({",
        "app/payment/success/page.tsx": "trackSubscriptionActive({",
        "lib/analytics.ts": "sendVisitAction(name, params)",
    }
    for path, call in calls.items():
        assert call in read(path), (path, call)
