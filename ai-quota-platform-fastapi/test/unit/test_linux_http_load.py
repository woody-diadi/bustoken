"""验证压测分类、恢复和脱敏，测试不访问网络或真实凭据。"""

# 独立 HTTP transport 只模拟工具边界，不替代部署验收。
import argparse

# 装配 asyncio 依赖，使 test_linux_http_load 使用标准接口完成其职责
import asyncio

# 装配 base64 依赖，使 test_linux_http_load 使用标准接口完成其职责
import base64

# 装配 json 依赖，使 test_linux_http_load 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_linux_http_load 使用标准接口完成其职责
from pathlib import Path

# 装配 time 依赖，使 test_linux_http_load 使用标准接口完成其职责
import time

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_linux_http_load 使用标准接口完成其职责
import pytest

# 复用真实实现 tools.linux_http_load，避免在本模块复制其规则
from tools.linux_http_load import Load, classify, percentile


def load_args(tmp_path: Path, **changes: object) -> argparse.Namespace:
    """为生命周期回归提供有界默认参数。"""
    # 个别测试覆盖速率或并发，不依赖命令行环境。
    values = dict(
        mode="capacity",
        max_rps=100,
        enable_preference_writes=False,
        output=tmp_path / "result.json",
        concurrency=[1],
        warmup_seconds=0,
        duration_seconds=0.01,
        recovery_seconds=0,
        write_rps=5,
        enterprise_id=None,
        error_rate=0.01,
        health_failures=3,
    )
    # 通过 values.update 维护 load_args 的阶段集合，使后续成员处理基于最新状态
    values.update(changes)
    # 将 argparse.Namespace、values 交还调用方，作为 load_args 的处理结果
    return argparse.Namespace(**values)


def test_classification_does_not_accept_proxy_errors() -> None:
    """保护拒绝须有明确应用错误码，HTTP 200 业务失败仍失败。"""
    # 代理 503 和无错误码的 429 不得提高预期保护计数。
    assert classify(503, None, "1") == "http_error"
    # 核对 classify 满足 classification_does_not_accept_proxy_errors 的预期契约
    assert classify(429, {"code": 429}) == "http_error"
    # 核对 classify 满足 classification_does_not_accept_proxy_errors 的预期契约
    assert classify(200, {"code": 403}) == "business_error"
    # 核对 classify 满足 classification_does_not_accept_proxy_errors 的预期契约
    assert classify(200, {"code": 200, "data": {}}) == "success"
    # 核对 classify 满足 classification_does_not_accept_proxy_errors 的预期契约
    assert classify(503, {"data": {"error_code": "REQUEST_CAPACITY_EXCEEDED"}}, "1") == "capacity_rejected"
    # 核对 classify 满足 classification_does_not_accept_proxy_errors 的预期契约
    assert classify(429, {"data": {"error_code": "COMMON_RATE_LIMITED"}}) == "rate_limited"
    # 核对 percentile 满足 classification_does_not_accept_proxy_errors 的预期契约
    assert percentile([], 95) is None
    # 核对 percentile、list、range 满足 classification_does_not_accept_proxy_errors 的预期契约
    assert percentile(list(range(1, 101)), 95) == 95


