"""
GapAnalysis 계산 서비스
도메인 모델 v2.5 § 7 — DiagnosisReport + MarketLandscape → GapAnalysis

v2.5 변경:
- ReviewKeywordGap: 추상적 점수 대신 "어떤 키워드를 리뷰에 받아야 하는지" 구체적으로 제시
- GrowthStage: "지금 어느 단계이고 이번 주 뭘 해야 하는지" 소상공인 관점 명확화
"""
import logging
from datetime import datetime, timezone
from typing import Optional
from models.context import ScanContext
from models.gap import GapAnalysis, DimensionGap, CompetitorGap, ReviewKeywordGap, GrowthStage
from services.score_engine import get_weights_for_context, determine_growth_stage
from services.keyword_taxonomy import analyze_keyword_coverage, build_qr_message

_logger = logging.getLogger("aeolab")

# 항목별 한국어 레이블 (v3.0 + v3.1 신규 6항목)
_DIMENSION_LABELS = {
    "keyword_gap_score":        "키워드 커버리지",
    "review_quality":           "리뷰 품질",
    "smart_place_completeness": "스마트플레이스 완성도",
    "naver_exposure_confirmed":  "네이버 AI 브리핑 노출",
    "multi_ai_exposure":        "글로벌 AI 노출",
    "schema_seo":               "웹사이트 검색 노출",
    # v3.1 신규 (SCORE_MODEL_VERSION=v3_1 토글 시)
    "keyword_search_rank":      "네이버 키워드 검색 노출",
    "blog_crank":               "블로그 현황",
    "local_map_score":          "지도·플레이스 노출",
    "ai_briefing_score":        "AI 브리핑 노출",
}

# context별 gap_reason 템플릿 (dimension_key → callable)
_GAP_REASONS = {
    ScanContext.LOCATION_BASED: {
        "keyword_gap_score": lambda gap: (
            "AI 브리핑에 자주 나오는 업종 키워드가 경쟁사보다 부족합니다. 리뷰·소개글에 핵심 키워드를 추가하면 조건 검색 노출에 도움이 될 수 있습니다."
            if gap > 0 else
            "AI 브리핑 업종 키워드가 아직 분석 중입니다. 리뷰·소개글에 업종 키워드를 추가하세요."
        ),
        "review_quality": lambda gap: (
            "리뷰 수나 평점이 경쟁사보다 부족합니다. 키워드가 포함된 리뷰를 늘리면 AI 브리핑 노출에 도움이 될 수 있습니다."
            if gap > 0 else
            "리뷰를 꾸준히 받아 평점을 높이세요. 키워드가 포함된 리뷰는 AI 브리핑 노출에 영향을 줄 수 있습니다."
        ),
        "smart_place_completeness": lambda gap: (
            "소개글·소식 탭이 비어있습니다. 소개글에 지역명·업종 키워드를 추가하고 소식을 30일에 1번 이상 올리면 AI 브리핑에 노출될 가능성이 높아집니다."
            if gap > 0 else
            "스마트플레이스 완성도가 경쟁사 수준에 도달했습니다. 소식 탭을 꾸준히 업데이트해 상위권을 유지하세요."
        ),
        "naver_exposure_confirmed": lambda gap: (
            "네이버 AI 브리핑에 이번 측정에서는 가게가 확인되지 않았습니다. 소개글 Q&A 섹션 작성과 소식 업로드부터 해 보세요."
            if gap > 0 else
            "네이버 AI 브리핑에 가게가 아직 노출되지 않습니다. 소개글 하단에 고객 자주 묻는 질문 3개와 답변을 추가해 보세요."
        ),
        "multi_ai_exposure": lambda gap: (
            # Gemini: 구글 비즈니스 프로필 → 수주~수개월 내 개선 가능
            # ChatGPT: 학습 데이터(컷오프 2024.06) 기반 — 지금 당장 개선 방법 없음, 장기 블로그·미디어 언급 누적만 가능
            # AEOlab 스캐너는 ChatGPT API 호출 방식(학습 데이터 기반). Bing 검색은 ChatGPT 웹 브라우저 모드에서만 해당
            (
                "Gemini·ChatGPT AI에서 이번 측정에서는 가게가 확인되지 않았습니다. "
                "Gemini는 구글 비즈니스 프로필 등록 후 2~4주 내 반영이 시작되며, 안정적 언급까지 수개월 걸릴 수 있습니다. "
                "ChatGPT 측정은 AI가 미리 공부한 자료 기준이라 단기간에 바뀌기 어렵고, "
                "블로그·미디어 언급이 장기적으로 쌓여야 반영될 수 있습니다(수개월~1년, 추정)."
            )
            if gap > 0 else
            (
                "Gemini·ChatGPT AI에서 가게가 아직 검색되지 않습니다. "
                "Gemini 개선을 위해 구글 비즈니스 프로필을 먼저 등록하세요. "
                "홈페이지가 있다면 가이드 탭의 'AI 정보 코드'를 추가하면 Gemini 노출에 도움됩니다. "
                "ChatGPT 측정은 AI가 미리 공부한 자료 기준이라 단기간에 바뀌기 어렵습니다."
            )
        ),
        "schema_seo": lambda gap: (
            "구글·ChatGPT가 가게 정보를 정확히 인식하려면 'AI 정보 코드' 등록이 필요합니다. 가게 홈페이지가 있다면 가이드 탭에서 자동 생성된 코드를 복사해 붙여넣으세요. 홈페이지가 없다면 구글 비즈니스 프로필 완성 + 스마트플레이스 정보 채우기가 비슷한 역할을 할 수 있습니다."
            if gap == 0 else
            "구글·ChatGPT가 인식하는 가게 정보가 경쟁사보다 부족합니다. 가게 홈페이지가 있다면 가이드 탭의 'AI 정보 코드'를 추가하고, 없다면 구글 비즈니스 프로필을 먼저 완성하세요."
        ),
        # v3.1 신규 4개 항목 (SCORE_MODEL_VERSION=v3_1 토글 시 score_breakdown에 포함됨)
        "keyword_search_rank": lambda gap: (
            "네이버 키워드 검색 순위가 경쟁사보다 낮게 측정됐습니다. 스마트플레이스 소개글에 주력 키워드를 2~3개 추가하면 순위에 도움이 될 수 있습니다."
            if gap > 0 else
            "키워드 검색 순위는 측정 후 표시됩니다. 스마트플레이스 소개글에 업종 핵심 키워드를 포함하면 순위에 도움이 될 수 있습니다."
        ),
        "blog_crank": lambda gap: (
            "블로그 항목이 경쟁사보다 낮게 추정됩니다. 네이버 블로그에 가게 소개 글을 월 1~2회 꾸준히 발행하면 도움이 될 수 있습니다."
            if gap > 0 else
            "블로그 발행 이력이 확인되지 않습니다. 네이버 블로그를 개설하고 가게 소개 글 1개를 올리는 것이 첫 단계입니다."
        ),
        "local_map_score": lambda gap: (
            "지도·플레이스 노출이 경쟁사보다 부족하게 측정됐습니다. 카카오맵 사업장 정보를 등록하고 대표 사진 3장 이상을 추가하면 지도 노출에 도움이 될 수 있습니다."
            if gap > 0 else
            "카카오맵 사업장 등록 여부를 확인하세요. 등록 후 영업시간·전화번호·사진을 채우면 지도 검색 노출에 도움이 될 수 있습니다."
        ),
        "ai_briefing_score": lambda gap: (
            "AI 브리핑 노출 항목이 경쟁사보다 낮게 측정됐습니다. 소개글·사진을 완성하고 톡톡 채팅방 메뉴를 설정하면 노출 가능성이 높아질 수 있습니다."
            if gap > 0 else
            "AI 브리핑에 아직 노출되지 않습니다. 소개글·사진 완성도를 높이면 반영 여부는 다음 측정에서 확인하실 수 있습니다."
        ),
    },
    ScanContext.NON_LOCATION: {
        "keyword_gap_score": lambda gap: (
            "전문 분야 키워드가 경쟁사보다 부족합니다. 웹사이트·블로그 콘텐츠에 전문 키워드를 추가하세요."
            if gap > 0 else
            "전문 분야 키워드를 웹사이트·블로그 콘텐츠에 추가하면 AI 검색 노출에 도움이 될 수 있습니다."
        ),
        "review_quality": lambda gap: (
            "전문가 리뷰·포트폴리오가 경쟁사보다 부족합니다."
            if gap > 0 else
            "고객 사례·포트폴리오를 웹사이트에 추가하면 AI가 전문성을 인식하는 데 도움이 될 수 있습니다."
        ),
        "smart_place_completeness": lambda gap: "온라인 프로필(구글 비즈니스·네이버 블로그)이 비어있습니다. 소개글과 대표 서비스 키워드를 채워주세요.",
        "naver_exposure_confirmed": lambda gap: (
            "네이버 AI 브리핑에 이번 측정에서는 노출이 확인되지 않았습니다. 네이버 블로그·지식인에 전문 콘텐츠를 발행하세요."
            if gap > 0 else
            "네이버 AI 브리핑 노출을 위해 네이버 블로그에 전문 콘텐츠를 1주에 1개 이상 발행하세요."
        ),
        "multi_ai_exposure": lambda gap: (
            # Gemini: 구글 비즈니스 프로필·웹콘텐츠 → 수주~수개월 내 개선 가능
            # ChatGPT: 학습 데이터(컷오프 2024.06) 기반 — 장기 블로그·미디어 언급 누적만 반영
            (
                "Gemini·ChatGPT AI에서 이번 측정에서는 언급이 확인되지 않았습니다. "
                "Gemini 노출을 위해 구글 비즈니스 프로필 완성과 전문 콘텐츠 발행이 필요합니다. "
                "ChatGPT는 AI가 미리 공부한 자료를 기반으로 전문 블로그 글·인터뷰·기사가 장기적으로 쌓여야 반영될 수 있습니다."
            )
            if gap > 0 else
            (
                "전문 블로그·인터뷰·기사를 작성하면 Gemini가 언급할 가능성이 높아질 수 있습니다. "
                "ChatGPT는 AI가 미리 공부한 자료를 기반으로 단기 개선이 어려우며, "
                "장기적인 온라인 언급 누적이 필요합니다."
            )
        ),
        "schema_seo": lambda gap: "구글·ChatGPT가 사업자 정보를 정확히 파악하려면 'AI 정보 코드' 등록이 필요합니다. 홈페이지가 있다면 가이드 탭에서 코드를 복사해 붙여넣으세요. 홈페이지가 없다면 구글 비즈니스 프로필 완성이 ChatGPT·Google AI 대안이 될 수 있습니다.",
        # v3.1 신규 4개 항목
        "keyword_search_rank": lambda gap: (
            "키워드 검색 순위가 경쟁사보다 낮게 측정됐습니다. 웹사이트 주요 페이지 제목·소개글에 전문 키워드를 2~3개 추가하면 순위에 도움이 될 수 있습니다."
            if gap > 0 else
            "키워드 검색 순위는 측정 후 표시됩니다. 웹사이트·블로그 소개글에 전문 분야 핵심 키워드를 포함하면 순위에 도움이 될 수 있습니다."
        ),
        "blog_crank": lambda gap: (
            "블로그 항목이 경쟁사보다 낮게 추정됩니다. 전문 분야 블로그 글을 월 1~2회 꾸준히 발행하면 도움이 될 수 있습니다."
            if gap > 0 else
            "블로그 발행 이력이 확인되지 않습니다. 네이버 블로그나 전문 블로그에 서비스 소개 글 1개를 올리는 것이 첫 단계입니다."
        ),
        "local_map_score": lambda gap: (
            "지도·플레이스 노출이 경쟁사보다 부족하게 측정됐습니다. 카카오맵 사업장 정보를 등록하고 연락처·서비스 설명을 완성하면 지도 노출에 도움이 될 수 있습니다."
            if gap > 0 else
            "카카오맵 사업장 등록 여부를 확인하세요. 등록 후 기본 정보를 채우면 지도 검색 노출에 도움이 될 수 있습니다."
        ),
        "ai_briefing_score": lambda gap: (
            "AI 검색 노출 항목이 경쟁사보다 낮게 측정됐습니다. 웹사이트에 FAQ 페이지를 추가하거나 네이버 블로그에 자주 묻는 질문 글을 작성하면 AI 언급에 도움이 될 수 있습니다."
            if gap > 0 else
            "AI 검색에 아직 언급되지 않습니다. 서비스 FAQ를 온라인에 공개하면 ChatGPT·Gemini가 언급할 가능성이 높아질 수 있으며, 반영 여부는 다음 측정에서 확인하실 수 있습니다."
        ),
    },
}


