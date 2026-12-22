"""Database integration for local inference probes, discovery, and tests.

本地推理探测、模型发现与连通测试的数据库集成层。

与上游代理路径不同：本地推理直接访问企业内网/受控端点，需结合网络策略
与适配器配置做 SSRF 防护，并将探测结果、模型绑定写回供应账户表。
"""

# 模块说明：实现 local_inference_service 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Any, cast 依赖，使 local_inference_service 使用标准接口完成其职责
from typing import Any, cast

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import CursorResult

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.supply.local_inference_runtime，避免在本模块复制其规则
from app.domains.supply.local_inference_runtime import (
    LOCAL_PROVIDER_TYPES,
    ControlledHttpClient,
    LocalInferenceAdapter,
    LocalInferenceError,
    NetworkPolicySnapshot,
)

# 复用共享边界 app.domains.supply.model_discovery，避免在本模块复制其规则
from app.domains.supply.model_discovery import record_account_discovery

# 复用共享边界 app.domains.supply.model_identity，避免在本模块复制其规则
from app.domains.supply.model_identity import binding_endpoint_identity

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import (
    AccountPoolMembership,
    LocalInferenceModelSync,
    LocalInferenceNetworkPolicy,
    Provider,
    ProviderAccount,
)

# 复用共享边界 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel, ProviderModel

# 复用共享边界 app.domains.supply.provider_credentials，避免在本模块复制其规则
from app.domains.supply.provider_credentials import provider_account_headers

# 复用共享边界 app.utils.task_lease，避免在本模块复制其规则
from app.utils.task_lease import LeaseLostError

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_naive_now as _now


# 业务意图：根据账户与供应商配置构建 LocalInferenceAdapter。
async def adapter_for_account(
    db: AsyncSession,
    account: ProviderAccount,
    *,
    client: ControlledHttpClient | None = None,
) -> tuple[Provider, LocalInferenceAdapter]:
    """根据账户与供应商配置构建 LocalInferenceAdapter。

    解析 endpoint、网络策略、凭证 Header，组装受控 HTTP 客户端。

    Args:
        db: 数据库会话。
        account: 本地推理账户。
        client: 可选注入的受控 HTTP 客户端（测试用）。

    Returns:
        LocalInferenceAdapter 实例。

    Raises:
        LocalInferenceError: 供应商/网络策略缺失或配置非法。
    """
    # 调用 scalar 获取 provider，供后续业务分支继续处理。
    provider = await db.scalar(
        select(Provider).where(
            Provider.id == account.provider_id,
            Provider.scope_key == account.scope_key,
        )
    )
    # 账户必须关联登记的本地推理 provider，否则不能使用本地适配器协议。
    if provider is None or provider.provider_type not in LOCAL_PROVIDER_TYPES:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise LocalInferenceError("LOCAL_PROTOCOL_MISMATCH", "账号不属于本地推理 Provider", status_code=409)
    # provider 停用时立即拒绝，避免停用节点继续被探测或调用。
    if provider.status != "active":
        # 显式终止当前流程并向上层传递可识别的错误。
        raise LocalInferenceError("LOCAL_PROVIDER_DISABLED", "本地推理 Provider 已停用", status_code=409)
    # 账户手动状态必须启用，停用节点不进入网络请求阶段。
    if account.manual_status != "enabled":
        # 显式终止当前流程并向上层传递可识别的错误。
        raise LocalInferenceError("LOCAL_ACCOUNT_DISABLED", "本地推理节点已停用", status_code=409)
    # 没有网络策略时无法证明 endpoint 安全，拒绝构造适配器。
    if account.network_policy_id is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise LocalInferenceError("LOCAL_ENDPOINT_NOT_ALLOWED", "账号未绑定网络策略", status_code=409)
    # 调用 scalar 获取 policy，供后续业务分支继续处理。
    policy = await db.scalar(
        select(LocalInferenceNetworkPolicy).where(
            LocalInferenceNetworkPolicy.id == account.network_policy_id,
            LocalInferenceNetworkPolicy.scope_key == account.scope_key,
            LocalInferenceNetworkPolicy.status == "active",
        )
    )
    # 只接受同 scope 且 active 的策略，防止复用其他企业的网络授权。
    if policy is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise LocalInferenceError("LOCAL_ENDPOINT_NOT_ALLOWED", "账号网络策略不可用", status_code=409)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 凭据服务负责解密并生成安全 Header；此处不读取明文秘密。
        headers = await provider_account_headers(db, account)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError:
        # 凭据解密/绑定失败统一映射为认证错误。
        raise LocalInferenceError("LOCAL_AUTH_FAILED", "账号凭据不可用", status_code=401) from None
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return provider, LocalInferenceAdapter(
        provider.provider_type,
        str(account.base_url or ""),
        NetworkPolicySnapshot.from_model(policy),
        config=provider.adapter_config or {},
        client=client,
        headers=headers,
        timeout_ms=provider.request_timeout_ms,
    )


