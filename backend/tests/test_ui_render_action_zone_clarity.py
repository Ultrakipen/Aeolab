"""대시보드 첫 화면 정리(2026-12-10)를 실제 렌더 결과로 확인한다.

1) 오늘 할 일이 한 가지로 읽혀야 한다 — 목록의 첫 항목에 '오늘 먼저'가 붙고, 경쟁 대비 부족 영역(참고) 박스는 목록 뒤에 온다.
   (이전: 호박색 박스가 먼저 나와 '블로그 보강', 목록은 '리뷰 확보'를 1순위로 말했다.)
2) 오래된 측정의 순위("경쟁 N곳 중 M위")는 14일이 넘으면 제목처럼 굵게 말하지 않고 기준일을 붙인다(72일 전 값이 제목 아래 굵게 보였다).
3) 콘텐츠 도구 진입점은 해당 구역이 화면에 있을 때만 쓴다(서버 렌더 시점에는 없으므로 그려지지 않아야 한다).
test_ui_render_hero_stale_claims.py와 같은 방식(서버 렌더링). Node·frontend/node_modules가 없는 환경에서는 건너뛴다.
"""
import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timedelta, timezone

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
const Hero = require(path.join(fe, 'components', 'dashboard', 'DashboardHeroCard.tsx')).default;
const Mission = require(path.join(fe, 'components', 'dashboard', 'DailyMissionCard.tsx')).default;
const text = (html) => html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
const cases = JSON.parse(fs.readFileSync(0, 'utf8'));
const out = {};
for (const c of cases) {
  const el = c.kind === 'hero' ? React.createElement(Hero, c.props) : React.createElement(Mission, c.props);
  const html = renderToStaticMarkup(el);
  out[c.name] = { text: text(html), html };
}
process.stdout.write(JSON.stringify(out));
"""


def _iso(days_ago: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat()


def _hero(name, days_ago, eligibility="active"):
    return {"kind": "hero", "name": name, "props": {
        "unifiedScore": 50, "track1Score": 50, "scoreChangeDiff": None, "briefingEligibility": eligibility,
        "naverInBriefing": False, "scannedAt": _iso(days_ago), "lastScannedLabel": f"{days_ago}일 전",
        "myRankInList": 1, "totalCompetitors": 6,
    }}


TASKS = [
    {"no": 1, "title": "오늘 바로", "desc": "'소수정예' 키워드 리뷰 확보", "time": "5분", "link": "/guide"},
    {"no": 2, "title": "이번 주", "desc": "스마트플레이스 '소식' 탭에 새 공지를 등록하세요", "time": "15분", "link": "/guide"},
]


def _mission(name, tasks, guide_note=None):
    return {"kind": "mission", "name": name, "props": {
        "bizId": "b1", "token": "t", "todayTasks": tasks, "actionCopyText": None, "topMissingKeyword": None,
        "guideNote": guide_note,
    }}


@pytest.fixture(scope="module")
def rendered():
    cases = [
        _hero("fresh", 1), _hero("old", 72), _hero("edge13", 13), _hero("edge14", 14),
        _hero("old_inactive", 72, "inactive"),
        _mission("tasks", TASKS), _mission("no_tasks", []),
        _mission("note", TASKS, "할 일 중 일부는 11월 20일(21일 전)에 만든 개선 가이드 기준이에요. 그 사이 바뀐 점은 반영되지 않았을 수 있어요."),
    ]
    p = subprocess.run(["node", "-e", NODE_SCRIPT, FE], input=json.dumps(cases), capture_output=True, text=True, encoding="utf-8", timeout=180, cwd=FE)
    assert p.returncode == 0, p.stderr[-800:]
    return json.loads(p.stdout)


def _evidence_p(html: str):
    m = re.search(r'<p class="([^"]*)">([^<]*경쟁사 6곳 중 1위[^<]*)</p>', html)
    return m.groups() if m else None


def test_fresh_rank_headline_stays_bold_without_date(rendered):
    cls, txt = _evidence_p(rendered["fresh"]["html"])
    assert "font-bold" in cls and "기준" not in txt


def test_old_rank_is_not_bold_and_carries_the_measurement_date(rendered):
    cls, txt = _evidence_p(rendered["old"]["html"])
    assert "font-bold" not in cls
    assert re.search(r"\d{1,2}월 \d{1,2}일 기준 · 경쟁사 6곳 중 1위", txt)


def test_stale_boundary_is_14_days(rendered):
    assert "font-bold" in _evidence_p(rendered["edge13"]["html"])[0]
    assert "font-bold" not in _evidence_p(rendered["edge14"]["html"])[0]


def test_old_rank_card_in_grid_also_carries_the_date(rendered):
    t = rendered["old_inactive"]["text"]
    assert re.search(r"경쟁 6곳 중 1위 · \d{1,2}월 \d{1,2}일 기준", t)


def test_first_task_is_marked_first_and_only_once(rendered):
    t = rendered["tasks"]["text"]
    assert t.count("오늘 먼저") == 1
    assert t.index("오늘 먼저") < t.index("소수정예") < t.index("새 공지를 등록하세요")


def test_reason_box_comes_after_the_task_list_when_tasks_exist(rendered):
    # 서버 렌더에서는 측정 중(스켈레톤) 상태 — 위치만 확인한다: 목록 뒤, 같은 카드 안.
    html = rendered["tasks"]["html"]
    assert html.index("animate-pulse") > html.index("새 공지를 등록하세요")


def test_reason_box_stays_on_top_when_there_are_no_tasks(rendered):
    assert "animate-pulse" in rendered["no_tasks"]["html"] and "오늘 먼저" not in rendered["no_tasks"]["text"]


def test_content_tool_entry_is_not_drawn_without_the_section(rendered):
    assert "소개글·톡톡 메뉴 초안 열기" not in rendered["tasks"]["text"]


def test_no_competing_action_sentence_in_reason_box():
    # 행동 문장(action)을 박스에 다시 그리지 않는다 — '참고' 박스는 영역(reason)과 이동 링크만 보여 준다.
    src = open(os.path.join(FE, "components", "dashboard", "DailyMissionCard.tsx"), encoding="utf-8").read()
    block = src[src.index("const reasonBlock"):src.index("if (!hasReasonSection")]
    assert "msg.action" not in block and "참고 · 개선 여지가 큰 영역" in block


def test_content_tool_entry_requires_a_plan_that_can_use_it():
    # 무료 플랜은 콘텐츠 생성 구역이 잠겨 있다(planFaqLimit 무료=0, 2026-12-10 로컬 로그인 확인: "Free 플랜은 사용할 수 없습니다").
    # 잠긴 도구를 '초안 열기'로 안내하지 않도록, 진입 줄은 플랜 조건을 함께 확인한다.
    card = open(os.path.join(FE, "components", "dashboard", "DailyMissionCard.tsx"), encoding="utf-8").read()
    zone = open(os.path.join(FE, "app", "(dashboard)", "dashboard", "sections", "DashboardActionZone.tsx"), encoding="utf-8").read()
    assert "hasContentSection && contentToolsAvailable &&" in card
    assert 'contentToolsAvailable={plan !== "free"}' in zone


# ── 낡은 "이번 달 목표"와 빈 "이번 주 액션" 구역 (2026-12-10, 로컬 로그인 화면에서 발견) ──────────────────────────────
GOAL_NODE = r"""
const fs = require('fs'), path = require('path');
const fe = process.argv[1];
const ts = require(path.join(fe, 'node_modules', 'typescript'));
const src = fs.readFileSync(path.join(fe, 'lib', 'guideGoal.ts'), 'utf8');
const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText;
const m = { exports: {} }; new Function('module', 'exports', js)(m, m.exports);
const { freshGuideGoal } = m.exports;
const now = Date.parse('2026-12-10T00:00:00Z');
const day = (n) => new Date(now - n * 86400000).toISOString();
const G = '2026년 11월 기준으로 한 달 후…';
process.stdout.write(JSON.stringify({
  fresh: freshGuideGoal(G, day(3), now),
  edge30: freshGuideGoal(G, day(30), now),
  edge31: freshGuideGoal(G, day(31), now),
  old: freshGuideGoal(G, day(42), now),
  noDate: freshGuideGoal(G, null, now),
  badDate: freshGuideGoal(G, 'not-a-date', now),
  empty: freshGuideGoal('', day(1), now),
  nullGoal: freshGuideGoal(null, day(1), now),
}));
"""


def test_old_guide_goal_is_not_shown_as_this_months_goal():
    p = subprocess.run(["node", "-e", GOAL_NODE, FE], capture_output=True, text=True, encoding="utf-8", timeout=60, cwd=FE)
    assert p.returncode == 0, p.stderr[-600:]
    r = json.loads(p.stdout)
    assert r["fresh"] and r["edge30"]            # 30일까지는 보여 준다
    assert r["edge31"] is None and r["old"] is None   # 그보다 오래되면 숨긴다(42일 전 = 11월 문장이 12월에 보이던 경우)
    assert r["noDate"] and r["badDate"]          # 생성 시각을 모르면 없는 근거로 숨기지 않는다
    assert r["empty"] is None and r["nullGoal"] is None


def test_dashboard_page_uses_the_freshness_rule_and_selects_generated_at():
    page = open(os.path.join(FE, "app", "(dashboard)", "dashboard", "page.tsx"), encoding="utf-8").read()
    assert 'select("priority_json, next_month_goal, tools_json, generated_at")' in page
    assert "freshGuideGoal(guideData?.next_month_goal, guideData?.generated_at)" in page
    assert "const actionCardMonth = guideData?.next_month_goal" not in page


def test_week_action_header_is_drawn_only_together_with_its_card():
    zone = open(os.path.join(FE, "app", "(dashboard)", "dashboard", "sections", "DashboardActionZone.tsx"), encoding="utf-8").read()
    card = open(os.path.join(FE, "components", "dashboard", "Day7ActionCard.tsx"), encoding="utf-8").read()
    # 제목은 Day7ActionCard의 header로만 넘기고, 카드 밖(형제)으로 단독 렌더하지 않는다.
    assert zone.count('label="이번 주 액션"') == 1
    i = zone.index('label="이번 주 액션"')
    assert zone.rfind("<Day7ActionCard", 0, i) > zone.rfind("</Day7ActionCard", 0, i)  # 제목이 <Day7ActionCard …header={…}> 안에 있다
    assert "header={" in zone[zone.rfind("<Day7ActionCard", 0, i):i]
    # 카드는 숨김/로딩/데이터 없음이면 null — header는 그 아래 최종 return에서만 그려진다
    last_return = card.rindex("return (")
    assert "{header}" in card[last_return:] and "{header}" not in card[:last_return]
    assert card.index("if (hidden) return null;") < last_return


def test_period_guidance_is_kept_and_stated_as_not_a_promise():
    # 12-10 1차 정리에서 기간 안내(수개월·2~4주)를 지웠다가 복원 — 정보는 두되 약속이 아님을 함께 쓴다.
    ns = open(os.path.join(FE, "components", "trial", "NaverStatusSection.tsx"), encoding="utf-8").read()
    assert "블로그는 수개월, 소개글 키워드는 2~4주 정도 걸릴 수 있어요 — 기간은 약속할 수 없습니다" in ns
    card = open(os.path.join(FE, "components", "dashboard", "DailyMissionCard.tsx"), encoding="utf-8").read()
    assert "Gemini는 2~4주, ChatGPT는 수개월~1년 정도 걸릴 수 있어요. 기간은 약속할 수 없습니다." in card
    block = card[card.index("const reasonBlock"):card.index("if (!hasReasonSection")]
    assert "msg.period" in block and "msg.action" not in block   # 기간만 덧붙이고 행동 문장은 다시 넣지 않는다


# ── 오래된 가이드 안내 (2026-12-11) ──────────────────────────────────────────────────────────────
NOTE_NODE = r"""
const fs = require('fs'), path = require('path');
const fe = process.argv[1];
const ts = require(path.join(fe, 'node_modules', 'typescript'));
const src = fs.readFileSync(path.join(fe, 'lib', 'guideGoal.ts'), 'utf8');
const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText;
const m = { exports: {} }; new Function('module', 'exports', js)(m, m.exports);
const { guideAgeNote } = m.exports;
const now = Date.parse('2026-12-10T12:00:00Z');
const day = (n) => new Date(now - n * 86400000).toISOString();
process.stdout.write(JSON.stringify({
  d3: guideAgeNote(day(3), now), d13: guideAgeNote(day(13), now), d14: guideAgeNote(day(14), now),
  d42: guideAgeNote(day(42), now), none: guideAgeNote(null, now), bad: guideAgeNote('x', now),
}));
"""


def test_guide_age_note_starts_at_14_days_and_is_silent_when_unknown():
    p = subprocess.run(["node", "-e", NOTE_NODE, FE], capture_output=True, text=True, encoding="utf-8", timeout=60, cwd=FE)
    assert p.returncode == 0, p.stderr[-600:]
    r = json.loads(p.stdout)
    assert r["d3"] is None and r["d13"] is None          # 최근 가이드에는 아무 말도 하지 않는다
    assert r["d14"] and "14일 전" in r["d14"]
    assert r["d42"] and "42일 전" in r["d42"] and "반영되지 않았을 수 있어요" in r["d42"]
    assert r["none"] is None and r["bad"] is None        # 생성 시각을 모르면 근거 없이 말하지 않는다


def test_guide_note_is_drawn_after_task_list_and_only_when_given(rendered):
    t = rendered["note"]["text"]
    assert "11월 20일(21일 전)에 만든 개선 가이드 기준이에요" in t
    assert t.index("오늘 먼저") < t.index("개선 가이드 기준이에요")   # 목록 아래
    assert "개선 가이드 기준이에요" not in rendered["tasks"]["text"]    # 안내가 없으면 그리지 않는다
    assert "개선 가이드 기준이에요" not in rendered["no_tasks"]["text"]


def test_guide_note_is_wired_from_page_to_card():
    page = open(os.path.join(FE, "app", "(dashboard)", "dashboard", "page.tsx"), encoding="utf-8").read()
    zone = open(os.path.join(FE, "app", "(dashboard)", "dashboard", "sections", "DashboardActionZone.tsx"), encoding="utf-8").read()
    assert "guideAgeNote(guideData?.generated_at)" in page and "guideNote={guideNote}" in page
    assert "guideNote={guideNote}" in zone
