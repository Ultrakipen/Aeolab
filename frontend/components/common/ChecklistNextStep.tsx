/** 자가 점검표의 "다음에 확인할 항목" 안내. 체크는 방문자가 직접 한 것이라 측정 결과나 효과를 말하지 않는다. */
export function ChecklistNextStep({ items, checked }: { items: { id: string; label: string }[]; checked: Record<string, boolean> }) {
  const remaining = items.filter((item) => !checked[item.id])
  if (remaining.length === 0) return null
  return (
    <div className="mt-3 rounded-xl border border-blue-200 bg-blue-50 px-4 py-3" aria-live="polite">
      <p className="text-sm font-semibold text-blue-800">다음에 확인할 항목 (남은 {remaining.length}개)</p>
      <p className="mt-1 text-sm md:text-base text-blue-900 leading-relaxed break-keep">{remaining[0].label}</p>
    </div>
  )
}
