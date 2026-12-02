/**
 * 경쟁사 점수 비교(추이 막대)·1:1 비교 모달의 값 정리 — 순수 함수 (2026-12-02).
 *
 * 원칙: 확인하지 못한 값은 0 이 아니라 null("확인 전")이다.
 * - 최신 측정에 점수가 없는 경쟁사(삭제했거나 이번에 점수를 만들지 못한 곳)를 0점으로 순위에 넣으면 내 순위가 좋아 보인다.
 * - 아직 수집하지 않은 경쟁사의 리뷰·평점·블로그 기본값 0 은 측정값이 아니다.
 */

export interface TrendCompetitorScore {
  name: string;
  score?: unknown;
}

/** 최신 측정에서 점수가 숫자로 있는 경쟁사만 이름→점수로 돌려준다. */
export function latestScoredCompetitors(
  scores: Record<string, TrendCompetitorScore> | null | undefined,
): Map<string, number> {
  const out = new Map<string, number>();
  if (!scores) return out;
  Object.values(scores).forEach((c) => {
    if (typeof c.score === "number" && Number.isFinite(c.score)) out.set(c.name, c.score);
  });
  return out;
}

/** 과거 측정에는 있었지만 최신 측정에는 점수가 없어 비교에서 뺀 경쟁사 수. */
export function droppedCompetitorCount(
  scans: Array<{ competitor_scores?: Record<string, TrendCompetitorScore> | null }>,
  latestScored: Map<string, number>,
): number {
  const seen = new Set<string>();
  scans.forEach((s) => {
    if (s.competitor_scores) Object.values(s.competitor_scores).forEach((c) => seen.add(c.name));
  });
  return [...seen].filter((n) => !latestScored.has(n)).length;
}

const positiveOrNull = (v: number | null | undefined): number | null =>
  typeof v === "number" && v > 0 ? v : null;

/** 1:1 비교 모달의 경쟁사 값 — 수집 전(place_synced_at 없음)이면 플레이스 값은 null, 0 은 모두 null. */
export function compareModalCompetitorStats(c: {
  place_synced_at?: string | null;
  place_review_count?: number | null;
  place_avg_rating?: number | null;
  blog_mention_count?: number | null;
}) {
  const synced = c.place_synced_at != null;
  return {
    synced,
    review: synced ? positiveOrNull(c.place_review_count) : null,
    rating: synced ? positiveOrNull(c.place_avg_rating) : null,
    blog: positiveOrNull(c.blog_mention_count),
  };
}
