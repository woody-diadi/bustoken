"""Enterprise-scoped operation reason dictionary service."""

# 模块说明：实现 operation_reason_service 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Mapping 依赖，使 operation_reason_service 使用标准接口完成其职责
from collections.abc import Mapping

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import IntegrityError

# 复用共享边界 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import (
    DEFAULT_OPERATION_REASON_TEMPLATES,
    GovernanceError,
    OperationReasonNotePolicy,
    OperationReasonScene,
    OperationReasonStatus,
    OperationReasonTemplate,
    ResolvedOperationReason,
)

# 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import OperationReasonCode

# 复用共享边界 app.domains.governance.repository，避免在本模块复制其规则
from app.domains.governance.repository import SqlAlchemyGovernanceRepository

# 复用共享边界 app.domains.governance.schemas，避免在本模块复制其规则
from app.domains.governance.schemas import OperationReasonCreate, OperationReasonUpdate


# 业务意图：Manage and resolve mutable enterprise operation-reason dictionaries.
class OperationReasonService:
    """Manage and resolve mutable enterprise operation-reason dictionaries."""

    # 业务意图：Bind a tenant-safe governance repository.
    def __init__(self, repository: SqlAlchemyGovernanceRepository) -> None:
        """Bind a tenant-safe governance repository."""
        # 原因字典的所有读写都通过同一租户仓储完成。
        self.repository = repository

    # 业务意图：Resolve the target enterprise without allowing implicit admin-wide access.
    @staticmethod
    def target_enterprise_id(user: object, requested_enterprise_id: int | None) -> int:
        """Resolve the target enterprise without allowing implicit admin-wide access."""
        # 调用 str 获取 role，供后续业务分支继续处理。
        role = str(getattr(user, "role", ""))
        # 调用 getattr 获取 own_enterprise_id，供后续业务分支继续处理。
        own_enterprise_id = getattr(user, "enterprise_id", None)
        # admin 不默认绑定某个企业，必须显式选择管理目标。
        if role == "admin":
            # 缺少目标企业时拒绝隐式全局操作。
            if requested_enterprise_id is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernanceError(
                    "operation_reason_enterprise_required",
                    "admin must select an enterprise",
                    status_code=400,
                )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return requested_enterprise_id
        # 非 admin 必须有自己的企业归属，才能解析原因字典范围。
        if own_enterprise_id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "operation_reason_enterprise_required",
                "enterprise scope is required",
                status_code=400,
            )
        # 显式企业参数只能等于主体所属企业，防止跨租户管理。
        if requested_enterprise_id is not None and requested_enterprise_id != own_enterprise_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "operation_reason_scope_forbidden",
                "operation reason enterprise scope is forbidden",
                status_code=403,
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return int(own_enterprise_id)

    # 业务意图：List one enterprise's reasons with optional filters.
    async def list_reasons(
        self,
        enterprise_id: int,
        *,
        scene: OperationReasonScene | None = None,
        status: OperationReasonStatus | None = None,
        keyword: str | None = None,
        page: int = 1,
        per_page: int = 20,
    ) -> tuple[list[OperationReasonCode], int]:
        """List one enterprise's reasons with optional filters."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await self.repository.operation_reasons(
            enterprise_id,
            scene=scene,
            status=status,
            keyword=keyword,
            page=page,
            per_page=per_page,
        )

    # 业务意图：Return active options for a single enterprise and scene.
    async def options(
        self,
        enterprise_id: int,
        scene: OperationReasonScene,
    ) -> list[OperationReasonCode]:
        """Return active options for a single enterprise and scene."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await self.repository.operation_reason_options(enterprise_id, scene)

    # 业务意图：Create one reason and atomically switch the scene default when requested.
    async def create(
        self,
        enterprise_id: int,
        payload: OperationReasonCreate,
        *,
        actor_user_id: int | None,
    ) -> OperationReasonCode:
        """Create one reason and atomically switch the scene default when requested."""
        # 调用 lower 获取 code，供后续业务分支继续处理。
        code = payload.code.strip().lower()
        # 同一企业和场景内 code 必须唯一，先查已有项再进入加锁更新。
        if await self.repository.operation_reason_by_code(enterprise_id, payload.scene, code):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "operation_reason_code_exists",
                "operation reason code already exists",
                status_code=409,
            )
        # 调用 operation_reason_scene_rows 获取 rows，供后续业务分支继续处理。
        rows = await self.repository.operation_reason_scene_rows(
            enterprise_id,
            payload.scene,
            lock=True,
        )
        # 准备 active_rows，作为当前流程的中间状态或输出数据。
        active_rows = [row for row in rows if row.status == OperationReasonStatus.ACTIVE.value]
        # 准备 should_be_default，作为当前流程的中间状态或输出数据。
        should_be_default = payload.is_default or not active_rows
        # 请求显式设为默认或场景没有 active 项时，需要迁移原默认标记。
        if should_be_default:
            # 场景默认项最多保留一条，切换时递增被修改行的版本。
            for row in rows:
                # 仅清除旧默认项，其他原因保持原状。
                if row.is_default:
                    # 准备 row.is_default，作为当前流程的中间状态或输出数据。
                    row.is_default = False
                    # 准备 row.updated_by_user_id，作为当前流程的中间状态或输出数据。
                    row.updated_by_user_id = actor_user_id
                    # 准备 row.version，作为当前流程的中间状态或输出数据。
                    row.version += 1
        # 调用 OperationReasonCode 获取 model，供后续业务分支继续处理。
        model = OperationReasonCode(
            enterprise_id=enterprise_id,
            scene=payload.scene.value,
            code=code,
            name_zh_cn=payload.name_zh_cn,
            name_en=payload.name_en or None,
            description=payload.description or None,
            note_policy=payload.note_policy.value,
            status=OperationReasonStatus.ACTIVE.value,
            is_default=should_be_default,
            sort_order=payload.sort_order,
            created_by_user_id=actor_user_id,
            updated_by_user_id=actor_user_id,
        )
        # 调用 add_operation_reason 完成当前阶段的外部交互或状态处理。
        self.repository.add_operation_reason(model)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # flush 触发数据库唯一约束，保证并发创建不会产生双默认。
            await self.repository.flush()
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except IntegrityError as exc:
            # 将数据库冲突映射为稳定的原因字典错误。
            raise GovernanceError(
                "operation_reason_code_exists",
                "operation reason code or default already exists",
                status_code=409,
            ) from exc
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return model

    # 业务意图：Update mutable fields while protecting active/default invariants.
    async def update(
        self,
        enterprise_id: int,
        reason_id: int,
        payload: OperationReasonUpdate,
        *,
        actor_user_id: int | None,
    ) -> tuple[OperationReasonCode, dict[str, object], dict[str, object]]:
        """Update mutable fields while protecting active/default invariants."""
        # 调用 operation_reason_by_id 获取 model，供后续业务分支继续处理。
        model = await self.repository.operation_reason_by_id(enterprise_id, reason_id, lock=True)
        # 更新目标必须存在且属于当前企业。
        if model is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "operation_reason_not_found",
                "operation reason was not found",
                status_code=404,
            )
        # 乐观锁版本不一致时拒绝覆盖其他管理员的修改。
        if model.version != payload.expected_version:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "operation_reason_version_conflict",
                "operation reason version conflict",
                status_code=409,
                details={"current_version": model.version},
            )
        # 准备 fields，作为当前流程的中间状态或输出数据。
        fields = payload.model_fields_set - {"expected_version", "replacement_default_id"}
        # 调用 _snapshot 获取 before，供后续业务分支继续处理。
        before = self._snapshot(model)
        # 准备 target_status，作为当前流程的中间状态或输出数据。
        target_status = payload.status.value if "status" in fields and payload.status is not None else model.status
        # 准备 target_default，作为当前流程的中间状态或输出数据。
        target_default = (
            bool(payload.is_default) if "is_default" in fields and payload.is_default is not None else model.is_default
        )
        # inactive 原因不能继续作为默认项，状态变更会自动撤销该标记。
        if target_status == OperationReasonStatus.INACTIVE.value and target_default:
            # 准备 target_default，作为当前流程的中间状态或输出数据。
            target_default = False
        # 调用 operation_reason_scene_rows 获取 rows，供后续业务分支继续处理。
        rows = await self.repository.operation_reason_scene_rows(
            enterprise_id,
            OperationReasonScene(model.scene),
            lock=True,
        )
        # 准备 active_rows，作为当前流程的中间状态或输出数据。
        active_rows = [row for row in rows if row.status == OperationReasonStatus.ACTIVE.value]
        # 准备 deactivating，作为当前流程的中间状态或输出数据。
        deactivating = (
            model.status == OperationReasonStatus.ACTIVE.value and target_status == OperationReasonStatus.INACTIVE.value
        )
        # 禁用最后一个 active 原因会让该场景无法提供有效选项。
        if deactivating and len(active_rows) <= 1:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "operation_reason_last_active_forbidden",
                "the last active operation reason cannot be disabled",
                status_code=409,
            )
        # 准备 replacement，作为当前流程的中间状态或输出数据。
        replacement = None
        # 准备 removes_default，作为当前流程的中间状态或输出数据。
        removes_default = model.is_default and not target_default
        # 取消当前默认时必须指定同场景的替代默认项。
        if removes_default:
            # 准备 replacement_id，作为当前流程的中间状态或输出数据。
            replacement_id = payload.replacement_default_id
            # 没有替代项不能留下无默认场景。
            if replacement_id is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernanceError(
                    "operation_reason_replacement_default_required",
                    "a replacement default is required",
                    status_code=409,
                )
            # 调用 next 获取 replacement，供后续业务分支继续处理。
            replacement = next((row for row in rows if row.id == replacement_id), None)
            # 替代项必须是同场景的其他 active 原因。
            if (
                replacement is None
                or replacement.id == model.id
                or replacement.status != OperationReasonStatus.ACTIVE.value
            ):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernanceError(
                    "operation_reason_default_conflict",
                    "replacement default must be active in the same scene",
                    status_code=409,
                )
        # 非 active 原因不允许被提升为默认。
        if target_default and target_status != OperationReasonStatus.ACTIVE.value:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "operation_reason_default_conflict",
                "inactive operation reason cannot be default",
                status_code=409,
            )
        # 根据 target_default 选择对应业务分支。
        if target_default:
            # 设为当前模型默认时，原场景默认项全部清除。
            for row in rows:
                # 准备 next_default，作为当前流程的中间状态或输出数据。
                next_default = row.id == model.id
                # 只写入发生变化的行，避免无意义地增加版本。
                if row.id != model.id and row.is_default != next_default:
                    # 准备 row.is_default，作为当前流程的中间状态或输出数据。
                    row.is_default = next_default
                    # 准备 row.updated_by_user_id，作为当前流程的中间状态或输出数据。
                    row.updated_by_user_id = actor_user_id
                    # 准备 row.version，作为当前流程的中间状态或输出数据。
                    row.version += 1
        # 根据 replacement is not None 选择对应业务分支。
        elif replacement is not None:
            # 取消当前默认时将默认标记迁移到已验证的替代项。
            for row in rows:
                # 准备 next_default，作为当前流程的中间状态或输出数据。
                next_default = row.id == replacement.id
                # 同样只更新实际变化的默认标记。
                if row.id != model.id and row.is_default != next_default:
                    # 准备 row.is_default，作为当前流程的中间状态或输出数据。
                    row.is_default = next_default
                    # 准备 row.updated_by_user_id，作为当前流程的中间状态或输出数据。
                    row.updated_by_user_id = actor_user_id
                    # 准备 row.version，作为当前流程的中间状态或输出数据。
                    row.version += 1
        # 根据 'name_zh_cn' in fields 选择对应业务分支。
        if "name_zh_cn" in fields:
            # 中文名称是必填展示字段，更新时不能清空。
            if payload.name_zh_cn is None or not payload.name_zh_cn.strip():
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernanceError(
                    "operation_reason_code_invalid",
                    "Chinese name cannot be empty",
                    status_code=400,
                )
            # 准备 model.name_zh_cn，作为当前流程的中间状态或输出数据。
            model.name_zh_cn = payload.name_zh_cn
        # 根据 'name_en' in fields 选择对应业务分支。
        if "name_en" in fields:
            # 准备 model.name_en，作为当前流程的中间状态或输出数据。
            model.name_en = payload.name_en or None
        # 根据 'description' in fields 选择对应业务分支。
        if "description" in fields:
            # 准备 model.description，作为当前流程的中间状态或输出数据。
            model.description = payload.description or None
        # 根据 'note_policy' in fields and payload.note_policy is not None 选择对应业务分支。
        if "note_policy" in fields and payload.note_policy is not None:
            # 准备 model.note_policy，作为当前流程的中间状态或输出数据。
            model.note_policy = payload.note_policy.value
        # 根据 'status' in fields 选择对应业务分支。
        if "status" in fields:
            # 准备 model.status，作为当前流程的中间状态或输出数据。
            model.status = target_status
        # 根据 'is_default' in fields or replacement is not None 选择对应业务分支。
        if "is_default" in fields or replacement is not None:
            # 准备 model.is_default，作为当前流程的中间状态或输出数据。
            model.is_default = target_default
        # 根据 'sort_order' in fields and payload.sort_order is not None 选择对应业务分支。
        if "sort_order" in fields and payload.sort_order is not None:
            # 准备 model.sort_order，作为当前流程的中间状态或输出数据。
            model.sort_order = payload.sort_order
        # 准备 model.updated_by_user_id，作为当前流程的中间状态或输出数据。
        model.updated_by_user_id = actor_user_id
        # 准备 model.version，作为当前流程的中间状态或输出数据。
        model.version += 1
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 所有字段和默认迁移在同一 flush 中校验约束。
            await self.repository.flush()
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except IntegrityError as exc:
            # 数据库唯一/default 冲突转换为稳定治理错误。
            raise GovernanceError(
                "operation_reason_default_conflict",
                "operation reason default conflict",
                status_code=409,
            ) from exc
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return model, before, self._snapshot(model)

    # 业务意图：Resolve an active reason and enforce its note policy.
    async def resolve_active_reason(
        self,
        enterprise_id: int,
        scene: OperationReasonScene,
        code: str,
        note: str | None,
    ) -> ResolvedOperationReason:
        """Resolve an active reason and enforce its note policy."""
        # 调用 lower 获取 normalized_code，供后续业务分支继续处理。
        normalized_code = code.strip().lower()
        # 调用 operation_reason_by_code 获取 model，供后续业务分支继续处理。
        model = await self.repository.operation_reason_by_code(
            enterprise_id,
            scene,
            normalized_code,
        )
        # 根据 model is None 选择对应业务分支。
        if model is None:
            # 未找到原因时返回统一 404，避免继续读取其状态或备注策略。
            raise GovernanceError(
                "operation_reason_not_found",
                "operation reason was not found",
                status_code=404,
            )
        # inactive 原因不能用于新的额度操作。
        if model.status != OperationReasonStatus.ACTIVE.value:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "operation_reason_inactive",
                "operation reason is inactive",
                status_code=409,
            )
        # 准备 normalized_note，作为当前流程的中间状态或输出数据。
        normalized_note = note.strip() if isinstance(note, str) else None
        # 准备 normalized_note，作为当前流程的中间状态或输出数据。
        normalized_note = normalized_note or None
        # 调用 OperationReasonNotePolicy 获取 policy，供后续业务分支继续处理。
        policy = OperationReasonNotePolicy(model.note_policy)
        # required 策略必须有非空备注。
        if policy is OperationReasonNotePolicy.REQUIRED and normalized_note is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "operation_reason_note_required",
                "operation reason note is required",
                status_code=400,
            )
        # forbidden 策略不能携带任何备注。
        if policy is OperationReasonNotePolicy.FORBIDDEN and normalized_note is not None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "operation_reason_note_forbidden",
                "operation reason note is forbidden",
                status_code=400,
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ResolvedOperationReason(
            id=model.id,
            enterprise_id=model.enterprise_id,
            scene=scene,
            code=model.code,
            note=normalized_note,
        )

    # 业务意图：Create missing default templates for one enterprise in the current transaction.
    async def ensure_enterprise_defaults(
        self,
        enterprise_id: int,
        *,
        actor_user_id: int | None = None,
    ) -> int:
        """Create missing default templates for one enterprise in the current transaction."""
        # 准备 created，作为当前流程的中间状态或输出数据。
        created = 0
        # 准备 templates_by_scene，作为当前流程的中间状态或输出数据。
        templates_by_scene: dict[OperationReasonScene, list[OperationReasonTemplate]] = {}
        # 先按 scene 分组，后续每个场景只锁一次并维护单一默认项。
        for template in DEFAULT_OPERATION_REASON_TEMPLATES:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            templates_by_scene.setdefault(template.scene, []).append(template)
        # 遍历 templates_by_scene.items()，逐项执行当前集合的处理逻辑。
        for scene, templates in templates_by_scene.items():
            # 调用 operation_reason_scene_rows 获取 rows，供后续业务分支继续处理。
            rows = await self.repository.operation_reason_scene_rows(
                enterprise_id,
                scene,
                lock=True,
            )
            # 准备 existing_codes，作为当前流程的中间状态或输出数据。
            existing_codes = {row.code for row in rows}
            # 只有 active 默认项才阻止模板接管默认标记。
            has_active_default = any(
                row.status == OperationReasonStatus.ACTIVE.value and row.is_default for row in rows
            )
            # 缺失模板逐项补齐，已有 code 保留企业当前定义。
            for template in templates:
                # 初始化必须幂等，已存在的 code 直接跳过。
                if template.code in existing_codes:
                    # 根据当前条件调整循环控制流。
                    continue
                # 准备 is_default，作为当前流程的中间状态或输出数据。
                is_default = template.is_default and not has_active_default
                # 调用 OperationReasonCode 获取 model，供后续业务分支继续处理。
                model = OperationReasonCode(
                    enterprise_id=enterprise_id,
                    scene=scene.value,
                    code=template.code,
                    name_zh_cn=template.name_zh_cn,
                    name_en=template.name_en,
                    description=template.description,
                    note_policy=template.note_policy.value,
                    status=OperationReasonStatus.ACTIVE.value,
                    is_default=is_default,
                    sort_order=template.sort_order,
                    created_by_user_id=actor_user_id,
                    updated_by_user_id=actor_user_id,
                )
                # 调用 add_operation_reason 完成当前阶段的外部交互或状态处理。
                self.repository.add_operation_reason(model)
                # 调用 add 完成当前阶段的外部交互或状态处理。
                existing_codes.add(template.code)
                # 准备 has_active_default，作为当前流程的中间状态或输出数据。
                has_active_default = has_active_default or is_default
                # 准备 created，作为当前流程的中间状态或输出数据。
                created += 1
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 所有场景模板在当前事务中统一 flush，冲突不会部分提交。
            await self.repository.flush()
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except IntegrityError as exc:
            # 并发初始化冲突转为稳定默认项错误。
            raise GovernanceError(
                "operation_reason_default_conflict",
                "operation reason defaults conflict",
                status_code=409,
            ) from exc
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return created

    # 业务意图：Return auditable mutable state without unrelated user data.
    @staticmethod
    def _snapshot(model: OperationReasonCode) -> dict[str, object]:
        """Return auditable mutable state without unrelated user data."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "id": model.id,
            "enterprise_id": model.enterprise_id,
            "scene": model.scene,
            "code": model.code,
            "name_zh_cn": model.name_zh_cn,
            "name_en": model.name_en,
            "description": model.description,
            "note_policy": model.note_policy,
            "status": model.status,
            "is_default": model.is_default,
            "sort_order": model.sort_order,
            "version": model.version,
        }

    # 业务意图：Return stable names of fields changed by one update.
    @staticmethod
    def changed_fields(before: Mapping[str, object], after: Mapping[str, object]) -> list[str]:
        """Return stable names of fields changed by one update."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return sorted(key for key in before if before[key] != after.get(key))


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["OperationReasonService"]
