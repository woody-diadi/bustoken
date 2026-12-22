"""F12：预算跨字段、内部调用、HTTP 翻译及异常响应边界。"""

# 只替换存储接口，校验、路由、语言中间件与错误包络全部使用生产实现。
from datetime import datetime

# 装配 Decimal 依赖，使 test_financial_budget_boundaries 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_financial_budget_boundaries 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_financial_budget_boundaries 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock, Mock 依赖，使 test_financial_budget_boundaries 使用标准接口完成其职责
from unittest.mock import AsyncMock, Mock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import ValidationError

# 装配 pytest 依赖，使 test_financial_budget_boundaries 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import IntegrityError, OperationalError

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.core.middleware，避免在本模块复制其规则
from app.core.middleware import LanguageMiddleware

# 复用真实实现 app.core.response，避免在本模块复制其规则
from app.core.response import _current_language

# 复用真实实现 app.domains.costing，避免在本模块复制其规则
from app.domains.costing import api

# 复用真实实现 app.domains.costing.budget_mutations，避免在本模块复制其规则
from app.domains.costing.budget_mutations import create_financial_budget_draft

# 复用真实实现 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import CostingError

# 复用真实实现 app.domains.costing.schemas，避免在本模块复制其规则
from app.domains.costing.schemas import FinancialBudgetCreate

# 复用真实实现 app.i18n，避免在本模块复制其规则
from app.i18n import get_message


# 同一有效基线逐字段变坏，避免其他必填错误掩盖真正要覆盖的约束。
BASE: dict[str, Any] = {
    "enterprise_id": 1,
    "scope_type": "enterprise",
    "period_start": "2026-10-01T00:00:00Z",
    "period_end": "2026-10-02T00:00:00Z",
    "planned_amount": "10",
    "warning_ratio": "0.8",
}
# 为 financial_budget_boundaries 准备 INVALID 场景数据
INVALID: list[dict[str, Any]] = [
    {"period_end": BASE["period_start"]},
    {"period_end": "2026-09-30T00:00:00Z"},
    {"period_start": "2026-10-01T08:00:00+08:00", "period_end": BASE["period_start"]},
    {"scope_type": "department"},
    {"scope_type": "project"},
    {"scope_type": "unknown"},
    {"department_id": 10},
    {"project_id": 20},
    {"scope_type": "department", "department_id": 10, "project_id": 20},
    {"scope_type": "project", "department_id": 10, "project_id": 20},
]
# Invalid values intentionally span JSON scalar and container types.
value: Any
# 逐轮处理 此处限定的输入，使 test_financial_budget_boundaries 按声明的范围推进
for field in ("period_start", "period_end"):
    # 显式 Any 矩阵同时包含无效标量、容器、数字时间戳和非法日历日期。
    date_values: tuple[Any, ...] = (
        None,
        "",
        1,
        True,
        False,
        [],
        {},
        "0",
        "1760000000",
        "invalid",
        "2026-02-30T00:00:00Z",
        "0999-01-01T00:00:00Z",
    )
    # 推进 INVALID 的累计状态，让后续判定包含本轮处理结果
    INVALID += [{field: value} for value in date_values]
# 逐轮处理 此处限定的输入，使 test_financial_budget_boundaries 按声明的范围推进
for value in (None, "", "0", "2", "-0.1", "0.0000001", "0.1234561", "1.0000001", "1e-6", "NaN", True, 1, [], {}):
    # 通过 INVALID.append 维护 test_financial_budget_boundaries 的阶段集合，使后续成员处理基于最新状态
    INVALID.append({"warning_ratio": value})
# 逐轮处理 此处限定的输入，使 test_financial_budget_boundaries 按声明的范围推进
for field, scope in (("department_id", "department"), ("project_id", "project")):
    # ID 容器类型刻意非法，类型注解避免空容器干扰测试本身的静态推断。
    id_values: tuple[Any, ...] = (None, 0, -1, True, "1", 1.5, [], {})
    # 推进 INVALID 的累计状态，让后续判定包含本轮处理结果
    INVALID += [{"scope_type": scope, field: value} for value in id_values]
