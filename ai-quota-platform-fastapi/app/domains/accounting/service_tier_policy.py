"""Immutable, enterprise-scoped OpenAI tier policy snapshots and pure evaluation."""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Mapping 依赖，使 service_tier_policy 使用标准接口完成其职责
from collections.abc import Mapping

# 装配 asdict, dataclass, field 依赖，使 service_tier_policy 使用标准接口完成其职责
from dataclasses import asdict, dataclass, field

# 装配 logging 依赖，使 service_tier_policy 使用标准接口完成其职责
import logging

# 装配 MappingProxyType 依赖，使 service_tier_policy 使用标准接口完成其职责
from types import MappingProxyType

# 装配 Any, Literal 依赖，使 service_tier_policy 使用标准接口完成其职责
from typing import Any, Literal

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise


# 经 logging.getLogger 取得 logger，供 service_tier_policy 后续步骤使用
logger = logging.getLogger(__name__)
# 保存 CONFIG_KEY 的阶段状态，供 service_tier_policy 后续判断与输出复用
CONFIG_KEY = "service_tier_policy"
# 经 frozenset 取得 ACCEPTED_TIERS，供 service_tier_policy 后续步骤使用
ACCEPTED_TIERS = frozenset({"auto", "default", "fast", "priority", "flex", "scale", "ultrafast"})
# 保存 Action 的阶段状态，供 service_tier_policy 后续判断与输出复用
Action = Literal["pass", "filter", "block", "force_priority"]


# 定义 ClientTier，集中描述该类型的数据与行为
@dataclass(frozen=True)
class ClientTier:
    # 固定 present 的字段类型边界，供构造与后续校验保持一致
    present: bool
    # 固定 raw 的字段类型边界，供构造与后续校验保持一致
    raw: Any
    # 固定 normalized 的字段类型边界，供构造与后续校验保持一致
    normalized: str | None


# 定义函数 parse_client_tier，接收 payload
def parse_client_tier(payload: Mapping[str, Any]) -> ClientTier:
    # 保存 present 的阶段状态，供 parse_client_tier 后续判断与输出复用
    present = "service_tier" in payload
    # 经 payload.get 取得 raw，供 parse_client_tier 后续步骤使用
    raw = payload.get("service_tier")
    # 根据 raw 识别可提前完成的路径，避免继续执行后续步骤
    if raw is None:
        # 将 ClientTier、present、raw 交还调用方，作为 parse_client_tier 的处理结果
        return ClientTier(present, raw, None)
    # 用 ACCEPTED_TIERS、isinstance、raw、str、raw.strip(…).lower 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(raw, str) or raw.strip().lower() not in ACCEPTED_TIERS:
        # 终止 parse_client_tier 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("service_tier must be null or a supported nonempty string")
    # 经 raw.strip(…).lower 取得 tier，供 parse_client_tier 后续步骤使用
    tier = raw.strip().lower()
    # 将 ClientTier、present、raw、tier 交还调用方，作为 parse_client_tier 的处理结果
    return ClientTier(present, raw, "priority" if tier == "fast" else tier)


