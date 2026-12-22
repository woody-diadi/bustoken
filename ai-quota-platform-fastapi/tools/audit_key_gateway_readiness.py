"""Read-only readiness audit for the quota-backed Access-Key gateway chain.

The command deliberately executes SELECT statements only.  It reports aggregate
configuration and fact counts without printing credentials, hashes, request
payloads, provider URLs, or other secret-bearing values.
"""

# 模块说明：实现 audit_key_gateway_readiness 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 argparse 依赖，使 audit_key_gateway_readiness 使用标准接口完成其职责
import argparse

# 装配 asyncio 依赖，使 audit_key_gateway_readiness 使用标准接口完成其职责
import asyncio

# 装配 date, datetime 依赖，使 audit_key_gateway_readiness 使用标准接口完成其职责
from datetime import date, datetime

# 装配 Decimal 依赖，使 audit_key_gateway_readiness 使用标准接口完成其职责
from decimal import Decimal

# 装配 json 依赖，使 audit_key_gateway_readiness 使用标准接口完成其职责
import json

# 装配 Any 依赖，使 audit_key_gateway_readiness 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import async_session, engine


# 准备 FACT_TABLES，作为当前流程的中间状态或输出数据。
FACT_TABLES = (
    "access_keys",
    "access_key_issuances",
    "quota_accounts",
    "quota_balance_projections",
    "quota_transactions",
    "quota_reservations",
    "gateway_requests",
    "provider_attempts",
    "usage_records",
)


# 业务意图：为维护工具提供 方法 _json_value 的输入处理、校验或结果生成。
def _json_value(value: Any) -> Any:
    """为维护工具提供 方法 _json_value 的输入处理、校验或结果生成。"""
    # 根据 isinstance(value, Decimal) 选择对应业务分支。
    if isinstance(value, Decimal):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return format(value, "f")
    # 根据 isinstance(value, (date, datetime)) 选择对应业务分支。
    if isinstance(value, (date, datetime)):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value.isoformat()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：为维护工具提供 方法 _scalar 的输入处理、校验或结果生成。
async def _scalar(session: AsyncSession, sql: str, **parameters: Any) -> int:
    """为维护工具提供 方法 _scalar 的输入处理、校验或结果生成。"""
    # 调用 scalar 获取 value，供后续业务分支继续处理。
    value = await session.scalar(text(sql), parameters)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return int(value or 0)


# 业务意图：为维护工具提供 方法 _rows 的输入处理、校验或结果生成。
async def _rows(
    session: AsyncSession,
    sql: str,
    **parameters: Any,
) -> list[dict[str, Any]]:
    """为维护工具提供 方法 _rows 的输入处理、校验或结果生成。"""
    # 调用 execute 获取 result，供后续业务分支继续处理。
    result = await session.execute(text(sql), parameters)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return [{key: _json_value(value) for key, value in row.items()} for row in result.mappings().all()]


# 业务意图：为维护工具提供 方法 _record_counts 的输入处理、校验或结果生成。
async def _record_counts(session: AsyncSession) -> dict[str, int]:
    """为维护工具提供 方法 _record_counts 的输入处理、校验或结果生成。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {table: await _scalar(session, f"SELECT COUNT(*) FROM `{table}`") for table in FACT_TABLES}


# 业务意图：为维护工具提供 方法 _quota_readiness 的输入处理、校验或结果生成。
async def _quota_readiness(session: AsyncSession) -> dict[str, Any]:
    """为维护工具提供 方法 _quota_readiness 的输入处理、校验或结果生成。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "enterprises": await _scalar(session, "SELECT COUNT(*) FROM enterprises"),
        "active_departments": await _scalar(
            session,
            "SELECT COUNT(*) FROM departments WHERE status = 'active'",
        ),
        "missing_enterprise_roots": await _scalar(
            session,
            """
            SELECT COUNT(*)
            FROM enterprises e
            LEFT JOIN quota_accounts q
              ON q.enterprise_id = e.id
             AND q.scope_type = 'enterprise'
             AND q.subject_key = CONCAT('enterprise:', e.id)
            WHERE q.id IS NULL
            """,
        ),
        "invalid_enterprise_root_shape": await _scalar(
            session,
            """
            SELECT COUNT(*)
            FROM quota_accounts
            WHERE scope_type = 'enterprise'
              AND (parent_quota_account_id IS NOT NULL OR status <> 'active')
            """,
        ),
        "missing_active_department_accounts": await _scalar(
            session,
            """
            SELECT COUNT(*)
            FROM departments d
            LEFT JOIN quota_accounts q
              ON q.enterprise_id = d.enterprise_id
             AND q.scope_type = 'department'
             AND q.department_id = d.id
             AND q.subject_key = CONCAT('department:', d.id)
            WHERE d.status = 'active' AND q.id IS NULL
            """,
        ),
        "invalid_department_parent": await _scalar(
            session,
            """
            SELECT COUNT(*)
            FROM quota_accounts d
            LEFT JOIN quota_accounts e ON e.id = d.parent_quota_account_id
            WHERE d.scope_type = 'department'
              AND (
                e.id IS NULL
                OR e.enterprise_id <> d.enterprise_id
                OR e.scope_type <> 'enterprise'
                OR e.subject_key <> CONCAT('enterprise:', d.enterprise_id)
              )
            """,
        ),
        "accounts_missing_projection": await _scalar(
            session,
            """
            SELECT COUNT(*)
            FROM quota_accounts q
            LEFT JOIN quota_balance_projections p
              ON p.enterprise_id = q.enterprise_id
             AND p.quota_account_id = q.id
            WHERE p.id IS NULL
            """,
        ),
    }


