"""경쟁사 점수 항목의 `synced`(수집 여부) 기록과 소비처 (2026-12-02, 점수 공식 불일치 A13·A14 후속)."""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _src(*parts):
    return open(os.path.join(ROOT, *parts), encoding="utf-8").read()


def test_score_fields_records_synced_only_when_a_row_is_given():
    from services.competitor_ai_exposure import score_fields

    exp = {"count": 1, "sample_size": 10, "source": "gemini", "model": None}
    assert "synced" not in score_fields(exp)                                           # 옛 호출 호환
    assert score_fields(exp, {"detail_synced_at": "2026-12-01T00:00:00+00:00"})["synced"] is True
    assert score_fields(exp, {"detail_synced_at": None})["synced"] is False
    assert score_fields(exp, {})["synced"] is False


def test_every_competitor_scores_writer_passes_the_competitor_row():
    # 점수 항목을 만드는 4곳 모두 comp 행을 넘겨야 synced 가 기록된다(한 곳이라도 빠지면 그 경로의 항목은 비교에서 영영 제외)
    for rel in (("routers", "scan.py"), ("scheduler", "jobs.py"), ("routers", "competitor.py")):
        src = _src(*rel)
        calls = re.findall(r"score_fields\(([^)]*)\)", src)
        assert calls, rel
        assert all("," in c for c in calls), (rel, calls)          # score_fields(exp) 만 쓰는 곳이 남아 있으면 실패


def test_score_row_is_computed_from_the_same_row_that_decides_synced():
    # compute_competitor_score 가 크롤 성분을 넣는 조건과 synced 의 기준이 같은 컬럼이어야 한다
    src = _src("services", "competitor_place_crawler.py")
    assert 'is_crawled = bool(comp_row.get("detail_synced_at"))' in src
    assert 'bool((comp_row or {}).get("detail_synced_at"))' in _src("services", "competitor_ai_exposure.py")


def test_competitor_score_rose_requires_same_basis_and_same_collection_state():
    from services.competitor_alert import competitor_score_rose

    def c(score, synced, basis=True):
        d = {"score": score, "synced": synced}
        if basis:
            d["ai_basis"] = "recommend_v1"
        return d

    assert competitor_score_rose(c(60, True), c(40, True)) is True
    assert competitor_score_rose(c(60, True), c(40, False)) is False           # 방금 수집돼 점수가 뛴 것
    assert competitor_score_rose(c(60, None), c(40, None)) is False            # 과거 항목: 모르면 상승이라 하지 않는다
    assert competitor_score_rose(c(40, True), c(60, True)) is False            # 하락
    assert competitor_score_rose(c(60, True), c(None, True)) is False          # 값 없음
    assert competitor_score_rose(c(60, True, basis=False), c(40, True)) is False   # 측정 방식 변경
    assert competitor_score_rose(c(60, True), None) is False                   # 새로 등록된 경쟁사


def test_growth_report_delegates_to_the_pure_rule():
    src = _src("routers", "report.py")
    body = src[src.index("def _comp_score_rose"):][:700]
    assert "competitor_score_rose(cur, prv)" in body
