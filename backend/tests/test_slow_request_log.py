"""느린 요청 계측 미들웨어 — 느린 요청만 기록하고 응답은 건드리지 않는다."""
import asyncio
import logging

import utils.slow_request_log as srl


async def _run(app_delay, path, caplog, threshold=50):
    srl.SLOW_REQUEST_MS = threshold

    async def app(scope, receive, send):
        await asyncio.sleep(app_delay)
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    sent = []

    async def send(msg):
        sent.append(msg)

    async def receive():
        return {"type": "http.request"}

    mw = srl.SlowRequestMiddleware(app)
    with caplog.at_level(logging.WARNING, logger="aeolab.slow"):
        await mw({"type": "http", "method": "GET", "path": path}, receive, send)
    return sent


def test_slow_request_is_logged_with_cleaned_path(caplog):
    sent = asyncio.run(_run(0.12, "/api/report/gap/fccf289b-169d-4543-b827-68fb7d2604ba", caplog))
    assert [m["type"] for m in sent] == ["http.response.start", "http.response.body"]
    text = " ".join(r.getMessage() for r in caplog.records)
    assert "[slow-req]" in text and "/api/report/gap/{id}" in text and "fccf289b" not in text
    assert "status=200" in text


def test_fast_request_and_excluded_paths_are_not_logged(caplog):
    asyncio.run(_run(0.0, "/api/report/gap/x", caplog))
    asyncio.run(_run(0.12, "/api/scan/stream", caplog))
    assert not [r for r in caplog.records if "[slow-req]" in r.getMessage()]


def test_in_flight_counter_returns_to_zero_even_on_error(caplog):
    async def boom(scope, receive, send):
        raise RuntimeError("x")

    async def go():
        mw = srl.SlowRequestMiddleware(boom)
        try:
            await mw({"type": "http", "method": "GET", "path": "/a"}, None, None)
        except RuntimeError:
            pass

    before = srl._in_flight
    asyncio.run(go())
    assert srl._in_flight == before
