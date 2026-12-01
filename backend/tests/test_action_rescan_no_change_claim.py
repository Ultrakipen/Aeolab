"""7일 재확인 문구는 전·후 조건이 다르므로 변화를 말하지 않는다 (2026-12-02)."""
from pathlib import Path

import pytest

from services.action_rescan_summary import rescan_summary

CHANGE_WORDS = ("시작", "유지", "늘었", "줄었", "개선", "상승", "하락", "사라", "아직", "기다려")


@pytest.mark.parametrize("count", [0, 1, 7, 10])
def test_summary_states_only_this_sample(count):
    text = rescan_summary("창원 상남동 국밥", 10, count)
    assert "10회" in text and "변화로 비교하지 않습니다" in text and "'창원 상남동 국밥 추천'" in text
    assert (f"{count}회 나왔습니다" in text) is (count > 0)
    assert ("나타나지 않았습니다" in text) is (count == 0)
    assert not any(w in text for w in CHANGE_WORDS), text


def test_job_and_card_use_neutral_wording():
    root = Path(__file__).resolve().parents[1]
    jobs = (root / "scheduler" / "jobs.py").read_text(encoding="utf-8")
    body = jobs[jobs.index("async def check_action_rescans"):]
    body = body[:body.index("\nasync def ", 10)] if "\nasync def " in body[10:] else body
    assert "rescan_summary(query," in body
    assert "노출되기 시작" not in body and "유지되고 있습니다" not in body and "before_mentioned" not in body
