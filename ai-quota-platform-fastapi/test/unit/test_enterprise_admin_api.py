"""Enterprise administration API tests (update / toggle is_active)."""

# 模块说明：实现 test_enterprise_admin_api 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 json 依赖，使 test_enterprise_admin_api 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_enterprise_admin_api 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_enterprise_admin_api 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import enterprises as api

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result, Session, request, user


# 业务意图：为测试场景构造 方法 payload 所需的输入、状态或替身。
def payload(response):
    """为测试场景构造 方法 payload 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return json.loads(response.body)


# 业务意图：为测试场景构造 方法 enterprise 所需的输入、状态或替身。
def enterprise(id=1, *, is_active=True, code="ACME", name="ACME Co"):
    """为测试场景构造 方法 enterprise 所需的输入、状态或替身。"""
    # 调用 SimpleNamespace 获取 row，供后续业务分支继续处理。
    row = SimpleNamespace(
        id=id,
        name=name,
        code=code,
        contact_name="Contact",
        contact_email="contact@acme.test",
        is_active=is_active,
    )
    # 调用 SimpleNamespace 获取 row.__table__，供后续业务分支继续处理。
    row.__table__ = SimpleNamespace(
        columns=[
            SimpleNamespace(name="id"),
            SimpleNamespace(name="name"),
            SimpleNamespace(name="code"),
            SimpleNamespace(name="contact_name"),
            SimpleNamespace(name="contact_email"),
            SimpleNamespace(name="is_active"),
        ]
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return row


# 业务意图：验证 方法 test_update_enterprise_by_admin 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_update_enterprise_by_admin(monkeypatch) -> None:
    """验证 方法 test_update_enterprise_by_admin 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 enterprise 获取 row，供后续业务分支继续处理。
    row = enterprise()
    # 准备 audit_calls，作为当前流程的中间状态或输出数据。
    audit_calls = []

    # 业务意图：为测试场景构造 方法 audit 所需的输入、状态或替身。
    async def audit(_db, **kwargs):
        """为测试场景构造 方法 audit 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        audit_calls.append(kwargs)

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.AuditService, "log", audit)
    # 调用 update_enterprise 获取 response，供后续业务分支继续处理。
    response = await api.update_enterprise(
        request(),
        enterprise_id=1,
        body={
            "code": "ACME2",
            "name": "ACME Co Ltd",
            "contact_name": "New Contact",
            "contact_email": "new@acme.test",
            "comment": "edit enterprise",
        },
        db=Session(gets={(api.Enterprise, 1): row}),
        current_user=user("admin"),
    )
    # 调用 payload 获取 result，供后续业务分支继续处理。
    result = payload(response)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["code"] == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["data"]["code"] == "ACME2"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["data"]["name"] == "ACME Co Ltd"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert audit_calls[0]["action"] == "enterprise.update"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert audit_calls[0]["comment"] == "edit enterprise"


# 业务意图：验证 方法 test_update_enterprise_denied_for_non_admin 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_update_enterprise_denied_for_non_admin() -> None:
    """验证 方法 test_update_enterprise_denied_for_non_admin 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 update_enterprise 获取 response，供后续业务分支继续处理。
    response = await api.update_enterprise(
        request(),
        enterprise_id=1,
        body={"code": "ACME", "name": "ACME Co", "comment": "edit"},
        db=Session(),
        current_user=user("enterprise_owner"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(response)["code"] == 403


# 业务意图：验证 方法 test_update_enterprise_not_found 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_update_enterprise_not_found() -> None:
    """验证 方法 test_update_enterprise_not_found 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 update_enterprise 获取 response，供后续业务分支继续处理。
    response = await api.update_enterprise(
        request(),
        enterprise_id=99,
        body={"code": "ACME", "name": "ACME Co", "comment": "edit"},
        db=Session(),
        current_user=user("admin"),
    )
    # 调用 payload 获取 result，供后续业务分支继续处理。
    result = payload(response)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["code"] == 404
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["data"]["error_code"] == "enterprise_not_found"


# 业务意图：验证 方法 test_update_enterprise_code_conflict 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_update_enterprise_code_conflict() -> None:
    """验证 方法 test_update_enterprise_code_conflict 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 enterprise 获取 row，供后续业务分支继续处理。
    row = enterprise()
    # 调用 update_enterprise 获取 response，供后续业务分支继续处理。
    response = await api.update_enterprise(
        request(),
        enterprise_id=1,
        body={"code": "OTHER", "name": "ACME Co", "comment": "edit"},
        db=Session((Result((10,)),), gets={(api.Enterprise, 1): row}),
        current_user=user("admin"),
    )
    # 调用 payload 获取 result，供后续业务分支继续处理。
    result = payload(response)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["code"] == 400
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["data"]["error_code"] == "enterprise_code_exists"


# 业务意图：验证 方法 test_toggle_enterprise_disable_and_enable 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_toggle_enterprise_disable_and_enable(monkeypatch) -> None:
    """验证 方法 test_toggle_enterprise_disable_and_enable 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 enterprise 获取 row，供后续业务分支继续处理。
    row = enterprise(is_active=True)
    # 准备 audit_calls，作为当前流程的中间状态或输出数据。
    audit_calls = []

    # 业务意图：为测试场景构造 方法 audit 所需的输入、状态或替身。
    async def audit(_db, **kwargs):
        """为测试场景构造 方法 audit 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        audit_calls.append(kwargs)

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.AuditService, "log", audit)
    # 调用 toggle_enterprise 获取 disabled，供后续业务分支继续处理。
    disabled = await api.toggle_enterprise(
        request(),
        enterprise_id=1,
        body={"is_active": False, "comment": "disable enterprise"},
        db=Session(gets={(api.Enterprise, 1): row}),
        current_user=user("admin"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(disabled)["data"]["is_active"] is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert audit_calls[0]["action"] == "enterprise.disable"

    # 调用 toggle_enterprise 获取 enabled，供后续业务分支继续处理。
    enabled = await api.toggle_enterprise(
        request(),
        enterprise_id=1,
        body={"is_active": True, "comment": "enable enterprise"},
        db=Session(gets={(api.Enterprise, 1): row}),
        current_user=user("admin"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(enabled)["data"]["is_active"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert audit_calls[1]["action"] == "enterprise.enable"


# 业务意图：验证 方法 test_toggle_enterprise_is_idempotent 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_toggle_enterprise_is_idempotent(monkeypatch) -> None:
    """验证 方法 test_toggle_enterprise_is_idempotent 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 enterprise 获取 row，供后续业务分支继续处理。
    row = enterprise(is_active=True)
    # 准备 audit_calls，作为当前流程的中间状态或输出数据。
    audit_calls = []
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.AuditService, "log", lambda _db, **kw: audit_calls.append(kw))
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session(gets={(api.Enterprise, 1): row})
    # 调用 toggle_enterprise 获取 response，供后续业务分支继续处理。
    response = await api.toggle_enterprise(
        request(),
        enterprise_id=1,
        body={"is_active": True, "comment": "noop"},
        db=session,
        current_user=user("admin"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(response)["code"] == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert audit_calls == []
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.commits == 0


# 业务意图：验证 方法 test_toggle_enterprise_rejects_non_boolean 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_toggle_enterprise_rejects_non_boolean() -> None:
    """验证 方法 test_toggle_enterprise_rejects_non_boolean 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 enterprise 获取 row，供后续业务分支继续处理。
    row = enterprise(is_active=True)
    # 调用 toggle_enterprise 获取 response，供后续业务分支继续处理。
    response = await api.toggle_enterprise(
        request(),
        enterprise_id=1,
        body={"is_active": "yes", "comment": "bad payload"},
        db=Session(gets={(api.Enterprise, 1): row}),
        current_user=user("admin"),
    )
    # 调用 payload 获取 result，供后续业务分支继续处理。
    result = payload(response)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["code"] == 400
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["data"]["error_code"] == "invalid_request"


# 业务意图：验证 方法 test_toggle_enterprise_not_found 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_toggle_enterprise_not_found() -> None:
    """验证 方法 test_toggle_enterprise_not_found 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 toggle_enterprise 获取 response，供后续业务分支继续处理。
    response = await api.toggle_enterprise(
        request(),
        enterprise_id=99,
        body={"is_active": False, "comment": "disable"},
        db=Session(),
        current_user=user("admin"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(response)["code"] == 404
