"""Enterprise-scoped collection import planning; omitted new dimensions are zero."""

# 装配 dataclass 依赖，使 price_imports 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 get_args 依赖，使 price_imports 使用标准接口完成其职责
from typing import get_args

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import DIMENSION_UNITS

# 复用共享边界 app.domains.accounting.payg_schedule，避免在本模块复制其规则
from app.domains.accounting.payg_schedule import Dimension

# 复用共享边界 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import ModelCollection, QuotaEqModelRate

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError


# 定义 ImportMetadata，集中描述该类型的数据与行为
@dataclass
class ImportMetadata:
    # 固定 models 的字段类型边界，供构造与后续校验保持一致
    models: dict
    # 为 price_imports 固定 tier_rules 的成员与顺序，后续处理以此集合为边界
    tier_rules: tuple = ()


# 定义异步函数 load_import_metadata，接收 session, owner, items
async def load_import_metadata(session, owner, items):
    # 按此处筛选与映射规则准备 codes，限定后续处理的数据范围
    codes = {item.model for item in items}
    # 按查询约定提取 models，让后续逻辑区分空结果和实际记录
    models = (
        await session.scalars(
            select(ModelCollection)
            .where(
                ModelCollection.enterprise_id == owner,
                ModelCollection.code.in_(codes),
                ModelCollection.status.in_(["draft", "active", "disabled"]),
            )
            .with_for_update(read=True)
            .execution_options(populate_existing=True)
        )
    ).all()
    # 将 ImportMetadata、model.code、models 交还调用方，作为 load_import_metadata 的处理结果
    return ImportMetadata({model.code: model for model in models})


# 定义函数 plan_import_item，接收 item, metadata, existing
def plan_import_item(item, metadata, existing):

    # 复用共享边界 app.domains.accounting.model_prices，避免在本模块复制其规则
    from app.domains.accounting.model_prices import price_payload

    # 经 metadata.models.get 取得 model，供 plan_import_item 后续步骤使用
    model = metadata.models.get(item.model)
    # 用 model 守住此处前置约束，不满足合法路径时立即拒绝继续
    if model is None:
        # 终止 plan_import_item 此条失败路径，将异常交给调用方决定后续处理
        raise ApiBoundaryError("payg_import_model_unknown", message=f"{item.model}: collection")
    # 为 plan_import_item 固定 (changes, items) 的成员与顺序，后续处理以此集合为边界
    changes, items = [], []
    # 为 plan_import_item 固定 counts 的成员与顺序，后续处理以此集合为边界
    counts = {"added": 0, "updated": 0, "skipped": 0}
    # 逐轮处理 get_args、Dimension，使 plan_import_item 按声明的范围推进
    for dimension in get_args(Dimension):
        # 为 plan_import_item 固定 key 的成员与顺序，后续处理以此集合为边界
        key = (model.id, item.service_tier, dimension)
        # 经 existing.get 取得 old，供 plan_import_item 后续步骤使用
        old = existing.get(key)
        # Partial updates preserve absent fields. New plans explicitly materialize every zero.
        if dimension not in item.prices and old is not None:
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 经 item.prices.get 取得 price，供 plan_import_item 后续步骤使用
        price = item.prices.get(dimension)
        # 保存 unit 的阶段状态，供 plan_import_item 后续判断与输出复用
        unit = (
            price.unit_size
            if price
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else (str(old.unit_size) if old else "1000000" if dimension.endswith("_tokens") else "1")
        )
        # 保存 amount 的阶段状态，供 plan_import_item 后续判断与输出复用
        amount = (price.price or "0") if price else "0"
        # 经 dict 取得 data，供 plan_import_item 后续步骤使用
        data = dict(
            collection_id=model.id,
            service_tier=item.service_tier,
            usage_dimension=dimension,
            quantity_unit=DIMENSION_UNITS[dimension],
            unit_size=unit,
            price_amount=amount,
            currency=item.currency,
        )
        # 经 QuotaEqModelRate 取得 candidate，供 plan_import_item 后续步骤使用
        candidate = QuotaEqModelRate(**data)
        # 保存 outcome 的阶段状态，供 plan_import_item 后续判断与输出复用
        outcome = "added" if old is None else "skipped" if price_payload(old) == price_payload(candidate) else "updated"
        # 推进 counts[outcome] 的累计状态，让后续判定包含本轮处理结果
        counts[outcome] += 1
        # 通过 items.append 维护 plan_import_item 的阶段集合，使后续成员处理基于最新状态
        items.append(
            {
                "model": item.model,
                "service_tier": item.service_tier,
                "dimension": dimension,
                "outcome": outcome,
                "old": price_payload(old) if old else None,
                "new": price_payload(candidate),
            }
        )
        # 依据 outcome 区分处理路径，保证 plan_import_item 只执行适用分支
        if outcome != "skipped":
            # 通过 changes.append 维护 plan_import_item 的阶段集合，使后续成员处理基于最新状态
            changes.append((key, data))
    # 将 changes、counts、items 交还调用方，作为 plan_import_item 的处理结果
    return {**counts, "items": items, "warnings": []}, changes
