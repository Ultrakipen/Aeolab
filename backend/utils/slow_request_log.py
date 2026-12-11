"""느린 요청·이벤트 루프 지연 계측 (2026-12-11).

대시보드 지연이 Supabase 쪽인지 백엔드(단일 워커) 쪽인지 가르기 위한 읽기 전용 계측이다.
- 요청이 SLOW_REQUEST_MS(기본 1000ms)를 넘으면 경로·시간·동시 처리 수·직전 루프 지연을 한 줄 남긴다.
- 이벤트 루프 지연: 0.25초마다 깨어나 늦은 만큼을 재고, LOOP_LAG_WARN_MS(기본 300ms) 이상이면 남긴다.
  루프가 동기 호출로 막히면 모든 요청이 함께 늦어지므로 같은 시각에 이 줄이 찍힌다.
- 응답 내용·헤더·사용자 정보는 읽지 않는다(경로의 UUID만 {id}로 바꿔 기록). 장시간 스트림(SSE)·측정 경로는 제외.
"""
import asyncio
import logging
import os
import re
import time

_logger = logging.getLogger("aeolab.slow")

SLOW_REQUEST_MS = int(os.getenv("SLOW_REQUEST_MS", "1000"))
LOOP_LAG_WARN_MS = int(os.getenv("LOOP_LAG_WARN_MS", "300"))
_LOOP_TICK_S = 0.25

# 오래 걸리는 것이 정상인 경로(측정·스트림·AI 생성)는 느린 요청으로 세지 않는다.
_EXCLUDED_PREFIXES = ("/api/scan", "/api/blog/analyze", "/api/guide/generate", "/api/startup/report")
_UUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")

_in_flight = 0
_max_loop_lag_ms = 0.0


def _clean_path(path: str) -> str:
    return _UUID_RE.sub("{id}", path)[:120]


class SlowRequestMiddleware:
    """순수 ASGI 미들웨어 — BaseHTTPMiddleware와 달리 스트리밍 응답을 건드리지 않는다."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        global _in_flight, _max_loop_lag_ms
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        started = time.perf_counter()
        _in_flight += 1
        concurrent_at_start = _in_flight
        status = {"code": 0}

        async def _send(message):
            if message.get("type") == "http.response.start":
                status["code"] = message.get("status", 0)
            await send(message)

        try:
            await self.app(scope, receive, _send)
        finally:
            _in_flight -= 1
            elapsed_ms = (time.perf_counter() - started) * 1000
            if elapsed_ms >= SLOW_REQUEST_MS and not path.startswith(_EXCLUDED_PREFIXES):
                try:
                    _logger.warning(
                        "[slow-req] %s %s %.0fms status=%s concurrent=%d loop_lag_max=%.0fms",
                        scope.get("method", "?"), _clean_path(path), elapsed_ms,
                        status["code"], concurrent_at_start, _max_loop_lag_ms,
                    )
                except Exception:  # 계측이 요청을 깨뜨리면 안 된다
                    pass


async def loop_lag_monitor():
    """이벤트 루프가 막힌 시간을 잰다(백그라운드 태스크)."""
    global _max_loop_lag_ms
    last_report = 0.0
    while True:
        t0 = time.perf_counter()
        await asyncio.sleep(_LOOP_TICK_S)
        lag_ms = max(0.0, (time.perf_counter() - t0 - _LOOP_TICK_S) * 1000)
        # 최근 값만 의미 있으므로 서서히 줄인다
        _max_loop_lag_ms = max(lag_ms, _max_loop_lag_ms * 0.9)
        now = time.monotonic()
        if lag_ms >= LOOP_LAG_WARN_MS and now - last_report > 2.0:
            last_report = now
            try:
                _logger.warning("[loop-lag] %.0fms in_flight=%d", lag_ms, _in_flight)
            except Exception:
                pass
