"use client";

import { useEffect, useRef, useState } from "react";
import { Search, Lightbulb } from "lucide-react";
import { trackTrialScanAbort } from "@/lib/analytics";
import type { TrialScanningStepProps } from "./TrialSharedTypes";

/**
 * Trial — 스캐닝 진행 화면 (Step: scanning)
 *
 * 서버는 측정이 끝날 때 한 번에 응답하므로 화면은 항목별 실제 진행을 알 수 없다(2026-12-02).
 * 예전에는 부모가 4초마다 올리는 scanStep 으로 앞 단계를 "…완료"·✓ 로 바꿔 보였는데, 실제로 끝났는지와 무관한 표시였다.
 * 그래서 이 화면은 "이번 측정에 포함되는 항목"(진행 표시 없음)과 실제 경과 시간만 보여준다.
 * scanStep 은 이탈 계측(trackTrialScanAbort)에만 쓴다.
 */
export default function TrialScanningStep({
  scanStep,
  scanSteps,
  selectedTag,
  region,
  briefingCategory = undefined,
}: TrialScanningStepProps) {
  // 스캔 중 페이지를 벗어나는 이탈 계측 (스캔 완료 시 이 컴포넌트가 언마운트되어 리스너가 제거됨)
  const [elapsedSec, setElapsedSec] = useState(0);
  useEffect(() => {
    const startedAt = Date.now();
    const id = setInterval(() => setElapsedSec(Math.floor((Date.now() - startedAt) / 1000)), 1000);
    return () => clearInterval(id);
  }, []);
  const elapsedLabel = `${Math.floor(elapsedSec / 60)}:${String(elapsedSec % 60).padStart(2, "0")}`;
  const stepRef = useRef(scanStep);
  useEffect(() => {
    stepRef.current = scanStep;
  }, [scanStep]);
  useEffect(() => {
    const onHide = () => trackTrialScanAbort(stepRef.current);
    window.addEventListener("pagehide", onHide);
    return () => window.removeEventListener("pagehide", onHide);
  }, []);

  return (
    <div className="max-w-md mx-auto px-4 py-8 md:py-12 text-center">
      {/* 스피너 + 이모지 오버레이 */}
      <div className="relative mx-auto mb-8 w-20 h-20">
        <div className="w-20 h-20 border-4 border-blue-100 rounded-full" />
        <div
          className="absolute inset-0 w-20 h-20 border-4 border-blue-600 border-t-transparent rounded-full animate-spin"
          role="status"
          aria-label="분석 중"
        />
        <span
          className="absolute inset-0 flex items-center justify-center"
          aria-hidden="true"
        >
          <Search className="w-5 h-5 text-blue-600" />
        </span>
      </div>

      {/* 제목 */}
      <h2 className="text-xl md:text-2xl font-bold text-slate-900 mb-2">
        내 가게 AI 노출 진단 중...
      </h2>
      <p className="text-base text-slate-500 leading-relaxed mb-2">
        <span className="font-semibold text-blue-600">
          &ldquo;{[region, selectedTag].filter(Boolean).join(" ") || "이 업종"}{" "}추천&rdquo;
        </span>
        을<br />
        네이버에서 검색하고 ChatGPT에게 50번 물어보고 있습니다
      </p>
      <p className="text-sm text-slate-600 mb-8" aria-live="off">
        경과 시간 <span className="font-semibold tabular-nums text-slate-800">{elapsedLabel}</span> · 측정이 끝나면 결과가 자동으로 나타납니다
      </p>

      {/* 이번 측정에 포함되는 항목 — 항목별 진행 상태는 알 수 없어 표시하지 않는다 */}
      <div className="max-w-sm mx-auto text-left rounded-xl bg-slate-50 px-4 py-4">
        <p className="text-sm font-semibold text-slate-700 mb-2">이번 측정에 포함되는 항목</p>
        <ul className="space-y-1.5">
          {scanSteps.map((s, i) => (
            <li key={i} className="flex items-start gap-2 text-base text-slate-700">
              <span className="shrink-0 mt-2 w-1.5 h-1.5 rounded-full bg-slate-400 inline-block" aria-hidden="true" />
              <span className="break-keep">{s.replace(/\s*중\.{2,3}$/, "")}</span>
            </li>
          ))}
        </ul>
      </div>

      {/* 체험 스캔 범위 안내 (ACTIVE 업종) */}
      {briefingCategory === "active" && (
        <p className="text-sm text-slate-600 mt-6 leading-relaxed bg-slate-50 rounded-xl px-4 py-3 text-left">
          <Lightbulb className="inline w-4 h-4 text-amber-400 mr-1 align-text-bottom" aria-hidden="true" /> <span className="font-semibold text-slate-600">체험 측정 범위:</span> 네이버 검색·스마트플레이스 등록 확인·ChatGPT 검색·구글 지도 노출 확인을 진행합니다.
          네이버 AI 브리핑 실측 확인은 가입 후 정식 측정에서 제공됩니다.
        </p>
      )}

      {/* 하단 안심 메시지 */}
      <p className="text-sm text-slate-500 mt-4 leading-relaxed">
        실제로 AI에게 질문을 보내고 응답을 분석합니다.
        <br />
        측정 중에는 이 탭을 유지해 주세요.
      </p>
    </div>
  );
}
