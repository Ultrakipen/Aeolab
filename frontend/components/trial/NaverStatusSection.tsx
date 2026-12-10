"use client";

import { CheckCircle2, XCircle, AlertTriangle, MapPin, Image as ImageIcon, Star, BookOpen, Lock, Lightbulb, HelpCircle } from "lucide-react";

export interface NaverCompetitor {
  rank: number;
  name: string;
  address?: string;
}

export interface KeywordRank {
  query: string;
  rank: number | null;
  exposed: boolean;
}

export interface KeywordBlogComparison {
  keyword: string;
  my_count: number;
  competitor_name: string;
  competitor_count: number;
}

export interface NaverStatusSectionProps {
  businessName: string;
  searchQuery?: string;
  region?: string;
  myRank?: number | null;
  isSmartPlace: boolean;
  naverCompetitors?: NaverCompetitor[];
  /** undefined = AEOlab이 직접 읽지도, 사장님이 답하지도 않음("없음"이 아니라 "확인 전") */
  hasIntro?: boolean;
  hasRecentPost?: boolean;
  /** true면 위 값은 AEOlab이 읽은 것이 아니라 사장님이 직접 답한 값 — "입력하신 값"으로 따로 표시 */
  introFromOwner?: boolean;
  postFromOwner?: boolean;
  hasFaq: boolean;
  photoCount?: number | null;
  visitorReviewCount?: number;
  avgRating?: number | null;
  briefingCategory: "active" | "likely" | "inactive";
  inBriefing: boolean | null;
  blogCount: number;
  topCompetitorName?: string | null;
  topCompetitorBlogCount?: number;
  keywordRanks?: KeywordRank[];
  keywordBlogComparison?: KeywordBlogComparison[];
  /**
   * 표시 구역 (2026-09-28 탭 구조 반영): compete = 경쟁 가게 목록(A) + 블로그 격차(D),
   * place = 스마트플레이스 체크리스트(B) + AI 브리핑(C), all = 전부(기본값, 기존 동작)
   */
  part?: "all" | "compete" | "place";
  /** true(비회원)면 '확인 전' 항목에 "가입하면 직접 읽어 확인해요(못 읽으면 확인 전)" 한 줄을 덧붙인다. 로그인 사용자에게는 보이지 않는다. */
  signupHint?: boolean;
}

function CheckRow({
  label,
  ok,
  okNote,
  failNote,
  unknownNote,
  value,
}: {
  label: string;
  /** undefined면 "확인 전" — 성공도 실패도 아닌 중립 표시 */
  ok: boolean | undefined;
  okNote?: string;
  failNote: string;
  unknownNote?: string;
  value?: string;
}) {
  if (ok === undefined) {
    return (
      <div className="flex items-start gap-3 py-2.5 border-b border-slate-100 last:border-0">
        <span className="shrink-0 mt-0.5">
          <HelpCircle className="w-5 h-5 text-slate-400" aria-hidden="true" />
        </span>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-sm font-semibold text-slate-800">{label}</span>
            <span className="text-sm font-semibold text-slate-600">확인 전</span>
          </div>
          <p className="text-sm text-slate-500 mt-0.5 leading-snug break-keep">
            {unknownNote ?? "AEOlab이 직접 읽지 못했어요. 스마트플레이스에서 직접 확인해 보세요."}
          </p>
        </div>
      </div>
    );
  }
  return (
    <div className="flex items-start gap-3 py-2.5 border-b border-slate-100 last:border-0">
      <span className="shrink-0 mt-0.5">
        {ok ? (
          <CheckCircle2 className="w-5 h-5 text-green-700" />
        ) : (
          <XCircle className="w-5 h-5 text-red-400" />
        )}
      </span>
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-sm font-semibold text-slate-800">{label}</span>
          {value && (
            <span className="text-sm text-slate-500">{value}</span>
          )}
        </div>
        {!ok && (
          <p className="text-sm text-slate-500 mt-0.5 leading-snug break-keep">{failNote}</p>
        )}
        {ok && okNote && (
          <p className="text-sm text-green-700 mt-0.5 leading-snug break-keep">{okNote}</p>
        )}
      </div>
    </div>
  );
}

