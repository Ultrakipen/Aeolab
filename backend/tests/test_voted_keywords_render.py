"""방문자가 꼽은 장점 — 화면 표시 규칙 (2026-12-02). 실제 컴포넌트를 변환해 렌더한다."""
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
const v = require(path.join(fe, 'components', 'competitors', 'VotedKeywords.tsx'));
const Card = require(path.join(fe, 'components', 'competitors', 'CompetitorPlaceCard.tsx')).CompetitorPlaceCard;
const cases = JSON.parse(fs.readFileSync(0, 'utf8'));
const text = (el) => renderToStaticMarkup(el).replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
const out = { block: cases.block.map((raw) => text(React.createElement(v.VotedKeywordsBlock, { raw }))), view: cases.block.map((raw) => v.votedKeywordsView(raw)), card: [] };
for (const c of cases.card) {
  const competitor = { id: 'c1', business_id: 'b', name: '경쟁', is_active: true, place_review_count: 30, place_avg_rating: 4.5, place_has_intro: true, place_has_menu: true, place_has_recent_post: true,
    place_has_faq: false, naver_place_id: '1', place_synced_at: c.synced ? '2026-12-01T00:00:00Z' : null, review_voted_keywords: c.raw };
  out.card.push(text(React.createElement(Card, { competitor, myReviewCount: 10, myAvgRating: 4.2, onSyncRequest: () => {}, accessToken: 't', canViewStartup: true })));
}
process.stdout.write(JSON.stringify(out));
"""

MASSAGE = {"items": [{"keyword": "친절해요", "count": 446}, {"keyword": "맞춤 케어를 잘해줘요", "count": 384}, {"keyword": "시술이 꼼꼼해요", "count": 322}],
           "votes": 594, "participants": 556, "measured_at": "2026-12-02T05:00:00+00:00"}
STUDIO = {"items": [{"keyword": "시설이 깔끔해요", "count": 39}, {"keyword": "가격이 합리적이에요", "count": 21}], "votes": 55, "participants": 47, "measured_at": "2026-12-02T05:00:00+00:00"}
BLOCKS = [MASSAGE, STUDIO, None, {}, {"items": []}, {"items": [{"keyword": "", "count": 5}, {"keyword": "음수", "count": -3}, {"keyword": "문자", "count": "7"}]},
          {"items": [{"keyword": "친절해요", "count": 12}]}]
CARDS = [{"synced": True, "raw": MASSAGE}, {"synced": False, "raw": MASSAGE}, {"synced": True, "raw": None}]


@pytest.fixture(scope="module")
def out():
    if shutil.which("node") is None or not all(os.path.isdir(os.path.join(FE, "node_modules", m)) for m in ("typescript", "react", "react-dom", "lucide-react")):
        pytest.skip("node 또는 frontend/node_modules 없음")
    p = subprocess.run(["node", "-e", NODE, FE], input=json.dumps({"block": BLOCKS, "card": CARDS}), capture_output=True, text=True, timeout=120, encoding="utf-8")
    assert p.returncode == 0, p.stderr[:900]
    return json.loads(p.stdout)


def test_items_counts_and_participants_are_shown(out):
    h = out["block"][0]
    assert "방문자가 꼽은 장점" in h and "참여 556명" in h
    assert "친절해요" in h and "446명" in h and "맞춤 케어를 잘해줘요" in h and "384명" in h
    assert "12/2 측정" in h and "측정 시점에 따라 달라질 수 있습니다" in h
    assert "참고용" not in h                                          # 556명이면 참고용 표시 없음


def test_small_sample_is_marked_reference_only(out):
    assert "참여 47명" in out["block"][1] and "참여 인원이 적어 참고용입니다" in out["block"][1]


def test_unreadable_values_render_nothing(out):
    for i in (2, 3, 4, 5):
        assert out["block"][i] == "", i                              # 읽지 못했거나 쓸 수 없는 값은 아무것도 안 보여준다(없다고 말하지 않음)
        assert out["view"][i] is None, i


def test_unknown_participants_is_not_called_small(out):
    h = out["block"][6]
    assert "참여 인원 확인 전" in h and "참고용" not in h and "12명" in h


def test_card_shows_it_only_for_a_synced_competitor_with_data(out):
    assert "방문자가 꼽은 장점" in out["card"][0] and "친절해요" in out["card"][0]
    assert "방문자가 꼽은 장점" not in out["card"][1]                    # 수집 전 경쟁사는 표시하지 않는다
    assert "방문자가 꼽은 장점" not in out["card"][2]                    # 값이 없으면 표시하지 않는다