def _is_unmeasured_dimension(key: str, my_breakdown: dict) -> bool:
    """키워드 순위가 측정되지 않았으면(키 없음 또는 과거 기록의 0.0) 격차 계산에서 제외.

    미측정 0점을 "경쟁사보다 순위가 낮다"는 실제 격차로 안내하면 허위 근거가 된다.
    (과거 기록은 미측정도 0.0으로 저장돼 있어 0.0도 미측정으로 본다)
    """
    if key != "keyword_search_rank":
        return False
    return not my_breakdown.get(key)


def _build_gap_reason(
    dimension: str,
    gap: float,
    context: "ScanContext",
    keyword_gap=None,
) -> str:
    """dimension별 gap_reason 문자열 반환.

    keyword_gap(ReviewKeywordGap)이 있으면 competitor_only_keywords[:3]을
    메시지에 포함해 구체적인 조언을 제공한다.
    없으면 기존 _GAP_REASONS 람다 결과를 그대로 반환한다.
    """
    try:
        base_fn = _GAP_REASONS[context].get(dimension)
        base = base_fn(gap) if callable(base_fn) else f"{dimension} 개선 필요"
    except Exception as e:
        _logger.warning(f"_build_gap_reason {dimension}: {e}")
        base = f"{dimension} 개선 필요"

    if dimension != "keyword_gap_score" or keyword_gap is None:
        return base

    try:
        comp_only = getattr(keyword_gap, "competitor_only_keywords", None) or []
        if not comp_only:
            return base
        kw_str = ", ".join(comp_only[:3])
        return (
            f"경쟁사엔 있고 내 리뷰에 없는 키워드: {kw_str} "
            f"→ 이 키워드를 리뷰/FAQ에 추가하면 AI 브리핑 노출에 도움이 될 수 있습니다."
        )
    except Exception as e:
        _logger.warning("_enrich_with_competitor_keywords 실패: %s", e)
        return base


def _improvement_potential(gap_to_top: float, weight: float) -> str:
    """격차 크기와 가중치로 개선 잠재력 계산"""
    impact = gap_to_top * weight
    if impact >= 5.0:
        return "high"
    elif impact >= 2.5:
        return "medium"
    else:
        return "low"


def _build_keyword_gap(
    category: str,
    business_name: str,
    review_excerpts: list[str] | None,
    competitor_review_excerpts: list[str] | None,
    competitor_excerpts_by_name: dict[str, str] | None = None,
    business_keywords: list[str] | None = None,
    excluded_keywords: list[str] | None = None,
    custom_keywords: list[str] | None = None,
) -> ReviewKeywordGap:
    """
    업종별 키워드 분류 체계 기반 리뷰 키워드 격차 분석.

    "리뷰 품질 -15점"이 아니라
    "이 키워드들이 리뷰에 없어서 AI 브리핑 조건 검색에 안 나옵니다"를 알려줍니다.

    competitor_excerpts_by_name: {경쟁사명: excerpt 텍스트} — 경쟁사별 키워드 분류에 사용
    business_keywords: 사업장 등록 키워드 — taxonomy 오버라이드 판단에 사용
        (예: education 카테고리인데 "녹음", "작곡" → music taxonomy 자동 전환)
    """
    from services.keyword_taxonomy import get_all_keywords_flat, _infer_taxonomy_key, KEYWORD_TAXONOMY

    # business_keywords는 "taxonomy 오버라이드 감지용", custom_keywords는 "추가될 키워드".
    # custom_keywords가 명시되지 않으면 business_keywords에서 승계.
    _bus_kw_for_tax = business_keywords if business_keywords else None
    _custom_kw = custom_keywords if custom_keywords is not None else (business_keywords or [])

    result = analyze_keyword_coverage(
        category=category,
        review_excerpts=review_excerpts or [],
        competitor_review_excerpts=competitor_review_excerpts,
        business_keywords=_custom_kw,
        excluded_keywords=excluded_keywords,
    )

    top_kw = result["top_priority_keyword"]
    qr_msg = build_qr_message(
        top_priority_keyword=top_kw,
        missing_keywords=result["missing"],
        business_name=business_name,
    )

    # 경쟁사별 키워드 분류: 내 가게에 없고 해당 경쟁사 텍스트에 있는 키워드
    # taxonomy 오버라이드 반영: business_keywords로 결정된 실제 taxonomy key 사용
    competitor_keyword_sources: dict[str, list[str]] = {}
    if competitor_excerpts_by_name:
        _eff_key = _infer_taxonomy_key(category, _bus_kw_for_tax)
        _eff_industry = KEYWORD_TAXONOMY.get(_eff_key, KEYWORD_TAXONOMY["restaurant"])
        all_kws = [kw for cd in sorted(_eff_industry.values(), key=lambda x: x["weight"], reverse=True) for kw in cd["keywords"]]
        # excluded 키워드는 경쟁사 소스에서도 제외 (띄어쓰기 차이 흡수)
        _excl = {k.strip().replace(" ", "").lower() for k in (excluded_keywords or []) if isinstance(k, str) and k.strip()}
        if _excl:
            all_kws = [kw for kw in all_kws if kw.replace(" ", "").lower() not in _excl]
        my_missing_set = set(result["missing"])
        for comp_name, comp_text in competitor_excerpts_by_name.items():
            if not comp_text:
                continue
            comp_lower = comp_text.lower()
            comp_nospace = comp_lower.replace(" ", "")
            found = [
                kw for kw in all_kws
                if kw in my_missing_set
                and (kw.replace(" ", "") in comp_nospace or kw in comp_lower)
            ]
            if found:
                competitor_keyword_sources[comp_name] = found[:6]  # 경쟁사당 최대 6개

    return ReviewKeywordGap(
        covered_keywords=result["covered"],
        missing_keywords=result["missing"],
        competitor_only_keywords=result["competitor_only"],
        pioneer_keywords=result["pioneer"],
        coverage_rate=result["coverage_rate"],
        top_priority_keyword=top_kw,
        qr_card_message=qr_msg,
        category_scores=result["category_scores"],
        competitor_keyword_sources=competitor_keyword_sources,
    )