# 推进 INVALID 的累计状态，让后续判定包含本轮处理结果
INVALID += [{"enterprise_id": value} for value in (0, -1, True, "1", 1.5)]


def storage() -> Any:
    """保存调用计数，用来证明非法输入不会查询、add 或 commit。"""
    # 正常读取返回有效企业和同企业主体；具体测试再改变其失败路径。
    return SimpleNamespace(
        get=AsyncMock(return_value=SimpleNamespace(base_currency="CNY", config={})),
        flush=AsyncMock(),
        scalar=AsyncMock(return_value=10),
        add=Mock(),
        commit=AsyncMock(),
        refresh=AsyncMock(),
        rollback=AsyncMock(),
    )


@pytest.mark.parametrize("patch", INVALID)
async def test_invalid_budget_rejected_by_schema_and_internal_entry(patch: dict[str, Any]) -> None:
    """绕过 HTTP 的字典调用也必须在任何数据库操作前拒绝完整非法补丁。"""
    # 同一载荷分别走外部模型和真实内部写入入口，避免只保护其中一个。
    body = {**BASE, **patch}
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 invalid_budget_rejected_by_schema_and_internal_entry 通过
    with pytest.raises(ValidationError):
        # 调用 FinancialBudgetCreate.model_validate 完成 test_invalid_budget_rejected_by_schema_and_internal_entry 此阶段的边界操作
        FinancialBudgetCreate.model_validate(body)
    # 为 invalid_budget_rejected_by_schema_and_internal_entry 准备 db 场景数据
    db = storage()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 invalid_budget_rejected_by_schema_and_internal_entry 通过
    with pytest.raises(CostingError) as caught:
        # 等待 create_financial_budget_draft 完成 test_invalid_budget_rejected_by_schema_and_internal_entry 此阶段的边界操作
        await create_financial_budget_draft(db, enterprise_id=1, actor_user_id=101, payload=body)
    # 核对 caught.value.status_code、caught.value.code 满足 invalid_budget_rejected_by_schema_and_internal_entry 的预期契约
    assert caught.value.status_code == 422 and caught.value.code == "financial_budget_invalid"
    # 核对 invalid_budget_rejected_by_schema_and_internal_entry 的调用或失败契约，防止仅返回成功而漏验副作用
    db.get.assert_not_awaited()
    # 核对 invalid_budget_rejected_by_schema_and_internal_entry 的调用或失败契约，防止仅返回成功而漏验副作用
    db.scalar.assert_not_awaited()
    # 核对 invalid_budget_rejected_by_schema_and_internal_entry 的调用或失败契约，防止仅返回成功而漏验副作用
    db.add.assert_not_called()
    # 核对 invalid_budget_rejected_by_schema_and_internal_entry 的调用或失败契约，防止仅返回成功而漏验副作用
    db.commit.assert_not_awaited()


