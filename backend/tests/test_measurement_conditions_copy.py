"""측정 조건 안내 문구와 PDF 순위 표시 (2026-12-02).

- 측정은 프록시 없이 서버 한 곳에서 로그인 없이 이뤄진다 → "서울 기준"(확인된 적 없는 위치 단정)·"개인화 없음"(네이버 내부 동작 단정)을 쓰지 않는다.
- PDF 순위표는 측정 실패(error)를 '미노출'로 쓰지 않는다(화면의 '측정 실패/첫 화면 밖' 구분과 같은 기준).
"""
import os

os.environ.setdefault("GEMINI_API_KEY", "test-key-not-used")
os.environ.setdefault("OPENAI_API_KEY", "test-key-not-used")

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _read(*parts):
    return open(os.path.join(ROOT, *parts), encoding="utf-8").read()


def test_no_unverified_location_or_personalization_claims_in_user_facing_copy():
    files = [
        ("frontend", "components", "dashboard", "KeywordRankCard.tsx"),
        ("frontend", "app", "(public)", "how-it-works", "page.tsx"),
        ("frontend", "components", "dashboard", "RegisterBusinessForm.tsx"),
        ("backend", "services", "pdf_generator.py"),
    ]
    for parts in files:
        src = _read(*parts)
        assert "서울 기준 서버" not in src and "서울 기준 비로그인" not in src, parts
        assert "개인화 없음" not in src, parts
    assert "【미노출 기준】" not in _read("backend", "services", "pdf_generator.py")


def test_rank_card_states_the_real_measurement_environment():
    src = _read("frontend", "components", "dashboard", "KeywordRankCard.tsx")
    assert "서버에서 로그인 없이 측정합니다" in src and "내 휴대폰·위치에서 보는 화면과 순위가 다를 수 있습니다" in src


def test_measurement_really_is_direct_and_logged_out():
    # 문구가 사실인지 코드로 고정: 순위 측정 파일은 로그인 쿠키를 넣지 않고, 프록시는 풀이 설정될 때만 쓴다
    src = _read("backend", "services", "naver_keyword_rank.py")
    assert "add_cookies" not in src and "get_naver_cookies" not in src


def _pdf():
    import services.pdf_generator as pg
    return pg


def test_pdf_failed_measurements_are_unknown_not_unexposed():
    pg = _pdf()
    failed = [{"pc_rank": None, "error": "naver_list_unread"}, {"pc_rank": None, "error": "timeout"}]
    assert pg._rank_info(failed, "pc_rank")[0] == "확인 전"
    assert pg._rank_info([], "pc_rank")[0] == "확인 전"


def test_pdf_measured_but_not_found_is_first_screen_out_not_unexposed():
    pg = _pdf()
    got = pg._rank_info([{"pc_rank": None}, {"pc_rank": None}], "pc_rank")
    assert got[0] == "첫 화면 밖" and got[1] != "#991b1b"                    # 빨간 '미노출'로 쓰지 않는다


def test_pdf_failed_rows_do_not_dilute_or_count():
    pg = _pdf()
    rows = [{"pc_rank": 3}, {"pc_rank": None, "error": "timeout"}, {"pc_rank": 5}]
    assert pg._rank_info(rows, "pc_rank")[0] == "4위"                       # 실패 행은 평균에서 빠진다
    assert len(pg._measured_entries(rows)) == 2                             # '측정 횟수'에도 세지 않는다
    # 실패 행의 순위 값은(있더라도) 쓰지 않는다
    assert pg._rank_info([{"pc_rank": 2, "error": "x"}], "pc_rank")[0] == "확인 전"


def test_pdf_note_matches_the_screen_rules():
    src = _read("backend", "services", "pdf_generator.py")
    assert "【표시 기준】" in src and "'첫 화면 밖'" in src and "'확인 전'" in src
    assert "네이버 지역 검색 상위 5곳" in src and "플레이스 = 네이버 플레이스 탭" not in src
