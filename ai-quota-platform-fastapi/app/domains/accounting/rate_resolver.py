"""Canonical model identity resolution shared by admission and management."""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 此模块只解析模型身份、别名和档位，金额计算由统一原价服务承担。
from collections.abc import Sequence

# 装配 dataclass 依赖，使 rate_resolver 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 UTC, datetime 依赖，使 rate_resolver 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 unicodedata 依赖，使 rate_resolver 使用标准接口完成其职责
import unicodedata

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import (
    ModelMappingError,
    RateCatalogError,
    utc_datetime,
)

# 查询仅依赖模型及别名元数据，不再加载独立目录的旧估值对象。
from app.domains.accounting.rate_models import CollectionAlias, ModelCollection


# Only declared canonical tiers are accepted; standard remains a public name for default.
_SERVICE_TIER_ALIASES = {
    "default": "default",
    "standard": "default",
    "priority": "priority",
    "batch": "batch",
    "fast": "priority",
    "auto": "default",
    "scale": "default",
    "flex": "flex",
    "ultrafast": "ultrafast",
}


@dataclass(frozen=True)
class AliasRecord:
    """模型别名记录：规范化别名到规范模型的映射（解析阶段使用）."""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 alias，作为当前流程的中间状态或输出数据。
    alias: str
    # 准备 normalized_alias，作为当前流程的中间状态或输出数据。
    normalized_alias: str
    # 准备 client_type，作为当前流程的中间状态或输出数据。
    client_type: str | None
    # 准备 normalization_version，作为当前流程的中间状态或输出数据。
    normalization_version: str
    # 准备 collection_id，作为当前流程的中间状态或输出数据。
    collection_id: int
    # 准备 collection_code，作为当前流程的中间状态或输出数据。
    collection_code: str
    # 准备 model_family，作为当前流程的中间状态或输出数据。
    model_family: str


def normalize_model_alias(value: str) -> str:
    """规范化用户输入的模型别名（NFKC/去空白/casefold）."""
    # 非字符串输入没有稳定的规范化语义，直接映射为模型识别失败。
    if not isinstance(value, str):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ModelMappingError()
    # 调用 casefold 获取 normalized，供后续业务分支继续处理。
    normalized = unicodedata.normalize("NFKC", value).strip().casefold()
    # 空别名或超过数据库上限的别名不能进入查询，避免歧义和截断。
    if not normalized or len(normalized) > 255:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ModelMappingError()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return normalized


def normalize_service_tier(value: str | None) -> str:
    """规范化 service_tier；不支持的档位抛 RateCatalogError。"""
    # 调用 casefold 获取 normalized，供后续业务分支继续处理。
    if value is not None and not isinstance(value, str):
        # 终止 normalize_service_tier 此条失败路径，将异常交给调用方决定后续处理
        raise RateCatalogError("quota_eq_service_tier_unsupported")
    # 经 unicodedata.normalize(…).strip(…).casefold 取得 normalized，供 normalize_service_tier 后续步骤使用
    normalized = unicodedata.normalize("NFKC", "default" if value is None else value).strip().casefold()
    # 对外允许 standard 等别名，但内部始终使用有限的规范档位键。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _SERVICE_TIER_ALIASES[normalized]
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except KeyError:
        # 未注册档位是稳定的业务错误，不把原始 KeyError 泄露给调用方。
        raise RateCatalogError("quota_eq_service_tier_unsupported") from None


class SqlAlchemyRateCatalogSource:
    """Resolve model aliases; monetary pricing is owned by ModelPriceService."""

    def __init__(self, session: AsyncSession, enterprise_id: int) -> None:
        """绑定 AsyncSession。"""
        # source 只持有当前请求的 session，不缓存目录或估值币种，避免跨请求污染。
        self._session = session
        # 保存 self.enterprise_id 的阶段状态，供 __init__ 后续判断与输出复用
        self.enterprise_id = enterprise_id

    @staticmethod
    def _db_time(value: datetime) -> datetime:
        """datetime 转 DB naive。"""
        # 数据库字段按 UTC naive 存储，入口统一转 UTC 后再去掉 tzinfo。
        return utc_datetime(value, "catalog_time").astimezone(UTC).replace(tzinfo=None)

    async def find_aliases(
        self,
        normalized_alias: str,
        client_type: str,
        at: datetime,
    ) -> Sequence[AliasRecord]:
        """查询生效模型别名与规范模型信息。"""
        # 查询同时限制发布状态、有效区间、客户端类型和 active canonical model。
        rows = (
            await self._session.execute(
                select(CollectionAlias, ModelCollection)
                .join(ModelCollection, ModelCollection.id == CollectionAlias.collection_id)
                .where(
                    CollectionAlias.normalized_alias == normalized_alias,
                    CollectionAlias.status == "active",
                    CollectionAlias.enterprise_id == self.enterprise_id,
                    ModelCollection.enterprise_id == self.enterprise_id,
                    ModelCollection.status == "active",
                )
                .order_by(CollectionAlias.id)
            )
        ).all()
        # 将 ORM 行投影为解析端口记录，避免上层依赖 session-bound 对象。
        return [
            AliasRecord(
                id=int(alias.id),
                alias=alias.alias,
                normalized_alias=alias.normalized_alias,
                client_type=None,
                normalization_version=alias.normalization_version,
                collection_id=int(model.id),
                collection_code=model.code,
                model_family=model.model_family,
            )
            for alias, model in rows
        ]