# 성장 단계별 설정 (score_engine._GROWTH_THRESHOLDS 기준과 동기화)
from services.stage_names import STAGE_NAME  # 성장 단계 이름 단일 소스(2026-10-28)

_GROWTH_STAGES = [
    {
        "stage": "survival",
        "stage_label": STAGE_NAME["survival"],
        "score_range": "0~30점",
        "focus_message": "지금은 스마트플레이스 기본 완성이 최우선입니다. AI가 내 가게를 인식할 수 있도록 기본 정보를 채워야 합니다.",
        "this_week_action": "스마트플레이스에서 사진 5장·영업시간·전화번호 완성하기",
        "do_not_do": "블로그 광고비 지출, SNS 계정 새로 만들기 (기본이 먼저입니다)",
        "estimated_weeks_to_next": 4,
    },
    {
        "stage": "stability",
        "stage_label": STAGE_NAME["stability"],
        "score_range": "30~55점",
        "focus_message": "기본은 갖췄습니다. 이제 소개글 Q&A 섹션 작성과 리뷰로 AI 브리핑 노출을 늘릴 차례입니다.",
        "this_week_action": "소개글 하단에 자주 묻는 질문 3개와 답변 작성하기",
        "do_not_do": "리뷰 조작·구매, 허위 정보 등록 (네이버 제재 대상)",
        "estimated_weeks_to_next": 6,
    },
    {
        "stage": "growth",
        "stage_label": STAGE_NAME["growth"],
        "score_range": "55~75점",
        # 경쟁사 비교 데이터 없이 "경쟁사보다 앞서기 시작했습니다"를 단정하던 문구를 중립으로(2026-11-07) — 경쟁사 비교는 아래 focus_message 조립부가 데이터가 있을 때만 '(추정)'으로 덧붙인다
        "focus_message": "기본 노출 기반이 갖춰진 단계입니다. 키워드 다양화와 소식 업로드로 노출 기반을 더 넓혀 보세요.",
        "this_week_action": "소식 탭에 최근 작업 사진 1~2장 + 짧은 글 올리기",
        "do_not_do": "기존에 잘 되는 키워드 갑자기 변경, 운영 중단",
        "estimated_weeks_to_next": 8,
    },
    {
        "stage": "dominance",
        "stage_label": STAGE_NAME["dominance"],
        "score_range": "75~100점",
        "focus_message": "AI 검색 준비도가 높은 단계입니다. 지금은 현상 유지와 리뷰 꾸준히 받기가 핵심입니다.",
        "this_week_action": "신규 리뷰에 키워드 포함 답글 달기 (3분이면 충분)",
        "do_not_do": "급격한 카테고리 변경, 스마트플레이스 정보 대량 수정",
        "estimated_weeks_to_next": None,
    },
]


def _build_growth_stage(
    total_score: float,
    track1_score: float | None = None,
    biz_data: dict | None = None,
    competitor_scores: list[dict] | None = None,
) -> GrowthStage:
    """성장 단계 판정.

    v3.0: track1_score 기준으로 판정 (업종별 dual track 비율 차이로 unified 기준 시 오판).
    track1_score 없으면 total_score로 fallback.
    biz_data가 있으면 실제 사업장 상태를 반영해 단계 및 안내문 보정.
    """
    score = track1_score if track1_score is not None else total_score

    is_smart_place = (biz_data or {}).get("is_smart_place", False)
    review_count = int((biz_data or {}).get("review_count") or 0)
    has_faq = (biz_data or {}).get("has_faq", False)
    has_intro = (biz_data or {}).get("has_intro", False)
    has_recent_post = (biz_data or {}).get("has_recent_post", False)

    # 스마트플레이스 미등록: 등록이 최우선 — score/단계 무관하게 조기 반환
    if biz_data and not is_smart_place:
        cfg = _GROWTH_STAGES[0]  # survival
        return GrowthStage(
            stage=cfg["stage"],
            stage_label=cfg["stage_label"],
            score_range=cfg["score_range"],
            focus_message="스마트플레이스를 먼저 등록해야 합니다. 등록은 AI 브리핑에 노출되기 위한 첫 번째 조건입니다.",
            this_week_action="스마트플레이스 등록하기 (smartplace.naver.com) — AI 브리핑 노출의 첫 번째 조건입니다",
            do_not_do=cfg["do_not_do"],
            estimated_weeks_to_next=cfg["estimated_weeks_to_next"],
        )

    # 스마트플레이스 등록 + 리뷰가 있으면 최소 stability(보강 단계)로 보정 (survival 안내 오진단 방지)
    if is_smart_place and review_count > 0 and score < 30:
        score = 30.0

    if score < 30:
        cfg = _GROWTH_STAGES[0]
    elif score < 55:
        cfg = _GROWTH_STAGES[1]
    elif score < 75:
        cfg = _GROWTH_STAGES[2]
    else:
        cfg = _GROWTH_STAGES[3]

    # this_week_action: 실제 미완성 항목 기반으로 덮어쓰기
    this_week_action = cfg["this_week_action"]
    if biz_data and is_smart_place:
        missing = []
        # [2026-05-01] Q&A 탭 폐기 — has_faq 항상 False이므로 이 분기 제거
        if not has_intro:
            missing.append("소개글에 핵심 키워드 2~3개 포함한 2문장 작성")
        if not has_recent_post:
            missing.append("소식 탭에 최근 작업 사진 1~2장 + 짧은 글 올리기")
        if missing:
            this_week_action = " → ".join(missing[:2])  # 가장 중요한 2개만

    # 경쟁사 평균 점수를 focus_message에 포함 (데이터 있을 때만)
    focus_message = cfg["focus_message"]
    if competitor_scores:
        try:
            valid_scores = [
                float(c.get("score", 0))
                for c in competitor_scores
                if isinstance(c, dict) and c.get("score") is not None
            ]
            if valid_scores:
                comp_avg = round(sum(valid_scores) / len(valid_scores), 1)
                my_rounded = round(score, 1)
                # 경쟁사 점수는 간이 추정치라 화면에 숫자를 쓰지 않고, 큰 차이(HEADLINE_BIG_DELTA 이상)일 때만 방향을 '(추정)'으로 말한다
                # (2026-11-07 — 이전엔 "평균 N점 대비 당신은 N점"처럼 점수를 그대로 노출했고 0.1점 차이도 방향으로 말했다)
                from services.stage_names import HEADLINE_BIG_DELTA
                diff = my_rounded - comp_avg
                if diff >= HEADLINE_BIG_DELTA:
                    focus_message = f"지역 경쟁사 평균보다 앞서 있는 것으로 추정됩니다. {cfg['focus_message']}"
                elif diff <= -HEADLINE_BIG_DELTA:
                    focus_message = f"지역 경쟁사 평균보다 낮은 것으로 추정됩니다. {cfg['focus_message']}"
        except Exception as e:
            _logger.warning(f"competitor_scores focus_message 주입 실패: {e}")

    return GrowthStage(
        stage=cfg["stage"],
        stage_label=cfg["stage_label"],
        score_range=cfg["score_range"],
        focus_message=focus_message,
        this_week_action=this_week_action,
        do_not_do=cfg["do_not_do"],
        estimated_weeks_to_next=cfg["estimated_weeks_to_next"],
    )