@pytest.mark.asyncio
@pytest.mark.parametrize("original", [None, {"private_original": "must_not_be_logged"}])
async def test_writer_restores_and_report_contains_no_secrets(tmp_path: Path, original: dict | None) -> None:
    """实际执行工具生命周期，验证已有/缺失偏好的不同恢复路径。"""
    # 所有身份与令牌都是本测试的无效合成字符串。
    state = {"value": original}
    # 为 writer_restores_and_report_contains_no_secrets 准备 claims 场景数据
    claims = base64.urlsafe_b64encode(json.dumps({"exp": time.time() + 3600}).encode()).decode().rstrip("=")
    # 为 writer_restores_and_report_contains_no_secrets 准备 token 场景数据
    token = f"synthetic.{claims}.invalid"

    def handler(request: httpx.Request) -> httpx.Response:
        """提供成功登录、普通管理读取及可恢复偏好。"""
        # 依据 request.url.path.endswith 区分处理路径，保证 handler 只执行适用分支
        if request.url.path.endswith("/login"):
            # 为 handler 准备 data 场景数据
            data = {"token": token, "refresh_token": "synthetic-refresh"}
        # 依据 request.url.path.endswith 区分处理路径，保证 handler 只执行适用分支
        elif request.url.path.endswith("/preferences/dashboard"):
            # PUT 修改独立测试状态，DELETE 模拟清除原本不存在的偏好。
            if request.method == "PUT":
                # 恢复 state['value'] 的结构化输入，后续逻辑只处理解析后的数据形状
                state["value"] = json.loads(request.content)
            # 依据 request.method 区分处理路径，保证 handler 只执行适用分支
            elif request.method == "DELETE":
                # 为 handler 准备 state['value'] 场景数据
                state["value"] = None
            # 为 handler 准备 data 场景数据
            data = {"value": state["value"]}
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 为 handler 准备 data 场景数据
            data = {}
        # 将 httpx.Response、data 交还调用方，作为 handler 的处理结果
        return httpx.Response(200, json={"code": 200, "data": data})

    # 用极短负载验证生命周期，不对吞吐作时间敏感断言。
    args = argparse.Namespace(
        mode="capacity",
        max_rps=100,
        enable_preference_writes=True,
        output=tmp_path / "result.json",
        concurrency=[1],
        warmup_seconds=0,
        duration_seconds=0.06,
        recovery_seconds=0,
        write_rps=5,
        enterprise_id=None,
        error_rate=0.01,
        health_failures=3,
    )
    # 把资源使用限定在 httpx.AsyncClient(base_url='https://fixture.inval… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(base_url="https://fixture.invalid", transport=httpx.MockTransport(handler)) as client:
        # 为 writer_restores_and_report_contains_no_secrets 准备 load 场景数据
        load = Load(args, client, client)
        # 等待 load.run 完成 test_writer_restores_and_report_contains_no_secrets 此阶段的边界操作
        await load.run(
            {
                "admin": {"username": "synthetic-admin", "password": "never-log-password"},
                "writer": {"username": "synthetic-writer", "password": "never-log-password"},
            }
        )
    # 报告只记录允许的指标，不能泄露响应或原始偏好内容。
    assert state["value"] == original
    # 核对 load.report 满足 writer_restores_and_report_contains_no_secrets 的预期契约
    assert load.report["cleanup"] == "restored"
    # 保存 text 的本次读取快照，后续校验以同一份输入为准
    text = args.output.read_text(encoding="utf-8")
    # 逐轮处理 token，使 test_writer_restores_and_report_contains_no_secrets 按声明的范围推进
    for secret in (token, "synthetic-refresh", "never-log-password", "must_not_be_logged", "synthetic-admin"):
        # 核对 secret、text 满足 writer_restores_and_report_contains_no_secrets 的预期契约
        assert secret not in text


@pytest.mark.asyncio
@pytest.mark.parametrize("rps,writes", [(10, False), (0.01, False), (100, True)])
async def test_stage_deadline_cuts_off_rate_waiters(tmp_path: Path, rps: float, writes: bool) -> None:
    """十个限速排队者与低速 writer 不能把短阶段拖成长等待。"""
    # 原错误在十并发十 RPS 下会把 0.01 秒阶段拉长到约一秒。
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"code": 200, "data": {}}))
    # 为 stage_deadline_cuts_off_rate_waiters 准备 args 场景数据
    args = load_args(tmp_path, max_rps=rps, enable_preference_writes=writes, write_rps=0.01)
    # 把资源使用限定在 httpx.AsyncClient(base_url='https://fixture.inval… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(base_url="https://fixture.invalid", transport=transport) as client:
        # 为 stage_deadline_cuts_off_rate_waiters 准备 load 场景数据
        load = Load(args, client, client)
        # 等待 asyncio.wait_for 完成 test_stage_deadline_cuts_off_rate_waiters 此阶段的边界操作
        await asyncio.wait_for(load.stage(0 if writes else 10, 0.01, "measurement"), timeout=0.5)
    # 核对 load.report 满足 stage_deadline_cuts_off_rate_waiters 的预期契约
    assert load.report["stages"][0]["elapsed_seconds"] < 0.3


