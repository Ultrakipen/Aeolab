"""체험 진행 화면은 실제로 끝났는지 모르는 항목을 '완료'로 보이게 하지 않는다 (2026-12-02).

예전: 부모가 4초마다 올리는 scanStep 으로 앞 단계를 "…확인 완료"+✓ 로 바꿨다(서버 측정은 계속 진행 중인데도).
실제 컴포넌트를 서버 렌더링해 모든 scanStep 값에서 확인한다. Node·frontend/node_modules 가 없으면 건너뛴다.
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
const Step = require(path.join(fe, 'app', '(public)', 'trial', 'components', 'TrialScanningStep.tsx')).default;
const steps = ["네이버 검색 순위 확인 중...", "ChatGPT에 손님처럼 50번 질문 중...", "업종 키워드 분석 중...", "경쟁 가게 블로그 건수 집계 중...", "결과 정리 중..."];
const out = {};
for (let i = 0; i < steps.length; i++) {
  const html = renderToStaticMarkup(React.createElement(Step, { scanStep: i, scanSteps: steps, selectedTag: '카페', region: '창원' }));
  out[i] = { text: html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim(), checks: (html.match(/lucide-check/g) || []).length };
}
process.stdout.write(JSON.stringify(out));
"""


@pytest.fixture(scope="module")
def rendered():
    p = subprocess.run(["node", "-e", NODE_SCRIPT, FE], capture_output=True, text=True, timeout=120, encoding="utf-8")
    assert p.returncode == 0, p.stderr[:800]
    return json.loads(p.stdout)


@pytest.mark.parametrize("i", ["0", "1", "2", "3", "4"])
def test_no_step_is_shown_as_done(rendered, i):
    r = rendered[i]
    assert "완료" not in r["text"] and r["checks"] == 0, r
    assert "확인 중" not in r["text"] and "집계 중" not in r["text"]          # 진행 중 문구도 순서를 단정하지 않는다


def test_all_items_listed_the_same_at_every_step_and_elapsed_time_shown(rendered):
    texts = {k: v["text"] for k, v in rendered.items()}
    assert len(set(texts.values())) == 1                                      # 시간(scanStep)에 따라 화면이 달라지지 않는다
    t = texts["0"]
    for item in ("네이버 검색 순위 확인", "ChatGPT에 손님처럼 50번 질문", "업종 키워드 분석", "경쟁 가게 블로그 건수 집계", "결과 정리"):
        assert item in t, item
    assert "경과 시간" in t and "0:00" in t and "이번 측정에 포함되는 항목" in t


# ── /quick(간이 진단)도 같은 규칙 — 실제 노출되는 공개 페이지(사이트맵 등록) ─────────────────────────────
def _quick_source():
    p = os.path.join(FE, "app", "(public)", "quick", "page.tsx")
    return open(p, encoding="utf-8").read()


def test_quick_page_has_no_timer_driven_progress():
    src = _quick_source()
    scanning = src[src.index('step === "scanning"'):src.index('step === "result"')]
    assert "scanStep" not in src and "SCAN_STEPS" not in src and "stepInterval" not in src
    assert "<svg" not in scanning                                    # 항목별 ✓ 표시 없음
    assert "width: `${" not in scanning                              # 시간으로 채우는 진행바 없음
    assert "경과 시간" in scanning and "이번 측정에 포함되는 항목" in scanning


def test_quick_page_copy_has_no_duplicate_badge_or_certain_effect():
    src = _quick_source()
    assert src.count("</span> 무료\n") == 1                          # '✓ 무료'가 두 번 나오던 것
    assert "AI 노출이 개선됩니다" not in src