# 定义 PolicyRule，集中描述该类型的数据与行为
class PolicyRule(BaseModel):
    # 经 ConfigDict 取得 model_config，供 service_tier_policy 后续步骤使用
    model_config = ConfigDict(extra="forbid", frozen=True)
    # 经 Field 取得 id，供 service_tier_policy 后续步骤使用
    id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    # 固定 tier 的字段类型边界，供构造与后续校验保持一致
    tier: Literal["priority", "flex", "ultrafast", "all", "missing"]
    # 固定 action 的字段类型边界，供构造与后续校验保持一致
    action: Action
    # 保存 account_type 的阶段状态，供 service_tier_policy 后续判断与输出复用
    account_type: Literal["all", "oauth", "apikey", "bedrock"] = "all"
    # 为 service_tier_policy 固定 user_ids 的成员与顺序，后续处理以此集合为边界
    user_ids: tuple[StrictInt, ...] = ()
    # 为 service_tier_policy 固定 model_patterns 的成员与顺序，后续处理以此集合为边界
    model_patterns: tuple[str, ...] = ()
    # 保存 fallback_action 的阶段状态，供 service_tier_policy 后续判断与输出复用
    fallback_action: Action = "pass"
    # 经 Field 取得 block_message，供 service_tier_policy 后续步骤使用
    block_message: str = Field(default="Service tier blocked by administrator policy", max_length=512)

    # 定义函数 valid_users，接收 cls, values
    @field_validator("user_ids")
    @classmethod
    def valid_users(cls, values):
        # 用 any、len、values、v、set 守住此处前置约束，不满足合法路径时立即拒绝继续
        if len(values) > 1000 or any(v <= 0 for v in values) or len(set(values)) != len(values):
            # 终止 valid_users 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("user_ids must contain unique positive user IDs (maximum 1000)")
        # 将 values 交还调用方，作为 valid_users 的处理结果
        return values

    # 定义函数 valid_patterns，接收 cls, values
    @field_validator("model_patterns")
    @classmethod
    def valid_patterns(cls, values):
        # sub2api group.go matchModelPattern supports exact or trailing '*' prefix matching.
        if len(values) > 100 or any(
            not v
            or len(v) > 255
            or v != v.strip()
            or any(c.isspace() or ord(c) < 32 for c in v)
            or any(c in v for c in "[]?\\")
            or "*" in v[:-1]
            for v in values
        ):
            # 终止 valid_patterns 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("model_patterns must be nonempty model names with optional '*' wildcards")
        # 将 values 交还调用方，作为 valid_patterns 的处理结果
        return values


# 定义 PolicyWrite，集中描述该类型的数据与行为
class PolicyWrite(BaseModel):
    # 经 ConfigDict 取得 model_config，供 service_tier_policy 后续步骤使用
    model_config = ConfigDict(extra="forbid")
    # 经 Field 取得 expected_version，供 service_tier_policy 后续步骤使用
    expected_version: StrictInt = Field(ge=0)
    # 经 Field 取得 rules，供 service_tier_policy 后续步骤使用
    rules: list[PolicyRule] = Field(max_length=200)
    # 经 Field 取得 response_contracts，供 service_tier_policy 后续步骤使用
    response_contracts: dict[str, Literal["openai", "codex_oauth", "opaque"]] = Field(default_factory=dict)

    # 定义函数 valid_contracts，接收 cls, values
    @field_validator("response_contracts")
    @classmethod
    def valid_contracts(cls, values):
        # 用 any、len、values、key、key.isascii 守住此处前置约束，不满足合法路径时立即拒绝继续
        if len(values) > 1000 or any(
            not key.isascii() or not key.isdigit() or str(int(key)) != key or int(key) <= 0 for key in values
        ):
            # 终止 valid_contracts 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("response_contracts keys must be positive account IDs")
        # 将 values 交还调用方，作为 valid_contracts 的处理结果
        return values

    # 定义函数 unique_ids，接收 cls, rules
    @field_validator("rules")
    @classmethod
    def unique_ids(cls, rules):
        # 用 len、rules、r.id 守住此处前置约束，不满足合法路径时立即拒绝继续
        if len({r.id for r in rules}) != len(rules):
            # 终止 unique_ids 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("rule IDs must be unique")
        # 将 rules 交还调用方，作为 unique_ids 的处理结果
        return rules


# 定义 PolicySnapshot，集中描述该类型的数据与行为
@dataclass(frozen=True)
class PolicySnapshot:
    # 保存 version 的阶段状态，供 service_tier_policy 后续判断与输出复用
    version: int = 0
    # 为 service_tier_policy 固定 rules 的成员与顺序，后续处理以此集合为边界
    rules: tuple[PolicyRule, ...] = ()
    # 保存 read_error 的阶段状态，供 service_tier_policy 后续判断与输出复用
    read_error: bool = False
    # 经 field 取得 response_contracts，供 service_tier_policy 后续步骤使用
    response_contracts: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))

    # 定义函数 __post_init__，接收 self
    def __post_init__(self):
        # 调用 object.__setattr__ 完成 __post_init__ 此阶段的边界操作
        object.__setattr__(self, "response_contracts", MappingProxyType(dict(self.response_contracts)))


