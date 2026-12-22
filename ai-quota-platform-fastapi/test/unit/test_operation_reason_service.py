"""Operation reason service invariants and tenant-safe resolution."""

# 模块说明：实现 test_operation_reason_service 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 SimpleNamespace 依赖，使 test_operation_reason_service 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_operation_reason_service 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import (
    DEFAULT_OPERATION_REASON_TEMPLATES,
    GovernanceError,
    OperationReasonNotePolicy,
    OperationReasonScene,
    OperationReasonStatus,
)

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import OperationReasonCode

# 复用真实实现 app.domains.governance.operation_reason_service，避免在本模块复制其规则
from app.domains.governance.operation_reason_service import OperationReasonService

# 复用真实实现 app.domains.governance.schemas，避免在本模块复制其规则
from app.domains.governance.schemas import OperationReasonCreate, OperationReasonUpdate


# 业务意图：封装测试场景使用的类型 Repository 状态、数据或协议替身。
class Repository:
    """封装测试场景使用的类型 Repository 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.rows，作为当前流程的中间状态或输出数据。
        self.rows: list[OperationReasonCode] = []
        # 准备 self.next_id，作为当前流程的中间状态或输出数据。
        self.next_id = 1

    # 业务意图：为测试场景构造 方法 operation_reason_by_id 所需的输入、状态或替身。
    async def operation_reason_by_id(self, enterprise_id, reason_id, *, lock=False):
        """为测试场景构造 方法 operation_reason_by_id 所需的输入、状态或替身。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return next((row for row in self.rows if row.enterprise_id == enterprise_id and row.id == reason_id), None)

    # 业务意图：为测试场景构造 方法 operation_reason_by_code 所需的输入、状态或替身。
    async def operation_reason_by_code(self, enterprise_id, scene, code, **_kwargs):
        """为测试场景构造 方法 operation_reason_by_code 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return next(
            (
                row
                for row in self.rows
                if row.enterprise_id == enterprise_id and row.scene == scene and row.code == code
            ),
            None,
        )

    # 业务意图：为测试场景构造 方法 operation_reason_scene_rows 所需的输入、状态或替身。
    async def operation_reason_scene_rows(self, enterprise_id, scene, *, lock=True):
        """为测试场景构造 方法 operation_reason_scene_rows 所需的输入、状态或替身。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [row for row in self.rows if row.enterprise_id == enterprise_id and row.scene == scene]

    # 业务意图：为测试场景构造 方法 operation_reason_options 所需的输入、状态或替身。
    async def operation_reason_options(self, enterprise_id, scene):
        """为测试场景构造 方法 operation_reason_options 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return sorted(
            [
                row
                for row in self.rows
                if row.enterprise_id == enterprise_id and row.scene == scene and row.status == "active"
            ],
            key=lambda row: (not row.is_default, row.sort_order, row.id),
        )

    # 业务意图：为测试场景构造 方法 operation_reasons 所需的输入、状态或替身。
    async def operation_reasons(self, enterprise_id, **_kwargs):
        """为测试场景构造 方法 operation_reasons 所需的输入、状态或替身。"""
        # 准备 rows，作为当前流程的中间状态或输出数据。
        rows = [row for row in self.rows if row.enterprise_id == enterprise_id]
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return rows, len(rows)

    # 业务意图：为测试场景构造 方法 add_operation_reason 所需的输入、状态或替身。
    def add_operation_reason(self, model):
        """为测试场景构造 方法 add_operation_reason 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.rows.append(model)

    # 业务意图：为测试场景构造 方法 flush 所需的输入、状态或替身。
    async def flush(self):
        """为测试场景构造 方法 flush 所需的输入、状态或替身。"""
        # 遍历 self.rows，逐项执行当前集合的处理逻辑。
        for row in self.rows:
            # 根据 row.id is None 选择对应业务分支。
            if row.id is None:
                # 准备 row.id，作为当前流程的中间状态或输出数据。
                row.id = self.next_id
                # 准备 self.next_id，作为当前流程的中间状态或输出数据。
                self.next_id += 1
            # 根据 row.version is None 选择对应业务分支。
            if row.version is None:
                # 准备 row.version，作为当前流程的中间状态或输出数据。
                row.version = 1


# 业务意图：为测试场景构造 方法 service 所需的输入、状态或替身。
def service() -> tuple[Repository, OperationReasonService]:
    """为测试场景构造 方法 service 所需的输入、状态或替身。"""
    # 调用 Repository 获取 repository，供后续业务分支继续处理。
    repository = Repository()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return repository, OperationReasonService(repository)  # type: ignore[arg-type]