# 业务意图：对账户执行健康探测并回写 last_probe_* 字段。
async def probe_account(
    db: AsyncSession,
    account: ProviderAccount,
    *,
    client: ControlledHttpClient | None = None,
    claim_token: str | None = None,
    commit_result: bool = True,
) -> dict[str, Any]:
    """对账户执行健康探测并回写 last_probe_* 字段。

    Args:
        db: 数据库会话。
        account: 目标账户。
        client: 可选 HTTP 客户端。

    Returns:
        探测结果字典（status/latency 等）。
    """
    # 带 claim 时先确认 owner 和过期时间仍匹配，防止旧 worker 写入探测结果。
    if claim_token is not None:
        # 调用 scalar 获取 owned，供后续业务分支继续处理。
        owned = await db.scalar(
            select(ProviderAccount.id).where(
                ProviderAccount.id == account.id,
                ProviderAccount.probe_claim_token == claim_token,
                ProviderAccount.probe_claim_expires_at > _now(),
            )
        )
        # 查询不到有效 claim 表示租约已丢失，立即结束并阻止后续网络调用。
        if owned is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LeaseLostError("local probe claim is no longer owned")
    # 调用 adapter_for_account 获取 (_provider, adapter)，供后续业务分支继续处理。
    _provider, adapter = await adapter_for_account(db, account, client=client)
    # 准备 (account_id, scope_key)，作为当前流程的中间状态或输出数据。
    account_id, scope_key = account.id, account.scope_key
    # 调用 rollback 完成当前阶段的外部交互或状态处理。
    await db.rollback()
    # 调用 probe 获取 result，供后续业务分支继续处理。
    result: dict[str, Any] = await adapter.probe()
    # 准备 conditions，作为当前流程的中间状态或输出数据。
    conditions = [
        ProviderAccount.id == account_id,
        ProviderAccount.scope_key == scope_key,
    ]
    # 定时 worker 使用带 owner 条件的原子更新；手动探测走普通 ORM 更新分支。
    if claim_token is not None:
        # 调用 execute 获取 changed，供后续业务分支继续处理。
        changed = await db.execute(
            update(ProviderAccount)
            .where(
                *conditions,
                ProviderAccount.probe_claim_token == claim_token,
                ProviderAccount.probe_claim_expires_at > _now(),
            )
            .values(
                last_probe_status=str(result["status"]),
                last_probe_at=_now(),
                last_probe_latency_ms=result.get("latency_ms"),
                last_probe_code=str(result["diagnostic_code"]),
                last_probe_message=str(result["safe_message"])[:255],
                probe_claim_token=None,
                probe_claim_expires_at=None,
                version=ProviderAccount.version + 1,
            )
            .execution_options(synchronize_session=False)
        )
        # 必须恰好更新当前 claim 的一行，否则说明租约在响应期间已过期/易主。
        if cast(CursorResult, changed).rowcount != 1:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LeaseLostError("local probe result no longer owns its claim")
        # 调用方要求提交时才提交；批处理会把结果与其他写入一起提交。
        if commit_result:
            # 调用 commit 完成当前阶段的外部交互或状态处理。
            await db.commit()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return result
    # 调用 scalar 获取 current，供后续业务分支继续处理。
    current = await db.scalar(select(ProviderAccount).where(*conditions))
    # 手动探测可能在请求期间删除账户；找不到时只返回结果，不创建新行。
    if current is not None:
        # 调用 str 获取 current.last_probe_status，供后续业务分支继续处理。
        current.last_probe_status = str(result["status"])
        # 调用 _now 获取 current.last_probe_at，供后续业务分支继续处理。
        current.last_probe_at = _now()
        # 调用 get 获取 current.last_probe_latency_ms，供后续业务分支继续处理。
        current.last_probe_latency_ms = result.get("latency_ms")
        # 调用 str 获取 current.last_probe_code，供后续业务分支继续处理。
        current.last_probe_code = str(result["diagnostic_code"])
        # 准备 current.last_probe_message，作为当前流程的中间状态或输出数据。
        current.last_probe_message = str(result["safe_message"])[:255]
        # 准备 current.version，作为当前流程的中间状态或输出数据。
        current.version += 1
        # commit_result=False 由调用方负责事务边界，避免中间提交破坏批量一致性。
        if commit_result:
            # 调用 commit 完成当前阶段的外部交互或状态处理。
            await db.commit()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result


