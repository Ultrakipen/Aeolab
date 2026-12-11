"""신규 가입자 첫 화면 혼란 방지(2026-12-11 시험 계정으로 직접 확인한 두 가지).

①등록 완료 화면이 "자동 시작 중…"·"진단을 시작합니다"라고 해 놓고 실제로는 대시보드에서
  [AI 측정 시작]을 눌러야 시작된다 — 기다리다 이탈한다.
②사이드바는 페이지를 옮겨도 유지돼 처음 한 번만 조회하므로 방금 등록한 사업장이 보이지 않고
  "사업장 없음"이 남았다.
소스 문자열 검사라 화면 동작 자체를 증명하지는 않는다(실제 확인은 시험 계정으로 했다).
"""
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
ONBOARDING = FRONTEND / "app" / "(dashboard)" / "onboarding" / "page.tsx"
SWITCHER = FRONTEND / "components" / "dashboard" / "SidebarBusinessSwitcher.tsx"


def test_onboarding_finish_does_not_claim_auto_start():
    src = ONBOARDING.read_text(encoding="utf-8")
    assert "자동 시작 중" not in src
    assert "첫 번째 AI 진단을 시작합니다" not in src
    # 실제 동작(버튼으로 시작)을 말하는 안내는 유지돼야 한다
    assert "[AI 측정 시작] 버튼을 누르면" in src


def test_sidebar_refetches_businesses_on_navigation_only_while_empty():
    src = SWITCHER.read_text(encoding="utf-8")
    assert "usePathname" in src
    assert "}, [pathname]);" in src
    # 사업장이 이미 있으면 다시 조회하지 않는다(Supabase 부하)
    assert "hasBusinessesRef.current" in src
    assert "if (hasBusinessesRef.current) return;" in src


def test_manual_entry_area_survives_typing_a_name():
    """직접 입력 칸에 이름을 치면 한 글자 뒤 입력 영역이 사라져 "시험"이 "시"가 되던 결함(실제 타이핑으로 확인).

    영역 표시 조건에 `!form.name`만 있으면 이름이 생기는 순간 닫힌다. 이름·지역 입력은 영역을 고정(sticky)으로
    열고, 이름만 있고 지역이 비면 늘 펼쳐야 한다.
    """
    src = ONBOARDING.read_text(encoding="utf-8")
    assert "(showManualInput || !form.name) && (" not in src
    assert "const manualOpen = showManualInput || !form.name || !form.region;" in src
    assert "{manualOpen && (" in src
    # 이름·지역 입력 칸 모두 영역을 고정으로 연다
    assert "setShowManualInput(true); setForm(f => ({ ...f, name:" in src
    assert "setShowManualInput(true); setForm(f => ({ ...f, region:" in src
    # 지역이 비었을 때 안내가 "직접 입력 필요"만 말하고 위치를 알리지 않는 문구로 되돌아가지 않는다
    assert '"직접 입력 필요"' not in src
