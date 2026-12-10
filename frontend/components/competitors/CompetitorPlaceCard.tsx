"use client";

import { useState } from "react";
import { RefreshCw, Star, CheckCircle, XCircle, Info, Lock, ExternalLink, Bot, Newspaper, Globe, HelpCircle, KeyRound, Target } from "lucide-react";
import { updateCompetitor, syncCompetitorPlace, ApiError } from "@/lib/api";
import { VotedKeywordsBlock, type VotedKeywordsRaw } from "@/components/competitors/VotedKeywords";

// 플레이스 카드에 필요한 최소 Competitor 필드만 정의
interface CompetitorWithPlace {
  id: string;
  name: string;
  naver_place_id?: string;
  place_review_count?: number | null;
  place_avg_rating?: number | null;
  place_has_faq?: boolean;
  place_has_recent_post?: boolean;
  place_has_menu?: boolean;
  place_photo_count?: number | null;
  place_synced_at?: string | null;
  review_voted_keywords?: VotedKeywordsRaw | null;
  // 신규 필드 (v3.1)
  blog_mention_count?: number | null;
  website_url?: string | null;
  website_seo_score?: number | null;
  website_seo_result?: Record<string, boolean | number | string> | null;
  comp_keywords?: string[] | null;  // DB 컬럼이 TEXT[] — 경쟁사 자체 보유 키워드 목록(covered)만 저장됨
  // 신규 필드 (v5.5)
  place_has_intro?: boolean;
  ai_excerpt?: string | null;
  faq_questions?: string[] | null;
  // 신규 필드 (v5.6)
  weakness_data?: {
    competitor_name: string;
    total_posts_analyzed: number;
    has_weakness: boolean;
    fetch_failed?: boolean;
    weaknesses: Array<{
      keyword: string;
      count: number;
      opportunity: string;
    }>;
  } | null;
}

interface Props {
  competitor: CompetitorWithPlace;
  myReviewCount: number;
  myAvgRating: number | null;
  onSyncRequest: () => Promise<{ refreshed: boolean } | void> | void;
  accessToken?: string;
  onPlaceIdSaved?: () => void;
  myBlogMentions?: number | null;   // 내 가게 블로그 언급 수 (비교용) — null=측정 실패
  canViewStartup?: boolean;  // 창업패키지+ 여부 (키워드 섹션 잠금)
  competitorOnlyKeywords?: string[];  // 경쟁사가 가진, 내겐 없는 키워드 (gap_analyzer 계산, 내 가게 텍스트 기준)
  pioneerKeywords?: string[];         // 아무도 선점하지 않은 키워드 (gap_analyzer 전체 계산, 경쟁사 무관 공통값)
  onFetchFaq?: () => void;
  isFetchingFaq?: boolean;
  onFetchWeakness?: () => void;
  isFetchingWeakness?: boolean;
}

function ReviewCompareBar({
  myCount,
  compCount,
}: {
  myCount: number;
  compCount: number;
}) {
  const total = Math.max(myCount + compCount, 1);
  const myPct = Math.round((myCount / total) * 100);
  const compPct = 100 - myPct;
  const diff = compCount - myCount;

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between text-sm">
        <span className="font-medium text-blue-700">내 가게</span>
        <span className="font-medium text-gray-700">{myCount}개 리뷰</span>
      </div>
      <div className="h-2.5 bg-gray-100 rounded-full overflow-hidden flex">
        <div
          className="h-full bg-blue-500 rounded-l-full transition-all"
          style={{ width: `${myPct}%` }}
        />
        <div
          className="h-full bg-red-300 rounded-r-full transition-all"
          style={{ width: `${compPct}%` }}
        />
      </div>
      <div className="flex items-center justify-between text-sm">
        <span className="text-gray-600">{compCount}개 리뷰</span>
        {diff > 0 ? (
          <span className="px-2.5 py-0.5 rounded-full bg-red-100 text-red-700 font-semibold text-sm border border-red-200">
            리뷰 {diff}개 부족
          </span>
        ) : diff < 0 ? (
          <span className="px-2.5 py-0.5 rounded-full bg-green-100 text-green-700 font-semibold text-sm border border-green-200">
            리뷰 {Math.abs(diff)}개 앞서는 중
          </span>
        ) : (
          <span className="px-2.5 py-0.5 rounded-full bg-gray-100 text-gray-600 text-sm">
            동률
          </span>
        )}
      </div>
    </div>
  );
}

function StarRating({ rating }: { rating: number | null }) {
  if (rating === null) {
    return (
      <span className="flex items-center gap-0.5">
        {[1, 2, 3, 4, 5].map((i) => (
          <Star key={i} className="w-3.5 h-3.5 text-gray-200 fill-gray-100" />
        ))}
        <span className="ml-1 text-sm text-gray-600">정보 없음</span>
      </span>
    );
  }
  const full = Math.floor(rating);
  const half = rating - full >= 0.5;
  return (
    <span className="flex items-center gap-0.5">
      {[1, 2, 3, 4, 5].map((i) => (
        <Star
          key={i}
          className={`w-3.5 h-3.5 ${
            i <= full
              ? "text-yellow-400 fill-yellow-400"
              : i === full + 1 && half
              ? "text-yellow-300 fill-yellow-200"
              : "text-gray-200 fill-gray-100"
          }`}
        />
      ))}
      <span className="ml-1 text-sm font-semibold text-gray-700">
        {rating.toFixed(1)}
      </span>
    </span>
  );
}

