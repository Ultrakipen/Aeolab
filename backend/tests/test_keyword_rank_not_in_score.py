"""키워드 검색 순위는 점수에 넣지 않는다 — 공개 안내(score-guide·how-it-works·ScoreMethodChangeNote)와 실제 동작의 일치 (2026-12-03).

공개 화면은 "키워드 검색 순위는 점수에 넣지 않고 대시보드에서 따로 보여드립니다"라고 안내한다. 엔진(score_engine)은 순위가 입력으로
들어오면 25~35%로 반영하는 능력이 있지만(실측으로 확인: 순위 1위 84.1 / 없음 77.9 / 첫 화면 밖 56.3), 정기·수동·재계산 어느 호출 지점도
순위를 넘기지 않아 실제 점수에는 들어간 적이 없다 — 순위는 점수 계산 뒤 별도 잡(04:00/04:30)이 같은 스캔 행에 나중에 채운다.
이 시험은 그 상태가 조용히 깨지는 것을 막는다: 점수를 계산하는 함수 어디에도 순위를 입력으로 넘기는 코드가 생기면 실패한다.
순위를 점수에 넣기로 정하면 공개 안내 3곳·CLAUDE.md 가중치 표·이 시험을 함께 바꿔야 한다(전 사업장 점수가 바뀌므로 유명 가게 대조 필수).
"""
import ast
import os
import pathlib

import pytest

BACKEND = pathlib.Path(__file__).resolve().parent.parent
SCORING_FILES = ["routers/scan.py", "routers/report.py", "scheduler/jobs.py"]


def _calc_functions():
    out = []
    for rel in SCORING_FILES:
        tree = ast.parse((BACKEND / rel).read_text(encoding="utf-8"))
        for fn in (n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))):
            calls = [c for c in ast.walk(fn) if isinstance(c, ast.Call)
                     and getattr(c.func, "id", getattr(c.func, "attr", None)) == "calculate_score"]
            if calls:
                kr = [n.lineno for n in ast.walk(fn) if isinstance(n, ast.Constant) and n.value == "keyword_ranks"]
                out.append((rel, fn.name, min(c.lineno for c in calls), kr))
    return out


def test_scoring_call_sites_were_found():
    # 호출 지점을 못 찾으면 아래 검사가 아무것도 검사하지 않게 되므로 개수를 고정한다(새 호출 지점이 생기면 이 시험도 함께 갱신)
    names = {(r, f) for r, f, _, _ in _calc_functions()}
    assert len(names) == 8, sorted(names)


def test_no_scoring_function_passes_keyword_ranks_into_score():
    bad = []
    for rel, name, call_line, kr_lines in _calc_functions():
        # 점수 계산 이후의 응답·저장 용도로만 쓰는 것은 허용(체험 화면 응답에 순위를 싣는 줄) — 계산 호출보다 앞에서 쓰면 입력 가능성
        if any(line < call_line for line in kr_lines):
            bad.append((rel, name, kr_lines, call_line))
        elif kr_lines and (rel, name) != ("routers/scan.py", "trial_scan"):
            bad.append((rel, name, kr_lines, call_line))
    assert not bad, f"점수 계산 함수에서 keyword_ranks를 다루는 코드가 생겼다 — 공개 안내와 달라질 수 있다: {bad}"


def test_score_without_ranks_excludes_rank_item_and_renormalizes():
    os.environ.setdefault("GEMINI_API_KEY", "x")
    os.environ.setdefault("OPENAI_API_KEY", "x")
    from services.score_engine import calc_track1_score_v3_1
    biz = {"category": "restaurant", "review_count": 300, "avg_rating": 4.6, "naver_place_id": "1",
           "has_intro": True, "has_recent_post": True, "has_faq": True, "keywords": ["a"]}
    naver = {"mentioned": True, "in_briefing": True, "rank": 3}
    score, detail = calc_track1_score_v3_1({"naver_result": naver}, biz, naver, None, "restaurant")
    assert "keyword_search_rank" in detail["excluded"]
    assert detail["items"]["keyword_search_rank"]["measured"] is False
    # 같은 입력에 순위를 넣으면 점수가 달라진다 = 호출 지점이 순위를 넘기지 않는 한 점수에 안 들어간다는 보장은 위 구조 시험이 맡는다
    score_ranked, _ = calc_track1_score_v3_1(
        {"naver_result": naver, "keyword_ranks": {"a": {"pc_rank": None, "mobile_rank": None, "place_rank": None}}}, biz, naver, None, "restaurant")
    assert score_ranked != score