# 业务意图：为测试场景构造 方法 create_payload 所需的输入、状态或替身。
def create_payload(scene: OperationReasonScene, code: str, **values) -> OperationReasonCreate:
    """为测试场景构造 方法 create_payload 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return OperationReasonCreate(
        scene=scene,
        code=code,
        name_zh_cn=values.pop("name_zh_cn", code),
        **values,
    )


# 业务意图：验证 方法 test_create_schema_normalizes_code_and_rejects_single_character_code 覆盖的业务场景、约束条件和异常边界。
def test_create_schema_normalizes_code_and_rejects_single_character_code() -> None:
    """验证 方法 test_create_schema_normalizes_code_and_rejects_single_character_code 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 create_payload 获取 payload，供后续业务分支继续处理。
    payload = create_payload(OperationReasonScene.QUOTA_ALLOCATION, "  Mixed_Code  ")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload.code == "mixed_code"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError):
        # 调用 create_payload 完成当前阶段的外部交互或状态处理。
        create_payload(OperationReasonScene.QUOTA_ALLOCATION, "a")


# 业务意图：验证 方法 test_defaults_cover_ten_scenes_and_are_idempotent 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_defaults_cover_ten_scenes_and_are_idempotent() -> None:
    """验证 方法 test_defaults_cover_ten_scenes_and_are_idempotent 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 service 获取 (repository, subject)，供后续业务分支继续处理。
    repository, subject = service()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await subject.ensure_enterprise_defaults(7, actor_user_id=9) == len(DEFAULT_OPERATION_REASON_TEMPLATES)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await subject.ensure_enterprise_defaults(7, actor_user_id=9) == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(repository.rows) == 30
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {row.scene for row in repository.rows} == {scene.value for scene in OperationReasonScene}
    # 遍历 OperationReasonScene，逐项执行当前集合的处理逻辑。
    for scene in OperationReasonScene:
        # 准备 rows，作为当前流程的中间状态或输出数据。
        rows = [row for row in repository.rows if row.scene == scene.value]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert sum(row.is_default for row in rows) == 1
        # 保证内部不变量成立，避免无效状态继续传播。
        assert all(row.status == OperationReasonStatus.ACTIVE.value for row in rows)


# 业务意图：验证 方法 test_create_switches_default_and_allows_same_code_in_other_scope 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_create_switches_default_and_allows_same_code_in_other_scope() -> None:
    """验证 方法 test_create_switches_default_and_allows_same_code_in_other_scope 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 service 获取 (repository, subject)，供后续业务分支继续处理。
    repository, subject = service()
    # 调用 create 获取 first，供后续业务分支继续处理。
    first = await subject.create(7, create_payload(OperationReasonScene.QUOTA_ALLOCATION, "shared"), actor_user_id=1)
    # 调用 create 获取 second，供后续业务分支继续处理。
    second = await subject.create(
        7, create_payload(OperationReasonScene.QUOTA_ALLOCATION, "other", is_default=True), actor_user_id=1
    )
    # 调用 create 完成当前阶段的外部交互或状态处理。
    await subject.create(7, create_payload(OperationReasonScene.QUOTA_RECLAIM, "shared"), actor_user_id=1)
    # 调用 create 完成当前阶段的外部交互或状态处理。
    await subject.create(8, create_payload(OperationReasonScene.QUOTA_ALLOCATION, "shared"), actor_user_id=2)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.is_default is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert second.is_default is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(repository.rows) == 4
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as error:
        # 调用 create 完成当前阶段的外部交互或状态处理。
        await subject.create(7, create_payload(OperationReasonScene.QUOTA_ALLOCATION, "shared"), actor_user_id=1)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error.value.code == "operation_reason_code_exists"


