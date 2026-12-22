"""Disposable process/OOM fixture using real MySQL gateway accounting and recovery."""

# The schema guard rejects production names before importing fixtures or writing any facts.
from __future__ import annotations

# 装配 argparse 依赖，使 r05_recovery_process 使用标准接口完成其职责
import argparse

# 装配 asyncio 依赖，使 r05_recovery_process 使用标准接口完成其职责
import asyncio

# 装配 timedelta 依赖，使 r05_recovery_process 使用标准接口完成其职责
from datetime import timedelta

# 装配 json 依赖，使 r05_recovery_process 使用标准接口完成其职责
import json

# 装配 os 依赖，使 r05_recovery_process 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 r05_recovery_process 使用标准接口完成其职责
from pathlib import Path

# 装配 re 依赖，使 r05_recovery_process 使用标准接口完成其职责
import re

# 装配 sys 依赖，使 r05_recovery_process 使用标准接口完成其职责
import sys

# 装配 SimpleNamespace 依赖，使 r05_recovery_process 使用标准接口完成其职责
from types import SimpleNamespace

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker


def cgroup_directory() -> Path:
    """Require this fixture's bounded cgroup before allowing intentional memory pressure."""
    # A bare process, production unit or unlimited cgroup can never enter the allocation loop.
    if not sys.platform.startswith("linux"):
        # 终止 cgroup_directory 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("OOM acceptance requires Linux cgroup v2")
    # 为 cgroup_directory 准备 entry 场景数据
    entry = next(line[3:] for line in Path("/proc/self/cgroup").read_text().splitlines() if line.startswith("0::"))
    # 为 cgroup_directory 准备 root 场景数据
    root = Path("/sys/fs/cgroup").resolve()
    # 为 cgroup_directory 准备 group 场景数据
    group = (root / entry.lstrip("/")).resolve()
    # 用 group.is_relative_to、root、re.fullmatch、group.name 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not group.is_relative_to(root) or not re.fullmatch(r"bustoken-r05-[0-9a-f]{32}\.service", group.name):
        # 终止 cgroup_directory 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("not an isolated R05 test service")
    # 为 cgroup_directory 准备 maximum 场景数据
    maximum = (group / "memory.max").read_text().strip()
    # 用 maximum.isdigit、int 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not maximum.isdigit() or not 0 < int(maximum) <= 512 * 1024 * 1024:
        # 终止 cgroup_directory 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("test cgroup must have a hard limit of at most 512 MiB")
    # 用 BinOp.read_text(…).strip、BinOp.read_text、group 守住此处前置约束，不满足合法路径时立即拒绝继续
    if (group / "memory.swap.max").read_text().strip() != "0":
        # 终止 cgroup_directory 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("test cgroup swap must be disabled")
    # 将 group 交还调用方，作为 cgroup_directory 的处理结果
    return group


