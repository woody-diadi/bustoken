"""云检测 DNS 的线程隔离、校验边界与取消；只使用受控解析和内存响应。"""

# 事件闸门验证先后关系，超时仅防止回归时挂死，不测吞吐或运行耗时。
import asyncio

# 装配 ThreadPoolExecutor 依赖，使 test_content_safety_dns 使用标准接口完成其职责
from concurrent.futures import ThreadPoolExecutor

# 装配 socket 依赖，使 test_content_safety_dns 使用标准接口完成其职责
import socket

# 装配 threading 依赖，使 test_content_safety_dns 使用标准接口完成其职责
import threading

# 装配 SimpleNamespace 依赖，使 test_content_safety_dns 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_content_safety_dns 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_content_safety_dns 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_content_safety_dns 使用标准接口完成其职责
import pytest

# 复用真实 provider 决策入口及合成配置，数据库与实际网络均不参与。
from app.domains.integrations import content_safety as safety

# 复用真实实现 app.domains.integrations.content_safety_evidence，避免在本模块复制其规则
from app.domains.integrations.content_safety_evidence import DetectionEvidence

# 复用真实实现 test.unit.test_be08_content_safety_workflows，避免在本模块复制其规则
from test.unit.test_be08_content_safety_workflows import policy

# 复用真实实现 test.unit.test_content_safety_http_pool，避免在本模块复制其规则
from test.unit.test_content_safety_http_pool import decide

# 复用真实实现 test.unit.test_content_safety_provider_evidence，避免在本模块复制其规则
from test.unit.test_content_safety_provider_evidence import cloud_config


