"use client";

import { useState } from "react";

export type TrialHelpfulAnswer = "good" | "ok" | "no";

const CHOICES: Array<{ value: TrialHelpfulAnswer; label: string }> = [
  { value: "good", label: "도움이 됐어요" },
  { value: "ok", label: "보통이에요" },
  { value: "no", label: "도움이 안 됐어요" },
];

/**
 * 결과가 도움이 됐는지 한 번 묻는다(정해진 3가지 선택만 — 자유 입력은 받지 않는다).
 * 우리 서버에는 선택 값(good/ok/no) 하나만 남고 가게 이름·입력 내용은 보내지 않는다(방침 2항 '버튼·탭 선택').
 * 방문자 수가 적어 당장은 통계가 아니라 참고 신호다.
 */
export default function TrialHelpfulCard({ onAnswer }: { onAnswer: (answer: TrialHelpfulAnswer) => void }) {
  const [picked, setPicked] = useState<TrialHelpfulAnswer | null>(null);

  return (
    <section
      aria-labelledby="trial-helpful-h"
      className="rounded-xl border border-slate-200 bg-white px-4 py-4 mb-4"
    >
      <h2 id="trial-helpful-h" className="text-base md:text-lg font-extrabold text-slate-900 break-keep">
        이 결과가 도움이 됐나요?
      </h2>
      {picked ? (
        <p role="status" className="mt-2 text-sm md:text-base text-slate-700 break-keep">
          답해 주셔서 고맙습니다. 결과를 더 쓸모 있게 고치는 데 참고하겠습니다.
        </p>
      ) : (
        <>
          <p className="mt-1 text-sm text-slate-600 break-keep">누르기만 하면 됩니다. 가게 이름이나 입력한 내용은 보내지 않습니다.</p>
          <div className="mt-3 grid gap-2 md:grid-cols-3" role="group" aria-label="도움 여부 선택">
            {CHOICES.map((c) => (
              <button
                key={c.value}
                type="button"
                onClick={() => {
                  setPicked(c.value);
                  onAnswer(c.value);
                }}
                className="min-h-[44px] rounded-xl border-2 border-slate-300 bg-white px-3 py-2 text-sm md:text-base font-bold text-slate-800 hover:border-blue-600 hover:bg-blue-50"
              >
                {c.label}
              </button>
            ))}
          </div>
        </>
      )}
    </section>
  );
}