# 业务意图：发现账户可用模型并 upsert 绑定关系。
async def sync_account_models(
    db: AsyncSession,
    account: ProviderAccount,
    *,
    client: ControlledHttpClient | None = None,
    task_claim: tuple[int, str] | None = None,
) -> dict[str, int]:
    """Record positive account-level discovery without inferring collection membership."""
    # 冻结实际发现身份，释放读事务后才进行远端请求。
    provider, adapter = await adapter_for_account(db, account, client=client)
    # 为 sync_account_models 固定 (provider_id, account_id) 的成员与顺序，后续处理以此集合为边界
    provider_id, account_id = provider.id, account.id
    # 经 binding_endpoint_identity 取得 observed_identity，供 sync_account_models 后续步骤使用
    observed_identity = binding_endpoint_identity(account, provider)
    # 回滚事务，撤销尚未提交的数据库变更
    await db.rollback()
    # 异步调用完成后保留 discovered，供 sync_account_models 后续步骤使用
    discovered = await adapter.discover_models()
    # 任务所有权与端点身份均需再次确认，不能把旧端点结果写到新账号配置。
    if task_claim is not None:
        # 等待 lock_model_sync_claim 完成 sync_account_models 此阶段的边界操作
        await lock_model_sync_claim(db, *task_claim)
    # 异步调用完成后保留 refreshed_provider，供 sync_account_models 后续步骤使用
    refreshed_provider = await db.scalar(
        select(Provider).where(Provider.id == provider_id).with_for_update().execution_options(populate_existing=True)
    )
    # 异步调用完成后保留 refreshed_account，供 sync_account_models 后续步骤使用
    refreshed_account = await db.scalar(
        select(ProviderAccount)
        .where(ProviderAccount.id == account_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    # 用 refreshed_provider、refreshed_account、observed_identity、binding_e… 守住此处前置约束，不满足合法路径时立即拒绝继续
    if (
        refreshed_provider is None
        or refreshed_account is None
        or binding_endpoint_identity(refreshed_account, refreshed_provider) != observed_identity
    ):
        # 终止 sync_account_models 此条失败路径，将异常交给调用方决定后续处理
        raise LocalInferenceError("LOCAL_MODEL_NOT_AVAILABLE", "模型发现期间账号身份已变化", status_code=409)
    # 为 sync_account_models 固定 (provider, account) 的成员与顺序，后续处理以此集合为边界
    provider, account = refreshed_provider, refreshed_account
    # 经 _now 取得 now，供 sync_account_models 后续步骤使用
    now = _now()
    # 按此处筛选与映射规则准备 remote_ids，限定后续处理的数据范围
    remote_ids = {item["remote_model_id"] for item in discovered}
    # 经 list 取得 models，供 sync_account_models 后续步骤使用
    models = list(
        (
            await db.scalars(
                select(ProviderModel).where(
                    ProviderModel.provider_id == provider_id, ProviderModel.model_name.in_(remote_ids)
                )
            )
        ).all()
    )
    # 按此处筛选与映射规则准备 by_name，限定后续处理的数据范围
    by_name = {row.model_name: row for row in models}
    # 保存 created, updated 的阶段状态，供 sync_account_models 后续判断与输出复用
    created = updated = 0
    # 目录仅聚合展示；不把同名模型合并事实转化成集合授权。
    for item in discovered:
        # 保存 remote_id 的阶段状态，供 sync_account_models 后续判断与输出复用
        remote_id = item["remote_model_id"]
        # 经 by_name.get 取得 model，供 sync_account_models 后续步骤使用
        model = by_name.get(remote_id)
        # 依据 model 区分处理路径，保证 sync_account_models 只执行适用分支
        if model is None:
            # 经 ProviderModel 取得 model，供 sync_account_models 后续步骤使用
            model = ProviderModel(provider_id=provider_id, model_name=remote_id, is_active=True)
            # 通过 db.add 维护 sync_account_models 的阶段集合，使后续成员处理基于最新状态
            db.add(model)
            # 保存 by_name[remote_id] 的阶段状态，供 sync_account_models 后续判断与输出复用
            by_name[remote_id] = model
            # 推进 created 的累计状态，让后续判定包含本轮处理结果
            created += 1
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 推进 updated 的累计状态，让后续判定包含本轮处理结果
            updated += 1
        # 保存 model.display_name 的阶段状态，供 sync_account_models 后续判断与输出复用
        model.display_name = item["display_name"]
        # 经 item.get 取得 model.model_metadata，供 sync_account_models 后续步骤使用
        model.model_metadata = item.get("metadata")
        # 保存 model.last_synced_at 的阶段状态，供 sync_account_models 后续判断与输出复用
        model.last_synced_at = now
        # 保存 model.availability_status 的阶段状态，供 sync_account_models 后续判断与输出复用
        model.availability_status = "available"
    # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
    await db.flush()
    # 公网、本地推理共用发现状态机，重复发现保留人工停用，缺失列表不代表撤权。
    await record_account_discovery(db, account, list(by_name.values()), now)
    # 经 list 取得 bindings，供 sync_account_models 后续步骤使用
    bindings = list(
        (
            await db.scalars(select(ProviderAccountModel).where(ProviderAccountModel.provider_account_id == account_id))
        ).all()
    )
    # 按此处筛选与映射规则准备 facts，限定后续处理的数据范围
    facts = {item["remote_model_id"]: item for item in discovered}
    # 逐轮处理 bindings，使 sync_account_models 按声明的范围推进
    for binding in bindings:
        # 依据 binding.remote_model_id、facts 区分处理路径，保证 sync_account_models 只执行适用分支
        if binding.remote_model_id in facts:
            # 经 facts[索引].get 取得 binding.capabilities，供 sync_account_models 后续步骤使用
            binding.capabilities = facts[binding.remote_model_id].get("capabilities")
            # 经 facts[索引].get 取得 binding.remote_metadata，供 sync_account_models 后续步骤使用
            binding.remote_metadata = facts[binding.remote_model_id].get("metadata")
    # 经 sum 取得 pending，供 sync_account_models 后续步骤使用
    pending = sum(not binding.is_active for binding in bindings if binding.remote_model_id in remote_ids)
    # 提交事务，使本次数据库变更生效
    await db.commit()
    # 将 created、updated、pending、len、discovered 交还调用方，作为 sync_account_models 的处理结果
    return {"discovered": len(discovered), "created": created, "updated": updated, "missing": 0, "unmapped": pending}


# 业务意图：按同步任务的 target_type 解析需要同步的账户列表。
async def sync_target_accounts(db: AsyncSession, task: LocalInferenceModelSync) -> list[ProviderAccount]:
    """按同步任务的 target_type 解析需要同步的账户列表。

    支持 account / provider / pool 三类目标；仅返回启用且供应商 active 的账户。

    Args:
        db: 数据库会话。
        task: LocalInferenceModelSync 任务。

    Returns:
        ProviderAccount 列表。
    """
    # 准备 conditions，作为当前流程的中间状态或输出数据。
    conditions = [
        ProviderAccount.scope_key == task.scope_key,
        ProviderAccount.manual_status == "enabled",
    ]
    # 调用 join 获取 statement，供后续业务分支继续处理。
    statement = select(ProviderAccount).join(
        Provider,
        (Provider.id == ProviderAccount.provider_id) & (Provider.scope_key == ProviderAccount.provider_scope_key),
    )
    # 调用 append 完成当前阶段的外部交互或状态处理。
    conditions.append(Provider.status == "active")
    # target_type 决定按单账户、provider 或 pool 追加筛选和连接。
    if task.target_type == "account":
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(ProviderAccount.id == task.target_id)
    # 根据 task.target_type == 'provider' 选择对应业务分支。
    elif task.target_type == "provider":
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(ProviderAccount.provider_id == task.target_id)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # pool 目标通过 membership 连接，并要求成员属于任务 scope 且已启用。
        statement = statement.join(
            AccountPoolMembership,
            AccountPoolMembership.account_id == ProviderAccount.id,
        )
        # 调用 extend 完成当前阶段的外部交互或状态处理。
        conditions.extend(
            [
                AccountPoolMembership.pool_id == task.target_id,
                AccountPoolMembership.scope_key == task.scope_key,
                AccountPoolMembership.enabled.is_(True),
            ]
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return list((await db.execute(statement.where(*conditions).order_by(ProviderAccount.id))).scalars().all())


# 业务意图：执行整单模型同步任务并汇总成功/失败状态。
async def process_model_sync(
    db: AsyncSession,
    task: LocalInferenceModelSync,
    *,
    client: ControlledHttpClient | None = None,
    commit_result: bool = True,
    claim_token: str | None = None,
) -> LocalInferenceModelSync:
    """执行整单模型同步任务并汇总成功/失败状态。

    逐账户同步；单账户 LocalInferenceError 记入 failures 并 rollback 该账户事务影响。
    最终状态 completed/partial/failed。

    Args:
        db: 数据库会话。
        task: 同步任务行。
        client: 可选 HTTP 客户端。

    Returns:
        更新后的任务行。
    """
    # 准备 task_id，作为当前流程的中间状态或输出数据。
    task_id = task.id
    # 准备 task_claim，作为当前流程的中间状态或输出数据。
    task_claim = (task_id, claim_token) if claim_token is not None else None
    # worker claim 存在时先锁任务，普通调用则直接按 target_type 查询账户。
    if task_claim is not None:
        # 调用 lock_model_sync_claim 完成当前阶段的外部交互或状态处理。
        await lock_model_sync_claim(db, *task_claim)
    # 调用 sync_target_accounts 获取 accounts，供后续业务分支继续处理。
    accounts = await sync_target_accounts(db, task)
    # 准备 targets，作为当前流程的中间状态或输出数据。
    targets = [(account.id, account.scope_key) for account in accounts]
    # worker 模式在远程 I/O 前提交已领取状态，让租约心跳能够独立续期。
    if task_claim is not None:
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
    # 准备 totals，作为当前流程的中间状态或输出数据。
    totals = {"discovered": 0, "created": 0, "updated": 0, "missing": 0, "unmapped": 0}
    # 准备 failures，作为当前流程的中间状态或输出数据。
    failures: list[dict[str, Any]] = []
    # 逐账户同步；单账户错误只记录到 failures，并回滚该账户事务后继续其他账户。
    for account_id, scope_key in targets:
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 scalar 获取 account，供后续业务分支继续处理。
            account = await db.scalar(
                select(ProviderAccount).where(
                    ProviderAccount.id == account_id,
                    ProviderAccount.scope_key == scope_key,
                )
            )
            # 账户在任务生成后被删除时记录为单账户失败，不中断整单任务。
            if account is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise LocalInferenceError(
                    "LOCAL_ACCOUNT_NOT_FOUND",
                    "本地推理节点不存在",
                    status_code=404,
                )
            # 有 claim 时把 task claim 传入同步函数，普通调用不使用 fencing。
            if task_claim is None:
                # 调用 sync_account_models 获取 result，供后续业务分支继续处理。
                result = await sync_account_models(db, account, client=client)
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 调用 sync_account_models 获取 result，供后续业务分支继续处理。
                result = await sync_account_models(db, account, client=client, task_claim=task_claim)
            # 累加每个账户的 discovered/created/updated/missing/unmapped 统计。
            for key in totals:
                # 准备 totals[key]，作为当前流程的中间状态或输出数据。
                totals[key] += result[key]
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except LocalInferenceError as exc:
            # 领域错误只影响当前账户；回滚未提交模型写入后继续下一账户。
            failures.append({"account_id": account_id, "error_code": exc.code})
            # 调用 rollback 完成当前阶段的外部交互或状态处理。
            await db.rollback()
    # 准备 current，作为当前流程的中间状态或输出数据。
    current = (
        await lock_model_sync_claim(db, *task_claim)
        if task_claim is not None
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else await db.get(LocalInferenceModelSync, task_id)
    )
    # 任务行被删除或 claim 已丢失时不能写最终状态，直接结束并交给 worker 处理。
    if current is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError("local inference sync task disappeared")
    # 调用 _now 获取 current.finished_at，供后续业务分支继续处理。
    current.finished_at = _now()
    # 准备 current.discovered_count，作为当前流程的中间状态或输出数据。
    current.discovered_count = totals["discovered"]
    # 准备 current.created_count，作为当前流程的中间状态或输出数据。
    current.created_count = totals["created"]
    # 准备 current.updated_count，作为当前流程的中间状态或输出数据。
    current.updated_count = totals["updated"]
    # 准备 current.missing_count，作为当前流程的中间状态或输出数据。
    current.missing_count = totals["missing"]
    # 准备 current.unmapped_count，作为当前流程的中间状态或输出数据。
    current.unmapped_count = totals["unmapped"]
    # 调用 len 获取 current.failed_count，供后续业务分支继续处理。
    current.failed_count = len(failures)
    # 准备 current.result_summary，作为当前流程的中间状态或输出数据。
    current.result_summary = {"accounts": len(targets), "failures": failures}
    # 有失败但至少发现部分模型时标记 partial；有失败或无目标时标记 failed；否则 completed。
    if failures and totals["discovered"]:
        # 准备 current.status，作为当前流程的中间状态或输出数据。
        current.status = "partial"
        # 准备 current.error_code，作为当前流程的中间状态或输出数据。
        current.error_code = "LOCAL_MODEL_SYNC_PARTIAL"
        # 准备 current.safe_message，作为当前流程的中间状态或输出数据。
        current.safe_message = "部分节点模型同步失败"
    # 根据 failures or not accounts 选择对应业务分支。
    elif failures or not accounts:
        # 准备 current.status，作为当前流程的中间状态或输出数据。
        current.status = "failed"
        # 准备 current.error_code，作为当前流程的中间状态或输出数据。
        current.error_code = "LOCAL_MODEL_SYNC_FAILED"
        # 准备 current.safe_message，作为当前流程的中间状态或输出数据。
        current.safe_message = "模型同步失败"
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 准备 current.status，作为当前流程的中间状态或输出数据。
        current.status = "completed"
        # 准备 current.error_code，作为当前流程的中间状态或输出数据。
        current.error_code = None
        # 准备 current.safe_message，作为当前流程的中间状态或输出数据。
        current.safe_message = "模型同步完成"
    # 准备 current.version，作为当前流程的中间状态或输出数据。
    current.version += 1
    # worker claim 在任务结束时清空，使其他 worker 不会继续续租已完成任务。
    if claim_token is not None:
        # 准备 current.claim_token，作为当前流程的中间状态或输出数据。
        current.claim_token = None
        # 准备 current.claim_expires_at，作为当前流程的中间状态或输出数据。
        current.claim_expires_at = None
    # commit_result=False 供 worker 把完成状态与审计日志放入同一事务。
    if commit_result:
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return current


# 业务意图：在写模型和完成任务的事务内栅栏式校验同步 claim。
async def lock_model_sync_claim(db: AsyncSession, task_id: int, token: str) -> LocalInferenceModelSync:
    """在写模型和完成任务的事务内栅栏式校验同步 claim。"""
    # 调用 scalar 获取 current，供后续业务分支继续处理。
    current = await db.scalar(
        select(LocalInferenceModelSync)
        .where(
            LocalInferenceModelSync.id == task_id,
            LocalInferenceModelSync.status == "running",
            LocalInferenceModelSync.claim_token == token,
            LocalInferenceModelSync.claim_expires_at > _now(),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    # 只有 running、token 匹配且未过期的任务才可继续写入。
    if current is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise LeaseLostError("local model sync claim expired or was replaced")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return current


# 业务意图：为资源池挑选一个可用于连通测试的健康账户。
async def pool_test_account(
    db: AsyncSession,
    *,
    pool_id: int,
    scope_key: str,
    binding_id: int | None = None,
) -> ProviderAccount | None:
    """为资源池挑选一个可用于连通测试的健康账户。

    优先 priority_override / priority，要求最近探测 healthy 或 degraded。

    Args:
        db: 数据库会话。
        pool_id: 池 ID。
        scope_key: 作用域键。

    Returns:
        账户或 None。
    """
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return (
        await db.execute(
            select(ProviderAccount)
            .join(AccountPoolMembership, AccountPoolMembership.account_id == ProviderAccount.id)
            .join(
                Provider,
                (Provider.id == ProviderAccount.provider_id)
                & (Provider.scope_key == ProviderAccount.provider_scope_key),
            )
            .where(
                AccountPoolMembership.pool_id == pool_id,
                AccountPoolMembership.scope_key == scope_key,
                AccountPoolMembership.enabled.is_(True),
                ProviderAccount.scope_key == scope_key,
                # 显式绑定选择限定真实账号，混池测试不能先任选不支持的成员。
                *(
                    [
                        ProviderAccount.id.in_(
                            select(ProviderAccountModel.provider_account_id).where(
                                ProviderAccountModel.id == binding_id
                            )
                        )
                    ]
                    if binding_id is not None
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else []
                ),
                ProviderAccount.manual_status == "enabled",
                Provider.status == "active",
                ProviderAccount.last_probe_status.in_(("healthy", "degraded")),
            )
            .order_by(
                AccountPoolMembership.priority_override.is_(None),
                AccountPoolMembership.priority_override,
                ProviderAccount.priority,
                ProviderAccount.id,
            )
            .limit(1)
        )
    ).scalar_one_or_none()


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "adapter_for_account",
    "pool_test_account",
    "probe_account",
    "process_model_sync",
    "sync_account_models",
    "sync_target_accounts",
]
