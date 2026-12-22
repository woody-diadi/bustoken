"""DB-independent audit alert adapter; observes locally unless --send is explicit.

Run with a private JSON config and state directory. Receivers must deduplicate
stable event_id values: HTTP acceptance is not proof that a human was notified.
No application configuration, database connection or third-party client is loaded.
"""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 argparse 依赖，使 audit_recording_alerts 使用标准接口完成其职责
import argparse

# 装配 contextmanager 依赖，使 audit_recording_alerts 使用标准接口完成其职责
from contextlib import contextmanager

# 装配 fcntl 依赖，使 audit_recording_alerts 使用标准接口完成其职责
import fcntl

# 装配 ipaddress 依赖，使 audit_recording_alerts 使用标准接口完成其职责
import ipaddress

# 装配 json 依赖，使 audit_recording_alerts 使用标准接口完成其职责
import json

# 装配 os 依赖，使 audit_recording_alerts 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 audit_recording_alerts 使用标准接口完成其职责
from pathlib import Path

# 装配 re 依赖，使 audit_recording_alerts 使用标准接口完成其职责
import re

# 装配 stat 依赖，使 audit_recording_alerts 使用标准接口完成其职责
import stat

# 装配 sys 依赖，使 audit_recording_alerts 使用标准接口完成其职责
import sys

# 装配 time 依赖，使 audit_recording_alerts 使用标准接口完成其职责
import time

# 装配 HTTPError 依赖，使 audit_recording_alerts 使用标准接口完成其职责
from urllib.error import HTTPError

# 装配 urlsplit 依赖，使 audit_recording_alerts 使用标准接口完成其职责
from urllib.parse import urlsplit

# 装配 HTTPRedirectHandler, ProxyHandler, Request, build_opener 依赖，使 audit_recording_alerts 使用标准接口完成其职责
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

# 装配 uuid4 依赖，使 audit_recording_alerts 使用标准接口完成其职责
from uuid import uuid4


# 保存 MAX_PENDING 的阶段状态，供 audit_recording_alerts 后续判断与输出复用
MAX_PENDING = 256
# 保存 MAX_BYTES 的阶段状态，供 audit_recording_alerts 后续判断与输出复用
MAX_BYTES = 1_048_576
# 经 frozenset 取得 COUNTERS，供 audit_recording_alerts 后续步骤使用
COUNTERS = frozenset({"database", "spool", "unavailable", "gaps", "duplicates", "consumed", "spool_recovered"})


# 定义函数 notice，接收 event
def notice(event: str, **fields) -> None:
    # 保存 severity 的阶段状态，供 notice 后续判断与输出复用
    severity = (
        "critical"
        if event
        in {
            "audit.alert.queue_full",
            "audit.alert.adapter_stopped",
            "audit.alert.probe_failed",
        }
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else "error"
        if event == "audit.alert.delivery_failed"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else "info"
    )
    # 通过 print 交付 notice 的输出，使调用方或后续步骤取得结果
    print(json.dumps({"event": event, "severity": severity, **fields}, sort_keys=True), file=sys.stderr, flush=True)


# 定义 NoRedirect，集中描述该类型的数据与行为
class NoRedirect(HTTPRedirectHandler):
    # 定义函数 redirect_request，接收 self, req, fp, code, msg, headers, newurl
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # 终止 redirect_request 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("redirect_not_allowed")


