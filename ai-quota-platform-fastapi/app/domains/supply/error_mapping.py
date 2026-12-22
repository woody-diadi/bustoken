"""Bounded, provider-scoped transformations of upstream error messages."""

# RE2 已随项目的 CEL 运行时安装，使用线性匹配避免灾难性回溯阻塞代理请求。
from __future__ import annotations

# 装配 deepcopy 依赖，使 error_mapping 使用标准接口完成其职责
from copy import deepcopy

# 装配 dataclass 依赖，使 error_mapping 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 logging 依赖，使 error_mapping 使用标准接口完成其职责
import logging

# 装配 monotonic 依赖，使 error_mapping 使用标准接口完成其职责
from time import monotonic

# 装配 Any 依赖，使 error_mapping 使用标准接口完成其职责
from typing import Any

# 装配 re2 依赖，使 error_mapping 使用标准接口完成其职责
import re2

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import async_session

# 复用共享边界 app.domains.supply.error_mapping_models，避免在本模块复制其规则
from app.domains.supply.error_mapping_models import ProviderErrorMapping


# 约束控制面规模及单次响应的匹配预算，规则查询失败时保持原透传。
MAX_RULES = 100
# 保存 MATCH_BUDGET_SECONDS 的阶段状态，供 error_mapping 后续判断与输出复用
MATCH_BUDGET_SECONDS = 0.1
# 经 logging.getLogger 取得 logger，供 error_mapping 后续步骤使用
logger = logging.getLogger(__name__)


def compile_pattern(pattern: str) -> Any:
    """Compile the supported RE2 syntax without logging administrator-entered patterns."""
    # 编译错误返回配置页面，不由 C++ 引擎直接把用户输入打印到标准错误。
    options = re2.Options()
    # 保存 options.log_errors 的阶段状态，供 compile_pattern 后续判断与输出复用
    options.log_errors = False
    # 保存 options.max_mem 的阶段状态，供 compile_pattern 后续判断与输出复用
    options.max_mem = 1024 * 1024
    # 将 re2.compile、pattern、options 交还调用方，作为 compile_pattern 的处理结果
    return re2.compile(pattern, options=options)


@dataclass(frozen=True)
class MessageRule:
    """Immutable rule snapshot used for one response, including a long-lived stream."""

    # 第一次处理错误时冻结规则，配置修改不会使同一个流前后出现不同规则。
    id: int
    # 固定 match_type 的字段类型边界，供构造与后续校验保持一致
    match_type: str
    # 固定 pattern 的字段类型边界，供构造与后续校验保持一致
    pattern: str
    # 固定 replacement 的字段类型边界，供构造与后续校验保持一致
    replacement: str
    # 保存 compiled 的阶段状态，供 error_mapping 后续判断与输出复用
    compiled: Any = None

    def matches(self, message: str) -> bool:
        """Match exactly, or search using the already validated regular expression."""
        # 完全匹配不自动去空格或忽略大小写；正则仅决定命中，替换值始终作为字面量。
        return message == self.pattern if self.match_type == "exact" else self.compiled.search(message) is not None


