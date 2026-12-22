"""Validate budget drafts before mutation and keep database failures out of API responses."""

# 预算写入复用请求合同、精确金额和正式主体模型，不另建一套绕过 HTTP 的规则。
from decimal import Decimal

# 装配 logging 依赖，使 budget_mutations 使用标准接口完成其职责
import logging

# 装配 Any 依赖，使 budget_mutations 使用标准接口完成其职责
from typing import Any

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import ValidationError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import IntegrityError, OperationalError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.costing.budget_warnings import DEFAULT_RATIO, set_source

# 复用共享边界 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import CostingError

# 复用共享边界 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import FinancialBudgetPeriod

# 复用共享边界 app.domains.costing.schemas，避免在本模块复制其规则
from app.domains.costing.schemas import FinancialBudgetCreate

# 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import Department, Project

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# Offset removal belongs only at the persistence boundary, after request validation.
from app.utils.time_utils import db_datetime


# 完整数据库异常仅写服务日志；领域错误只携带稳定代码与安全字段信息。
logger = logging.getLogger(__name__)


def validate_budget_create(payload: Any) -> FinancialBudgetCreate:
    """Revalidate plain dictionaries and model instances before any ORM mutation."""
    # model_construct 或字段赋值可绕过模型初次校验，实例也必须重新验证快照。
    source = payload.model_dump(exclude_unset=True) if isinstance(payload, FinancialBudgetCreate) else payload
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将 FinancialBudgetCreate.model_validate、source 交还调用方，作为 validate_budget_create 的处理结果
        return FinancialBudgetCreate.model_validate(source)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except ValidationError as error:
        # 不回传原始输入或异常对象；字段、错误类型和已翻译提示足以定位问题。
        details = [
            {"field": ".".join(map(str, item["loc"])), "code": item["type"], "message": item["msg"]}
            for item in error.errors()
        ]
        # 终止 validate_budget_create 此条失败路径，将异常交给调用方决定后续处理
        raise CostingError("financial_budget_invalid", status_code=422, details={"errors": details}) from error


async def create_financial_budget_draft(
    db: AsyncSession, *, enterprise_id: int, actor_user_id: int, payload: Any
) -> FinancialBudgetPeriod:
    """Create one validated, tenant-bound draft and roll back failed writes."""
    # 完整输入校验发生在读取或改动 ORM 前，内部直调也不能依赖数据库兜底。
    body = validate_budget_create(payload)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 所有归属判断以鉴权后解析的企业为准，不接受客户端的任意主体关联。
        enterprise = await db.get(Enterprise, enterprise_id, with_for_update=True, populate_existing=True)
        # 用 enterprise 守住此处前置约束，不满足合法路径时立即拒绝继续
        if enterprise is None:
            # 终止 create_financial_budget_draft 此条失败路径，将异常交给调用方决定后续处理
            raise CostingError("enterprise_not_found", status_code=404)
        # 保存 scope_id 的阶段状态，供 create_financial_budget_draft 后续判断与输出复用
        scope_id = body.department_id if body.scope_type == "department" else body.project_id
        # 依据 body.scope_type 区分处理路径，保证 create_financial_budget_draft 只执行适用分支
        if body.scope_type != "enterprise":
            # 保存 subject 的阶段状态，供 create_financial_budget_draft 后续判断与输出复用
            subject = Department if body.scope_type == "department" else Project
            # 异步调用完成后保留 exists，供 create_financial_budget_draft 后续步骤使用
            exists = await db.scalar(
                select(subject.id).where(
                    subject.id == scope_id,
                    subject.enterprise_id == enterprise_id,
                )
            )
            # 不存在和跨企业使用同一个 404，避免暴露另一企业的主体信息。
            if exists is None:
                # 终止 create_financial_budget_draft 此条失败路径，将异常交给调用方决定后续处理
                raise CostingError(
                    "financial_budget_subject_not_found", status_code=404, details={"field": body.scope_type + "_id"}
                )
        # 保留企业本位币快照及现有 draft 状态；日期已是 UTC，比例已证明不会被舍入。
        model = FinancialBudgetPeriod(
            enterprise_id=enterprise_id,
            scope_type=body.scope_type,
            scope_key="enterprise" if body.scope_type == "enterprise" else f"{body.scope_type}:{scope_id}",
            department_id=body.department_id,
            project_id=body.project_id,
            period_start=db_datetime(body.period_start),
            period_end=db_datetime(body.period_end),
            base_currency=enterprise.base_currency,
            planned_amount=Decimal(body.planned_amount),
            warning_ratio=Decimal(body.warning_ratio),
            status="draft",
            created_by_user_id=actor_user_id,
        )
        # 通过 db.add 维护 create_financial_budget_draft 的阶段集合，使后续成员处理基于最新状态
        db.add(model)
        if model.warning_ratio == DEFAULT_RATIO and model.planned_amount > 0:
            await db.flush()
            set_source(enterprise, model.id, "budget" if "warning_ratio" in body.model_fields_set else "template")
        await db.commit()
        # commit 后显式刷新数据库生成字段，响应序列化不能触发异步懒加载。
        await db.refresh(model)
        # 将 model 交还调用方，作为 create_financial_budget_draft 的处理结果
        return model
    # 捕获此处列出的异常，按该分支的规则处理失败
    except CostingError:
        # 归属失败不留下活跃读取事务，已有领域错误码保持不变。
        await db.rollback()
        # 终止 create_financial_budget_draft 此条失败路径，将异常交给调用方决定后续处理
        raise
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception as error:
        # 外键/唯一键属于 IntegrityError；MySQL CHECK 在当前驱动中使用 OperationalError(3819)。
        await db.rollback()
        # 经 getattr 取得 args，供 create_financial_budget_draft 后续步骤使用
        args: tuple[Any, ...] = getattr(getattr(error, "orig", None), "args", ())
        # 保存 constraint 的阶段状态，供 create_financial_budget_draft 后续判断与输出复用
        constraint = isinstance(error, IntegrityError) or (
            isinstance(error, OperationalError) and bool(args) and args[0] == 3819
        )
        # 只将已识别的约束异常映射成409，其余数据库或内部故障仍为500，绝不回传驱动文本。
        code = "financial_budget_write_conflict" if constraint else "financial_budget_create_failed"
        # 记录 create_financial_budget_draft 此路径的可观察结果，供问题定位与运行追踪使用
        logger.exception(code)
        # 终止 create_financial_budget_draft 此条失败路径，将异常交给调用方决定后续处理
        raise CostingError(code, status_code=409 if constraint else 500) from error
