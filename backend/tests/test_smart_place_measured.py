"""스마트플레이스 측정값 전용 저장(businesses.smart_place_measured, 2026-12-03).

점검 카드·수동 측정이 '읽는 데 성공한 항목'만 측정 시각과 함께 저장하고, 대시보드는 스캔에 점검 결과가 없을 때
그 값이 기간 안이면 측정값으로 인정한다 — 측정으로 확인된 "없음"이 영원히 '확인 전'으로 남지 않게.
읽지 못한 항목·기간 밖·미래 시각·옛 시각은 여전히 '확인 전'이다.
"""
import asyncio
import json
import os
import shutil
import subprocess
from datetime import datetime, timezone

import pytest

from services import smart_place_measured as spm

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FE = os.path.join(ROOT, "frontend")
NOW = datetime(2026, 12, 3, 0, 10, tzinfo=timezone.utc)


# ── 백엔드: 무엇을 저장하는가 ───────────────────────────────────────────────
def test_only_measured_items_are_stored():
    raw = {"has_intro": True, "intro_measured": True, "has_recent_post": False, "recent_post_measured": True}
    m = spm.build_smart_place_measured(raw, NOW)
    assert m == {"measured_at": NOW.isoformat(), "has_intro": True, "has_recent_post": False}


def test_unread_items_are_left_out_not_false():
    # 소식을 못 읽음 — False 로 저장하면 "없음"으로 단정된다
    raw = {"has_intro": True, "intro_measured": True, "has_recent_post": False, "recent_post_measured": False}
    m = spm.build_smart_place_measured(raw, NOW)
    assert "has_recent_post" not in m and m["has_intro"] is True


@pytest.mark.parametrize("raw", [
    None, {}, {"error": "ip_blocked"},
    {"has_intro": True, "has_recent_post": True},                       # 표시 플래그가 없으면 읽은 것으로 보지 않는다
    {"has_intro": False, "intro_measured": None, "has_recent_post": False, "recent_post_measured": False},
])
def test_nothing_measured_means_nothing_stored(raw):
    assert spm.build_smart_place_measured(raw, NOW) is None


class _Q:
    def __init__(self, log, fail=False):
        self.log, self.fail = log, fail

    def table(self, _):
        return self

    def update(self, payload):
        self.log.append(payload)
        return self

    def eq(self, *_):
        return self


def _run(raw, fail=False):
    log = []

    async def execute(q):
        if fail:
            raise RuntimeError("column does not exist")
        return None

    ok = asyncio.run(spm.save_smart_place_measured(_Q(log), execute, "b1", raw))
    return ok, log


def test_save_writes_only_the_new_column():
    ok, log = _run({"has_intro": True, "intro_measured": True})
    assert ok and list(log[0].keys()) == ["smart_place_measured"]


def test_save_skips_when_nothing_measured_so_old_value_is_kept():
    ok, log = _run({"has_intro": False, "intro_measured": False, "has_recent_post": False, "recent_post_measured": False})
    assert not ok and log == []


def test_save_failure_does_not_raise():
    ok, _ = _run({"has_intro": True, "intro_measured": True}, fail=True)
    assert ok is False


def test_three_save_points_call_the_helper():
    for rel, n in (("routers/report.py", 1), ("routers/scan.py", 2)):
        src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), rel), encoding="utf-8").read()
        assert src.count("save_smart_place_measured(") == n, rel


# ── 프런트: 화면이 언제 측정값으로 인정하는가 ────────────────────────────────
NODE = r"""
const fs = require('fs'), path = require('path'), Module = require('module');
const fe = process.argv[1];
const ts = require(path.join(fe, 'node_modules', 'typescript'));
const load = (m, f) => m._compile(ts.transpileModule(fs.readFileSync(f, 'utf8'), { fileName: f, compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true } }).outputText, f);
require.extensions['.ts'] = load; require.extensions['.tsx'] = load;
const orig = Module._resolveFilename;
Module._resolveFilename = function (r, p, ...rest) { if (r.startsWith('@/')) r = path.join(fe, r.slice(2)); return orig.call(this, r, p, ...rest); };
process.chdir(fe);
const h = require(path.join(fe, 'app', '(dashboard)', 'dashboard', 'sections', 'pageHelpers.ts'));
const dual = require(path.join(fe, 'components', 'dashboard', 'DualTrackCard.tsx'));
const cases = JSON.parse(fs.readFileSync(0, 'utf8'));
const out = cases.map((c) => {
  const st = h.buildSmartPlaceStatus(c.scan, c.biz, c.now);
  return { st, tip: dual.buildTrack1Tip('restaurant', st) };
});
process.stdout.write(JSON.stringify(out));
"""

NOW_MS = int(NOW.timestamp() * 1000)
DAY = 86_400_000


def iso(ms):
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat()