# 定义函数 validate_url，接收 value
def validate_url(value: str) -> str:
    # 经 urlsplit 取得 parsed，供 validate_url 后续步骤使用
    parsed = urlsplit(value)
    # 用 parsed.username、parsed.password、parsed.fragment、parsed.hostname 守住此处前置约束，不满足合法路径时立即拒绝继续
    if parsed.username or parsed.password or parsed.fragment or not parsed.hostname:
        # 终止 validate_url 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("invalid_endpoint")
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 保存 loopback 的阶段状态，供 validate_url 后续判断与输出复用
        loopback = ipaddress.ip_address(parsed.hostname).is_loopback
    # 捕获此处列出的异常，按该分支的规则处理失败
    except ValueError:
        # 保存 loopback 的阶段状态，供 validate_url 后续判断与输出复用
        loopback = parsed.hostname == "localhost"
    # 用 parsed.scheme、loopback 守住此处前置约束，不满足合法路径时立即拒绝继续
    if parsed.scheme != "https" and not (parsed.scheme == "http" and loopback):
        # 终止 validate_url 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("https_required_except_loopback")
    # 将 value 交还调用方，作为 validate_url 的处理结果
    return value


# 定义函数 http_json，接收 url, payload
def http_json(url: str, *, payload: dict | None = None) -> dict:
    # 保存 body 的阶段状态，供 http_json 后续判断与输出复用
    body = json.dumps(payload).encode() if payload is not None else None
    # 经 Request 取得 request，供 http_json 后续步骤使用
    request = Request(validate_url(url), data=body, headers={"Content-Type": "application/json"})
    # 经 build_opener 取得 opener，供 http_json 后续步骤使用
    opener = build_opener(ProxyHandler({}), NoRedirect())
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 经 opener.open 取得 response，供 http_json 后续步骤使用
        response = opener.open(request, timeout=5)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except HTTPError as exc:
        # A DB outage can make readiness 503 while independent audit counts remain valid.
        if payload is not None or exc.code != 503:
            # 终止 http_json 此条失败路径，将异常交给调用方决定后续处理
            raise
        # 保存 response 的阶段状态，供 http_json 后续判断与输出复用
        response = exc
    # 把资源使用限定在 response 内，退出时交还上下文管理器收尾
    with response:
        # 保存 data 的本次读取快照，后续校验以同一份输入为准
        data = response.read(65537)
        # 用 len、data 守住此处前置约束，不满足合法路径时立即拒绝继续
        if len(data) > 65536:
            # 终止 http_json 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("response_too_large")
        return json.loads(data) if payload is None else {}  # POST requires HTTP 2xx, not a special body.


# 定义函数 private_path，接收 path
def private_path(path: Path) -> None:
    # 经 path.lstat 取得 info，供 private_path 后续步骤使用
    info = path.lstat()
    # 用 stat.S_ISLNK、info.st_mode 守住此处前置约束，不满足合法路径时立即拒绝继续
    if stat.S_ISLNK(info.st_mode) or info.st_mode & 0o077:
        # 终止 private_path 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("private_path_required")


# 定义函数 save_state，接收 directory, state
def save_state(directory: Path, state: dict) -> None:
    # 经 json.dumps(…).encode 取得 encoded，供 save_state 后续步骤使用
    encoded = json.dumps(state, sort_keys=True).encode()
    # 用 MAX_BYTES、len、encoded 守住此处前置约束，不满足合法路径时立即拒绝继续
    if len(encoded) > MAX_BYTES:
        # 终止 save_state 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("checkpoint_capacity_exhausted")
    # 保存 temporary 的阶段状态，供 save_state 后续判断与输出复用
    temporary = directory / "checkpoint.tmp"
    # 经 os.open 取得 descriptor，供 save_state 后续步骤使用
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    # 把资源使用限定在 os.fdopen(descriptor, 'wb') 内，退出时交还上下文管理器收尾
    with os.fdopen(descriptor, "wb") as stream:
        # 通过 stream.write 交付 save_state 的输出，使调用方或后续步骤取得结果
        stream.write(encoded)
        # 调用 stream.flush 执行其约定操作
        stream.flush()
        # 调用 os.fsync 完成 save_state 此阶段的边界操作
        os.fsync(stream.fileno())
    # 调用 os.replace 完成 save_state 此阶段的边界操作
    os.replace(temporary, directory / "checkpoint.json")
    # 经 os.open 取得 descriptor，供 save_state 后续步骤使用
    descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 调用 os.fsync 完成 save_state 此阶段的边界操作
        os.fsync(descriptor)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 os.close 的资源收尾，避免 save_state 结束后继续占用该资源
        os.close(descriptor)