@pytest.mark.asyncio
@pytest.mark.parametrize("readers", [0, 10])
async def test_stop_wakes_rate_and_writer_waiters(tmp_path: Path, readers: int) -> None:
    """阶段未到期时停止事件也必须立即唤醒低速等待者。"""
    # 给足请求预算以触发 writer 间隔，同时把后续全局间隔拉长。
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"code": 200, "data": {}}))
    # 把资源使用限定在 httpx.AsyncClient(base_url='https://fixture.inval… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(base_url="https://fixture.invalid", transport=transport) as client:
        # 为 stop_wakes_rate_and_writer_waiters 准备 load 场景数据
        load = Load(load_args(tmp_path, max_rps=0.01, enable_preference_writes=True, write_rps=0.01), client, client)
        # 为 stop_wakes_rate_and_writer_waiters 准备 stage 场景数据
        stage = asyncio.create_task(load.stage(readers, 60, "measurement"))
        # 等待 asyncio.sleep 完成 test_stop_wakes_rate_and_writer_waiters 此阶段的边界操作
        await asyncio.sleep(0.02)
        # 调用 load.halt 完成 test_stop_wakes_rate_and_writer_waiters 此阶段的边界操作
        load.halt("test_stop")
        # 等待 asyncio.wait_for 完成 test_stop_wakes_rate_and_writer_waiters 此阶段的边界操作
        await asyncio.wait_for(stage, timeout=0.5)
    # 核对 load.report 满足 stop_wakes_rate_and_writer_waiters 的预期契约
    assert load.report["stages"][0]["elapsed_seconds"] < 0.3


