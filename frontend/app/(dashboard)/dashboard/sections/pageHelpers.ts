import type { MissingItem } from "@/types/diagnosis";
import type { WebsiteCheckResult } from "@/types";

// ── 스캔 일일 한도 ──────────────────────────────────────────────
export const SCAN_DAILY_LIMITS: Record<string, number> = {
  free: 0, basic: 2, pro: 5, startup: 3, biz: 999,
};

// ── 점수 항목별 개선 액션 ─────────────────────────────────────
export const BREAKDOWN_ACTIONS: Record<string, { action: string; link: string }> = {
  exposure_freq:            { action: "스마트플레이스 대표 키워드를 추가·정리하세요",              link: "/schema" },
  review_quality:           { action: "단골 손님 1명에게 네이버 리뷰를 요청하세요",              link: "/guide" },
  schema_score:             { action: "스마트플레이스 소개글·영업시간·메뉴를 업데이트하세요",      link: "/schema" },
  online_mentions:          { action: "블로그 후기 1건을 요청하거나 직접 작성하세요",             link: "/schema" },
  info_completeness:        { action: "전화번호·영업시간·주소 정보를 확인하고 채워주세요",        link: "/schema" },
  content_freshness:        { action: "최근 공지나 메뉴 변경 사항을 스마트플레이스에 등록하세요",  link: "/schema" },
  keyword_gap_score:        { action: "부족한 키워드를 소개글·톡톡 채팅방 메뉴에 추가하세요",    link: "/guide" },
  smart_place_completeness: { action: "스마트플레이스 소개글에 자주 묻는 질문을 추가하세요", link: "/guide" },
  naver_exposure_confirmed: { action: "스마트플레이스 소개글 본문·키워드를 함께 보강하세요",       link: "/guide" },
};

// ── 다음 스캔 레이블 ──────────────────────────────────────────
export function nextScanLabel(plan: string | null | undefined): { label: string; desc: string } {
  const p = plan ?? "free";
  if (p === "biz")     return { label: "매일 새벽 자동 측정", desc: "내일 새벽 2시에 전체 AI 서비스 현황을 분석합니다" };
  if (p === "startup") return { label: "주 1회 자동 측정", desc: "가게마다 정해진 요일 새벽에 전체 AI 서비스 현황을 분석합니다" };
  if (p === "pro")     return { label: "주 3회 자동 측정", desc: "주 3회 새벽에 전체 AI 서비스 현황을 분석합니다" };
  if (p === "basic")   return { label: "주 2회 자동 측정", desc: "주 2회 새벽에 전체 AI 서비스 현황을 분석합니다" };
  return { label: "자동 측정 없음", desc: "유료 플랜으로 업그레이드하면 자동 측정을 이용할 수 있습니다" };
}

// ── 마지막 스캔 시각 표시 ─────────────────────────────────────
export function calcLastScannedLabel(scannedAt: string | null | undefined): string | null {
  if (!scannedAt) return null;
  const scannedDate = new Date(scannedAt);
  const now = new Date();
  const diffDays = Math.floor((now.getTime() - scannedDate.getTime()) / (1000 * 60 * 60 * 24));
  if (diffDays === 0) {
    const hh = scannedDate.getHours().toString().padStart(2, "0");
    const mm = scannedDate.getMinutes().toString().padStart(2, "0");
    return `오늘 ${hh}:${mm}`;
  }
  return `${diffDays}일 전`;
}

// ── 지역명 줄이기 ─────────────────────────────────────────────
export function calcDisplayCity(region: string | null | undefined): string {
  if (!region) return "";
  return region.trim().split(" ")[0].replace(/(특별시|광역시|특별자치시|특별자치도|시|도|군|구)$/, "");
}

// ── 오늘 할 일 텍스트 ─────────────────────────────────────────
export function calcTodayAction(
  guideTopAction: string | null,
  scoreBreakdown: Record<string, number> | null,
  hasIntro: boolean,
  hasFaq: boolean,
  /** Gemini 측정 표본 수 — exposure_freq(언급 "횟수")를 0~100으로 바꿀 때 쓴다. 모르면 그 항목은 비교에서 뺀다 */
  exposureSampleSize?: number | null,
): string | null {
  if (guideTopAction) return guideTopAction;
  if (!scoreBreakdown) return null;
  const completedKeys = new Set<string>();
  if (hasIntro) completedKeys.add("schema_score");
  if (hasFaq) completedKeys.add("smart_place_completeness");
  const sorted = Object.entries(scoreBreakdown)
    .filter(([key]) => BREAKDOWN_ACTIONS[key] && !completedKeys.has(key))
    .map(([key, v]) => [key, fallbackComparableValue(key, Number(v), exposureSampleSize)] as const)
    .filter((e): e is readonly [string, number] => e[1] != null)
    .sort(([, a], [, b]) => a - b);
  const lowest = sorted[0];
  return lowest ? (BREAKDOWN_ACTIONS[lowest[0]]?.action ?? null) : null;
}

