"""
ActionTools 생성 서비스
도메인 모델 v2.4 § 8 — context별 실행 도구 생성
ActionPlan의 tools 필드를 채우는 역할
"""
import json
import re
import logging
from models.context import ScanContext
from models.action import ActionTools, FAQ, ReviewResponseDraft
from services.briefing_engine import _select_josa

# 카테고리 코드 → 한국어 레이블
_CATEGORY_KO: dict[str, str] = {
    "restaurant": "음식점",
    "cafe": "카페",
    "beauty": "미용·뷰티",
    "clinic": "병원·의원",
    "medical": "병원·의원",
    "fitness": "운동·헬스",
    "academy": "학원·교육",
    "education": "학원·교육",
    "tutoring": "학원·교육",
    "legal": "법률·행정",
    "pet": "반려동물",
    "shopping": "쇼핑몰",
    "photo": "사진·영상",
    "video": "영상·드론",
    "design": "디자인·인쇄",
    "wedding": "웨딩",
    "travel": "여행·숙박",
    "accommodation": "숙박업",
    "auto": "자동차",
    "home": "인테리어·홈",
    "kids": "육아·아동",
    "finance": "금융·보험",
    # 폼 25개 업종 추가 (2026-04-23)
    "bakery": "베이커리·디저트",
    "bar": "주점·술집",
    "nail": "네일아트",
    "pharmacy": "약국",
    "yoga": "요가·필라테스",
    "realestate": "부동산",
    "interior": "인테리어·시공",
    "cleaning": "청소·생활서비스",
    "fashion": "패션·의류",
    "other": "기타",
}

def _ko_category(category: str) -> str:
    """카테고리 코드를 한국어 레이블로 변환 (없으면 원문 반환)"""
    return _CATEGORY_KO.get(category, category)

def _strip_region(region: str) -> str:
    """지역명에서 시/도/군/구 접미사 제거: '창원시 성산구' → '창원'"""
    first = region.strip().split()[0] if region.strip() else region
    return re.sub(r"(특별시|광역시|특별자치시|특별자치도|시|도|군|구)$", "", first)

_logger = logging.getLogger("aeolab")

# 스마트플레이스 체크리스트 (location_based 전용)
_SMART_PLACE_CHECKLIST = [
    "smartplace.naver.com 접속 → 사업장 등록 또는 정보 최신화",
    "업종 카테고리를 2~3개로 정확히 설정 (AI가 업종 분류 기준으로 활용)",
    "영업시간·주소·전화번호 정확히 입력 (불일치 시 AI 추천에서 제외 가능)",
    "대표 사진 10장 이상 업로드 (음식점: 메뉴 사진 필수)",
    "소개글에 지역명 + 업종 키워드 포함 (예: '강남 카페, 핸드드립 전문')",
    "메뉴/서비스 항목을 키워드로 상세히 등록",
    "블로그 리뷰 유도 이벤트 진행 (리뷰 수가 AI 노출 빈도에 직결)",
    "스마트플레이스 예약 기능 활성화 (AI 브리핑 노출 가중치 상승)",
    "카카오맵(place.map.kakao.com)에도 동일 정보로 등록",
]

# SEO 체크리스트 (non_location 전용)
_SEO_CHECKLIST_TEMPLATE = [
    "웹사이트에 AI 인식 정보 코드 추가 (AI가 사업장 정보를 직접 파악하는 데 필요)",
    "Open Graph 태그 추가 (og:title, og:description, og:image) — SNS 공유 + AI 메타데이터 수집",
    "Google Search Console 등록 및 사이트맵 제출",
    "구글 비즈니스 프로필 (google.com/business) 등록",
    "서비스 소개 페이지에 FAQ 섹션 추가 (AI 검색 인용 후보)",
    "블로그/칼럼 정기 발행 (월 2회 이상) — AI가 전문가로 인식",
    "모바일 반응형 디자인 확인 (Google 모바일 우선 색인)",
    "페이지 로딩 속도 3초 이내 최적화 (Core Web Vitals)",
    "SSL 인증서(HTTPS) 적용 확인",
]


def build_keyword_list(
    biz: dict,
    context: str,
    competitor_names: list[str] = None,
) -> list[str]:
    """리뷰·블로그에 사용할 핵심 키워드 목록 생성"""
    keywords = list(biz.get("keywords") or [])

    category = biz.get("category", "")
    name = biz.get("name", "")
    region = biz.get("region", "")

    try:
        ctx = ScanContext(context)
    except ValueError:
        ctx = ScanContext.LOCATION_BASED

    if ctx == ScanContext.LOCATION_BASED and region:
        region_short = _strip_region(region)
        cat_ko = _ko_category(category)
        keywords.insert(0, f"{region_short} {cat_ko}")
        keywords.insert(1, f"{region_short} {name}")

    # 중복 제거, 최대 15개
    seen = set()
    result = []
    for kw in keywords:
        if kw and kw not in seen:
            seen.add(kw)
            result.append(kw)
    return result[:15]


def _blank(hint: str) -> str:
    """사장님이 직접 채워야 하는 빈칸 — 확인되지 않은 사실을 AEOlab이 지어 쓰지 않는다(지침 7번)."""
    return f"[{hint}]"


def _contact(biz: dict) -> str:
    """전화번호를 알 때만 문의처 문장을 붙인다. biz.get('phone', 기본값)은 값이 None이면 기본값을 못 줘 'None'이 찍힌다."""
    phone = biz.get("phone")
    phone = phone.strip() if isinstance(phone, str) else ""
    return f" 문의: {phone}" if phone else ""