async def _collection_readiness(session, enterprise_id):
    """Expose per-route production source diagnostics without endpoints or credential material."""

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy import select

    # 复用共享边界 app.domains.accounting.rate_models，避免在本模块复制其规则
    from app.domains.accounting.rate_models import CollectionAlias, ModelCollection

    # 复用共享边界 app.domains.supply.collection_candidates，避免在本模块复制其规则
    from app.domains.supply.collection_candidates import explain_collection_exclusions, resolve_collection_candidates

    # 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
    from app.domains.supply.models import RoutingPolicy

    # Keep every route and alias lookup inside the collection owner boundary.
    stmt = select(ModelCollection).order_by(ModelCollection.enterprise_id, ModelCollection.id)
    # 依据 enterprise_id 区分处理路径，保证 _collection_readiness 只执行适用分支
    if enterprise_id is not None:
        # 经 stmt.where 取得 stmt，供 _collection_readiness 后续步骤使用
        stmt = stmt.where(ModelCollection.enterprise_id == enterprise_id)
    # 为 _collection_readiness 固定 results 的成员与顺序，后续处理以此集合为边界
    results = []
    # 逐轮处理 Await.all、session.scalars、stmt，使 _collection_readiness 按声明的范围推进
    for collection in (await session.scalars(stmt)).all():
        # 经 list 取得 aliases，供 _collection_readiness 后续步骤使用
        aliases = list(
            (
                await session.scalars(
                    select(CollectionAlias.id).where(
                        CollectionAlias.enterprise_id == collection.enterprise_id,
                        CollectionAlias.collection_id == collection.id,
                        CollectionAlias.status == "active",
                    )
                )
            ).all()
        )
        # 按查询约定提取 routes，让后续逻辑区分空结果和实际记录
        routes = (
            await session.scalars(
                select(RoutingPolicy)
                .where(
                    RoutingPolicy.enterprise_id == collection.enterprise_id,
                    RoutingPolicy.collection_id == collection.id,
                    RoutingPolicy.status == "active",
                    RoutingPolicy.enabled.is_(True),
                )
                .order_by(RoutingPolicy.priority.desc(), RoutingPolicy.id)
            )
        ).all()
        # 为 _collection_readiness 固定 (accounts, details) 的成员与顺序，后续处理以此集合为边界
        accounts, details = set(), []
        # 逐轮处理 routes，使 _collection_readiness 按声明的范围推进
        for route in routes:
            # 逐轮处理 此处限定的输入，使 _collection_readiness 按声明的范围推进
            for protocol in ("openai_chat", "openai_responses", "anthropic_messages"):
                # 异步调用完成后保留 candidates，供 _collection_readiness 后续步骤使用
                candidates = await resolve_collection_candidates(
                    session, collection.enterprise_id, collection.id, route, protocol, "readiness"
                )
                # 异步调用完成后保留 exclusions，供 _collection_readiness 后续步骤使用
                exclusions = await explain_collection_exclusions(
                    session, collection.enterprise_id, collection.id, route, protocol
                )
                # 通过 accounts.update 维护 _collection_readiness 的阶段集合，使后续成员处理基于最新状态
                accounts.update(row["provider_account_id"] for row in candidates)
                # Stable IDs support comparison with simulation without disclosing endpoint fingerprints.
                details.append(
                    {
                        "route_id": route.id,
                        "route_revision": route.revision,
                        "protocol": protocol,
                        "condition_type": route.condition_type,
                        "traffic_percent": route.traffic_percent,
                        "runtime_limits_checked": False,
                        "candidates": [
                            {
                                key: row[key]
                                for key in (
                                    "provider_id",
                                    "provider_account_id",
                                    "provider_model_id",
                                    "served_collection_id",
                                    "account_model_binding_id",
                                    "collection_source_id",
                                    "target_id",
                                    "target_pool_id",
                                )
                            }
                            for row in candidates
                        ],
                        "exclusions": exclusions,
                    }
                )
        # 为 _collection_readiness 固定 reasons 的成员与顺序，后续处理以此集合为边界
        reasons = []
        # 依据 collection.status 区分处理路径，保证 _collection_readiness 只执行适用分支
        if collection.status != "active":
            # 通过 reasons.append 维护 _collection_readiness 的阶段集合，使后续成员处理基于最新状态
            reasons.append("collection_not_active")
        # 依据 collection.price_catalog_id 区分处理路径，保证 _collection_readiness 只执行适用分支
        if collection.price_catalog_id is None:
            # 通过 reasons.append 维护 _collection_readiness 的阶段集合，使后续成员处理基于最新状态
            reasons.append("price_plan_not_enabled")
        # 依据 aliases 区分处理路径，保证 _collection_readiness 只执行适用分支
        if not aliases:
            # 通过 reasons.append 维护 _collection_readiness 的阶段集合，使后续成员处理基于最新状态
            reasons.append("collection_alias_missing")
        # 依据 routes 区分处理路径，保证 _collection_readiness 只执行适用分支
        if not routes:
            # 通过 reasons.append 维护 _collection_readiness 的阶段集合，使后续成员处理基于最新状态
            reasons.append("collection_route_missing")
        # 依据 accounts 区分处理路径，保证 _collection_readiness 只执行适用分支
        if not accounts:
            # 通过 reasons.append 维护 _collection_readiness 的阶段集合，使后续成员处理基于最新状态
            reasons.append("no_explicit_eligible_collection_source")
        # 通过 results.append 维护 _collection_readiness 的阶段集合，使后续成员处理基于最新状态
        results.append(
            {
                "enterprise_id": collection.enterprise_id,
                "collection_id": collection.id,
                "eligible_account_count": len(accounts),
                "alias_count": len(aliases),
                "reasons": reasons,
                "route_protocol_details": details,
                "routing_conditions_evaluated": False,
            }
        )
    # 将 results 交还调用方，作为 _collection_readiness 的处理结果
    return results


