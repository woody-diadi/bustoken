"""Persisted revisions, conflict gates and idempotent configuration receipts."""

# 模块说明：实现 workspace_service 的职责、边界和可观察行为。

# 装配 Any 依赖，使 workspace_service 使用标准接口完成其职责
from typing import Any

# 装配 uuid4 依赖，使 workspace_service 使用标准接口完成其职责
from uuid import uuid4

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 工作区聚合发布也必须进入计费门禁，保持与独立目录及网关准入的锁顺序一致。
from app.domains.accounting.pricing_lock import lock_pricing_configuration

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError, public_model, utc_now

# 复用共享边界 app.domains.supply.workspace_execution，避免在本模块复制其规则
from app.domains.supply.workspace_execution import account_targets, execute_configuration

# 复用共享边界 app.domains.supply.workspace_models，避免在本模块复制其规则
from app.domains.supply.workspace_models import ProviderConfigurationDraft, ProviderConfigurationOperation

# 复用共享边界 app.domains.supply.workspace_pricing，避免在本模块复制其规则
from app.domains.supply.workspace_pricing import parsed_time

# 复用共享边界 app.domains.supply.workspace_query，避免在本模块复制其规则
from app.domains.supply.workspace_query import workspace_state

# 复用共享边界 app.domains.supply.workspace_schemas，避免在本模块复制其规则
from app.domains.supply.workspace_schemas import WorkspaceDraftInput, WorkspacePayload


