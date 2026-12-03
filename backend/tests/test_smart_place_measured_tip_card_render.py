"""측정값("점검 기준 N/N")이 실제 DualTrackCard 렌더 결과에 나오는지 확인 (2026-12-03).

배경: `test_smart_place_measured.py`는 `buildTrack1Tip` 함수만 확인한다. 라이브 확인(홍뮤직스튜디오작곡교습소, 플레이스형 비대상 업종)에서
"(12/3 점검 기준)" 문구가 화면에 없었는데, 코드상 비대상(inactive) 업종은 `buildTrack1Tip` 대신 업종별 고정 팁을 쓰기 때문이다(`DualTrackCard.tsx:454-456`).
이 시험은 (1) ACTIVE 업종에서는 카드 렌더 결과에 날짜가 실제로 나오고, (2) 비대상 업종의 현재 동작(날짜 미표시)을 문서화한다.
(2)는 결함이라는 판정이 아니라 '현재 동작의 고정'이다 — 비대상 업종에도 날짜를 붙이기로 하면 이 시험의 해당 단언을 함께 바꾼다.
test_dualtrack_card_badge_render.py와 같은 방식(실제 .tsx를 변환해 react-dom/server로 그림). Node·frontend/node_modules가 없으면 건너뛴다.
"""
import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FE = os.path.join(ROOT, "frontend")

pytestmark = pytest.mark.skipif(
    shutil.which("node") is None or not all(os.path.isdir(os.path.join(FE, "node_modules", m)) for m in ("typescript", "react", "react-dom", "lucide-react", "next")),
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
const Card = require(path.join(fe, 'components', 'dashboard', 'DualTrackCard.tsx')).default;
const text = (html) => html.replace(/<[^>]+>/g, ' ').replace(/&amp;/g, '&').replace(/\s+/g, ' ').trim();
const cases = JSON.parse(fs.readFileSync(0, 'utf8'));
const out = {};
for (const c of cases) {
  const base = { track1Score: 35, track2Score: 33.5, naverWeight: 0.8, globalWeight: 0.2, unifiedScore: 34.6, category: 'restaurant', growthStage: 'stability', growthStageLabel: '보강 단계', eligibility: 'active' };
  const html = renderToStaticMarkup(React.createElement(Card, Object.assign({}, base, c.props)));
  out[c.id] = text(html);
}
process.stdout.write(JSON.stringify(out));
"""

# 홍뮤직스튜디오작곡교습소 실측값(2026-12-03 09:02 KST): 소개글 있음·소식 없음
MEASURED_AT = "2026-12-03T00:02:29.082860+00:00"


def _sp(**kw):
    base = {"hasFaq": False, "hasIntro": True, "hasRecentPost": False, "hasWebsite": False, "measuredAt": MEASURED_AT}
    base.update(kw)
    return base


CASES = [
    {"id": "active_measured", "props": {"smartPlaceStatus": _sp()}},
    {"id": "active_not_measured", "props": {"smartPlaceStatus": _sp(measuredAt=None)}},
    {"id": "active_unreadable_date", "props": {"smartPlaceStatus": _sp(measuredAt="not-a-date")}},
    {"id": "active_veryLow_measured", "props": {"track1Score": 25, "smartPlaceStatus": _sp()}},
    {"id": "active_strong_measured", "props": {"track1Score": 55, "smartPlaceStatus": _sp()}},
    {"id": "inactive_measured", "props": {"eligibility": "inactive", "category": "music_studio", "smartPlaceStatus": _sp()}},
]


@pytest.fixture(scope="module")
def rendered():
    p = subprocess.run(["node", "-e", NODE_SCRIPT, FE], input=json.dumps(CASES), capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert p.returncode == 0, p.stderr[-1500:]
    return json.loads(p.stdout)


TIP = "스마트플레이스 소개글 Q&A 추가 + 소식 업데이트 (12/3 점검 기준)"   # 소개글은 측정으로 있음 → 작성하라고 하지 않는다


def test_active_weak_card_shows_when_the_measured_value_was_taken(rendered):
    assert TIP in rendered["active_measured"]          # KST 날짜(UTC 00:02 → 09:02 KST, 같은 날)


def test_active_very_low_card_also_shows_it(rendered):
    assert TIP in rendered["active_veryLow_measured"]


def test_tip_box_is_not_drawn_at_all_when_track1_is_40_or_more(rendered):
    # 현재 동작 고정: "지금 할 것" 박스는 트랙1 < 40일 때만 그려진다(DualTrackCard.tsx:429) — 점수가 높으면 측정값이 있어도 날짜 문구가 없다.
    assert "점검 기준" not in rendered["active_strong_measured"]


def test_active_card_adds_no_date_without_a_measured_time(rendered):
    assert "점검 기준" not in rendered["active_not_measured"]       # 측정값을 쓰지 않았으면 날짜를 지어내지 않는다
    assert "점검 기준" not in rendered["active_unreadable_date"]    # 읽을 수 없는 시각도 날짜로 쓰지 않는다


def test_inactive_card_currently_shows_no_measured_date(rendered):
    # 현재 동작 고정(결함 판정 아님): 비대상 업종은 업종별 고정 팁을 써서 측정 날짜 문구가 없다 (DualTrackCard.tsx:454-456).
    assert "점검 기준" not in rendered["inactive_measured"]