# 定义函数 snapshot_from_config，接收 config
def snapshot_from_config(config: Any) -> PolicySnapshot:
    # 根据 config 识别可提前完成的路径，避免继续执行后续步骤
    if config is None:
        # 将 PolicySnapshot 交还调用方，作为 snapshot_from_config 的处理结果
        return PolicySnapshot()
    # 用 isinstance、config、dict 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(config, dict):
        # 终止 snapshot_from_config 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("enterprise config must be an object")
    # 经 config.get 取得 raw，供 snapshot_from_config 后续步骤使用
    raw = config.get(CONFIG_KEY)
    # 根据 raw 识别可提前完成的路径，避免继续执行后续步骤
    if raw is None:
        # 将 PolicySnapshot 交还调用方，作为 snapshot_from_config 的处理结果
        return PolicySnapshot()
    # 用 isinstance、raw、dict 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(raw, dict):
        # 终止 snapshot_from_config 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("service tier policy must be an object")
    # 恢复 parsed 的结构化输入，后续逻辑只处理解析后的数据形状
    parsed = PolicyWrite.model_validate(
        {
            "expected_version": raw.get("version", 0),
            "rules": raw.get("rules", []),
            "response_contracts": raw.get("response_contracts", {}),
        }
    )
    # 将 PolicySnapshot、parsed.expected_version、tuple、parsed.r… 交还调用方，作为 snapshot_from_config 的处理结果
    return PolicySnapshot(parsed.expected_version, tuple(parsed.rules), response_contracts=parsed.response_contracts)


def failed_policy_snapshot(config: Any = None) -> PolicySnapshot:
    """Fail open without erasing a valid persisted revision needed for repair CAS."""
    # 保存 raw 的阶段状态，供 failed_policy_snapshot 后续判断与输出复用
    raw = config.get(CONFIG_KEY) if isinstance(config, dict) else None
    # 保存 version 的阶段状态，供 failed_policy_snapshot 后续判断与输出复用
    version = raw.get("version", 0) if isinstance(raw, dict) else 0
    # Invalid metadata is never trusted as a revision, even when bool behaves like int.
    return PolicySnapshot(version=version if type(version) is int and version >= 0 else 0, read_error=True)


# 定义异步函数 load_policy_snapshot，接收 db, enterprise_id
async def load_policy_snapshot(db, enterprise_id: int) -> PolicySnapshot:
    # 保存 config 的阶段状态，供 load_policy_snapshot 后续判断与输出复用
    config = None
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # A savepoint keeps a failed read from poisoning the admission transaction.
        async with db.begin_nested():
            # 异步调用完成后保留 config，供 load_policy_snapshot 后续步骤使用
            config = await db.scalar(
                select(Enterprise.config).where(Enterprise.id == enterprise_id).with_for_update(read=True)
            )
            # 将 snapshot_from_config、config 交还调用方，作为 load_policy_snapshot 的处理结果
            return snapshot_from_config(config)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception:
        # 记录 load_policy_snapshot 此路径的可观察结果，供问题定位与运行追踪使用
        logger.exception("service_tier_policy_read_failed: pass fallback", extra={"enterprise_id": enterprise_id})
        # 将 failed_policy_snapshot、config 交还调用方，作为 load_policy_snapshot 的处理结果
        return failed_policy_snapshot(config)


