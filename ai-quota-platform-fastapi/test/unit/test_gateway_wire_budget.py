"""Bound the entire response and keep terminal usage for every supported protocol."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
import json
import time

import httpx
import pytest

from app.domains.accounting.gateway_runtime import UpstreamDispatchError
from app.domains.accounting.normalization import normalize_provider_usage
from app.domains.accounting.upstream_http import ProductionHttpByteStream
from test.unit.test_be08_gateway_adapters import command, upstream_with_transport


@pytest.mark.asyncio
@pytest.mark.parametrize("stream", [True, False])
async def test_absolute_deadline(monkeypatch, stream):
    async def on_request(reader, writer):
        head = await reader.readuntil(b"\r\n\r\n")
        size = next(
            int(x.split(b":")[-1].strip()) for x in head.split(b"\r\n") if x.lower().startswith(b"content-length:")
        )
        await reader.readexactly(size)
        chunks = [b": ping\n\n" if stream else b" "] * 8
        ending = b'{"usage":{"prompt_tokens":3,"completion_tokens":4}}'
        chunks.append(b"data: " + ending + b"\n\ndata: [DONE]\n\n" if stream else ending)
        writer.write(
            b"HTTP/1.1 200 OK\r\nConnection: close\r\nContent-Type: "
            + (b"text/event-stream" if stream else b"application/json")
            + b"\r\nContent-Length: "
            + str(sum(map(len, chunks))).encode()
            + b"\r\n\r\n"
        )
        try:
            for x in chunks:
                await asyncio.sleep(0.085)
                writer.write(x)
                await writer.drain()
        except ConnectionError:
            pass
        finally:
            writer.close()

    listener = await asyncio.start_server(on_request, "127.0.0.1", 0)
    port = listener.sockets[0].getsockname()[1]
    async with listener, httpx.AsyncClient(trust_env=False) as client:
        adapter = upstream_with_transport(monkeypatch, None, client=client)
        provider, *_ = await adapter._load_binding(command())
        provider.api_base_url = "http://127.0.0.1:" + str(port)
        budget = 0.35
        cmd = replace(command(), deadline=datetime.now(UTC) + timedelta(seconds=budget))
        start = time.monotonic()
        with pytest.raises(UpstreamDispatchError, match="upstream_deadline_expired") as caught:
            if stream:
                s = await adapter.open_stream(cmd)
                try:
                    async for _ in s.iter_bytes():
                        pass
                finally:
                    await s.aclose()
            else:
                await adapter.dispatch(cmd)
        assert time.monotonic() - start < budget + 0.30
        assert caught.value.disposition.value == "possibly_consumed"


@pytest.mark.asyncio
@pytest.mark.parametrize("event", ["response.completed", "response.incomplete", "response.failed"])
async def test_terminal_usage(event):
    payload = {
        "type": event,
        "response": {
            "id": "resp_demo",
            "status": event.split(".")[1],
            "usage": {"input_tokens": 100, "output_tokens": 10, "total_tokens": 110},
        },
    }
    full = normalize_provider_usage(payload, "openai_responses")
    s = ProductionHttpByteStream(
        response=httpx.Response(200, content=("event: " + event + "\ndata: " + json.dumps(payload) + "\n\n").encode()),
        protocol="openai_responses",
        max_response_bytes=50000,
    )
    assert [x async for x in s.iter_bytes()]
    ev = s.evidence()
    await s.aclose()
    assert ev.normalization is not None and ev.normalization.normalized_quantities == full.normalized_quantities
    assert bool(ev.error_code) == (event != "response.completed")


@pytest.mark.asyncio
async def test_anthropic_early_eof():
    events = [
        {
            "type": "message_start",
            "message": {"id": "msg_demo", "usage": {"input_tokens": 42, "output_tokens": 1}},
        },
        {
            "type": "content_block_delta",
            "delta": {"type": "text_delta", "text": "response still generating"},
        },
    ]
    data = "".join("data: " + json.dumps(x) + "\n\n" for x in events)
    s = ProductionHttpByteStream(
        response=httpx.Response(200, content=data.encode()),
        protocol="anthropic_messages",
        max_response_bytes=50000,
    )
    assert [x async for x in s.iter_bytes()]
    ev = s.evidence()
    await s.aclose()
    assert ev.normalization is None and ev.disposition.value == "possibly_consumed"
    assert ev.incomplete_usage == {"input_tokens": 42, "output_tokens": 1}


@pytest.mark.parametrize("eol", ["\n", "\r\n", "\r"])
def test_sse_line_boundaries(eol):
    from app.domains.accounting.gateway import StreamUsageAccumulator

    accumulator = StreamUsageAccumulator("openai_chat")
    content = "data: " + json.dumps({"choices": [{"delta": {"content": "Hi"}}]})
    counters = "data: " + json.dumps({"usage": {"prompt_tokens": 100, "completion_tokens": 10}})
    stream = eol.join([content, "", counters, "", "data: [DONE]", "", ""])
    for octet in stream.encode():
        accumulator.feed(bytes([octet]))
    out = accumulator.finish()
    total = out.normalized_quantities.total_tokens if out else None
    assert total == 110


@pytest.mark.parametrize(
    "usage",
    [
        {"total_tokens": 11},
        {"completion_tokens": 4},
        {"request_count": 1},
        {"prompt_tokens": 2, "completion_tokens": 3, "total_tokens": 4},
        {"prompt_tokens": 2, "completion_tokens": 3, "input_tokens": 4},
        {"prompt_tokens": 2, "completion_tokens": 3, "prompt_tokens_details": {"cached_tokens": 3}},
    ],
)
def test_missing_or_conflicting_token_evidence(usage):
    with pytest.raises(ValueError):
        normalize_provider_usage({"usage": usage}, "openai_chat")


@pytest.mark.asyncio
@pytest.mark.parametrize("stream", [True, False])
@pytest.mark.parametrize("content_type", [None, "text/html"])
@pytest.mark.parametrize("measured", [True, False])
async def test_invalid_media_rejects_delivery_but_keeps_any_usage(monkeypatch, stream, content_type, measured):
    payload = {"usage": {"prompt_tokens": 3, "completion_tokens": 4}} if measured else {"id": "no-meter"}

    def respond(_):
        return httpx.Response(
            200, content=json.dumps(payload).encode(), headers={"content-type": content_type} if content_type else {}
        )

    adapter = upstream_with_transport(monkeypatch, respond)
    if stream:
        with pytest.raises(UpstreamDispatchError, match="upstream_invalid_response") as caught:
            await adapter.open_stream(command())
        evidence = caught.value.evidence
        assert caught.value.upstream_status_code == 502 and not caught.value.upstream_body
    else:
        evidence = await adapter.dispatch(command())
    assert evidence.error_code == "upstream_invalid_response" and not evidence.retryable
    if measured:
        assert evidence.normalization.normalized_quantities.total_tokens == 7
    else:
        assert evidence.normalization is None and evidence.disposition.value == "possibly_consumed"