def build_faq_list(
    biz: dict,
    context: str,
    count: int = 7,
) -> list[FAQ]:
    """AI 검색 최적화용 FAQ 질문 세트 (context별 쿼리 형태 다름).

    답변은 가게 이름·지역·사장님이 등록한 키워드 같은 확인된 값만 쓰고, 칭찬·예약·주차·경력·자격처럼 확인되지 않은 사실은
    [ ] 빈칸으로 남겨 사장님이 실제 내용을 적게 한다(이전에는 "고객 만족도 높은 서비스"·"정평이 나 있습니다"·"인근 공영주차장도 이용 가능"을
    그대로 복사해 게시할 수 있었다 — 2026-11-05 감사).
    """
    name = biz.get("name") or "우리 가게"
    category = biz.get("category", "")
    region = biz.get("region") or ""
    keywords = biz.get("keywords") or []
    cat_ko = _ko_category(category)
    kw_list = keywords[:3] if keywords else [cat_ko]
    keyword_str = "·".join(kw_list) if kw_list else cat_ko
    kw1 = kw_list[0] if kw_list else cat_ko
    contact = _contact(biz)
    address = biz.get("address")
    address = address.strip() if isinstance(address, str) else ""

    try:
        ctx = ScanContext(context)
    except ValueError:
        ctx = ScanContext.LOCATION_BASED

    if ctx == ScanContext.LOCATION_BASED:
        region_short = _strip_region(region)
        faqs = [
            FAQ(
                question=f"{region_short} {kw1} 어디가 좋아?",
                answer=(
                    f"{name}{_select_josa(name, '을', '를')} 추천드립니다. {region_short}에서 {keyword_str}{_select_josa(keyword_str, '을', '를')} 다룹니다. "
                    f"{_blank('추천하는 이유(대표 메뉴·강점 등)를 실제 내용으로 적어 주세요')}"
                ),
            ),
            FAQ(
                question=f"{region_short} {kw1} 추천해줘",
                answer=(
                    f"{name}{_select_josa(name, '은', '는')} {region_short}에 있는 {cat_ko}입니다. "
                    f"{_blank('다른 곳과 다른 점을 실제 내용으로 적어 주세요')}"
                ),
            ),
            FAQ(
                question=f"{name} 어때?",
                answer=(
                    f"{name}{_select_josa(name, '은', '는')} {region_short}의 {cat_ko}입니다. {keyword_str}{_select_josa(keyword_str, '을', '를')} 다룹니다. "
                    f"{_blank('분위기·가격대·손님 반응 등 실제로 말할 수 있는 내용을 적어 주세요')}"
                ),
            ),
            FAQ(
                question=f"{name} 영업시간은?",
                answer=f"{name}의 영업시간은 네이버 스마트플레이스 또는 카카오맵에서 확인하실 수 있습니다. 방문 전 확인을 권장합니다.{contact}",
            ),
            FAQ(
                question=f"{region_short} {kw1} 예약 방법은?",
                answer=f"{_blank('예약 방법을 실제로 가능한 것만 적어 주세요 — 네이버 예약·전화 등')}{contact}",
            ),
            FAQ(
                question=f"{name} 주차 가능한가요?",
                answer=f"{_blank('주차 가능 여부와 위치를 실제 정보로 적어 주세요')}",
            ),
            FAQ(
                question=f"{name} 위치는 어디예요?",
                answer=(f"{name}{_select_josa(name, '은', '는')} {address}에 있습니다." if address
                        else f"{name}{_select_josa(name, '은', '는')} {region_short}에 있습니다. {_blank('주소와 찾아오는 길을 적어 주세요')}"),
            ),
        ]
    else:
        website = biz.get("website_url")
        website = website.strip() if isinstance(website, str) else ""
        faqs = [
            FAQ(
                question=f"{kw1} 전문가 추천해줘",
                answer=(
                    f"{name}{_select_josa(name, '은', '는')} {cat_ko} 분야에서 {keyword_str} 서비스를 제공합니다. "
                    f"{_blank('경력·전문 분야 등 실제 내용을 적어 주세요')}"
                ),
            ),
            FAQ(
                question=f"{cat_ko} 어디서 받는 게 좋아?",
                answer=(
                    f"{name}에서 {keyword_str} 서비스를 이용해 보실 수 있습니다. "
                    f"{_blank('선택하실 때 도움이 될 실제 강점을 적어 주세요')}"
                ),
            ),
            FAQ(
                question=f"{name} 서비스는 어때?",
                answer=(
                    f"{name}{_select_josa(name, '은', '는')} {keyword_str} 분야의 서비스를 제공합니다. "
                    f"{_blank('진행 방식·특징을 실제 내용으로 적어 주세요')}"
                ),
            ),
            FAQ(
                question=f"{kw1} 비용은 얼마야?",
                answer=f"{_blank('비용 안내 방식(상담 후 견적·정가 등)을 실제 정책대로 적어 주세요')}{contact}",
            ),
            FAQ(
                question=f"{kw1} 온라인으로 받을 수 있어?",
                answer=f"{_blank('온라인·비대면 가능 여부를 실제로 가능한 범위로 적어 주세요')}",
            ),
            FAQ(
                question=f"{name} 포트폴리오 볼 수 있어?",
                answer=(f"{name}의 주요 사례는 {website}에서 확인하실 수 있습니다." if website
                        else f"{name}의 주요 사례는 {_blank('사례를 볼 수 있는 홈페이지·블로그 주소를 적어 주세요')}에서 확인하실 수 있습니다."),
            ),
            FAQ(
                question=f"{cat_ko} 전문가 자격은?",
                answer=f"{_blank('보유 자격·경력을 실제 확인 가능한 내용으로 적어 주세요')}",
            ),
        ]

    return faqs[:count]


def build_blog_template(biz: dict, context: str) -> str:
    """블로그 포스팅 초안 생성 (context별)"""
    name = biz.get("name", "우리 가게")
    category = biz.get("category", "")
    region = biz.get("region", "")
    keywords = biz.get("keywords") or []
    cat_ko = _ko_category(category)
    kw1 = keywords[0] if len(keywords) > 0 else cat_ko
    kw2 = keywords[1] if len(keywords) > 1 else kw1
    kw3 = keywords[2] if len(keywords) > 2 else kw2

    try:
        ctx = ScanContext(context)
    except ValueError:
        ctx = ScanContext.LOCATION_BASED

    if ctx == ScanContext.LOCATION_BASED:
        region_short = _strip_region(region)
        return f"""# {region_short} {kw1} 추천 — {name} 방문 후기

안녕하세요! 오늘은 {region_short}에 위치한 {name}{_select_josa(name, '을', '를')} 소개해드릴게요.

## {name} 소개

{region_short} {cat_ko} 중에서 {kw1}로 유명한 곳인데요, 저도 주변 분들 추천으로 처음 방문하게 되었습니다.

## 방문 후기

매장에 들어서자마자 깔끔한 인테리어가 눈에 띄었어요. 직원분들도 친절하게 안내해주셨고, {kw2} 서비스가 특히 만족스러웠습니다.

## 이용 팁

- 주말에는 미리 예약하는 것을 추천드려요
- 네이버 스마트플레이스에서 실시간 예약 가능
- 주차는 건물 지하 또는 인근 공영주차장 이용

## 총평

{region_short} {kw1}{_select_josa(kw1, '을', '를')} 찾는다면 {name}{_select_josa(name, '을', '를')} 강력 추천합니다. {kw2}·{kw3} 하나만큼은 정말 탁월하더라고요.

📍 위치: {biz.get('address', region)}
📞 문의: 네이버 또는 카카오맵에서 검색

#{region_short}{kw1} #{name} #{kw1} #{kw2}
"""
    else:
        return f"""# {cat_ko} 전문가 추천 — {name} 서비스 이용 후기

{kw1} 서비스를 알아보다가 {name}{_select_josa(name, '을', '를')} 알게 되었어요. 오늘은 실제 이용 경험을 공유해드리겠습니다.

## {name}{_select_josa(name, '은', '는')} 어떤 곳인가요?

{name}{_select_josa(name, '은', '는')} {kw1} 분야 전문 서비스를 제공하는 곳으로, {kw2}에 특화된 노하우를 가지고 있습니다.

## 서비스 이용 과정

처음에는 홈페이지에서 기본 정보를 확인하고, 비대면 상담을 통해 구체적인 서비스 내용을 논의했습니다. 맞춤형 접근 방식이 인상적이었어요.

## 서비스 결과

{kw1} 관련 고민이 많았는데, 전문적인 분석과 실행 방안으로 실질적인 도움을 받을 수 있었습니다.

## 추천 대상

- {kw1} 서비스가 필요하신 분
- 전문가의 체계적인 도움이 필요하신 분
- 비대면으로 편리하게 이용하고 싶으신 분

## 총평

{cat_ko} 서비스를 알아보고 계시다면 {name}에 문의해보세요. 전문성과 친절함을 모두 갖춘 곳입니다.

🌐 홈페이지: {biz.get('website_url', '공식 홈페이지 참조')}

#{kw1} #{kw2} #{cat_ko}전문가 #{name}
"""


