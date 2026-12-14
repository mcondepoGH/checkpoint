"""Los streams SSE son generadores async: no retienen un hilo del threadpool por pestaña abierta."""

import asyncio
import inspect

from starlette.concurrency import iterate_in_threadpool

from app.modules.config.router import config_events
from app.modules.sync.router import stream
from tests.test_api import client  # noqa: F401  (fixture client)


def _es_async_propio(resp):
    """Starlette envuelve los iteradores síncronos en `iterate_in_threadpool`: eso es lo que no debe pasar."""
    it = resp.body_iterator
    return inspect.isasyncgen(it) and it.ag_code is not iterate_in_threadpool.__code__


def test_stream_de_run_es_async(client):
    ctx = client.app.state.ctx
    run = ctx.runs.create("g", False)
    run.lines.append("hola")
    run.done, run.status = True, {"ok": True}
    resp = stream(run.id, ctx)
    assert _es_async_propio(resp)

    async def drain():
        return [c async for c in resp.body_iterator]

    out = asyncio.run(drain())
    assert out == ['data: "hola"\n\n', 'event: done\ndata: {"ok": true}\n\n']


def test_config_events_es_async(client):
    resp = config_events(client.app.state.ctx)
    assert _es_async_propio(resp)

    async def first():
        return await resp.body_iterator.__anext__()

    assert asyncio.run(first()).startswith("event: config")
