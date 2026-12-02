"""체험 결과 이메일: 스마트플레이스 등록 여부를 읽지 못했을 때(is_smart_place=None) 긍정·부정을 단정하지 않는다 (2026-11-01).

None → "스마트플레이스 미등록"(부정 단정)도, "기본 설정이 갖춰져 있습니다"(긍정 단정)도 나오면 안 된다.
주의: 메일 본문에 들어가는 것은 '핵심 발견 1가지' 블록(_f_title)이다. 같은 함수의 improvements_section/evidence_section은
템플릿에 쓰이지 않는 죽은 코드라 여기서 검증하지 않는다.
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import services.email_sender as es  # noqa: E402


def _render(monkeypatch, **summary):
    sent = {}

    async def fake_send(to, subject, html, *a, **k):
        sent["html"] = html
        return True

    monkeypatch.setattr(es, "RESEND_API_KEY", "x")
    monkeypatch.setattr(es, "send_email", fake_send)
    base = {"business_name": "테스트식당", "region": "서울 성동구", "category": "restaurant", "score": 50,
            "ai_mentioned": True, "has_intro": True, "has_recent_post": True}
    asyncio.run(es.send_trial_claim_link("a@b.c", "https://aeolab.co.kr/x", {**base, **summary}))
    return sent["html"]


def test_unknown_registration_is_neither_unregistered_nor_ok(monkeypatch):
    html = _render(monkeypatch, is_smart_place=None)
    assert "등록 여부는 이번에 확인하지 못했습니다" in html
    assert "스마트플레이스 미등록" not in html
    assert "기본 설정이 갖춰져 있습니다" not in html


def test_confirmed_unregistered_still_reported(monkeypatch):
    html = _render(monkeypatch, is_smart_place=False)
    assert "스마트플레이스 미등록" in html
    assert "확인하지 못했습니다" not in html


def test_confirmed_registered_keeps_positive_finding(monkeypatch):
    html = _render(monkeypatch, is_smart_place=True)
    assert "기본 설정이 갖춰져 있습니다" in html
    assert "확인하지 못했습니다" not in html


def test_unknown_registration_does_not_hide_real_negative_findings(monkeypatch):
    # 스마트플레이스를 실제로 진단해(place_measured) 소개글이 없다고 확인된 경우에는 등록 여부를 몰라도 그대로 알린다.
    # (2026-12-02: 진단하지 못한 경우의 저장값 False 는 화면이 모를 때 보내는 기본값일 수 있어 말하지 않는다 — 아래 시험)
    html = _render(monkeypatch, is_smart_place=None, has_intro=False, place_measured=True)
    assert "소개글 없음" in html


def test_unmeasured_place_never_claims_intro_or_post_is_missing(monkeypatch):
    # 본문에 실제로 쓰이는 것은 '핵심 발견 1가지'(_f_title)뿐이다(성장 단계 블록은 템플릿에 없는 죽은 코드)
    for summary in ({}, {"place_measured": False}):
        html = _render(monkeypatch, is_smart_place=None, has_intro=False, has_recent_post=False, **summary)
        assert "소개글 없음" not in html and "최근 소식 없음" not in html, summary
        assert "등록 여부는 이번에 확인하지 못했습니다" in html, summary          # 모르면 모른다고 말한다


def test_measured_place_still_reports_what_is_missing(monkeypatch):
    intro = _render(monkeypatch, is_smart_place=True, has_intro=False, has_recent_post=False, place_measured=True)
    assert "소개글 없음" in intro
    post = _render(monkeypatch, is_smart_place=True, has_intro=True, has_recent_post=False, place_measured=True)
    assert "최근 소식 없음" in post


def test_trial_conversion_derives_place_measured_from_the_saved_check():
    import services.trial_conversion as tc
    src = open(tc.__file__, encoding="utf-8").read()
    assert "smart_place_check" in src.split('.select(')[1].split(')')[0]            # 저장된 점검 결과를 읽는다
    assert '"place_measured": bool(' in src and 'get("error")' in src.split('"place_measured"')[1][:260]