def analyze_gap(
    business_id: str,
    scan_id: str,
    context: str,
    my_breakdown: dict,
    my_total_score: float,
    competitor_scores: list[dict],  # [{"name": str, "score": float, "breakdown": dict}, ...]
    avg_breakdown: dict = None,
    gap_card_url: str = None,
    # v2.5 추가 파라미터
    category: str = "",
    business_name: str = "",
    review_excerpts: list[str] | None = None,
    competitor_review_excerpts: list[str] | None = None,
    # v3.0 추가
    track1_score: float | None = None,
    biz_data: dict | None = None,
    competitor_excerpts_by_name: dict[str, str] | None = None,
    # taxonomy 오버라이드용 — 사업장 등록 키워드 (education→music 등 오추천 방지)
    business_keywords: list[str] | None = None,
    # v3.2 — 사용자 맞춤 키워드 (keyword_resolver.get_user_keyword_prefs 결과)
    custom_keywords: list[str] | None = None,
    excluded_keywords: list[str] | None = None,
) -> GapAnalysis:
    """
    GapAnalysis 계산

    Args:
        business_id: 사업장 ID
        scan_id: 스캔 ID
        context: "location_based" | "non_location"
        my_breakdown: 내 점수 breakdown dict
        my_total_score: 내 종합 점수
        competitor_scores: 경쟁사 점수 목록
        avg_breakdown: 업종 평균 breakdown (없으면 경쟁사 평균으로 대체)
        gap_card_url: 공유 이미지 URL (선택)

    Returns:
        GapAnalysis 도메인 모델
    """
    try:
        ctx = ScanContext(context)
    except ValueError:
        ctx = ScanContext.LOCATION_BASED

    weights = get_weights_for_context(context)
    reasons = _GAP_REASONS[ctx]

    # 1위 경쟁사 찾기 — 스마트플레이스·리뷰 등을 수집한 경쟁사가 있으면 그중에서 고른다(2026-12-02).
    # 수집 전 경쟁사의 점수는 AI 노출 한 항목만의 값이라 수집된 경쟁사와 같은 척도가 아니다.
    # 수집 여부 기록이 없는 과거 스캔은 기존대로 전체에서 고른다.
    sorted_comps = sorted(competitor_scores, key=lambda x: x.get("score", 0), reverse=True)
    _collected = [c for c in sorted_comps if c.get("synced") is True]
    if _collected:
        sorted_comps = _collected
    top_comp = sorted_comps[0] if sorted_comps else None
    _top_collected = top_comp.get("synced") if top_comp else None

    top_name = top_comp["name"] if top_comp else "경쟁사"
    top_score = top_comp["score"] if top_comp else my_total_score
    top_breakdown = top_comp.get("breakdown") or {} if top_comp else {}

    # breakdown이 비어 있거나 전부 0인 경우 총점 기반 차원 추정
    _breakdown_has_real_data = bool(top_breakdown) and any(v > 0 for v in top_breakdown.values())
    _is_competitor_estimated = False
    if top_comp and not _breakdown_has_real_data and top_score > 0:
        ratio = top_score / 100.0
        top_breakdown = {
            "keyword_gap_score":        min(100.0, round(top_score * 1.1, 1)),
            "review_quality":           round(top_score * ratio, 1),
            "smart_place_completeness": min(100.0, round(top_score * 1.05 * ratio, 1)),
            "naver_exposure_confirmed":  round(top_score * 0.9 * ratio, 1),
            "multi_ai_exposure":        round(top_score * ratio, 1),
            "schema_seo":               round(top_score * 0.85 * ratio, 1),
            "keyword_search_rank":      round(top_score * ratio, 1),
            "blog_crank":               round(top_score * 0.8 * ratio, 1),
            "local_map_score":          round(top_score * ratio, 1),
            "ai_briefing_score":        round(top_score * 0.9 * ratio, 1),
        }
        _is_competitor_estimated = True

    # 평균 breakdown 계산 (없으면 경쟁사 평균)
    if not avg_breakdown and sorted_comps:
        avg_breakdown = {}
        for key in _DIMENSION_LABELS:
            vals = [c.get("breakdown", {}).get(key, 0) for c in sorted_comps if c.get("breakdown")]
            avg_breakdown[key] = (sum(vals) / len(vals)) if vals else my_breakdown.get(key, 0)
    elif not avg_breakdown:
        avg_breakdown = my_breakdown.copy()

    # DimensionGap 계산
    dimensions: list[DimensionGap] = []
    for key, label in _DIMENSION_LABELS.items():
        if _is_unmeasured_dimension(key, my_breakdown):
            continue
        my_val = my_breakdown.get(key, 0)
        top_val = top_breakdown.get(key, my_val)
        avg_val = avg_breakdown.get(key, my_val)
        gap = max(0.0, top_val - my_val)
        weight = weights.get(key, 0.10)

        reason = _build_gap_reason(key, gap, ctx, keyword_gap=None)

        dimensions.append(DimensionGap(
            dimension_key=key,
            dimension_label=label,
            my_score=round(my_val, 1),
            top_score=round(top_val, 1),
            avg_score=round(avg_val, 1),
            gap_to_top=round(gap, 1),
            gap_reason=reason,
            improvement_potential=_improvement_potential(gap, weight),
            weight=weight,
            priority=0,  # 아래에서 재정렬
        ))

    # INACTIVE 업종: 네이버 AI 브리핑 관련 dimension 메시지 분기
    _eligibility = "active"
    if biz_data:
        from services.score_engine import get_briefing_eligibility
        _eligibility = get_briefing_eligibility(
            category or biz_data.get("category", ""),
            bool((biz_data or {}).get("is_franchise")),
        )
    if _eligibility == "inactive":
        # INACTIVE 업종: 네이버 AI 브리핑 전용 항목은 gap_to_top=0 처리 → 우선순위 최하위
        # smart_place_completeness는 AI탭·일반 노출에 여전히 유효하므로 제외
        _naver_only_dims = {"naver_exposure_confirmed", "ai_briefing_score"}
        for i, dim in enumerate(dimensions):
            if dim.dimension_key in _naver_only_dims:
                dimensions[i] = dim.model_copy(update={
                    "gap_to_top": 0.0,
                    "gap_reason": (
                        f"{dim.dimension_label} 항목은 이 업종({category})에서 '플레이스형' 네이버 AI 브리핑 대상이 아닙니다(정보형은 블로그·콘텐츠로 노출 가능). "
                        "ChatGPT·Gemini·Google AI 노출을 위해 구글 비즈니스 프로필과 소개글 개선에 집중하세요."
                    )
                })

    # 우선순위 결정: gap × weight (개선 시 점수 효과 기준) 내림차순
    dimensions.sort(key=lambda d: d.gap_to_top * d.weight, reverse=True)

    # gap=0인 항목과 실제 격차가 있는 항목 분리
    dims_with_gap = [d for d in dimensions if d.gap_to_top > 0]
    dims_zero_gap = [d for d in dimensions if d.gap_to_top == 0]

    # gap 있는 항목 먼저, gap=0 항목 뒤 순서로 우선순위 재부여
    all_sorted = dims_with_gap + dims_zero_gap
    for i, dim in enumerate(all_sorted, 1):
        all_sorted[i - 1] = dim.model_copy(update={"priority": i})
    dimensions = all_sorted

    # 가장 큰 격차 항목
    strongest = max(dimensions, key=lambda d: d.gap_to_top) if dimensions else None
    strongest_label = strongest.dimension_label if strongest else "AI 검색 노출"

    # gap 있는 항목만 상위 3개로 예상 점수 계산 (gap=0 항목이 top3에 섞이면 estimated_gain=0이 되는 문제 방지)
    top3_with_gap = dims_with_gap[:3]
    if top3_with_gap:
        estimated_gain = sum(d.gap_to_top * d.weight * 0.7 for d in top3_with_gap)  # 70% 달성 가정
        estimated_score = min(100.0, round(my_total_score + estimated_gain, 1))
    else:
        # 모든 격차가 0이면 estimated_score=0 반환 → 프론트에서 숨김 처리
        estimated_score = 0.0

    # closeable_gap: gap 있는 상위 3개 격차의 합
    closeable = sum(d.gap_to_top * 0.7 for d in top3_with_gap)

    vs_top = CompetitorGap(
        top_competitor_name=top_name,
        top_competitor_score=round(top_score, 1),
        my_score=round(my_total_score, 1),
        total_gap=round(max(0.0, top_score - my_total_score), 1),
        strongest_gap_dimension=strongest_label,
        closeable_gap=round(closeable, 1),
    )

    # v3.0 — growth_stage는 track1_score 기준 (파라미터로 전달된 경우 우선 사용)
    # biz_data가 있으면 실제 사업장 상태 반영
    # ────────────────────────────────────────────────────────────────
    # 네이버는 ChatGPT·Gemini·Claude 크롤러를 robots.txt로 전면 차단 (2023~)
    # 독립 웹사이트 없는 location_based 사업장 → 글로벌 AI에서 완전 비노출
    # schema_score < 40: 스마트플레이스만 있고 웹사이트 없음으로 판단
    naver_only = (ctx == ScanContext.LOCATION_BASED and my_breakdown.get("schema_seo", 0) < 40)

    # 웹사이트 + JSON-LD 등록 시 예상 점수 상승폭
    # schema_score 0→60 가정 × 가중치(0.20) + online_mentions +20 × 가중치(0.15)
    naver_only_impact = 0.0
    if naver_only:
        schema_gap = max(0.0, 60.0 - my_breakdown.get("schema_seo", 0))
        schema_weight = weights.get("schema_seo", 0.15)
        mention_weight = weights.get("multi_ai_exposure", 0.20)
        naver_only_impact = round(schema_gap * schema_weight + 20.0 * mention_weight, 1)

    # v2.5 — 키워드 갭 + 성장 단계 계산
    keyword_gap: ReviewKeywordGap | None = None
    if category and ctx == ScanContext.LOCATION_BASED:
        # location_based 사업장: 네이버 AI 브리핑 핵심 전장
        try:
            keyword_gap = _build_keyword_gap(
                category=category,
                business_name=business_name or "사업장",
                review_excerpts=review_excerpts,
                competitor_review_excerpts=competitor_review_excerpts,
                competitor_excerpts_by_name=competitor_excerpts_by_name,
                business_keywords=business_keywords,
                custom_keywords=custom_keywords,
                excluded_keywords=excluded_keywords,
            )
        except Exception as e:
            _logger.warning(f"keyword_gap 계산 실패 (biz={business_id}): {e}")
    elif category and ctx == ScanContext.NON_LOCATION and review_excerpts:
        # non_location 사업장: 전문 콘텐츠 키워드 분석 (네이버 비해당)
        try:
            from services.keyword_taxonomy import analyze_nonlocation_keywords
            nl_result = analyze_nonlocation_keywords(
                category=category,
                business_name=business_name or "사업장",
                ai_excerpts=review_excerpts,
                excluded_keywords=excluded_keywords,
                business_keywords=custom_keywords or business_keywords,
            )
            # ReviewKeywordGap 형식으로 변환 (non_location 호환)
            keyword_gap = ReviewKeywordGap(
                covered_keywords=nl_result["covered"],
                missing_keywords=nl_result["missing"],
                competitor_only_keywords=[],
                pioneer_keywords=[],
                coverage_rate=nl_result["coverage_rate"],
                top_priority_keyword=nl_result["top_priority_keyword"],
                qr_card_message=nl_result["advice"],
                category_scores={},
            )
        except Exception as e:
            _logger.warning(f"nonlocation keyword_gap 계산 실패 (biz={business_id}): {e}")

    growth_stage = _build_growth_stage(
        my_total_score,
        track1_score=track1_score,
        biz_data=biz_data,
        competitor_scores=competitor_scores,
    )

    # keyword_gap 데이터로 keyword_gap_score dimension reason 보강
    if keyword_gap is not None:
        try:
            updated_dims = []
            for dim in dimensions:
                if dim.dimension_key == "keyword_gap_score":
                    new_reason = _build_gap_reason(
                        "keyword_gap_score", dim.gap_to_top, ctx, keyword_gap=keyword_gap
                    )
                    updated_dims.append(dim.model_copy(update={"gap_reason": new_reason}))
                else:
                    updated_dims.append(dim)
            dimensions = updated_dims
        except Exception as e:
            _logger.warning(f"keyword_gap reason 보강 실패 (biz={business_id}): {e}")

    return GapAnalysis(
        business_id=business_id,
        scan_id=scan_id,
        analyzed_at=datetime.now(timezone.utc),
        context=ctx,
        vs_top=vs_top,
        dimensions=dimensions,
        gap_card_url=gap_card_url,
        estimated_score_if_fixed=estimated_score,
        naver_only_risk=naver_only,
        naver_only_risk_score_impact=naver_only_impact,
        keyword_gap=keyword_gap,
        growth_stage=growth_stage,
        is_competitor_estimated=_is_competitor_estimated,
        top_competitor_collected=_top_collected,
    )