# 定义函数 load_state，接收 directory
def load_state(directory: Path) -> dict:
    # 保存 target 的阶段状态，供 load_state 后续判断与输出复用
    target = directory / "checkpoint.json"
    # 根据 target.exists 识别可提前完成的路径，避免继续执行后续步骤
    if not target.exists():
        # 将 此分支约定的值 交还调用方，作为 load_state 的处理结果
        return {"format": "audit-alerts/v1", "targets": {}, "pending": [], "overflow_count": 0}
    # 调用 private_path 完成 load_state 此阶段的边界操作
    private_path(target)
    # 用 target.stat(…).st_size、MAX_BYTES、target.stat 守住此处前置约束，不满足合法路径时立即拒绝继续
    if target.stat().st_size > MAX_BYTES:
        # 终止 load_state 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("checkpoint_capacity_exhausted")
    # 恢复 state 的结构化输入，后续逻辑只处理解析后的数据形状
    state: dict = json.loads(target.read_text())
    # 用 state.get、isinstance、list 守住此处前置约束，不满足合法路径时立即拒绝继续
    if state.get("format") != "audit-alerts/v1" or not isinstance(state.get("pending"), list):
        # 终止 load_state 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("checkpoint_invalid_preserve_for_recovery")
    # 用 MAX_PENDING、len、isinstance、dict、state 守住此处前置约束，不满足合法路径时立即拒绝继续
    if len(state["pending"]) > MAX_PENDING or not isinstance(state.get("targets"), dict):
        # 终止 load_state 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("checkpoint_invalid_preserve_for_recovery")
    # 将 state 交还调用方，作为 load_state 的处理结果
    return state


