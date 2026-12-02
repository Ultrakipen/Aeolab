"""경쟁사 페이지 격차 분석(A12) — 점수 비교 대신 항목별 비교 (2026-12-02).

- 비교 대상은 스마트플레이스·리뷰 등을 수집한 경쟁사 중에서 고른다(수집 전 경쟁사 점수는 AI 노출 한 항목만의 값).
- 화면은 내 점수와 경쟁사 점수를 견주는 문구("이 경쟁사보다 AI 노출 점수가 높습니다"·"1위입니다")·예상 점수 구간을 쓰지 않는다.
- 항목은 개선 효과가 큰 순서(priority 오름차순)로 3개를 보여준다 — 옛 화면은 내림차순이라 효과가 가장 작은 항목이 먼저 나왔다.
"""
import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FE = os.path.join(ROOT, "frontend")


# ── 백엔드: 비교 대상 선택 ──────────────────────────────────────────────────────────────────────────
MY = {"review_quality": 20.0, "smart_place_completeness": 20.0, "multi_ai_exposure": 20.0, "keyword_gap_score": 20.0}


def _gap(comps):
    from services.gap_analyzer import analyze_gap
    return analyze_gap("b1", "s1", "location_based", MY, 30.0, comps)


def _comp(name, score, synced, bd):
    return {"name": name, "score": score, "breakdown": bd, "synced": synced}


def test_collected_competitor_is_chosen_over_a_higher_scoring_uncollected_one():
    r = _gap([
        _comp("수집전1위", 90.0, False, {"multi_ai_exposure": 90.0}),
        _comp("수집됨", 60.0, True, {"review_quality": 60.0, "smart_place_completeness": 50.0, "multi_ai_exposure": 40.0}),
    ])
    assert r.vs_top.top_competitor_name == "수집됨"
    assert r.top_competitor_collected is True


def test_only_uncollected_competitors_is_reported_as_not_collected():
    r = _gap([_comp("수집전", 70.0, False, {"multi_ai_exposure": 70.0})])
    assert r.top_competitor_collected is False


def test_legacy_scans_without_the_record_keep_the_old_selection_and_report_unknown():
    r = _gap([_comp("과거A", 80.0, None, {"multi_ai_exposure": 80.0}), _comp("과거B", 50.0, None, {"multi_ai_exposure": 50.0})])
    assert r.vs_top.top_competitor_name == "과거A" and r.top_competitor_collected is None


def test_from_db_passes_the_synced_flag_through():
    src = open(os.path.join(ROOT, "backend", "services", "gap_analyzer.py"), encoding="utf-8").read()
    assert '"synced": data.get("synced") if isinstance(data.get("synced"), bool) else None' in src


# ── 프런트: 실제 렌더 ───────────────────────────────────────────────────────────────────────────────
NODE = r"""
const fs = require('fs'), path = require('path'), Module = require('module');
const fe = process.argv[1];
const ts = require(path.join(fe, 'node_modules', 'typescript'));
const load = (m, f) => m._compile(ts.transpileModule(fs.readFileSync(f, 'utf8'), { fileName: f, compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true } }).outputText, f);
require.extensions['.ts'] = load; require.extensions['.tsx'] = load;
const orig = Module._resolveFilename;
Module._resolveFilename = function (r, p, ...rest) { if (r.startsWith('@/')) r = path.join(fe, r.slice(2)); return orig.call(this, r, p, ...rest); };
process.chdir(fe);
const React = require(path.join(fe, 'node_modules', 'react'));
const { renderToStaticMarkup } = require(path.join(fe, 'node_modules', 'react-dom', 'server'));
const { GapAnalysisCard } = require(path.join(fe, 'components', 'dashboard', 'GapAnalysisCard.tsx'));
const cases = JSON.parse(fs.readFileSync(0, 'utf8'));
const out = cases.map((gap) => renderToStaticMarkup(React.createElement(GapAnalysisCard, { gap })).replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim());
process.stdout.write(JSON.stringify(out));
"""


def _dim(key, gap, priority, my=0, reason="이유"):
    return {"dimension_key": key, "dimension_label": key, "my_score": my, "top_score": my + gap, "avg_score": 0,
            "gap_to_top": gap, "gap_reason": reason, "improvement_potential": "high", "weight": 0.1, "priority": priority}


def _g(dims, collected, my=70, top=20, est=95, estimated=False):
    return {"business_id": "b", "scan_id": "s", "dimensions": dims, "top_competitor_collected": collected, "is_competitor_estimated": estimated,
            "vs_top": {"top_competitor_name": "라움", "top_competitor_score": top, "my_score": my, "total_gap": 0, "strongest_gap_dimension": "", "closeable_gap": 0},
            "estimated_score_if_fixed": est}


