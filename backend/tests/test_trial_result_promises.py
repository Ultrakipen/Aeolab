"""체험·가입 안내가 실제 동작보다 많이 약속하지 않는지 (2026-12-01).

실제 동작: 정기 측정은 구독자만(jobs.daily_scan_all), 가입 7일차 간이 재측정은 가게를 등록한 가입자에게 1회이고
알림톡을 보내지 않는다(jobs.new_user_day7_rescan_job). 결과 화면의 '다음 측정일'은 오늘+7일로 만든 값이었다.
"""
import pathlib

import pytest

FE = pathlib.Path(__file__).resolve().parents[2] / "frontend"
FILES = [
    "app/(public)/trial/components/TrialResultStep.tsx",
    "app/(public)/trial/components/TrialInputStep.tsx",
    "app/(public)/trial/components/TrialFindStep.tsx",
    "app/(public)/quick/page.tsx",
    "components/trial/TrialResultExtras.tsx",
]
OVER_PROMISES = [
    "회원가입하고 매주 자동", "무료 회원가입으로 매주 자동", "7일 후 AI가 내 가게를 인식했는지", "7일 뒤 변화 알림",
    "다음 결과 받기", "nextScanDate", "즉시 알림", "7일 후 순위 변화 자동 측정",
]


@pytest.mark.parametrize("rel", FILES)
def test_no_over_promise_about_free_signup_or_next_measurement(rel):
    src = (FE / rel).read_text(encoding="utf-8")
    assert [p for p in OVER_PROMISES if p in src] == []


def test_review_sort_rank_is_stated_before_the_top5_miss():
    # 제목이 '보이고 있습니다'인데 초록 근거가 '5곳에 나오지 않았습니다'로만 나오던 모순(실응답 재생: 후기 많은 순 2위)
    src = (FE / FILES[0]).read_text(encoding="utf-8")
    found = src.index("후기 많은 순(블로그·카페 후기 기준)에서 ${_reviewSortRank}위로 확인됐습니다")
    assert found < src.index("개 검색어 모두에서 내 가게가 네이버 지역검색 상위 5곳에 나오지 않았습니다")


def test_verdict_card_links_to_priority_list():
    result = (FE / FILES[0]).read_text(encoding="utf-8")
    extras = (FE / FILES[4]).read_text(encoding="utf-8")
    assert 'getElementById("trial-priority")' in result and 'id="trial-priority"' in extras
    assert "{nextStep.label}" in extras
