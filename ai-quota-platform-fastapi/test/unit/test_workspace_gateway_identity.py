"""Remote model identities survive dispatch and stream preparation."""

# 模块说明：实现 test_workspace_gateway_identity 的职责、边界和可观察行为。

# 装配 replace 依赖，使 test_workspace_gateway_identity 使用标准接口完成其职责
from dataclasses import replace

# 装配 pytest 依赖，使 test_workspace_gateway_identity 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting.gateway_fakes，避免在本模块复制其规则
from app.domains.accounting.gateway_fakes import FakeGatewayLifecycle, FakeUpstream

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import GatewayStateMachine

# 复用真实实现 test.unit.test_gateway_state_machine，避免在本模块复制其规则
from test.unit.test_gateway_state_machine import NOW, _admission, _evidence


# 业务意图：Model a persisted account deployment distinct from the client alias.
class AccountNamedLifecycle(FakeGatewayLifecycle):
    """Model a persisted account deployment distinct from the client alias."""

    # 业务意图：Freeze the account name before the network fence.
    async def prepare_attempt(self, command):
        """Freeze the account name before the network fence."""
        # 调用 prepare_attempt 获取 (attempt, replayed)，供后续业务分支继续处理。
        attempt, replayed = await super().prepare_attempt(command)
        # 调用 replace 获取 attempt，供后续业务分支继续处理。
        attempt = replace(attempt, provider_model_name="deployment/account-a")
        # 准备 self.attempts[attempt.request_id, attempt.attempt_no]，作为当前流程的中间状态或输出数据。
        self.attempts[(attempt.request_id, attempt.attempt_no)] = attempt
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return attempt, replayed


# 业务意图：Both real state-machine paths replace the alias without mutating client input.
@pytest.mark.asyncio
@pytest.mark.parametrize("stream", [False, True])
async def test_dispatch_commands_use_frozen_account_name(stream: bool) -> None:
    """Both real state-machine paths replace the alias without mutating client input."""
    # 调用 AccountNamedLifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = AccountNamedLifecycle()
    # 调用 FakeUpstream 获取 upstream，供后续业务分支继续处理。
    upstream = FakeUpstream()
    # 调用 _evidence 获取 upstream.dispatch_result，供后续业务分支继续处理。
    upstream.dispatch_result = _evidence()
    # 调用 GatewayStateMachine 获取 machine，供后续业务分支继续处理。
    machine = GatewayStateMachine(lifecycle, upstream)
    # 调用 admit 获取 (request, _)，供后续业务分支继续处理。
    request, _ = await machine.admit(_admission())
    # 准备 body，作为当前流程的中间状态或输出数据。
    body = {"model": "client-alias", "messages": [{"role": "user", "content": "hi"}]}
    # 根据 stream 选择对应业务分支。
    if stream:
        # 调用 prepare_stream_attempt 获取 (_attempt, command, replayed)，供后续业务分支继续处理。
        _attempt, command, replayed = await machine.prepare_stream_attempt(
            request,
            attempt_no=1,
            outbound_body=body,
            protocol="openai_chat",
            now=NOW,
        )
        # 保证内部不变量成立，避免无效状态继续传播。
        assert not replayed
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 dispatch_attempt 完成当前阶段的外部交互或状态处理。
        await machine.dispatch_attempt(
            request,
            attempt_no=1,
            outbound_body=body,
            protocol="openai_chat",
            final_attempt=True,
            now=NOW,
        )
        # 准备 command，作为当前流程的中间状态或输出数据。
        command = upstream.dispatch_commands[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert command.outbound_body["model"] == "deployment/account-a"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert body["model"] == "client-alias"