# 业务意图：为维护工具提供 方法 audit 的输入处理、校验或结果生成。
async def audit(enterprise_id: int | None) -> dict[str, Any]:
    """为维护工具提供 方法 audit 的输入处理、校验或结果生成。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session:
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 准备 report，作为当前流程的中间状态或输出数据。
            report = {
                "mode": "read_only_selects",
                "summary_scope": "all_enterprises",
                "collection_enterprise_filter": enterprise_id,
                "observed_at": _json_value(await session.scalar(text("SELECT UTC_TIMESTAMP(6)"))),
                "record_counts": await _record_counts(session),
                "quota": await _quota_readiness(session),
                "collections": await _collection_readiness(session, enterprise_id),
                "runtime_limits_checked": False,
            }
            # 调用 _blockers 获取 report['blockers']，供后续业务分支继续处理。
            report["blockers"] = [
                {
                    "enterprise_id": row["enterprise_id"],
                    "collection_id": row["collection_id"],
                    "reasons": row["reasons"],
                }
                for row in report["collections"]
                if row["reasons"]
            ]
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return report
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # Roll back the read transaction so the tool can never commit state.
            await session.rollback()


# 业务意图：为维护工具提供 方法 _arguments 的输入处理、校验或结果生成。
def _arguments() -> argparse.Namespace:
    """为维护工具提供 方法 _arguments 的输入处理、校验或结果生成。"""
    # 调用 ArgumentParser 获取 parser，供后续业务分支继续处理。
    parser = argparse.ArgumentParser(description=__doc__)
    # 调用 add_argument 完成当前阶段的外部交互或状态处理。
    parser.add_argument(
        "--enterprise-id",
        type=int,
        help="Limit enterprise routing readiness to one enterprise ID.",
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return parser.parse_args()


# 业务意图：为维护工具提供 方法 _audit_and_dispose 的输入处理、校验或结果生成。
async def _audit_and_dispose(enterprise_id: int | None) -> dict[str, Any]:
    """为维护工具提供 方法 _audit_and_dispose 的输入处理、校验或结果生成。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await audit(enterprise_id)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # aiomysql connections must be disposed on the event loop that used them.
        await engine.dispose()


# 业务意图：执行 方法 main 对应的维护工具入口，处理输入并报告结果。
def main() -> int:
    """执行 方法 main 对应的维护工具入口，处理输入并报告结果。"""
    # 调用 _arguments 获取 arguments，供后续业务分支继续处理。
    arguments = _arguments()
    # 调用 run 获取 report，供后续业务分支继续处理。
    report = asyncio.run(_audit_and_dispose(arguments.enterprise_id))
    # 调用 print 完成当前阶段的外部交互或状态处理。
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return 0 if not report["blockers"] else 2


# 根据 __name__ == '__main__' 选择对应业务分支。
if __name__ == "__main__":
    # 显式终止当前流程并向上层传递可识别的错误。
    raise SystemExit(main())