def build_smart_place_checklist(biz: dict, naver_data: dict = None) -> list[str]:
    """스마트플레이스 체크리스트 (location_based 전용)

    biz.is_smart_place=True면 이미 완료된 기본 항목은 제외하고
    실제 미완성 항목(FAQ·소개글·소식)만 포함한다.
    """
    # 스마트플레이스 등록 여부: biz 필드 우선, fallback naver_data
    is_sp = biz.get("is_smart_place") or (naver_data or {}).get("is_smart_place", False)
    has_faq = biz.get("has_faq", False)
    has_intro = biz.get("has_intro", False)
    has_recent_post = biz.get("has_recent_post", False)
    review_count = int(biz.get("review_count") or 0)

    if is_sp:
        # 이미 등록·기본정보·사진 완료 → 실제 미완성 항목만 동적 생성
        items = []
        if not has_faq:
            items.append("소개글 하단에 Q&A 섹션 추가 — 고객 자주 묻는 질문 3~5개를 소개글에 작성 (AI가 검색 답변 생성 시 이 글을 참고합니다)")
        if not has_intro:
            items.append("기본정보 탭 → 소개글에 지역명·업종 키워드 포함한 2~3문장 작성 (예: '창원 웨딩스냅·돌스냅 전문')")
        if not has_recent_post:
            items.append("소식 탭 → 최근 작업 사진 1~2장 + 짧은 설명 주 1회 업로드 (최신성 점수 유지)")
        if review_count == 0:
            items.append("리뷰 부탁 문자 발송 — 방문 고객에게 '네이버 리뷰 남겨주세요' 자연스럽게 요청")
        # 카카오맵 등록 여부
        if not (naver_data or {}).get("is_on_kakao") and not biz.get("kakao_place_id"):
            items.append("카카오맵(map.kakao.com)에 동일 정보로 등록 — ChatGPT가 카카오 데이터 활용")
        return items if items else ["현재 스마트플레이스 기본 설정이 완료되어 있습니다. 소개글·소식 탭을 주기적으로 업데이트하세요."]
    else:
        # 미등록: 전체 가이드 표시
        return list(_SMART_PLACE_CHECKLIST)


def build_seo_checklist(website_health: dict = None) -> list[str]:
    """SEO 체크리스트 (non_location 전용) — website_health 결과 반영"""
    checklist = list(_SEO_CHECKLIST_TEMPLATE)

    if website_health:
        # 이미 완료된 항목 제거 (체크 표시로 구분)
        if website_health.get("has_json_ld"):
            checklist = [c for c in checklist if "AI 인식 정보 코드" not in c]
        if website_health.get("has_open_graph"):
            checklist = [c for c in checklist if "Open Graph" not in c]
        if website_health.get("is_https"):
            checklist = [c for c in checklist if "SSL" not in c]
        if website_health.get("is_mobile_friendly"):
            checklist = [c for c in checklist if "모바일" not in c]

    return checklist


def build_review_response_drafts(biz: dict, recent_reviews: list[dict] = None) -> list[ReviewResponseDraft]:
    """리뷰 답변 초안 3개 생성 (긍정/부정/일반)

    리뷰 답변율은 네이버 AI 브리핑·Google AI 추천의 직접 신호.
    recent_reviews: [{"text": str, "rating": int}, ...] — 없으면 템플릿으로 생성
    업종별 키워드·카테고리를 반영해 가게마다 다른 답변 생성.
    """
    name = biz.get("name", "우리 가게")
    category = biz.get("category", "")
    keywords = biz.get("keywords") or []
    kw1 = keywords[0] if len(keywords) > 0 else ""
    kw2 = keywords[1] if len(keywords) > 1 else kw1

    # 업종별 긍정 답변 템플릿 (kw1, kw2 자연 포함)
    def _positive_template() -> str:
        if category in ("restaurant", "cafe", "bakery", "bar"):
            kw_phrase = f"저희 {kw1}을(를) 즐겨주셔서" if kw1 else "방문해 주셔서"
            extra = f" 다음에는 {kw2}도 꼭 드셔보세요." if kw2 and kw2 != kw1 else ""
            return (
                f"소중한 리뷰 감사합니다! {kw_phrase} 정말 기쁩니다. "
                f"앞으로도 맛과 서비스 모두 최선을 다하겠습니다.{extra} 또 방문해 주세요!"
            )
        elif category in ("beauty", "nail"):
            kw_phrase = f"만족스러운 {kw1} 경험을 해주셔서" if kw1 else "방문해 주셔서"
            extra = f" 다음 예약 때 {kw2}도 추천드려요!" if kw2 and kw2 != kw1 else ""
            return (
                f"소중한 리뷰 감사합니다! {kw_phrase} 기쁩니다. "
                f"고객님이 만족하실 수 있도록 항상 최선을 다하겠습니다.{extra} 다시 찾아주세요!"
            )
        elif category in ("medical", "pharmacy"):
            return (
                f"건강 회복에 도움이 되었다니 다행입니다. "
                f"저희 {name}{_select_josa(name, '은', '는')} 환자분의 건강이 최우선입니다. "
                f"앞으로도 전문적이고 따뜻한 서비스로 돕겠습니다. 감사합니다."
            )
        elif category in ("fitness", "yoga"):
            kw_phrase = f"저희 {kw1} 수업이 도움이 되셨다니" if kw1 else "운동하신 결과가 보이시니"
            extra = f" 다음 {kw2} 수업도 함께해요!" if kw2 and kw2 != kw1 else " 앞으로도 함께 열심히 해봐요!"
            return (
                f"소중한 리뷰 감사합니다! {kw_phrase} 정말 보람 있습니다. "
                f"꾸준히 오시면 더 좋은 결과가 있을 거예요.{extra}"
            )
        elif category in ("education", "tutoring"):
            kw_phrase = f"{kw1} 학습 성과가 느껴지신다니" if kw1 else "좋은 결과를 얻으셨다니"
            return (
                f"소중한 리뷰 감사합니다! {kw_phrase} 저희도 기쁩니다. "
                f"앞으로도 최선을 다해 지도하겠습니다. 계속 함께해 주세요!"
            )
        elif category == "pet":
            kw_phrase = f"저희 {kw1} 서비스에 만족해 주셔서" if kw1 else "방문해 주셔서"
            return (
                f"소중한 리뷰 감사합니다! {kw_phrase} 정말 기쁩니다. "
                f"소중한 반려동물을 믿고 맡겨주신 만큼 앞으로도 최선을 다하겠습니다. 또 방문해 주세요!"
            )
        else:
            kw_phrase = f"저희 {kw1}에 만족해 주셔서" if kw1 else "방문해 주셔서"
            return (
                f"소중한 리뷰 감사합니다! {kw_phrase} 정말 기쁩니다. "
                f"앞으로도 더 좋은 서비스로 보답하겠습니다. 또 방문해 주세요!"
            )

    # 업종별 부정 답변 템플릿 (구체적 개선 의지 + 업종 특성)
    def _negative_template() -> str:
        if category in ("restaurant", "cafe", "bakery", "bar"):
            return (
                f"불편을 드려 진심으로 사과드립니다. 말씀하신 내용을 소중히 듣겠습니다. "
                f"재료 신선도와 맛 품질을 즉시 점검하겠습니다. "
                f"다음에 다시 방문해 주신다면 더 나은 {kw1 or '음식과 서비스'}로 보답하겠습니다."
            )
        elif category in ("beauty", "nail"):
            return (
                f"불편을 드려 진심으로 사과드립니다. 고객님의 소중한 말씀 감사히 받겠습니다. "
                f"스타일과 서비스 품질을 즉시 점검하겠습니다. "
                f"다음 방문 시 더 만족스러운 {kw1 or '시술'} 경험을 드릴 수 있도록 최선을 다하겠습니다."
            )
        elif category in ("medical", "pharmacy"):
            return (
                f"불편함을 드려 진심으로 사과드립니다. 소중한 말씀 감사히 받겠습니다. "
                f"진료·서비스 전반을 다시 점검하겠습니다. "
                f"더 나은 의료 서비스를 제공할 수 있도록 개선에 최선을 다하겠습니다."
            )
        elif category in ("fitness", "yoga"):
            return (
                f"불편을 드려 진심으로 사과드립니다. 소중한 말씀 감사히 듣겠습니다. "
                f"수업 진행과 시설 환경을 즉시 점검하겠습니다. "
                f"더 나은 {kw1 or '운동'} 환경을 만들어 드릴 수 있도록 노력하겠습니다."
            )
        else:
            return (
                f"불편을 드려 진심으로 사과드립니다. 소중한 말씀 감사히 받겠습니다. "
                f"{name}{_select_josa(name, '은', '는')} 고객 만족을 최우선으로 생각합니다. "
                f"지적해 주신 부분을 즉시 개선하겠습니다. 다시 한 번 기회를 주시면 더 나은 모습을 보여드리겠습니다."
            )

    # 업종별 중립 답변 템플릿
    def _neutral_template() -> str:
        kw_phrase = f"저희 {kw1}{_select_josa(kw1, '을', '를')} 이용해 주셔서" if kw1 else f"{name}{_select_josa(name, '을', '를')} 이용해 주셔서"
        return (
            f"리뷰 남겨주셔서 감사합니다. {kw_phrase} 감사드립니다. "
            f"더 좋은 서비스로 보답하겠습니다. 또 방문해 주세요!"
        )

    if recent_reviews:
        drafts = []
        for review in recent_reviews[:3]:
            rating = review.get("rating", 5)
            snippet = review.get("text", "")[:50]
            # 리뷰 텍스트에서 주요 단어를 추출해 답변에 반영
            review_text = review.get("text", "")
            # 리뷰에 키워드가 언급된 경우 답변에 포함
            mentioned_kw = ""
            for kw in keywords[:3]:
                if kw and kw in review_text:
                    mentioned_kw = kw
                    break

            if rating >= 4:
                tone = "grateful"
                if mentioned_kw:
                    response = (
                        f"소중한 리뷰 감사합니다! {name}의 {mentioned_kw}에 만족해 주셔서 정말 기쁩니다. "
                        f"앞으로도 더 좋은 서비스로 보답하겠습니다. 또 방문해 주세요!"
                    )
                else:
                    response = _positive_template()
            elif rating <= 2:
                tone = "apologetic"
                response = _negative_template()
            else:
                tone = "neutral"
                response = _neutral_template()
            drafts.append(ReviewResponseDraft(
                review_snippet=snippet,
                rating=rating,
                draft_response=response,
                tone=tone,
            ))
        return drafts

    # 템플릿 기반 (리뷰 데이터 없을 때)
    return [
        ReviewResponseDraft(
            review_snippet="(긍정 리뷰 — 별점 4~5)",
            rating=5,
            draft_response=_positive_template(),
            tone="grateful",
        ),
        ReviewResponseDraft(
            review_snippet="(부정 리뷰 — 별점 1~2)",
            rating=2,
            draft_response=_negative_template(),
            tone="apologetic",
        ),
        ReviewResponseDraft(
            review_snippet="(일반 리뷰 — 별점 3)",
            rating=3,
            draft_response=_neutral_template(),
            tone="neutral",
        ),
    ]


