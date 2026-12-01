"""경쟁사 비교표: 확인하지 못한 값은 0·✗ 가 아니라 None 이고 평균·판정에서 빠진다 (2026-12-02).

픽스처 NEVER_SYNCED·SYNCED 는 운영 DB 의 실제 행 모양(2026-12-02 읽기 전용 조회, 이름 제외)이다.
"""
from pathlib import Path

from services.place_compare import build_competitor_values, build_my_values, compare

NEVER_SYNCED = {"detail_synced_at": None, "naver_review_count": 0, "naver_avg_rating": 0.0, "has_faq": False,
                "has_intro": False, "has_recent_post": False, "has_menu": False, "naver_photo_count": 0, "blog_mention_count": 86}
SYNCED = {"detail_synced_at": "2026-11-30T00:00:00+00:00", "naver_review_count": 23, "naver_avg_rating": None, "has_faq": False,
          "has_intro": True, "has_recent_post": True, "has_menu": True, "naver_photo_count": 16, "blog_mention_count": 26}


def _comp(row, name):
    return {"id": name, "name": name, "synced_at": row["detail_synced_at"], "data": build_competitor_values(row)}


def _row(result, field):
    return next(r for r in result["rows"] if r["field"] == field)


def _my(**over):
    biz = {"review_count": 20, "avg_rating": 4.5, "blog_mention_count": 30, "has_intro": True, "has_recent_post": False, "has_faq": False}
    sp = {"has_intro": True, "has_recent_post": False, "has_menu": True, "has_faq": False, "photo_count": 12}
    biz.update(over.get("biz", {}))
    sp.update(over.get("sp", {}))
    return build_my_values(biz, sp)


def test_never_synced_competitor_place_fields_are_unknown_not_zero_or_false():
    v = build_competitor_values(NEVER_SYNCED)
    for key in ("review_count", "avg_rating", "has_faq", "has_intro", "has_recent_post", "has_menu", "photo_count"):
        assert v[key] is None, key
    assert v["blog_mention_count"] == 86   # 별도 경로로 확인된 양수는 남긴다


def test_synced_false_is_a_measured_false():
    v = build_competitor_values({**SYNCED, "has_menu": False})
    assert v["has_menu"] is False and v["has_intro"] is True and v["photo_count"] == 16


def test_unsynced_competitor_does_not_pull_average_down():
    # 확인된 경쟁사 리뷰 23, 미수집 1곳. 미수집을 0 으로 넣으면 평균 11.5 → 내 20 은 "앞섬"이 돼 버린다.
    result = compare(_my(), [_comp(SYNCED, "a"), _comp(NEVER_SYNCED, "b")])
    reviews = _row(result, "review_count")
    assert reviews["needs_action"] is True                      # 20 < 23
    assert [e["value"] for e in reviews["competitors"]] == [23, None]
    assert not any(s["field"] == "review_count" for s in result["strengths"])


def test_my_unmeasured_values_are_unknown_and_never_flagged():
    mine = build_my_values({"review_count": 0, "avg_rating": 0.0, "blog_mention_count": 0, "has_intro": False,
                            "has_recent_post": False, "has_faq": False}, {})
    assert all(v is None for v in mine.values()), mine
    result = compare(mine, [_comp(SYNCED, "a")])
    assert result["gaps"] == [] and result["strengths"] == []
    assert all(not r["needs_action"] for r in result["rows"])


def test_failed_auto_check_false_is_not_a_measurement():
    mine = build_my_values({"has_intro": False}, {"error": "ip_blocked", "has_intro": False, "has_menu": False, "photo_count": None})
    assert mine["has_intro"] is None and mine["has_menu"] is None and mine["photo_count"] is None


def test_owner_checked_true_wins_and_measured_zero_review_is_kept():
    mine = build_my_values({"has_intro": True, "review_count": 0, "review_stats_source": "measured"}, {"has_intro": False})
    assert mine["has_intro"] is True and mine["review_count"] == 0


def test_strengths_use_only_measured_competitors_and_report_how_many():
    result = compare(_my(biz={"blog_mention_count": 100}), [_comp(SYNCED, "a"), _comp(NEVER_SYNCED, "b")])
    got = {s["field"]: s for s in result["strengths"]}
    assert got["blog_mention_count"]["compared"] == 2 and got["blog_mention_count"]["total"] == 2   # 26, 86
    assert "review_count" not in got and "photo_count" not in got                                  # 20<23, 12<16
    assert "has_intro" not in got                                                                  # 확인된 경쟁사에 모두 있음


def test_bool_row_is_removed_only_when_a_competitor_confirmed_absence():
    no_faq = compare(_my(), [_comp(SYNCED, "a")])
    assert not any(r["field"] == "has_faq" for r in no_faq["rows"])          # 확인된 전원 False
    unknown = compare(_my(sp={"has_faq": None}, biz={"has_faq": False}), [_comp(NEVER_SYNCED, "b")])
    assert _row(unknown, "has_faq")["mine"] is None                           # 전부 확인 전이면 숨기지 않는다


def test_report_route_uses_the_module():
    src = (Path(__file__).resolve().parents[1] / "routers" / "report.py").read_text(encoding="utf-8")
    body = src[src.index('@router.get("/place-compare/{biz_id}")'):]
    body = body[:body.index("\n@router.", 10)]
    assert "build_my_values(biz, sp_auto)" in body and "build_competitor_values(c)" in body
    assert 'or 0,' not in body and "review_stats_source" in body
