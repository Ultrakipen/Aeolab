"""경쟁사 비교표 화면 렌더 확인 (2026-12-02) — 실제 컴포넌트를 서버 렌더링한다.

입력은 서버의 새 계산 모듈(services/place_compare)이 만든 응답을 그대로 쓴다 — 지어낸 형식이 결함을 가리지 않게.
컴포넌트는 마운트 후 fetch 로 데이터를 받으므로, 첫 번째 useState(null) 에 그 응답을 미리 넣어 같은 화면을 그린다.
Node·frontend/node_modules 가 없으면 건너뛴다.
"""
import json
import os
import shutil
import subprocess
from datetime import datetime, timedelta, timezone

import pytest

from services.place_compare import build_competitor_values, build_my_values, compare, my_check_info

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
const origLoad = Module._load;
Module._load = function (request, ...rest) {
  if (request === '@/lib/supabase/client') return { getSafeSession: async () => null };
  return origLoad.call(this, request, ...rest);
};
process.chdir(fe);
const React = require(path.join(fe, 'node_modules', 'react'));
const { renderToStaticMarkup } = require(path.join(fe, 'node_modules', 'react-dom', 'server'));
const cases = JSON.parse(fs.readFileSync(0, 'utf8'));
const realUseState = React.useState;
let injected = null, first = true;
React.useState = function (init) {
  if (first && init === null) { first = false; return [injected, () => {}]; }   // 컴포넌트의 첫 useState(null) = data
  return realUseState(init);
};
const { PlaceCompareTable } = require(path.join(fe, 'components', 'dashboard', 'PlaceCompareTable.tsx'));
const out = {};
for (const [name, data] of Object.entries(cases)) {
  injected = data; first = true;
  const html = renderToStaticMarkup(React.createElement(PlaceCompareTable, { bizId: 'x', currentPlan: 'basic', authToken: 't' }));
  out[name] = html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
}
process.stdout.write(JSON.stringify(out));
"""

NOW = datetime(2026, 12, 2, tzinfo=timezone.utc)
NEVER = {"detail_synced_at": None, "naver_review_count": 0, "naver_avg_rating": 0.0, "has_faq": False, "has_intro": False,
         "has_recent_post": False, "has_menu": False, "naver_photo_count": 0, "blog_mention_count": 86}
SYNCED = {"detail_synced_at": "2026-11-30T00:00:00+00:00", "naver_review_count": 23, "naver_avg_rating": None, "has_faq": False,
          "has_intro": True, "has_recent_post": True, "has_menu": True, "naver_photo_count": 16, "blog_mention_count": 26}
SP = {"has_intro": True, "intro_measured": True, "has_recent_post": False, "recent_post_measured": True, "has_menu": True}
BIZ = {"review_count": 48, "avg_rating": 4.9, "blog_mention_count": 0, "has_intro": False, "has_recent_post": False}


def _response(checked_at):
    comps = [{"id": n, "name": n, "synced_at": r["detail_synced_at"], "data": build_competitor_values(r)} for n, r in (("Cafe A", SYNCED), ("Cafe B", NEVER))]
    out = compare(build_my_values(BIZ, SP, checked_at, NOW), comps)
    out.update(has_competitor_data=True, synced_at=SYNCED["detail_synced_at"], my_check=my_check_info(SP, checked_at, NOW))
    return out


@pytest.fixture(scope="module")
def pages():
    cases = {
        "fresh": _response((NOW - timedelta(days=3)).isoformat()),
        "stale": _response((NOW - timedelta(days=200)).isoformat()),
        "unknown": _response(None),
    }
    p = subprocess.run(["node", "-e", NODE_SCRIPT, FE], input=json.dumps(cases), capture_output=True, text=True, timeout=120, encoding="utf-8")
    assert p.returncode == 0, p.stderr[:800]
    return json.loads(p.stdout)


def test_unmeasured_values_are_shown_as_unknown_not_zero_or_cross(pages):
    t = pages["fresh"]
    assert "확인 전" in t and "아직 가져오지 못한 값이에요" in t
    assert "사진 수" not in t                                                  # 사진 수 행은 없다
    assert "Cafe B" in t and "86건" in t                                       # 미수집 경쟁사도 별도 경로로 확인된 블로그는 보인다


def test_strengths_are_summarised_with_how_many_competitors_were_compared(pages):
    t = pages["fresh"]
    assert "내 가게가 앞선 항목" in t and "리뷰 수" in t and "경쟁사 2곳 중 1곳과 비교" in t


def test_fresh_check_shows_no_staleness_notice_and_uses_the_measured_values(pages):
    t = pages["fresh"]
    assert "마지막으로 점검한 지" not in t and "언제 점검했는지 알 수 없어" not in t
    assert "최근 소식 개선 필요" in t                                           # 3일 전에 읽은 값은 그대로 판정에 쓴다


def test_stale_check_explains_why_and_stops_judging_from_old_values(pages):
    t = pages["stale"]
    assert "200일" in t and "확인 전" in t and "직접 체크해 둔 항목은 그대로 반영돼요" in t
    # 고정 안내문("평균과 '개선 필요' 판단에서 뺐어요")에도 같은 단어가 있어, 행 판정과 '지금 할 일'만 본다
    assert "최근 소식 개선 필요" not in t and "지금 할 일" not in t            # 오래된 점검 값으로 판정하지 않는다
    assert "소식 탭에 주 1회 이상 게시물을 올리세요" not in t


def test_unknown_check_time_is_explained_too(pages):
    t = pages["unknown"]
    assert "언제 점검했는지 알 수 없어" in t and "최근 소식 개선 필요" not in t and "지금 할 일" not in t