def build_smart_place_faq_answers(biz: dict) -> list[FAQ]:
    """소개글 안 Q&A 섹션 활용을 위한 자주 묻는 질문 초안 (location_based 전용)

    네이버 AI 브리핑 인용 후보 경로:
    스마트플레이스 소개글 안 Q&A 답변이 브리핑 인용 후보가 됨.
    업종별로 고객이 실제로 궁금해하는 질문 세트를 사용.

    답변은 확인된 값(가게 이름·전화번호)과 사장님이 채울 [ ] 빈칸만 쓴다. 단체 예약·포장·체험 수업·보험 적용·시술 시간처럼
    확인되지 않은 사실을 "네, 가능합니다"로 단정하면 사장님이 그대로 게시한다(의료·보험 문구는 특히 위험) — 2026-11-05 감사.
    """
    name = biz.get("name") or "저희 가게"
    category = biz.get("category", "")
    keywords = biz.get("keywords") or []
    cat_ko = _ko_category(category)
    kw_list = keywords[:3] if keywords else [cat_ko]
    kw1 = kw_list[0]
    kw_str = "·".join(kw_list)
    contact = _contact(biz)

    _parking_ans = (
        f"{name} 주변 주차 정보는 네이버 지도에서 확인하실 수 있습니다.{contact}"
    )
    _hours_ans = (
        f"{name}의 영업시간은 네이버 스마트플레이스에서 확인하실 수 있습니다. "
        f"공휴일·임시 휴무는 방문 전 확인을 권장드립니다.{contact}"
    )

    if category in ("restaurant", "cafe", "bakery", "bar"):
        return [
            FAQ(
                question=f"{kw1} 특선 메뉴가 있나요?",
                answer=f"{name}의 대표 메뉴는 {_blank('대표 메뉴를 실제 이름으로 적어 주세요')}입니다. 전체 메뉴는 스마트플레이스에서 확인해 주세요.",
            ),
            FAQ(
                question="포장·배달 되나요?",
                answer=f"{_blank('포장·배달 가능 여부를 실제로 가능한 범위로 적어 주세요')}{contact}",
            ),
            FAQ(
                question="단체 예약 가능한가요?",
                answer=f"{_blank('단체 예약 가능 여부와 인원·조건을 실제 내용으로 적어 주세요')}{contact}",
            ),
            FAQ(question="주차 가능한가요?", answer=_parking_ans),
            FAQ(question="영업시간이 어떻게 되나요?", answer=_hours_ans),
        ]

    elif category in ("beauty", "nail"):
        return [
            FAQ(
                question="예약 없이 방문 가능한가요?",
                answer=f"{_blank('예약 없이 방문 가능한지, 예약이 필요한지 실제 운영 방식을 적어 주세요')}{contact}",
            ),
            FAQ(
                question=f"{kw1} 시술 시간은 얼마나 걸리나요?",
                answer=f"{_blank('시술 시간을 실제 소요 시간으로 적어 주세요')}",
            ),
            FAQ(
                question="가격은 어떻게 되나요?",
                answer=f"{_blank('가격 안내 방식(가격표 위치·상담 후 안내 등)을 실제대로 적어 주세요')}{contact}",
            ),
            FAQ(question="주차 가능한가요?", answer=_parking_ans),
            FAQ(
                question=f"어떤 {kw1} 스타일이 가능한가요?",
                answer=f"{name}{_select_josa(name, '은', '는')} {kw_str} 관련 시술을 다룹니다. {_blank('가능한 스타일·상담 방식을 실제 내용으로 적어 주세요')}",
            ),
        ]

    elif category in ("medical", "pharmacy"):
        # 의료·약국: 진료 항목·예약제·건강보험 적용 여부를 단정하면 의료광고 문제가 될 수 있어 전부 사장님 확인 내용으로 비워 둔다
        return [
            FAQ(
                question=f"{kw1} 진료 가능한가요?",
                answer=f"{name}의 진료 항목은 {_blank('실제 진료 항목을 적어 주세요')}입니다.{contact}",
            ),
            FAQ(
                question="예약 없이 방문 가능한가요?",
                answer=f"{_blank('예약제 여부와 방문 방법을 실제 운영 방식대로 적어 주세요')}{contact}",
            ),
            FAQ(
                question="진료시간이 어떻게 되나요?",
                answer=f"{name}의 진료시간은 네이버 스마트플레이스에서 확인하실 수 있습니다. 공휴일·임시 휴진은 방문 전 확인을 권장드립니다.{contact}",
            ),
            FAQ(
                question="건강보험 적용 되나요?",
                answer=f"{_blank('건강보험 적용 여부를 진료 항목별로 정확히 적어 주세요 — 확인되지 않은 내용은 쓰지 마세요')}{contact}",
            ),
            FAQ(question="주차 가능한가요?", answer=_parking_ans),
        ]

    elif category in ("fitness", "yoga"):
        return [
            FAQ(
                question="첫 방문 체험 수업이 있나요?",
                answer=f"{_blank('체험 수업 운영 여부와 신청 방법을 실제 내용으로 적어 주세요')}{contact}",
            ),
            FAQ(
                question="운동 강도는 어떻게 되나요?",
                answer=f"{_blank('수업 난이도와 대상(초보자 가능 여부 등)을 실제 내용으로 적어 주세요')}",
            ),
            FAQ(
                question="월 수강료가 얼마인가요?",
                answer=f"{_blank('수강료 안내 방식을 실제대로 적어 주세요')}{contact}",
            ),
            FAQ(question="주차 가능한가요?", answer=_parking_ans),
            FAQ(
                question=f"어떤 {kw1} 프로그램이 있나요?",
                answer=f"{name}{_select_josa(name, '은', '는')} {kw_str} 관련 프로그램을 다룹니다. {_blank('프로그램별 특징을 실제 내용으로 적어 주세요')}",
            ),
        ]

    elif category in ("education", "tutoring"):
        return [
            FAQ(
                question="수업 레벨은 어떻게 구분되나요?",
                answer=f"{_blank('수업 레벨 구분 여부와 방식을 실제 내용으로 적어 주세요')}",
            ),
            FAQ(
                question="체험 수업 가능한가요?",
                answer=f"{_blank('체험 수업 운영 여부와 신청 방법을 실제 내용으로 적어 주세요')}{contact}",
            ),
            FAQ(
                question="수업료는 어떻게 되나요?",
                answer=f"{_blank('수업료 안내 방식을 실제대로 적어 주세요')}{contact}",
            ),
            FAQ(
                question="선생님 경력은 어떻게 되나요?",
                answer=f"{_blank('강사 경력·자격을 실제 확인 가능한 내용으로 적어 주세요')}",
            ),
            FAQ(
                question="온라인 수업도 되나요?",
                answer=f"{_blank('온라인 수업 가능 여부를 실제대로 적어 주세요')}{contact}",
            ),
        ]

    elif category == "pet":
        return [
            FAQ(
                question=f"{kw1} 전문 서비스가 있나요?",
                answer=f"{name}의 서비스는 {_blank('제공하는 서비스를 실제 항목으로 적어 주세요')}입니다.{contact}",
            ),
            FAQ(
                question="미용 예약 없이 방문 가능한가요?",
                answer=f"{_blank('예약 필요 여부와 방문 방법을 실제 운영 방식대로 적어 주세요')}{contact}",
            ),
            FAQ(
                question="반려동물 크기 제한이 있나요?",
                answer=f"{_blank('반려동물 크기·종 제한 여부를 실제 기준으로 적어 주세요')}{contact}",
            ),
            FAQ(question="주차 가능한가요?", answer=_parking_ans),
            FAQ(
                question="어떤 브랜드 제품을 사용하나요?",
                answer=f"{_blank('사용하는 제품·브랜드를 실제 내용으로 적어 주세요')}",
            ),
        ]

    else:
        # other 및 나머지 업종 — keywords 반영한 기본 FAQ
        region_short = _strip_region(biz.get("region") or "")
        return [
            FAQ(
                question=f"{region_short} {kw1} 추천할 수 있나요?",
                answer=(
                    f"{name}{_select_josa(name, '을', '를')} 추천드립니다. {region_short}에서 {kw_str}{_select_josa(kw_str, '을', '를')} 다룹니다. "
                    f"{_blank('추천하는 이유를 실제 내용으로 적어 주세요')}"
                ),
            ),
            FAQ(question="영업시간이 어떻게 되나요?", answer=_hours_ans),
            FAQ(question="주차가 가능한가요?", answer=_parking_ans),
            FAQ(
                question="예약이 필요한가요?",
                answer=f"{_blank('예약 필요 여부와 방법을 실제 운영 방식대로 적어 주세요')}{contact}",
            ),
            FAQ(
                question=f"{name}의 대표 서비스는 무엇인가요?",
                answer=f"{name}{_select_josa(name, '은', '는')} {kw_str}{_select_josa(kw_str, '을', '를')} 다룹니다. {_blank('대표 서비스와 특징을 실제 내용으로 적어 주세요')}",
            ),
        ]


