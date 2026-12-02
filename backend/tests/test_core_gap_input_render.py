"""경쟁사 목록 카드의 '핵심 격차' — 수집하지 않은 경쟁사의 기본값(0·False)을 격차로 말하지 않는다 (2026-12-02, A1).

실제 `.tsx` 코드를 TypeScript 로 변환해 Node 에서 실행하고 입력 표마다 결과를 대조한다.
이전 동작: `compReviewCount: c.place_review_count ?? 0`, `compHasIntro: c.place_has_intro`(DB 기본값 False)가 그대로 들어가
미수집 경쟁사에 "경쟁사 소개글 미등록 — 선점 기회", "리뷰 N개 앞섬"이 나왔다.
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
    shutil.which("node") is None or not all(os.path.isdir(os.path.join(FE, "node_modules", m)) for m in ("typescript", "react", "lucide-react")),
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
const origLoad = Module._load;
Module._load = function (request, ...rest) {
  if (request === '@/lib/api') return { updateCompetitor() {}, syncCompetitorPlace() {}, ApiError: class {} };   // 이 시험은 순수 함수만 쓴다
  return origLoad.call(this, request, ...rest);
};
process.chdir(fe);
const { computeCoreGap, coreGapInput } = require(path.join(fe, 'components', 'competitors', 'CompetitorPlaceCard.tsx'));
const cases = JSON.parse(fs.readFileSync(0, 'utf8'));
const out = cases.map((c) => computeCoreGap(coreGapInput(c)));
process.stdout.write(JSON.stringify(out));
"""

# 운영 DB 의 실제 행 모양: 한 번도 수집하지 않은 경쟁사는 리뷰 0·소개글/메뉴 False·blog 만 별도 경로로 채워짐
NEVER = {"place_synced_at": None, "place_review_count": 0, "place_has_intro": False, "place_has_menu": False, "blog_mention_count": 86}
SYNCED_OK = {"place_synced_at": "2026-11-30T00:00:00Z", "place_review_count": 23, "place_has_intro": True, "place_has_menu": True, "blog_mention_count": 26}
SYNCED_NO_INTRO = {**SYNCED_OK, "place_has_intro": False}


@pytest.fixture(scope="module")
def gaps():
    cases = [
        {"competitor": NEVER, "myReviewCount": 3, "myBlogMentions": None},            # 0  미수집 + 내 블로그 미확인
        {"competitor": NEVER, "myReviewCount": 3, "myBlogMentions": 5},               # 1  미수집, 블로그는 별도 경로로 확인됨
        {"competitor": SYNCED_OK, "myReviewCount": 3, "myBlogMentions": None},        # 2  수집됨: 리뷰 20개 뒤처짐
        {"competitor": SYNCED_NO_INTRO, "myReviewCount": 23, "myBlogMentions": None}, # 3  수집됨 + 읽고 소개글 없음 → 선점 기회
        {"competitor": SYNCED_OK, "myReviewCount": 0, "myBlogMentions": 0},           # 4  내 가게 값이 0(미수집일 수 있음)
        {"competitor": {**SYNCED_OK, "place_review_count": 0}, "myReviewCount": 3, "myBlogMentions": None},  # 5 경쟁사 리뷰 0(읽기 실패와 구분 불가)
        {"competitor": {**NEVER, "blog_mention_count": 0}, "myReviewCount": 50, "myBlogMentions": 9},        # 6 미수집이고 블로그도 0
    ]
    p = subprocess.run(["node", "-e", NODE_SCRIPT, FE], input=json.dumps(cases), capture_output=True, text=True, timeout=120, encoding="utf-8")
    assert p.returncode == 0, p.stderr[:800]
    return json.loads(p.stdout)


def test_never_synced_competitor_never_gets_a_review_or_intro_or_menu_gap(gaps):
    for i in (0, 6):
        assert gaps[i] is None, (i, gaps[i])                                      # 이전: 소개글 미등록 — 선점 기회 / 리뷰 앞섬
    text = gaps[1]["text"]
    assert "소개글" not in text and "대표메뉴" not in text and "리뷰" not in text   # 미수집인데 소개글·메뉴·리뷰를 말하지 않는다
    assert "블로그 언급" in text                                                     # 별도 경로로 확인된 블로그만 비교한다(5 vs 86)


def test_blog_gap_direction_is_kept_when_both_sides_are_known(gaps):
    assert gaps[1]["tone"] == "behind" and "81건 뒤처짐" in gaps[1]["text"]


def test_synced_competitor_keeps_the_real_gaps(gaps):
    assert gaps[2] == {"text": "리뷰 20개 뒤처짐", "tone": "behind"}
    assert gaps[3] == {"text": "경쟁사 소개글 미등록 — 선점 기회", "tone": "opportunity"}   # 읽고 없음은 사실이므로 그대로


def test_zero_counts_are_unknown_not_a_gap(gaps):
    assert gaps[4] is None            # 내 리뷰·블로그 0 → 격차를 말하지 않음 (경쟁사 소개글·메뉴는 있음)
    assert gaps[5] is None            # 경쟁사 리뷰 0 → 읽기 실패와 구분할 수 없어 말하지 않음


def test_both_call_sites_use_the_shared_input_builder():
    for rel in (("components", "competitors", "CompetitorPlaceCard.tsx"), ("app", "(dashboard)", "competitors", "CompetitorsClient.tsx")):
        src = open(os.path.join(FE, *rel), encoding="utf-8").read()
        assert "coreGapInput(" in src, rel
    client = open(os.path.join(FE, "app", "(dashboard)", "competitors", "CompetitorsClient.tsx"), encoding="utf-8").read()
    assert "compReviewCount: c.place_review_count ?? 0" not in client
