"""Deterministic loopback provider; never connects to an external model service."""

# 装配 contextmanager 依赖，使 prompt_cache_upstream 使用标准接口完成其职责
from contextlib import contextmanager

# 装配 hashlib 依赖，使 prompt_cache_upstream 使用标准接口完成其职责
import hashlib

# 装配 BaseHTTPRequestHandler, ThreadingHTTPServer 依赖，使 prompt_cache_upstream 使用标准接口完成其职责
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# 装配 json 依赖，使 prompt_cache_upstream 使用标准接口完成其职责
import json

# 装配 Thread 依赖，使 prompt_cache_upstream 使用标准接口完成其职责
from threading import Thread


class PromptCacheProvider:
    """Explicit independent cache domains, finite logical TTL, and response ownership.

    The 128/96 token counts are a test model, not a tokenizer or vendor guarantee.
    Keys sharing a domain share cache; response IDs remain account-owned.
    """
    # 定义函数 __init__，接收 self, domains, ttl
    def __init__(self, *, domains=None, ttl=10000):
        # 为 __init__ 准备 self.domains 场景数据
        self.domains = domains or {"account-1": "domain-1", "account-2": "domain-2"}
        # 为 __init__ 准备 self.ttl 场景数据
        self.ttl = ttl
        # 为 __init__ 准备 self.clock 场景数据
        self.clock = 0
        # 为 __init__ 准备 self.entries 场景数据
        self.entries = {}
        # 保留 self.responses 的实际执行结果，供 __init__ 核对行为
        self.responses = {}
        # 为 __init__ 准备 self.seen 场景数据
        self.seen = []

    # 定义函数 respond，接收 self, path, headers, body
    def respond(self, path, headers, body):
        # 推进 self.clock 的累计状态，让后续判定包含本轮处理结果
        self.clock += 1
        # 为 respond 准备 account 场景数据
        account = headers.get("authorization", "Bearer account-1").removeprefix("Bearer ")
        # 为 respond 准备 domain 场景数据
        domain = self.domains.get(account, account)
        # 为 respond 准备 protocol 场景数据
        protocol = "anthropic_messages" if path.endswith("/messages") else "openai_responses" if path.endswith("/responses") else "openai_chat"
        # 为 respond 准备 mode 场景数据
        mode = (body.get("metadata") or {}).get("probe_mode", "normal")
        # 通过 self.seen.append 维护 respond 的阶段集合，使后续成员处理基于最新状态
        self.seen.append({"protocol": protocol, "account": account, "body": body, "headers": dict(headers)})
        # 为 respond 准备 previous 场景数据
        previous = body.get("previous_response_id")
        # 根据 previous、account、self.responses.get 识别可提前完成的路径，避免继续执行后续步骤
        if previous and self.responses.get(previous) != account:
            # 将 json.dumps(…).encode、json.dumps 交还调用方，作为 respond 的处理结果
            return 400, "application/json", json.dumps({"error": {"code": "response_not_found"}}).encode()
        # 根据 mode 识别可提前完成的路径，避免继续执行后续步骤
        if mode == "fail":
            # 将 此分支约定的值 交还调用方，作为 respond 的处理结果
            return 503, "application/json", b'{"error":{"code":"unavailable"}}'
        # 为 respond 准备 prefix 场景数据
        prefix = body.get("instructions", body.get("system", body.get("messages", body.get("input"))))
        # 为 respond 准备 digest 场景数据
        digest = hashlib.sha256(json.dumps([domain, body["model"], prefix], sort_keys=True).encode()).hexdigest()
        # 为 respond 准备 hit 场景数据
        hit = digest in self.entries and self.clock - self.entries[digest] <= self.ttl
        # 为 respond 准备 self.entries[digest] 场景数据
        self.entries[digest] = self.clock
        # 为 respond 准备 read 场景数据
        read = 96 if hit else 0
        # 为 respond 准备 identifier 场景数据
        identifier = f"resp_{self.clock}"
        # 保留 self.responses[identifier] 的实际执行结果，供 respond 核对行为
        self.responses[identifier] = account
        # 依据 protocol 区分处理路径，保证 respond 只执行适用分支
        if protocol == "anthropic_messages":
            # 为 respond 准备 usage 场景数据
            usage = {"input_tokens": 32, "output_tokens": 4, "cache_read_input_tokens": read,
                     "cache_creation_input_tokens": 96 - read}
        # 依据 protocol 区分处理路径，保证 respond 只执行适用分支
        elif protocol == "openai_responses":
            # 为 respond 准备 usage 场景数据
            usage = {"input_tokens": 128, "output_tokens": 4, "input_tokens_details": {"cached_tokens": read}}
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 为 respond 准备 usage 场景数据
            usage = {"prompt_tokens": 128, "completion_tokens": 4, "prompt_tokens_details": {"cached_tokens": read}}
        # 依据 mode 区分处理路径，保证 respond 只执行适用分支
        if mode == "missing_cache":
            # 通过 usage.pop 维护 respond 的阶段集合，使后续成员处理基于最新状态
            usage.pop("cache_read_input_tokens", None)
            # 通过 usage.pop 维护 respond 的阶段集合，使后续成员处理基于最新状态
            usage.pop("prompt_tokens_details", None)
            # 通过 usage.pop 维护 respond 的阶段集合，使后续成员处理基于最新状态
            usage.pop("input_tokens_details", None)
        # 为 respond 准备 payload 场景数据
        payload = {"id": identifier, "model": body["model"], "usage": usage}
        # 依据 mode 区分处理路径，保证 respond 只执行适用分支
        if mode == "missing_usage":
            # 通过 payload.pop 维护 respond 的阶段集合，使后续成员处理基于最新状态
            payload.pop("usage")
        # 根据 body.get 识别可提前完成的路径，避免继续执行后续步骤
        if not body.get("stream"):
            # 将 json.dumps(…).encode、json.dumps、payload 交还调用方，作为 respond 的处理结果
            return 200, "application/json", json.dumps(payload).encode()
        # 定义函数 event，接收 value
        def event(value):
            # 将 BinOp.encode、json.dumps、value 交还调用方，作为 event 的处理结果
            return ("data: " + json.dumps(value) + "\n\n").encode()
        # 根据 mode 识别可提前完成的路径，避免继续执行后续步骤
        if mode in {"disconnect", "wire_disconnect"}:
            # Clean HTTP EOF without protocol terminal usage: incomplete evidence.
            return 200, "text/event-stream", event({"id": identifier, "choices": [{"delta": {"content": "partial"}}]})
        # 依据 protocol 区分处理路径，保证 respond 只执行适用分支
        if protocol == "anthropic_messages":
            # 为 respond 准备 data 场景数据
            data = event({"type": "message_start", "message": payload})
            # 推进 data 的累计状态，让后续判定包含本轮处理结果
            data += event({"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "ok"}})
            # 推进 data 的累计状态，让后续判定包含本轮处理结果
            data += event({"type": "message_delta", "usage": {"output_tokens": 4}}) if mode != "missing_usage" else b""
            # 推进 data 的累计状态，让后续判定包含本轮处理结果
            data += event({"type": "message_stop"})
        # 依据 protocol 区分处理路径，保证 respond 只执行适用分支
        elif protocol == "openai_responses":
            # 为 respond 准备 data 场景数据
            data = event({"type": "response.output_text.delta", "delta": "ok"}) + event({"type": "response.completed", "response": payload})
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 为 respond 准备 data 场景数据
            data = event({"choices": [{"delta": {"content": "ok"}}]}) + event(payload) + b"data: [DONE]\n\n"
        # 将 data 交还调用方，作为 respond 的处理结果
        return 200, "text/event-stream", data


@contextmanager
def loopback_provider(provider):
    """Bind only loopback on a random port; no database or supplier credentials."""
    # 定义 Handler，集中描述该类型的数据与行为
    class Handler(BaseHTTPRequestHandler):
        # 定义函数 do_POST，接收 self
        def do_POST(self):
            # 恢复 body 的结构化输入，后续逻辑只处理解析后的数据形状
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            # 为 do_POST 准备 (status, content_type, content) 场景数据
            status, content_type, content = provider.respond(
                self.path, {key.lower(): value for key, value in self.headers.items()}, body)
            # 调用 self.send_response 完成 do_POST 此阶段的边界操作
            self.send_response(status)
            # 调用 self.send_header 完成 do_POST 此阶段的边界操作
            self.send_header("Content-Type", content_type)
            # 为 do_POST 准备 extra 场景数据
            extra = 32 if (body.get("metadata") or {}).get("probe_mode") == "wire_disconnect" else 0
            # 调用 self.send_header 完成 do_POST 此阶段的边界操作
            self.send_header("Content-Length", str(len(content) + extra))
            # 调用 self.end_headers 完成 do_POST 此阶段的边界操作
            self.end_headers()
            # 通过 self.wfile.write 交付 do_POST 的输出，使调用方或后续步骤取得结果
            self.wfile.write(content)

        # 定义函数 log_message，接收 self
        def log_message(self, *_):
            # 此分支无需额外操作，保留合法的空语句体
            pass

    # 为 loopback_provider 准备 server 场景数据
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    # 保存 worker 的本次读取快照，后续校验以同一份输入为准
    worker = Thread(target=server.serve_forever, daemon=True)
    # 调用 worker.start 完成 loopback_provider 此阶段的边界操作
    worker.start()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 f'http://127.0.0.1:{server.server_port}'
        yield f"http://127.0.0.1:{server.server_port}"
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 server.shutdown 的资源收尾，避免 loopback_provider 结束后继续占用该资源
        server.shutdown()
        # 调用 server.server_close 完成 loopback_provider 此阶段的边界操作
        server.server_close()
        # 调用 worker.join 完成 loopback_provider 此阶段的边界操作
        worker.join(timeout=5)