async def analyze_gap_from_db(business_id: str, supabase) -> Optional[GapAnalysis]:
    """DB에서 최신 스캔 + 경쟁사 데이터 로드 후 GapAnalysis 반환"""
    import asyncio
    from db.supabase_client import execute
    from services.keyword_resolver import get_user_keyword_prefs

    # 사업장 정보·키워드 prefs·최신 스캔 — 서로 독립적(모두 business_id만 입력)이라
    # 순차 실행 대신 병렬화(2026-09-05, /gap 엔드포인트 지연 조사 중 발견 — 3개 순차
    # 왕복이 누적돼 다른 대시보드 backend fetch와 경합 시 지연을 키웠음)
    _biz_task = execute(
        supabase.table("businesses")
        .select("id, name, category, region, business_type, review_sample, keywords, blog_url, blog_keyword_coverage, blog_analysis_json, blog_post_count, blog_latest_post_date, blog_analyzed_at, is_smart_place, has_faq, has_intro, has_recent_post, review_count, avg_rating, receipt_review_count, naver_place_id, blog_mention_count, naver_intro_draft, is_franchise")
        .eq("id", business_id)
        .single()
    )
    _scan_task = execute(
        supabase.table("scan_results")
        .select("id, total_score, track1_score, score_breakdown, competitor_scores, naver_result, gemini_result, chatgpt_result, website_check_result, keyword_coverage")
        .eq("business_id", business_id)
        .order("scanned_at", desc=True)
        .limit(1)
    )
    _prefs_task = get_user_keyword_prefs(business_id, supabase)
    # 내 가게 스마트플레이스 항목(메뉴 등) — 비교용 점수(compare_score)에 쓴다. 가장 최근에 읽은 값(place_compare와 같은 출처).
    _sp_task = execute(
        supabase.table("scan_results")
        .select("smart_place_completeness_result")
        .eq("business_id", business_id)
        .not_.is_("smart_place_completeness_result", "null")
        .order("scanned_at", desc=True)
        .limit(1)
    )

    _biz_res, scan_row_res, _prefs, _sp_res = await asyncio.gather(_biz_task, _scan_task, _prefs_task, _sp_task, return_exceptions=True)
    if isinstance(_biz_res, Exception):
        raise _biz_res
    if isinstance(scan_row_res, Exception):
        raise scan_row_res
    if isinstance(_prefs, Exception):
        raise _prefs

    biz_row = _biz_res.data
    if not biz_row:
        return None

    _custom_kw = _prefs.get("custom") or []
    _excluded_kw = _prefs.get("excluded") or []

    context = biz_row.get("business_type") or "location_based"
    category = biz_row.get("category") or ""
    business_name = biz_row.get("name") or ""

    scan_row = scan_row_res.data
    if not scan_row:
        return None

    scan = scan_row[0]
    my_breakdown = scan.get("score_breakdown") or {}
    my_total = float(scan.get("total_score", 0))
    my_track1 = scan.get("track1_score")
    if my_track1 is not None:
        my_track1 = float(my_track1)
    scan_id = scan["id"]

    # 내 가게도 경쟁사와 같은 공식으로 계산한 비교용 점수 — 경쟁사 페이지의 순위·막대 비교 전용(입력이 부족하면 None).
    # 경쟁사 점수가 없어 업종 평균 추정 분기로 가는 경우에도 필요하므로 분기 앞에서 계산한다.
    my_compare = None
    try:
        from services.compare_score import my_compare_score
        _sp_rows = (getattr(_sp_res, "data", None) or []) if not isinstance(_sp_res, Exception) else []
        _sp_auto = (_sp_rows[0].get("smart_place_completeness_result") if _sp_rows else None) or {}
        my_compare = my_compare_score(biz_row, scan, _sp_auto)
    except Exception as _mce:
        _logger.warning(f"my_compare 계산 실패(무시) biz={business_id}: {_mce}")

    # keyword_coverage_rate: DB에 저장된 값 우선 활용 (cold start 방지)
    stored_coverage = scan.get("keyword_coverage")
    keyword_coverage_rate: float | None = float(stored_coverage) if stored_coverage is not None else None

    # 리뷰 발췌문 수집 — 다단계 우선순위로 keyword_gap 계산에 사용
    review_excerpts: list[str] = []
    _seen_excerpts: set[str] = set()

    def _add_excerpt(text: str) -> None:
        """중복 제거하여 발췌문 추가"""
        t = (text or "").strip()
        if t and t not in _seen_excerpts:
            _seen_excerpts.add(t)
            review_excerpts.append(t)

    # 1순위: businesses.review_sample (사용자가 직접 입력한 리뷰 — 가장 신뢰도 높음)
    biz_review_sample = biz_row.get("review_sample") or ""
    if biz_review_sample:
        _add_excerpt(biz_review_sample)

    # 1b순위: businesses.keywords[] (스마트플레이스 등록 키워드 — 이미 등록된 키워드를 missing으로 잘못 표시 방지)
    # 소상공인이 스마트플레이스에 등록한 대표 키워드·소개글 키워드는 AI에게도 노출됨
    # → 이 키워드들은 "있는 키워드"로 인식해야 함
    biz_keywords = biz_row.get("keywords") or []
    if isinstance(biz_keywords, list) and biz_keywords:
        _add_excerpt(" ".join(biz_keywords))  # 공백으로 연결해 단일 텍스트로 처리

    # 1c순위: naver_intro_draft — AI가 생성하거나 사용자가 입력한 스마트플레이스 소개글
    # 소개글에 키워드가 있으면 Naver 색인에도 반영되므로 covered로 처리
    _naver_intro = (biz_row.get("naver_intro_draft") or "").strip()
    if _naver_intro:
        _add_excerpt(_naver_intro)

    # 2순위: naver_result / gemini_result 스캔 결과에서 텍스트 추출
    for result_key in ("naver_result", "gemini_result"):
        result_data = scan.get(result_key) or {}
        if isinstance(result_data, dict):
            # 단일 텍스트 필드 (answer_summary 추가 — single_check_with_competitors 반환값)
            for field in ("excerpt", "context", "mention_text", "review_text", "answer_summary"):
                val = result_data.get(field)
                if isinstance(val, str) and val:
                    _add_excerpt(val)
            # 리스트 형식 필드 (citations 추가 — gemini single_check 반환값)
            for field in ("citations", "excerpts", "reviews", "mentions"):
                items = result_data.get(field)
                if isinstance(items, list):
                    for item in items:
                        if isinstance(item, str):
                            _add_excerpt(item)
                        elif isinstance(item, dict):
                            _add_excerpt(item.get("text") or item.get("excerpt") or "")

    # 3순위: naver_result.top_blogs — 블로그 제목/설명
    naver_result_data = scan.get("naver_result") or {}
    top_blogs = naver_result_data.get("top_blogs") or []
    for blog in top_blogs:
        if isinstance(blog, dict):
            text = blog.get("description") or blog.get("title") or ""
            _add_excerpt(text)

    # 3.5순위: blog_analysis_json.keyword_coverage.present — 실제 블로그 포스트에 등장하는 커버 키워드
    # 리뷰가 없어도 블로그에 키워드가 있으면 "missing"으로 오분류하지 않기 위해 추가
    _blog_kw_json = biz_row.get("blog_analysis_json") or {}
    _blog_kw_cov = _blog_kw_json.get("keyword_coverage")
    _blog_covered_list = (_blog_kw_cov.get("present") if isinstance(_blog_kw_cov, dict) else None) or []
    if isinstance(_blog_covered_list, list) and _blog_covered_list:
        _add_excerpt(" ".join(_blog_covered_list))

    # 4순위: ai_citations 테이블에서 추가 발췌문 (최근 20개)
    try:
        cit_rows = (await execute(
            supabase.table("ai_citations")
            .select("excerpt")
            .eq("business_id", business_id)
            .order("created_at", desc=True)
            .limit(20)
        )).data or []
        for row in cit_rows:
            _add_excerpt(row.get("excerpt") or "")
    except Exception as e:
        _logger.warning(f"ai_citations query failed: {e}")

    # 경쟁사 실제 크롤링 텍스트 조회 (2026-07-13)
    # competitor_place_crawler가 네이버 플레이스 /information, /menu 탭에서 수집한 원문.
    # Gemini의 "이 경쟁사를 언급했을까" 추측(excerpt)은 소상공인급 경쟁사에 대해
    # 거의 항상 빈 문자열을 반환해 실효성이 없었음(실측: 경쟁사 5곳x스캔3회 전부 공백) —
    # 실제 공개 페이지에서 크롤링한 텍스트를 1순위 소스로 사용.
    competitor_place_texts: dict[str, str] = {}  # {경쟁사명: 원문}
    try:
        comp_rows = (await execute(
            supabase.table("competitors")
            .select("name, place_intro_text, place_menu_sample")
            .eq("business_id", business_id)
            .eq("is_active", True)
        )).data or []
        for row in comp_rows:
            name = row.get("name") or ""
            text = " ".join(filter(None, [row.get("place_intro_text"), row.get("place_menu_sample")])).strip()
            if name and text:
                competitor_place_texts[name] = text
    except Exception as e:
        _logger.warning(f"competitors place_text query failed: {e}")

    # 경쟁사 점수 + 리뷰 발췌문 수집 (scan_results.competitor_scores JSONB)
    raw_comp_scores = scan.get("competitor_scores") or {}
    competitor_scores = []
    competitor_review_excerpts: list[str] = []
    competitor_excerpts_by_name: dict[str, str] = {}  # {경쟁사명: excerpt} 경쟁사별 키워드 분류용
    for comp_id, data in raw_comp_scores.items():
        if isinstance(data, dict):
            comp_name = data.get("name", comp_id)
            competitor_scores.append({
                "name": comp_name,
                "score": float(data.get("score", 0)),
                "breakdown": data.get("breakdown", {}),
                "synced": data.get("synced") if isinstance(data.get("synced"), bool) else None,   # 수집 여부(과거 스캔은 None)
            })
            # 1순위: 실제 크롤링 텍스트 / 2순위: Gemini 시뮬레이션 추측 excerpt (scan.py 저장)
            excerpt = data.get("excerpt", "")
            source_text = competitor_place_texts.get(comp_name) or (excerpt if isinstance(excerpt, str) else "")
            if source_text:
                competitor_review_excerpts.append(source_text)
                # 경쟁사 이름별로도 저장 (키워드 출처 추적용)
                if comp_name not in competitor_excerpts_by_name:
                    competitor_excerpts_by_name[comp_name] = source_text
                else:
                    competitor_excerpts_by_name[comp_name] += " " + source_text

    # scan_results.competitor_scores에 없지만 competitors 크롤링 텍스트는 있는 경쟁사도 포함
    # (스캔 이후 신규 등록됐거나 Gemini 매칭 실패로 competitor_scores에서 빠진 경우)
    for comp_name, text in competitor_place_texts.items():
        if comp_name not in competitor_excerpts_by_name:
            competitor_excerpts_by_name[comp_name] = text
            competitor_review_excerpts.append(text)

    # 블로그 진단 결과 — DB에 저장된 분석 결과를 GapAnalysis에 포함
    blog_diagnosis: dict | None = None
    blog_analyzed_at = biz_row.get("blog_analyzed_at")
    if blog_analyzed_at and biz_row.get("blog_url"):
        blog_diagnosis = {
            "blog_url": biz_row.get("blog_url"),
            "keyword_coverage": biz_row.get("blog_keyword_coverage"),
            "post_count": biz_row.get("blog_post_count"),
            "latest_post_date": (
                biz_row["blog_latest_post_date"].isoformat()
                if hasattr(biz_row.get("blog_latest_post_date"), "isoformat")
                else biz_row.get("blog_latest_post_date")
            ),
            "analyzed_at": (
                blog_analyzed_at.isoformat()
                if hasattr(blog_analyzed_at, "isoformat")
                else blog_analyzed_at
            ),
        }

    # 경쟁사 미등록 시 성장 단계만 계산하여 반환 (GapAnalysis 최소 버전)
    if not competitor_scores:
        growth_stage = _build_growth_stage(my_total, track1_score=my_track1, biz_data=biz_row)
        # 경쟁사 없을 때: 내 점수와 업종 평균(55점) 기준 기본 vs_top 생성
        fallback_top_score = max(my_total + 10.0, 55.0)
        fallback_vs_top = CompetitorGap(
            top_competitor_name="업종 평균",
            top_competitor_score=round(fallback_top_score, 1),
            my_score=round(my_total, 1),
            total_gap=round(max(0.0, fallback_top_score - my_total), 1),
            strongest_gap_dimension="경쟁사 데이터 없음",
            closeable_gap=0.0,
        )
        weights = get_weights_for_context(context)
        _raw_fallback_dims = [
            DimensionGap(
                dimension_key=key,
                dimension_label=label,
                my_score=round(my_breakdown.get(key, 0), 1),
                top_score=round(min(100, my_breakdown.get(key, 0) + 15), 1),
                avg_score=55.0,
                gap_to_top=round(max(0, 55.0 - my_breakdown.get(key, 0)), 1),
                gap_reason=f"{label} 보강 우선순위 (경쟁 가게 측정값이 아직 없어 내 가게 측정값 기준으로 정리한 추정)",
                improvement_potential="medium",
                weight=weights.get(key, 0.10),
                priority=0,
            )
            for key, label in _DIMENSION_LABELS.items()
            if not _is_unmeasured_dimension(key, my_breakdown)
        ]
        # gap × weight 내림차순 정렬 후 우선순위 부여 (명세 § 7)
        _raw_fallback_dims.sort(key=lambda d: d.gap_to_top * d.weight, reverse=True)
        fallback_dims = [
            d.model_copy(update={"priority": i + 1})
            for i, d in enumerate(_raw_fallback_dims)
        ]
        # INACTIVE 업종: fallback dims에서도 AI 브리핑 전용 항목 메시지 교체
        from services.score_engine import get_briefing_eligibility
        _fb_eligibility = get_briefing_eligibility(
            category or (biz_row or {}).get("category", ""),
            bool((biz_row or {}).get("is_franchise")),
        )
        if _fb_eligibility == "inactive":
            _naver_only_fb = {"naver_exposure_confirmed", "ai_briefing_score"}
            fallback_dims = [
                d.model_copy(update={
                    "gap_to_top": 0.0,
                    "gap_reason": (
                        f"{d.dimension_label} 항목은 이 업종에서 '플레이스형' 네이버 AI 브리핑 대상이 아닙니다(정보형은 블로그·콘텐츠로 노출 가능). "
                        "ChatGPT·Gemini·Google AI 노출을 위해 구글 비즈니스 프로필과 소개글 최적화에 집중하세요."
                    )
                }) if d.dimension_key in _naver_only_fb else d
                for d in fallback_dims
            ]
        keyword_gap_result = None
        if category and ScanContext(context) == ScanContext.LOCATION_BASED:
            try:
                keyword_gap_result = _build_keyword_gap(
                    category=category,
                    business_name=business_name or "사업장",
                    review_excerpts=review_excerpts or None,
                    competitor_review_excerpts=None,
                    business_keywords=biz_keywords or None,
                    custom_keywords=_custom_kw or None,
                    excluded_keywords=_excluded_kw or None,
                )
            except Exception as e:
                _logger.warning(f"keyword_gap fallback 계산 실패 (biz={business_id}): {e}")
        # keyword_coverage_rate가 있으면 활용
        if keyword_gap_result is None and keyword_coverage_rate is not None and category:
            try:
                keyword_gap_result = _build_keyword_gap(
                    category=category,
                    business_name=business_name or "사업장",
                    review_excerpts=review_excerpts or None,
                    competitor_review_excerpts=None,
                    business_keywords=biz_keywords or None,
                    custom_keywords=_custom_kw or None,
                    excluded_keywords=_excluded_kw or None,
                )
            except Exception as e:
                _logger.warning(f"keyword_gap fallback 계산 실패 (biz={business_id}): {e}")
        return GapAnalysis(
            business_id=business_id,
            scan_id=scan_id,
            analyzed_at=datetime.now(timezone.utc),
            context=ScanContext(context),
            vs_top=fallback_vs_top,
            dimensions=fallback_dims,
            gap_card_url=None,
            estimated_score_if_fixed=min(100.0, round(my_total + 15.0, 1)),
            naver_only_risk=(ScanContext(context) == ScanContext.LOCATION_BASED and my_breakdown.get("schema_seo", 0) < 40),
            naver_only_risk_score_impact=0.0,
            keyword_gap=keyword_gap_result,
            growth_stage=growth_stage,
            blog_diagnosis=blog_diagnosis,
            my_compare=my_compare,
            # 경쟁사 미등록 — "업종 평균"은 실제 표본이 아니라 내 점수 기준 수식(+10/+15/55.0 고정)으로
            # 가공한 값이므로 반드시 추정 플래그를 표시해야 함 (CLAUDE.md "계산 근거 없는 추정 점수" 금지 원칙)
            is_competitor_estimated=True,
        )

    gap_result = analyze_gap(
        business_id=business_id,
        scan_id=scan_id,
        context=context,
        my_breakdown=my_breakdown,
        my_total_score=my_total,
        competitor_scores=competitor_scores,
        category=category,
        business_name=business_name,
        review_excerpts=review_excerpts or None,
        competitor_review_excerpts=competitor_review_excerpts or None,
        track1_score=my_track1,
        biz_data=biz_row,
        competitor_excerpts_by_name=competitor_excerpts_by_name or None,
        business_keywords=biz_keywords or None,
        custom_keywords=_custom_kw or None,
        excluded_keywords=_excluded_kw or None,
    )
    # blog_diagnosis는 analyze_gap() 파라미터가 아니므로 반환 후 주입
    return gap_result.model_copy(update={"blog_diagnosis": blog_diagnosis, "my_compare": my_compare})