@pytest.mark.parametrize("ratio", ["0.000001", "0.8", "1", "01.0000000", "0.8000000", "0.123456"])
@pytest.mark.parametrize(
    "scope,subject", [("enterprise", {}), ("department", {"department_id": 10}), ("project", {"project_id": 20})]
)
async def test_valid_budget_keeps_exact_values_and_utc(ratio: str, scope: str, subject: dict[str, int]) -> None:
    """合法比例包括最小正数、1及无损尾随零，保存不能使用 float 或改变范围。"""
    # 为 valid_budget_keeps_exact_values_and_utc 准备 body 场景数据
    body = {
        **BASE,
        **subject,
        "scope_type": scope,
        "warning_ratio": ratio,
        "planned_amount": "0",
        "period_start": "2026-10-01T08:00:00+08:00",
        "period_end": "2026-10-01T01:00:00Z",
    }
    # 为 valid_budget_keeps_exact_values_and_utc 准备 db 场景数据
    db = storage()
    # 为 valid_budget_keeps_exact_values_and_utc 准备 saved 场景数据
    saved = await create_financial_budget_draft(db, enterprise_id=1, actor_user_id=101, payload=body)
    # 核对 saved.period_start、saved.period_end、datetime 满足 valid_budget_keeps_exact_values_and_utc 的预期契约
    assert saved.period_start == datetime(2026, 10, 1) and saved.period_end == datetime(2026, 10, 1, 1)
    # 核对 saved.warning_ratio、saved.planned_amount、Decimal、ratio 满足 valid_budget_keeps_exact_values_and_utc 的预期契约
    assert saved.warning_ratio == Decimal(ratio) and saved.planned_amount == Decimal(0)
    # 核对 saved.scope_type、scope、saved.status、saved.base_currency 满足 valid_budget_keeps_exact_values_and_utc 的预期契约
    assert saved.scope_type == scope and saved.status == "draft" and saved.base_currency == "CNY"
    # 核对 valid_budget_keeps_exact_values_and_utc 的调用或失败契约，防止仅返回成功而漏验副作用
    db.commit.assert_awaited_once()
    # 核对 valid_budget_keeps_exact_values_and_utc 的调用或失败契约，防止仅返回成功而漏验副作用
    db.refresh.assert_awaited_once_with(saved)
    # 核对 valid_budget_keeps_exact_values_and_utc 的调用或失败契约，防止仅返回成功而漏验副作用
    db.rollback.assert_not_awaited()


async def test_constructed_invalid_model_cannot_bypass_internal_validation() -> None:
    """已构造模型也重新校验，不能把 model_construct 当可信请求。"""
    # 构造一个绕过 Pydantic 的实例，内部服务仍应拒绝且不留下 ORM 待写数据。
    body = FinancialBudgetCreate.model_construct(
        **{**FinancialBudgetCreate.model_validate(BASE).model_dump(), "warning_ratio": "2"}
    )
    # 为 constructed_invalid_model_cannot_bypass_internal_validation 准备 db 场景数据
    db = storage()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 constructed_invalid_model_cannot_bypass_internal_validation 通过
    with pytest.raises(CostingError, match="financial_budget_invalid"):
        # 等待 create_financial_budget_draft 完成 test_constructed_invalid_model_cannot_bypass_internal_validation 此阶段的边界操作
        await create_financial_budget_draft(db, enterprise_id=1, actor_user_id=101, payload=body)
    # 核对 constructed_invalid_model_cannot_bypass_internal_validation 的调用或失败契约，防止仅返回成功而漏验副作用
    db.add.assert_not_called()


@pytest.mark.parametrize("scope,field", [("department", "department_id"), ("project", "project_id")])
async def test_missing_or_foreign_subject_is_rejected_before_insert(scope: str, field: str) -> None:
    """查询必须同时带主体及企业条件，不存在或跨企业主体均返回同一个404。"""
    # 为 missing_or_foreign_subject_is_rejected_before_insert 准备 db 场景数据
    db = storage()
    # 为 missing_or_foreign_subject_is_rejected_before_insert 准备 db.scalar.return_value 场景数据
    db.scalar.return_value = None
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 missing_or_foreign_subject_is_rejected_before_insert 通过
    with pytest.raises(CostingError) as caught:
        # 等待 create_financial_budget_draft 完成 test_missing_or_foreign_subject_is_rejected_before_insert 此阶段的边界操作
        await create_financial_budget_draft(
            db, enterprise_id=1, actor_user_id=101, payload={**BASE, "scope_type": scope, field: 20}
        )
    # 核对 caught.value.code、caught.value.status_code 满足 missing_or_foreign_subject_is_rejected_before_insert 的预期契约
    assert caught.value.code == "financial_budget_subject_not_found" and caught.value.status_code == 404
    # 为 missing_or_foreign_subject_is_rejected_before_insert 准备 query 场景数据
    query = db.scalar.call_args.args[0].compile()
    # 核对 query.params 满足 missing_or_foreign_subject_is_rejected_before_insert 的预期契约
    assert query.params == {"id_1": 20, "enterprise_id_1": 1}
    # 核对 missing_or_foreign_subject_is_rejected_before_insert 的调用或失败契约，防止仅返回成功而漏验副作用
    db.add.assert_not_called()
    # 核对 missing_or_foreign_subject_is_rejected_before_insert 的调用或失败契约，防止仅返回成功而漏验副作用
    db.commit.assert_not_awaited()
    # 核对 missing_or_foreign_subject_is_rejected_before_insert 的调用或失败契约，防止仅返回成功而漏验副作用
    db.rollback.assert_awaited_once()


