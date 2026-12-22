"""F06：模板更新区分省略、非法 NULL、合法 false 和可清空的描述。"""

# 在真实请求模型与服务边界验证整份补丁，数据库替身只记录副作用。
from types import SimpleNamespace

# 装配 Any 依赖，使 test_approval_template_update 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_approval_template_update 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import ValidationError

# 装配 pytest 依赖，使 test_approval_template_update 使用标准接口完成其职责
import pytest

# 复用真实实现 app.core.exceptions，避免在本模块复制其规则
from app.core.exceptions import BusinessError

# 复用真实实现 app.domains.platform.api.approvals，避免在本模块复制其规则
from app.domains.platform.api.approvals import router

# 复用真实实现 app.domains.platform.schemas.approval，避免在本模块复制其规则
from app.domains.platform.schemas.approval import TemplateUpdate

# 复用真实实现 app.domains.platform.services.approval_service，避免在本模块复制其规则
from app.domains.platform.services.approval_service import ApprovalService


# 保留两类字段不同的空值合同，并覆盖原有长度、JSON 类型和布尔边界。
INVALID_PATCHES = [
    {"name": None},
    {"name": ""},
    {"name": " \t\n "},
    {"name": "\u3000"},
    {"name": "x" * 129},
    {"name": False},
    {"name": 12},
    {"name": []},
    {"name": {}},
    {"is_active": None},
    {"is_active": ""},
    {"is_active": 2},
    {"is_active": []},
    {"is_active": {}},
    {"description": "x" * 513},
    {"description": []},
    {"description": {}},
]
# 为 approval_template_update 准备 VALID_PATCHES 场景数据
VALID_PATCHES = [
    ({}, {}),
    ({"name": "原名称"}, {"name": "原名称"}),
    ({"name": " 新名称 "}, {"name": "新名称"}),
    ({"name": "x" * 128}, {"name": "x" * 128}),
    ({"name": " " + "x" * 128 + " "}, {"name": "x" * 128}),
    ({"is_active": False}, {"is_active": False}),
    ({"is_active": True}, {"is_active": True}),
    ({"description": None}, {"description": None}),
    ({"description": ""}, {"description": ""}),
    ({"description": "x" * 512}, {"description": "x" * 512}),
    (
        {"name": " 新名称 ", "is_active": False, "description": None},
        {"name": "新名称", "is_active": False, "description": None},
    ),
]


@pytest.mark.parametrize("patch", INVALID_PATCHES)
def test_update_schema_rejects_invalid_present_fields(patch: dict[str, Any]) -> None:
    """显式非法值不能被当作缺省，也不能传入数据库写入阶段。"""
    # 检查实际模型抛出字段级校验错误，而非在序列化时删除错误输入。
    with pytest.raises(ValidationError) as caught:
        # 调用 TemplateUpdate.model_validate 完成 test_update_schema_rejects_invalid_present_fields 此阶段的边界操作
        TemplateUpdate.model_validate(patch)
    # 核对 set、patch、error、caught.value.errors 满足 update_schema_rejects_invalid_present_fields 的预期契约
    assert {error["loc"][0] for error in caught.value.errors()} == set(patch)


@pytest.mark.parametrize("patch,expected", VALID_PATCHES)
def test_update_schema_keeps_partial_patch_semantics(patch: dict[str, Any], expected: dict[str, Any]) -> None:
    """缺省键不输出，合法 false 和 description:null 都保留在补丁中。"""
    # exclude_unset 是实际路由的调用方式，不能换成会丢弃清空动作的 exclude_none。
    body = TemplateUpdate.model_validate(patch)
    # 核对 expected、body.model_dump 满足 update_schema_keeps_partial_patch_semantics 的预期契约
    assert body.model_dump(exclude_unset=True) == expected
    # 核对 body.model_fields_set、set、patch 满足 update_schema_keeps_partial_patch_semantics 的预期契约
    assert body.model_fields_set == set(patch)