_REVIEW_CATEGORIES_BY_TYPE: dict[str, dict[str, list[str]]] = {
    # 음식점·카페·베이커리·바
    "food": {
        "맛·품질":    ["맛있", "맛", "신선", "품질", "재료", "퀄리티"],
        "분위기":     ["분위기", "인테리어", "감성", "예쁜", "아늑", "조용"],
        "서비스":     ["친절", "서비스", "빠른", "응대", "직원", "사장님"],
        "위치·접근":  ["주차", "접근", "위치", "교통", "가깝", "편리"],
        "가격·가성비": ["가성비", "저렴", "합리적", "비싸", "가격"],
    },
    # 뷰티·네일
    "beauty": {
        "시술결과":   ["자연스러운", "예쁜", "발색", "지속력", "퀄리티", "완성도"],
        "서비스":     ["친절", "꼼꼼", "배려", "상담", "추천", "원장님"],
        "위생·분위기": ["깔끔", "청결", "위생", "분위기", "인테리어", "조용"],
        "지속력·관리": ["지속", "유지", "재방문", "관리", "보수", "오래"],
        "가격·가성비": ["가성비", "저렴", "합리적", "비싸", "가격"],
    },
    # 의료·약국·피트니스·요가
    "health": {
        "효과·결과":  ["효과", "호전", "개선", "회복", "통증", "결과"],
        "서비스":     ["친절", "설명", "꼼꼼", "상담", "의사", "선생님"],
        "시설·청결":  ["깔끔", "청결", "넓은", "쾌적", "시설", "위생"],
        "접근성":     ["주차", "접근", "위치", "교통", "가깝", "편리"],
        "가격·비용":  ["가성비", "저렴", "합리적", "비싸", "가격"],
    },
    # 교육·학원
    "education": {
        "수업품질":   ["이해", "설명", "실력", "향상", "효과적", "커리큘럼"],
        "강사":       ["친절", "열정", "꼼꼼", "선생님", "강사", "피드백"],
        "시설":       ["깔끔", "넓은", "쾌적", "시설", "교재", "자료"],
        "스케줄":     ["유연", "조율", "보강", "빠른", "일정", "시간"],
        "가격·가성비": ["가성비", "저렴", "합리적", "비싸", "가격"],
    },
    # 법률·부동산·인테리어·디자인 등 전문직
    "professional": {
        "전문성":     ["전문", "지식", "경험", "실력", "믿음", "노하우"],
        "소통·상담":  ["소통", "상담", "설명", "답변", "빠른", "친절"],
        "결과·만족":  ["만족", "결과", "완성도", "기대", "퀄리티", "성공"],
        "신뢰도":     ["신뢰", "믿음", "추천", "재의뢰", "후기", "인증"],
        "가격·비용":  ["가성비", "저렴", "합리적", "비싸", "가격"],
    },
    # 사진·영상
    "photo": {
        "촬영품질":   ["선명", "화질", "자연스러운", "퀄리티", "보정", "감각"],
        "서비스":     ["친절", "편안", "배려", "포즈", "안내", "작가님"],
        "공간·분위기": ["스튜디오", "넓은", "깔끔", "분위기", "배경", "조명"],
        "결과물·전달": ["당일", "원본", "보정본", "앨범", "빠른", "전달"],
        "가격·가성비": ["가성비", "저렴", "합리적", "비싸", "가격"],
    },
    # 숙박
    "accommodation": {
        "청결도":     ["청결", "깨끗", "위생", "깔끔", "쾌적", "냄새"],
        "시설·편의":  ["시설", "넓은", "편리", "주차", "조식", "편의"],
        "서비스":     ["친절", "응대", "체크인", "직원", "사장님", "빠른"],
        "위치":       ["위치", "접근", "교통", "관광", "가깝", "역"],
        "가격·가성비": ["가성비", "저렴", "합리적", "비싸", "가격"],
    },
    # 반려동물
    "pet": {
        "케어품질":   ["꼼꼼", "예쁜", "완성도", "털", "손질", "전문"],
        "서비스":     ["친절", "배려", "소통", "원장님", "사장님", "안심"],
        "시설·위생":  ["깔끔", "청결", "위생", "넓은", "시설", "환경"],
        "신뢰도":     ["믿음", "신뢰", "추천", "재방문", "안전", "경험"],
        "가격·가성비": ["가성비", "저렴", "합리적", "비싸", "가격"],
    },
    # 자동차·카센터·세차
    "auto": {
        "기술·전문성": ["전문", "실력", "정확", "꼼꼼", "경험", "노하우"],
        "서비스·응대": ["친절", "설명", "소통", "빠른", "사장님", "직원"],
        "품질·신뢰":   ["깔끔", "완성도", "믿음", "튼튼", "재방문", "추천"],
        "시간·편의":   ["신속", "당일", "예약", "대기", "빠른", "편리"],
        "가격·가성비": ["가성비", "저렴", "합리적", "비싸", "가격"],
    },
    # 청소·청소업체
    "cleaning": {
        "청결도·결과": ["깨끗", "청결", "반짝", "먼지", "냄새", "말끔"],
        "꼼꼼함·전문": ["꼼꼼", "구석", "완벽", "정성", "세밀", "전문"],
        "서비스·친절": ["친절", "응대", "연락", "빠른", "사장님", "직원"],
        "시간·편의":   ["신속", "당일", "예약", "시간", "빠른", "편리"],
        "가격·가성비": ["가성비", "저렴", "합리적", "비싸", "가격"],
    },
    # 쇼핑·소매·마트
    "shopping": {
        "상품·품질":   ["품질", "신선", "정품", "좋은", "신뢰", "퀄리티"],
        "구성·다양성": ["다양", "종류", "구비", "취급", "선택", "풍부"],
        "서비스·응대": ["친절", "빠른", "포장", "배송", "직원", "응대"],
        "위치·편의":   ["위치", "주차", "접근", "교통", "가깝", "편리"],
        "가격·가성비": ["가성비", "저렴", "합리적", "비싸", "가격"],
    },
    # 패션·의류·액세서리
    "fashion": {
        "품질·디자인": ["품질", "예쁜", "디자인", "소재", "퀄리티", "완성도"],
        "트렌드·스타일": ["트렌디", "스타일", "감각", "코디", "유행", "독특"],
        "서비스·상담": ["친절", "추천", "상담", "배려", "코디", "직원"],
        "핏·착용감":   ["핏", "사이즈", "편안", "잘맞", "착용감", "여유"],
        "가격·가성비": ["가성비", "저렴", "합리적", "비싸", "가격"],
    },
}

