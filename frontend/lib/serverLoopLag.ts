// Next 서버(Node)의 이벤트 루프 지연 계측 — 읽기 전용(2026-12-11).
// 대시보드 첫 로드에서 서로 다른 Supabase 조회가 1ms 단위로 같은 시각에 끝나는 현상이 "Supabase 쪽 대기"인지
// "Next 서버 루프가 잠시 막혀 응답이 한꺼번에 처리된 것"인지 가르기 위한 계측이다. 백엔드의 [loop-lag]와 짝.
// 250ms마다 깨어나 늦은 만큼을 재고, LOOP_LAG_WARN_MS 이상이면 2초에 한 번만 로그를 남긴다. 사용자 정보는 다루지 않는다.
const TICK_MS = 250;
const WARN_MS = Number(process.env.FE_LOOP_LAG_WARN_MS ?? 300);

export function startServerLoopLagMonitor(): void {
  let last = performance.now();
  let lastReport = 0;
  const timer = setInterval(() => {
    const now = performance.now();
    const lag = Math.max(0, now - last - TICK_MS);
    last = now;
    if (lag >= WARN_MS && now - lastReport > 2000) {
      lastReport = now;
      console.warn("[fe-loop-lag]", JSON.stringify({ lag_ms: Math.round(lag) }));
    }
  }, TICK_MS);
  timer.unref?.(); // 프로세스 종료를 막지 않는다
}