async def run(schema: str, marker: Path, *, oom: bool) -> None:
    """Commit financial evidence, lose the process, then recover idempotently in a new process."""

    # The restarted interpreter exercises the Poller role and both of its distinct gateway jobs.
    # Choose before importing validators/fixtures that initialize application database resources.
    from app.core.service_role import select_process_role

    # 为 run 准备 role 场景数据
    role = select_process_role("poller" if marker.exists() else "gateway")

    # 复用真实实现 tools.validate_mysql_release，避免在本模块复制其规则
    from tools.validate_mysql_release import _require_safe_schema

    # 调用 _require_safe_schema 完成 run 此阶段的边界操作
    _require_safe_schema(schema)
    # 依据 oom 区分处理路径，保证 run 只执行适用分支
    if oom:
        # 调用 cgroup_directory 完成 run 此阶段的边界操作
        cgroup_directory()

    # Register models explicitly because a standalone child does not inherit pytest initialization.
    from app.domains import load_domain_models

    # 调用 load_domain_models 完成 run 此阶段的边界操作
    load_domain_models()

    # 复用真实实现 app.domains.accounting.gateway_fakes，避免在本模块复制其规则
    from app.domains.accounting.gateway_fakes import FakeUpstream

    # 复用真实实现 app.domains.accounting.gateway_production，避免在本模块复制其规则
    from app.domains.accounting.gateway_production import SqlAlchemyGatewayLifecycle

    # 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
    from app.domains.accounting.gateway_runtime import DispatchEvidence, GatewayRecoveryWorker

    # 复用真实实现 app.domains.accounting.gateway_settlement，避免在本模块复制其规则
    from app.domains.accounting.gateway_settlement import GatewaySettlementWorker

    # 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
    from app.domains.accounting.models import GatewayRequest, OutboxEvent, UsageRecord

    # 复用真实实现 app.domains.accounting.normalization，避免在本模块复制其规则
    from app.domains.accounting.normalization import normalize_provider_usage

    # 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
    from app.domains.governance.models import QuotaTransaction

    # 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
    from app.domains.supply.models import AccountWindowReservation, ProviderUsageCapReservation

    # 复用真实实现 test.integration.test_gateway_recovery_mysql，避免在本模块复制其规则
    from test.integration.test_gateway_recovery_mysql import NOW, gateway_case

    # 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
    from test.integration.test_provider_account_creation_mysql import _account_engine

    # 为 run 准备 engine 场景数据
    engine = _account_engine(schema)
    # 为 run 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 依据 marker.exists 区分处理路径，保证 run 只执行适用分支
        if not marker.exists():
            # Stop after the financial commit but before supply settlement, exactly where replay must be safe.
            lifecycle, request, attempt = await gateway_case(sessions)
            # 为 run 准备 evidence 场景数据
            evidence = DispatchEvidence(
                payload={},
                normalization=normalize_provider_usage(
                    {"usage": {"prompt_tokens": 10, "completion_tokens": 5}}, protocol="openai_chat"
                ),
                first_byte_received=True,
                status_code=200,
            )
            # 为 run 准备 (request, attempt) 场景数据
            request, attempt = await lifecycle.persist_attempt_evidence(
                request, attempt, evidence, at=NOW + timedelta(seconds=1)
            )
            # 为 run 准备 (request, attempt, amount) 场景数据
            request, attempt, amount = await lifecycle.account_usage(
                request, attempt, evidence, final_attempt=True, at=NOW
            )
            # 核对 request.status.value 满足 run 的预期契约
            assert request.status.value == "accounting_pending"
            # 为 run 准备 state 场景数据
            state = {
                "request_id": request.request_id,
                "amount": str(amount),
                "original_pid": os.getpid(),
                "original_role": role,
            }
            # 为 run 准备 temporary 场景数据
            temporary = marker.with_suffix(".tmp")
            # 通过 temporary.write_text 交付 run 的输出，使调用方或后续步骤取得结果
            temporary.write_text(json.dumps(state), encoding="utf-8")
            # 调用 temporary.replace 完成 run 此阶段的边界操作
            temporary.replace(marker)
            # 依据 oom 区分处理路径，保证 run 只执行适用分支
            if oom:
                # Touch each page under the checked 512 MiB cgroup; allocation is itself bounded.
                maximum = int((cgroup_directory() / "memory.max").read_text())
                # 为 run 准备 allocations 场景数据
                allocations = []
                # 逐轮处理 range、maximum，使 run 按声明的范围推进
                for _ in range(maximum // (8 * 1024 * 1024) + 8):
                    # 通过 allocations.append 维护 run 的阶段集合，使后续成员处理基于最新状态
                    allocations.append(bytearray(b"x" * (8 * 1024 * 1024)))
                    # 等待 asyncio.sleep 完成 run 此阶段的边界操作
                    await asyncio.sleep(0.02)
                # 终止 run 此条失败路径，将异常交给调用方决定后续处理
                raise RuntimeError("cgroup did not enforce memory.max")
            # Parent owns hard termination in the portable test; no graceful accounting is performed.
            await asyncio.Event().wait()
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:

            # A fresh interpreter loads durable evidence; FakeUpstream must never be called during accounting replay.
            from decimal import Decimal

            # 恢复 state 的结构化输入，后续逻辑只处理解析后的数据形状
            state = json.loads(marker.read_text(encoding="utf-8"))
            # 为 run 准备 upstream 场景数据
            upstream = FakeUpstream()
            # 为 run 准备 lifecycle 场景数据
            lifecycle = SqlAlchemyGatewayLifecycle(sessions, redis=SimpleNamespace())
            # 为 run 准备 worker 场景数据
            worker = GatewayRecoveryWorker(lifecycle, upstream)
            # 为 run 准备 settlement 场景数据
            settlement = GatewaySettlementWorker(lifecycle)
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 run 准备 before 场景数据
                before = await db.scalar(
                    select(GatewayRequest.status).where(GatewayRequest.request_id == state["request_id"])
                )
            # Evidence handoff is owned by gateway-settlement even with the async producer disabled.
            # The recovery job only owns unresolved upstream requests and legacy unclaimed evidence.
            passes = []
            # 逐轮处理 此处限定的输入，使 run 按声明的范围推进
            for minutes in (3, 5):
                # 为 run 准备 recovered 场景数据
                recovered = await worker.run_once(
                    stale_before=NOW + timedelta(minutes=minutes - 1), now=NOW + timedelta(minutes=minutes)
                )
                # 核对 recovered 满足 run 的预期契约
                assert recovered["accounted"] == 0
                # 通过 passes.append 维护 run 的阶段集合，使后续成员处理基于最新状态
                passes.append(await settlement.run_once(now=NOW + timedelta(minutes=minutes)))
            # 为 run 准备 expected 场景数据
            expected = 0 if before == "accounted" else 1
            # 核对 expected、sum、result、passes 满足 run 的预期契约
            assert sum(result["claimed"] for result in passes) == expected
            # 核对 expected、sum、result、passes 满足 run 的预期契约
            assert sum(result["succeeded"] for result in passes) == expected
            # 核对 all、result、passes 满足 run 的预期契约
            assert all(result["retry"] == result["permanent"] == result["lost"] == 0 for result in passes)
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 run 准备 request_id 场景数据
                request_id = state["request_id"]
                # 为 run 准备 row 场景数据
                row = await db.scalar(select(GatewayRequest).where(GatewayRequest.request_id == request_id))
                # 核对 row、row.status、row.accumulated_quota_eq、Decimal、state 满足 run 的预期契约
                assert (
                    row is not None
                    and row.status == "accounted"
                    and row.accumulated_quota_eq == Decimal(state["amount"])
                )
                # 逐轮处理 UsageRecord、QuotaTransaction，使 run 按声明的范围推进
                for model in (UsageRecord, QuotaTransaction):
                    # 核对 db.scalar、select(…).select_from(…).where、model.request_id、reques… 满足 run 的预期契约
                    assert (
                        await db.scalar(select(func.count()).select_from(model).where(model.request_id == request_id))
                        == 1
                    )
                # 为 run 准备 usage 场景数据
                usage = await db.scalar(select(UsageRecord).where(UsageRecord.request_id == request_id))
                # 核对 db.scalar、select(…).select_from(…).where、OutboxEvent.aggregate_i… 满足 run 的预期契约
                assert (
                    await db.scalar(
                        select(func.count()).select_from(OutboxEvent).where(OutboxEvent.aggregate_id == str(usage.id))
                    )
                    == 1
                )
                # 为 run 准备 cap 场景数据
                cap = await db.scalar(
                    select(ProviderUsageCapReservation).where(ProviderUsageCapReservation.request_id == request_id)
                )
                # 为 run 准备 window 场景数据
                window = await db.scalar(
                    select(AccountWindowReservation).where(AccountWindowReservation.request_id == request_id)
                )
                # 核对 cap.status、window.status 满足 run 的预期契约
                assert cap.status == window.status == "settled"
                # 核对 cap.settled_quota_eq、window.confirmed_quota_eq、Decimal、state 满足 run 的预期契约
                assert cap.settled_quota_eq == window.confirmed_quota_eq == Decimal(state["amount"])
            # 核对 upstream.dispatch_calls 满足 run 的预期契约
            assert not upstream.dispatch_calls
            # Recovery result is written only after all accounting and supply invariants hold.
            state.update(recovered_pid=os.getpid(), recovered_role=role, status="accounted_once")
            # 通过 marker.with_suffix(…).write_text 交付 run 的输出，使调用方或后续步骤取得结果
            marker.with_suffix(".result.json").write_text(json.dumps(state), encoding="utf-8")
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 run 结束后继续占用该资源
        await engine.dispose()


# 依据 __name__ 区分处理路径，保证 r05_recovery_process 只执行适用分支
if __name__ == "__main__":
    # This fixture is intentionally separate from all production command-line entry points.
    parser = argparse.ArgumentParser(description=__doc__)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--schema", required=True)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--marker", type=Path, required=True)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--oom", action="store_true")
    # 为 r05_recovery_process 准备 args 场景数据
    args = parser.parse_args()
    # 调用 asyncio.run 完成 r05_recovery_process 此阶段的边界操作
    asyncio.run(run(args.schema, args.marker, oom=args.oom))
