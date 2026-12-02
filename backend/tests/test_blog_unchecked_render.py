"""블로그 언급 조회에 실패한 측정의 0건을 '없음'으로 말하지 않는다 — SEO 카드·AI탭 미리보기 카드 (2026-12-02).

`naver_result.blog_checked === false` 는 조회 실패(0건은 '모름')를 뜻한다(조건 검색 카드는 이미 같은 규칙). 실제 컴포넌트를 렌더한다.
"""
import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FE = os.path.join(ROOT, "frontend")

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
const Seo = require(path.join(fe, 'components', 'dashboard', 'NaverSeoBaseCard.tsx')).default;
const helper = require(path.join(fe, 'lib', 'naverMeasure.ts'));
const text = (el) => renderToStaticMarkup(el).replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
const cases = JSON.parse(fs.readFileSync(0, 'utf8'));
const out = { seo: cases.seo.map((c) => text(React.createElement(Seo, { reviewCount: 30, hasIntro: true, hasRecentPost: true, hasReservation: null, photoCount: null, eligibility: 'active', naverPlaceId: '1', ...c }))), tab: [] };

// AI탭 미리보기 카드는 서버에서 데이터를 받아 그리므로, 첫 useState(data)·둘째(loading)를 미리 채워 렌더한다
const realUseState = React.useState;
let call = 0;
React.useState = function (init) {
  const i = call++;
  if (i === 0) return [{ matched_contexts: [], missing_contexts: [], checklist: [], keyword_contexts: [], summary: '' }, () => {}];
  if (i === 1) return [false, () => {}];
  return realUseState(init);
};
const Tab = require(path.join(fe, 'components', 'dashboard', 'AiTabPreviewCard.tsx')).default;
for (const c of cases.tab) {
  call = 0;
  out.tab.push(text(React.createElement(Tab, { bizId: 'b', subscriptionPlan: 'pro', category: 'restaurant', keywordCount: 3, ...c })));
}
out.helper = cases.helper.map((c) => helper.isBlogLookupFailed(c.nr, c.sb));
process.stdout.write(JSON.stringify(out));
"""

SEO = [
    {"blogMentionCount": 0, "blogChecked": False},     # 0: 조회 실패 + 0
    {"blogMentionCount": 0, "blogChecked": True},      # 1: 조회 성공 + 실제 0
    {"blogMentionCount": 0},                           # 2: 표식 없는 옛 결과 + 0
    {"blogMentionCount": 12, "blogChecked": False},    # 3: 값이 있으면 표식이 False 여도 값을 쓴다
    {"blogMentionCount": 3, "blogChecked": True},      # 4
]
TAB = [
    {"blogMentionCount": 0, "blogChecked": False},
    {"blogMentionCount": 0, "blogChecked": True},
    {"blogMentionCount": 0},
    {"blogMentionCount": 7, "blogChecked": False},
]


# 운영에 실제로 저장된 형태: 조회에 성공한 스캔은 excluded 에 blog_crank 가 없고, 실패한 스캔은 있다. naver_result 에는 blog_checked 가 없다.
REAL_OK = {"track1_detail": {"model_version": "v3.1", "excluded": ["keyword_search_rank"], "items": {"blog_crank": {"score": 9.0, "is_estimated": True}}}}
REAL_FAILED = {"track1_detail": {"model_version": "v3.1", "excluded": ["keyword_search_rank", "blog_crank"], "items": {}}}
HELPER = [
    {"nr": {"mentioned": False}, "sb": REAL_OK},                 # 0: 성공(저장 형태 그대로) → 실패 아님
    {"nr": {"mentioned": False}, "sb": REAL_FAILED},             # 1: blog_crank 제외 → 실패
    {"nr": {"blog_checked": False}, "sb": None},                 # 2: 옛 저장 형태(naver_result) → 실패
    {"nr": None, "sb": None},                                    # 3: 정보 없음 → 실패로 단정하지 않는다
    {"nr": {"blog_checked": True}, "sb": REAL_OK},               # 4
    {"nr": None, "sb": {"track1_detail": {"excluded": "blog_crank"}}},   # 5: 형식이 다르면(배열 아님) 실패로 보지 않는다
]


@pytest.fixture(scope="module")
def out():
    if shutil.which("node") is None or not all(os.path.isdir(os.path.join(FE, "node_modules", m)) for m in ("typescript", "react", "react-dom", "lucide-react")):
        pytest.skip("node 또는 frontend/node_modules 없음")
    p = subprocess.run(["node", "-e", NODE, FE], input=json.dumps({"seo": SEO, "tab": TAB, "helper": HELPER}), capture_output=True, text=True, timeout=120, encoding="utf-8")
    assert p.returncode == 0, p.stderr[:900]
    return json.loads(p.stdout)


def test_seo_card_failed_lookup_is_unknown(out):
    h = out["seo"][0]
    assert "블로그 후기 언급 확인 전" in h and "건" not in h.split("블로그 후기 언급")[1].split("네이버 AI탭")[0]
    assert "AI탭 소스 없음" not in h and "0건" not in h


def test_seo_card_real_zero_and_legacy_keep_the_old_wording(out):
    assert "블로그 후기 언급 0건" in out["seo"][1] and "AI탭 소스 없음" in out["seo"][1]
    assert "블로그 후기 언급 0건" in out["seo"][2] and "AI탭 소스 없음" in out["seo"][2]       # 표식 없는 옛 결과는 기존 동작
    assert "블로그 후기 언급 12건" in out["seo"][3] and "확인 전" not in out["seo"][3].split("블로그 후기 언급")[1][:30]
    assert "블로그 후기 언급 3건" in out["seo"][4] and "AI탭 소스 부족" in out["seo"][4]


def test_ai_tab_card_failed_lookup_is_unknown(out):
    h = out["tab"][0]
    assert "확인 전" in h and "이번 측정에서 조회하지 못했습니다" in h
    assert "아직 없음" not in h


def test_ai_tab_card_real_zero_and_values_unchanged(out):
    assert "아직 없음" in out["tab"][1] and "확인 전" not in out["tab"][1]
    assert "아직 없음" in out["tab"][2]
    assert "7건" in out["tab"][3] and "확인 전" not in out["tab"][3]


def test_page_passes_the_scan_flag_through_both_layers():
    page = open(os.path.join(FE, "app", "(dashboard)", "dashboard", "page.tsx"), encoding="utf-8").read()
    zone = open(os.path.join(FE, "app", "(dashboard)", "dashboard", "sections", "DashboardInsightZone.tsx"), encoding="utf-8").read()
    assert "blogChecked={" in page
    assert zone.count("blogChecked={blogChecked}") == 2                    # SEO 카드와 AI탭 미리보기 카드 둘 다


def test_helper_reads_the_persisted_exclusion_signal(out):
    assert out["helper"] == [False, True, True, False, False, False]


def test_both_screens_use_the_helper_not_the_unstored_field():
    page = open(os.path.join(FE, "app", "(dashboard)", "dashboard", "page.tsx"), encoding="utf-8").read()
    zone = open(os.path.join(FE, "app", "(dashboard)", "dashboard", "sections", "DashboardDetailZone.tsx"), encoding="utf-8").read()
    assert "isBlogLookupFailed(latestScan?.naver_result" in page and "latestScan?.score_breakdown" in page
    assert "isBlogLookupFailed(naverResult, scan.score_breakdown)" in zone
    assert "blogChecked={naverResult?.blog_checked}" not in zone                 # 저장되지 않는 필드만 읽던 옛 코드로 돌아가지 않는다