# 업종 → 리뷰 카테고리 그룹 매핑
_CATEGORY_TO_REVIEW_TYPE: dict[str, str] = {
    "restaurant": "food", "cafe": "food", "bakery": "food", "bar": "food",
    "beauty": "beauty", "nail": "beauty",
    "medical": "health", "pharmacy": "health", "fitness": "health", "yoga": "health",
    "education": "education", "tutoring": "education",
    "legal": "professional", "realestate": "professional",
    "interior": "professional", "design": "professional",
    "photo": "photo", "video": "photo",
    "accommodation": "accommodation",
    "pet": "pet",
    "auto": "auto",
    "cleaning": "cleaning",
    "shopping": "shopping",
    "fashion": "fashion",
}

_REVIEW_CATEGORIES_GENERIC: dict[str, list[str]] = {
    "품질":       ["품질", "퀄리티", "완성도", "전문", "실력", "결과"],
    "서비스":     ["친절", "서비스", "빠른", "응대", "직원", "사장님"],
    "분위기·시설": ["분위기", "깔끔", "청결", "쾌적", "넓은", "시설"],
    "위치·접근":  ["주차", "접근", "위치", "교통", "가깝", "편리"],
    "가격·가성비": ["가성비", "저렴", "합리적", "비싸", "가격"],
}