def build_review_request_message(
    biz: dict,
    top_priority_keyword: str | None = None,
    missing_keywords: list[str] | None = None,
) -> str:
    """QR코드·영수증·테이블 카드에 넣을 리뷰 유도 문구

    리뷰 수 증가 → review_quality 점수 상승 → AI 검색 추천 확률 상승

    키워드 타겟팅:
    - top_priority_keyword가 있으면 그 키워드를 자연스럽게 유도
    - 네이버 리뷰 정책 엄수: 리워드 제공 암시 금지 (정책 위반 시 리뷰 삭제 + 제재)
    """
    from services.keyword_taxonomy import build_qr_message as _qr_msg

    name = biz.get("name", "저희 가게")
    naver_place_id = biz.get("naver_place_id", "")

    naver_url = (
        f"https://map.naver.com/p/entry/place/{naver_place_id}"
        if naver_place_id else f"네이버 지도에서 '{name}' 검색 후 리뷰 작성"
    )

    # 손님에게 "이용하신 경험을 남겨 주세요"라고 부탁하는 문구이므로 사장님이 등록한 키워드만 쓴다.
    # 업종 키워드 풀의 '부족 키워드'(예: beauty 풀의 '염색 전문'·'탈모 케어')는 이 가게가 하지 않는 서비스일 수
    # 있어, 마사지샵 손님에게 염색·탈모 경험을 부탁하는 문구가 나갔다(2026-11-05 실가이드 점검).
    # 사장님이 '제외'한 키워드는 등록 키워드에 남아 있어도 쓰지 않는다(제외 API는 keywords에서 지우지 않는다).
    from services.keyword_taxonomy import drop_excluded

    def _nk(s: object) -> str:
        return str(s).replace(" ", "").lower()

    _excl = biz.get("excluded_keywords")
    _keywords = drop_excluded(biz.get("keywords"), _excl)
    _registered = {
        _nk(k)
        for k in _keywords + drop_excluded(biz.get("custom_keywords"), _excl)
        if k.strip()
    }
    if top_priority_keyword and _nk(top_priority_keyword) not in _registered:
        top_priority_keyword = None
    if missing_keywords:
        missing_keywords = [k for k in missing_keywords if _nk(k) in _registered]

    # top_priority_keyword 없으면 (제외 반영한) 등록 키워드[0]으로 자동 대체
    if not top_priority_keyword and _keywords:
        top_priority_keyword = _keywords[0]
    if not missing_keywords and _keywords:
        missing_keywords = _keywords[1:3]

    # 키워드 타겟팅 문구 (있을 경우)
    if top_priority_keyword:
        keyword_msg = _qr_msg(
            top_priority_keyword=top_priority_keyword,
            missing_keywords=missing_keywords or [],
            business_name=name,
        )
    else:
        keyword_msg = f"오늘 {name} 방문 어떠셨나요? 솔직한 경험을 짧게 남겨주시면 감사하겠습니다."

    return (
        f"{keyword_msg}\n\n"
        f"📝 네이버 리뷰 작성: {naver_url}"
    )