_ZERO = [_dim("multi_ai_exposure", 0, 1, my=0, reason="선점사유")]
CASES = [
    _g([_dim("review_quality", 30, 1, reason="리뷰사유"), _dim("blog_crank", 20, 2, reason="블로그사유"), _dim("local_map_score", 10, 3, reason="지도사유"),
        _dim("schema_seo", 5, 4, reason="웹사유"), _dim("keyword_search_rank", 2, 5, reason="키워드사유"), _dim("multi_ai_exposure", 0, 6, my=0, reason="선점사유")], True),   # 0
    _g(_ZERO, True, my=70, top=20),                       # 1: 내 점수가 훨씬 높고 격차 없음
    _g(_ZERO, True, my=10, top=80),                       # 2: 내 점수가 훨씬 낮고 격차 없음
    _g(_ZERO, False),                                     # 3: 비교 대상 미수집
    _g(_ZERO, None),                                      # 4: 과거 스캔(기록 없음)
    _g([_dim("review_quality", 30, 1, reason="리뷰사유")], False),                          # 5: 미수집 + 격차 있음
    _g([_dim("review_quality", 30, 1, reason="리뷰사유")], None, estimated=True),            # 6: 경쟁사 미등록 — 고정 기준과 비교한 추정
]


@pytest.fixture(scope="module")
def html():
    if shutil.which("node") is None or not all(os.path.isdir(os.path.join(FE, "node_modules", m)) for m in ("typescript", "react", "react-dom", "lucide-react")):
        pytest.skip("node 또는 frontend/node_modules 없음")
    p = subprocess.run(["node", "-e", NODE, FE], input=json.dumps(CASES), capture_output=True, text=True, timeout=120, encoding="utf-8")
    assert p.returncode == 0, p.stderr[:900]
    return json.loads(p.stdout)


def test_no_score_comparison_claims_in_any_state(html):
    banned = ("이 경쟁사보다", "AI 노출 점수가 높습니다", "1위입니다", "예상 수준", "1위와 나의 격차", "경쟁사가 앞선 세부 항목", "데이터 수집 중")
    for i, h in enumerate(html):
        for b in banned:
            assert b not in h, (i, b)


def test_top_three_gaps_are_the_most_important_first(html):
    h = html[0]
    assert "리뷰사유" in h and "블로그사유" in h and "지도사유" in h        # priority 1·2·3
    assert "웹사유" not in h and "키워드사유" not in h                        # 4·5 번째는 3개 밖(옛 코드는 반대로 뽑았다)
    assert h.index("리뷰사유") < h.index("블로그사유") < h.index("지도사유")


def test_message_does_not_depend_on_my_score_vs_competitor_score(html):
    for i in (1, 2):
        assert "경쟁 가게와 차이가 큰 항목" in html[i]
        assert "뚜렷하게 부족한 항목이 확인되지 않았습니다" in html[i]
    assert html[1] == html[2]                                               # 내 점수가 높든 낮든 같은 화면


def test_opportunity_claim_only_when_the_compared_competitor_was_collected(html):
    assert "선점 기회" in html[1] and "선점사유" in html[1]                      # 수집된 경쟁사와 비교했을 때만 "경쟁사도 아직 없는 항목"
    assert "선점 기회" in html[0] and "선점사유" in html[0]
    for i in (3, 4):
        assert "선점 기회" not in html[i] and "선점사유" not in html[i]


def test_uncollected_competitor_is_disclosed(html):
    assert "AI 노출 항목만 비교했습니다" in html[3] and "AI 노출 항목만 비교했습니다" in html[5]
    assert "AI 노출 항목만 비교했습니다" not in html[0] and "AI 노출 항목만 비교했습니다" not in html[4]
    assert "리뷰사유" in html[5]                                                 # 미수집이어도 실제 격차 항목은 그대로 보여준다


def test_estimated_comparison_is_not_presented_as_a_competitor_comparison(html):
    h = html[6]
    assert "(추정)" in h and "실제 경쟁 가게의 측정값이 아니라 고정 기준" in h
    assert "비교 대상" not in h and "라움" not in h                                # 실제 경쟁 가게가 아니므로 이름을 내세우지 않는다
    assert "경쟁 가게와 차이가 큰 항목" not in h and "경쟁 가게와 항목별로 비교해" not in h
    assert "리뷰사유" in h                                                       # 항목 자체는 그대로 보여준다(추정 표시와 함께)
    for i in (0, 1, 3, 4, 5):
        assert "(추정)" not in html[i] and "고정 기준" not in html[i], i


def test_estimated_items_use_priority_wording_not_gap_wording(html):
    h = html[6]
    assert "보강 우선순위 높음" in h and "큰 격차" not in h
    assert "큰 격차" in html[0]                                                 # 실제 비교에서는 그대로


def test_fallback_reason_does_not_claim_an_industry_average_or_unregistered_competitors():
    # 경쟁사를 등록했지만 최신 측정에 경쟁사 점수가 없는 사업장도 이 경로를 탄다(운영 7곳 중 2곳) — "경쟁사 미등록"·"업종 평균 기준"은 사실이 아니다
    src = open(os.path.join(ROOT, "backend", "services", "gap_analyzer.py"), encoding="utf-8").read()
    assert "업종 평균 기준" not in src and "경쟁사 미등록 — 업종" not in src
    assert "경쟁 가게 측정값이 아직 없어 내 가게 측정값 기준으로 정리한 추정" in src
