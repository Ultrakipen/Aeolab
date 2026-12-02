// 경쟁사 방문자가 고른 장점 키워드("이런 점이 좋았어요") 표시 — 네이버 플레이스 리뷰 탭 기준 (2026-12-02)
// 값은 backend services/review_voted_keywords.py 가 이미 여는 리뷰 탭에서 읽어 competitors.review_voted_keywords 에 저장한다.
// 읽지 못한 경우(null)는 아무것도 보여주지 않는다 — "방문자가 고른 장점이 없다"로 읽히게 하지 않는다.

export interface VotedKeywordsRaw {
  items?: Array<{ keyword?: unknown; count?: unknown }> | null;
  votes?: number | null;
  participants?: number | null;
  measured_at?: string | null;
}

/** 참여 인원이 이보다 적으면 '참고용'(backend review_voted_keywords.SMALL_SAMPLE 과 같은 값, 제안값) */
export const VOTED_SMALL_SAMPLE = 50;

export interface VotedKeywordsView {
  items: Array<{ keyword: string; count: number }>;
  participants: number | null;
  small: boolean;
  measuredLabel: string | null;
}

/** 저장된 값을 화면용으로 정리. 쓸 수 있는 항목이 없으면 null(=표시하지 않음). */
export function votedKeywordsView(raw: VotedKeywordsRaw | null | undefined, max = 5): VotedKeywordsView | null {
  if (!raw || typeof raw !== "object" || !Array.isArray(raw.items)) return null;
  const items = raw.items
    .filter((i): i is { keyword: string; count: number } =>
      !!i && typeof i.keyword === "string" && i.keyword.trim() !== "" && typeof i.count === "number" && Number.isFinite(i.count) && i.count > 0)
    .slice(0, max)
    .map((i) => ({ keyword: i.keyword.trim(), count: i.count }));
  if (items.length === 0) return null;
  const participants = typeof raw.participants === "number" && raw.participants > 0 ? raw.participants : null;
  let measuredLabel: string | null = null;
  if (typeof raw.measured_at === "string") {
    const d = new Date(raw.measured_at);
    if (!Number.isNaN(d.getTime())) measuredLabel = `${d.getMonth() + 1}/${d.getDate()}`;
  }
  return { items, participants, small: participants !== null && participants < VOTED_SMALL_SAMPLE, measuredLabel };
}

export function VotedKeywordsBlock({ raw }: { raw: VotedKeywordsRaw | null | undefined }) {
  const view = votedKeywordsView(raw);
  if (!view) return null;
  const top = view.items[0].count;
  return (
    <div>
      <div className="flex items-center justify-between mb-2 gap-2">
        <span className="text-sm font-medium text-gray-600">방문자가 꼽은 장점</span>
        <span className="text-sm text-gray-600">
          {view.participants !== null ? `참여 ${view.participants.toLocaleString("ko-KR")}명` : "참여 인원 확인 전"}
        </span>
      </div>
      <ul className="bg-gray-50 rounded-xl px-3 py-2 space-y-2">
        {view.items.map((i) => (
          <li key={i.keyword}>
            <div className="flex items-center justify-between gap-2 text-sm text-gray-800">
              <span className="min-w-0">{i.keyword}</span>
              <span className="shrink-0 font-semibold text-gray-700">{i.count.toLocaleString("ko-KR")}명</span>
            </div>
            <div className="mt-1 h-1.5 bg-gray-200 rounded-full overflow-hidden">
              <div className="h-full bg-emerald-500 rounded-full" style={{ width: `${Math.max(6, Math.round((i.count / top) * 100))}%` }} />
            </div>
          </li>
        ))}
      </ul>
      <p className="text-sm text-gray-600 mt-2 px-1 leading-relaxed">
        네이버 리뷰 탭의 &lsquo;이런 점이 좋았어요&rsquo; 상위 항목입니다.
        {view.small && " 참여 인원이 적어 참고용입니다."}
        {" "}측정 시점에 따라 달라질 수 있습니다{view.measuredLabel ? ` (${view.measuredLabel} 측정)` : ""}.
      </p>
    </div>
  );
}