// 경쟁사 현황만 보여주는 단순 카드 (내 가게 데이터는 별도 수집 필요)
function CompletenessItem({
  label,
  tip,
  hasComp,
}: {
  label: string;
  tip: string;   // 경쟁사가 보유했을 때 사용자에게 보여줄 행동 안내
  hasComp: boolean;
}) {
  return (
    <div className="flex items-start justify-between py-2.5 border-b border-gray-100 last:border-0 gap-3">
      <div className="flex-1 min-w-0">
        <p className="text-sm text-gray-700 font-medium">{label}</p>
        {hasComp && (
          <p className="text-sm text-amber-700 mt-0.5 leading-snug">{tip}</p>
        )}
      </div>
      <div className="shrink-0 mt-0.5">
        {hasComp ? (
          <span className="inline-flex items-center gap-1 text-sm font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200 px-2 py-0.5 rounded-full whitespace-nowrap">
            <CheckCircle className="w-3 h-3" /> 경쟁사 등록
          </span>
        ) : (
          <span className="inline-flex items-center gap-1 text-sm text-gray-600 bg-gray-100 px-2 py-0.5 rounded-full whitespace-nowrap">
            <XCircle className="w-3 h-3" /> 미등록
          </span>
        )}
      </div>
    </div>
  );
}

// 웹사이트 SEO 항목용 (경쟁사 보유 여부만)
function SeoItem({ label, hasComp }: { label: string; hasComp: boolean }) {
  return (
    <div className="flex items-center justify-between py-2 border-b border-gray-100 last:border-0">
      <span className="text-sm text-gray-700">{label}</span>
      {hasComp ? (
        <span className="inline-flex items-center gap-1 text-sm font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200 px-2 py-0.5 rounded-full">
          <CheckCircle className="w-3 h-3" /> 적용
        </span>
      ) : (
        <span className="inline-flex items-center gap-1 text-sm text-gray-600 bg-gray-100 px-2 py-0.5 rounded-full">
          <XCircle className="w-3 h-3" /> 미적용
        </span>
      )}
    </div>
  );
}

function LockedFeature({ requiredPlan, feature }: { requiredPlan: string; feature: string }) {
  return (
    <div className="flex items-center gap-2 py-2 px-3 bg-gray-50 rounded-lg border border-dashed border-gray-200">
      <Lock className="w-3.5 h-3.5 text-gray-300 shrink-0" />
      <span className="text-sm text-gray-600">{feature} — {requiredPlan} 플랜부터 이용 가능</span>
    </div>
  );
}

function BlogMentionBar({
  myCount,
  compCount,
}: {
  myCount: number;
  compCount: number;
}) {
  const total = Math.max(myCount + compCount, 1);
  const myPct = Math.round((myCount / total) * 100);
  const compPct = 100 - myPct;
  const diff = compCount - myCount;

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between text-sm">
        <span className="font-medium text-blue-700">내 가게</span>
        <span className="font-medium text-gray-700">{myCount}회</span>
      </div>
      <div className="h-2.5 bg-gray-100 rounded-full overflow-hidden flex">
        <div
          className="h-full bg-blue-500 rounded-l-full transition-all"
          style={{ width: `${myPct}%` }}
        />
        <div
          className="h-full bg-amber-300 rounded-r-full transition-all"
          style={{ width: `${compPct}%` }}
        />
      </div>
      <div className="flex items-center justify-between text-sm">
        <span className="text-gray-600">경쟁사 {compCount}회</span>
        {diff > 0 ? (
          <span className="px-2.5 py-0.5 rounded-full bg-amber-100 text-amber-700 font-semibold text-sm border border-amber-200">
            경쟁사 {diff}회 더 많음
          </span>
        ) : diff < 0 ? (
          <span className="px-2.5 py-0.5 rounded-full bg-green-100 text-green-700 font-semibold text-sm border border-green-200">
            {Math.abs(diff)}회 앞서는 중
          </span>
        ) : (
          <span className="px-2.5 py-0.5 rounded-full bg-gray-100 text-gray-600 text-sm">동률</span>
        )}
      </div>
      <p className="text-sm text-gray-600 leading-relaxed">
        블로그 포스팅이 많을수록 AI 검색에서 더 자주 언급됩니다.
      </p>
    </div>
  );
}

// 핵심 격차 1줄 — 스크롤·클릭 없이 "오늘 뭘 해야 하는지"를 바로 보여주기 위해
// 리뷰수·블로그언급·소개글/메뉴 데이터 중 가장 큰 신호 하나만 뽑아낸다.
// CompetitorsClient.tsx의 목록(접힌) 카드에서도 그대로 재사용 — 상세를 펼쳐야만
// 보이던 걸 기본 화면에도 노출하기 위해 순수 함수로 분리(2026-09-02).
export type CoreGapTone = "behind" | "ahead" | "opportunity";
export interface CoreGap {
  text: string;
  tone: CoreGapTone;
}

