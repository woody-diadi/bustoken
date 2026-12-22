"""MySQL native-evidence predicates shared by aggregate and filter queries."""

# 装配 Any 依赖，使 cache_observation_sql 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Numeric, and_, case, cast, func, or_


# 定义函数 cache_expressions，接收 attempt
def cache_expressions(attempt: Any) -> tuple[Any, Any, Any]:
    # 保存 snapshot 的阶段状态，供 cache_expressions 后续判断与输出复用
    snapshot = attempt.raw_usage_snapshot
    # 经 func.json_extract 取得 usage，供 cache_expressions 后续步骤使用
    usage = func.json_extract(snapshot, "$.provider_usage")
    # 经 func.json_unquote 取得 protocol，供 cache_expressions 后续步骤使用
    protocol = func.json_unquote(func.json_extract(snapshot, "$.protocol"))

    # 定义函数 get，接收 path
    def get(path: str) -> Any:
        # 将 func.json_extract、usage、path 交还调用方，作为 get 的处理结果
        return func.json_extract(usage, path)

    # 定义函数 first，接收 primary, fallback
    def first(primary: str, fallback: str) -> Any:
        # 将 case、get、primary、fallback、func.json_contains_path 交还调用方，作为 first 的处理结果
        return case((func.json_contains_path(usage, "one", primary) == 1, get(primary)), else_=get(fallback))

    # 定义函数 count，接收 value
    def count(value: Any) -> Any:
        # 经 func.json_unquote 取得 text，供 count 后续步骤使用
        text = func.json_unquote(value)
        # 经 and_ 取得 valid，供 count 后续步骤使用
        valid = and_(
            func.json_type(value).in_(["INTEGER", "STRING"]),
            text.op("REGEXP")("^[0-9]+$"),
            func.char_length(text) <= 19,
        )
        # 将 case、valid、cast、text、Numeric 交还调用方，作为 count 的处理结果
        return case((valid, cast(text, Numeric(65, 0))), else_=None)

    # 保存 is_anthropic 的阶段状态，供 cache_expressions 后续判断与输出复用
    is_anthropic = protocol == "anthropic_messages"
    # 经 protocol.in_ 取得 is_openai，供 cache_expressions 后续步骤使用
    is_openai = protocol.in_(["openai_chat", "openai_responses"])
    # 按查询约定提取 details，让后续逻辑区分空结果和实际记录
    details = first("$.prompt_tokens_details", "$.input_tokens_details")
    # 经 count 取得 raw_input，供 cache_expressions 后续步骤使用
    raw_input = count(case((is_anthropic, get("$.input_tokens")), else_=first("$.prompt_tokens", "$.input_tokens")))
    # 保存 has_hit 的阶段状态，供 cache_expressions 后续判断与输出复用
    has_hit = func.json_contains_path(usage, "one", "$.prompt_cache_hit_tokens") == 1
    # 保存 has_miss 的阶段状态，供 cache_expressions 后续判断与输出复用
    has_miss = func.json_contains_path(usage, "one", "$.prompt_cache_miss_tokens") == 1
    # 经 count 取得 hit，供 cache_expressions 后续步骤使用
    hit = count(get("$.prompt_cache_hit_tokens"))
    # 经 count 取得 miss，供 cache_expressions 后续步骤使用
    miss = count(get("$.prompt_cache_miss_tokens"))
    # 经 case 取得 read，供 cache_expressions 后续步骤使用
    read = case(
        (is_anthropic, count(get("$.cache_read_input_tokens"))),
        (
            func.json_contains_path(details, "one", "$.cached_tokens") == 1,
            count(func.json_extract(details, "$.cached_tokens")),
        ),
        (has_hit, hit),
        (has_miss, raw_input - miss),
        else_=None,
    )
    # 经 case 取得 creation，供 cache_expressions 后续步骤使用
    creation = case(
        (
            func.json_contains_path(usage, "one", "$.cache_creation_input_tokens") == 1,
            count(get("$.cache_creation_input_tokens")),
        ),
        else_=0,
    )
    # 经 case 取得 total，供 cache_expressions 后续步骤使用
    total = case((is_anthropic, raw_input + read + creation), else_=raw_input)
    # 经 func.coalesce 取得 known，供 cache_expressions 后续步骤使用
    known = func.coalesce(
        and_(
            attempt.status == "succeeded",
            attempt.usage_quality == "exact",
            (is_anthropic | is_openai),
            read.is_not(None),
            total.is_not(None),
            read >= 0,
            read <= total,
            or_(is_anthropic, and_(or_(~has_hit, hit == read), or_(~has_miss, miss + read == raw_input))),
        ),
        False,
    )
    # 将 known、read、total 交还调用方，作为 cache_expressions 的处理结果
    return known, read, total
