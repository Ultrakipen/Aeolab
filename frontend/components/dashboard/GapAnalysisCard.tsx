"use client";

import { useState } from "react";
import type { GapAnalysis } from "@/types/gap";
import { TrendingUp, AlertTriangle, Info, ChevronDown, ChevronUp, Zap, ArrowRight } from "lucide-react";

interface Props {
  gap: GapAnalysis;
}

const DIMENSION_LABELS: Record<string, string> = {
  exposure_freq:              "AI 검색 노출 빈도",
  review_quality:             "리뷰 수·평점",
  schema_score:               "AI 인식 관리",
  online_mentions:            "온라인 언급 빈도",
  info_completeness:          "정보 완성도",
  content_freshness:          "최신성",
  naver_exposure_confirmed:   "네이버 AI 브리핑 노출",
  smart_place_completeness:   "스마트플레이스 완성도",
  schema_seo:                 "웹사이트 AI 인식 설정",
  keyword_gap_score:          "키워드 격차",
  keyword_search_rank:        "네이버 키워드 검색 노출",
  multi_ai_exposure:          "AI 서비스 노출",
  online_mentions_t2:         "온라인 언급 빈도",
  google_presence:            "구글 검색 노출",
  ai_briefing_score:          "AI 브리핑 노출",
  local_map_score:            "지도·플레이스 노출",
  blog_crank:                 "블로그 활동",
};

/** 점수 근거 설명 패널 */
function ScoreBasisPanel() {
  return (
    <div className="mt-1 mb-3 bg-gray-50 border border-gray-200 rounded-xl p-4 text-sm text-gray-600 space-y-2">
      <p className="font-semibold text-gray-700 mb-1">AI 노출 점수 산출 근거 (100점 만점)</p>
      <div className="space-y-1.5">
        <div className="flex items-start gap-2">
          <span className="shrink-0 font-medium text-gray-600 w-5">①</span>
          <span><strong className="text-gray-700">네이버 AI 브리핑 노출</strong> — 스마트플레이스 완성도, 소개글·사진 완성도, 리뷰 품질 반영</span>
        </div>
        <div className="flex items-start gap-2">
          <span className="shrink-0 font-medium text-gray-600 w-5">②</span>
          <span><strong className="text-gray-700">리뷰 수·평점</strong> — 리뷰 개수, 별점 평균, 키워드 다양성 반영</span>
        </div>
        <div className="flex items-start gap-2">
          <span className="shrink-0 font-medium text-gray-600 w-5">③</span>
          <span><strong className="text-gray-700">온라인 정보 완성도</strong> — 전화번호·영업시간·주소·사진 등록 여부</span>
        </div>
        <div className="flex items-start gap-2">
          <span className="shrink-0 font-medium text-gray-600 w-5">④</span>
          <span><strong className="text-gray-700">키워드 커버리지</strong> — 업종 핵심 키워드가 리뷰·소개글에 얼마나 포함됐는지</span>
        </div>
        <div className="flex items-start gap-2">
          <span className="shrink-0 font-medium text-gray-600 w-5">⑤</span>
          <span><strong className="text-gray-700">글로벌 AI 노출</strong> — ChatGPT·구글 AI·Gemini에서 가게가 검색되는지</span>
        </div>
        <div className="flex items-start gap-2">
          <span className="shrink-0 font-medium text-gray-600 w-5">⑥</span>
          <span><strong className="text-gray-700">콘텐츠 최신성</strong> — 최근 리뷰·소식·블로그 발행 여부</span>
        </div>
      </div>
      <div className="mt-2 pt-2 border-t border-gray-200 flex flex-wrap gap-3 text-sm">
        <span className="text-red-700 font-medium">시작 단계</span>
        <span className="text-orange-700 font-medium">개선 구간</span>
        <span className="text-blue-600 font-medium">중위권</span>
        <span className="text-emerald-700 font-medium">상위권</span>
      </div>
    </div>
  );
}