/**
 * 핵심 격차 입력값 정리 — 확인하지 못한 값은 null/undefined 로 넘겨 격차 계산에서 뺀다(2026-12-02).
 * 이전에는 아직 수집하지 않은 경쟁사의 DB 기본값(리뷰 0, 소개글·메뉴 False)이 그대로 들어가
 * "경쟁사 소개글 미등록 — 선점 기회"처럼 확인하지 않은 사실을 말했다.
 * - 경쟁사는 플레이스 수집(place_synced_at)이 있을 때만 리뷰·소개글·메뉴를 쓴다.
 * - 리뷰·블로그 수 0 은 수집 실패와 구분할 수 없어 확인 전이다(내 가게 쪽도 같다).
 */
export function coreGapInput({
  competitor,
  myReviewCount,
  myBlogMentions,
}: {
  competitor: {
    place_synced_at?: string | null;
    place_review_count?: number | null;
    place_has_intro?: boolean | null;
    place_has_menu?: boolean | null;
    blog_mention_count?: number | null;
  };
  myReviewCount: number | null | undefined;
  myBlogMentions: number | null | undefined;
}) {
  const synced = !!competitor.place_synced_at;
  const positive = (v: number | null | undefined): number | null => (typeof v === "number" && v > 0 ? v : null);
  return {
    myReviewCount: positive(myReviewCount),
    compReviewCount: synced ? positive(competitor.place_review_count) : null,
    myBlogMentions: positive(myBlogMentions),
    compBlogMentions: positive(competitor.blog_mention_count),
    compHasIntro: synced ? competitor.place_has_intro ?? undefined : undefined,
    compHasMenu: synced ? competitor.place_has_menu ?? undefined : undefined,
  };
}

export function computeCoreGap({
  myReviewCount,
  compReviewCount,
  myBlogMentions,
  compBlogMentions,
  compHasIntro,
  compHasMenu,
}: {
  myReviewCount: number | null;
  compReviewCount: number | null;
  myBlogMentions: number | null;
  compBlogMentions: number | null | undefined;
  compHasIntro?: boolean;
  compHasMenu?: boolean;
}): CoreGap | null {
  type Gap = CoreGap & { weight: number };
  const gaps: Gap[] = [];

  if (myReviewCount != null && compReviewCount != null) {
    const reviewDiff = compReviewCount - myReviewCount;
    if (Math.abs(reviewDiff) >= 5) {
      gaps.push(
        reviewDiff > 0
          ? { text: `리뷰 ${reviewDiff}개 뒤처짐`, tone: "behind", weight: reviewDiff }
          : { text: `리뷰 ${-reviewDiff}개 앞섬`, tone: "ahead", weight: -reviewDiff * 0.6 }
      );
    }
  }

  if (myBlogMentions != null && compBlogMentions != null) {
    const blogDiff = compBlogMentions - myBlogMentions;
    if (Math.abs(blogDiff) >= 3) {
      gaps.push(
        blogDiff > 0
          ? { text: `블로그 언급(추정) ${blogDiff}건 뒤처짐`, tone: "behind", weight: blogDiff }
          : { text: `블로그 언급(추정) ${-blogDiff}건 앞섬`, tone: "ahead", weight: -blogDiff * 0.6 }
      );
    }
  }

  // 의도적으로 엄격 비교(=== false, null/undefined는 배제) — 동기화 미완료(null)를 "미등록"으로
  // 오해석해 선점 기회를 잘못 표시하지 않기 위함. 다른 컴포넌트(CompletenessItem)는 표시 목적이
  // 달라 `?? false`로 null도 "미등록"으로 보여주는데, 여기선 그 완화된 처리를 쓰지 않는다.
  if (compHasIntro === false) {
    gaps.push({ text: "경쟁사 소개글 미등록 — 선점 기회", tone: "opportunity", weight: 8 });
  }
  if (compHasMenu === false) {
    gaps.push({ text: "경쟁사 대표메뉴 미등록 — 선점 기회", tone: "opportunity", weight: 6 });
  }

  if (gaps.length === 0) return null;
  gaps.sort((a, b) => b.weight - a.weight);
  const { text, tone } = gaps[0];
  return { text, tone };
}

export function coreGapToneClass(tone: CoreGapTone): string {
  return tone === "behind"
    ? "bg-amber-100 text-amber-700 border-amber-200"
    : tone === "ahead"
    ? "bg-green-100 text-green-700 border-green-200"
    : "bg-blue-100 text-blue-700 border-blue-200";
}

function CoreGapBadge(props: {
  myReviewCount: number | null;
  compReviewCount: number | null;
  myBlogMentions: number | null;
  compBlogMentions: number | null | undefined;
  compHasIntro?: boolean;
  compHasMenu?: boolean;
}) {
  const gap = computeCoreGap(props);
  if (!gap) return null;

  return (
    <div
      role="status"
      aria-live="polite"
      className={`inline-flex items-center gap-1.5 text-sm font-semibold px-2.5 py-1 rounded-full border w-fit ${coreGapToneClass(gap.tone)}`}
    >
      {gap.text}
    </div>
  );
}