def http_app(db: Any) -> FastAPI:
    """以真实路由和语言上下文验证用户收到的响应。"""
    # 企业主沿用正式鉴权；仅将依赖指向受控存储，防止测试访问任何配置数据库。
    app = FastAPI()
    # 调用 app.include_router 完成 http_app 此阶段的边界操作
    app.include_router(api.router)
    # 调用 app.add_middleware 完成 http_app 此阶段的边界操作
    app.add_middleware(LanguageMiddleware)
    # 为 http_app 绑定 app.dependency_overrides[get_db] 回调，使后续调用复用同一处理规则
    app.dependency_overrides[get_db] = lambda: db
    # 为 http_app 绑定 app.dependency_overrides[get_current_user] 回调，使后续调用复用同一处理规则
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=101, enterprise_id=1, role="enterprise_owner", is_admin=lambda: False
    )
    # 将 app 交还调用方，作为 http_app 的处理结果
    return app


@pytest.mark.parametrize("language", ["zh-CN", "en"])
async def test_http_validation_messages_are_localized_and_safe(language: str) -> None:
    """422 来自实际 HTTP 校验器，准确定位字段且无需触达存储。"""
    # 为 http_validation_messages_are_localized_and_safe 准备 db 场景数据
    db = storage()
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=http_app(… 内，退出时交还上下文管理器收尾
    async with AsyncClient(transport=ASGITransport(app=http_app(db)), base_url="http://f12.invalid") as client:
        # 逐轮处理 BASE，使 test_http_validation_messages_are_localized_and_safe 按声明的范围推进
        for patch, code, location in [
            ({"period_end": BASE["period_start"]}, "FINANCIAL_BUDGET_INTERVAL_INVALID", "period_end"),
            ({"warning_ratio": "0"}, "FINANCIAL_BUDGET_RATIO_INVALID", "warning_ratio"),
            ({"warning_ratio": "0.0000001"}, "FINANCIAL_BUDGET_RATIO_PRECISION", "warning_ratio"),
            ({"scope_type": "department"}, "FINANCIAL_BUDGET_SCOPE_INVALID", None),
        ]:
            # 中英文使用相同错误码，内容必须来自语言包而不是裸 key。
            response = await client.post(
                "/api/v1/financial-budget-periods", json={**BASE, **patch}, headers={"Accept-Language": language}
            )
            # 核对 response.status_code 满足 http_validation_messages_are_localized_and_safe 的预期契约
            assert response.status_code == 422, response.text
            # 为 http_validation_messages_are_localized_and_safe 准备 error 场景数据
            error = response.json()["detail"][0]
            # 核对 code、error、get_message、language 满足 http_validation_messages_are_localized_and_safe 的预期契约
            assert error["msg"] == get_message(code, lang=language) and error["msg"] != code
            # 依据 location 区分处理路径，保证 test_http_validation_messages_are_localized_and_safe 只执行适用分支
            if location:
                # 核对 error、location 满足 http_validation_messages_are_localized_and_safe 的预期契约
                assert error["loc"] == ["body", location]
    # 核对 http_validation_messages_are_localized_and_safe 的调用或失败契约，防止仅返回成功而漏验副作用
    db.add.assert_not_called()


@pytest.mark.parametrize("language", ["zh-CN", "en"])
@pytest.mark.parametrize("kind", ["integrity", "check", "operational", "runtime"])
async def test_http_database_errors_rollback_without_sql_or_parameters(language: str, kind: str) -> None:
    """模拟提交失败以覆盖数据库保底和未知故障响应，真实 MySQL 另做验收。"""
    # 为 http_database_errors_rollback_without_sql_or_parameters 准备 db 场景数据
    db = storage()
    # 为 http_database_errors_rollback_without_sql_or_parameters 准备 marker 场景数据
    marker = "f12-private-parameter"
    # CHECK 的精确3819可识别，其他 OperationalError 仍是内部故障而非用户冲突。
    failures = {
        "integrity": IntegrityError(
            "INSERT INTO financial_budget_periods", {"private": marker}, RuntimeError("constraint failed")
        ),
        "check": OperationalError(
            "INSERT INTO financial_budget_periods", {"private": marker}, RuntimeError(3819, marker)
        ),
        "operational": OperationalError("SELECT private", {"private": marker}, RuntimeError(2013, marker)),
        "runtime": RuntimeError(marker),
    }
    # 为 http_database_errors_rollback_without_sql_or_parameters 准备 db.commit.side_effect 场景数据
    db.commit.side_effect = failures[kind]
    # 为 http_database_errors_rollback_without_sql_or_parameters 准备 constraint 场景数据
    constraint = kind in {"integrity", "check"}
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=http_app(… 内，退出时交还上下文管理器收尾
    async with AsyncClient(transport=ASGITransport(app=http_app(db)), base_url="http://f12.invalid") as client:
        # 保留 response 的实际执行结果，供 http_database_errors_rollback_without_sql_or_parameters 核对行为
        response = await client.post(
            "/api/v1/financial-budget-periods", json=BASE, headers={"Accept-Language": language}
        )
    # 为 http_database_errors_rollback_without_sql_or_parameters 准备 code 场景数据
    code = "financial_budget_write_conflict" if constraint else "financial_budget_create_failed"
    # 核对 response.status_code、constraint 满足 http_database_errors_rollback_without_sql_or_parameters 的预期契约
    assert response.status_code == (409 if constraint else 500), response.text
    # 核对 code、response.json 满足 http_database_errors_rollback_without_sql_or_parameters 的预期契约
    assert response.json()["data"]["error_code"] == code
    # 核对 get_message、response.json、code.upper、language 满足 http_database_errors_rollback_without_sql_or_parameters 的预期契约
    assert response.json()["message"] == get_message(code.upper(), lang=language)
    # 核对 marker、response.text 满足 http_database_errors_rollback_without_sql_or_parameters 的预期契约
    assert marker not in response.text and "INSERT" not in response.text and "parameters" not in response.text
    # 核对 http_database_errors_rollback_without_sql_or_parameters 的调用或失败契约，防止仅返回成功而漏验副作用
    db.rollback.assert_awaited_once()
    # 核对 http_database_errors_rollback_without_sql_or_parameters 的调用或失败契约，防止仅返回成功而漏验副作用
    db.refresh.assert_not_awaited()


def test_default_ratio_remains_valid_and_errors_restore_context() -> None:
    """缺省比例继续使用0.8；独立校验也可使用既有语言上下文。"""
    # 缺省和值为 null 必须分开：前者默认，后者已由非法矩阵拒绝。
    body = dict(BASE)
    # 删除 body['warning_ratio']
    del body["warning_ratio"]
    # 核对 FinancialBudgetCreate.model_validate(…).warning_r…、FinancialBudg… 满足 default_ratio_remains_valid_and_errors_re…
    assert FinancialBudgetCreate.model_validate(body).warning_ratio == "0.8"
    # 为 default_ratio_remains_valid_and_errors_restore_context 准备 token 场景数据
    token = _current_language.set("en")
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 default_ratio_remains_valid_and_errors_restore_context 通过
        with pytest.raises(ValidationError) as caught:
            # 调用 FinancialBudgetCreate.model_validate 完成 test_default_ratio_remains_valid_and_errors_restore_context 此阶…
            FinancialBudgetCreate.model_validate({**BASE, "warning_ratio": "0"})
        # 核对 str、caught.value 满足 default_ratio_remains_valid_and_errors_restore_context 的预期契约
        assert "greater than 0" in str(caught.value)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 _current_language.reset 完成 test_default_ratio_remains_valid_and_errors_restore_context 此阶段的边界操作
        _current_language.reset(token)
