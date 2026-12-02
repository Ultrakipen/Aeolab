"""미수집 기본값(0·False) 2차 정리 — A4·A5·A8·A10 (2026-12-02).

A4 내 비교 점수가 측정하지 못한 항목을 0점으로 넣던 것 / A5 경쟁사를 처음 수집하면 "리뷰 N개 증가"가 알림으로 나가던 것 /
A8 설정 화면 '확인'이 사장님이 체크한 True 를 False 로 덮어쓰던 것 / A10 CSV·PDF 순위표에 점수 없는 경쟁사를 0점으로 넣던 것.
"""
import asyncio
import os

os.environ.setdefault("GEMINI_API_KEY", "test-key-not-used")
os.environ.setdefault("OPENAI_API_KEY", "test-key-not-used")

from services import compare_score as cs  # noqa: E402
from services.competitor_change import detect_changes  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ── A4 ─────────────────────────────────────────────────────────────────────────────────────────────────
def _scan(count=3, n=100):
    return {"gemini_result": {"probe": "recommend_v1", "sample_size": n, "exposure_freq": count}, "chatgpt_result": None, "website_check_result": None}


BIZ = {"review_count": 45, "avg_rating": 4.4, "has_intro": False, "has_recent_post": False, "blog_mention_count": 4,
       "naver_place_id": "123", "naver_intro_draft": ""}


def test_a4_unmeasured_items_make_the_compare_score_unavailable_not_zero():
    sp = {"has_intro": False, "intro_measured": False, "has_recent_post": False, "recent_post_measured": True, "has_menu": True}
    assert cs.my_compare_score(BIZ, _scan(), sp) is None                         # 소개글을 읽지 못했고 입력도 없다
    sp_menu = {"has_intro": True, "intro_measured": True, "has_recent_post": False, "recent_post_measured": True, "has_menu": False, "menu_measured": False}
    assert cs.my_compare_score(BIZ, _scan(), sp_menu) is None                    # 메뉴를 읽지 못했다


def test_a4_owner_input_fills_an_unmeasured_item():
    sp = {"has_intro": False, "intro_measured": False, "has_recent_post": False, "recent_post_measured": True, "has_menu": True}
    got = cs.my_compare_score({**BIZ, "has_intro": True}, _scan(), sp)           # 사장님이 소개글을 체크해 둠
    assert got is not None


def test_a4_error_result_is_ignored_and_old_shaped_data_is_unchanged():
    assert cs.my_compare_score(BIZ, _scan(), {"error": "ip_blocked", "has_menu": False}) is None   # 읽은 것도 입력도 없다
    old_shape = {"has_menu": True, "has_intro": True, "has_recent_post": False}                    # 측정 플래그가 없는 옛 저장 형태
    assert cs.my_compare_score(BIZ, _scan(), old_shape) is not None


# ── A5 ─────────────────────────────────────────────────────────────────────────────────────────────────
SYNCED_AT = "2026-11-30T00:00:00+00:00"


def test_a5_never_synced_competitor_gets_no_changes_and_no_baseline():
    row = {"detail_synced_at": None, "has_faq": False, "has_menu": False, "has_recent_post": False, "naver_review_count": 0,
           "prev_has_faq": None, "prev_has_menu": None, "prev_has_recent_post": None, "prev_review_count": None}
    changes, update = detect_changes(row)
    assert changes == []
    assert update == {"prev_has_faq": None, "prev_has_menu": None, "prev_has_recent_post": None, "prev_review_count": None}   # 기본값을 기준선으로 남기지 않는다


def test_a5_default_baseline_recorded_before_is_reset_so_first_sync_is_silent():
    # 수정 전에 이미 prev=0/False 로 기록된 미수집 경쟁사: 다음 실행에서 초기화되고
    changes, update = detect_changes({"detail_synced_at": None, "has_menu": False, "prev_has_menu": False, "naver_review_count": 0, "prev_review_count": 0})
    assert changes == [] and update["prev_review_count"] is None and update["prev_has_menu"] is None
    # 그 뒤 처음 수집되면 이전 값이 None 이라 알리지 않고 기록만 한다
    first = {"detail_synced_at": SYNCED_AT, "has_faq": False, "has_menu": True, "has_recent_post": True, "naver_review_count": 120,
             "prev_has_faq": None, "prev_has_menu": None, "prev_has_recent_post": None, "prev_review_count": None}
    changes, update = detect_changes(first)
    assert changes == [] and update["prev_review_count"] == 120 and update["prev_has_menu"] is True


def test_a5_real_changes_between_two_synced_snapshots_are_reported():
    row = {"detail_synced_at": SYNCED_AT, "has_faq": False, "has_menu": True, "has_recent_post": False, "naver_review_count": 130,
           "prev_has_faq": False, "prev_has_menu": False, "prev_has_recent_post": True, "prev_review_count": 120}
    changes, update = detect_changes(row)
    assert changes == ["메뉴 신규 등록", "소식 삭제", "리뷰 10개 증가"]
    assert update["prev_review_count"] == 130 and update["prev_has_recent_post"] is False