# 定义函数 checkpoint_lock，接收 directory
@contextmanager
def checkpoint_lock(directory: Path):
    # 调用 directory.mkdir 完成 checkpoint_lock 此阶段的边界操作
    directory.mkdir(mode=0o700, exist_ok=True)
    # 调用 private_path 完成 checkpoint_lock 此阶段的边界操作
    private_path(directory)
    # 经 os.open 取得 parent，供 checkpoint_lock 后续步骤使用
    parent = os.open(directory.parent, os.O_RDONLY | os.O_DIRECTORY)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 调用 os.fsync 完成 checkpoint_lock 此阶段的边界操作
        os.fsync(parent)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 os.close 的资源收尾，避免 checkpoint_lock 结束后继续占用该资源
        os.close(parent)
    # 经 os.open 取得 descriptor，供 checkpoint_lock 后续步骤使用
    descriptor = os.open(directory / "adapter.lock", os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 调用 fcntl.flock 完成 checkpoint_lock 此阶段的边界操作
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        # 向调用方逐项交付 空值
        yield
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 os.close 的资源收尾，避免 checkpoint_lock 结束后继续占用该资源
        os.close(descriptor)


# 定义函数 sample，接收 url
def sample(url: str) -> dict:
    # 保存 data 的阶段状态，供 sample 后续判断与输出复用
    data = http_json(url)["data"]
    # 保存 audit 的阶段状态，供 sample 后续判断与输出复用
    audit = data["audit_recording"]
    # 保存 state 的阶段状态，供 sample 后续判断与输出复用
    state = audit["recording"]
    # 用 state 守住此处前置约束，不满足合法路径时立即拒绝继续
    if state not in {"database", "spool", "unavailable", "unknown"}:
        # 终止 sample 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("unknown_recording_state")
    # 按此处筛选与映射规则准备 counts，限定后续处理的数据范围
    counts = {
        key: value
        for key, value in audit.get("counts", {}).items()
        if key in COUNTERS and isinstance(value, int) and not isinstance(value, bool) and value >= 0
    }
    # No tenant/request IDs, gap samples, URLs, credentials or model data cross this boundary.
    return {
        "recording": state,
        "instance_id": str(data.get("instance_id", "unknown"))[:128],
        "producer_instance_id": str(audit.get("producer_instance_id", data.get("instance_id", "unknown")))[:128],
        "counts": counts,
        "observed_at": time.time(),
    }


# 定义函数 enqueue，接收 state, name, current, condition, now, reminder
def enqueue(state: dict, name: str, current: dict, condition: str, now: float, *, reminder: bool) -> bool:
    # 依据 MAX_PENDING、len、state 区分处理路径，保证 enqueue 只执行适用分支
    if len(state["pending"]) >= MAX_PENDING:
        # 推进 state['overflow_count'] 的累计状态，让后续判定包含本轮处理结果
        state["overflow_count"] += 1
        # 调用 notice 完成 enqueue 此阶段的边界操作
        notice("audit.alert.queue_full", target=name, overflow_count=state["overflow_count"])
        # 将 此分支约定的值 交还调用方，作为 enqueue 的处理结果
        return False
    # A single pending reminder for a target is enough during a receiver outage.
    if reminder and any(
        item["payload"]["target"] == name and item["payload"]["kind"] == "reminder" for item in state["pending"]
    ):
        # 将 此分支约定的值 交还调用方，作为 enqueue 的处理结果
        return True
    # 经 state[索引].get 取得 previous，供 enqueue 后续步骤使用
    previous = state["targets"].get(name, {})
    # 保存 since 的阶段状态，供 enqueue 后续判断与输出复用
    since = (
        previous.get("incident_since")
        or (previous.get("last_incident_since") if condition == "database" else None)
        or now
    )
    # 为 enqueue 固定 payload 的成员与顺序，后续处理以此集合为边界
    payload = {
        "schema_version": 1,
        "event_id": uuid4().hex,
        "target": name,
        "instance_id": current["instance_id"],
        "producer_instance_id": current["producer_instance_id"],
        "condition": condition,
        "severity": "critical"
        if condition in {"unavailable", "probe_unavailable", "gap_detected", "counter_reset"}
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else "warning",
        "kind": "recovered" if condition == "database" else "reminder" if reminder else "opened",
        "started_at": since,
        "observed_at": now,
        "duration_seconds": max(0, now - since),
        "counts": current["counts"],
        "recording": current["recording"],
    }
    # 依据 condition 区分处理路径，保证 enqueue 只执行适用分支
    if condition == "database":
        # 保存 payload['severity'] 的阶段状态，供 enqueue 后续判断与输出复用
        payload["severity"] = "info"
    # 通过 state[索引].append 维护 enqueue 的阶段集合，使后续成员处理基于最新状态
    state["pending"].append({"payload": payload, "attempts": 0, "next_at": now})
    # 将 此分支约定的值 交还调用方，作为 enqueue 的处理结果
    return True


# 定义函数 poll，接收 config, directory, send, now
def poll(config: dict, directory: Path, *, send: bool = False, now: float | None = None) -> dict:
    # 保存 now 的阶段状态，供 poll 后续判断与输出复用
    now = time.time() if now is None else now
    # 在 checkpoint_lock(directory) 的协调范围内处理共享状态，避免未受控的并发交错
    with checkpoint_lock(directory):
        # 经 load_state 取得 state，供 poll 后续步骤使用
        state = load_state(directory)
        # 逐轮处理 config，使 poll 按声明的范围推进
        for target in config["targets"]:
            # 保存 name 的阶段状态，供 poll 后续判断与输出复用
            name = target["name"]
            # 经 state[索引].get 取得 previous，供 poll 后续步骤使用
            previous = state["targets"].get(name, {})
            # 经 previous.get 取得 gap_pending，供 poll 后续步骤使用
            gap_pending = previous.get("gap_pending", False)
            # 经 previous.get 取得 reset_pending，供 poll 后续步骤使用
            reset_pending = previous.get("reset_pending", False)
            # 经 previous.get 取得 watermark，供 poll 后续步骤使用
            watermark = previous.get("gap_watermark", 0)
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 经 sample 取得 current，供 poll 后续步骤使用
                current = sample(target["url"])
                # 保存 condition 的阶段状态，供 poll 后续判断与输出复用
                condition = current["recording"]
                # 经 current[索引].get 取得 gaps，供 poll 后续步骤使用
                gaps = current["counts"].get("gaps", 0)
                # 保存 same_producer 的阶段状态，供 poll 后续判断与输出复用
                same_producer = current["producer_instance_id"] == previous.get("producer_instance_id")
                # 保存 reset 的阶段状态，供 poll 后续判断与输出复用
                reset = same_producer and gaps < previous.get("counts", {}).get("gaps", 0)
                # Preserve an observed but rate-limited old generation before its
                # counters are replaced. Identity changes are a distinct source,
                # not permission to erase earlier loss evidence.
                if (not same_producer or reset) and (gap_pending or reset_pending):
                    # 依据 enqueue、state、name、previous、now 区分处理路径，保证 poll 只执行适用分支
                    if not enqueue(
                        state, name, previous, "gap_detected" if gap_pending else "counter_reset", now, reminder=False
                    ):
                        # 跳过本轮剩余步骤，继续处理下一个循环成员
                        continue
                    # 保存 gap_pending, reset_pending 的阶段状态，供 poll 后续判断与输出复用
                    gap_pending = reset_pending = False
                    # 为 poll 固定 previous 的成员与顺序，后续处理以此集合为边界
                    previous = {
                        **previous,
                        "gap_pending": False,
                        "reset_pending": False,
                        "gap_watermark": previous.get("counts", {}).get("gaps", 0),
                    }
                    # 保存 state['targets'][name] 的阶段状态，供 poll 后续判断与输出复用
                    state["targets"][name] = previous
                # 依据 reset、same_producer 区分处理路径，保证 poll 只执行适用分支
                if not same_producer or reset:
                    # 保存 watermark 的阶段状态，供 poll 后续判断与输出复用
                    watermark = 0
                # 保存 reset_pending 的阶段状态，供 poll 后续判断与输出复用
                reset_pending = reset_pending or reset
                # 保存 gap_pending 的阶段状态，供 poll 后续判断与输出复用
                gap_pending = gap_pending or gaps > watermark
                # 依据 gap_pending、condition 区分处理路径，保证 poll 只执行适用分支
                if gap_pending and condition != "unavailable":
                    # 保存 condition 的阶段状态，供 poll 后续判断与输出复用
                    condition = "gap_detected"
                # 依据 reset_pending、condition 区分处理路径，保证 poll 只执行适用分支
                elif reset_pending and condition != "unavailable":
                    # 保存 condition 的阶段状态，供 poll 后续判断与输出复用
                    condition = "counter_reset"
            # 捕获此处列出的异常，按该分支的规则处理失败
            except Exception as exc:
                # 为 poll 固定 current 的成员与顺序，后续处理以此集合为边界
                current = {
                    "recording": "unknown",
                    "instance_id": previous.get("instance_id", "unknown"),
                    "producer_instance_id": previous.get("producer_instance_id", "unknown"),
                    "counts": previous.get("counts", {}),
                    "observed_at": now,
                }
                # 保存 condition 的阶段状态，供 poll 后续判断与输出复用
                condition = "probe_unavailable"
                # 调用 notice 完成 poll 此阶段的边界操作
                notice("audit.alert.probe_failed", target=name, cause=type(exc).__name__)
            # 经 previous.get 取得 announced，供 poll 后续步骤使用
            announced = previous.get("announced", previous.get("condition"))
            # 保存 changed 的阶段状态，供 poll 后续判断与输出复用
            changed = condition != announced
            # 经 dict 取得 notice_times，供 poll 后续步骤使用
            notice_times = dict(previous.get("notice_times", {}))
            # 依据 current、previous.get 区分处理路径，保证 poll 只执行适用分支
            if current["producer_instance_id"] != previous.get("producer_instance_id"):
                notice_times = {}  # A new producer has independent notification limits.
            # 保存 reminder 的阶段状态，供 poll 后续判断与输出复用
            reminder = (
                not changed
                and condition != "database"
                and now - previous.get("last_queued", 0) >= config.get("reminder_seconds", 300)
            )
            # 依据 gap_pending、reset_pending 区分处理路径，保证 poll 只执行适用分支
            if gap_pending or reset_pending:
                reminder = False  # New loss evidence must not merge into an older queued reminder.
            # 保存 notify 的阶段状态，供 poll 后续判断与输出复用
            notify = (
                (changed and (condition != "database" or bool(previous))) or reminder or gap_pending or reset_pending
            ) and (now - notice_times.get(condition, float("-inf")) >= 60)
            # 依据 notify、enqueue、state、name、current 区分处理路径，保证 poll 只执行适用分支
            if notify and not enqueue(state, name, current, condition, now, reminder=reminder):
                continue  # Never advance observed state when queue capacity denied its transition.
            # 依据 notify 区分处理路径，保证 poll 只执行适用分支
            if notify:
                # 保存 notice_times[condition] 的阶段状态，供 poll 后续判断与输出复用
                notice_times[condition] = now
                # 经 current[索引].get 取得 watermark，供 poll 后续步骤使用
                watermark = current["counts"].get("gaps", 0)
                # 保存 gap_pending, reset_pending 的阶段状态，供 poll 后续判断与输出复用
                gap_pending = reset_pending = False
            # 为 poll 固定 state['targets'][name] 的成员与顺序，后续处理以此集合为边界
            state["targets"][name] = {
                **current,
                "condition": condition,
                "incident_since": None if condition == "database" else previous.get("incident_since") or now,
                "last_incident_since": previous.get("incident_since") or previous.get("last_incident_since"),
                "last_queued": now if notify else previous.get("last_queued", 0),
                "announced": condition if notify or not previous else announced,
                "notice_times": notice_times,
                "gap_watermark": watermark,
                "gap_pending": gap_pending,
                "reset_pending": reset_pending,
            }
        save_state(directory, state)  # Persist identity and payload before any external side effect.
        # 依据 send 区分处理路径，保证 poll 只执行适用分支
        if not send:
            # 调用 notice 完成 poll 此阶段的边界操作
            notice("audit.alert.observe_only", pending=len(state["pending"]))
            # 将 state 交还调用方，作为 poll 的处理结果
            return state
        # 经 validate_url 取得 webhook，供 poll 后续步骤使用
        webhook = validate_url(os.environ[config["webhook_url_env"]])
        # 经 set 取得 blocked，供 poll 后续步骤使用
        blocked = set()
        # 逐轮处理 list、state，使 poll 按声明的范围推进
        for item in list(state["pending"]):
            # 保存 name 的阶段状态，供 poll 后续判断与输出复用
            name = item["payload"]["target"]
            # 依据 name、blocked 区分处理路径，保证 poll 只执行适用分支
            if name in blocked:
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            blocked.add(name)  # At most one attempt per target per poll, preserving lifecycle order.
            # 依据 now、item 区分处理路径，保证 poll 只执行适用分支
            if item["next_at"] > now:
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 调用 http_json 完成 poll 此阶段的边界操作
                http_json(webhook, payload=item["payload"])
            # 捕获此处列出的异常，按该分支的规则处理失败
            except Exception as exc:
                # 推进 item['attempts'] 的累计状态，让后续判定包含本轮处理结果
                item["attempts"] += 1
                # 保存 item['next_at'] 的阶段状态，供 poll 后续判断与输出复用
                item["next_at"] = now + min(3600, 30 * 2 ** min(item["attempts"] - 1, 7))
                # 调用 notice 完成 poll 此阶段的边界操作
                notice(
                    "audit.alert.delivery_failed",
                    event_id=item["payload"]["event_id"],
                    cause=type(exc).__name__,
                    attempts=item["attempts"],
                    next_at=item["next_at"],
                )
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 通过 state[索引].remove 维护 poll 的阶段集合，使后续成员处理基于最新状态
                state["pending"].remove(item)
                # 调用 notice 完成 poll 此阶段的边界操作
                notice("audit.alert.receiver_accepted", event_id=item["payload"]["event_id"])
            # 调用 save_state 完成 poll 此阶段的边界操作
            save_state(directory, state)
        # 将 state 交还调用方，作为 poll 的处理结果
        return state


# 定义函数 read_config，接收 path
def read_config(path: Path) -> dict:
    # 调用 private_path 完成 read_config 此阶段的边界操作
    private_path(path)
    # 恢复 config 的结构化输入，后续逻辑只处理解析后的数据形状
    config: dict = json.loads(path.read_text())
    # 经 config.get 取得 targets，供 read_config 后续步骤使用
    targets = config.get("targets", [])
    # 用 len、targets、target 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not 1 <= len(targets) <= 64 or len({target["name"] for target in targets}) != len(targets):
        # 终止 read_config 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("one_to_64_unique_targets_required")
    # 逐轮处理 targets，使 read_config 按声明的范围推进
    for target in targets:
        # 用 re.fullmatch、target 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", target["name"]):
            # 终止 read_config 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("invalid_target_name")
        # 调用 validate_url 完成 read_config 此阶段的边界操作
        validate_url(target["url"])
    # 用 config.get 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not 60 <= config.get("reminder_seconds", 300) <= 86400:
        # 终止 read_config 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("invalid_reminder_seconds")
    # 将 config 交还调用方，作为 read_config 的处理结果
    return config


# 定义函数 main，封装此处处理步骤
def main() -> int:
    # 经 argparse.ArgumentParser 取得 parser，供 main 后续步骤使用
    parser = argparse.ArgumentParser(description=__doc__)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--config", type=Path, required=True)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--state-directory", type=Path, required=True)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--send", action="store_true", help="Explicitly enable configured webhook delivery")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--once", action="store_true")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--interval", type=int, default=15)
    # 经 parser.parse_args 取得 args，供 main 后续步骤使用
    args = parser.parse_args()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 经 read_config 取得 config，供 main 后续步骤使用
        config = read_config(args.config)
        # 用 args.interval 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not 5 <= args.interval <= 3600:
            # 终止 main 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("invalid_poll_interval")
        # 逐轮处理 此处限定的输入，使 main 按声明的范围推进
        while True:
            # 经 poll 取得 result，供 main 后续步骤使用
            result = poll(config, args.state_directory, send=args.send)
            # 根据 args.once 识别可提前完成的路径，避免继续执行后续步骤
            if args.once:
                # 将 args.send、result 交还调用方，作为 main 的处理结果
                return 1 if args.send and result["pending"] else 0
            # 调用 time.sleep 完成 main 此阶段的边界操作
            time.sleep(args.interval)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (Exception, KeyboardInterrupt) as exc:
        # 调用 notice 完成 main 此阶段的边界操作
        notice("audit.alert.adapter_stopped", cause=type(exc).__name__)
        # 将 此分支约定的值 交还调用方，作为 main 的处理结果
        return 2


# 用 __name__ 守住此处前置约束，不满足合法路径时立即拒绝继续
if __name__ == "__main__":
    # 终止 audit_recording_alerts 此条失败路径，将异常交给调用方决定后续处理
    raise SystemExit(main())
