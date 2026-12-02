"""미수집 기본값 2단계(프런트) — A2·A11 순수 함수, A15 소개글 상태, A17 블로그 조회 실패 표시 (2026-12-02).

실제 `.ts`/`.tsx` 코드를 TypeScript 로 변환해 Node 에서 실행한다(문자열 검색이 아니라 실제 결과).
A17 은 조건 검색 카드를 서버 렌더링하되, 결과가 로드된 상태를 만들기 위해 useState 초기값에 상태를 미리 넣는다.
Node·frontend/node_modules 가 없으면 건너뛴다.
"""
import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FE = os.path.join(ROOT, "frontend")

pytestmark = pytest.mark.skipif(
    shutil.which("node") is None or not all(os.path.isdir(os.path.join(FE, "node_modules", m)) for m in ("typescript", "react", "react-dom", "lucide-react")),
    reason="node 또는 frontend/node_modules 없음 — 렌더 확인 건너뜀",
)

NODE_SCRIPT = r"""
const fs = require('fs'), path = require('path'), Module = require('module');
const fe = process.argv[1];
const ts = require(path.join(fe, 'node_modules', 'typescript'));
const load = (module, filename) => {
  const out = ts.transpileModule(fs.readFileSync(filename, 'utf8'), { fileName: filename, compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true } }).outputText;
  module._compile(out, filename);
};
require.extensions['.ts'] = load; require.extensions['.tsx'] = load;
const origResolve = Module._resolveFilename;
Module._resolveFilename = function (request, parent, ...rest) {
  if (request.startsWith('@/')) request = path.join(fe, request.slice(2));
  return origResolve.call(this, request, parent, ...rest);
};
process.chdir(fe);
const React = require(path.join(fe, 'node_modules', 'react'));
const { renderToStaticMarkup } = require(path.join(fe, 'node_modules', 'react-dom', 'server'));
const trend = require(path.join(fe, 'lib', 'competitorTrend.ts'));
const { buildSmartPlaceStatus } = require(path.join(fe, 'app', '(dashboard)', 'dashboard', 'sections', 'pageHelpers.ts'));

const cases = JSON.parse(fs.readFileSync(0, 'utf8'));
const out = {};

// A11
out.scored = [...trend.latestScoredCompetitors(cases.latestScores).entries()];
out.dropped = trend.droppedCompetitorCount(cases.scans, trend.latestScoredCompetitors(cases.latestScores));
// A2
out.modal = cases.modal.map((c) => trend.compareModalCompetitorStats(c));
// A15
out.status = cases.status.map((c) => { const r = buildSmartPlaceStatus(c.scan, c.biz); return { hasIntro: r.hasIntro, introUnmeasured: r.introUnmeasured, hasRecentPost: r.hasRecentPost }; });

// A17 — 조건 검색 카드: 결과 1건이 모두 적합한 상태(블로그 행이 보이는 상태)로 렌더
const realUseState = React.useState;
let call = 0;
React.useState = function (init) {
  const i = call++;
  if (i === 0) return [[{ query: '창원 카페 추천', mentioned: true, excerpt: '', confidence: 0.8, gap_reason: null, gap_missing_keyword: null }], () => {}];
  if (i === 2) return [true, () => {}];                  // ran
  if (i === 3) return [1, () => {}];                     // mentionedCount === results.length 일 때만 '노출 결정 요인' 구역(블로그 행)이 보인다
  return realUseState(init);
};
const Card = require(path.join(fe, 'components', 'dashboard', 'ConditionSearchCard.tsx')).default;
out.card = cases.card.map((props) => {
  call = 0;
  const html = renderToStaticMarkup(React.createElement(Card, { bizId: 'b', token: 't', isPro: true, ...props }));
  return html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
});
process.stdout.write(JSON.stringify(out));
"""