@pytest.fixture
def provider_io(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """隔离 HTTP 与凭据读取，同时保留真实端点校验和证据处理。"""
    # 任意意外网络派发都记录在内存替身中，不访问部署环境。
    post = AsyncMock(return_value=httpx.Response(200, json={"decision": "allow"}))
    # 为 provider_io 准备 post.return_value.request 场景数据
    post.return_value.request = httpx.Request("POST", "https://safety.example.test/review")
    # 为 provider_io 准备 secret 场景数据
    secret = AsyncMock(return_value="synthetic-secret")
    # 为 provider_io 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(safety, "get_content_safety_client", lambda: SimpleNamespace(post=post))
    # 为 provider_io 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(safety, "read_configuration_secret", secret)
    # 为 provider_io 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(safety.settings, "CONTENT_SAFETY_ALLOWED_HOSTS", "safety.example.test")
    # 为 provider_io 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(safety.settings, "CONTENT_SAFETY_ALLOW_PRIVATE_HOSTS", False)
    # 将 SimpleNamespace、post、secret 交还调用方，作为 provider_io 的处理结果
    return SimpleNamespace(post=post, secret=secret)


@pytest.mark.parametrize("failure_mode", ["allow", "block"])
@pytest.mark.parametrize(
    "endpoint,hosts,addresses,private,error",
    [
        ("https://safety.example.test/7", "safety.example.test", ["8.8.8.8"], False, None),
        ("https://safety.example.test/7", "safety.example.test", ["127.0.0.1"], False, "host_unsafe"),
        ("https://safety.example.test/7", "safety.example.test", ["::1"], False, "host_unsafe"),
        ("https://safety.example.test/7", "safety.example.test", ["8.8.8.8", "127.0.0.1"], False, "host_unsafe"),
        ("https://safety.example.test/7", "safety.example.test", None, False, "host_unresolvable"),
        ("http://safety.example.test/7", "safety.example.test", [], False, "endpoint_invalid"),
        ("https://user:secret@safety.example.test/7", "safety.example.test", [], False, "endpoint_invalid"),
        ("https://safety.example.test/7", "", [], False, "host_not_allowed"),
        ("https://safety.example.test/7", "safety.example.test", ["127.0.0.1"], True, None),
    ],
)
async def test_dns_keeps_endpoint_rejections_and_evidence(
    monkeypatch: pytest.MonkeyPatch,
    provider_io: SimpleNamespace,
    failure_mode: str,
    endpoint: str,
    hosts: str,
    addresses: list[str] | None,
    private: bool,
    error: str | None,
) -> None:
    """线程卸载不改变地址准入、失败策略、错误证据或 HTTP 派发顺序。"""
    # 对可解析地址保留真实 IP 安全分类；配置拒绝不得进入 DNS。
    dns_calls: list[str] = []

    def resolve(host: str, *_args: Any, **_kwargs: Any) -> list[Any]:
        """提供有限地址集合或解析失败，禁止实际查询。"""
        # 配置校验应先于解析；错误信息不能泄露到审计。
        dns_calls.append(host)
        # 用 addresses 守住此处前置约束，不满足合法路径时立即拒绝继续
        if addresses is None:
            # 终止 resolve 此条失败路径，将异常交给调用方决定后续处理
            raise socket.gaierror("synthetic-private-dns-detail")
        # 核对 addresses 满足 resolve 的预期契约
        assert addresses, "invalid endpoint reached DNS"
        # 将 address、addresses 交还调用方，作为 resolve 的处理结果
        return [(0, 0, 0, "", (address, 443)) for address in addresses]

    # 使用真实凭据分支，确认任何端点拒绝都发生在取密钥之前。
    config, evidence = cloud_config(), DetectionEvidence()
    # 为 dns_keeps_endpoint_rejections_and_evidence 准备 config.public_config 场景数据
    config.public_config = {"endpoint": endpoint}
    # 为 dns_keeps_endpoint_rejections_and_evidence 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(safety.socket, "getaddrinfo", resolve)
    # 为 dns_keeps_endpoint_rejections_and_evidence 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(safety.settings, "CONTENT_SAFETY_ALLOWED_HOSTS", hosts)
    # 为 dns_keeps_endpoint_rejections_and_evidence 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(safety.settings, "CONTENT_SAFETY_ALLOW_PRIVATE_HOSTS", private)
    # 保留 result 的实际执行结果，供 dns_keeps_endpoint_rejections_and_evidence 核对行为
    result = await decide(config=config, policy=policy(cloud_failure_mode=failure_mode), evidence=evidence)
    # 错误仍交由同一失败策略解释，校验成功才允许读取凭据和请求检测。
    if error:
        # 核对 result、failure_mode 满足 dns_keeps_endpoint_rejections_and_evidence 的预期契约
        assert result == {
            "decision": "error",
            "error_code": "content_provider_unavailable",
            "failure_mode": failure_mode,
        }
        # 核对 error、evidence.attempts 满足 dns_keeps_endpoint_rejections_and_evidence 的预期契约
        assert evidence.attempts[0]["error"]["code"] == f"content_provider_{error}"
        # 核对 evidence.attempts 满足 dns_keeps_endpoint_rejections_and_evidence 的预期契约
        assert evidence.attempts[0]["status"] == "error"
        # 核对 dns_keeps_endpoint_rejections_and_evidence 的调用或失败契约，防止仅返回成功而漏验副作用
        provider_io.secret.assert_not_awaited()
        # 核对 dns_keeps_endpoint_rejections_and_evidence 的调用或失败契约，防止仅返回成功而漏验副作用
        provider_io.post.assert_not_awaited()
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 result 满足 dns_keeps_endpoint_rejections_and_evidence 的预期契约
        assert result == {"decision": "allow"}
        # 核对 evidence.attempts 满足 dns_keeps_endpoint_rejections_and_evidence 的预期契约
        assert evidence.attempts[0]["status"] == "success"
        # 核对 dns_keeps_endpoint_rejections_and_evidence 的调用或失败契约，防止仅返回成功而漏验副作用
        provider_io.secret.assert_awaited_once()
        # 核对 dns_keeps_endpoint_rejections_and_evidence 的调用或失败契约，防止仅返回成功而漏验副作用
        provider_io.post.assert_awaited_once()
    # 每个合法端点仍独立解析，HTTPS、凭据或白名单拒绝则无需解析。
    assert len(dns_calls) == int(addresses is None or bool(addresses))


async def test_waiting_dns_allows_other_calls_and_keeps_io_on_loop(
    monkeypatch: pytest.MonkeyPatch, provider_io: SimpleNamespace
) -> None:
    """慢解析期间另一个检测可完成，凭据与 HTTP 仍由事件循环线程处理。"""
    # 第一条解析等待测试释放；第二条调用完成是可调度性的功能证据。
    loop = asyncio.get_running_loop()
    # 为 waiting_dns_allows_other_calls_and_keeps_io_on_loop 准备 loop_thread 场景数据
    loop_thread = threading.get_ident()
    # 为 waiting_dns_allows_other_calls_and_keeps_io_on_loop 准备 (entered, release) 场景数据
    entered, release = asyncio.Event(), threading.Event()
    # 为 waiting_dns_allows_other_calls_and_keeps_io_on_loop 准备 dns_threads 场景数据
    dns_threads: list[int] = []

    def resolve(*_args: Any, **_kwargs: Any) -> list[Any]:
        """仅暂停首个解析，不依赖性能阈值断言。"""
        # 旧实现会在此阻塞循环；线程身份断言可直接识别该回归。
        dns_threads.append(threading.get_ident())
        # 核对 loop_thread、threading.get_ident 满足 resolve 的预期契约
        assert threading.get_ident() != loop_thread
        # 依据 len、dns_threads 区分处理路径，保证 resolve 只执行适用分支
        if len(dns_threads) == 1:
            # 调用 loop.call_soon_threadsafe 完成 resolve 此阶段的边界操作
            loop.call_soon_threadsafe(entered.set)
            # 核对 release.wait 满足 resolve 的预期契约
            assert release.wait(5), "test did not release DNS"
        # 将 此分支约定的值 交还调用方，作为 resolve 的处理结果
        return [(0, 0, 0, "", ("8.8.8.8", 443))]

    async def secret(*_args: Any, **_kwargs: Any) -> str:
        """数据库相关凭据读取不得跟随 DNS 移入线程。"""
        # 真实异步依赖仍在调用方所属循环上执行。
        assert threading.get_ident() == loop_thread
        # 将 此分支约定的值 交还调用方，作为 secret 的处理结果
        return "synthetic-secret"

    async def post(*_args: Any, **_kwargs: Any) -> httpx.Response:
        """共享 HTTP 客户端仍由事件循环拥有。"""
        # 重用夹具的内存响应，不创建任何套接字。
        assert threading.get_ident() == loop_thread
        # 将 provider_io.post.return_value 交还调用方，作为 post 的处理结果
        return provider_io.post.return_value

    # 保留每次端点校验，并观察后续 I/O 所在线程。
    monkeypatch.setattr(safety.socket, "getaddrinfo", resolve)
    # 为 waiting_dns_allows_other_calls_and_keeps_io_on_loop 准备 (provider_io.secret.side_effect, provider_io.post.side… …
    provider_io.secret.side_effect, provider_io.post.side_effect = secret, post
    # 为 waiting_dns_allows_other_calls_and_keeps_io_on_loop 准备 held 场景数据
    held = asyncio.create_task(decide(config=cloud_config()))
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 asyncio.wait_for 完成 test_waiting_dns_allows_other_calls_and_keeps_io_on_loop 此阶段的边界操作
        await asyncio.wait_for(entered.wait(), 2)
        # 核对 asyncio.wait_for、decide、cloud_config 满足 waiting_dns_allows_other_calls_and_keeps_io_on_loop 的预期契约
        assert await asyncio.wait_for(decide(config=cloud_config()), 2) == {"decision": "allow"}
        # 核对 held.done 满足 waiting_dns_allows_other_calls_and_keeps_io_on_loop 的预期契约
        assert not held.done()
        # 核对 len、dns_threads 满足 waiting_dns_allows_other_calls_and_keeps_io_on_loop 的预期契约
        assert len(dns_threads) == 2
        # 调用 release.set 完成 test_waiting_dns_allows_other_calls_and_keeps_io_on_loop 此阶段的边界操作
        release.set()
        # 核对 asyncio.wait_for、held 满足 waiting_dns_allows_other_calls_and_keeps_io_on_loop 的预期契约
        assert await asyncio.wait_for(held, 2) == {"decision": "allow"}
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 失败也解除系统调用替身，避免线程遗留到下一个用例。
        release.set()
        # 调用 held.cancel 完成 test_waiting_dns_allows_other_calls_and_keeps_io_on_loop 此阶段的边界操作
        held.cancel()
        # 等待 asyncio.gather 完成 test_waiting_dns_allows_other_calls_and_keeps_io_on_loop 此阶段的边界操作
        await asyncio.gather(held, return_exceptions=True)


@pytest.mark.parametrize("late_failure", [False, True])
async def test_cancel_during_dns_never_reads_secret_or_sends_http(
    monkeypatch: pytest.MonkeyPatch, provider_io: SimpleNamespace, late_failure: bool
) -> None:
    """取消立即传播；解析在线程里稍后成功或失败都不能继续业务请求。"""
    # 取消无法杀死系统 DNS，使用完成闸门确认其收尾后仍无派发。
    loop = asyncio.get_running_loop()
    # 为 cancel_during_dns_never_reads_secret_or_sends_http 准备 (entered, finished, release) 场景数据
    entered, finished, release = asyncio.Event(), asyncio.Event(), threading.Event()

    def resolve(*_args: Any, **_kwargs: Any) -> list[Any]:
        """请求取消后再完成解析，覆盖已运行线程的尾部行为。"""
        # 显式释放线程，所有截止时间只保护用例不会永久等待。
        loop.call_soon_threadsafe(entered.set)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 核对 release.wait 满足 resolve 的预期契约
            assert release.wait(5), "test did not release DNS"
            # 用 late_failure 守住此处前置约束，不满足合法路径时立即拒绝继续
            if late_failure:
                # 终止 resolve 此条失败路径，将异常交给调用方决定后续处理
                raise socket.gaierror("synthetic late DNS failure")
            # 将 此分支约定的值 交还调用方，作为 resolve 的处理结果
            return [(0, 0, 0, "", ("8.8.8.8", 443))]
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 调用 loop.call_soon_threadsafe 完成 resolve 此阶段的边界操作
            loop.call_soon_threadsafe(finished.set)

    # 启用凭据读取分支，证明取消不会仅跳过 HTTP 而仍占用数据库。
    monkeypatch.setattr(safety.socket, "getaddrinfo", resolve)
    # 为 cancel_during_dns_never_reads_secret_or_sends_http 准备 held 场景数据
    held = asyncio.create_task(decide(config=cloud_config()))
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 asyncio.wait_for 完成 test_cancel_during_dns_never_reads_secret_or_sends_http 此阶段的边界操作
        await asyncio.wait_for(entered.wait(), 2)
        # 调用 held.cancel 完成 test_cancel_during_dns_never_reads_secret_or_sends_http 此阶段的边界操作
        held.cancel()
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 cancel_during_dns_never_reads_secret_or_sends_http 通过
        with pytest.raises(asyncio.CancelledError):
            # 等待 asyncio.wait_for 完成 test_cancel_during_dns_never_reads_secret_or_sends_http 此阶段的边界操作
            await asyncio.wait_for(held, 2)
        # 核对 release.is_set 满足 cancel_during_dns_never_reads_secret_or_sends_http 的预期契约
        assert not release.is_set()
        # 调用 release.set 完成 test_cancel_during_dns_never_reads_secret_or_sends_http 此阶段的边界操作
        release.set()
        # 等待 asyncio.wait_for 完成 test_cancel_during_dns_never_reads_secret_or_sends_http 此阶段的边界操作
        await asyncio.wait_for(finished.wait(), 2)
        # 让 executor 的完成回调运行，确认不会恢复已取消的 provider 协程。
        await asyncio.sleep(0)
        # 核对 cancel_during_dns_never_reads_secret_or_sends_http 的调用或失败契约，防止仅返回成功而漏验副作用
        provider_io.secret.assert_not_awaited()
        # 核对 cancel_during_dns_never_reads_secret_or_sends_http 的调用或失败契约，防止仅返回成功而漏验副作用
        provider_io.post.assert_not_awaited()
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 先解锁工作线程，再回收调用任务，避免错误分支留下阻塞线程。
        release.set()
        # 调用 held.cancel 完成 test_cancel_during_dns_never_reads_secret_or_sends_http 此阶段的边界操作
        held.cancel()
        # 等待 asyncio.gather 完成 test_cancel_during_dns_never_reads_secret_or_sends_http 此阶段的边界操作
        await asyncio.gather(held, return_exceptions=True)


async def test_cancel_queued_dns_and_reuse_executor(
    monkeypatch: pytest.MonkeyPatch, provider_io: SimpleNamespace
) -> None:
    """线程池满时排队不阻塞循环，取消排队项后下一次调用仍能执行。"""
    # 用一个线程确定性制造排队，不通过大量请求或压测占满共享池。
    loop = asyncio.get_running_loop()
    # 为 cancel_queued_dns_and_reuse_executor 准备 original_submit 场景数据
    original_submit = loop.run_in_executor
    # 为 cancel_queued_dns_and_reuse_executor 准备 (entered, queued, release) 场景数据
    entered, queued, release = asyncio.Event(), asyncio.Event(), threading.Event()
    # 为 cancel_queued_dns_and_reuse_executor 准备 dns_calls 场景数据
    dns_calls: list[str] = []
    # 为 cancel_queued_dns_and_reuse_executor 准备 submitted 场景数据
    submitted = 0
    # 把资源使用限定在 ThreadPoolExecutor(max_workers=1) 内，退出时交还上下文管理器收尾
    with ThreadPoolExecutor(max_workers=1) as executor:

        def submit(_executor: Any, function: Any, *args: Any) -> asyncio.Future[Any]:
            """仅在本用例把默认 executor 提交重定向到单线程池。"""
            # 第二次提交尚在队列中时唤醒测试，避免依赖调度延时猜测。
            nonlocal submitted
            # 保留 result 的实际执行结果，供 submit 核对行为
            result = original_submit(executor, function, *args)
            # 推进 submitted 的累计状态，让后续判定包含本轮处理结果
            submitted += 1
            # 依据 submitted 区分处理路径，保证 submit 只执行适用分支
            if submitted == 2:
                # 调用 queued.set 完成 submit 此阶段的边界操作
                queued.set()
            # 将 result 交还调用方，作为 submit 的处理结果
            return result

        def resolve(host: str, *_args: Any, **_kwargs: Any) -> list[Any]:
            """首项占住线程，后续已取消的队列项不应执行。"""
            # 完成后保留池用于第三项，验证排队取消不会损坏 executor。
            dns_calls.append(host)
            # 依据 len、dns_calls 区分处理路径，保证 resolve 只执行适用分支
            if len(dns_calls) == 1:
                # 调用 loop.call_soon_threadsafe 完成 resolve 此阶段的边界操作
                loop.call_soon_threadsafe(entered.set)
                # 核对 release.wait 满足 resolve 的预期契约
                assert release.wait(5), "test did not release DNS"
            # 将 此分支约定的值 交还调用方，作为 resolve 的处理结果
            return [(0, 0, 0, "", ("8.8.8.8", 443))]

        # 三次调用足以覆盖占用、排队取消与恢复，不访问真实 DNS。
        monkeypatch.setattr(loop, "run_in_executor", submit)
        # 为 cancel_queued_dns_and_reuse_executor 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(safety.socket, "getaddrinfo", resolve)
        # 为 cancel_queued_dns_and_reuse_executor 准备 held 场景数据
        held = asyncio.create_task(decide())
        # 为 cancel_queued_dns_and_reuse_executor 准备 waiting 场景数据
        waiting = None
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 asyncio.wait_for 完成 test_cancel_queued_dns_and_reuse_executor 此阶段的边界操作
            await asyncio.wait_for(entered.wait(), 2)
            # 为 cancel_queued_dns_and_reuse_executor 准备 waiting 场景数据
            waiting = asyncio.create_task(decide())
            # 等待 asyncio.wait_for 完成 test_cancel_queued_dns_and_reuse_executor 此阶段的边界操作
            await asyncio.wait_for(queued.wait(), 2)
            # 调用 waiting.cancel 完成 test_cancel_queued_dns_and_reuse_executor 此阶段的边界操作
            waiting.cancel()
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 cancel_queued_dns_and_reuse_executor 通过
            with pytest.raises(asyncio.CancelledError):
                # 等待 asyncio.wait_for 完成 test_cancel_queued_dns_and_reuse_executor 此阶段的边界操作
                await asyncio.wait_for(waiting, 2)
            # 核对 len、dns_calls、held.done 满足 cancel_queued_dns_and_reuse_executor 的预期契约
            assert len(dns_calls) == 1 and not held.done()
            # 调用 release.set 完成 test_cancel_queued_dns_and_reuse_executor 此阶段的边界操作
            release.set()
            # 核对 asyncio.wait_for、held 满足 cancel_queued_dns_and_reuse_executor 的预期契约
            assert await asyncio.wait_for(held, 2) == {"decision": "allow"}
            # 核对 asyncio.wait_for、decide 满足 cancel_queued_dns_and_reuse_executor 的预期契约
            assert await asyncio.wait_for(decide(), 2) == {"decision": "allow"}
            # 核对 provider_io.post.await_count、len、dns_calls 满足 cancel_queued_dns_and_reuse_executor 的预期契约
            assert len(dns_calls) == 2 and provider_io.post.await_count == 2
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 解除阻塞并等待所有调用退出，executor 的退出负责回收测试线程。
            release.set()
            # 按此处筛选与映射规则准备 tasks，限定后续处理的数据范围
            tasks = [task for task in (held, waiting) if task is not None]
            # 逐轮处理 tasks，使 test_cancel_queued_dns_and_reuse_executor 按声明的范围推进
            for task in tasks:
                # 调用 task.cancel 完成 test_cancel_queued_dns_and_reuse_executor 此阶段的边界操作
                task.cancel()
            # 等待 asyncio.gather 完成 test_cancel_queued_dns_and_reuse_executor 此阶段的边界操作
            await asyncio.gather(*tasks, return_exceptions=True)