def error_message_paths(payload: Any, *, http_error: bool = False) -> list[tuple[str, ...]]:
    """Find protocol error messages without touching normal assistant or tool messages."""
    # 只访问错误信封的明确路径，不递归匹配任意 message 字段。
    if not isinstance(payload, dict):
        # 将 此分支约定的值 交还调用方，作为 error_message_paths 的处理结果
        return []
    # 为 error_message_paths 固定 paths 的成员与顺序，后续处理以此集合为边界
    paths: list[tuple[str, ...]] = []
    # 经 payload.get 取得 error，供 error_message_paths 后续步骤使用
    error = payload.get("error")
    # 依据 isinstance、error、dict、str、error.get 区分处理路径，保证 error_message_paths 只执行适用分支
    if isinstance(error, dict) and isinstance(error.get("message"), str):
        # 通过 paths.append 维护 error_message_paths 的阶段集合，使后续成员处理基于最新状态
        paths.append(("error", "message"))
    # 经 payload.get 取得 response，供 error_message_paths 后续步骤使用
    response = payload.get("response")
    # 依据 isinstance、response、dict 区分处理路径，保证 error_message_paths 只执行适用分支
    if isinstance(response, dict):
        # 经 response.get 取得 nested，供 error_message_paths 后续步骤使用
        nested = response.get("error")
        # 依据 isinstance、nested、dict、str、nested.get 区分处理路径，保证 error_message_paths 只执行适用分支
        if isinstance(nested, dict) and isinstance(nested.get("message"), str):
            # 通过 paths.append 维护 error_message_paths 的阶段集合，使后续成员处理基于最新状态
            paths.append(("response", "error", "message"))
    # Responses 的 error 事件和 HTTP 错误兼容顶层 message。
    if (http_error or payload.get("type") in ("error", "response.failed")) and isinstance(payload.get("message"), str):
        # 通过 paths.append 维护 error_message_paths 的阶段集合，使后续成员处理基于最新状态
        paths.append(("message",))
    # 将 paths 交还调用方，作为 error_message_paths 的处理结果
    return paths


@dataclass(frozen=True)
class ResponseErrorMapper:
    """Apply only the first matching rule to each explicit error message."""

    # 供应商与企业身份来自实际派发结果，禁止通过客户端请求字段选择映射范围。
    enterprise_id: int | None = None
    # 保存 provider_id 的阶段状态，供 error_mapping 后续判断与输出复用
    provider_id: int | None = None
    # 为 error_mapping 固定 rules 的成员与顺序，后续处理以此集合为边界
    rules: tuple[MessageRule, ...] = ()

    def apply(self, payload: Any, *, http_error: bool = False) -> tuple[Any, list[int]]:
        """Return the original value on a miss; copy before modifying a matched message."""
        # 正常响应和空规则无需复制，计费证据引用的上游对象永不原地修改。
        if not self.rules:
            # 将 payload 交还调用方，作为 apply 的处理结果
            return payload, []
        # 保存 result 的阶段状态，供 apply 后续判断与输出复用
        result = payload
        # 为 apply 固定 matched 的成员与顺序，后续处理以此集合为边界
        matched: list[int] = []
        # 保存 deadline 的阶段状态，供 apply 后续判断与输出复用
        deadline = monotonic() + MATCH_BUDGET_SECONDS
        # 逐轮处理 error_message_paths、payload、http_error，使 apply 按声明的范围推进
        for path in error_message_paths(payload, http_error=http_error):
            # 保存 source 的阶段状态，供 apply 后续判断与输出复用
            source = payload
            # 逐轮处理 path，使 apply 按声明的范围推进
            for key in path:
                # 保存 source 的阶段状态，供 apply 后续判断与输出复用
                source = source[key]
            # 逐轮处理 self.rules，使 apply 按声明的范围推进
            for rule in self.rules:
                # 多条合法正则仍有累计预算；预算耗尽保留该响应原文，避免半套规则处理。
                if monotonic() >= deadline:
                    # 将 payload 交还调用方，作为 apply 的处理结果
                    return payload, []
                # 依据 rule.matches、source 区分处理路径，保证 apply 只执行适用分支
                if rule.matches(source):
                    # 依据 result、payload 区分处理路径，保证 apply 只执行适用分支
                    if result is payload:
                        # 经 deepcopy 取得 result，供 apply 后续步骤使用
                        result = deepcopy(payload)
                    # 保存 target 的阶段状态，供 apply 后续判断与输出复用
                    target = result
                    # 逐轮处理 path，使 apply 按声明的范围推进
                    for key in path[:-1]:
                        # 保存 target 的阶段状态，供 apply 后续判断与输出复用
                        target = target[key]
                    # 保存 target[path[-1]] 的阶段状态，供 apply 后续判断与输出复用
                    target[path[-1]] = rule.replacement
                    # 依据 rule.id、matched 区分处理路径，保证 apply 只执行适用分支
                    if rule.id not in matched:
                        # 通过 matched.append 维护 apply 的阶段集合，使后续成员处理基于最新状态
                        matched.append(rule.id)
                    # 结束当前循环，继续执行循环后的步骤
                    break
        # 将 result、matched 交还调用方，作为 apply 的处理结果
        return result, matched


