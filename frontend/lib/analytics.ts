import { sendVisitAction } from "@/lib/visit";

/**
 * GA4 이벤트 트래킹 헬퍼
 *
 * - window.gtag 안전 호출 (정의되지 않은 환경에서도 에러 없음)
 * - SSR 환경에서도 안전 (window 가드)
 * - GA4_ID가 없으면 gtag 자체가 미정의 → 자동 no-op
 */

type GtagFn = (
  command: "event" | "config" | "set" | "consent" | "js",
  ...args: unknown[]
) => void;

declare global {
  interface Window {
    gtag?: GtagFn;
    dataLayer?: unknown[];
  }
}

/**
 * 임의의 GA4 이벤트 발송
 */
export function trackEvent(name: string, params?: Record<string, unknown>): void {
  if (typeof window === "undefined") return;
  try {
    // 자체 방문 통계 — 허용 목록에 있는 행동만 우리 서버에도 남긴다(GA4 설치 여부와 무관)
    sendVisitAction(name, params);
    if (typeof window.gtag === "function") {
      window.gtag("event", name, params ?? {});
    }
  } catch {
    // GA4 미설치 환경 또는 차단 시 무시
  }
}

/**
 * 사장님 계산기 사용 — 유효한 결과가 처음 나온 시점에 화면(도구)당 한 번. tool: 'break-even' | 'labor-cost' 등.
 * 입력한 값은 보내지 않는다(어떤 도구를 썼는지만).
 */
export function trackCalculatorUsed(tool: string): void {
  trackEvent("calculator_used", { tool });
}

/**
 * 무료 체험 스캔 중 이탈 — 스캔 진행 화면에서 페이지를 벗어난 경우 (step_index: 이탈 시점의 진행 단계)
 * 페이지 종료 시점이라 beacon 전송을 지정한다.
 */
export function trackTrialScanAbort(stepIndex: number): void {
  trackEvent("trial_scan_abort", { step_index: stepIndex, transport_type: "beacon" });
}

/**
 * CTA 클릭 — location: 'hero' | 'final' | 'header' 등 위치 식별
 * extra: 헤드라인 인덱스 등 추가 컨텍스트
 */
export function trackCTA(location: string, label: string, extra?: Record<string, unknown>): void {
  trackEvent("cta_click", { location, label, ...(extra ?? {}) });
}

/**
 * 무료 진단 시작 — industry: 업종 키 (restaurant, cafe 등) 또는 'unknown'
 */
export function trackTrialStart(industry?: string): void {
  trackEvent("trial_start", { industry: industry ?? "unknown" });
}

/**
 * 체험을 시작하기 전 입력 단계 — step: '화면/단계'(home/typed, trial/empty 등). 단계마다 세션당 1회.
 * 검색어·가게 이름은 보내지 않는다(어느 단계까지 갔는지만).
 */
export function trackTrialInput(step: string): void {
  if (!claimSessionFlag(`trial_input_${step}`)) return;
  trackEvent("trial_input_step", { step });
}

/**
 * 플랜 추천 라디오 선택 → 추천 플랜 표시
 */
export function trackPlanRecommend(plan: string): void {
  trackEvent("plan_recommend_select", { plan });
}

/**
 * Trial → Claim → Signup → Attach 전환 깔때기
 * - gate_shown   : ClaimGate 노출
 * - submitted    : 이메일 제출 (POST /api/scan/trial-claim 호출 직전)
 * - success      : trial-claim 200 OK
 * - attached     : 가입 콜백에서 trial-attach 200 OK (trial → user 연결 완료)
 */
export function trackClaimFunnel(
  stage: "gate_shown" | "submitted" | "success" | "attached",
  meta?: Record<string, unknown>,
): void {
  trackEvent(`claim_${stage}`, meta);
}

/**
 * 가입 7일 액션 카드 단계
 * - shown       : Day7ActionCard 첫 렌더 (응답 수신 후)
 * - completed   : "완료 표시" 클릭 → action_log POST 성공
 * - skipped     : "건너뛰기" 클릭
 */
export function trackOnboardingAction(
  stage: "shown" | "completed" | "skipped"
    | "business_registered" | "scan_guide_viewed" | "onboarding_completed",
  meta?: Record<string, unknown>,
): void {
  trackEvent(`onboarding_action_${stage}`, meta);
}

/**
 * 랜딩 페이지 스크롤 깊이 — 25/50/75/100% 도달 시 1회씩 발화.
 * 랜딩 길이(13,660px)가 실제 이탈을 유발하는지 추측이 아닌 데이터로 판단하기 위한 계측.
 */
export function trackScrollDepth(percent: 25 | 50 | 75 | 100): void {
  trackEvent("scroll_depth", { percent, page: "landing" });
}

/**
 * 랜딩 섹션별 도달 — 페이지 전체 스크롤 깊이만으로는 어느 섹션에서 이탈하는지 알 수 없어 추가(2026-11-08).
 * index: 페이지 위에서부터 몇 번째 섹션인지(1부터), label: 섹션 제목 앞 30자, viewport: m(모바일)/pc. 개인정보 없음.
 */
export function trackSectionView(index: number, label: string, viewport: "m" | "pc"): void {
  trackEvent("landing_section_view", { section_index: index, section_label: label, viewport, page: "landing" });
}

