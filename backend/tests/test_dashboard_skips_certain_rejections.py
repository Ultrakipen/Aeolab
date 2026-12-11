"""대시보드 첫 로드에서 결과가 뻔한 요청을 보내지 않는다(2026-12-11).

무료 계정의 naver-seo-strength는 항상 403 PLAN_REQUIRED, 측정 전 계정의 onboarding-action은 항상 412다.
둘 다 서버 DB 조회를 일으키므로(실측 2~3.5초) 프런트가 알고 있는 값으로 먼저 걸러 동시 요청을 줄인다.
"""
from pathlib import Path

FE = Path(__file__).resolve().parents[2] / "frontend"


def _read(rel: str) -> str:
    return (FE / rel).read_text(encoding="utf-8")


def test_strength_card_skips_request_for_free_plan_and_parent_passes_plan():
    card = _read("components/dashboard/NaverSearchStrengthCard.tsx")
    assert 'if (plan === "free") {' in card and "setPlanLocked(true);" in card
    # 요청 호출보다 앞에서 걸러야 한다
    assert card.index('if (plan === "free") {') < card.index("naver-seo-strength/${businessId}")
    assert "}, [businessId, token, plan]);" in card
    zone = _read("app/(dashboard)/dashboard/sections/DashboardInsightZone.tsx")
    assert "<NaverSearchStrengthCard businessId={bizId} token={accessToken} plan={plan} />" in zone


def test_day7_card_skips_request_before_first_scan_and_parent_passes_flag():
    card = _read("components/dashboard/Day7ActionCard.tsx")
    start = card.index("if (hasLatestScan === false) {")
    assert start < card.index("onboarding-action/${bizId}")
    skip_block = card[start:card.index("return;", start)]
    # 측정 전 생략은 hidden을 켜지 않는다 — 켜면 첫 측정 후에도 새로고침 전까지 카드가 영구히 숨겨진다
    assert "setHidden(true)" not in skip_block
    assert "[bizId, hidden, hasLatestScan]" in card
    zone = _read("app/(dashboard)/dashboard/sections/DashboardActionZone.tsx")
    day7_tag = zone[zone.index("<Day7ActionCard"):].split("header={", 1)[0]
    assert "hasLatestScan={hasLatestScan}" in day7_tag


def test_strength_card_clears_stale_lock_before_refetching():
    card = _read("components/dashboard/NaverSearchStrengthCard.tsx")
    free_at = card.index('if (plan === "free") {')
    clear_at = card.index("setPlanLocked(false);")
    assert free_at < clear_at < card.index("naver-seo-strength/${businessId}")


def test_dashboard_does_not_block_first_paint_on_benchmark():
    """업종 벤치마크는 캐시가 비면 15초까지 걸린다(2026-12-11 실측) — 첫 화면은 상한까지만 기다린다."""
    page = _read("app/(dashboard)/dashboard/page.tsx")
    assert "const BENCHMARK_WAIT_MS = 2500;" in page
    call = page[page.index('tf("benchmark"'):]
    # 벤치마크 요청이 withinBudget으로 감싸져 있어야 한다
    head = page[: page.index('tf("benchmark"')]
    assert head.rstrip().endswith("withinBudget(")
    assert "BENCHMARK_WAIT_MS," in call.split("Promise.resolve(null)", 1)[0]
    # 시간 안에 못 받으면 null → 기존 '평균 없음' 표시 경로
    assert "benchmarkAvg={benchmark?.fallback ? undefined : benchmark?.avg_score}" in page


def test_dashboard_stage_queries_are_individually_timed():
    """느린 단계가 어떤 조회인지 [dash-slow]에서 바로 읽을 수 있어야 한다(2026-12-11)."""
    page = _read("app/(dashboard)/dashboard/page.tsx")
    for label in ("s1-session", "s1-activeBiz", "s1-businesses", "s1-plan", "s1-profile",
                  "s2-scan", "s2-competitors", "s2-history", "s2-guide", "s2-scanCount", "benchmark"):
        assert f'"{label}"' in page, label


def test_next_server_event_loop_lag_monitor_is_registered_for_node_runtime_only():
    ins = _read("instrumentation.ts")
    node_part = ins.split('NEXT_RUNTIME === "nodejs"', 1)[1].split('NEXT_RUNTIME === "edge"', 1)[0]
    assert "startServerLoopLagMonitor()" in node_part
    assert "startServerLoopLagMonitor" not in ins.split('NEXT_RUNTIME === "edge"', 1)[1]
    mon = _read("lib/serverLoopLag.ts")
    assert "timer.unref" in mon and "[fe-loop-lag]" in mon


def test_dashboard_overlaps_stage2_with_stage1_but_only_trusts_verified_business_id():
    """2단계 조회를 1단계(사업장 목록)가 끝나기 전에 시작하되, 목록으로 확인된 사업장일 때만 결과를 쓴다(2026-12-11)."""
    page = _read("app/(dashboard)/dashboard/page.tsx")
    start = page.index("const startStage2Queries = (bizId: string) => Promise.all([")
    stage1 = page.index("const _s1 = Date.now();")
    assert start < page.index("const earlyStage2P =") < stage1  # 1단계 시작 전에 2단계가 시작된다
    # 조기 결과는 확인된 ID와 같을 때만 쓰고, 아니면 확인된 ID로 다시 조회한다(타인·없는 ID 방어)
    assert "business && activeBizId && business.id === activeBizId ? await earlyStage2P : null" in page
    assert "earlyStage2 ?? await startStage2Queries(business.id)" in page
    # 조기 조회의 실패가 처리되지 않은 거절로 남지 않아야 한다
    assert ".catch(() => null);" in page[page.index("const earlyStage2P ="):stage1]
    # 사업장 ID가 들어가는 조회는 이 함수 하나뿐이어야 한다(조기/폴백 경로가 같은 쿼리를 쓴다)
    assert page.count('tm("s2-scan",') == 1
