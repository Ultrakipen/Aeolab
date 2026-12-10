"""오늘 할 일 폴백(가이드 없을 때)의 비교 척도 (2026-12-11).

score_breakdown.exposure_freq 는 점수가 아니라 Gemini 언급 "횟수"(gemini_scanner.py `"exposure_freq": mention_count`)다.
다른 항목은 0~100 점수라, 횟수를 그대로 "가장 낮은 값" 비교에 넣으면 표본이 100이 아닐 때(경량 50회·실패 건 제외) 어긋난다.
표본 수를 알면 퍼센트로 바꾸고, 모르면 비교에서 뺀다. 가이드가 있으면 폴백 자체를 쓰지 않는다.
"""
import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FE = os.path.join(ROOT, "frontend")

pytestmark = pytest.mark.skipif(
    shutil.which("node") is None or not os.path.isdir(os.path.join(FE, "node_modules", "typescript")),
    reason="node 또는 frontend/node_modules 없음",
)

NODE = r"""
const fs = require('fs'), path = require('path');
const fe = process.argv[1];
const ts = require(path.join(fe, 'node_modules', 'typescript'));
const src = fs.readFileSync(path.join(fe, 'app', '(dashboard)', 'dashboard', 'sections', 'pageHelpers.ts'), 'utf8');
const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText;
const m = { exports: {} }; new Function('module', 'exports', 'require', js)(m, m.exports, require);
const { calcTodayAction, fallbackComparableValue } = m.exports;
const KW = '스마트플레이스 대표 키워드를 추가·정리하세요';
const out = {
  // 표본 50에서 언급 20회 = 40%, 소개글 점수 30 → 소개글이 더 낮다(횟수 20을 그대로 비교하면 키워드가 이긴다)
  s50: calcTodayAction(null, { exposure_freq: 20, schema_score: 30, review_quality: 80 }, false, false, 50),
  // 표본 100에서는 횟수 = 퍼센트 — 20 < 30 이라 키워드가 맞다
  s100: calcTodayAction(null, { exposure_freq: 20, schema_score: 30, review_quality: 80 }, false, false, 100),
  // 표본을 모르면 exposure_freq 는 비교에서 빠진다
  unknown: calcTodayAction(null, { exposure_freq: 0, schema_score: 30, review_quality: 80 }, false, false, null),
  zeroSample: calcTodayAction(null, { exposure_freq: 0, schema_score: 30, review_quality: 80 }, false, false, 0),
  // 가이드가 있으면 폴백을 쓰지 않는다
  guide: calcTodayAction('가이드 문장', { exposure_freq: 0, schema_score: 30 }, false, false, 100),
  noBreakdown: calcTodayAction(null, null, false, false, 50),
  conv: [fallbackComparableValue('exposure_freq', 20, 50), fallbackComparableValue('exposure_freq', 80, 50), fallbackComparableValue('schema_score', 30, 50), fallbackComparableValue('exposure_freq', 5, null), fallbackComparableValue('review_quality', NaN, 50)],
  KW,
};
process.stdout.write(JSON.stringify(out));
"""


@pytest.fixture(scope="module")
def r():
    p = subprocess.run(["node", "-e", NODE, FE], capture_output=True, text=True, encoding="utf-8", timeout=60, cwd=FE)
    assert p.returncode == 0, p.stderr[-600:]
    return json.loads(p.stdout)


def test_count_is_converted_to_percent_before_comparing(r):
    assert r["s50"] != r["KW"] and "소개글" in r["s50"]          # 40%는 소개글 30점보다 높다
    assert r["s100"] == r["KW"]                                   # 표본 100이면 횟수 = 퍼센트


def test_unknown_sample_size_drops_the_count_from_the_comparison(r):
    assert r["unknown"] != r["KW"] and r["zeroSample"] != r["KW"]  # 0이어도(측정 못 한 값일 수 있음) 모르면 뺀다


def test_guide_action_still_wins_and_missing_breakdown_is_silent(r):
    assert r["guide"] == "가이드 문장"
    assert r["noBreakdown"] is None


def test_comparable_value_conversion(r):
    assert r["conv"] == [40, 100, 30, None, None]                  # 80/50은 100으로 상한, 표본 모름·NaN은 None


def test_page_passes_the_gemini_sample_size():
    page = open(os.path.join(FE, "app", "(dashboard)", "dashboard", "page.tsx"), encoding="utf-8").read()
    assert "latestScan?.gemini_result as { sample_size?: number }" in page and ".sample_size ?? null" in page