/**
 * 폴백(가이드 없을 때)이 "가장 낮은 항목"을 고르려면 모두 0~100 점수여야 한다.
 * score_breakdown.exposure_freq 는 점수가 아니라 Gemini 언급 횟수(gemini_scanner.py: "exposure_freq": mention_count)라
 * 그대로 비교하면 작은 숫자 때문에 거의 항상 이긴다(2026-12-11 발견). 표본 수를 알 때만 퍼센트로 바꾸고, 모르면 비교에서 뺀다.
 */
export function fallbackComparableValue(key: string, value: number, exposureSampleSize?: number | null): number | null {
  if (!Number.isFinite(value)) return null;
  if (key !== "exposure_freq") return value;
  if (!exposureSampleSize || exposureSampleSize <= 0) return null;
  return Math.min(100, (value / exposureSampleSize) * 100);
}

// ── 플랫폼 결과 맵 ──────────────────────────────────────────
export type PlatformResult = {
  mentioned: boolean;
  exposure_freq?: number;
  exposure_rate?: number;
  sample_size?: number;
  in_briefing?: boolean;
  in_ai_overview?: boolean;
  error?: string;
  // naver_ai_tab 전용 — null: 아직 실측 이력 없음(신규 사업장 등), boolean: 실측값(최근 이력 carry-forward 포함)
  _naver_ai_tab_visible?: boolean | null;
  excerpt?: string | null;
  // Gemini/ChatGPT 다중 쿼리 목록 (단일 쿼리 플랫폼은 없거나 1개)
  queries_used?: string[];
};

export function buildAllPlatformResults(
  latestScan: Record<string, unknown> | null | undefined,
): Record<string, PlatformResult> {
  if (!latestScan) return {};
  const aiTabVisible = Object.prototype.hasOwnProperty.call(latestScan, "naver_ai_tab_visible")
    ? (latestScan.naver_ai_tab_visible as boolean | null)
    : null;
  return {
    ...(latestScan.gemini_result  ? { gemini:  latestScan.gemini_result as PlatformResult  } : {}),
    ...(latestScan.chatgpt_result ? { chatgpt: latestScan.chatgpt_result as PlatformResult } : {}),
    ...(latestScan.naver_result   ? { naver:   latestScan.naver_result as PlatformResult   } : {}),
    naver_ai_tab: {
      mentioned: aiTabVisible === true,
      _naver_ai_tab_visible: aiTabVisible,
      excerpt: latestScan.naver_ai_tab_excerpt as string | null ?? null,
    },
    ...(latestScan.google_result  ? { google:  latestScan.google_result as PlatformResult  } : {}),
  };
}

// ── 독립 웹사이트 판별 ───────────────────────────────────────
// 네이버·카카오·구글 플레이스 등 플랫폼 URL은 독립 웹사이트 아님
const _PLATFORM_DOMAINS = [
  'naver.com', 'kakao.com', 'daum.net', 'google.com',
  'instagram.com', 'facebook.com', 'youtube.com',
  'tistory.com', 'blog.me',
];

export function isIndependentWebsite(url: string | null | undefined): boolean {
  if (!url) return false;
  try {
    const hostname = new URL(
      url.startsWith('http') ? url : 'https://' + url,
    ).hostname.toLowerCase();
    return !_PLATFORM_DOMAINS.some(d => hostname === d || hostname.endsWith('.' + d));
  } catch {
    return false;
  }
}

// ── 스마트플레이스 상태 ──────────────────────────────────────
export interface SmartPlaceStatus {
  hasFaq: boolean;
  hasIntro: boolean;
  introUnmeasured?: boolean;      // true = 소개글을 읽지 못했고 사장님 체크도 없음(확인 전)
  hasRecentPost: boolean | null;  // null = 차단으로 측정 불가
  hasWebsite: boolean;
  recentPostConfirmedAt?: string | null;
  /** 점검 카드·수동 측정의 측정값을 쓴 경우 그 측정 시각(ISO) — 화면이 "N일 전 점검 기준"으로 보여 준다. 쓰지 않았으면 null */
  measuredAt?: string | null;
}

/** businesses.smart_place_measured — 측정에 성공한 항목만 값과 측정 시각을 가진다(키가 없으면 모름). */
export interface SmartPlaceMeasured {
  measured_at?: string | null;
  has_intro?: boolean | null;
  has_recent_post?: boolean | null;
}

/** 측정값을 믿는 기간(일). 근거 있는 값이 아니라 제안값 — "최근 소식" 같은 항목은 시간이 지나면 낡는다. 지나면 다시 '확인 전'. */
export const SMART_PLACE_MEASURED_MAX_AGE_DAYS = 30;

/** 측정 시각을 "12/3"처럼 한국 날짜로(서버·브라우저 시간대와 무관). 읽을 수 없으면 빈 문자열. */
export function formatMeasuredDay(iso: string | null | undefined): string {
  const t = iso ? new Date(iso) : null;
  if (!t || !Number.isFinite(t.getTime())) return "";
  return t.toLocaleDateString("ko-KR", { month: "numeric", day: "numeric", timeZone: "Asia/Seoul" }).replace(/\.\s*/g, "/").replace(/\/$/, "");
}

