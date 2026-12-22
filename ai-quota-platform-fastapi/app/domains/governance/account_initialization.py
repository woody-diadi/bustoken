"""Idempotent initialization of business-derived quota accounts."""

# 模块说明：实现 account_initialization 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 复用共享边界 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import GovernanceError

# 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import Department, QuotaAccount

# 复用共享边界 app.domains.governance.repository，避免在本模块复制其规则
from app.domains.governance.repository import SqlAlchemyGovernanceRepository


# 业务意图：Build a bounded display name while keeping the stable QUOTA-EQ suffix.
def _account_name(subject_name: str) -> str:
    """Build a bounded display name while keeping the stable QUOTA-EQ suffix."""
    # 预留后缀空间，保证显示名长度受控且能识别为治理账户。
    return f"{subject_name.strip()[:121]} QUOTA-EQ"


# 业务意图：Create zero-balance enterprise and department accounts exactly once.
class QuotaAccountInitializationService:
    """Create zero-balance enterprise and department accounts exactly once.

    This service only creates the account identity and its zero projection. All
    quota value movement remains owned by ``QuotaLedgerService``.
    """

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, repository: SqlAlchemyGovernanceRepository) -> None:
        # 初始化服务只编排账户身份和零余额投影，不直接移动额度。
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.repository，作为当前流程的中间状态或输出数据。
        self.repository = repository

    # 业务意图：Return or create the canonical enterprise root and its projection.
    async def ensure_enterprise_root(
        self,
        enterprise_id: int,
        *,
        enterprise_name: str | None = None,
    ) -> QuotaAccount:
        """Return or create the canonical enterprise root and its projection."""
        # 企业 id 是所有治理账户的租户根，非法值必须在锁前拒绝。
        if enterprise_id <= 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "enterprise_scope_invalid",
                "enterprise scope is invalid",
                status_code=400,
            )

        # Locking the enterprise serializes concurrent first-use initialization.
        await self.repository.enterprise(enterprise_id, lock=True)
        # 调用 enterprise_account 获取 account，供后续业务分支继续处理。
        account = await self.repository.enterprise_account(enterprise_id, lock=True)
        # 已有根账户直接复用；缺失时创建唯一的企业级零余额账户。
        if account is None:
            # 调用 QuotaAccount 获取 account，供后续业务分支继续处理。
            account = QuotaAccount(
                enterprise_id=enterprise_id,
                code=f"enterprise-{enterprise_id}",
                name=_account_name(enterprise_name or f"Enterprise {enterprise_id}"),
                scope_type="enterprise",
                subject_key=f"enterprise:{enterprise_id}",
                parent_quota_account_id=None,
                warning_threshold_ratio="0.800000",
                status="active",
            )
            # 调用 add 完成当前阶段的外部交互或状态处理。
            self.repository.add(account)
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await self.repository.flush()
        # 调用 _validate_enterprise_root 完成当前阶段的外部交互或状态处理。
        self._validate_enterprise_root(account, enterprise_id)
        # 调用 projection 完成当前阶段的外部交互或状态处理。
        await self.repository.projection(enterprise_id, account.id, create=True)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return account

    # 业务意图：Return or create an active department account under its enterprise root.
    async def ensure_department_account(self, department: Department) -> QuotaAccount:
        """Return or create an active department account under its enterprise root."""
        # 部门必须先持久化，才能形成稳定的企业/部门复合身份。
        if department.id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "department_not_persisted",
                "department must be persisted before quota initialization",
            )
        # 调用 int 获取 enterprise_id，供后续业务分支继续处理。
        enterprise_id = int(department.enterprise_id)
        # 调用 int 获取 department_id，供后续业务分支继续处理。
        department_id = int(department.id)
        # 调用 department 完成当前阶段的外部交互或状态处理。
        await self.repository.department(
            enterprise_id,
            department_id,
            lock=True,
        )
        # 调用 ensure_enterprise_root 获取 root，供后续业务分支继续处理。
        root = await self.ensure_enterprise_root(enterprise_id)
        # 调用 department_account 获取 account，供后续业务分支继续处理。
        account = await self.repository.department_account(
            enterprise_id,
            department_id,
            lock=True,
        )
        # 已有账户保持原始身份；缺失时挂到企业根账户并初始化零余额投影。
        if account is None:
            # 调用 QuotaAccount 获取 account，供后续业务分支继续处理。
            account = QuotaAccount(
                enterprise_id=enterprise_id,
                code=f"department-{department_id}",
                name=_account_name(department.name),
                scope_type="department",
                subject_key=f"department:{department_id}",
                parent_quota_account_id=root.id,
                department_id=department_id,
                warning_threshold_ratio="0.800000",
                status="active",
            )
            # 调用 add 完成当前阶段的外部交互或状态处理。
            self.repository.add(account)
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await self.repository.flush()
        # 调用 _validate_department_account 完成当前阶段的外部交互或状态处理。
        self._validate_department_account(account, department_id, root.id)
        # 调用 projection 完成当前阶段的外部交互或状态处理。
        await self.repository.projection(enterprise_id, account.id, create=True)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return account

    # 业务意图：校验 方法 _validate_enterprise_root 使用的输入或领域约束，并在不满足时报告错误。
    @staticmethod
    def _validate_enterprise_root(account: QuotaAccount, enterprise_id: int) -> None:
        # 企业根的作用域、subject_key 和 parent 必须共同形成唯一形状。
        """校验 方法 _validate_enterprise_root 使用的输入或领域约束，并在不满足时报告错误。"""
        # 根据 account.scope_type != 'enterprise' or account.subject_key != f'enterprise:{enterp… 选择对应业务分支。
        if (
            account.scope_type != "enterprise"
            or account.subject_key != f"enterprise:{enterprise_id}"
            or account.parent_quota_account_id is not None
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "enterprise_quota_account_conflict",
                "enterprise root quota account has an incompatible shape",
            )
        # 根据 account.status != 'active' 选择对应业务分支。
        if account.status != "active":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "enterprise_quota_account_unavailable",
                "enterprise root quota account is not active",
                status_code=409,
            )

    # 业务意图：校验 方法 _validate_department_account 使用的输入或领域约束，并在不满足时报告错误。
    @staticmethod
    def _validate_department_account(
        account: QuotaAccount,
        department_id: int,
        root_account_id: int,
    ) -> None:
        # 部门账户必须指向指定部门且保持 department scope。
        """校验 方法 _validate_department_account 使用的输入或领域约束，并在不满足时报告错误。"""
        # 根据 account.scope_type != 'department' or account.subject_key != f'department:{depart… 选择对应业务分支。
        if (
            account.scope_type != "department"
            or account.subject_key != f"department:{department_id}"
            or account.department_id != department_id
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "department_quota_account_conflict",
                "department quota account has an incompatible shape",
            )
        # 父账户一旦参与台账就不可修复，冲突必须暴露而不是原地改写。
        if account.parent_quota_account_id != root_account_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "department_quota_parent_conflict",
                "department quota account has a different immutable parent",
            )
        # 非 active 账户不能继续承接部门额度。
        if account.status != "active":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "department_quota_account_unavailable",
                "department quota account is not active",
                status_code=409,
            )


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["QuotaAccountInitializationService"]