export function CompetitorPlaceCard({
  competitor,
  myReviewCount,
  myAvgRating,
  onSyncRequest,
  accessToken,
  onPlaceIdSaved,
  myBlogMentions = null,
  canViewStartup = false,
  competitorOnlyKeywords = [],
  pioneerKeywords = [],
  onFetchFaq,
  isFetchingFaq = false,
  onFetchWeakness,
  isFetchingWeakness = false,
}: Props) {
  const [syncing, setSyncing] = useState(false);
  const [syncNotice, setSyncNotice] = useState<{ tone: "info" | "error"; text: string } | null>(null);
  // 저장된 naver_place_id가 있으면 초기값으로 pre-populate
  const [localPlaceId, setLocalPlaceId] = useState(competitor.naver_place_id ?? "");
  const [isSaving, setIsSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  const [saveSuccess, setSaveSuccess] = useState(false);

  // page.tsx는 Supabase 직접 쿼리(raw 컬럼명), 백엔드 API는 매핑명 — 둘 다 체크
  const hasData = !!(
    competitor.place_synced_at ||
    (competitor as unknown as Record<string, unknown>).naver_place_last_synced_at
  );

  const handleSync = async () => {
    setSyncing(true);
    setSyncNotice(null);
    try {
      const r = await onSyncRequest();
      if (r && r.refreshed === false) {
        // 1시간 안에 이미 확인한 값 — 네이버에 다시 접속하지 않았다
        setSyncNotice({ tone: "info", text: "방금 확인한 값이에요. 1시간 뒤에 다시 새로고침할 수 있어요." });
      }
    } catch (e) {
      if (e instanceof ApiError && e.status === 429) {
        setSyncNotice({ tone: "info", text: "너무 자주 눌렀어요. 잠시 후 다시 시도해 주세요." });
      } else if (e instanceof ApiError && e.status === 503) {
        setSyncNotice({ tone: "info", text: "지금 네이버 확인 요청이 몰려 있어요. 저장된 값은 그대로예요. 잠시 후 다시 시도해 주세요." });
      } else {
        setSyncNotice({ tone: "error", text: "새로고침하지 못했어요. 잠시 후 다시 시도해 주세요." });
      }
    } finally {
      setSyncing(false);
      setTimeout(() => setSyncNotice(null), 6000);
    }
  };

  const handleSavePlaceId = async () => {
    const trimmed = localPlaceId.trim();
    if (!trimmed || !accessToken) return;
    setIsSaving(true);
    setSaveError("");
    try {
      await updateCompetitor(competitor.id, { naver_place_id: trimmed }, accessToken);
      const syncOk = await syncCompetitorPlace(competitor.id, accessToken)
        .then(() => true)
        .catch(() => false);
      setSaveSuccess(true);
      if (!syncOk) {
        setSaveError('플레이스 ID 저장 완료. 데이터 수집은 새로고침 버튼으로 직접 실행하세요.');
      }
      setTimeout(() => onPlaceIdSaved?.(), 1500); // 성공 메시지 잠깐 보여준 뒤 새로고침
    } catch {
      setSaveError("저장 중 오류가 발생했습니다. 다시 시도해주세요.");
    } finally {
      setIsSaving(false);
    }
  };

  const syncedTimeLabel = competitor.place_synced_at
    ? new Date(competitor.place_synced_at).toLocaleString("ko-KR", {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      })
    : null;

  if (!hasData) {
    return (
      <div className="mt-3 bg-gray-50 border border-dashed border-gray-200 rounded-xl p-4 space-y-3">
        <div className="flex items-start gap-3">
          <Info className="w-4 h-4 text-blue-400 mt-0.5 shrink-0" />
          <div className="flex-1 min-w-0">
            <p className="text-sm font-medium text-gray-700 leading-relaxed">
              네이버 플레이스 ID를 입력하면
            </p>
            <p className="text-sm text-gray-600">
              리뷰 수·평점을 자동으로 가져옵니다
            </p>
          </div>
        </div>

        {/* 플레이스 ID 입력 필드 */}
        <div className="space-y-2">
          <div className="flex gap-2">
            <input
              type="text"
              inputMode="numeric"
              placeholder="예: 1234567890"
              value={localPlaceId}
              onChange={(e) => setLocalPlaceId(e.target.value.replace(/\D/g, ""))}
              className="flex-1 border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
            <button
              onClick={handleSavePlaceId}
              disabled={isSaving || !localPlaceId.trim()}
              className="shrink-0 bg-blue-600 text-white text-sm font-semibold px-4 py-2 rounded-lg hover:bg-blue-700 transition-colors disabled:opacity-50 flex items-center gap-1.5"
            >
              {isSaving ? (
                <><RefreshCw className="w-3.5 h-3.5 animate-spin" />저장 중</>
              ) : (
                "저장"
              )}
            </button>
          </div>
          <p className="text-sm text-gray-600 leading-relaxed">
            네이버 지도에서 업체 검색 후 URL의 숫자 복사 (예: map.naver.com/p/entry/place/<strong>1234567890</strong>)
          </p>
          {saveError && (
            <p className="text-sm text-red-700">{saveError}</p>
          )}
          {saveSuccess && (
            <p className="text-sm text-green-700 font-semibold">
              ✓ 저장 완료! 데이터를 수집하는 중입니다
            </p>
          )}
          {/* 이미 place_id가 있으면 동기화 버튼 표시 */}
          {localPlaceId && !saveSuccess && (
            <button
              onClick={handleSync}
              disabled={syncing}
              className="flex items-center gap-1.5 text-sm text-blue-600 hover:text-blue-800 transition-colors disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${syncing ? "animate-spin" : ""}`} />
              {syncing ? "동기화 중..." : "저장된 ID로 지금 동기화"}
            </button>
          )}
          {syncNotice && (
            <p role="status" className={`text-sm ${syncNotice.tone === "error" ? "text-red-700" : "text-gray-700"}`}>
              {syncNotice.text}
            </p>
          )}
        </div>
      </div>
    );
  }

  const compReviewCount = competitor.place_review_count ?? 0;
  const compAvgRating = competitor.place_avg_rating ?? 0;
  const ratingDiff = (myAvgRating ?? 0) - compAvgRating;

  return (
    <div className="mt-3 bg-white border border-gray-100 rounded-xl p-4 space-y-4">
      {/* 헤더: 마지막 동기화 + 새로고침 버튼 */}
      <div className="flex items-center justify-between">
        <span className="text-sm font-semibold text-gray-700">네이버 플레이스 비교</span>
        <div className="flex items-center gap-2">
          {syncedTimeLabel && (
            <span className="text-sm text-gray-600">{syncedTimeLabel} 기준</span>
          )}
          <button
            onClick={handleSync}
            disabled={syncing}
            className="p-2.5 rounded-lg hover:bg-gray-100 text-gray-600 hover:text-gray-700 transition-colors disabled:opacity-50"
            title="수동 새로고침"
            aria-label="수동 새로고침"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${syncing ? "animate-spin" : ""}`} />
          </button>
        </div>
      </div>
      {syncNotice && (
        <p role="status" className={`text-sm -mt-2 ${syncNotice.tone === "error" ? "text-red-700" : "text-gray-700"}`}>
          {syncNotice.text}
        </p>
      )}

      {/* 핵심 격차 1줄 — 클릭·스크롤 없이 바로 보이는 위치 */}
      <CoreGapBadge {...coreGapInput({ competitor, myReviewCount, myBlogMentions })} />

      {/* 리뷰 수 비교 */}
      <div>
        <div className="text-sm font-medium text-gray-600 mb-2">리뷰 수 비교</div>
        <ReviewCompareBar myCount={myReviewCount} compCount={compReviewCount} />
      </div>

      {/* 평점 비교 */}
      <div className="flex items-center justify-between">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <span className="text-sm text-gray-600 w-16">내 가게</span>
            <StarRating rating={myAvgRating} />
          </div>
          <div className="flex items-center gap-2">
            <span className="text-sm text-gray-600 w-16">경쟁사</span>
            <StarRating rating={compAvgRating} />
          </div>
        </div>
        {compAvgRating > 0 && myAvgRating !== null && (
          <div>
            {ratingDiff < -0.2 ? (
              <span className="text-sm font-semibold text-orange-700 bg-orange-50 border border-orange-200 px-2.5 py-1 rounded-full">
                평점 {Math.abs(ratingDiff).toFixed(1)} 낮음
              </span>
            ) : ratingDiff > 0.2 ? (
              <span className="text-sm font-semibold text-green-700 bg-green-50 border border-green-200 px-2.5 py-1 rounded-full">
                평점 {ratingDiff.toFixed(1)} 높음
              </span>
            ) : (
              <span className="text-sm text-gray-600 bg-gray-50 px-2 py-1 rounded-full">
                비슷한 평점
              </span>
            )}
          </div>
        )}
      </div>

      {/* 플레이스 완성도 — 경쟁사 현황 + 행동 안내 */}
      <div>
        <div className="flex items-center justify-between mb-2">
          <span className="text-sm font-medium text-gray-600">스마트플레이스 현황</span>
          <span className="text-sm text-gray-600">경쟁사 기준</span>
        </div>
        <div className="bg-gray-50 rounded-xl px-3 py-1">
          <CompletenessItem
            label="사업장 소개글 등록"
            tip="경쟁사가 소개글을 등록했습니다. 소개글은 AI 검색이 가게를 설명하는 핵심 소스입니다 — 500자 이상 작성을 권장합니다."
            hasComp={competitor.place_has_intro ?? false}
          />
          <CompletenessItem
            label="소개글 Q&A 섹션 포함"
            tip="경쟁사가 소개글에 Q&A를 포함하고 있습니다. 스마트플레이스 사장님 Q&A 탭은 폐기됐으므로, 소개글(업체정보 → 소개글)에 Q&A를 자연스럽게 넣는 방식이 현재 활용 가능한 경로입니다."
            hasComp={competitor.place_has_faq ?? false}
          />
          <CompletenessItem
            label="최근 소식·이벤트 게시"
            tip="경쟁사가 소식을 올리고 있습니다. 주 1회 소식을 게시하면 AI 검색 최신성에 도움이 될 수 있습니다."
            hasComp={competitor.place_has_recent_post ?? false}
          />
          <CompletenessItem
            label="메뉴·서비스 가격표 등록"
            tip="경쟁사가 메뉴/가격표를 등록했습니다. 메뉴 정보는 AI가 가게를 소개할 때 자주 활용합니다."
            hasComp={competitor.place_has_menu ?? false}
          />
          {competitor.place_photo_count != null && (
            <div className="flex items-center justify-between py-2.5 last:border-0">
              <p className="text-sm text-gray-700 font-medium">사진 등록 수</p>
              <span className="text-sm font-bold text-gray-800">{competitor.place_photo_count}장</span>
            </div>
          )}
        </div>
        {/* 모두 미등록인 경우 안내 */}
        {!(competitor.place_has_intro || competitor.place_has_faq || competitor.place_has_recent_post || competitor.place_has_menu) && (
          <p className="text-sm text-gray-600 mt-2 px-1">
            경쟁사도 아직 미등록 — 먼저 등록하면 AI 검색에서 앞설 수 있습니다.
          </p>
        )}
      </div>

      {/* 방문자가 꼽은 장점 — 수집된 경쟁사만, 읽지 못했으면 표시 없음 */}
      {competitor.place_synced_at && <VotedKeywordsBlock raw={competitor.review_voted_keywords} />}

      {/* ── AI 추천 문장 ── */}
      {competitor.ai_excerpt && (
        <div>
          <div className="flex items-center gap-1.5 mb-2">
            <Bot className="w-4 h-4 inline-block shrink-0" aria-hidden="true" />
            <span className="text-sm font-medium text-gray-600">AI가 이 가게를 소개한 문장</span>
          </div>
          <blockquote className="bg-blue-50 border-l-4 border-blue-400 rounded-r-xl px-4 py-3">
            <p className="text-sm text-blue-900 leading-relaxed italic">"{competitor.ai_excerpt}"</p>
            <p className="text-sm text-blue-600 mt-1.5">가게 이름을 직접 물어 받은 AI 응답 — 노출 여부 판정에는 쓰지 않습니다</p>
          </blockquote>
          <p className="text-sm text-gray-600 mt-1.5 leading-relaxed">
            AI가 경쟁사를 이렇게 소개하고 있습니다. 내 가게도 이런 키워드가 포함되도록 소개글을 작성하세요.
          </p>
        </div>
      )}

      {/* ── 블로그 언급 수 ── */}
      <div>
        <div className="flex items-center justify-between mb-2">
          <div className="flex items-center gap-1.5">
            <Newspaper className="w-4 h-4 inline-block shrink-0" aria-hidden="true" />
            <span className="text-sm font-medium text-gray-600">네이버 블로그 언급 수</span>
          </div>
          <span className="text-sm text-gray-600 bg-gray-100 px-2 py-0.5 rounded-full">자동 수집</span>
        </div>
        <p className="text-sm text-gray-600 mb-2 leading-relaxed">
          경쟁사 이름으로 네이버 블로그를 검색한 상위 100건 중 제목·요약에 이름이 나오고 같은 지역 글로 확인된 글 수입니다(같은 이름의 다른 지역 글은 제외, 본문에만 나오는 글은 빠져 실제보다 적게 잡힐 수 있음). 블로그 포스팅이 많을수록 AI 검색에서 더 자주 언급됩니다.
        </p>
        {competitor.blog_mention_count == null ? (
          <p className="text-sm text-gray-600 bg-gray-50 rounded-lg px-3 py-2 border border-dashed border-gray-200">
            새로고침 버튼을 누르면 자동으로 수집됩니다.
          </p>
        ) : myBlogMentions == null ? (
          <p className="text-sm text-gray-600 bg-gray-50 rounded-lg px-3 py-2 border border-dashed border-gray-200">
            내 가게 블로그 언급 수 측정에 실패했습니다. 잠시 후 다시 시도해주세요.
          </p>
        ) : (
          <BlogMentionBar
            myCount={myBlogMentions}
            compCount={competitor.blog_mention_count}
          />
        )}
      </div>

      {/* ── 웹사이트 보유 및 AI 검색 최적화 ── */}
      <div>
        <div className="text-sm font-medium text-gray-600 mb-2 flex items-center gap-1.5">
          <Globe className="w-4 h-4 inline-block shrink-0" aria-hidden="true" /> 웹사이트 보유 및 AI 검색 노출 상태
        </div>
        {competitor.website_url ? (
          <div className="space-y-2">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="inline-flex items-center gap-1 text-sm font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200 px-2.5 py-0.5 rounded-full">
                <CheckCircle className="w-3.5 h-3.5" /> 경쟁사 웹사이트 있음
              </span>
              <a
                href={competitor.website_url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 text-sm text-blue-600 hover:underline"
              >
                <ExternalLink className="w-3.5 h-3.5" /> 방문
              </a>
              {competitor.website_seo_score != null && (
                <span className={`text-sm font-semibold px-2 py-0.5 rounded-full border ${
                  competitor.website_seo_score >= 70
                    ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                    : competitor.website_seo_score >= 40
                    ? 'bg-amber-50 text-amber-700 border-amber-200'
                    : 'bg-red-50 text-red-700 border-red-200'
                }`}>
                  AI 노출 개선{' '}
                  {competitor.website_seo_score >= 70 ? '양호' :
                   competitor.website_seo_score >= 40 ? '보통' : '미흡'}
                </span>
              )}
            </div>
            {competitor.website_seo_result && (
              <div className="bg-gray-50 rounded-xl px-3 py-1">
                {(() => {
                  const LABELS: Record<string, string> = {
                    has_json_ld: "AI 검색 정보 태그 설정",
                    has_schema_local_business: "가게 정보 자동 인식 설정",
                    has_open_graph: "SNS 공유 미리보기 설정",
                    is_mobile_friendly: "모바일 화면 최적 상태",
                    has_favicon: "사이트 아이콘 등록",
                    is_https: "보안 연결 (HTTPS)",
                    has_og_tags: "SNS 공유 미리보기 설정",
                    has_viewport: "모바일 화면 최적 상태",
                    has_local_business_schema: "가게 정보 자동 인식 설정",
                  };
                  // 백엔드가 같은 항목을 여러 별칭 키로 함께 반환할 수 있어(has_og_tags/has_open_graph 등)
                  // 레이블 기준으로 중복 제거 — 하나라도 true면 true로 표시
                  const byLabel = new Map<string, boolean>();
                  Object.entries(competitor.website_seo_result)
                    .filter(([, v]) => typeof v === "boolean")
                    .forEach(([key, val]) => {
                      const label = LABELS[key];
                      if (!label) return;
                      byLabel.set(label, (byLabel.get(label) ?? false) || (val as boolean));
                    });
                  return [...byLabel.entries()].map(([label, hasComp]) => (
                    <SeoItem key={label} label={label} hasComp={hasComp} />
                  ));
                })()}
              </div>
            )}
          </div>
        ) : (
          <div className="flex items-center gap-2">
            <span className="inline-flex items-center gap-1 text-sm text-gray-600 bg-gray-100 border border-gray-200 px-2.5 py-0.5 rounded-full">
              <XCircle className="w-3.5 h-3.5" /> 경쟁사 웹사이트 없음
            </span>
            <span className="text-sm text-gray-600">— 내 가게에 웹사이트가 있다면 유리합니다</span>
          </div>
        )}
      </div>

      {/* ── 소개글 Q&A 목록 ── */}
      {competitor.place_has_faq && (
        <div>
          <div className="flex items-center gap-1.5 mb-2">
            <HelpCircle className="w-4 h-4 inline-block shrink-0" aria-hidden="true" />
            <span className="text-sm font-medium text-gray-600">경쟁사 소개글 Q&A</span>
            <span className="text-sm text-gray-600 bg-gray-100 px-2 py-0.5 rounded-full">내 소개글 Q&A 참고용</span>
          </div>
          {competitor.faq_questions?.[0] === '__deprecated__' ? (
            <p className="text-sm text-gray-600">
              네이버 Q&A 탭 폐기(2026-05-01)로 질문 수집이 더 이상 불가합니다. 위 '플레이스 현황'에서 소개글 포함 여부를 확인하세요.
            </p>
          ) : (!competitor.faq_questions || competitor.faq_questions.length === 0) ? (
            <button
              onClick={onFetchFaq}
              disabled={isFetchingFaq}
              className="flex items-center gap-1.5 text-sm text-blue-600 hover:text-blue-800 transition-colors disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isFetchingFaq ? 'animate-spin' : ''}`} />
              {isFetchingFaq ? 'Q&A 수집 중...' : '경쟁사 소개글 Q&A 불러오기'}
            </button>
          ) : (
            <div className="space-y-1.5">
              {competitor.faq_questions.map((q, i) => (
                <div key={i} className="flex items-start gap-2 py-1.5 border-b border-gray-100 last:border-0">
                  <span className="text-blue-600 font-bold text-sm shrink-0">Q.</span>
                  <p className="text-sm text-gray-700 leading-relaxed">{q}</p>
                </div>
              ))}
              <p className="text-sm text-gray-600 mt-2">위 질문들을 참고해 소개글 Q&A를 작성하면 AI 검색 노출에 유리합니다.</p>
            </div>
          )}
        </div>
      )}

      {/* ── 키워드 분석 (창업패키지+ 전용) ── */}
      <div>
        <div className="text-sm font-medium text-gray-600 mb-2 flex items-center gap-1.5">
          <KeyRound className="w-4 h-4 inline-block shrink-0" aria-hidden="true" /> 경쟁사 보유 키워드
        </div>
        {!canViewStartup ? (
          <LockedFeature
            requiredPlan="창업패키지"
            feature="경쟁사 키워드 분석"
          />
        ) : (competitor.comp_keywords?.length ?? 0) === 0
          && competitorOnlyKeywords.length === 0
          && pioneerKeywords.length === 0 ? (
          <p className="text-sm text-gray-600 bg-gray-50 rounded-lg px-3 py-2 border border-dashed border-gray-200">
            키워드 데이터 동기화가 필요합니다.
          </p>
        ) : (
          <div className="space-y-3">
            {/* covered 키워드 — 경쟁사 소개글/메뉴 원문에서 실제로 확인된 키워드 */}
            {(competitor.comp_keywords?.length ?? 0) > 0 && (
              <div>
                <p className="text-sm text-gray-600 mb-1.5">경쟁사 소개글·메뉴에서 확인된 키워드:</p>
                <div className="flex flex-wrap gap-1.5">
                  {competitor.comp_keywords!.map((kw) => (
                    <span
                      key={kw}
                      className="bg-blue-100 text-blue-700 text-sm px-2.5 py-0.5 rounded-full border border-blue-200 font-medium"
                    >
                      {kw}
                    </span>
                  ))}
                </div>
              </div>
            )}
            {/* 경쟁사가 가진, 내 가게엔 없는 키워드 — 내 가게 텍스트 기준으로 계산된 값(gap_analyzer) */}
            {competitorOnlyKeywords.length > 0 && (
              <div>
                <p className="text-sm font-semibold text-red-700 mb-1.5">경쟁사가 가진, 우리 가게에 없는 키워드:</p>
                <div className="flex flex-wrap gap-1.5">
                  {competitorOnlyKeywords.map((kw) => (
                    <span
                      key={kw}
                      className="bg-red-100 text-red-700 text-sm px-2.5 py-0.5 rounded-full border border-red-200 font-semibold"
                    >
                      {kw}
                    </span>
                  ))}
                </div>
              </div>
            )}
            {/* 아무도 선점하지 않은 키워드 — 경쟁사와 무관하게 업종 전체 기준으로 계산된 공통값 */}
            {pioneerKeywords.length > 0 && (
              <div>
                <p className="text-sm text-gray-600 mb-1.5">아무도 선점하지 않은 키워드 (선점 기회):</p>
                <div className="flex flex-wrap gap-1.5">
                  {pioneerKeywords.map((kw) => (
                    <span
                      key={kw}
                      className="bg-emerald-100 text-emerald-700 text-sm px-2.5 py-0.5 rounded-full border border-emerald-200 font-medium"
                    >
                      {kw}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {/* ── 경쟁사 약점 분석 ── */}
      <div>
        <div className="flex items-center justify-between mb-2">
          <div className="flex items-center gap-1.5">
            <Target className="w-4 h-4 inline-block shrink-0" aria-hidden="true" />
            <span className="text-sm font-medium text-gray-600">경쟁사 약점 — 내 가게 공략 포인트</span>
          </div>
          <span className="text-sm text-gray-600 bg-gray-100 px-2 py-0.5 rounded-full">블로그 분석</span>
        </div>
        {competitor.weakness_data == null ? (
          <button
            onClick={onFetchWeakness}
            disabled={isFetchingWeakness}
            className="flex items-center gap-1.5 text-sm text-blue-600 hover:text-blue-800 transition-colors disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isFetchingWeakness ? 'animate-spin' : ''}`} />
            {isFetchingWeakness ? '블로그 분석 중...' : '경쟁사 약점 분석하기'}
          </button>
        ) : competitor.weakness_data.fetch_failed ? (
          <div className="bg-amber-50 rounded-lg px-3 py-2.5 border border-dashed border-amber-200 space-y-2">
            <p className="text-sm text-amber-700">
              블로그 검색에 실패해 분석하지 못했습니다. 잠시 후 다시 시도해주세요.
            </p>
            <button
              onClick={onFetchWeakness}
              disabled={isFetchingWeakness}
              className="flex items-center gap-1.5 text-sm text-blue-600 hover:text-blue-800 transition-colors disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isFetchingWeakness ? 'animate-spin' : ''}`} />
              {isFetchingWeakness ? '재시도 중...' : '다시 분석하기'}
            </button>
          </div>
        ) : !competitor.weakness_data.has_weakness ? (
          <div className="bg-gray-50 rounded-lg px-3 py-2.5 border border-dashed border-gray-200">
            <p className="text-sm text-gray-600">
              {competitor.weakness_data.total_posts_analyzed > 0
                ? `최근 블로그 ${competitor.weakness_data.total_posts_analyzed}개 포스팅에서 뚜렷한 약점이 발견되지 않았습니다.`
                : '경쟁사의 블로그 포스팅이 검색되지 않아 분석할 대상이 없습니다.'}
            </p>
          </div>
        ) : (
          <div className="space-y-2">
            <p className="text-sm text-gray-600">블로그 {competitor.weakness_data.total_posts_analyzed}개 포스팅 분석 결과:</p>
            {competitor.weakness_data.weaknesses.map((w, i) => (
              <div key={i} className="bg-red-50 border border-red-100 rounded-xl p-3">
                <div className="flex items-center gap-2 mb-1">
                  <span className="text-sm font-semibold text-red-700 bg-red-100 px-2 py-0.5 rounded-full">
                    &quot;{w.keyword}&quot; {w.count}회 언급
                  </span>
                </div>
                <p className="text-sm text-gray-700 leading-relaxed">→ {w.opportunity}</p>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
