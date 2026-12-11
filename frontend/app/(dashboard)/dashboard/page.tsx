import { normalizeStageLabel } from "@/lib/scoreLabels";
import { GEMINI_MEASUREMENT_LIVE as GEMINI_LIVE } from "@/lib/featureFlags";
import { Search, Bot, BarChart2, CheckCircle2, Calendar } from "lucide-react";
import { createClient, getCachedUser, getCachedActivePlan } from "@/lib/supabase/server";
import { redirect } from "next/navigation";
import { SUPPORTED_CATEGORIES as PHOTO_SUPPORTED_CATEGORIES } from "@/lib/photoCategories";
import { getBriefingEligibility, getUserGroup } from "@/lib/userGroup";
import { fetchBriefingCategories } from "@/lib/briefingCategoriesServer";
import { getActiveBusinessId } from "@/lib/active-business";
import type { WebsiteCheckResult } from "@/types";
import DashboardHeader from "./sections/DashboardHeader";
import ScanWithModal from "./ScanWithModal";
import FirstScanBanner from "@/components/onboarding/FirstScanBanner";
import { MaintenanceBanner } from "@/components/dashboard/MaintenanceBanner";
import DashboardScoreZone from "./sections/DashboardScoreZone";
import DashboardActionZone from "./sections/DashboardActionZone";
import { freshGuideGoal, guideAgeNote } from "@/lib/guideGoal";
import DashboardInsightZone from "./sections/DashboardInsightZone";
import StrengthSignalsCard from "@/components/dashboard/StrengthSignalsCard";

import DashboardDetailZone from "./sections/DashboardDetailZone";
import DashboardGuidanceZone from "./sections/DashboardGuidanceZone";
import DashboardGlobalAiZone from "./sections/DashboardGlobalAiZone";
import DashboardContentZone from "./sections/DashboardContentZone";
import CollapseSectionWrapper from "./sections/CollapseSectionWrapper";
import DashboardFooter from "./sections/DashboardFooter";
import Await from "./sections/Await";
import { Suspense } from "react";
import NaverAiPathwayCard from "@/components/dashboard/NaverAiPathwayCard";
import ScanResultNavBar from "@/components/dashboard/ScanResultNavBar";
import DashboardDeliverableSignal from "@/components/dashboard/DashboardDeliverableSignal";
import DashboardEvidencePreview from "@/components/dashboard/DashboardEvidencePreview";
import BasicTrialBanner from "@/components/dashboard/BasicTrialBanner";
import { IneligibleBusinessNotice } from "@/components/dashboard/IneligibleBusinessNotice";
import { CATEGORY_LABEL } from "@/lib/categories";
import { isNaverUnmeasured, isBlogLookupFailed, pickLastGoodNaver, type LastGoodNaver, type NaverResultLike } from "@/lib/naverMeasure";
import { getKeywordRankState } from "@/lib/keywordExposure";
import {
  SCAN_DAILY_LIMITS,
  nextScanLabel,
  calcLastScannedLabel,
  calcDisplayCity,
  calcTodayAction,
  buildAllPlatformResults,
  buildSmartPlaceStatus,
  castWebsiteCheckResult,
  extractMissingItems,
} from "./sections/pageHelpers";
import { getDefaultGlobalWeight } from "@/lib/dualTrack";

// 서버 컴포넌트: 공개 도메인(Cloudflare 경유) 대신 로컬 백엔드 직접 호출 (BACKEND_URL은 서버 전용 env)
const BACKEND = process.env.BACKEND_URL || process.env.NEXT_PUBLIC_BACKEND_URL || "http://localhost:8000";

// 느린 로드 비율 계산용 분모(2026-12-11) — [dash-slow]는 1초 초과만 남겨 전체 방문 수를 알 수 없었다.
// 프로세스 시작 이후 끝까지 그려진 대시보드 로드 수(loads)와 그중 1초 초과 수(slow). 재시작하면 0부터.
// 비율 = slow/loads(같은 줄의 최신 값 기준). 리다이렉트·오류로 끝난 로드는 세지 않는다.
let _dashLoads = 0;
let _dashSlow = 0;

// 부가 조회를 첫 화면에서 기다리는 최대 시간(ms, 제안값 — 실측 후 조정). 넘으면 null을 돌려주고 원래 요청은 계속 진행된다.
const BENCHMARK_WAIT_MS = 2500;
function withinBudget<T>(p: Promise<T>, ms: number): Promise<T | null> {
  let timer: ReturnType<typeof setTimeout>;
  const timeout = new Promise<null>((resolve) => { timer = setTimeout(() => resolve(null), ms); });
  return Promise.race([p, timeout]).finally(() => clearTimeout(timer));
}