def build_naver_post_template(biz: dict) -> str:
    """스마트플레이스 '소식' (공지사항) 등록용 초안 (location_based 전용)

    블로그 글쓰기가 어려운 소상공인용 대안.
    스마트플레이스 소식은 네이버 검색 결과와 AI 브리핑에 직접 노출됨.
    200~300자 단문으로 작성.
    """
    name = biz.get("name", "저희 가게")
    category = biz.get("category", "")
    region = biz.get("region", "")
    region_short = _strip_region(region)
    cat_ko = _ko_category(category)
    keywords = biz.get("keywords") or []
    kw_list = keywords[:3] if keywords else [cat_ko]
    kw1 = kw_list[0]
    kw_str = "·".join(kw_list)

    # 확인되지 않은 사실을 사장님이 그대로 게시하는 글에 쓰지 않는다(지침 7번, 2026-11-04 체험 가이드 실측):
    #  - biz.get('phone', 기본값)은 키가 있고 값이 None이면 기본값을 주지 못해 "📞 문의: None"이 그대로 게시됐다
    #  - "📌 예약: 네이버 예약"은 예약 연동을 확인하지 않고 무조건 넣었다(점검 결과 has_reservation=False여도)
    #  - "꾸준히 사랑받고 있습니다"는 근거 없는 평판 주장이다
    phone = (biz.get("phone") or "").strip() if isinstance(biz.get("phone"), str) else ""
    address = (biz.get("address") or "").strip() if isinstance(biz.get("address"), str) else ""
    lines = [
        f"✨ {name} 소식\n",
        f"{region_short} {kw1}{_select_josa(kw1, '을', '를')} 찾고 계신가요?\n",
        f"{name}{_select_josa(name, '은', '는')} {kw_str}{_select_josa(kw_str, '을', '를')} 다루는 곳입니다.",
        "최신 메뉴와 이벤트 정보는 네이버 스마트플레이스에서 확인하세요!\n",
    ]
    if biz.get("naver_reservation_linked") is True:
        lines.append("📌 예약: 네이버 예약")
    if phone:
        lines.append(f"📞 문의: {phone}")
    where = address or (region or "").strip()
    if where:
        lines.append(f"📍 위치: {where}")
    return "\n".join(lines)


async def build_action_tools(
    biz: dict,
    context: str,
    website_health: dict = None,
    naver_data: dict = None,
    scan_id: str = None,
    recent_reviews: list[dict] = None,
    keyword_gap: dict | None = None,
) -> ActionTools:
    """ActionTools 전체 생성 (guide_generator.py에서 호출)

    v2.6 추가: direct_briefing_paths — 고객 없이 오늘 당장 할 수 있는 AI 브리핑 강화 4경로
    """
    try:
        ctx = ScanContext(context)
    except ValueError:
        ctx = ScanContext.LOCATION_BASED

    # JSON-LD 스키마 생성 (schema_generator.py 재사용)
    json_ld = await _generate_json_ld(biz)

    # FAQ 목록 (context별)
    faq_list = build_faq_list(biz, context)

    # 키워드 목록
    keyword_list = build_keyword_list(biz, context)

    # 블로그 포스팅 초안
    blog_template = build_blog_template(biz, context)

    # 스마트플레이스 체크리스트 (location_based 전용)
    smart_place = build_smart_place_checklist(biz, naver_data) if ctx == ScanContext.LOCATION_BASED else None

    # SEO 체크리스트 (non_location 전용)
    seo_checklist = build_seo_checklist(website_health) if ctx == ScanContext.NON_LOCATION else None

    # v2.4 추가 — 소상공인 즉시 활용 도구
    review_drafts = build_review_response_drafts(biz, recent_reviews)

    smart_place_faq = build_smart_place_faq_answers(biz) if ctx == ScanContext.LOCATION_BASED else None

    # v2.5 — keyword_gap이 있으면 1순위 키워드 타겟팅 QR 문구 생성
    top_kw = keyword_gap.get("top_priority_keyword") if keyword_gap else None
    missing_kws = keyword_gap.get("missing_keywords") if keyword_gap else None
    comp_only_kws = keyword_gap.get("competitor_only_keywords") if keyword_gap else None
    covered_kws = keyword_gap.get("covered_keywords") if keyword_gap else None
    coverage_rate = keyword_gap.get("coverage_rate", 0.0) if keyword_gap else 0.0

    review_request = build_review_request_message(biz, top_kw, missing_kws)

    naver_post = build_naver_post_template(biz) if ctx == ScanContext.LOCATION_BASED else None

    # v2.6 — AI 브리핑 직접 관리 경로 (location_based 전용)
    # v3.1 — build_briefing_paths() 사용: 경로 A~D + 리스트 블로그(E) + 커뮤니티(F) + naver_map_url
    direct_paths: list[dict] = []
    briefing_summary = ""
    naver_map_url = ""
    if ctx == ScanContext.LOCATION_BASED and keyword_gap:
        try:
            from services.briefing_engine import build_briefing_paths
            review_excerpts_for_path = [
                r.get('excerpt') or r.get('text') or ''
                for r in (recent_reviews or [])
                if r.get('excerpt') or r.get('text')
            ][:5]
            _comp_kw_sources = keyword_gap.get("competitor_keyword_sources") if keyword_gap else None
            briefing_result = build_briefing_paths(
                biz=biz,
                missing_keywords=missing_kws or [],
                competitor_only_keywords=comp_only_kws or [],
                existing_keywords=covered_kws or [],
                review_excerpts=review_excerpts_for_path or None,
                competitor_keyword_sources=_comp_kw_sources,
            )
            direct_paths = briefing_result.get("paths", [])
            briefing_summary = briefing_result.get("summary", "")
            naver_map_url = briefing_result.get("naver_map_url", "")
        except Exception as e:
            _logger.warning(f"direct_briefing_paths 생성 실패: {e}")

    return ActionTools(
        json_ld_schema=json_ld,
        faq_list=faq_list,
        keyword_list=keyword_list,
        blog_post_template=blog_template,
        smart_place_checklist=smart_place,
        seo_checklist=seo_checklist,
        review_response_drafts=review_drafts,
        smart_place_faq_answers=smart_place_faq,
        review_request_message=review_request,
        naver_post_template=naver_post,
        direct_briefing_paths=direct_paths,
        briefing_summary=briefing_summary,
        naver_map_url=naver_map_url,
    )