@pytest.mark.asyncio
@pytest.mark.parametrize("cancel_at", ["setup_put", "restore_put", "restore_get"])
async def test_cancel_during_preference_io_finishes_restoration(tmp_path: Path, cancel_at: str) -> None:
    """首次取消落在初始写或恢复写/核对读时，必须等其完成并恢复原值。"""
    # 用事件固定取消时点，避免依赖真实网络时序。
    entered, release = asyncio.Event(), asyncio.Event()
    # 为 cancel_during_preference_io_finishes_restoration 准备 original 场景数据
    original = {"layout": "original"}
    # 为 cancel_during_preference_io_finishes_restoration 准备 state 场景数据
    state: dict = {"value": original, "puts": 0, "gets": 0, "cancelled_io": False}
    # 为 cancel_during_preference_io_finishes_restoration 准备 claims 场景数据
    claims = base64.urlsafe_b64encode(json.dumps({"exp": time.time() + 3600}).encode()).decode().rstrip("=")

    async def handler(request: httpx.Request) -> httpx.Response:
        """阻塞指定 I/O，模拟已经发到服务端但尚未返回的请求。"""
        # 依据 request.url.path.endswith 区分处理路径，保证 handler 只执行适用分支
        if request.url.path.endswith("/login"):
            # 为 handler 准备 data 场景数据
            data = {"token": f"synthetic.{claims}.invalid", "refresh_token": "synthetic-refresh"}
        # 依据 request.url.path.endswith 区分处理路径，保证 handler 只执行适用分支
        elif request.url.path.endswith("/preferences/dashboard"):
            # 依据 request.method 区分处理路径，保证 handler 只执行适用分支
            if request.method == "PUT":
                # 推进 state['puts'] 的累计状态，让后续判定包含本轮处理结果
                state["puts"] += 1
                # 为 handler 准备 point 场景数据
                point = "setup_put" if state["puts"] == 1 else "restore_put"
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 推进 state['gets'] 的累计状态，让后续判定包含本轮处理结果
                state["gets"] += 1
                # 为 handler 准备 point 场景数据
                point = "initial_get" if state["gets"] == 1 else "restore_get"
            # 依据 point、cancel_at 区分处理路径，保证 handler 只执行适用分支
            if point == cancel_at:
                # 调用 entered.set 完成 handler 此阶段的边界操作
                entered.set()
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 等待 release.wait 完成 handler 此阶段的边界操作
                    await release.wait()
                # 捕获此处列出的异常，按该分支的规则处理失败
                except asyncio.CancelledError:
                    # 为 handler 准备 state['cancelled_io'] 场景数据
                    state["cancelled_io"] = True
                    # 终止 handler 此条失败路径，将异常交给调用方决定后续处理
                    raise
            # 写入只在阻塞释放后落地，能检测先恢复后晚写入的竞态。
            if request.method == "PUT":
                # 恢复 state['value'] 的结构化输入，后续逻辑只处理解析后的数据形状
                state["value"] = json.loads(request.content)
            # 为 handler 准备 data 场景数据
            data = {"value": state["value"]}
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 为 handler 准备 data 场景数据
            data = {}
        # 将 httpx.Response、data 交还调用方，作为 handler 的处理结果
        return httpx.Response(200, json={"code": 200, "data": data})

    # 把资源使用限定在 httpx.AsyncClient(base_url='https://fixture.inval… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(base_url="https://fixture.invalid", transport=httpx.MockTransport(handler)) as client:
        # 为 cancel_during_preference_io_finishes_restoration 准备 load 场景数据
        load = Load(load_args(tmp_path, enable_preference_writes=True, concurrency=[]), client, client)
        # 为 cancel_during_preference_io_finishes_restoration 准备 run 场景数据
        run = asyncio.create_task(
            load.run(
                {
                    "admin": {"username": "a", "password": "synthetic"},
                    "writer": {"username": "w", "password": "synthetic"},
                }
            )
        )
        # 等待 asyncio.wait_for 完成 test_cancel_during_preference_io_finishes_restoration 此阶段的边界操作
        await asyncio.wait_for(entered.wait(), 1)
        # 调用 run.cancel 完成 test_cancel_during_preference_io_finishes_restoration 此阶段的边界操作
        run.cancel()
        # 等待 asyncio.sleep 完成 test_cancel_during_preference_io_finishes_restoration 此阶段的边界操作
        await asyncio.sleep(0)
        # 核对 run.done 满足 cancel_during_preference_io_finishes_restoration 的预期契约
        assert not run.done()
        # 调用 release.set 完成 test_cancel_during_preference_io_finishes_restoration 此阶段的边界操作
        release.set()
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 cancel_during_preference_io_finishes_restoration 通过
        with pytest.raises(asyncio.CancelledError):
            # 等待 asyncio.wait_for 完成 test_cancel_during_preference_io_finishes_restoration 此阶段的边界操作
            await asyncio.wait_for(run, 1)
    # 验证远端模拟状态、收尾状态与落盘报告三者一致。
    assert not state["cancelled_io"]
    # 核对 original、state 满足 cancel_during_preference_io_finishes_restoration 的预期契约
    assert state["value"] == original
    # 核对 load.report 满足 cancel_during_preference_io_finishes_restoration 的预期契约
    assert load.report["cleanup"] == "restored"
    # 核对 json.loads、load.args.output.read_text 满足 cancel_during_preference_io_finishes_restoration 的预期契约
    assert json.loads(load.args.output.read_text(encoding="utf-8"))["cleanup"] == "restored"