SCORES = {"a": {"name": "A", "score": 55.5}, "b": {"name": "B", "score": 0}, "c": {"name": "C"}, "d": {"name": "D", "score": None}}
CASES = {
    "latestScores": SCORES,
    "scans": [{"competitor_scores": {**SCORES, "x": {"name": "삭제한곳", "score": 40}}}, {"competitor_scores": SCORES}],
    "modal": [
        {"place_synced_at": None, "place_review_count": 0, "place_avg_rating": 0, "blog_mention_count": 86},
        {"place_synced_at": "2026-11-30T00:00:00Z", "place_review_count": 23, "place_avg_rating": None, "blog_mention_count": 0},
        {"place_synced_at": "2026-11-30T00:00:00Z", "place_review_count": 0, "place_avg_rating": 4.5, "blog_mention_count": 5},
    ],
    "status": [
        {"scan": {"smart_place_completeness_result": {"has_intro": False, "intro_measured": False, "recent_post_measured": True, "has_recent_post": True}}, "biz": {"has_intro": False}},
        {"scan": {"smart_place_completeness_result": {"has_intro": False, "intro_measured": False}}, "biz": {"has_intro": True}},
        {"scan": {"smart_place_completeness_result": {"has_intro": False, "intro_measured": True}}, "biz": {"has_intro": False}},
        {"scan": {"smart_place_completeness_result": {"has_intro": True, "intro_measured": True}}, "biz": {}},
        {"scan": None, "biz": {"has_intro": False}},
        {"scan": None, "biz": {"has_intro": True, "has_recent_post": True}},                                  # 5: 점검 결과 없음 + 사장님 체크(확인됨)
        {"scan": {"smart_place_completeness_result": None}, "biz": {"has_intro": False, "has_recent_post": False}},   # 6: 점검 결과 null(운영 최근 스캔의 실제 모양)
        {"scan": {"smart_place_completeness_result": {"has_intro": False, "intro_measured": True, "has_recent_post": False, "recent_post_measured": True}}, "biz": {}},   # 7: 점검이 읽고 '없음'
    ],
    "card": [
        {"blogMentions": 0, "blogChecked": False},
        {"blogMentions": 0, "blogChecked": True},
        {"blogMentions": 0},
        {"blogMentions": 12, "blogChecked": True},
    ],
}


@pytest.fixture(scope="module")
def out():
    p = subprocess.run(["node", "-e", NODE_SCRIPT, FE], input=json.dumps(CASES), capture_output=True, text=True, timeout=120, encoding="utf-8")
    assert p.returncode == 0, p.stderr[:900]
    return json.loads(p.stdout)


# ── A11 ────────────────────────────────────────────────────────────────────────────────────────────────
def test_a11_only_competitors_with_a_numeric_latest_score_are_compared(out):
    assert out["scored"] == [["A", 55.5], ["B", 0]]                 # 실제 0점(B)은 남기고, 점수가 없는 C·D 는 뺀다
    assert out["dropped"] == 3                                       # 과거에만 있던 삭제한곳(x) + 점수 없는 C·D


# ── A2 ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_a2_unsynced_competitor_shows_no_zero_values_but_keeps_the_separately_confirmed_blog(out):
    never = out["modal"][0]
    assert never == {"synced": False, "review": None, "rating": None, "blog": 86}


def test_a2_zero_counts_are_unknown_and_real_values_are_kept(out):
    synced = out["modal"][1]
    assert synced == {"synced": True, "review": 23, "rating": None, "blog": None}      # 블로그 0 은 확인 전
    assert out["modal"][2] == {"synced": True, "review": None, "rating": 4.5, "blog": 5}   # 리뷰 0 은 확인 전, 평점은 유지


# ── A15 ────────────────────────────────────────────────────────────────────────────────────────────────
def test_a15_unread_intro_is_unknown_unless_the_owner_checked_it(out):
    s = out["status"]
    assert s[0]["introUnmeasured"] is True and s[0]["hasRecentPost"] is True       # 읽지 못함 + 체크 없음 → 확인 전
    assert s[1]["introUnmeasured"] is False and s[1]["hasIntro"] is True           # 사장님 체크는 인정
    assert s[2]["introUnmeasured"] is False and s[2]["hasIntro"] is False          # 읽고 없음은 사실 그대로
    assert s[3]["hasIntro"] is True and s[3]["introUnmeasured"] is False
    # 2026-12-02: 점검 결과 자체가 없으면(운영 최근 스캔 32건 중 0건이 저장) 사업장의 has_* 기본값 false 는 '없다고 확인'이 아니라 '모름'이다
    assert s[4]["introUnmeasured"] is True and s[4]["hasIntro"] is False and s[4]["hasRecentPost"] is None
    assert s[5]["introUnmeasured"] is False and s[5]["hasIntro"] is True and s[5]["hasRecentPost"] is True       # 사장님이 체크했으면 확인된 것
    assert s[6]["introUnmeasured"] is True and s[6]["hasRecentPost"] is None                                     # null 점검 결과도 같다
    assert s[7]["introUnmeasured"] is False and s[7]["hasRecentPost"] is False                                   # 점검이 읽고 없음 → 사실 그대로


# ── A17 ────────────────────────────────────────────────────────────────────────────────────────────────
def test_a17_failed_blog_lookup_is_unknown_not_none_found(out):
    failed, real_zero, legacy, found = out["card"]
    assert "확인 전" in failed and "조회하지 못했습니다" in failed
    assert "없음 — 블로그·리뷰 확충 필요" not in failed and "건 발견" not in failed


def test_a17_real_zero_and_legacy_results_keep_the_old_wording(out):
    failed, real_zero, legacy, found = out["card"]
    assert "없음 — 블로그·리뷰 확충 필요" in real_zero                              # 조회에 성공한 0건은 그대로
    assert "없음 — 블로그·리뷰 확충 필요" in legacy                                  # blog_checked 가 없는 옛 저장 결과도 동작 유지
    assert "12건 발견" in found