# ── v3.6 — 7일 액션 카드 (2026-04-24) ────────────────────────────────────
def pick_top_action(scan_result: dict, biz_category: str, keyword_gap=None) -> dict:
    """가장 효과 큰 1가지 행동을 골라 카드 페이로드를 반환 (AI 호출 0).

    기존 score_breakdown + briefing_engine 템플릿만으로 결정.
    신규 가입자가 7일 안에 끝낼 수 있는 단일 행동을 우선시한다.

    Args:
        scan_result: scan_results 행 (score_breakdown, naver_result, gemini_result 등)
        biz_category: businesses.category (예: 'restaurant')

    Returns:
        {
            "action_type":      "smartplace_faq" | "review_reply" | "blog_keyword" | "smart_place" | "intro",
            "title":            "스마트플레이스 소개글에 Q&A 1개 추가하기",
            "description":      "...",
            "expected_impact":  "네이버 AI 검색에 내 가게 노출 시작 — 2~4주 후 확인 권장",
            "estimated_time_min": 5,
            "copy_template":    "Q: ...\nA: ..."
        }
    """
    breakdown = (scan_result or {}).get("score_breakdown") or {}
    naver = (scan_result or {}).get("naver_result") or {}

    sp_score = float(breakdown.get("smart_place_completeness") or 0)
    kw_score = float(breakdown.get("keyword_gap_score") or 0)
    review_count = int(naver.get("review_count") or 0)
    has_faq = bool(naver.get("has_faq"))
    has_intro = bool(naver.get("has_intro"))
    has_recent_post = bool(naver.get("has_recent_post"))

    cat_ko = _ko_category(biz_category or "") or "우리 업종"

    # 업종 브리핑 자격 (ACTIVE/LIKELY vs INACTIVE)
    from services.score_engine import BRIEFING_ACTIVE_CATEGORIES, BRIEFING_LIKELY_CATEGORIES
    _cat_key = (biz_category or "").strip().lower()
    _is_briefing_eligible = _cat_key in BRIEFING_ACTIVE_CATEGORIES or _cat_key in BRIEFING_LIKELY_CATEGORIES

    # 우선순위 결정 (효과/난이도 기준)
    # 1) 스마트플레이스 미등록 — 모든 작업의 토대
    if sp_score < 30:
        return {
            "action_type": "smart_place",
            "title": "스마트플레이스 등록 또는 정보 보강",
            "description": (
                "AI 검색 노출의 가장 기본인 네이버 스마트플레이스가 비어있거나 미등록 상태입니다. "
                "주소·전화번호·영업시간·대표 사진을 채우면 이후 모든 개선의 바탕이 됩니다."
            ),
            "expected_impact": "AI 검색 노출 기반 조성 — 모든 항목의 첫 단계",
            "estimated_time_min": 15,
            "copy_template": (
                "[ ] 업종 카테고리 2~3개 정확히 설정\n"
                "[ ] 영업시간·주소·전화번호 입력\n"
                "[ ] 대표 사진 10장 이상 업로드\n"
                "[ ] 소개글에 지역+업종 키워드 포함"
            ),
            "action_url": "https://smartplace.naver.com",
        }

    # 2) 소개글 Q&A 미작성 — AI 브리핑 인용 후보 핵심 경로 (구 FAQ 탭 폐기 → 소개글로 이전)
    if not has_faq:
        # keyword_gap.competitor_only_keywords 있으면 구체 키워드 포함
        faq_kw_hint = ""
        faq_copy = (
            "▶ 소개글 하단에 아래 Q&A를 추가하세요\n"
            "※ 수정 방법: [ ] 안 내용을 바꾸고, 선택지가 있는 줄은 해당하는 1줄만 남긴 뒤 나머지를 삭제하세요\n\n"
            "Q: 주차 가능한가요?\n"
            "A (주차 가능): 매장 앞 무료 주차 [X]대 가능합니다. 인근 공영주차장도 이용하실 수 있습니다.\n"
            "A (주차 불가): 전용 주차공간은 없으며, 인근 공영주차장(도보 [X분])을 이용하실 수 있습니다.\n"
            "→ 위 두 줄 중 해당하는 1줄만 남기고 나머지 삭제\n\n"
            "Q: 예약 가능한가요?\n"
            "A: [예약 방법은 실제 운영 중인 것만 적어 주세요. 예: 전화([전화번호]), 네이버 예약]"
        )
        try:
            if keyword_gap is not None:
                comp_only = getattr(keyword_gap, "competitor_only_keywords", None) or []
                if not comp_only and isinstance(keyword_gap, dict):
                    comp_only = keyword_gap.get("competitor_only_keywords") or []
                if comp_only:
                    top_kw = comp_only[0]
                    faq_kw_hint = f" 특히 경쟁사가 사용 중인 '{top_kw}' 키워드를 소개글 Q&A에 포함하면 AI 브리핑 인용 후보 가능성이 높아집니다."
                    faq_copy = (
                        "▶ 소개글 하단에 아래 Q&A를 추가하세요\n"
                        "※ 수정 방법: [ ] 안 내용을 바꾸고, 선택지가 있는 줄은 해당하는 1줄만 남긴 뒤 나머지를 삭제하세요\n\n"
                        f"Q: {top_kw} 관련 질문 (예: '{top_kw}도 가능한가요?')\n"
                        f"A: [{top_kw} 제공 여부를 확인한 뒤 답변을 작성하세요. 제공하지 않으면 이 Q&A는 지우세요]. [문의 방법은 실제 운영 중인 것만 적어 주세요]\n\n"
                        "Q: 주차 가능한가요?\n"
                        "A (주차 가능): 매장 앞 무료 주차 [X]대 가능합니다.\n"
                        "A (주차 불가): 전용 주차공간은 없으며, 인근 공영주차장(도보 [X분])을 이용하실 수 있습니다.\n"
                        "→ 위 두 줄 중 해당하는 1줄만 남기고 나머지 삭제\n\n"
                        "Q: 예약 가능한가요?\n"
                        "A: [예약 방법은 실제 운영 중인 것만 적어 주세요. 예: 전화([전화번호]), 네이버 예약]"
                    )
        except Exception as e:
            _logger.warning(f"pick_top_action 소개글 Q&A 키워드 주입 실패: {e}")
        if _is_briefing_eligible:
            _desc = (
                f"손님이 네이버에서 '{cat_ko} 추천'을 검색하면 AI가 소개글 Q&A에서 답을 찾아 가게를 소개합니다. "
                f"Q&A 1개만 추가해도 AI가 내 가게를 검색 답변에 포함할 가능성이 높아집니다."
                f"{faq_kw_hint}"
            )
            _impact = "네이버 AI 검색에 내 가게 노출 가능 — 2~4주 후 확인 권장"
        else:
            _desc = (
                f"손님이 네이버·ChatGPT에서 '{cat_ko} 추천'을 검색할 때, AI가 소개글 Q&A를 참고해 가게를 답변에 포함합니다. "
                f"Q&A 1개만 추가해도 검색 노출 가능성이 높아집니다."
                f"{faq_kw_hint}"
            )
            _impact = "AI탭·네이버 검색 노출 강화 — 2~4주 후 확인 권장"
        return {
            "action_type": "smartplace_intro_qa",
            "title": "소개글에 Q&A 섹션 추가하기",
            "description": _desc,
            "expected_impact": _impact,
            "estimated_time_min": 5,
            "copy_template": faq_copy,
            "action_url": "https://smartplace.naver.com",
        }

    # 3) 리뷰 답변 — 미답변 리뷰가 있을 때 가장 빠른 신호 강화
    if review_count >= 3:
        return {
            "action_type": "review_reply",
            "title": "최근 리뷰 1개에 키워드 담아 답변하기",
            "description": (
                "사장님 답변에 가게 강점 키워드를 담으면 네이버가 내 가게 특징을 더 정확하게 파악합니다. "
                "네이버 플레이스 플러스 AI 답글 도구로 초안을 받은 뒤, "
                "업종 핵심 키워드가 포함됐는지 확인하고 등록해 주세요. "
                "(AI 초안에는 키워드가 빠질 수 있으니 직접 한 단어 추가하면 도움이 될 수 있습니다.)"
            ),
            "expected_impact": "네이버 검색 키워드 인식 강화 — 효과 3~7일 이내",
            "estimated_time_min": 3,
            "copy_template": (
                "안녕하세요, {업장명}입니다.\n"
                "방문해 주셔서 진심으로 감사드립니다.\n"
                "{핵심키워드}를(을) 좋게 봐주셔서 큰 힘이 됩니다.\n"
                "다음 방문도 기다리고 있겠습니다."
            ),
            "action_url": "https://smartplace.naver.com",
        }

    # 4) 소개글 미작성
    if not has_intro:
        return {
            "action_type": "intro",
            "title": "스마트플레이스 소개글 작성",
            "description": (
                "소개글은 AI가 가게의 정체성을 파악하는 첫 정보입니다. "
                "지역명+업종+우리만의 강점 키워드를 200~300자로 작성해 주세요."
            ),
            "expected_impact": "AI 가게 인식 개선 — 효과 2~4주",
            "estimated_time_min": 10,
            "copy_template": (
                "{지역명} {업종명} 전문점입니다.\n"
                "주력 메뉴/서비스: ...\n"
                "특징: ...\n"
                "고객 후기에 자주 등장하는 키워드를 자연스럽게 포함해 주세요."
            ),
            "action_url": "https://smartplace.naver.com",
        }

    # 5) 소식 업데이트가 7일 이상 끊겼을 때
    if not has_recent_post:
        return {
            "action_type": "post",
            "title": "스마트플레이스 소식 1건 올리기",
            "description": (
                "소식이 7일 이상 끊기면 AI 브리핑 최신성 점수가 떨어집니다. "
                "이번 주 신메뉴·이벤트·휴무 안내 중 하나를 짧게 올려주세요."
            ),
            "expected_impact": "최신성 점수 유지 — 효과 3~7일",
            "estimated_time_min": 3,
            "copy_template": (
                "📢 이번 주 안내\n"
                "신메뉴 출시 / 이벤트 / 휴무 등 한 가지만 골라 짧게 올려주세요.\n"
                "키워드 1~2개를 자연스럽게 포함하면 AI 노출에 도움이 됩니다."
            ),
            "action_url": "https://smartplace.naver.com",
        }

    # 6) 키워드 갭 — 위 모두 통과한 경우 블로그 1편으로 보강
    if kw_score < 60:
        blog_kw_desc = "경쟁사에는 있고 내 가게엔 없는 키워드를 블로그 1편으로 다뤄 AI 노출을 넓혀 보세요."
        blog_copy = (
            "제목: {지역명} {업종명}, 손님이 자주 묻는 질문 정리\n"
            "본문 구성:\n"
            "1) 주차/예약 안내\n"
            "2) 인기 메뉴/서비스 TOP3\n"
            "3) 방문 동선·팁\n"
            "→ 키워드를 H2 소제목에 1개씩 배치"
        )
        try:
            if keyword_gap is not None:
                comp_only = getattr(keyword_gap, "competitor_only_keywords", None) or []
                if not comp_only and isinstance(keyword_gap, dict):
                    comp_only = keyword_gap.get("competitor_only_keywords") or []
                if comp_only:
                    kw_str = ", ".join(comp_only[:3])
                    blog_kw_desc = (
                        f"경쟁사가 사용 중인 '{kw_str}' 키워드를 블로그 1편으로 다뤄 "
                        "AI 브리핑 노출을 넓혀 보세요."
                    )
                    top_kw = comp_only[0]
                    blog_copy = (
                        f"제목: {{지역명}} {{업종명}}, {top_kw} 관련 안내\n"
                        f"본문 구성:\n"
                        f"1) {top_kw} 관련 자주 묻는 질문\n"
                        "2) 인기 메뉴/서비스 TOP3\n"
                        "3) 방문 동선·팁\n"
                        f"→ '{top_kw}' 등 키워드를 H2 소제목에 자연스럽게 배치"
                    )
        except Exception as e:
            _logger.warning(f"pick_top_action blog 키워드 주입 실패: {e}")
        return {
            "action_type": "blog_keyword",
            "title": "블로그 1편으로 누락된 키워드 보강",
            "description": f"기본기는 갖춰졌습니다. {blog_kw_desc}",
            "expected_impact": "키워드 커버리지 확장 — 효과 3~8주",
            "estimated_time_min": 30,
            "copy_template": blog_copy,
            "action_url": "https://blog.naver.com",
        }

    # 모든 조건 통과 — 유지 보수성 행동
    return {
        "action_type": "review_reply",
        "title": "주간 리뷰 1건 답변으로 신호 유지",
        "description": (
            "기본 항목이 모두 갖춰졌습니다. 주 1회 리뷰 답변만 유지하면 AI 신호가 안정됩니다."
        ),
        "expected_impact": "AI 신호 안정 유지 — 주 1회 권장",
        "estimated_time_min": 3,
        "copy_template": (
            "안녕하세요, {업장명}입니다.\n"
            "방문해 주셔서 감사합니다.\n"
            "다음 방문도 기다리고 있겠습니다."
        ),
        "action_url": "https://smartplace.naver.com",
    }