# 业务意图：Own persisted revisions and idempotent configuration execution.
class ProviderWorkspaceService:
    """Own persisted revisions and idempotent configuration execution."""

    # 业务意图：Bind an authorized provider context.
    def __init__(self, db: AsyncSession, enterprise_id: int, provider_id: int, user_id: int, is_admin: bool) -> None:
        """Bind an authorized provider context."""
        # 准备 (self.db, self.enterprise_id, self.provider_id)，作为当前流程的中间状态或输出数据。
        self.db, self.enterprise_id, self.provider_id = db, enterprise_id, provider_id
        # 准备 (self.user_id, self.is_admin)，作为当前流程的中间状态或输出数据。
        self.user_id, self.is_admin = user_id, is_admin

    # 业务意图：Lock a scoped revision and reject stale editors.
    async def draft(self, draft_id: str, version: int | None = None) -> ProviderConfigurationDraft:
        """Lock a scoped revision and reject stale editors."""
        # 调用 scalar 获取 row，供后续业务分支继续处理。
        row = await self.db.scalar(
            select(ProviderConfigurationDraft)
            .where(
                ProviderConfigurationDraft.id == draft_id,
                ProviderConfigurationDraft.enterprise_id == self.enterprise_id,
                ProviderConfigurationDraft.provider_id == self.provider_id,
            )
            .with_for_update()
        )
        # 根据 row is None 选择对应业务分支。
        if row is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ApiBoundaryError("workspace_not_found", status_code=404)
        # 根据 version is not None and row.version != version 选择对应业务分支。
        if version is not None and row.version != version:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ApiBoundaryError("workspace_stale_preview", status_code=409)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return row

    # 业务意图：Save edits without changing live models or prices.
    async def save(self, body: WorkspaceDraftInput) -> ProviderConfigurationDraft:
        """Save edits without changing live models or prices."""
        # 调用 workspace_state 获取 state，供后续业务分支继续处理。
        state = await workspace_state(self.db, self.provider_id, self.enterprise_id)
        # 调用 account_targets 完成当前阶段的外部交互或状态处理。
        account_targets(state, body.payload)
        # 根据 body.payload.retry_operation_id 选择对应业务分支。
        if body.payload.retry_operation_id:
            # 调用 get 获取 operation，供后续业务分支继续处理。
            operation = await self.db.get(ProviderConfigurationOperation, body.payload.retry_operation_id)
            # 根据 operation is None or operation.enterprise_id != self.enterprise_id 选择对应业务分支。
            if operation is None or operation.enterprise_id != self.enterprise_id:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ApiBoundaryError("workspace_not_found", status_code=404)
            # 调用 draft 完成当前阶段的外部交互或状态处理。
            await self.draft(operation.draft_id)
            # 准备 failed，作为当前流程的中间状态或输出数据。
            failed = {r["account_id"] for r in operation.result["accounts"] if r["status"] == "failed"}
            # 根据 body.payload.all_accounts or not set(body.payload.target_account_ids) <= failed 选择对应业务分支。
            if body.payload.all_accounts or not set(body.payload.target_account_ids) <= failed:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ApiBoundaryError("workspace_account_scope", status_code=409)
            # 准备 original，作为当前流程的中间状态或输出数据。
            original = operation.result["payload"]
            # 调用 model_dump 获取 current，供后续业务分支继续处理。
            current = body.payload.model_dump(mode="json")
            # 准备 ignored，作为当前流程的中间状态或输出数据。
            ignored = {"target_account_ids", "all_accounts", "retry_operation_id"}
            # 根据 {k: v for k, v in current.items() if k not in ignored} != {k: v for k, v in origi… 选择对应业务分支。
            if {k: v for k, v in current.items() if k not in ignored} != {
                k: v for k, v in original.items() if k not in ignored
            }:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ApiBoundaryError("workspace_retry_changed", status_code=409)
        # 根据 body.draft_id 选择对应业务分支。
        if body.draft_id:
            # 根据 body.expected_version is None 选择对应业务分支。
            if body.expected_version is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ApiBoundaryError("workspace_stale_preview", status_code=409)
            # 调用 draft 获取 row，供后续业务分支继续处理。
            row = await self.draft(body.draft_id, body.expected_version)
            # 根据 row.status != 'draft' 选择对应业务分支。
            if row.status != "draft":
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ApiBoundaryError("workspace_stale_preview", status_code=409)
            # 准备 row.version，作为当前流程的中间状态或输出数据。
            row.version += 1
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 ProviderConfigurationDraft 获取 row，供后续业务分支继续处理。
            row = ProviderConfigurationDraft(
                id=str(uuid4()),
                enterprise_id=self.enterprise_id,
                provider_id=self.provider_id,
                provider_scope_key=f"enterprise:{self.enterprise_id}",
                created_by_user_id=self.user_id,
                version=1,
            )
            # 调用 add 完成当前阶段的外部交互或状态处理。
            self.db.add(row)
        # 准备 (row.payload, row.preview, row.state_digest, row.status)，作为当前流程的中间状态或输出数据。
        row.payload, row.preview, row.state_digest, row.status = (
            body.payload.model_dump(mode="json"),
            None,
            None,
            "draft",
        )
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await self.db.flush()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return row

    # 业务意图：Exercise the real write path inside a rolled-back savepoint.
    async def preview(self, draft_id: str, version: int) -> dict[str, Any]:
        """Exercise the real write path inside a rolled-back savepoint."""
        # 调用 draft 获取 draft，供后续业务分支继续处理。
        draft = await self.draft(draft_id, version)
        # 调用 model_validate 获取 payload，供后续业务分支继续处理。
        payload = WorkspacePayload.model_validate(draft.payload)
        # 调用 workspace_state 获取 state，供后续业务分支继续处理。
        # Acquire the pricing gate before provider/account locks to match gateway admission order.
        if draft.payload.get("pricing"):
            # 等待 lock_pricing_configuration 完成 preview 此阶段的边界操作
            await lock_pricing_configuration(self.db, self.enterprise_id, publish=True)
        # 计费门禁之后才锁供应商聚合，校验并发变更时不会与准入形成反向锁等待。
        state = await workspace_state(self.db, self.provider_id, self.enterprise_id, lock=True)
        # 调用 utc_now 获取 at，供后续业务分支继续处理。
        at = utc_now()
        # 调用 begin_nested 获取 nested，供后续业务分支继续处理。
        nested = await self.db.begin_nested()
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 execute_configuration 获取 result，供后续业务分支继续处理。
            result = await execute_configuration(self.db, state, payload, self.user_id, self.is_admin, at)
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 调用 rollback 完成当前阶段的外部交互或状态处理。
            await nested.rollback()
        # 遍历 result['accounts']，逐项执行当前集合的处理逻辑。
        for account in result["accounts"]:
            # 调用 pop 完成当前阶段的外部交互或状态处理。
            account.pop("rule_id", None)
        # 调用 update 完成当前阶段的外部交互或状态处理。
        result.update(state_digest=state["state_digest"], previewed_at=at.isoformat(), draft_version=version)
        # 准备 (draft.preview, draft.state_digest)，作为当前流程的中间状态或输出数据。
        draft.preview, draft.state_digest = result, state["state_digest"]
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await self.db.flush()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return result

    # 业务意图：Return existing receipts; reject changes since the ten-minute preview.
    async def apply(self, draft_id: str, version: int, operation_id: str, digest: str) -> dict[str, Any]:
        """Return existing receipts; reject changes since the ten-minute preview."""
        # 调用 draft 获取 draft，供后续业务分支继续处理。
        draft = await self.draft(draft_id, version)
        # 调用 scalar 获取 existing，供后续业务分支继续处理。
        existing = await self.db.scalar(
            select(ProviderConfigurationOperation)
            .where(ProviderConfigurationOperation.id == operation_id)
            .with_for_update()
        )
        # 根据 existing 选择对应业务分支。
        if existing:
            # 根据 (existing.draft_id, existing.draft_version, existing.enterprise_id) != (draft_id,… 选择对应业务分支。
            if (existing.draft_id, existing.draft_version, existing.enterprise_id) != (
                draft_id,
                version,
                self.enterprise_id,
            ):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ApiBoundaryError("workspace_idempotency_conflict", status_code=409)
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return public_model(existing)
        # 根据 draft.status != 'draft' or not draft.preview or draft.state_digest != digest 选择对应业务分支。
        if draft.status != "draft" or not draft.preview or draft.state_digest != digest:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ApiBoundaryError("workspace_stale_preview", status_code=409)
        # 根据 (utc_now() - parsed_time(draft.preview['previewed_at'])).total_seconds() > 600 选择对应业务分支。
        if (utc_now() - parsed_time(draft.preview["previewed_at"])).total_seconds() > 600:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ApiBoundaryError("workspace_stale_preview", status_code=409)
        # 调用 workspace_state 获取 state，供后续业务分支继续处理。
        # Acquire the pricing gate before provider/account locks to match gateway admission order.
        if draft.payload.get("pricing"):
            # 等待 lock_pricing_configuration 完成 apply 此阶段的边界操作
            await lock_pricing_configuration(self.db, self.enterprise_id, publish=True)
        # 执行前再次锁定工作区状态，预览摘要必须对应此次将要发布的配置。
        state = await workspace_state(self.db, self.provider_id, self.enterprise_id, lock=True)
        # 根据 state['state_digest'] != digest 选择对应业务分支。
        if state["state_digest"] != digest:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ApiBoundaryError("workspace_stale_preview", status_code=409)
        # 调用 model_validate 获取 payload，供后续业务分支继续处理。
        payload = WorkspacePayload.model_validate(draft.payload)
        # 调用 execute_configuration 获取 result，供后续业务分支继续处理。
        result = await execute_configuration(self.db, state, payload, self.user_id, self.is_admin, utc_now())
        # 调用 model_dump 获取 result['payload']，供后续业务分支继续处理。
        result["payload"] = payload.model_dump(mode="json")
        # 准备 status，作为当前流程的中间状态或输出数据。
        status = "partial" if any(row["status"] == "failed" for row in result["accounts"]) else "completed"
        # 调用 ProviderConfigurationOperation 获取 operation，供后续业务分支继续处理。
        operation = ProviderConfigurationOperation(
            id=operation_id,
            enterprise_id=self.enterprise_id,
            draft_id=draft_id,
            draft_version=version,
            applied_by_user_id=self.user_id,
            status=status,
            result=result,
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        self.db.add(operation)
        # 准备 draft.status，作为当前流程的中间状态或输出数据。
        draft.status = status
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await self.db.flush()
        # 调用 refresh 完成当前阶段的外部交互或状态处理。
        await self.db.refresh(operation)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return public_model(operation)
