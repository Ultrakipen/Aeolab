/**
 * 네이버 AI 브리핑·AI탭 스캔이 "측정되지 못한" 경우 판별 (단일 소스).
 *
 * 백엔드 `score_engine._is_naver_unmeasured`와 같은 규칙이다 — 캡차 차단이든 접속 실패
 * (`page_load_failed`)·대기열 초과(`PLAYWRIGHT_QUEUE_TIMEOUT`)·일일 상한(`quota_skipped`)이든
 * 측정이 안 된 것을 화면에서 "아직 미노출"로 보이면 안 된다.
 * (과거 화면은 `captcha_detected`만 봐서 점수는 제외하는데 카드는 "미노출"로 나갔다 — 2026-10-27)
 *
 * naver_result가 아예 없으면(옛 스캔·빠른 측정) 측정하지 않은 것이므로 마찬가지로 미측정이다.
 */
export interface NaverResultLike {
  captcha_detected?: boolean | null;
  error?: string | null;
  quota_skipped?: boolean | null;
}

export function isNaverUnmeasured(result: NaverResultLike | null | undefined): boolean {
  if (!result) return true;
  return result.captcha_detected === true || !!result.error || result.quota_skipped === true;
}

/**
 * 블로그 언급 조회에 실패한 스캔인지 — 이때 blog_mentions 0 은 "없음"이 아니라 "모름"이다 (2026-12-02).
 * 백엔드는 조회 실패 시 점수에서 blog_crank 를 0점이 아니라 제외하고 `score_breakdown.track1_detail.excluded` 에 저장한다
 * (score_engine `_is_blog_unmeasured`). `naver_result.blog_checked` 는 스캔 행에 저장되지 않는다(운영 최근 스캔 40건 중 0건) —
 * 그 필드만 읽던 화면은 실패를 구분하지 못했다. 둘 다 본다(옛 저장 형태가 있을 때를 대비).
 */
export function isBlogLookupFailed(
  naverResult: { blog_checked?: boolean | null } | null | undefined,
  scoreBreakdown: unknown,
): boolean {
  const detail = (scoreBreakdown as { track1_detail?: { excluded?: unknown } } | null | undefined)?.track1_detail;
  if (Array.isArray(detail?.excluded) && (detail!.excluded as unknown[]).includes("blog_crank")) return true;
  return naverResult?.blog_checked === false;
}

/** 이전 스캔 중 네이버 측정이 성공했던 가장 최근 결과 — 이번 측정이 실패했을 때 날짜와 함께 보여준다 */
export interface LastGoodNaver {
  measuredAt: string;
  inBriefing: boolean;
  aiTabVisible: boolean | null;
}

export const LAST_GOOD_MAX_AGE_DAYS = 30;

interface ScanRowLike {
  scanned_at?: string | null;
  naver_result?: (NaverResultLike & { in_briefing?: boolean | null }) | null;
  naver_ai_tab_visible?: boolean | null;
}

/** rows는 최신순. 측정에 성공한 첫 행을 30일 이내일 때만 돌려준다 (오래된 결과를 "현재"처럼 보이지 않게) */
export function pickLastGoodNaver(
  rows: ScanRowLike[] | null | undefined,
  now: Date = new Date(),
): LastGoodNaver | null {
  for (const r of rows ?? []) {
    if (!r?.scanned_at || isNaverUnmeasured(r.naver_result ?? null)) continue;
    const t = new Date(r.scanned_at).getTime();
    if (Number.isNaN(t) || now.getTime() - t > LAST_GOOD_MAX_AGE_DAYS * 86_400_000) return null;
    return {
      measuredAt: r.scanned_at,
      inBriefing: r.naver_result?.in_briefing === true,
      aiTabVisible: r.naver_ai_tab_visible ?? null,
    };
  }
  return null;
}

/** "10월 26일" 형식 */
export function fmtMonthDay(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? null : `${d.getMonth() + 1}월 ${d.getDate()}일`;
}
