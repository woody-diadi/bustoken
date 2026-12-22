"""按现有逐服务执行证据聚合质量指标，不将阶段决定或阶段耗时归给某一个服务。"""

# 模块说明：实现 content_safety_statistics 的职责、边界和可观察行为。

# 装配 Sequence 依赖，使 content_safety_statistics 使用标准接口完成其职责
from collections.abc import Sequence

# 装配 Any 依赖，使 content_safety_statistics 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import BigInteger, and_, case, cast, func, literal, literal_column, select, true, union_all

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.sql import Select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.sql.elements import ColumnElement

# 复用共享边界 app.domains.integrations.models，避免在本模块复制其规则
from app.domains.integrations.models import ContentValidationEvent


# 业务意图：严格区分 JSON 数字、字符串、布尔及缺失值，两种方言使用各自的类型函数。
def _json_kind(document: Any, path: str, sqlite: bool) -> Any:
    """严格区分 JSON 数字、字符串、布尔及缺失值，两种方言使用各自的类型函数。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return func.lower(func.json_type(document, path) if sqlite else func.json_type(func.json_extract(document, path)))


# 业务意图：取出标量，MySQL 的 JSON 字符串必须显式去引号。
def _json_value(document: Any, path: str, sqlite: bool) -> Any:
    """取出标量，MySQL 的 JSON 字符串必须显式去引号。"""
    # 调用 json_extract 获取 value，供后续业务分支继续处理。
    value = func.json_extract(document, path)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value if sqlite else func.json_unquote(value)


# 业务意图：只使用非负耗时或正整数身份，不把布尔、字符串或异常对象强转成 ID。
def _integer(document: Any, field: str, sqlite: bool, *, minimum: int = 1) -> Any:
    """只使用非负耗时或正整数身份，不把布尔、字符串或异常对象强转成 ID。"""
    # 准备 path，作为当前流程的中间状态或输出数据。
    path = f"$.{field}"
    # 调用 cast 获取 value，供后续业务分支继续处理。
    value = cast(_json_value(document, path, sqlite), BigInteger)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return case((and_(_json_kind(document, path, sqlite) == "integer", value >= minimum), value))


# 业务意图：在数据库展开该来源的证据数组，只投影统计字段，避免读取原始响应正文。
def _attempts(source: str, conditions: Sequence[ColumnElement[bool]], sqlite: bool) -> Select[Any]:
    """在数据库展开该来源的证据数组，只投影统计字段，避免读取原始响应正文。"""
    # 准备 document，作为当前流程的中间状态或输出数据。
    document = (
        ContentValidationEvent.provider_response_json if source == "cloud" else ContentValidationEvent.llm_response_json
    )
    # 调用 case 获取 array，供后续业务分支继续处理。
    array = case(
        (
            and_(_integer(document, "version", sqlite) == 1, _json_kind(document, "$.attempts", sqlite) == "array"),
            func.json_extract(document, "$.attempts"),
        ),
        else_="[]",
    )
    # 准备 item，作为当前流程的中间状态或输出数据。
    item: ColumnElement[Any]
    # 根据 sqlite 选择对应业务分支。
    if sqlite:
        # 调用 alias 获取 entries，供后续业务分支继续处理。
        entries = func.json_each(array).table_valued("value", "type").alias(f"{source}_attempts")
        # json_each 对字符串返回未编码文本，先替换非对象项以免 json_extract 抛错。
        item = case((entries.c.type == "object", entries.c.value), else_="{}")
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 alias 获取 entries，供后续业务分支继续处理。
        entries = (
            func.json_table(array, literal_column("'$[*]' COLUMNS (value JSON PATH '$')"))
            .table_valued("value")
            .alias(f"{source}_attempts")
        )
        # 准备 item，作为当前流程的中间状态或输出数据。
        item = entries.c.value
    # 准备 provider_id，作为当前流程的中间状态或输出数据。
    provider_id = _integer(item, "provider_id", sqlite) if source == "cloud" else literal(None)
    # 准备 pool_id，作为当前流程的中间状态或输出数据。
    pool_id = _integer(item, "account_pool_id", sqlite) if source == "local_llm" else literal(None)
    # 准备 model_id，作为当前流程的中间状态或输出数据。
    model_id = _integer(item, "provider_model_id", sqlite) if source == "local_llm" else literal(None)
    # 根据 source == 'local_llm' 选择对应业务分支。
    if source == "local_llm":
        # 调用 and_ 获取 identified，供后续业务分支继续处理。
        identified = and_(pool_id.is_not(None), model_id.is_not(None))
        # 准备 (pool_id, model_id)，作为当前流程的中间状态或输出数据。
        pool_id, model_id = case((identified, pool_id)), case((identified, model_id))
    # 准备 name，作为当前流程的中间状态或输出数据。
    name = (
        case(
            (
                _json_kind(item, "$.provider", sqlite).in_(("text", "string")),
                func.substr(_json_value(item, "$.provider", sqlite), 1, 32),
            )
        )
        if source == "cloud"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else literal(None)
    )
    # 调用 _json_value 获取 status，供后续业务分支继续处理。
    status = _json_value(item, "$.status", sqlite)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return (
        select(
            literal(source).label("source"),
            provider_id.label("provider_id"),
            pool_id.label("account_pool_id"),
            model_id.label("provider_model_id"),
            name.label("provider"),
            status.label("status"),
            _integer(item, "latency_ms", sqlite, minimum=0).label("latency_ms"),
        )
        .select_from(ContentValidationEvent)
        .join(entries, true())
        .where(*conditions, _json_value(item, "$.source", sqlite) == source, status.in_(("success", "error")))
    )


# 业务意图：按云服务 ID 或本地资源池＋模型聚合所有执行尝试，不截断事件或尝试数量。
def provider_statistics_query(conditions: Sequence[ColumnElement[bool]], *, sqlite: bool) -> Select[Any]:
    """按云服务 ID 或本地资源池＋模型聚合所有执行尝试，不截断事件或尝试数量。"""
    # 调用 subquery 获取 attempts，供后续业务分支继续处理。
    attempts = union_all(_attempts("cloud", conditions, sqlite), _attempts("local_llm", conditions, sqlite)).subquery()
    # 准备 identity，作为当前流程的中间状态或输出数据。
    identity = [attempts.c.source, attempts.c.provider_id, attempts.c.account_pool_id, attempts.c.provider_model_id]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return (
        select(
            *identity,
            func.max(attempts.c.provider).label("provider"),
            func.count().label("requests"),
            func.sum(case((attempts.c.status == "error", 1), else_=0)).label("failures"),
            func.avg(attempts.c.latency_ms).label("avg_latency_ms"),
        )
        .group_by(*identity)
        .order_by(*identity)
    )


# 业务意图：输出公开服务指标；身份无法确定的失败单独计数，不伪造服务归属。
async def provider_statistics(
    db: AsyncSession,
    conditions: Sequence[ColumnElement[bool]],
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """输出公开服务指标；身份无法确定的失败单独计数，不伪造服务归属。"""
    # 调用 all 获取 rows，供后续业务分支继续处理。
    rows = (
        (await db.execute(provider_statistics_query(conditions, sqlite=db.get_bind().dialect.name == "sqlite")))
        .mappings()
        .all()
    )
    # 准备 providers，作为当前流程的中间状态或输出数据。
    providers = []
    # 准备 unattributed，作为当前流程的中间状态或输出数据。
    unattributed = {"cloud": 0, "local_llm": 0}
    # 遍历 rows，逐项执行当前集合的处理逻辑。
    for row in rows:
        # 根据 row['provider_id'] is None and row['account_pool_id'] is None 选择对应业务分支。
        if row["provider_id"] is None and row["account_pool_id"] is None:
            # 调用 int 获取 unattributed[row['source']]，供后续业务分支继续处理。
            unattributed[row["source"]] += int(row["failures"])
            # 根据当前条件调整循环控制流。
            continue
        # 调用 append 完成当前阶段的外部交互或状态处理。
        providers.append(
            {
                "source": row["source"],
                "provider_id": row["provider_id"],
                "account_pool_id": row["account_pool_id"],
                "provider_model_id": row["provider_model_id"],
                "provider": row["provider"],
                "requests": int(row["requests"]),
                "failures": int(row["failures"]),
                "failure_rate": int(row["failures"]) / int(row["requests"]),
                "avg_latency_ms": round(float(row["avg_latency_ms"]), 2) if row["avg_latency_ms"] is not None else None,
            }
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return providers, unattributed