export default function NaverStatusSection({
  businessName,
  searchQuery,
  region,
  myRank,
  isSmartPlace,
  naverCompetitors,
  hasIntro,
  hasRecentPost,
  introFromOwner = false,
  postFromOwner = false,
  hasFaq,
  photoCount,
  visitorReviewCount,
  avgRating,
  briefingCategory,
  inBriefing,
  blogCount,
  topCompetitorName,
  topCompetitorBlogCount,
  keywordRanks,
  keywordBlogComparison,
  part = "all",
  signupHint = false,
}: NaverStatusSectionProps) {
  const SIGNUP_NOTE = signupHint
    ? " 가입하면 직접 읽어 보고, 못 읽으면 '확인 전'으로 표시해요."
    : "";
  const showCompete = part !== "place";
  const showPlace = part !== "compete";
  // 지역명이 searchQuery 앞에 중복되면 제거 (form.region이 이미 상단에 표시됨)
  function stripRegion(query: string): string {
    if (!region) return query;
    if (query.startsWith(region)) return query.slice(region.length).trim();
    return query;
  }
  const topFive = (naverCompetitors ?? []).slice(0, 5);
  const myRankNum = myRank ?? null;
  const inTop5 = myRankNum !== null && myRankNum <= 5;
  const inTop20 = myRankNum !== null && myRankNum <= 20;

  // 블록 A: 순위 안내 문구
  function rankExplanation() {
    if (!isSmartPlace) {
      return "스마트플레이스에 등록하지 않으면 네이버 지역 검색에 나타나지 않습니다.";
    }
    if (!inTop20) {
      return "네이버 지역 검색 상위 5곳에서 찾지 못했습니다(그 아래 순위는 확인하지 않습니다) — 소개글·소식·리뷰를 보강하면 노출에 도움이 됩니다.";
    }
    if (!inTop5) {
      return "소개글·소식·리뷰가 부족하면 순위가 밀립니다.";
    }
    return null;
  }

  const explanation = rankExplanation();

  // 블로그 막대 너비 계산
  const compBlogCount = topCompetitorBlogCount ?? 0;
  const maxBlog = Math.max(blogCount, compBlogCount, 1);
  const myBarPct = Math.round((blogCount / maxBlog) * 100);
  const compBarPct = Math.round((compBlogCount / maxBlog) * 100);

  return (
    <div className="space-y-3 mb-4">

      {/* ── 블록 A: 네이버 검색 위치 ─────────────────────────── */}
      <div className={showCompete ? "" : "hidden"}>
      <div className="rounded-xl border border-slate-200 bg-white overflow-hidden shadow-sm">
        <div className="px-4 py-3 border-b border-slate-100 bg-slate-50">
          <p className="text-sm font-bold text-slate-500 tracking-wide uppercase">
            경쟁 가게 목록 (위 경쟁 순위 기준)
          </p>
          <p className="text-sm text-slate-500 mt-1">위 '경쟁 순위' 카드의 근거</p>
          {searchQuery && !(keywordRanks && keywordRanks.length > 1) && (
            <p className="text-sm text-slate-600 mt-0.5">
              &quot;{stripRegion(searchQuery)}&quot; 네이버 검색 결과
            </p>
          )}
        </div>

        {/* ── 키워드별 순위 요약 (2개 이상 키워드 조사 시) ── */}
        {keywordRanks && keywordRanks.length > 1 && (
          <div className="px-4 pt-3 pb-2 border-b border-slate-100">
            <p className="text-xs text-slate-500 font-semibold mb-2 uppercase tracking-wide">
              {keywordRanks.length}개 검색어 조사 결과
            </p>
            <div className="space-y-1.5">
              {keywordRanks.map((kr, i) => (
                <div
                  key={i}
                  className={`flex items-center justify-between rounded-lg px-3 py-2 ${
                    !kr.exposed
                      ? "bg-slate-50 border border-slate-200"
                      : kr.rank !== null && kr.rank <= 5
                      ? "bg-white border border-emerald-100"
                      : "bg-slate-50 border border-slate-100"
                  }`}
                >
                  <span className="text-sm text-slate-700 truncate mr-2">&ldquo;{stripRegion(kr.query)}&rdquo;</span>
                  {kr.exposed && kr.rank != null ? (
                    <span className={`text-sm font-bold shrink-0 ${
                      kr.rank <= 3
                        ? "text-emerald-700"
                        : kr.rank <= 10
                        ? "text-[#27355c]"
                        : "text-amber-700"
                    }`}>
                      {kr.rank}위
                    </span>
                  ) : (
                    <span className="text-sm font-semibold shrink-0 text-slate-600">미노출</span>
                  )}
                </div>
              ))}
            </div>
            {/* 특화 키워드 상위 + 광역 키워드 미노출 혼재 시 안내 */}
            {keywordRanks.some(kr => kr.exposed && kr.rank !== null && kr.rank <= 5) &&
             keywordRanks.some(kr => !kr.exposed) && (
              <p className="text-xs text-slate-500 mt-2 leading-snug break-keep">
                * 업종 전체 광역 키워드(예: 음식점·카페)는 경쟁이 매우 심해 미노출이 일반적입니다. 특화 키워드에서 상위권이라면 실질적으로 문제 없습니다.
              </p>
            )}
            {searchQuery && (
              <p className="text-xs text-slate-500 mt-2">
                ↓ &ldquo;{searchQuery}&rdquo; 검색 상위 결과
              </p>
            )}
          </div>
        )}

        <div className="px-4 pt-3 pb-2">
          {topFive.length > 0 ? (
            <ol className="space-y-1.5">
              {topFive.map((comp) => {
                const isMe = comp.rank === myRankNum ||
                  comp.name === businessName ||
                  (myRankNum !== null && comp.rank === myRankNum);
                return (
                  <li
                    key={comp.rank}
                    className={`flex items-center gap-3 rounded-lg px-3 py-2 ${
                      isMe
                        ? "bg-white border border-slate-200"
                        : "bg-slate-50"
                    }`}
                  >
                    <span
                      className={`shrink-0 w-6 h-6 rounded-full flex items-center justify-center text-sm font-black ${
                        isMe
                          ? "bg-[#27355c] text-white"
                          : "bg-slate-200 text-slate-600"
                      }`}
                    >
                      {comp.rank}
                    </span>
                    <div className="flex-1 min-w-0">
                      <p className={`text-sm font-semibold truncate ${isMe ? "text-[#27355c]" : "text-slate-700"}`}>
                        {comp.name}
                        {isMe && (
                          <span className="ml-2 text-xs font-bold text-[#27355c] bg-slate-100 px-1.5 py-0.5 rounded-full">
                            내 가게
                          </span>
                        )}
                      </p>
                      {comp.address && (
                        <p className="text-sm text-slate-500 truncate mt-0.5">{comp.address}</p>
                      )}
                    </div>
                  </li>
                );
              })}
              {/* 내 가게가 5위 밖이지만 20위 내인 경우 */}
              {myRankNum !== null && myRankNum > 5 && myRankNum <= 20 && (
                <li className="flex items-center gap-3 rounded-lg px-3 py-2 bg-white border border-amber-200">
                  <span className="shrink-0 w-6 h-6 rounded-full flex items-center justify-center text-sm font-black bg-amber-700 text-white">
                    {myRankNum}
                  </span>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-semibold text-amber-800">
                      {businessName}
                      <span className="ml-2 text-xs font-bold text-amber-700 bg-slate-100 px-1.5 py-0.5 rounded-full">
                        내 가게 ({myRankNum}위)
                      </span>
                    </p>
                  </div>
                </li>
              )}
              {/* 20위 밖 */}
              {!inTop20 && isSmartPlace && (
                <li className="flex items-center gap-3 rounded-lg px-3 py-2 bg-slate-50 border border-slate-200">
                  <span className="shrink-0 w-6 h-6 rounded-full flex items-center justify-center text-sm font-black bg-slate-600 text-white">
                    ?
                  </span>
                  <p className="text-sm font-semibold text-slate-700 break-keep">
                    {businessName} — 지역 검색 상위 5곳에는 없어요 (이 측정은 5곳까지만 볼 수 있어, 그 밖의 순위는 알 수 없어요)
                  </p>
                </li>
              )}
            </ol>
          ) : !isSmartPlace ? (
            <div className="flex items-center gap-3 rounded-lg px-3 py-3 bg-white border border-red-200">
              <XCircle className="w-5 h-5 text-red-700 shrink-0" />
              <p className="text-sm font-semibold text-red-700">
                {businessName} — 검색 결과에 없음 (스마트플레이스 미등록)
              </p>
            </div>
          ) : (
            <div className="flex items-center gap-3 rounded-lg px-3 py-3 bg-slate-50 border border-slate-200">
              <HelpCircle className="w-5 h-5 text-slate-500 shrink-0" aria-hidden="true" />
              <p className="text-sm font-semibold text-slate-700 break-keep">
                지역 검색 상위 5곳에서는 확인되지 않았어요 (5곳까지만 볼 수 있어요)
              </p>
            </div>
          )}

          {explanation && (
            <div className="mt-3 flex items-start gap-2 bg-slate-50 rounded-lg px-3 py-2.5 border border-slate-200">
              <MapPin className="w-4 h-4 text-slate-400 shrink-0 mt-0.5" />
              <p className="text-sm text-slate-600 leading-snug break-keep">{explanation}</p>
            </div>
          )}
        </div>
      </div>

      </div>

      {/* ── 블록 B: 스마트플레이스 현황 체크리스트 ──────────── */}
      <div className={showPlace ? "space-y-3" : "hidden"}>
      <div className="rounded-xl border border-slate-200 bg-white overflow-hidden shadow-sm">
        <div className="px-4 py-3 border-b border-slate-100 bg-slate-50">
          <p className="text-sm font-bold text-slate-500 tracking-wide uppercase">
            스마트플레이스 페이지 완성도
          </p>
        </div>
        <div className="px-4 py-1 divide-y divide-slate-100">
          <CheckRow
            label="스마트플레이스 등록"
            ok={isSmartPlace}
            okNote="네이버 지역 검색에 표시됩니다"
            failNote="등록하면 지역 검색에 표시됩니다 — naver.me/smartplace에서 무료 등록"
          />
          <CheckRow
            label="소개글"
            ok={hasIntro}
            value={introFromOwner ? "입력하신 값" : undefined}
            okNote="AI가 참고할 내용이 있습니다"
            failNote="AI 브리핑이 참고할 내용이 없습니다 — 가게 특징·키워드를 200자 이상 작성하세요"
            unknownNote={"AEOlab이 소개글을 직접 읽지 못했어요. 스마트플레이스에서 가게 특징·키워드가 200자 이상 들어 있는지 확인해 보세요." + SIGNUP_NOTE}
          />
          <CheckRow
            label="최근 소식"
            ok={hasRecentPost}
            value={postFromOwner ? "입력하신 값" : undefined}
            okNote="신선도에 도움이 될 수 있습니다"
            failNote="소식이 없으면 신선도 평가에 불리할 수 있습니다 — 월 1회 이상 소식을 게시하세요"
            unknownNote={"AEOlab이 최근 소식을 직접 읽지 못했어요. 스마트플레이스에서 최근 7일 안에 올린 소식이 있는지 확인해 보세요." + SIGNUP_NOTE}
          />
          {isSmartPlace && photoCount != null && (
            <CheckRow
              label="사진"
              ok={photoCount >= 30}
              value={`${photoCount}장`}
              okNote="충분한 사진이 등록되어 있습니다"
              failNote={`30장 이상 권장, 현재 ${photoCount}장 — 음식·매장 사진을 추가로 올리세요`}
            />
          )}
          {isSmartPlace && ((visitorReviewCount != null && visitorReviewCount > 0) || (avgRating != null && avgRating > 0)) && (
            <div className="flex items-center gap-3 py-2.5">
              <Star className="w-5 h-5 text-yellow-400 shrink-0" />
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="text-sm font-semibold text-slate-800">방문자 리뷰</span>
                  {visitorReviewCount != null && visitorReviewCount > 0 && (
                    <span className="text-sm text-slate-500">{visitorReviewCount.toLocaleString()}건</span>
                  )}
                  {avgRating != null && avgRating > 0 && (
                    <span className="text-sm text-slate-500">★ {avgRating.toFixed(1)}</span>
                  )}
                </div>
                {visitorReviewCount != null && visitorReviewCount > 0 && visitorReviewCount < 30 && (
                  <p className="text-sm text-slate-500 mt-0.5 leading-snug break-keep">
                    리뷰가 30건 미만입니다 — 방문 후 리뷰 요청 문자를 활용해 빠르게 늘리세요
                  </p>
                )}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* ── 블록 C: AI 브리핑 (ACTIVE/LIKELY만) ─────────────── */}
      {briefingCategory !== "inactive" && (
        <div className="rounded-xl border border-slate-200 bg-white overflow-hidden shadow-sm">
          <div className="px-4 py-3 border-b border-slate-100 bg-slate-50">
            <p className="text-sm font-bold text-slate-500 tracking-wide uppercase">
              네이버 AI 브리핑
            </p>
          </div>
          <div className="px-4 py-3">
            {briefingCategory === "active" && inBriefing === null && (
              <div className="flex items-start gap-3 bg-white rounded-lg px-3 py-3 border border-slate-200">
                <Lock className="w-5 h-5 inline-block shrink-0" aria-hidden="true" />
                <div>
                  <p className="text-sm font-semibold text-[#27355c]">무료 체험에서는 AI 브리핑 실측 미포함</p>
                  <p className="text-sm text-[#27355c] mt-0.5 leading-snug break-keep">
                    가입 후 1회 체험과 구독에서 네이버 AI 브리핑 실측 결과(노출 여부·소개 문장)를 확인하세요
                  </p>
                </div>
              </div>
            )}
            {briefingCategory === "active" && inBriefing === true && (
              <div className="flex items-start gap-3 bg-white rounded-lg px-3 py-3 border border-green-200">
                <CheckCircle2 className="w-5 h-5 text-green-700 shrink-0 mt-0.5" />
                <div>
                  <p className="text-sm font-semibold text-green-800">AI 브리핑에 노출 중입니다</p>
                  <p className="text-sm text-green-700 mt-0.5 leading-snug break-keep">
                    소개글·소식·리뷰를 꾸준히 유지하면 노출이 지속됩니다
                  </p>
                </div>
              </div>
            )}
            {briefingCategory === "active" && inBriefing === false && (
              <div className="space-y-2">
                <div className="flex items-start gap-3 bg-white rounded-lg px-3 py-3 border border-red-200">
                  <XCircle className="w-5 h-5 text-red-400 shrink-0 mt-0.5" />
                  <p className="text-sm font-semibold text-red-700">현재 AI 브리핑에 나오지 않습니다</p>
                </div>
                <div className="bg-white rounded-lg px-3 py-2.5 border border-amber-200">
                  <p className="text-sm font-semibold text-amber-800 mb-1">가장 빠른 개선 방법</p>
                  {hasIntro === false ? (
                    <p className="text-sm text-amber-700 leading-snug break-keep">
                      소개글을 작성하세요 — AI가 참고할 내용이 필요합니다.
                      가게 특징·메뉴·키워드를 200자 이상 작성하면 2~4주 내 변화가 나타납니다.
                    </p>
                  ) : blogCount < 10 ? (
                    <p className="text-sm text-amber-700 leading-snug break-keep">
                      블로그 언급을 늘리세요 — 리뷰 요청·이벤트로 블로그 포스팅을 유도하면
                      AI 브리핑 소개 가능성이 높아집니다.
                    </p>
                  ) : (
                    <p className="text-sm text-amber-700 leading-snug break-keep">
                      소식을 꾸준히 업데이트하세요 — 월 1~2회 이상 게시하면
                      신선도 점수가 올라 AI 브리핑 노출 가능성이 높아집니다.
                    </p>
                  )}
                </div>
              </div>
            )}
            {briefingCategory === "likely" && inBriefing === true && (
              <div className="flex items-start gap-3 bg-white rounded-lg px-3 py-3 border border-green-200">
                <CheckCircle2 className="w-5 h-5 text-green-700 shrink-0 mt-0.5" />
                <div>
                  <p className="text-sm font-semibold text-green-800">정보형 AI 브리핑에 노출 중입니다</p>
                  <p className="text-sm text-green-700 mt-0.5 leading-snug break-keep">
                    블로그·콘텐츠 기반 노출입니다. 소개글·소식·리뷰를 꾸준히 유지하면 노출이 지속됩니다
                  </p>
                </div>
              </div>
            )}
            {briefingCategory === "likely" && inBriefing !== true && (
              <div className="space-y-2">
                <div className="flex items-start gap-3 bg-white rounded-lg px-3 py-3 border border-slate-200">
                  <AlertTriangle className="w-5 h-5 text-blue-400 shrink-0 mt-0.5" />
                  <p className="text-sm font-semibold text-[#27355c]">
                    이 업종은 AI 브리핑 확대 준비 중 (2026년 확대 예정)
                  </p>
                </div>
                <div className="bg-slate-50 rounded-lg px-3 py-2.5 border border-slate-200">
                  <p className="text-sm text-slate-600 leading-snug break-keep">
                    지금 소개글·소식을 완성해두면 업종 확대 시 즉시 노출에 유리합니다.
                  </p>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      </div>

      {/* ── 블록 D: 경쟁사 블로그 격차 ──────────────────────── */}
      <div className={showCompete ? "" : "hidden"}>
      {topCompetitorName && (
        <div className="rounded-xl border border-slate-200 bg-white overflow-hidden shadow-sm">
          <div className="px-4 py-3 border-b border-slate-100 bg-slate-50">
            <p className="text-sm font-bold text-slate-500 tracking-wide uppercase">
              블로그 언급 격차
            </p>
            <p className="text-sm text-slate-600 mt-0.5">
              네이버 블로그 검색 상위 100건 중 <strong className="text-slate-700">제목·요약에 가게 이름이 실제로 나온 글</strong> 수입니다. 같은 이름의 다른 지역 글은 뺐고, 본문에만 이름이 나오는 글은 빠져 실제보다 적게 잡힐 수 있습니다. 내 가게와 경쟁 가게에 같은 방식을 적용했습니다.
              <span className="block text-xs text-slate-500 mt-1">
                ※ 스마트플레이스 &#39;블로그 리뷰&#39; 탭(방문자가 직접 등록한 리뷰)과 측정 방식이 달라 숫자가 다를 수 있습니다.
              </span>
              {blogCount > 1000 && (
                <span className="block text-xs text-slate-500 mt-0.5">
                  ※ 가게명이 일반적인 단어일 경우 실제 언급 수보다 높게 집계될 수 있습니다.
                </span>
              )}
            </p>
          </div>
          <div className="px-4 py-3 space-y-3">
            {/* 내 가게 */}
            <div>
              <div className="flex items-center justify-between mb-1">
                <span className="text-sm font-semibold text-[#27355c] truncate max-w-[60%]">
                  내 가게
                </span>
                <span className="text-sm font-bold text-slate-700">{blogCount.toLocaleString()}건</span>
              </div>
              <div className="w-full bg-slate-100 rounded-full h-2.5">
                <div
                  className="h-2.5 rounded-full bg-blue-500 transition-all duration-700"
                  style={{ width: `${myBarPct}%` }}
                />
              </div>
            </div>
            {/* 경쟁사 */}
            <div>
              <div className="flex items-center justify-between mb-1">
                <span className="text-sm font-semibold text-slate-600 truncate max-w-[60%]">
                  경쟁 가게 중 가장 많은 곳 ({topCompetitorName})
                </span>
                <span className="text-sm font-bold text-slate-700">
                  {compBlogCount.toLocaleString()}건
                </span>
              </div>
              <div className="w-full bg-slate-100 rounded-full h-2.5">
                <div
                  className="h-2.5 rounded-full bg-slate-400 transition-all duration-700"
                  style={{ width: `${compBarPct}%` }}
                />
              </div>
            </div>
            {compBlogCount > blogCount && (
              <div className="space-y-2">
                <div className="flex items-start gap-2 bg-white rounded-lg px-3 py-2.5 border border-amber-200">
                  <BookOpen className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
                  <div>
                    <p className="text-sm text-amber-700 leading-snug break-keep">
                      집계된 글 수는 이 경쟁 가게보다 {(compBlogCount - blogCount).toLocaleString()}건 적어요 (블로그 검색 상위 100건의 제목·요약 기준이라, 유명한 가게일수록 실제보다 적게 잡힐 수 있어요)
                    </p>
                    <p className="text-sm text-amber-700 leading-snug break-keep mt-0.5">
                      → 방문 손님께 블로그 후기 요청 + 이벤트 진행으로 포스팅을 늘리면 AI 노출 가능성이 높아집니다
                    </p>
                  </div>
                </div>
                <div className="flex items-start gap-2 bg-white rounded-lg px-3 py-2.5 border border-slate-200">
                  <Lightbulb className="w-4 h-4 inline-block shrink-0 mt-0.5" aria-hidden="true" />
                  <p className="text-sm text-[#27355c] leading-snug break-keep">
                    <strong>블로그보다 빠른 방법:</strong> 소개글에 경쟁사 키워드를 추가하면
                    블로그 수 격차와 별개로 네이버 순위에 도움이 될 수 있습니다.
                    (블로그는 수개월, 소개글 키워드는 2~4주 정도 걸릴 수 있어요 — 기간은 약속할 수 없습니다)
                  </p>
                </div>
              </div>
            )}
            {/* 키워드별 블로그 격차 */}
            {keywordBlogComparison && keywordBlogComparison.length > 0 && (
              <div className="pt-1">
                <p className="text-xs text-slate-500 font-semibold mb-0.5 uppercase tracking-wide">
                  키워드별 블로그 비교
                </p>
                <p className="text-xs text-slate-500 mb-2 break-keep">
                  각 키워드 검색 시 블로그 포스팅이 가장 많은 경쟁 가게와 비교 — 키워드마다 상위 가게가 다를 수 있습니다
                </p>
                <div className="space-y-2">
                  {keywordBlogComparison.map((kbc, i) => {
                    const gap = kbc.competitor_count - kbc.my_count;
                    // 키워드 레이블: 행정구역 패턴 모두 제거 → 핵심 키워드만
                    const cleanKeyword = kbc.keyword
                      .replace(/\S+시\s+\S+구\s+\S+동\s*/g, "")  // 창원시 성산구 상남동
                      .replace(/^\S+구\s+\S+동\s+/g, "")           // 성산구 상남동
                      .replace(/^\S+동\s+/g, "")                    // 상남동
                      .trim();
                    // 경쟁사 이름: "마중 천일식육식당 2번째이야기" → "마중 천일식육식당"
                    const cleanName = kbc.competitor_name
                      .replace(/\s*\d+번째이야기\s*$/i, "")
                      .replace(/\s*(맛집탐방|방문후기|탐방기|이야기)\s*$/i, "")
                      .trim();
                    return (
                      <div key={i} className="bg-slate-50 rounded-lg px-3 py-2.5 border border-slate-100">
                        <p className="text-xs text-slate-500 mb-1.5">&ldquo;{cleanKeyword || kbc.keyword}&rdquo; 검색 시</p>
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="text-sm font-bold text-[#27355c]">내 가게 {kbc.my_count.toLocaleString()}건</span>
                          <span className="text-slate-300">vs</span>
                          <span className="text-sm font-semibold text-slate-600">
                            {cleanName || kbc.competitor_name} {kbc.competitor_count.toLocaleString()}건
                          </span>
                          {gap > 0 && (
                            <span className="text-xs font-bold text-amber-700 bg-white px-1.5 py-0.5 rounded-full border border-amber-200">
                              {gap.toLocaleString()}건 격차
                            </span>
                          )}
                          {gap <= 0 && (
                            <span className="text-xs font-bold text-emerald-700 bg-white px-1.5 py-0.5 rounded-full border border-emerald-200">
                              경쟁사 이상
                            </span>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
            <p className="text-xs text-slate-500 leading-relaxed break-keep">
              · 가게명이 일반 명사와 유사한 경우 관련 없는 포스팅이 일부 포함될 수 있습니다
            </p>
          </div>
        </div>
      )}
      </div>

    </div>
  );
}