# 定义 PolicyDecision，集中描述该类型的数据与行为
@dataclass(frozen=True)
class PolicyDecision:
    # 固定 outgoing_present 的字段类型边界，供构造与后续校验保持一致
    outgoing_present: bool
    # 固定 outgoing_tier 的字段类型边界，供构造与后续校验保持一致
    outgoing_tier: str | None
    # 固定 action 的字段类型边界，供构造与后续校验保持一致
    action: str
    # 固定 rule_id 的字段类型边界，供构造与后续校验保持一致
    rule_id: str | None
    # 固定 matched_branch 的字段类型边界，供构造与后续校验保持一致
    matched_branch: str | None
    # 固定 policy_version 的字段类型边界，供构造与后续校验保持一致
    policy_version: int
    # 保存 block_message 的阶段状态，供 service_tier_policy 后续判断与输出复用
    block_message: str | None = None
    # 保存 read_error 的阶段状态，供 service_tier_policy 后续判断与输出复用
    read_error: bool = False

    # 定义函数 as_dict，接收 self
    def as_dict(self) -> dict[str, Any]:
        # 经 asdict 取得 result，供 as_dict 后续步骤使用
        result = asdict(self)
        # 保存 result['outbound_service_tier'] 的阶段状态，供 as_dict 后续判断与输出复用
        result["outbound_service_tier"] = self.outgoing_tier
        # 将 result 交还调用方，作为 as_dict 的处理结果
        return result


# 定义函数 _model_matches，接收 pattern, model
def _model_matches(pattern: str, model: str) -> bool:
    # 将 pattern、model、pattern.endswith、model.startswith 交还调用方，作为 _model_matches 的处理结果
    return pattern == model or (pattern.endswith("*") and model.startswith(pattern[:-1]))


# 定义函数 evaluate_policy，接收 snapshot, client, user_id, account_type, outbound_mode…
def evaluate_policy(
    snapshot: PolicySnapshot,
    client: ClientTier,
    *,
    user_id: int,
    account_type: str,
    outbound_model: str,
    is_openai: bool = True,
) -> PolicyDecision:
    # 为 evaluate_policy 固定 (action, rule_id, branch, message) 的成员与顺序，后续处理以此集合为边界
    action, rule_id, branch, message = "pass", None, None, None
    # 依据 is_openai、snapshot.rules 区分处理路径，保证 evaluate_policy 只执行适用分支
    if is_openai and snapshot.rules:
        # Stable partition preserves administrator order inside both groups.
        ordered = tuple(r for r in snapshot.rules if user_id in r.user_ids) + tuple(
            r for r in snapshot.rules if not r.user_ids
        )
        # 逐轮处理 ordered，使 evaluate_policy 按声明的范围推进
        for rule in ordered:
            # 依据 rule.account_type、account_type 区分处理路径，保证 evaluate_policy 只执行适用分支
            if rule.account_type not in {"all", account_type}:
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 保存 matches 的阶段状态，供 evaluate_policy 后续判断与输出复用
            matches = (
                rule.tier == "missing"
                if client.normalized is None
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else rule.tier == "all" or rule.tier == client.normalized
            )
            # 依据 matches 区分处理路径，保证 evaluate_policy 只执行适用分支
            if not matches:
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 保存 allowed 的阶段状态，供 evaluate_policy 后续判断与输出复用
            allowed = not rule.model_patterns or any(_model_matches(p, outbound_model) for p in rule.model_patterns)
            # 保存 action 的阶段状态，供 evaluate_policy 后续判断与输出复用
            action = rule.action if allowed else rule.fallback_action
            # 为 evaluate_policy 固定 (rule_id, branch) 的成员与顺序，后续处理以此集合为边界
            rule_id, branch = rule.id, "main" if allowed else "fallback"
            # Only missing + force_priority has an effect on missing/null requests.
            if client.normalized is None and action != "force_priority":
                # 保存 action 的阶段状态，供 evaluate_policy 后续判断与输出复用
                action = "pass"
            # 保存 message 的阶段状态，供 evaluate_policy 后续判断与输出复用
            message = rule.block_message if action == "block" else None
            # 结束当前循环，继续执行循环后的步骤
            break
    # 保存 tier 的阶段状态，供 evaluate_policy 后续判断与输出复用
    tier = "priority" if action == "force_priority" else None if action == "filter" else client.normalized
    # 将 PolicyDecision、tier、action、rule_id、branch 交还调用方，作为 evaluate_policy 的处理结果
    return PolicyDecision(
        tier is not None, tier, action, rule_id, branch, snapshot.version, message, snapshot.read_error
    )