/** 측정 시각이 유효(미래가 아니고 기간 안)이면 경과 일수, 아니면 null. 시각이 없거나 읽을 수 없으면 null(믿지 않는다). */
export function smartPlaceMeasuredAgeDays(m: SmartPlaceMeasured | null | undefined, nowMs: number = Date.now()): number | null {
  const t = m?.measured_at ? new Date(m.measured_at).getTime() : NaN;
  if (!Number.isFinite(t)) return null;
  const days = (nowMs - t) / 86_400_000;
  if (days < 0 || days > SMART_PLACE_MEASURED_MAX_AGE_DAYS) return null;
  return days;
}

export function buildSmartPlaceStatus(
  scan: Record<string, unknown> | null | undefined,
  biz: {
    has_faq?: boolean | null;
    has_intro?: boolean | null;
    has_recent_post?: boolean | null;
    website_url?: string | null;
    checklist_overrides?: Record<string, unknown> | null;
    smart_place_measured?: SmartPlaceMeasured | null;
  },
  nowMs: number = Date.now(),
): SmartPlaceStatus {
  const spAuto = scan?.smart_place_completeness_result as Record<string, unknown> | null;
  const recentPostMeasured = spAuto?.recent_post_measured;
  // 스캔에 점검 결과가 없을 때만, 사업장에 따로 저장된 측정값(점검 카드·수동 측정)을 쓴다 — 기간 안일 때만(smartPlaceMeasuredAgeDays)
  const measuredAge = smartPlaceMeasuredAgeDays(biz.smart_place_measured, nowMs);
  const sm = !spAuto || typeof spAuto !== "object" ? (measuredAge !== null ? biz.smart_place_measured : null) : null;
  const smPost = typeof sm?.has_recent_post === "boolean" ? sm.has_recent_post : undefined;
  const smIntro = typeof sm?.has_intro === "boolean" ? sm.has_intro : undefined;
  // 점검 결과 자체가 없는가 — 운영의 최근 스캔은 이 값을 저장하지 않는다(마지막 저장 2026-08-26, 최근 스캔 32건 중 0건).
  // 이때 사업장의 has_* 기본값(false)은 "없다고 확인"이 아니라 "아직 모름"이다(2026-12-02).
  const noAutoCheck = !spAuto || typeof spAuto !== "object";

  // 자동 크롤링 결과 (IP 차단 시 recent_post_measured=false)
  let hasRecentPost: boolean | null =
    smPost !== undefined
      ? smPost   // 측정에 성공했으므로 없음(false)도 "없음"으로 말한다
      : recentPostMeasured === false || (noAutoCheck && !biz.has_recent_post)
        ? null
        : (!!(spAuto?.has_recent_post) || !!(biz.has_recent_post));

  // 수동 확인 대체 (90일 만료 체크)
  if (!hasRecentPost) {
    const overrides = biz.checklist_overrides ?? {};
    if (overrides['__recent_post_sufficient']) {
      const confirmedAt = overrides['__recent_post_confirmed_at'];
      if (confirmedAt && typeof confirmedAt === 'string') {
        const confirmed = new Date(confirmedAt);
        const diffDays = (Date.now() - confirmed.getTime()) / (1000 * 60 * 60 * 24);
        hasRecentPost = diffDays <= 90;
      } else {
        hasRecentPost = true; // 날짜 없으면 일단 true (구버전 호환)
      }
    }
  }

  const overrides = biz.checklist_overrides ?? {};
  const recentPostConfirmedAt = (overrides['__recent_post_confirmed_at'] as string | null | undefined) ?? null;

  const hasIntro = !!(spAuto?.has_intro) || !!(biz.has_intro) || smIntro === true;
  return {
    hasFaq:       !!(spAuto?.has_faq)   || !!(biz.has_faq),
    hasIntro,
    // 점검이 소개글을 읽지 못했고(intro_measured=false) 사장님 체크도 없으면 "작성 안 함"이 아니라 확인 전이다(소식과 같은 규칙, 2026-12-02)
    introUnmeasured: ((noAutoCheck && smIntro === undefined) || spAuto?.intro_measured === false) && !hasIntro,
    measuredAt: sm && (smPost !== undefined || smIntro !== undefined) ? (sm.measured_at ?? null) : null,
    hasRecentPost,
    hasWebsite:   isIndependentWebsite(biz.website_url),
    recentPostConfirmedAt,
  };
}

// ── 웹사이트 체크 결과 캐스팅 ──────────────────────────────
export function castWebsiteCheckResult(
  raw: unknown,
): WebsiteCheckResult | null {
  return (raw ?? null) as WebsiteCheckResult | null;
}

// ── 미싱 아이템 추출 ─────────────────────────────────────────
// score_breakdown(JSONB)에 "missing" 필드로 저장됨 (scan_results에 별도 컬럼 없음).
// scan.missing 폴백은 과거 호환용 — 실제로 채워진 적은 없음.
export function extractMissingItems(scan: Record<string, unknown> | null | undefined): MissingItem[] {
  const breakdown = scan?.score_breakdown as Record<string, unknown> | null | undefined;
  const list = breakdown?.missing ?? scan?.missing;
  return Array.isArray(list) ? (list as MissingItem[]) : [];
}