async def _load_from_database(enterprise_id: int, provider_id: int) -> ResponseErrorMapper:
    """Read a rule snapshot; the cache owns failure handling and the query timeout."""
    # 独立短会话不持有网关记账事务或锁，异常交给缓存区分空规则与数据库故障。
    async with async_session() as db:
        # 按查询约定提取 rows，让后续逻辑区分空结果和实际记录
        rows = (
            await db.scalars(
                select(ProviderErrorMapping)
                .where(
                    ProviderErrorMapping.enterprise_id == enterprise_id,
                    ProviderErrorMapping.provider_id == provider_id,
                    ProviderErrorMapping.provider_scope_key == f"enterprise:{enterprise_id}",
                    ProviderErrorMapping.enabled.is_(True),
                    ProviderErrorMapping.deleted_at.is_(None),
                )
                .order_by(ProviderErrorMapping.priority.desc(), ProviderErrorMapping.id)
                .limit(MAX_RULES)
            )
        ).all()
        # 为 _load_from_database 固定 rules 的成员与顺序，后续处理以此集合为边界
        rules: list[MessageRule] = []
        # 逐轮处理 rows，使 _load_from_database 按声明的范围推进
        for row in rows:
            # 遗留或手动写库的无效规则也不能把上游错误替换成系统 500。
            try:
                # 保存 compiled 的阶段状态，供 _load_from_database 后续判断与输出复用
                compiled = compile_pattern(row.pattern) if row.match_type == "regex" else None
                # 依据 row.match_type 区分处理路径，保证 _load_from_database 只执行适用分支
                if row.match_type not in ("exact", "regex"):
                    # 跳过本轮剩余步骤，继续处理下一个循环成员
                    continue
                # 通过 rules.append 维护 _load_from_database 的阶段集合，使后续成员处理基于最新状态
                rules.append(MessageRule(row.id, row.match_type, row.pattern, row.replacement, compiled))
            # 捕获此处列出的异常，按该分支的规则处理失败
            except re2.error:
                # 记录 _load_from_database 此路径的可观察结果，供问题定位与运行追踪使用
                logger.warning("Invalid provider error mapping skipped; rule_id=%s", row.id)
        # 将 ResponseErrorMapper、enterprise_id、provider_id、tuple、r… 交还调用方，作为 _load_from_database 的处理结果
        return ResponseErrorMapper(enterprise_id, provider_id, tuple(rules))


async def load_mapper(enterprise_id: int | None, provider_id: int | None) -> ResponseErrorMapper:
    """Load the scoped Redis snapshot, preserving passthrough if configuration is unavailable."""
    # 未知归属和本地错误不查询全局规则，避免跨租户误映射。
    if type(enterprise_id) is not int or type(provider_id) is not int or enterprise_id <= 0 or provider_id <= 0:
        # 将 ResponseErrorMapper、enterprise_id、provider_id 交还调用方，作为 load_mapper 的处理结果
        return ResponseErrorMapper(enterprise_id, provider_id)

    # 延迟导入避免配置序列化引用匹配器类型时产生循环导入。
    from app.domains.supply.error_mapping_cache import mapping_cache

    # 将 mapping_cache.load、enterprise_id、provider_id、_load_fr… 交还调用方，作为 load_mapper 的处理结果
    return await mapping_cache.load(enterprise_id, provider_id, _load_from_database)
