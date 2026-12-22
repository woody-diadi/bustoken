"""Creation permissions, kept distinct from user-management permissions."""

# 模块说明：实现 role_policy 的职责、边界和可观察行为。

# 准备 CREATABLE_ROLES，作为当前流程的中间状态或输出数据。
CREATABLE_ROLES = {
    "admin": ("enterprise_owner",),
    "enterprise_owner": ("finance_admin", "operations_admin", "department_admin", "project_manager", "employee"),
    "department_admin": ("employee",),
}


# 业务意图：Apply the existing backend role matrix; unknown roles grant no permission.
def can_create_role(actor_role: str, target_role: str) -> bool:
    """Apply the existing backend role matrix; unknown roles grant no permission."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return target_role in CREATABLE_ROLES.get(actor_role, ())
