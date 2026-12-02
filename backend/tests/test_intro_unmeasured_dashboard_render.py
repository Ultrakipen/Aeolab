"""대시보드 소개글·소식 '읽지 못함'(확인 전) 처리 — ScoreEvidenceCard·DualTrackCard (2026-12-02, 2단계 후속).

점검이 읽지 못한 항목을 "소개글 없음 — 개선 필요"·"소개글 작성"·"최근 90일 내 소식 없음"으로 말하지 않는다.
실제 컴포넌트를 변환해 렌더하고, 사실로 읽은 경우(있음·없음)는 그대로 나오는지 함께 확인한다.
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
const Card = require(path.join(fe, 'components', 'dashboard', 'ScoreEvidenceCard.tsx')).default;
const dual = require(path.join(fe, 'components', 'dashboard', 'DualTrackCard.tsx'));
const Seo = require(path.join(fe, 'components', 'dashboard', 'NaverSeoBaseCard.tsx')).default;
const cases = JSON.parse(fs.readFileSync(0, 'utf8'));
const text = (el) => renderToStaticMarkup(el).replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
const out = { card: [], tip: [], act: [], seo: [] };
const v31 = { user_group: 'ACTIVE', model_version: 'v3.1', weights: {}, items: { smart_place_completeness: { score: 20, measured: true } } };
for (const c of cases.card) {
  const base = { breakdown: c.v31 ? { track1_detail: v31 } : { smart_place_completeness: 20 }, naverResult: null, kakaoResult: null, topMissingKeywords: [], isKeywordEstimated: false,
    track1Score: 40, track2Score: 40, naverWeight: 0.6, allPlatformResults: {}, hasSmartPlace: true };
  out.card.push(text(React.createElement(Card, { ...base, hasRecentPost: c.post, hasIntro: c.intro })));
}
for (const c of cases.sp) {
  out.tip.push(dual.buildTrack1Tip('restaurant', c));
  out.act.push(dual.getImmediateAction(c));
}
for (const c of cases.seo) out.seo.push(text(React.createElement(Seo, { reviewCount: c.reviews, hasIntro: true, hasRecentPost: true, hasReservation: null, photoCount: null, blogMentionCount: 3, eligibility: 'active', naverPlaceId: c.pid })));
process.stdout.write(JSON.stringify(out));
"""

CARD = [
    {"v31": False, "post": None, "intro": None},      # 0: 둘 다 확인 전
    {"v31": False, "post": False, "intro": False},    # 1: 둘 다 읽고 없음
    {"v31": False, "post": True, "intro": True},      # 2: 둘 다 있음
    {"v31": True, "post": None, "intro": None},       # 3
    {"v31": True, "post": False, "intro": False},     # 4
    {"v31": False, "post": True, "intro": None},      # 5: 소식 있음 + 소개글 확인 전
    {"v31": False, "post": True, "intro": False},     # 6: 소식 있음 + 소개글 없음
]
SP = [
    {"hasFaq": True, "hasIntro": False, "introUnmeasured": True, "hasRecentPost": True, "hasWebsite": True},    # 0: 소개글 확인 전
    {"hasFaq": True, "hasIntro": False, "introUnmeasured": False, "hasRecentPost": True, "hasWebsite": True},   # 1: 소개글 없음(읽음)
    {"hasFaq": True, "hasIntro": True, "hasRecentPost": None, "hasWebsite": True},                              # 2: 소식 확인 전
    {"hasFaq": True, "hasIntro": True, "hasRecentPost": False, "hasWebsite": True},                             # 3: 소식 없음(읽음)
    {"hasFaq": True, "hasIntro": True, "hasRecentPost": True, "hasWebsite": True},                              # 4: 모두 있음
]