BASE = {"has_faq": True, "has_intro": False, "has_recent_post": False, "checklist_overrides": None}
NO_SCAN_RESULT = {"smart_place_completeness_result": None}
CASES = [
    # 0: 측정 성공 — 소식 없음·소개글 있음, 방금
    dict(scan=NO_SCAN_RESULT, biz={**BASE, "smart_place_measured": {"measured_at": iso(NOW_MS - 1000), "has_intro": True, "has_recent_post": False}}, now=NOW_MS),
    # 1: 측정 성공 — 소개글 없음
    dict(scan=NO_SCAN_RESULT, biz={**BASE, "smart_place_measured": {"measured_at": iso(NOW_MS - DAY), "has_intro": False, "has_recent_post": True}}, now=NOW_MS),
    # 2: 31일 전(기간 밖) — 다시 확인 전
    dict(scan=NO_SCAN_RESULT, biz={**BASE, "smart_place_measured": {"measured_at": iso(NOW_MS - 31 * DAY), "has_intro": False, "has_recent_post": False}}, now=NOW_MS),
    # 3: 미래 시각 — 믿지 않는다
    dict(scan=NO_SCAN_RESULT, biz={**BASE, "smart_place_measured": {"measured_at": iso(NOW_MS + DAY), "has_intro": False, "has_recent_post": False}}, now=NOW_MS),
    # 4: 시각 없음 / 읽을 수 없음
    dict(scan=NO_SCAN_RESULT, biz={**BASE, "smart_place_measured": {"has_intro": False, "has_recent_post": False}}, now=NOW_MS),
    dict(scan=NO_SCAN_RESULT, biz={**BASE, "smart_place_measured": {"measured_at": "not-a-date", "has_intro": False, "has_recent_post": False}}, now=NOW_MS),
    # 6: 소식만 읽음(소개글 키 없음) — 소개글은 확인 전 유지
    dict(scan=NO_SCAN_RESULT, biz={**BASE, "smart_place_measured": {"measured_at": iso(NOW_MS - 1000), "has_recent_post": False}}, now=NOW_MS),
    # 7: 저장값 없음(옛 사업장) — 기존 규칙 그대로 확인 전
    dict(scan=NO_SCAN_RESULT, biz={**BASE, "smart_place_measured": None}, now=NOW_MS),
    # 8: 스캔에 점검 결과가 있으면 그것이 우선(측정값 컬럼은 쓰지 않는다)
    dict(scan={"smart_place_completeness_result": {"has_intro": False, "intro_measured": True, "has_recent_post": True, "recent_post_measured": True}},
         biz={**BASE, "smart_place_measured": {"measured_at": iso(NOW_MS - 1000), "has_intro": True, "has_recent_post": False}}, now=NOW_MS),
]


@pytest.fixture(scope="module")
def out():
    if shutil.which("node") is None or not all(os.path.isdir(os.path.join(FE, "node_modules", m)) for m in ("typescript", "react")):
        pytest.skip("node 또는 frontend/node_modules 없음")
    p = subprocess.run(["node", "-e", NODE, FE], input=json.dumps(CASES), capture_output=True, text=True, timeout=120, encoding="utf-8")
    assert p.returncode == 0, p.stderr[:900]
    return json.loads(p.stdout)


def test_fresh_measured_none_is_stated_as_none(out):
    st = out[0]["st"]
    assert st["hasRecentPost"] is False            # 확인 전(null)이 아니라 측정된 "없음"
    assert st["hasIntro"] is True and not st["introUnmeasured"]
    assert st["measuredAt"]


def test_fresh_measured_intro_missing_is_stated_not_unknown(out):
    st = out[1]["st"]
    assert st["hasIntro"] is False and not st["introUnmeasured"]    # "작성 안 함"으로 말한다
    assert st["hasRecentPost"] is True


@pytest.mark.parametrize("i", [2, 3, 4, 5, 7])
def test_stale_future_or_untimed_value_is_not_trusted(out, i):
    st = out[i]["st"]
    assert st["hasRecentPost"] is None             # 여전히 확인 전
    assert st["introUnmeasured"] is True
    assert not st.get("measuredAt")


def test_only_read_item_is_trusted(out):
    st = out[6]["st"]
    assert st["hasRecentPost"] is False
    assert st["introUnmeasured"] is True           # 소개글 키가 없으면 모름 유지


def test_scan_result_takes_precedence(out):
    st = out[8]["st"]
    assert st["hasRecentPost"] is True and st["hasIntro"] is False   # 스캔 값
    assert not st.get("measuredAt")


def test_tip_tells_when_it_was_checked(out):
    assert "점검 기준" in out[0]["tip"]            # 소식 없음 → "…소식 업데이트 (12/3 점검 기준)"
    assert "12/3" in out[0]["tip"]
    assert "점검 기준" not in out[7]["tip"]        # 측정값을 쓰지 않았으면 날짜를 붙이지 않는다