export default async function DashboardPage({
  searchParams,
}: {
  searchParams: Promise<{ rescan?: string; biz_id?: string; onboarding?: string }>;
}) {
  // 느린 렌더 원인 분리용 계측(2026-09-22) — 총 1초 초과 시에만 [dash-slow] 경고 로그 1줄
  const _t0 = Date.now();
  const _m: Record<string, number> = {};
  const tm = <T,>(label: string, p: PromiseLike<T>): Promise<T> => {
    const s = Date.now();
    return Promise.resolve(p).finally(() => { _m[label] = Date.now() - s; });
  };
  const tf = (label: string, url: string, init?: RequestInit) => tm(label, fetch(url, init));

  // ── 인증 ─────────────────────────────────────────────────────
  const params = await searchParams;
  const showRescanNotice = params.rescan === "1";
  const isFromOnboarding = params.onboarding === "1";
  const selectedBizId = params.biz_id ?? null;

  const user = await tm("user", getCachedUser());
  if (!user) redirect("/login");
  const supabase = await createClient();

  // 서로 의존관계 없는 조회 5개(세션·활성사업장ID·사업장목록·플랜·프로필)를
  // 순차 실행하던 것을 하나로 병합 — 페이지 이동마다 쌓이던 Supabase 왕복 축소
  const todayISO = new Date().toISOString().split("T")[0];
  const activeBizP: Promise<string | null> = selectedBizId
    ? Promise.resolve(selectedBizId)
    : tm("s1-activeBiz", getActiveBusinessId(user.id));

  // 2단계 DB 조회는 사업장 ID만 있으면 시작할 수 있다. 1단계에서 가장 느린 "사업장 전체 목록"(컬럼이 많아 1.7~3초)을
  // 기다리지 않고, 활성 사업장 ID가 정해지는 즉시 시작해 두 단계의 대기를 겹친다(2026-12-11 조회별 계측: 활성 ID ≈1.5초,
  // 목록 ≈3초). 결과는 아래에서 "목록으로 확인된 사업장 ID와 같을 때만" 쓰고, 다르면(타인 ID·없는 ID 등) 버리고 새로 조회한다.
  const startStage2Queries = (bizId: string) => Promise.all([
    tm("s2-scan", supabase.from("scan_results")
      .select("id, scanned_at, query_used, gemini_result, chatgpt_result, naver_result, google_result, kakao_result, website_check_result, smart_place_completeness_result, exposure_freq, total_score, unified_score, track1_score, track2_score, naver_weight, global_weight, growth_stage, growth_stage_label, is_keyword_estimated, keyword_coverage, score_breakdown, naver_channel_score, global_channel_score, rank_in_query, competitor_scores, top_missing_keywords, keyword_ranks, photo_categories, naver_ai_tab_visible, naver_ai_tab_excerpt")
      .eq("business_id", bizId).order("scanned_at", { ascending: false }).limit(1)),
    tm("s2-competitors", supabase.from("competitors").select("id, name").eq("business_id", bizId).eq("is_active", true)),
    tm("s2-history", supabase.from("score_history")
      .select("id, business_id, score_date, total_score, exposure_freq, unified_score, track1_score, track2_score, context")
      .eq("business_id", bizId).order("score_date", { ascending: false }).limit(30)),
    // context 필터 필수(2026-09-02) — 없으면 ad_defense 등 다른 기능의 콘텐츠 없는
    // 카운터 행이 최신일 때 대시보드 "다음 할 일" 카드가 빈 값으로 표시됨
    tm("s2-guide", supabase.from("guides").select("priority_json, next_month_goal, tools_json, generated_at")
      .eq("business_id", bizId).in("context", ["location_based", "non_location"])
      .order("generated_at", { ascending: false }).limit(1)
      .then((r) => ({ data: r.data?.[0] ?? null }))),
    tm("s2-scanCount", supabase.from("scan_results").select("id", { count: "exact", head: true })
      .eq("business_id", bizId).gte("scanned_at", todayISO + "T00:00:00")),
  ]);
  const earlyStage2P = activeBizP.then((id) => (id ? startStage2Queries(id) : null)).catch(() => null);

  const _s1 = Date.now();
  const [
    { data: { session } },
    resolvedActiveBizId,
    { data: businesses },
    _activePlan,
    { data: profileRow },
  ] = await Promise.all([
    tm("s1-session", supabase.auth.getSession()),
    activeBizP,
    tm("s1-businesses", supabase
      .from("businesses")
      .select("id, name, category, region, business_type, website_url, naver_place_id, google_place_id, kakao_place_id, kakao_score, kakao_checklist, kakao_registered, is_active, naver_place_url, review_count, avg_rating, keywords, is_smart_place, has_faq, has_recent_post, has_intro, visitor_review_count, receipt_review_count, blog_url, blog_keyword_coverage, blog_post_count, blog_mention_count, blog_analyzed_at, checklist_overrides, is_franchise, ai_info_tab_status, naver_intro_draft, naver_intro_generated_at, global_intro_draft, global_intro_generated_at, talktalk_faq_draft, talktalk_faq_generated_at, smart_place_measured")
      .eq("user_id", user.id)
      .eq("is_active", true)
      .order("created_at", { ascending: true })
      .limit(5)),
    tm("s1-plan", getCachedActivePlan(user.id)),
    tm("s1-profile", supabase
      .from("profiles").select("onboarding_done, basic_trial_used, free_scan_month, free_scan_monthly_count").eq("user_id", user.id).maybeSingle()),
  ]);
  _m.stage1 = Date.now() - _s1;
  const accessToken = session?.access_token ?? "";
  const activeBizId = resolvedActiveBizId;

  const business = (activeBizId
    ? businesses?.find((b) => b.id === activeBizId)
    : businesses?.[0]) ?? null;

  // ── 구독 ─────────────────────────────────────────────────────

  // ── 온보딩 ───────────────────────────────────────────────────
  let onboardingDone = profileRow?.onboarding_done ?? false;
  if (!onboardingDone && business) {
    await supabase.from("profiles").upsert({ user_id: user.id, onboarding_done: true }, { onConflict: "user_id" });
    onboardingDone = true;
  }

  // UTC 기준 현재 월 — 백엔드 datetime.now(timezone.utc).strftime('%Y-%m') 기준과 통일
  const currentMonthUTC = new Date().toISOString().slice(0, 7); // 'YYYY-MM'
  const freeScanAvailable = !(
    profileRow?.free_scan_month === currentMonthUTC &&
    ((profileRow?.free_scan_monthly_count as number | null) ?? 0) >= 1
  );

  // ── 병렬 페칭 ────────────────────────────────────────────────
  // 느린 백엔드 조회 4종은 첫 화면 렌더를 막지 않도록 여기서 시작만 하고(await 안 함),
  // 접힘 섹션을 <Suspense><Await>로 감싸 도착하는 대로 스트리밍한다(2026-09-30).
  // 백엔드 호출 1건은 인증→플랜→소유권→데이터로 Supabase 왕복을 4~5번 순차로 타서
  // Supabase 간헐 정체에 가장 많이 노출되는 경로였다(docs/dashboard_load_delay_investigation_v1.0.md §8).
  const actionLogP: Promise<unknown> = business && accessToken
    ? tf("action-log", `${BACKEND}/api/report/action-log/${business.id}`, { headers: { Authorization: `Bearer ${accessToken}` } }).then((r) => r.ok ? r.json() : null).catch(() => null)
    : Promise.resolve(null);
  const gapP: Promise<unknown> = business && accessToken
    ? tf("gap", `${BACKEND}/api/report/gap/${business.id}`, { headers: { Authorization: `Bearer ${accessToken}` } }).then((r) => r.ok ? r.json() : null).catch(() => null)
    : Promise.resolve(null);
  const photoGuideP: Promise<unknown> = business && business.category && PHOTO_SUPPORTED_CATEGORIES.includes(business.category)
    ? tf("photo-guide", `${BACKEND}/api/report/photo-guide/${business.category}`).then((r) => r.ok ? r.json() : null).catch(() => null)
    : Promise.resolve(null);
  const channelTrendP: Promise<unknown> = business && accessToken
    ? tf("channel-trend", `${BACKEND}/api/report/channel-trend/${business.id}`, { headers: { Authorization: `Bearer ${accessToken}` } }).then((r) => r.ok ? r.json() : []).catch(() => [])
    : Promise.resolve([]);
  const _s2 = Date.now();
  // 업종 평균은 부가 정보다 — 캐시(1시간)가 비었을 때 백엔드가 조회를 최대 6번 직렬로 타서 15초까지 걸리므로
  // 첫 화면은 BENCHMARK_WAIT_MS까지만 기다리고, 못 받으면 "평균 없음"으로 그린다(요청은 계속 진행돼 백엔드 캐시가
  // 채워지므로 다음 로드부터 보인다). 값이 없을 때의 표시 경로(benchmarkAvg undefined)는 기존 fallback과 같다.
  const benchmarkP: Promise<unknown> = business && business.category && business.region
    ? withinBudget(
        tf("benchmark", `${BACKEND}/api/report/benchmark/${business.category}/${encodeURIComponent(business.region)}`).then((r) => r.ok ? r.json() : null).catch(() => null),
        BENCHMARK_WAIT_MS,
      )
    : Promise.resolve(null);
  // 조기 시작한 조회는 목록으로 확인된 사업장과 ID가 같을 때만 쓴다(아니면 버리고 확인된 ID로 다시 조회).
  const earlyStage2 = business && activeBizId && business.id === activeBizId ? await earlyStage2P : null;
  const stage2 = business ? (earlyStage2 ?? await startStage2Queries(business.id)) : null;
  const [
    { data: scanResults }, { data: competitors }, { data: history },
    { data: latestGuide }, { count: scanUsedToday },
  ] = stage2 ?? [
    { data: null }, { data: null }, { data: null }, { data: null }, { count: 0 },
  ];
  const benchmarkRes = await benchmarkP;

  _m.stage2 = Date.now() - _s2;
  // ── 데이터 조합 ──────────────────────────────────────────────
  // photo-guide는 DB·인증 없는 정적 응답 — 첫 화면(section-naver, 기본 펼침)에 필요하므로 그대로 기다린다.
  const photoGuides = (await photoGuideP as { guides?: Record<string, { description: string; examples: string[]; tips: string[] }> } | null)?.guides ?? null;
  const benchmark = (benchmarkRes ?? null) as { avg_score?: number; fallback?: string } | null;
  const actionLogsP = actionLogP.then((res) => ((res as { logs?: unknown[] } | null)?.logs ?? []) as Array<{
    action_type: string; action_label: string; action_date: string;
    score_before: number | null; score_after: number | null;
  }>);
  const latestScan = scanResults?.[0] as Record<string, unknown> | undefined;
  // 이번 네이버 측정이 실패한 드문 경우에만(최근 30일 스캔의 약 3%) 직전 성공 측정을 한 번 더 조회한다 —
  // 대시보드는 병렬 쿼리 수가 응답시간에 직결되므로 평소에는 추가 쿼리를 하지 않는다.
  let lastGoodNaver: LastGoodNaver | null = null;
  if (business && latestScan && isNaverUnmeasured(latestScan.naver_result as NaverResultLike | null)) {
    const { data: recentNaver } = await supabase.from("scan_results")
      .select("scanned_at, naver_result, naver_ai_tab_visible")
      .eq("business_id", business.id).order("scanned_at", { ascending: false }).limit(8);
    lastGoodNaver = pickLastGoodNaver((recentNaver ?? []) as Parameters<typeof pickLastGoodNaver>[0]);
  }
  const competitorKeywordSourcesP = gapP.then((res) => ((res as { keyword_gap?: { competitor_keyword_sources?: Record<string, string[]> } } | null)
    ?.keyword_gap?.competitor_keyword_sources ?? {}) as Record<string, string[]>);

  // ── 플랜 ─────────────────────────────────────────────────────
  const ADMIN_EMAILS_LIST = (process.env.ADMIN_EMAILS ?? "hoozdev@gmail.com").split(",").map((e) => e.trim().toLowerCase());
  const isAdmin = ADMIN_EMAILS_LIST.includes((user.email ?? "").toLowerCase());
  const plan = isAdmin ? "biz" : _activePlan;
  const subscriptionPlan = isAdmin ? "biz" : _activePlan;
  // 플랜 표시·월 한도는 관리자 우회가 반영된 plan 기준이다 — 구독 기록(_activePlan)만 쓰면 관리자 계정에서
  // 사이드바는 "Biz 요금제"인데 소개글 카드는 "Free 플랜은 사용할 수 없습니다"로 어긋났다(2026-11-01 라이브 확인). 일반 사용자는 plan==_activePlan이라 동일.
  const planLabel = ({ free:"Free", basic:"Basic", startup:"창업패키지", pro:"Pro", biz:"Biz", enterprise:"Enterprise" } as Record<string,string>)[plan ?? "free"] ?? "Free";
  const planFaqLimit = ({ free:0, basic:10, startup:20, pro:30, biz:60, enterprise:999 } as Record<string,number>)[plan ?? "free"] ?? 0;
  const isTrialUser = !!(profileRow?.basic_trial_used) && plan === "free";
  const devMode = process.env.NEXT_PUBLIC_DEV_MODE === "true";
  const scanLimit = (isAdmin || devMode) ? 999 : SCAN_DAILY_LIMITS[plan] ?? 0;
  const scanUsed = scanUsedToday ?? 0;
  const scanInfo = isAdmin
    ? { label: "자동 측정 없음 (관리자)", desc: "관리자 계정은 자동 측정 대상에서 제외됩니다" }
    : nextScanLabel(plan);

  // ── 가이드 파생 ───────────────────────────────────────────────
  type GuideData = { priority_json?: string[]; next_month_goal?: string; generated_at?: string | null; tools_json?: { faq_list?: { question: string; answer: string }[]; naver_post_template?: string; direct_briefing_paths?: { path_label?: string }[]; } } | null;
  const guideData = latestGuide as GuideData;
  const guideTopAction = guideData?.priority_json?.[0] ?? null;
  const briefingPathLabel = guideData?.tools_json?.direct_briefing_paths?.[0]?.path_label ?? null;
  const faqQuestion = guideData?.tools_json?.faq_list?.[0]?.question ?? null;
  const _allMissingKeywords: string[] = Array.isArray(latestScan?.top_missing_keywords)
    ? (latestScan!.top_missing_keywords as string[]) : [];
  // free 플랜 전체(체험 전/후 모두)에 적용 — 이전엔 isTrialUser(체험 1회 소진 후)에만 걸려
  // 체험을 아직 안 쓴 순수 free 가입자는 놓친 키워드 실명을 8개까지 전부 봤음(진단→해결책 무료 유출)
  const isFreePlan = plan === "free";
  const topMissingKeywords: string[] = isFreePlan
    ? _allMissingKeywords.slice(0, 4)
    : _allMissingKeywords.slice(0, 8);
  const trialHiddenKeywordCount = isFreePlan
    ? Math.max(0, _allMissingKeywords.slice(0, 8).length - 4)
    : 0;

  const todayActionText = calcTodayAction(
    guideTopAction,
    latestScan?.score_breakdown as Record<string, number> | null ?? null,
    !!(business?.has_intro), !!(business?.has_faq),
    (latestScan?.gemini_result as { sample_size?: number } | null | undefined)?.sample_size ?? null,
  );
  // 키워드 기반 "이번 주" 과제는 쓰지 않는다 — 업종 표준 키워드를 사장님 입력 텍스트와 비교한 값이라 근거가 약하다(2026-10-27)
  const actionCardWeek = guideData?.tools_json?.naver_post_template ? "스마트플레이스 '소식' 탭에 새 공지를 등록하세요" : null;
  // 문장에 생성 시점의 연월이 들어 있어 30일이 지나면 "이번 달 목표"로 보여 주지 않는다(lib/guideGoal.ts, 2026-12-10).
  const actionCardMonth = freshGuideGoal(guideData?.next_month_goal, guideData?.generated_at);

  const todayTasks: { no: number; title: string; desc: string; time: string; link: string }[] = [];
  if (todayActionText) todayTasks.push({ no: 1, title: "오늘 바로", desc: todayActionText, time: "5분", link: "/guide" });
  if (actionCardWeek) todayTasks.push({ no: 2, title: "이번 주", desc: actionCardWeek, time: "15분", link: "/guide" });
  if (actionCardMonth) todayTasks.push({ no: 3, title: "이번 달 목표", desc: actionCardMonth, time: "꾸준히", link: "/guide" });
  // 가이드가 14일 넘게 오래되면 오늘 할 일 아래에 생성일 안내를 붙인다(lib/guideGoal.ts, 2026-12-11).
  const guideNote = guideAgeNote(guideData?.generated_at);
  const actionCopyText = (() => {
    if (todayActionText) return todayActionText;
    if (briefingPathLabel) return `오늘 스마트플레이스에서 '${briefingPathLabel}'을 실행하세요`;
    if (faqQuestion) return `소개글 하단에 '${faqQuestion}' Q&A를 추가하세요`;
    return null;
  })();

  // ── 점수 계산 ────────────────────────────────────────────────
  const naverChannelScore = (latestScan?.naver_channel_score as number | null) ?? null;
  const globalChannelScore = (latestScan?.global_channel_score as number | null) ?? null;
  const track1Score = (latestScan?.track1_score as number | null) ?? naverChannelScore ?? 0;
  const track2Score = (latestScan?.track2_score as number | null) ?? globalChannelScore ?? (latestScan?.total_score as number | null) ?? 0;
  const unifiedScore = (latestScan?.unified_score as number | null) ?? (latestScan?.total_score as number | null) ?? 0;
  const naverWeight = (latestScan?.naver_weight as number | null)
    ?? (1 - getDefaultGlobalWeight((business?.category as string | null | undefined) ?? "other"));
  const globalWeight = (latestScan?.global_weight as number | null)
    ?? getDefaultGlobalWeight((business?.category as string | null | undefined) ?? "other");
  const growthStage = (latestScan?.growth_stage as string | null) ?? "stability";
  const growthStageLabel = normalizeStageLabel(latestScan?.growth_stage_label as string | null, growthStage) || "보강 단계";
  const isKeywordEstimated = (latestScan?.is_keyword_estimated as boolean | null) ?? false;

  // 상단 카드의 "↑ 개선됨 / ↓ 하락" 배지(2026-11-02): 예전에는 최근 두 기록 차이를 반올림해 0이 아니기만 하면(0.5점 이상) 띄웠고 네이버 미측정일도 거르지 않았다 —
  // 같은 가게의 일간 점수 변화 중앙값이 3~4점이라 사실상 항상 "개선됨/하락"이 떴고 성장 화면의 "큰 변화 없이 유지 중"과 모순됐다.
  // 최신 스캔의 네이버 측정이 빠졌으면(점수가 다른 날과 같은 척도가 아님) 변화를 말하지 않고, 방향 판정은 카드 쪽에서 공용 규칙(lib/changeDirection)으로 한다.
  const latestScanNaverMeasured = !isNaverUnmeasured(latestScan?.naver_result as NaverResultLike | null | undefined);
  const scoreChangeDiff = history && history.length >= 2 && latestScanNaverMeasured
    ? Math.round(((history[0]?.unified_score ?? history[0]?.total_score ?? 0) as number) - ((history[1]?.unified_score ?? history[1]?.total_score ?? 0) as number))
    : null;

  const latestScannedAt = latestScan?.scanned_at as string | null | undefined;
  const daysSinceScan = latestScannedAt
    ? Math.floor((Date.now() - new Date(latestScannedAt).getTime()) / (1000 * 60 * 60 * 24))
    : null;
  const showRescanIsStale = !showRescanNotice && daysSinceScan !== null && daysSinceScan >= 7;
  const showRescanNoticeFinal = showRescanNotice || showRescanIsStale;

  const lastScannedLabel = calcLastScannedLabel(latestScannedAt);
  const displayCity = calcDisplayCity(business?.region);

  const smartPlaceStatus = buildSmartPlaceStatus(latestScan, business ?? { has_faq: false, has_intro: false, has_recent_post: false, checklist_overrides: null });
  const allPlatformResults = buildAllPlatformResults(latestScan);
  const websiteCheckResult = castWebsiteCheckResult(latestScan?.website_check_result);
  const missingItems = extractMissingItems(latestScan);

  const kakaoResult = (latestScan?.kakao_result ?? null) as Record<string, unknown> | null;
  const kakaoScore = (business as { kakao_score?: number })?.kakao_score;
  const kakaoChecklist = (business as { kakao_checklist?: Record<string, boolean> })?.kakao_checklist;
  // OR 로직: 어느 소스든 true면 등록 확인. ?? 대신 || 사용 — false ?? true = false 버그 방지
  const kakaoRegistered =
    !!((kakaoResult as { is_on_kakao?: boolean } | null)?.is_on_kakao) ||
    !!((business as { kakao_registered?: boolean })?.kakao_registered) ||
    !!(business?.kakao_place_id);

  const competitorScores = (latestScan?.competitor_scores as Record<string, { name: string; score: number }> | null) ?? {};
  const rankingItems = [
    ...(competitors ?? []).map((c) => ({ name: c.name, score: competitorScores[c.id]?.score ?? 0 })),
    { name: business?.name ?? "", score: (latestScan?.total_score as number | null) ?? 0, isMe: true },
  ];
  const myRankInList = [...rankingItems].sort((a, b) => b.score - a.score).findIndex((r) => (r as { isMe?: boolean }).isMe) + 1;
  const topCompetitor = rankingItems.filter((r) => !(r as { isMe?: boolean }).isMe).sort((a, b) => b.score - a.score)[0] ?? null;

  const briefingCats = await tm("briefing", fetchBriefingCategories());
  const _total = Date.now() - _t0;
  _dashLoads += 1;
  if (_total > 1000) {
    _dashSlow += 1;
    console.warn("[dash-slow]", JSON.stringify({ total: _total, ..._m, loads: _dashLoads, slow: _dashSlow }));
  }
  const briefingEligibility = getBriefingEligibility(
    business?.category ?? "",
    !!business?.is_franchise,
    briefingCats.active,
    briefingCats.likely,
  );
  const isFranchise = !!business?.is_franchise;

  const briefingMeta = (((latestScan?.score_breakdown as Record<string, unknown>)
    ?.track1_detail as Record<string, unknown> | undefined)
    ?.briefing_meta as {
      eligibility: "active" | "likely" | "inactive";
      ai_info_tab_status: "not_visible" | "off" | "on" | "disabled" | "unknown";
      explanation: string;
    } | undefined) ?? {
      eligibility: briefingEligibility,
      ai_info_tab_status: "unknown" as const,
      explanation: "",
    };

  const aiExposureData = latestScan ? {
    chatgptFreq: latestScan.chatgpt_result ? Number((latestScan.chatgpt_result as Record<string,unknown>).exposure_freq ?? 0) : undefined,
    chatgptSampleSize: latestScan.chatgpt_result ? Number((latestScan.chatgpt_result as Record<string,unknown>).sample_size ?? 0) : undefined,
    geminiFreq: latestScan.gemini_result ? Number((latestScan.gemini_result as Record<string,unknown>).exposure_freq ?? 0) : undefined,
    geminiSampleSize: latestScan.gemini_result ? Number((latestScan.gemini_result as Record<string,unknown>).sample_size ?? 0) : undefined,
  } : undefined;

  // 🔎 실측 증거 — ChatGPT가 내 가게를 실제 언급한 인용문 (없으면 미표시)
  const chatgptCitation: string | null = (() => {
    const cites = (latestScan?.chatgpt_result as { citations?: unknown[] } | null)?.citations;
    if (Array.isArray(cites)) {
      const first = cites.find((c) => typeof c === "string" && (c as string).trim().length > 0);
      if (first) return first as string;
    }
    return null;
  })();

  const photoCategories = (latestScan?.photo_categories as Record<string, number> | null) ?? null;
  const spCompleteness = (latestScan?.smart_place_completeness_result as { has_reservation?: boolean; photo_count?: number } | null) ?? null;
  const hasReservationVal: boolean | null = spCompleteness?.has_reservation ?? null;
  // photo_categories가 빈 {}이면 0이 되므로, 내용이 있을 때만 합산. 없으면 completeness 홈탭 실측값 폴백
  const photoCountTotal: number | null = photoCategories && Object.keys(photoCategories).length > 0
    ? Object.values(photoCategories).reduce((sum, v) => sum + (v as number), 0)
    : spCompleteness?.photo_count != null
      ? spCompleteness.photo_count
      : null;
  const cafeResult = (latestScan?.naver_result as Record<string, unknown> | null | undefined)?.cafe_result as { mentioned: boolean; mention_count: number; exposure_score: number; top_excerpts: string[] } | null ?? null;
  const jisikResult = (latestScan?.naver_result as Record<string, unknown> | null | undefined)?.jisik_result as { mentioned: boolean; mention_count: number; exposure_score: number; top_excerpts: string[] } | null ?? null;
  const blogBiz = business as { blog_url?: string; blog_analyzed_at?: string; blog_post_count?: number; blog_keyword_coverage?: number } | null;
  // aiCitedChannels는 더 이상 여기서 채우지 않음 — DualTrackCard가 클라이언트에서
  // /api/blog/result를 직접 조회해 채운다(위 blog-result 제외 사유 참조).
  const blogContribution = blogBiz?.blog_url ? {
    active: !!(blogBiz.blog_analyzed_at) && !isKeywordEstimated,
    postCount: blogBiz.blog_post_count ?? 0,
    keywordCoverage: blogBiz.blog_keyword_coverage ?? 0,
    analyzedAt: blogBiz.blog_analyzed_at,
    blogUrl: blogBiz.blog_url,
  } : undefined;

  const isCompetitorEstimatedP = gapP.then((res) => !!(res as { is_competitor_estimated?: boolean } | null)?.is_competitor_estimated);
  const channelTrendP2 = channelTrendP.then((res) => (res as import("@/lib/api").ChannelTrendPoint[] | null) ?? []);


  // ── 타입 단순화 헬퍼 ─────────────────────────────────────────
  const bizBase = business as {
    id: string; name: string; category: string; region: string;
    website_url?: string | null; naver_place_id?: string | null;
    naver_place_url?: string | null; google_place_id?: string | null;
    review_count?: number; avg_rating?: number; keywords?: string[];
    has_faq?: boolean | null; has_intro?: boolean | null; has_recent_post?: boolean | null;
    visitor_review_count?: number; receipt_review_count?: number;
    blog_url?: string; blog_analyzed_at?: string; blog_post_count?: number; blog_keyword_coverage?: number;
    blog_mention_count?: number;
    checklist_overrides?: Record<string, unknown> | null;
    smart_place_measured?: { measured_at?: string | null; has_intro?: boolean | null; has_recent_post?: boolean | null } | null;
  } | null;

  const photoSufficient = !!(bizBase?.checklist_overrides?.['__photo_sufficient']);

  // 🎁 "받은 것" 신호 — AI 생성 산출물(실측, 없으면 미표시)
  const deliverableBiz = business as { naver_intro_draft?: string; global_intro_draft?: string; talktalk_faq_draft?: unknown } | null;
  const naverIntroReady = !!(deliverableBiz?.naver_intro_draft && String(deliverableBiz.naver_intro_draft).trim().length > 0);
  const globalIntroReady = !!(deliverableBiz?.global_intro_draft && String(deliverableBiz.global_intro_draft).trim().length > 0);
  const _ttDraft = deliverableBiz?.talktalk_faq_draft as { items?: unknown[]; chat_menus?: unknown[] } | unknown[] | null | undefined;
  const talktalkMenuCount = Array.isArray(_ttDraft)
    ? _ttDraft.length
    : Array.isArray((_ttDraft as { items?: unknown[] })?.items)
    ? (_ttDraft as { items: unknown[] }).items.length
    : Array.isArray((_ttDraft as { chat_menus?: unknown[] })?.chat_menus)
    ? (_ttDraft as { chat_menus: unknown[] }).chat_menus.length
    : 0;

  // ── 렌더링 ───────────────────────────────────────────────────
  return (
    <div className="p-4 pb-24 md:p-8 md:pb-12 space-y-6 md:space-y-10 max-w-6xl mx-auto">
      <MaintenanceBanner />
      <DashboardHeader
        user={user}
        businesses={businesses ? businesses.map((b) => ({ ...b, naver_place_url: b.naver_place_url ?? undefined })) : null}
        business={bizBase ? { ...bizBase, naver_place_url: bizBase.naver_place_url ?? undefined } : null}
        plan={plan}
        isAdmin={isAdmin}
        onboardingDone={onboardingDone}
        briefingEligibility={briefingEligibility}
        accessToken={accessToken}
        scanInfo={scanInfo}
        lastScannedLabel={lastScannedLabel}
        scanUsed={scanUsed}
        scanLimit={scanLimit}
        showRescanNotice={showRescanNoticeFinal}
        rescanIsStale={showRescanIsStale}
        lastQueryUsed={(latestScan?.query_used as string | undefined)}
        displayCity={displayCity}
      />

      {isFromOnboarding && bizBase && (
        <FirstScanBanner
          businessId={bizBase.id}
          businessName={bizBase.name}
          plan={plan}
          hasScanResult={!!latestScan}
        />
      )}

      {bizBase && (
        <>
          {/* ① 진단 Hero + 스캔 트리거 — lg(≥1024) 2단(좌 진단·우 스캔).
              그 미만 세로: 스캔 이력 있으면(재방문) 진단(현황) 먼저, 없으면(신규) 스캔 먼저 — 사장님 "현황 먼저" 철학 반영.
              md(768~1023)에서 2단을 막는 이유: 사이드바 w-60(240px)+스캔 340px를 빼면 hero가 너무 좁아 3채널 그리드가 깨짐 */}
          <div className="flex flex-col lg:flex-row lg:items-start gap-4 lg:gap-5">
            {/* 스캔 트리거 — 모바일: 진단 있으면 order-2(진단 뒤), 없으면 order-1(먼저). lg에서 항상 order-2(우측 고정폭) */}
            <div className={`${latestScan ? "order-2" : "order-1"} lg:order-2 w-full lg:w-[340px] lg:shrink-0`} data-onboarding-tour="scan-button">
              <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-4">
                <ScanWithModal
                  businessId={bizBase.id}
                  businessName={bizBase.name}
                  category={bizBase.category}
                  region={bizBase.region}
                  keywords={bizBase.keywords}
                  scanUsed={scanUsed}
                  scanLimit={scanLimit}
                  plan={plan}
                  lastQueryUsed={(latestScan?.query_used as string | undefined)}
                  stacked
                  secondary={!!latestScan}
                />
                {plan === "free" && (
                  freeScanAvailable ? (
                    <p className="text-sm text-green-700 font-medium mt-2">이번 달 무료 측정 1회 사용 가능해요</p>
                  ) : (
                    <p className="text-sm text-gray-600 font-medium mt-2">이번 달 무료 측정을 사용했어요 · 다음 달에 다시 가능</p>
                  )
                )}
                <div className="mt-3 pt-3 border-t border-gray-100">
                  <p className="text-sm font-semibold text-slate-700 leading-snug flex items-center gap-1.5 mb-2">
                    <Calendar className="w-4 h-4 shrink-0" aria-hidden="true" />
                    개선 후 반영 예상 기간
                  </p>
                  {/* 본문은 "무엇이 · 얼마나" 두 가지만 14px로. 괄호로 붙이던 근거·단서는 아래 접이식으로 옮겼다(추정 표시는 본문에 남긴다) */}
                  <ul className="space-y-1.5 text-sm text-slate-600 leading-snug">
                    <li className="flex flex-wrap items-baseline justify-between gap-x-3">
                      <span>스마트플레이스 정보</span><strong className="text-slate-800">즉시~수일</strong>
                    </li>
                    <li className="flex flex-wrap items-baseline justify-between gap-x-3">
                      <span>네이버 검색 순위</span><strong className="text-slate-800">2~4주</strong>
                    </li>
                    <li className="flex flex-wrap items-baseline justify-between gap-x-3">
                      <span className="break-keep">네이버 AI 브리핑·AI탭</span><strong className="text-slate-800">2~4주 <span className="font-medium text-slate-600">(추정)</span></strong>
                    </li>
                    {GEMINI_LIVE && (
                      <li className="flex flex-wrap items-baseline justify-between gap-x-3">
                        <span>Gemini</span><strong className="text-slate-800 break-keep">2~4주 내 시작 · 안정까지 수개월</strong>
                      </li>
                    )}
                    <li className="flex flex-wrap items-baseline justify-between gap-x-3">
                      <span>ChatGPT</span><strong className="text-slate-800">수개월~1년</strong>
                    </li>
                  </ul>
                  <details className="mt-2 text-sm text-slate-600 group">
                    <summary className="cursor-pointer min-h-[36px] flex items-center font-medium text-blue-700 hover:text-blue-800">
                      기간이 이렇게 잡힌 이유
                    </summary>
                    <ul className="mt-1 space-y-1 pl-4 list-disc leading-snug break-keep">
                      <li>네이버 검색 순위: 경쟁 가게 수와 지역에 따라 달라집니다.</li>
                      <li>네이버 AI 브리핑·AI탭: 네이버가 반영 기간을 공개하지 않아 추정한 값입니다.</li>
                      {GEMINI_LIVE && <li>Gemini: Google 실시간 검색과 연동되어 있어 비교적 먼저 반영되기 시작합니다.</li>}
                      <li>ChatGPT: AI가 미리 공부한 자료를 바탕으로 답하기 때문에 반영이 가장 느립니다.</li>
                    </ul>
                  </details>
                </div>
              </div>
            </div>

            {/* 진단 hero — 모바일: 스캔 있으면 order-1(먼저), 없으면 order-2(스캔 다음). lg에서 항상 order-1(좌측 flex-1) */}
            <div className={`${latestScan ? "order-1" : "order-2"} lg:order-1 lg:flex-1 min-w-0`}>
              {latestScan ? (
                <DashboardScoreZone
                  business={{
                    id: bizBase.id, name: bizBase.name, category: bizBase.category, region: bizBase.region,
                    keywords: bizBase.keywords, is_franchise: isFranchise,
                  }}
                  latestScan={{
                    scanned_at: (latestScan.scanned_at as string | null) ?? null,
                    naver_result: (latestScan.naver_result as { in_briefing?: boolean; captcha_detected?: boolean; error?: string; quota_skipped?: boolean; ad_only?: boolean } | null) ?? null,
                    chatgpt_result: (latestScan.chatgpt_result as { mentioned?: boolean; exposure_freq?: number; sample_size?: number } | null) ?? null,
                    gemini_result: (latestScan.gemini_result as { exposure_freq?: number; sample_size?: number } | null) ?? null,
                    google_result: (latestScan.google_result as { mentioned?: boolean; exposure_freq?: number; sample_size?: number } | null) ?? null,
                    keyword_ranks: (latestScan.keyword_ranks as Record<string, unknown> | null) ?? null,
                    track1_score: latestScan.track1_score as number | null,
                    naver_ai_tab_visible: latestScan.naver_ai_tab_visible as boolean | null,
                  }}
                  briefingEligibility={briefingEligibility}
                  unifiedScore={unifiedScore}
                  scoreChangeDiff={scoreChangeDiff}
                  topMissingKeywords={topMissingKeywords}
                  todayTasks={todayTasks}
                  lastScannedLabel={lastScannedLabel}
                  myRankInList={myRankInList}
                  totalCompetitors={rankingItems.length}
                  benchmarkAvg={benchmark?.fallback ? undefined : benchmark?.avg_score}
                  showStaleRescan={showRescanIsStale}
                  lastGoodNaver={lastGoodNaver}
                />
              ) : (
                /* 첫 스캔 온보딩 — 스캔 후 나타날 정보 미리보기 */
                <div className="bg-gradient-to-br from-slate-50 to-blue-50 border border-blue-100 rounded-xl p-5 space-y-4">
                  <div>
                    <p className="text-base font-bold text-gray-800">측정하면 이런 정보가 나옵니다</p>
                    <p className="text-sm text-gray-600 mt-0.5 leading-snug">오른쪽에서 키워드를 선택하고 AI 측정을 시작하세요</p>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    {([
                      { icon: Search, title: "네이버 3곳 실측", desc: "AI 브리핑·AI탭·일반검색 노출 여부" },
                      { icon: Bot, title: GEMINI_LIVE ? "ChatGPT·Gemini 측정" : "ChatGPT 측정", desc: "최대 100회 질문 중 내 가게 언급 횟수" },
                      { icon: BarChart2, title: "경쟁사 순위 비교", desc: "동네 경쟁 가게 대비 내 위치" },
                      { icon: CheckCircle2, title: "오늘 할 일 안내", desc: "AI 노출 높이는 구체적 액션" },
                    ]).map(({ icon: Icon, title, desc }) => (
                      <div key={title} className="bg-white rounded-lg border border-gray-100 px-3 py-2.5">
                        <div className="flex items-center gap-1.5 mb-1">
                          <Icon className="w-4 h-4 text-gray-700 shrink-0" aria-hidden="true" />
                          <p className="text-sm font-semibold text-gray-800 leading-tight">{title}</p>
                        </div>
                        <p className="text-xs text-gray-600 leading-snug">{desc}</p>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* 측정으로 확인된 점 — 점수와 무관, 실측 사실만(조회 실패·항목 없음 시 안내만) */}
          {bizBase && accessToken && (
            <StrengthSignalsCard bizId={bizBase.id} accessToken={accessToken} />
          )}

          {/* 🎁 Basic 무료 체험 배너 — 비구독 사용자에게만 표시 (체험 전: 유도 / 체험 후: 구독 CTA) */}
          {plan === "free" && accessToken && bizBase && (
            <BasicTrialBanner businessId={bizBase.id} businessName={bizBase.name} authToken={accessToken} />
          )}

          {/* 📊 경쟁사 미등록 — 등록 유도 CTA (free 플랜은 competitors:0 한도라 등록 자체가 403 실패하므로 제외) */}
          {latestScan && plan !== "free" && (competitors?.length ?? 0) === 0 && (
            <div className="flex items-center justify-between gap-3 bg-orange-50 border border-orange-100 rounded-xl px-4 py-3">
              <div className="flex items-center gap-2 min-w-0">
                <BarChart2 className="w-4 h-4 text-orange-600 shrink-0" aria-hidden="true" />
                <p className="text-sm text-gray-700 leading-snug">
                  <span className="font-semibold">경쟁사를 등록</span>하면 내 가게 순위와 키워드 격차를 확인할 수 있습니다
                </p>
              </div>
              <a
                href="/competitors"
                className="shrink-0 text-sm font-semibold text-white bg-orange-700 hover:bg-orange-800 px-3 py-1.5 rounded-lg whitespace-nowrap transition-colors"
              >
                등록하기
              </a>
            </div>
          )}

          {/* 오늘 할 일 — Hero 직후 행동 유도 (모바일: 기본 접힘) */}
          <CollapseSectionWrapper id="section-action" title="오늘 할 일" description="지금 바로 실행할 액션" iconColor="text-rose-700" defaultOpen={true} mobileDefaultOpen={false}>
            <DashboardActionZone
              bizId={bizBase.id}
              accessToken={accessToken}
              hasLatestScan={!!latestScan}
              userCreatedAt={user.created_at ?? null}
              todayTasks={todayTasks}
              guideNote={guideNote}
              actionCopyText={actionCopyText}
              topMissingKeyword={topMissingKeywords[0] ?? null}
              unifiedScore={unifiedScore}
              isSmartPlace={!!(business?.naver_place_id)}
              plan={plan}
              deprioritizeGlobal={true}
              isTrialUser={isTrialUser}
              hasGuide={!!latestGuide}
            />
          </CollapseSectionWrapper>

          {/* ① 네이버 채널별 개선 방법 — 소상공인 최우선 채널. Hero 바로 다음에 배치 */}
          <CollapseSectionWrapper id="section-naver" title="네이버 AI 서비스별 개선 방법" description="노출 높이는 구체적 방법 — 요약 상태는 위 진단 카드 참고" iconColor="text-green-700" defaultOpen={true} mobileDefaultOpen={false} highlight={true}>
            <>
              {/* 4타일 NavBar — 섹션 최상단 */}
              {latestScan && (
                <div className="mb-4">
                  <ScanResultNavBar
                    eligibility={briefingEligibility}
                    // 이번 측정이 실패했으면 직전 성공 측정(있으면)을 쓴다 — 상단 카드와 같은 기준
                    naverInBriefing={
                      lastGoodNaver
                        ? lastGoodNaver.inBriefing
                        : ((latestScan.naver_result as { in_briefing?: boolean } | null)?.in_briefing ?? false)
                    }
                    naverCaptchaBlocked={!lastGoodNaver && isNaverUnmeasured(latestScan.naver_result as NaverResultLike | null)}
                    myRankInList={myRankInList}
                    totalCompetitors={rankingItems.length}
                    keywordRankState={getKeywordRankState(
                      latestScan.keyword_ranks as Record<string, unknown> | null,
                      bizBase?.name as string | undefined,
                      latestScan.scanned_at as string | null,
                    ).state}
                    latestAdOnly={
                      (latestScan.naver_result as { ad_only?: boolean } | null)?.ad_only ?? false
                    }
                    naverAiTabVisible={
                      lastGoodNaver ? lastGoodNaver.aiTabVisible : ((latestScan.naver_ai_tab_visible as boolean | null) ?? null)
                    }
                    isFranchise={isFranchise}
                  />
                </div>
              )}
              {/* 비해당 업종 안내 */}
              {briefingEligibility !== "active" && bizBase?.category && (
                <div className="mb-4">
                  <IneligibleBusinessNotice
                    category={bizBase.category}
                    categoryLabel={CATEGORY_LABEL[bizBase.category] ?? bizBase.category}
                    eligibility={briefingEligibility}
                    isFranchise={isFranchise}
                  />
                </div>
              )}
              <DashboardInsightZone
                bizId={bizBase.id}
                bizName={bizBase.name}
                accessToken={accessToken}
                subscriptionPlan={subscriptionPlan}
                plan={plan}
                category={bizBase.category}
                briefingMeta={briefingMeta}
                photoCategories={photoCategories}
                photoGuides={photoGuides}
                blogMentionCount={bizBase?.blog_mention_count ?? 0}
                blogChecked={isBlogLookupFailed(latestScan?.naver_result as { blog_checked?: boolean } | null | undefined, latestScan?.score_breakdown) ? false : undefined}
                reviewCount={bizBase.review_count ?? 0}
                hasIntro={smartPlaceStatus.introUnmeasured ? null : smartPlaceStatus.hasIntro}
                hasRecentPost={smartPlaceStatus.hasRecentPost}
                hasReservation={hasReservationVal}
                photoCount={photoCountTotal}
                naverPlaceId={bizBase.naver_place_id ?? null}
                naverPlaceUrl={bizBase.naver_place_url ?? null}
                photoSufficient={photoSufficient}
                recentPostConfirmedAt={smartPlaceStatus.recentPostConfirmedAt}
                isFranchise={isFranchise}
                keywordCount={bizBase.keywords?.length ?? 0}
                latestAdOnly={(latestScan?.naver_result as { ad_only?: boolean } | null | undefined)?.ad_only ?? false}
                cafeResult={cafeResult}
                jisikResult={jisikResult}
                keywords={bizBase.keywords ?? []}
                initialKeywordRanks={(latestScan?.keyword_ranks as Record<string, unknown> | null) ?? null}
                userGroup={(() => { const rawGroup = getUserGroup(bizBase.category, isFranchise, briefingCats.active, briefingCats.likely); return rawGroup === "franchise" ? "INACTIVE" : rawGroup as "ACTIVE" | "LIKELY" | "INACTIVE"; })()}
                region={bizBase.region}
                />
            </>
          </CollapseSectionWrapper>

          {/* ② 콘텐츠 생성 도구 — 네이버 소개글·톡톡 메뉴 (네이버 도구 → 네이버 섹션 바로 다음 배치) */}
          <CollapseSectionWrapper id="section-content" title="콘텐츠 생성 도구" description="네이버 소개글 · 톡톡 채팅방 메뉴 초안 — 펼쳐서 생성·복사" iconColor="text-purple-600" defaultOpen={false} badgeText={latestScan && !naverIntroReady ? "AI 소개글 초안 미생성" : undefined} badgeColor="amber">
            <DashboardContentZone
              bizId={bizBase.id}
              plan={plan}
              planLabel={planLabel}
              planFaqLimit={planFaqLimit}
              naverIntroDraft={business?.naver_intro_draft}
              naverIntroGeneratedAt={business?.naver_intro_generated_at}
              talktalkFaqDraft={business?.talktalk_faq_draft as { items: Array<{ question: string; answer: string; category: string }>; chat_menus: string[] } | null | undefined}
              talktalkFaqGeneratedAt={business?.talktalk_faq_generated_at}
            />
          </CollapseSectionWrapper>

          {/* 🔎 실측 증거 미리보기 — ChatGPT 실제 인용문 (글로벌 AI 데이터, 없으면 미표시) */}
          {latestScan && (
            <DashboardEvidencePreview
              chatgptCitation={chatgptCitation}
              myRankInList={myRankInList}
              totalCompetitors={rankingItems.length}
            />
          )}

          {/* 🎁 받은 것 신호 — AI 생성 산출물 (실측, 없으면 미표시) */}
          <DashboardDeliverableSignal
            naverIntroReady={naverIntroReady}
            talktalkMenuCount={talktalkMenuCount}
            globalIntroReady={globalIntroReady}
          />

          {/* ⑤ 상세 분석 데이터 — 접힘 */}
          <CollapseSectionWrapper id="section-detail" title="상세 분석 데이터" description="AI 서비스별 분석 · 경쟁사 비교 · AI 언급" iconColor="text-indigo-600">
            <Suspense fallback={<div className="h-40 rounded-xl bg-gray-100 animate-pulse" aria-busy="true" aria-label="상세 분석 데이터 불러오는 중" />}>
              <Await promise={Promise.all([actionLogsP, competitorKeywordSourcesP, channelTrendP2])}>
                {([actionLogs, competitorKeywordSources, channelTrend]) => (
                  <DashboardDetailZone
                    business={{
                      id: bizBase.id, name: bizBase.name, category: bizBase.category, region: bizBase.region,
                      website_url: bizBase.website_url, keywords: bizBase.keywords,
                      review_count: bizBase.review_count, avg_rating: bizBase.avg_rating,
                      naver_place_id: bizBase.naver_place_id, naver_place_url: bizBase.naver_place_url,
                      google_place_id: bizBase.google_place_id,
                      blog_url: bizBase.blog_url, blog_analyzed_at: bizBase.blog_analyzed_at,
                      blog_post_count: bizBase.blog_post_count, blog_keyword_coverage: bizBase.blog_keyword_coverage,
                      is_franchise: isFranchise,
                    }}
                    latestScan={latestScan}
                    hasLatestScan={!!latestScan}
                    accessToken={accessToken}
                    plan={plan}
                    subscriptionPlan={subscriptionPlan}
                    briefingEligibility={briefingEligibility}
                    isFranchise={isFranchise}
                    track1Score={track1Score}
                    track2Score={track2Score}
                    naverWeight={naverWeight}
                    globalWeight={globalWeight}
                    unifiedScore={unifiedScore}
                    growthStage={growthStage}
                    growthStageLabel={growthStageLabel}
                    isKeywordEstimated={isKeywordEstimated}
                    topMissingKeywords={topMissingKeywords}
                    hiddenKeywordCount={trialHiddenKeywordCount}
                    benchmarkAvg={benchmark?.fallback ? undefined : benchmark?.avg_score}
                    smartPlaceStatus={smartPlaceStatus}
                    allPlatformResults={allPlatformResults}
                    naverChannelScore={naverChannelScore}
                    globalChannelScore={globalChannelScore}
                    kakaoResult={kakaoResult}
                    kakaoScore={kakaoScore}
                    kakaoChecklist={kakaoChecklist}
                    kakaoRegistered={kakaoRegistered}
                    websiteCheckResult={websiteCheckResult}
                    history={history ? history.map((h) => ({ ...h, exposure_freq: (h.exposure_freq as number | null) ?? 0 })) : null}
                    actionLogs={actionLogs}
                    rankingItems={rankingItems}
                    myRankInList={myRankInList}
                    topCompetitor={topCompetitor}
                    competitorKeywordSources={competitorKeywordSources}
                    missingItems={missingItems}
                    aiExposureData={aiExposureData}
                    blogContribution={blogContribution}
                    scoreChangeDiff={scoreChangeDiff}
                    channelTrend={channelTrend}
                  />
                )}
              </Await>
            </Suspense>
          </CollapseSectionWrapper>

          {/* ⑥ 글로벌 AI — INACTIVE/프랜차이즈는 핵심 대안 채널이나, 자동 펼침 시 ①③과 겹쳐 페이지 과다 길어짐(2026-07-07 실측) → 배지로 우선순위만 표시 */}
          <CollapseSectionWrapper id="section-global" title="글로벌 AI 현황" description={GEMINI_LIVE ? "ChatGPT · Gemini · Google AI 실측 · 글로벌 소개글" : "ChatGPT · Google AI 실측 · 글로벌 소개글"} iconColor="text-blue-600" defaultOpen={false} badgeText={(briefingEligibility === "inactive" || isFranchise) ? "핵심 경로" : undefined} badgeColor="blue">
            <DashboardGlobalAiZone
              category={bizBase.category}
              plan={plan}
              schemaSeoScore={(latestScan?.score_breakdown as Record<string, number> | null | undefined)?.schema_seo ?? null}
              websiteUrl={bizBase.website_url}
              websiteCheckResult={websiteCheckResult}
              globalWeight={globalWeight}
              googlePlaceRegistered={!!bizBase.google_place_id}
              bizId={bizBase.id}
              planLabel={planLabel}
              planFaqLimit={planFaqLimit}
              globalIntroDraft={business?.global_intro_draft}
              globalIntroGeneratedAt={business?.global_intro_generated_at}
              chatgptFreq={aiExposureData?.chatgptFreq}
              chatgptSampleSize={aiExposureData?.chatgptSampleSize}
              geminiFreq={aiExposureData?.geminiFreq}
              geminiSampleSize={aiExposureData?.geminiSampleSize}
              googleMentioned={(() => { const g = allPlatformResults.google; if (!g || g.error) return null; return !!(g.in_ai_overview ?? g.mentioned); })()}
              googleError={!!allPlatformResults.google?.error}
            />
          </CollapseSectionWrapper>

          {/* ⑧ AI 채널 안내 · 심화 가이드 — 접힘, 최하단 */}
          <CollapseSectionWrapper id="section-guidance" title="AI 노출 안내 · 심화 가이드" description="AI 노출 조건 · 단계 가이드 · 경쟁사 추정 안내" iconColor="text-gray-600">
            <>
              <NaverAiPathwayCard
                briefingEligibility={briefingEligibility}
                isFranchise={isFranchise}
                latestAdOnly={(latestScan?.naver_result as { ad_only?: boolean } | null | undefined)?.ad_only ?? false}
                globalWeight={globalWeight}
              />
              <Suspense fallback={
    <DashboardGuidanceZone
                bizId={bizBase.id}
                eligibility={briefingEligibility}
                plan={plan}
                hasLatestScan={!!latestScan}
                isCompetitorEstimated={false}
                userCreatedAt={user.created_at ?? null}
                category={bizBase.category}
              />
                }>
                <Await promise={isCompetitorEstimatedP}>
                  {(isCompetitorEstimated) => (
                  <DashboardGuidanceZone
                    bizId={bizBase.id}
                    eligibility={briefingEligibility}
                    plan={plan}
                    hasLatestScan={!!latestScan}
                    isCompetitorEstimated={isCompetitorEstimated}
                    userCreatedAt={user.created_at ?? null}
                    category={bizBase.category}
                  />
                  )}
                </Await>
              </Suspense>
            </>
          </CollapseSectionWrapper>

          <DashboardFooter
            bizId={bizBase.id}
            bizName={bizBase.name}
            plan={plan}
            accessToken={accessToken}
          />
        </>
      )}
    </div>
  );
}

// 탭·북마크·스크린리더가 화면을 구분하도록 화면별 제목 지정(WCAG 2.4.2, 2026-11-09)
export const metadata = { title: "대시보드 | AEOlab" };