# 业务意图：验证 方法 test_resolve_enforces_scene_tenant_status_and_note_policy 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_resolve_enforces_scene_tenant_status_and_note_policy() -> None:
    """验证 方法 test_resolve_enforces_scene_tenant_status_and_note_policy 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 service 获取 (repository, subject)，供后续业务分支继续处理。
    repository, subject = service()
    # 调用 create 获取 optional，供后续业务分支继续处理。
    optional = await subject.create(
        7, create_payload(OperationReasonScene.QUOTA_ALLOCATION, "optional"), actor_user_id=1
    )
    # 调用 create 获取 required，供后续业务分支继续处理。
    required = await subject.create(
        7,
        create_payload(
            OperationReasonScene.QUOTA_ALLOCATION, "required", note_policy=OperationReasonNotePolicy.REQUIRED
        ),
        actor_user_id=1,
    )
    # 调用 create 获取 forbidden，供后续业务分支继续处理。
    forbidden = await subject.create(
        7,
        create_payload(
            OperationReasonScene.QUOTA_ALLOCATION, "forbidden", note_policy=OperationReasonNotePolicy.FORBIDDEN
        ),
        actor_user_id=1,
    )
    # 调用 resolve_active_reason 获取 resolved，供后续业务分支继续处理。
    resolved = await subject.resolve_active_reason(7, OperationReasonScene.QUOTA_ALLOCATION, optional.code, " note ")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert resolved.id == optional.id and resolved.note == "note"
    # 遍历 ((8, OperationReasonScene.QUOTA_ALLOCATION), (7, OperationReasonScene.Q…，逐项执行当前集合的处理逻辑。
    for enterprise_id, scene in ((8, OperationReasonScene.QUOTA_ALLOCATION), (7, OperationReasonScene.QUOTA_RECLAIM)):
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(GovernanceError) as error:
            # 调用 resolve_active_reason 完成当前阶段的外部交互或状态处理。
            await subject.resolve_active_reason(enterprise_id, scene, optional.code, None)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert error.value.code == "operation_reason_not_found"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as error:
        # 调用 resolve_active_reason 完成当前阶段的外部交互或状态处理。
        await subject.resolve_active_reason(7, OperationReasonScene.QUOTA_ALLOCATION, required.code, None)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error.value.code == "operation_reason_note_required"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as error:
        # 调用 resolve_active_reason 完成当前阶段的外部交互或状态处理。
        await subject.resolve_active_reason(7, OperationReasonScene.QUOTA_ALLOCATION, forbidden.code, "not allowed")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error.value.code == "operation_reason_note_forbidden"
    # 准备 optional.status，作为当前流程的中间状态或输出数据。
    optional.status = "inactive"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as error:
        # 调用 resolve_active_reason 完成当前阶段的外部交互或状态处理。
        await subject.resolve_active_reason(7, OperationReasonScene.QUOTA_ALLOCATION, optional.code, None)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error.value.code == "operation_reason_inactive"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert repository.rows


# 业务意图：验证 方法 test_update_protects_last_active_default_and_optimistic_version 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_update_protects_last_active_default_and_optimistic_version() -> None:
    """验证 方法 test_update_protects_last_active_default_and_optimistic_version 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 service 获取 (_repository, subject)，供后续业务分支继续处理。
    _repository, subject = service()
    # 调用 create 获取 first，供后续业务分支继续处理。
    first = await subject.create(7, create_payload(OperationReasonScene.PROJECT_CLOSE, "first"), actor_user_id=1)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as error:
        # 调用 update 完成当前阶段的外部交互或状态处理。
        await subject.update(
            7,
            first.id,
            OperationReasonUpdate(expected_version=1, status=OperationReasonStatus.INACTIVE),
            actor_user_id=1,
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error.value.code == "operation_reason_last_active_forbidden"
    # 调用 create 获取 second，供后续业务分支继续处理。
    second = await subject.create(7, create_payload(OperationReasonScene.PROJECT_CLOSE, "second"), actor_user_id=1)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as error:
        # 调用 update 完成当前阶段的外部交互或状态处理。
        await subject.update(
            7,
            first.id,
            OperationReasonUpdate(expected_version=1, status=OperationReasonStatus.INACTIVE),
            actor_user_id=1,
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error.value.code == "operation_reason_replacement_default_required"
    # 调用 update 获取 (updated, before, after)，供后续业务分支继续处理。
    updated, before, after = await subject.update(
        7,
        first.id,
        OperationReasonUpdate(
            expected_version=1,
            status=OperationReasonStatus.INACTIVE,
            replacement_default_id=second.id,
        ),
        actor_user_id=2,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert updated.status == "inactive" and not updated.is_default and second.is_default
    # 保证内部不变量成立，避免无效状态继续传播。
    assert before["version"] == 1 and after["version"] == 2
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as error:
        # 调用 update 完成当前阶段的外部交互或状态处理。
        await subject.update(
            7,
            first.id,
            OperationReasonUpdate(expected_version=1, name_zh_cn="冲突"),
            actor_user_id=2,
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error.value.code == "operation_reason_version_conflict"


# 业务意图：验证 方法 test_target_enterprise_id_never_allows_implicit_or_cross_tenant_scope 覆盖的业务场景、约束条件和异常边界。
def test_target_enterprise_id_never_allows_implicit_or_cross_tenant_scope() -> None:
    """验证 方法 test_target_enterprise_id_never_allows_implicit_or_cross_tenant_scope 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert OperationReasonService.target_enterprise_id(SimpleNamespace(role="admin", enterprise_id=None), 9) == 9
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        OperationReasonService.target_enterprise_id(SimpleNamespace(role="enterprise_owner", enterprise_id=7), None)
        == 7
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as error:
        # 调用 target_enterprise_id 完成当前阶段的外部交互或状态处理。
        OperationReasonService.target_enterprise_id(SimpleNamespace(role="admin", enterprise_id=None), None)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error.value.code == "operation_reason_enterprise_required"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as error:
        # 调用 target_enterprise_id 完成当前阶段的外部交互或状态处理。
        OperationReasonService.target_enterprise_id(SimpleNamespace(role="enterprise_owner", enterprise_id=7), 8)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error.value.code == "operation_reason_scope_forbidden"