async def _generate_json_ld(biz: dict) -> str:
    """JSON-LD 구조화 데이터 생성 (기본 LocalBusiness 스키마).

    2026-08-09 발견: 과거 여기서 services.schema_generator.generate_schema를
    import하려 했으나 그 함수는 존재한 적이 없어(실제 사용자 대상 JSON-LD 생성은
    routers/schema_gen.py에 완전히 이관·통합됨, generate_local_business_schema는
    이제 빈 stub) 매번 ImportError로 폴백만 반환했었다. 프론트엔드 어디서도 이
    guide.tools_json.json_ld_schema 값을 읽지 않는 것도 확인됨(순수 죽은 코드) —
    실패할 수밖에 없던 import 시도를 제거하고 실제 쓰이던 폴백을 그대로 정식 구현으로 정리.
    """
    name = biz.get("name", "")
    return f'''<script type="application/ld+json">
{{
  "@context": "https://schema.org",
  "@type": "LocalBusiness",
  "name": "{name}",
  "address": {{
    "@type": "PostalAddress",
    "addressLocality": "{biz.get('region', '')}",
    "streetAddress": "{biz.get('address', '')}"
  }},
  "telephone": "{biz.get('phone', '')}",
  "url": "{biz.get('website_url', '')}"
}}
</script>'''