def analyze_review_keyword_distribution(
    biz: dict,
    competitors: list[dict],
) -> dict:
    """
    리뷰 키워드 카테고리별 분포 분석. AI 호출 0회.
    출처 데이터가 없으면 data_unavailable=True 반환.

    biz:         businesses 테이블 row dict (blog_analysis_json 포함)
    competitors: competitors 테이블 row dict 목록 (blog_analysis_json 포함)
    """
    category = (biz.get("category") or "").lower()
    review_type = _CATEGORY_TO_REVIEW_TYPE.get(category)
    REVIEW_CATEGORIES: dict[str, list[str]] = (
        _REVIEW_CATEGORIES_BY_TYPE.get(review_type, _REVIEW_CATEGORIES_GENERIC)
        if review_type
        else _REVIEW_CATEGORIES_GENERIC
    )

    # 내 사업장 리뷰 텍스트 추출 (blog_analysis_json 활용)
    my_text = ""
    blog_json = biz.get("blog_analysis_json") or {}
    if isinstance(blog_json, dict):
        my_text = (
            blog_json.get("combined_text")
            or blog_json.get("review_text")
            or ""
        )
    # review_sample fallback
    if not my_text:
        my_text = biz.get("review_sample") or ""
    # blog_analysis_json.covered_keywords fallback (블로그 분석 후 저장되는 키워드 목록)
    if not my_text and isinstance(blog_json, dict):
        covered = blog_json.get("covered_keywords") or []
        if covered:
            my_text = " ".join(covered)
    # 사업장 등록 키워드 fallback
    if not my_text:
        biz_keywords = biz.get("keywords") or []
        if isinstance(biz_keywords, list) and biz_keywords:
            my_text = " ".join(str(k) for k in biz_keywords)

    if not my_text:
        return {"data_unavailable": True, "reason": "no_review_data"}

    my_dist: dict[str, int] = {}
    for cat, kws in REVIEW_CATEGORIES.items():
        my_dist[cat] = sum(my_text.count(kw) for kw in kws)

    # 경쟁사 평균 분포
    comp_dist: dict[str, float] = {cat: 0.0 for cat in REVIEW_CATEGORIES}
    valid_comps = 0
    for comp in (competitors or []):
        comp_text = ""
        comp_blog = comp.get("blog_analysis_json") or {}
        if isinstance(comp_blog, dict):
            comp_text = (
                comp_blog.get("combined_text")
                or comp_blog.get("review_text")
                or ""
            )
        if not comp_text:
            comp_text = comp.get("review_sample") or ""
        if comp_text:
            valid_comps += 1
            for cat, kws in REVIEW_CATEGORIES.items():
                comp_dist[cat] += sum(comp_text.count(kw) for kw in kws)

    if valid_comps > 0:
        comp_avg: dict[str, float] = {
            cat: round(v / valid_comps, 1) for cat, v in comp_dist.items()
        }
    else:
        comp_avg = {cat: 0.0 for cat in REVIEW_CATEGORIES}

    return {
        "data_unavailable": False,
        "my_distribution": my_dist,
        "competitor_avg": comp_avg,
        "categories": list(REVIEW_CATEGORIES.keys()),
    }