// ── 모바일 전환 깔때기 (v1.1) ────────────────────────────────────────
//
// 신규 이벤트:
// - mobile_floating_cta_shown  : 모바일 하단 고정 CTA 첫 노출 (1회/세션/page)
// - mobile_floating_cta_click  : 모바일 하단 고정 CTA 탭
// - kakao_share_click          : 결과 페이지 카톡 공유 버튼 클릭
// - referral_visit             : 외부 유입 (?ref=...) 1회/세션

const SESSION_FLAG_PREFIX = "aeolab_ga_flag_";

/**
 * sessionStorage 기반 1회성 flag — SSR 안전.
 * 이미 발화된 경우 false, 새로 설정하면 true 반환.
 */
function claimSessionFlag(key: string): boolean {
  if (typeof window === "undefined") return false;
  try {
    const fullKey = SESSION_FLAG_PREFIX + key;
    if (window.sessionStorage.getItem(fullKey)) return false;
    window.sessionStorage.setItem(fullKey, "1");
    return true;
  } catch {
    // sessionStorage 접근 실패 (프라이빗 브라우징 등) → 매번 발화 허용
    return true;
  }
}

/**
 * 모바일 floating CTA 노출 — page 단위로 세션당 1회만 발화.
 */
export function trackMobileFloatingCtaShown(page: string): void {
  if (!claimSessionFlag(`mobile_cta_shown_${page}`)) return;
  trackEvent("mobile_floating_cta_shown", { page });
}

/**
 * 모바일 floating CTA 클릭 — 매 클릭 발화.
 */
export function trackMobileFloatingCtaClick(page: string): void {
  trackEvent("mobile_floating_cta_click", { page });
}

/**
 * 카톡 공유 버튼 클릭 — 매 클릭 발화.
 */
export function trackKakaoShareClick(
  payload: { trial_id?: string; score?: number } = {},
): void {
  trackEvent("kakao_share_click", payload);
}

/**
 * 외부 유입 소스 기록 — ?ref=kakao_share 등 — 세션당 source별 1회만 발화.
 */
export function trackReferral(source: string): void {
  if (!source) return;
  if (!claimSessionFlag(`referral_${source}`)) return;
  trackEvent("referral_visit", { source });
}

// v3.1 키워드 측정 인프라 이벤트 (service_unification_v1.0.md §11)
export function trackKeywordInput(count: number): void {
  trackEvent("keyword_input", { count });
}

export function trackKeywordRecommendClick(source: "ai" | "fallback"): void {
  trackEvent("keyword_recommend_click", { source });
}

export function trackKeywordMeasureStart(bizId: string): void {
  trackEvent("keyword_measure_start", { biz_id: bizId });
}

export function trackKeywordMeasureComplete(
  avg_rank: number | null,
  count: number,
  has_error: boolean,
): void {
  trackEvent("keyword_measure_complete", {
    avg_rank: avg_rank ?? -1,
    count,
    has_error,
  });
}

// ── 핵심 전환 퍼널 이벤트 (P1-A) ─────────────────────────────────────

/**
 * 무료 체험 결과 화면 첫 진입 — 세션당 1회만 발화.
 */
export function trackTrialComplete(payload: {
  trial_id?: string;
  category?: string;
  score?: number;
  has_email?: boolean;
}): void {
  if (!claimSessionFlag("trial_complete")) return;
  trackEvent("trial_complete", payload);
}

/**
 * 회원가입 이메일 발송 성공 직후 — 세션당 1회만 발화.
 */
export function trackSignupComplete(payload: {
  method?: string;
  trial_id?: string;
}): void {
  if (!claimSessionFlag("signup_complete")) return;
  trackEvent("signup_complete", payload);
}

/**
 * 결제 성공 + 구독 active 확인 직후 — 세션당 1회만 발화.
 */
export function trackSubscriptionActive(payload: {
  plan: string;
  amount: number;
  billing_cycle: string;
}): void {
  if (!claimSessionFlag("subscription_active")) return;
  trackEvent("subscription_active", payload);
}

/**
 * 랜딩 details 토글 펼치기/닫기 — 매 클릭 발화 (사용자가 추가 콘텐츠를 얼마나 깊이 보는지 측정).
 */
export function trackDetailsToggle(section: string, opened: boolean): void {
  trackEvent("details_toggle", { section, opened });
}

/**
 * 가격 앵커 섹션 노출 — 세션당 1회만 발화 (가격 인지 도달률 측정).
 */
export function trackPricingAnchorView(): void {
  if (!claimSessionFlag("pricing_anchor_view")) return;
  trackEvent("pricing_anchor_view");
}

// ── FAQ 도움말 검색 이벤트 ────────────────────────────────────────────

/**
 * 헤더/floating 검색창에서 쿼리 발생 (디바운스 280ms 후).
 */
export function trackHelpSearchQuery(q: string): void {
  trackEvent("help_search_query", { q: q.slice(0, 100) });
}

/**
 * 검색 결과 항목 클릭.
 */
export function trackHelpSearchResultClick(faqId: number, category: string): void {
  trackEvent("help_search_result_click", { faq_id: faqId, category });
}

/**
 * 검색어 입력 후 결과 0건.
 */
export function trackHelpSearchNoResult(q: string): void {
  trackEvent("help_search_no_result", { q: q.slice(0, 100) });
}