def test_a5_small_review_change_and_zero_reviews_are_not_alerts_and_photos_are_not_tracked():
    row = {"detail_synced_at": SYNCED_AT, "has_faq": False, "has_menu": False, "has_recent_post": False, "naver_review_count": 123,
           "prev_has_faq": False, "prev_has_menu": False, "prev_has_recent_post": False, "prev_review_count": 120, "naver_photo_count": 16, "prev_photo_count": 2}
    assert detect_changes(row)[0] == []                                          # 3개 차이, 사진 14개 차이는 알리지 않는다
    zero = {**row, "naver_review_count": 0, "prev_review_count": 120}
    assert detect_changes(zero)[0] == []                                         # 0 은 수집 실패와 구분할 수 없다
    assert "prev_photo_count" not in detect_changes(row)[1]


def test_a5_job_uses_the_module_and_selects_sync_time():
    jobs = open(os.path.join(ROOT, "scheduler", "jobs.py"), encoding="utf-8").read()
    body = jobs[jobs.index("async def detect_competitor_changes"):]
    body = body[:body.index("\nasync def ", 10)] if "\nasync def " in body[10:] else body
    assert "detect_changes(comp)" in body and "detail_synced_at" in body
    assert "_chk_count" not in body and "_chk_flag" not in body


# ── A8 ─────────────────────────────────────────────────────────────────────────────────────────────────
class _Res:
    def __init__(self, data):
        self.data = data


class _Table:
    def __init__(self, log, name):
        self.log, self.name = log, name

    def select(self, *a, **k):
        return self

    def eq(self, *a, **k):
        return self

    def single(self):
        return self

    def update(self, payload):
        self.log.append((self.name, payload))
        return self

    def execute(self):
        return _Res([])


class _SB:
    def __init__(self):
        self.log = []

    def table(self, name):
        return _Table(self.log, name)


def _run_sync(monkeypatch, result):
    import routers.business as biz_router
    import services.naver_place_stats as nps

    sb = _SB()

    async def fake_execute(q):
        return _Res({"id": "b1", "user_id": "u1", "naver_place_url": "https://x", "naver_place_id": "1"})

    async def fake_check(url):
        return result

    monkeypatch.setattr(biz_router, "get_client", lambda: sb)
    monkeypatch.setattr(biz_router, "execute", fake_execute)
    monkeypatch.setattr(nps, "check_smart_place_completeness", fake_check)
    monkeypatch.setattr(biz_router, "_ADMIN_USER_IDS", {"u1"})   # 쿨다운 건너뜀
    out = asyncio.run(biz_router.sync_smartplace_completeness("b1", {"id": "u1"}))
    return out, [p for (t, p) in sb.log if t == "businesses"]


def test_a8_unmeasured_items_do_not_overwrite_the_owners_checks(monkeypatch):
    out, updates = _run_sync(monkeypatch, {"has_recent_post": False, "recent_post_measured": False, "has_intro": True, "intro_measured": True, "has_faq": False, "completeness_score": 50})
    assert updates == [{"has_intro": True}]                                     # 소식은 읽지 못했으니 쓰지 않고, FAQ False 도 쓰지 않는다
    assert out["success"] is True and out["has_intro"] is True and "has_recent_post" not in out and out["skipped"] == ["소식"]


def test_a8_nothing_measured_writes_nothing(monkeypatch):
    out, updates = _run_sync(monkeypatch, {"has_recent_post": False, "recent_post_measured": False, "has_intro": False, "intro_measured": False})
    assert updates == [] and out["skipped"] == ["소식", "소개글"] and "has_intro" not in out


def test_a8_measured_false_is_still_written_and_a_read_faq_true_is_kept(monkeypatch):
    out, updates = _run_sync(monkeypatch, {"has_recent_post": False, "recent_post_measured": True, "has_intro": True, "intro_measured": True, "has_faq": True})
    assert updates == [{"has_recent_post": False, "has_intro": True, "has_faq": True}]   # 읽고 "없음"은 사실이라 그대로 저장
    assert out["skipped"] == []


# ── A10 ────────────────────────────────────────────────────────────────────────────────────────────────
def test_a10_competitors_without_a_score_are_left_out_not_zeroed(monkeypatch):
    import routers.report as report

    async def fake_execute(q):
        return _Res([{"id": "a", "name": "A"}, {"id": "b", "name": "B"}, {"id": "c", "name": "C"}, {"id": "d", "name": "D"}])

    monkeypatch.setattr(report, "execute", fake_execute)
    scores = {"a": {"score": 55.5}, "b": {"score": 0}, "c": {"excerpt": "점수 없음"}, "d": {"score": None}}
    got = asyncio.run(report._fetch_competitor_profiles(_SB(), "biz", scores))
    assert got == [{"name": "A", "score": 55.5}, {"name": "B", "score": 0.0}]    # 실제 0점(B)은 남기고, 점수가 없는 C·D 는 뺀다
    assert asyncio.run(report._fetch_competitor_profiles(_SB(), "biz", None)) == []
    assert asyncio.run(report._fetch_competitor_profiles(_SB(), "biz", {"a": 61})) == [{"name": "A", "score": 61.0}]   # 숫자만 있는 옛 형태


def test_a10_pdf_wording_says_measured_competitors():
    src = open(os.path.join(ROOT, "services", "pdf_generator.py"), encoding="utf-8").read()
    assert "점수가 측정된 경쟁사와 비교했을 때" in src and "등록된 경쟁사와 비교했을 때" not in src
