"use client";

import { AlertTriangle, Search } from "lucide-react";

interface Props {
  geminiCount: number             // latestScan.gemini_result?.exposure_freq
  geminiSampleSize?: number       // 100 (full) 또는 50 (Basic 자동) 또는 10 (Quick) — 미지정 시 100 가정
  chatgptCount?: number           // latestScan.chatgpt_result?.exposure_freq
  chatgptSampleSize?: number      // 100 (full) / 50 (Basic 자동 A안) / 10 (Quick) / 미지정(legacy boolean)
  competitorCount: number    // 등록된 경쟁사 수
  topCompetitorGap?: number  // 1위 경쟁사와의 점수 차 (없으면 undefined)
  naverBriefing: boolean     // 네이버 AI 브리핑 노출 여부
  topMissingKeywords?: string[] // 없는 키워드 목록
  chatgptTopQuery?: string   // ChatGPT에서 실제로 언급된 대표 쿼리
  briefingEligibility?: "active" | "likely" | "inactive"
  // undefined: Full 스캔 아님(미측정), null: 측정 오류, true/false: 실측
  googleAIOverview?: boolean | null
}

export default function ChatGPTDiffCard({
  geminiCount,
  geminiSampleSize,
  chatgptCount,
  chatgptSampleSize,
  competitorCount,
  topCompetitorGap,
  naverBriefing,
  topMissingKeywords = [],
  chatgptTopQuery,
  briefingEligibility,
  googleAIOverview,
}: Props) {
  const isNaverInactive = briefingEligibility === "inactive"
  const gN = geminiSampleSize && geminiSampleSize > 0 ? geminiSampleSize : 100;
  const cN = chatgptSampleSize && chatgptSampleSize > 0 ? chatgptSampleSize : 0;
  const chatgptHasSamples = cN >= 10 && chatgptCount !== undefined;
  const isQuickScan = gN <= 15;
  const items = [
    {
      label: isQuickScan
        ? `Gemini AI 빠른 진단 (${gN}회)`
        : `Gemini AI에 ${gN}회 자동으로 물어본 결과`,
      value: `${gN}회 중 ${geminiCount}회 언급`,
      detail: isQuickScan
        ? `수동 측정 빠른 진단 결과 (${gN}회). 자동 측정 시 최대 100회 정밀 측정됩니다`
        : `AEOlab이 Gemini에 ${gN}회 자동으로 물어봐서 측정한 수치입니다`,
      highlight: geminiCount > 0,
    },
    ...(chatgptHasSamples ? [{
      label: cN <= 15
        ? `ChatGPT 빠른 진단 (${cN}회)`
        : `ChatGPT에 ${cN}회 자동으로 물어본 결과`,
      value: `${cN}회 중 ${chatgptCount}회 언급`,
      detail: cN <= 15
        ? `수동 측정 빠른 진단 결과 (${cN}회). 자동 측정 시 최대 100회 정밀 측정됩니다`
        : `OpenAI GPT-4.1-mini를 ${cN}회 호출해 ChatGPT가 내 가게를 얼마나 자주 추천하는지 직접 측정했습니다`,
      highlight: (chatgptCount ?? 0) > 0,
    }] : [{
      label: "ChatGPT 자동 측정",
      value: "자동 측정 시 최대 100회 확인",
      detail: "자동 측정(Basic 이상)에서 ChatGPT GPT-4.1-mini 최대 100회 측정으로 정확도가 높아집니다. 빠른 진단은 5회 표본입니다",
      highlight: false,
      inactive: true,
    }]),
    {
      label: "네이버 AI 브리핑 실시간 확인",
      value: isNaverInactive
        ? "플레이스형 해당 없음"
        : naverBriefing ? "현재 노출 중" : "현재 미노출",
      detail: isNaverInactive
        ? "이 업종은 '플레이스형' 네이버 AI 브리핑 노출 대상이 아닙니다. 블로그·콘텐츠로 '정보형 AI 브리핑'과 글로벌 AI 서비스도 함께 개선하세요."
        : "실제 네이버 검색 결과를 직접 파싱합니다. ChatGPT는 네이버 결과를 볼 수 없습니다",
      highlight: !isNaverInactive && naverBriefing,
      inactive: isNaverInactive,
    },
    {
      label: "네이버 AI탭 노출 확인",
      value: "전체 공개 확인 후 자동 측정",
      detail: "네이버 AI탭 전체 사용자 공개 확인 후 실시간 자동 측정이 시작됩니다. ChatGPT는 네이버 AI탭 결과를 알 수 없습니다",
      highlight: false,
      inactive: true,
    },
    ...(googleAIOverview !== undefined ? [{
      label: "Google 검색 노출",
      value: googleAIOverview === null
        ? "측정 오류"
        : googleAIOverview
        ? "현재 노출 중"
        : "현재 미노출",
      detail: googleAIOverview === null
        ? "Google 검색 노출 측정 중 오류가 발생했습니다. 다음 측정에서 다시 확인됩니다"
        : "Google 검색 결과에 내 가게가 나오는지 확인합니다. 검색 상단 AI 요약 영역은 현재 자동 연결로는 확인하지 못합니다. ChatGPT는 Google 검색 결과를 실시간으로 알 수 없습니다",
      highlight: googleAIOverview === true,
      inactive: googleAIOverview === null,
    }] : []),
    {
      label: "경쟁사 비교 분석",
      value: competitorCount > 0
        ? topCompetitorGap !== undefined
          ? topCompetitorGap === 0
            ? "경쟁사 중 1위!"
            : topCompetitorGap <= 10
              ? `1위까지 ${topCompetitorGap}점 — 따라잡기 가능한 거리`
              : `1위보다 ${topCompetitorGap}점 차이 — 집중 개선 필요`
          : `경쟁사 ${competitorCount}곳 비교 중`
        : "경쟁사를 등록하면 비교 시작",
      detail: competitorCount > 0 && topCompetitorGap !== undefined && topCompetitorGap > 0
        ? topCompetitorGap <= 10
          ? `소개글 키워드 보강·리뷰 답글 작성으로 ${topCompetitorGap}점 차이를 좁힐 수 있습니다. ChatGPT는 경쟁 가게들의 실시간 AI 인식도를 알 수 없습니다.`
          : `리뷰 품질·키워드 커버리지·소개글을 전반적으로 개선해 격차를 줄이세요. ChatGPT는 경쟁 가게들의 실시간 AI 인식도를 알 수 없습니다.`
        : "ChatGPT는 경쟁 가게들의 AI 인식도를 알 수 없습니다",
      highlight: competitorCount > 0,
    },
    {
      label: "없는 키워드 특정",
      value: topMissingKeywords.length > 0
        ? topMissingKeywords.slice(0, 3).map((kw) => `'${kw}'`).join(" · ")
          + (topMissingKeywords.length > 3 ? ` 외 ${topMissingKeywords.length - 3}개 누락` : " 누락")
        : "업종별 키워드 분석 완료",
      detail: topMissingKeywords.length > 0
        ? "업종 핵심 키워드 중 소개글·리뷰에서 발견되지 않은 키워드입니다. 소개글·소식에 추가하면 다음 측정 때 키워드 항목에 반영되고, 네이버 AI 브리핑 노출 가능성에도 도움이 될 수 있습니다."
        : "ChatGPT는 내 가게에 '어떤 키워드가 없는지' 구체적으로 알 수 없습니다",
      highlight: topMissingKeywords.length > 0,
    },
  ];

  return (
    <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 md:p-5">
      <div className="flex items-center gap-2 mb-4">
        <span className="text-sm font-bold text-slate-600 uppercase tracking-wide">
          ChatGPT가 알 수 없는 것
        </span>
        <div className="h-px flex-1 bg-slate-200" />
        <span className="text-sm text-slate-500">AEOlab 자동 측정</span>
      </div>

      {/* ChatGPT 단기 개선 불가 안내 */}
      <div className="mb-3 flex items-start gap-2 rounded-lg bg-amber-50 border border-amber-200 px-3 py-2">
        <AlertTriangle className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" aria-hidden="true" />
        <p className="text-sm text-amber-800 leading-snug">
          <span className="font-semibold">ChatGPT 인식은 AI가 미리 공부한 자료 기반입니다.</span>{" "}
          블로그·소개글 작성으로 단기 변동이 없으며, 수개월~1년 후 모델 업데이트 시 반영됩니다. <span className="font-medium">현재 인식 현황 파악 목적으로 활용하세요.</span>
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {items.map((item) => (
          <div
            key={item.label}
            className={`rounded-xl border p-3 flex flex-col gap-1 ${'inactive' in item && item.inactive ? 'bg-gray-50 border-gray-100' : 'bg-white border-slate-100'}`}
          >
            <p className={`text-sm font-semibold ${'inactive' in item && item.inactive ? 'text-gray-600' : 'text-slate-600'}`}>{item.label}</p>
            <p className={`text-sm font-bold ${'inactive' in item && item.inactive ? 'text-gray-600' : item.highlight ? 'text-blue-700' : 'text-slate-700'}`}>
              {item.value}
            </p>
            <p className="text-sm text-slate-500 leading-relaxed">{item.detail}</p>
          </div>
        ))}
      </div>

      <p className="text-sm text-slate-500 mt-3 text-center">
        Gemini·ChatGPT 자동 측정 · 네이버 AI 브리핑·AI탭 DOM 파싱 · 경쟁사 자동 비교 — 대화형 ChatGPT로는 자동화할 수 없는 영역입니다
      </p>

      {/* ChatGPT 대비 차별화 — 실측 데이터 강조 */}
      <div className="mt-3 rounded-xl border border-indigo-100 bg-indigo-50 px-4 py-3">
        <p className="text-sm font-semibold text-indigo-800 mb-1">
          ChatGPT가 절대 알 수 없는 것
        </p>
        <ul className="space-y-1 text-sm text-indigo-700">
          <li className="flex items-start gap-1.5">
            <span className="mt-0.5 text-indigo-400 shrink-0">✓</span>
            <span>인근 경쟁사 {competitorCount > 0 ? `${competitorCount}곳의` : ""} 실제 AI 노출 점수</span>
          </li>
          <li className="flex items-start gap-1.5">
            <span className="mt-0.5 text-indigo-400 shrink-0">✓</span>
            <span>정기 자동 측정 + 점수 변화 알림 (플랜별 주기)</span>
          </li>
          <li className="flex items-start gap-1.5">
            <span className="mt-0.5 text-indigo-400 shrink-0">✓</span>
            <span>네이버 AI 브리핑·AI탭 노출 직접 파싱</span>
          </li>
          {chatgptTopQuery && (
            <li className="flex items-start gap-1.5">
              <Search className="w-4 h-4 text-emerald-700 shrink-0 mt-0.5" aria-hidden="true" />
              <span>
                <span className="font-semibold">실측 언급 검색어:</span>{" "}
                <span className="font-mono text-sm bg-white px-1.5 py-0.5 rounded border border-indigo-200">
                  {chatgptTopQuery}
                </span>
              </span>
            </li>
          )}
        </ul>
        <p className="mt-2 text-sm text-indigo-600 leading-snug">
          <strong>측정 원리 차이:</strong> ChatGPT는 AI가 미리 공부한 자료 기반이라, 이번 측정에서 확인되지 않아도 검색을 켠 화면에서는 다를 수 있고 개선이 반영되기까지 오래 걸릴 수 있습니다. Gemini(구글 AI)는 구글 비즈니스 프로필 정보를 반영하므로, 지금 등록하면 2~4주 내 인식이 개선될 수 있습니다.
        </p>
      </div>
    </div>
  );
}