export function GapAnalysisCard({ gap }: Props) {
  const [showBasis, setShowBasis] = useState(false);
  const dimensions = gap.dimensions ?? [];

  const top3WithGap = dimensions
    .filter((d) => d.gap_to_top > 0)
    .sort((a, b) => a.priority - b.priority)   // priority 1 = 개선 효과가 가장 큰 항목(백엔드 models/gap.py) — 내림차순이면 효과가 가장 작은 항목이 먼저 나온다
    .slice(0, 3);

  const opportunities = dimensions
    .filter((d) => d.gap_to_top === 0 && (d.my_score ?? 0) === 0)
    .slice(0, 2);

  const collected = gap.top_competitor_collected;
  const estimated = gap.is_competitor_estimated === true;

  return (
    <div className="bg-white rounded-xl p-4 md:p-6 shadow-sm">
      {/* 헤더 */}
      <div className="flex items-center gap-2 mb-1">
        <TrendingUp className="w-4 h-4 text-orange-700 shrink-0" />
        <div className="text-base font-bold text-gray-800">{estimated ? "보강이 필요할 수 있는 항목 (추정)" : "경쟁 가게와 차이가 큰 항목"}</div>
      </div>
      <p className="text-sm text-gray-600 mb-2 leading-relaxed">
        {estimated
          ? "실제 경쟁 가게의 측정값이 아니라 고정 기준과의 차이로 계산한 추정입니다. 경쟁 가게를 등록하고 측정하면 실제 비교로 바뀝니다."
          : "경쟁 가게와 항목별로 비교해 내 가게가 부족한 항목을 우선순위 순으로 보여줍니다."}
        {!estimated && gap.vs_top?.top_competitor_name && (
          <span className="ml-1 text-gray-600">
            (비교 대상: <strong>{gap.vs_top.top_competitor_name}</strong>)
          </span>
        )}
      </p>
      {collected === false && (
        <p className="text-sm text-amber-700 mb-2 leading-relaxed">
          비교 대상 가게의 스마트플레이스·리뷰 정보는 아직 수집되지 않아 AI 노출 항목만 비교했습니다. 수집이 끝나면 다른 항목도 비교됩니다.
        </p>
      )}

      {/* 점수 근거 토글 */}
      <button
        onClick={() => setShowBasis((v) => !v)}
        className="flex items-center gap-1 text-sm text-blue-600 hover:text-blue-700 mb-3 transition-colors"
      >
        <Info className="w-3.5 h-3.5" />
        점수가 어떻게 계산되나요?
        {showBasis ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
      </button>
      {showBasis && <ScoreBasisPanel />}

      {dimensions.length === 0 ? (
        <p className="text-sm text-gray-600">경쟁사를 먼저 등록하면 격차 분석이 가능합니다.</p>
      ) : (
        <>
          {top3WithGap.length > 0 ? (
            <div className="space-y-3">
              {top3WithGap.map((d) => {
                const potentialWidth =
                  d.improvement_potential === "high"
                    ? 85
                    : d.improvement_potential === "medium"
                    ? 55
                    : 25;
                return (
                  <div key={d.dimension_key} className="flex items-start gap-3">
                    <AlertTriangle className="w-4 h-4 text-orange-400 mt-0.5 shrink-0" />
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center justify-between gap-2 flex-wrap">
                        <span className="text-sm font-medium text-gray-700">
                          {DIMENSION_LABELS[d.dimension_key] ?? d.dimension_key}
                        </span>
                        <span className="text-sm text-red-700 font-semibold shrink-0">
                          {estimated
                            ? (d.improvement_potential === "high" ? "보강 우선순위 높음" : d.improvement_potential === "medium" ? "보강 우선순위 중간" : "보강 우선순위 낮음")
                            : (d.improvement_potential === "high" ? "큰 격차" : d.improvement_potential === "medium" ? "중간 격차" : "작은 격차")}
                        </span>
                      </div>
                      <p className="text-sm text-gray-600 mt-0.5">{d.gap_reason}</p>
                      <div className="mt-1.5 h-1.5 bg-gray-100 rounded-full overflow-hidden">
                        <div
                          className="h-full bg-orange-400 rounded-full"
                          style={{ width: `${potentialWidth}%` }}
                        />
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="bg-gray-50 rounded-xl p-4 text-sm text-gray-700 leading-relaxed">
              {collected === true
                ? "이번 비교에서는 경쟁 가게보다 뚜렷하게 부족한 항목이 확인되지 않았습니다. 측정 시점에 따라 달라질 수 있어 추이를 계속 확인하세요."
                : "항목별 비교에 쓸 경쟁 가게 정보가 아직 충분하지 않습니다. 경쟁사 페이지 상단의 “AI 측정 시작”을 누르거나 다음 자동 측정(새벽 2시) 뒤에 다시 확인하세요."}
            </div>
          )}

          {/* 선점 기회 */}
          {opportunities.length > 0 && collected === true && (
            <div className="mt-3 pt-3 border-t border-gray-100">
              <div className="text-sm font-semibold text-emerald-700 mb-2">
                <Zap className="w-4 h-4 inline-block shrink-0" aria-hidden="true" /> 선점 기회 — 경쟁사도 아직 없는 항목
              </div>
              <div className="space-y-3">
                {opportunities.map((d) => (
                  <div key={d.dimension_key} className="flex items-start gap-2">
                    <ArrowRight className="w-4 h-4 text-emerald-700 shrink-0 mt-0.5" aria-hidden="true" />
                    <div>
                      <span className="text-sm font-semibold text-gray-700">
                        {DIMENSION_LABELS[d.dimension_key] ?? d.dimension_key}
                      </span>
                      {d.gap_reason && (
                        <p className="text-sm text-gray-600 mt-1 leading-relaxed">{d.gap_reason}</p>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

        </>
      )}
    </div>
  );
}