SEO = [
    {"reviews": 0, "pid": ""},          # 0: 플레이스 ID 없음 + 리뷰 0 = 기본값
    {"reviews": 0, "pid": None},        # 1
    {"reviews": 0, "pid": "123456"},    # 2: 플레이스 ID 있음 + 리뷰 0 = 실측 0건
    {"reviews": 7, "pid": ""},          # 3: 값이 있으면 그대로
    {"reviews": 25, "pid": "123456"},   # 4
]


@pytest.fixture(scope="module")
def out():
    if shutil.which("node") is None or not all(os.path.isdir(os.path.join(FE, "node_modules", m)) for m in ("typescript", "react", "react-dom", "lucide-react")):
        pytest.skip("node 또는 frontend/node_modules 없음")
    p = subprocess.run(["node", "-e", NODE, FE], input=json.dumps({"card": CARD, "sp": SP, "seo": SEO}), capture_output=True, text=True, timeout=120, encoding="utf-8")
    assert p.returncode == 0, p.stderr[:900]
    return json.loads(p.stdout)


def test_evidence_card_unread_items_are_unknown_not_missing(out):
    for i in (0, 3):
        h = out["card"][i]
        assert "소식 — 확인 전" in h and "소개글 — 확인 전" in h, i
        assert "소개글 없음" not in h and "소식 없음" not in h, i


def test_evidence_card_confirmed_facts_are_unchanged(out):
    h = out["card"][1]
    assert "소개글 없음" in h and "최근 90일 내 소식 없음" in h and "확인 전" not in h
    assert "소개글 추가" not in out["card"][0] and "소식 업데이트" not in out["card"][0]          # 확인 전 항목에 작성을 시키지 않는다
    assert "소식·소개글 직접 확인" in out["card"][0]
    assert "소개글 추가" in out["card"][6] and "확인 전" not in out["card"][6]                    # 소식 있음 + 소개글 없음은 기존대로
    assert "소개글 있음" in out["card"][2] or "3항목 모두 완료" in out["card"][2]


def test_evidence_card_partial_unknown(out):
    h = out["card"][5]
    assert "소개글 — 확인 전" in h and "소개글 없음" not in h and "소식 등록됨" in h
    assert "소개글 추가" not in h and "소식·소개글 직접 확인" in h                                   # 확인 전 항목에 작성을 시키지 않는다


def test_track1_tip_does_not_tell_owner_to_write_what_may_exist(out):
    assert "소개글 작성 여부 확인" in out["tip"][0] and "소개글 작성 +" not in out["tip"][0] and not out["tip"][0].endswith("소개글 작성")
    assert "소식 작성 여부 확인" in out["tip"][2]
    assert "소개글 작성" in out["tip"][1] and "확인" not in out["tip"][1]                         # 읽고 없음 → 기존대로
    assert "소식 업데이트" in out["tip"][3]


def test_immediate_action_asks_to_check_when_unread(out):
    assert "직접 확인" in out["act"][0] and "소개글 작성 (10분)" not in out["act"][0]
    assert "직접 확인" in out["act"][2]
    assert "소개글 작성 (10분)" in out["act"][1]
    assert "소식 탭 -> 이번 주" in out["act"][3]
    assert "리뷰 5개" in out["act"][4]


def test_seo_card_review_zero_without_place_id_is_unknown(out):
    for i in (0, 1):
        assert "리뷰 수 (확인 전" in out["seo"][i] and "리뷰 0개" not in out["seo"][i], i
        assert "– 리뷰 수 (확인 전" in out["seo"][i] and "! 리뷰 수" not in out["seo"][i], i      # 경고(!)가 아니라 확인 전(–) 표시


def test_seo_card_measured_review_counts_are_unchanged(out):
    assert "리뷰 0개 (10개 목표)" in out["seo"][2]          # 플레이스 ID가 있으면 0건은 실측(10-28 결정 유지)
    assert "! 리뷰 0개" in out["seo"][2]
    assert "리뷰 7개 (10개 목표)" in out["seo"][3]
    assert "리뷰 25개" in out["seo"][4] and "확인 전" not in out["seo"][4]