@pytest.mark.asyncio
@pytest.mark.parametrize("patch", INVALID_PATCHES)
async def test_service_validates_entire_patch_before_mutating(patch: dict[str, Any]) -> None:
    """绕过 HTTP 直接调用服务，也不能留下半份修改或提交数据库。"""
    # 把合法变更排在无效字段前，检测边校验边赋值导致的半更新。
    original = {"name": "原名称", "is_active": True, "description": "原描述"}
    # 为 service_validates_entire_patch_before_mutating 准备 item 场景数据
    item = SimpleNamespace(**original)
    # 为 service_validates_entire_patch_before_mutating 准备 db 场景数据
    db = SimpleNamespace(commit=AsyncMock(), refresh=AsyncMock())
    # 为 service_validates_entire_patch_before_mutating 准备 values 场景数据
    values = {"description": "不应保存", "name": "不应保存", **patch}
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 service_validates_entire_patch_before_mutating 通过
    with pytest.raises(BusinessError) as caught:
        # 等待 ApprovalService.update_template 完成 test_service_validates_entire_patch_before_mutating 此阶段的边界操作
        await ApprovalService.update_template(db, item, values)
    # 核对 caught.value.code 满足 service_validates_entire_patch_before_mutating 的预期契约
    assert caught.value.code == 422
    # 核对 original、vars、item 满足 service_validates_entire_patch_before_mutating 的预期契约
    assert vars(item) == original
    # 核对 service_validates_entire_patch_before_mutating 的调用或失败契约，防止仅返回成功而漏验副作用
    db.commit.assert_not_awaited()
    # 核对 service_validates_entire_patch_before_mutating 的调用或失败契约，防止仅返回成功而漏验副作用
    db.refresh.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("patch,expected", VALID_PATCHES)
async def test_service_preserves_omission_false_and_description_clear(
    patch: dict[str, Any], expected: dict[str, Any]
) -> None:
    """三个共享入口沿用同一更新合同，非目标字段保持原值。"""
    # 使用实际服务赋值逻辑；事务持久化另由真实 MySQL 回归验证。
    original = {"name": "原名称", "is_active": True, "description": "原描述"}
    # 为 service_preserves_omission_false_and_description_clear 准备 item 场景数据
    item = SimpleNamespace(**original)
    # 为 service_preserves_omission_false_and_description_clear 准备 db 场景数据
    db = SimpleNamespace(commit=AsyncMock(), refresh=AsyncMock())
    # 等待 ApprovalService.update_template 完成 test_service_preserves_omission_false_and_description_clear 此阶段的边界操作
    await ApprovalService.update_template(db, item, patch)
    # 核对 vars、item、original、expected 满足 service_preserves_omission_false_and_description_clear 的预期契约
    assert vars(item) == {**original, **expected}
    # 核对 service_preserves_omission_false_and_description_clear 的调用或失败契约，防止仅返回成功而漏验副作用
    db.commit.assert_awaited_once()


def test_openapi_marks_only_description_as_nullable() -> None:
    """公开契约须与真实输入校验一致：字段可省略，但名称和状态不可为空。"""
    # 使用 FastAPI 实际生成的模型，防止仅加运行时校验而仍向前端声明 nullable。
    app = FastAPI()
    # 调用 app.include_router 完成 test_openapi_marks_only_description_as_nullable 此阶段的边界操作
    app.include_router(router)
    # 为 openapi_marks_only_description_as_nullable 准备 schema 场景数据
    schema = app.openapi()["components"]["schemas"]["TemplateUpdate"]
    # 核对 schema.get 满足 openapi_marks_only_description_as_nullable 的预期契约
    assert not schema.get("required")
    # 核对 schema 满足 openapi_marks_only_description_as_nullable 的预期契约
    assert schema["properties"]["name"]["type"] == "string"
    # 核对 schema 满足 openapi_marks_only_description_as_nullable 的预期契约
    assert schema["properties"]["is_active"]["type"] == "boolean"
    # 核对 part、schema 满足 openapi_marks_only_description_as_nullable 的预期契约
    assert {part["type"] for part in schema["properties"]["description"]["anyOf"]} == {"string", "null"}
