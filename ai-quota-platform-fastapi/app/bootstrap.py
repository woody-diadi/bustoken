"""Release-time schema validation and idempotent application bootstrap."""

# 模块说明：实现 bootstrap 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 bootstrap 使用标准接口完成其职责
import asyncio

# 装配 logging 依赖，使 bootstrap 使用标准接口完成其职责
import logging

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import text

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import async_session, engine

# Release-time bootstrap shares the engine disposal boundary without acquiring an audit pool.
from app.core.database_cleanup import dispose_database_engines

# 复用共享边界 app.core.logging_config，避免在本模块复制其规则
from app.core.logging_config import configure_logging


# 调用 getLogger 获取 logger，供后续业务分支继续处理。
logger = logging.getLogger(__name__)

# 准备 REQUIRED_TABLES，作为当前流程的中间状态或输出数据。
REQUIRED_TABLES = {
    "users",
    "gateway_requests",
    "provider_accounts",
    "account_pools",
    "access_keys",
    "access_key_issuances",
    "operation_reason_codes",
    "quota_accounts",
    "quota_balance_projections",
    "quota_eq_rate_catalogs",
    "usage_cost_entries",
    "provider_usage_cap_policies",
    "audit_logs_archive",
    "audit_outbox_events",
    "audit_chain_heads",
    "background_task_runs",
    "archive_manifests",
    "usage_record_archives",
    "audit_integrity_verification_runs",
    "audit_compliance_report_jobs",
    "sla_operation_jobs",
    "delivery_tests",
    "enterprise_alert_policies",
    "enterprise_alert_recipients",
    "enterprise_alert_events",
    "enterprise_alert_deliveries",
    "enterprise_alert_inbox_items",
}

# 准备 REQUIRED_COLUMNS，作为当前流程的中间状态或输出数据。
REQUIRED_COLUMNS = {
    "local_inference_model_syncs": {"claim_token", "claim_expires_at"},
    "provider_accounts": {"probe_claim_token", "probe_claim_expires_at"},
    "usage_records": {"archive_tier", "archived_at"},
    "audit_logs_archive": {
        "storage_tier",
        "manifest_id",
        "payload_sha256",
        "cold_exported_at",
    },
    "archive_manifests": {"object_key", "file_sha256", "content_sha256"},
    "usage_record_archives": {
        "usage_record_id",
        "storage_tier",
        "compressed_payload",
        "manifest_id",
    },
    "audit_integrity_verification_runs": {
        "chain_scope",
        "status",
        "result_detail",
        "requested_by",
    },
    "audit_compliance_report_jobs": {
        "report_type",
        "filter_snapshot",
        "file_sha256",
        "requested_by",
    },
    "sla_operation_jobs": {
        "job_type",
        "target_type",
        "status",
        "filter_snapshot",
        "requested_by",
    },
}


# 业务意图：Fail startup when the installed MySQL schema is incomplete.
async def validate_application_schema() -> None:
    """Fail startup when the installed MySQL schema is incomplete."""

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with engine.connect() as connection:
        # 调用 execute 获取 rows，供后续业务分支继续处理。
        rows = await connection.execute(text("SHOW TABLES"))
        # 准备 existing，作为当前流程的中间状态或输出数据。
        existing = {row[0] for row in rows.fetchall()}
        # 调用 sorted 获取 missing，供后续业务分支继续处理。
        missing = sorted((REQUIRED_TABLES | REQUIRED_COLUMNS.keys()) - existing)
        # 遍历 REQUIRED_COLUMNS.items()，逐项执行当前集合的处理逻辑。
        for table_name, required_columns in REQUIRED_COLUMNS.items():
            # 根据 table_name not in existing 选择对应业务分支。
            if table_name not in existing:
                # 根据当前条件调整循环控制流。
                continue
            # 调用 execute 获取 result，供后续业务分支继续处理。
            result = await connection.execute(text(f"SHOW COLUMNS FROM `{table_name}`"))
            # 准备 existing_columns，作为当前流程的中间状态或输出数据。
            existing_columns = {row[0] for row in result.fetchall()}
            # 调用 extend 完成当前阶段的外部交互或状态处理。
            missing.extend(f"{table_name}.{column_name}" for column_name in sorted(required_columns - existing_columns))
    # 根据 missing 选择对应业务分支。
    if missing:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError(
            "The application schema is not installed; load `docs/sql/full/initial_schema.sql` "
            "for a new database or apply the release upgrades before startup "
            f"(missing: {', '.join(missing)})"
        )


# 业务意图：Run idempotent write initialization once during a release.
async def initialize_application() -> None:
    """Run idempotent write initialization once during a release."""

    # 调用 validate_production_config 完成当前阶段的外部交互或状态处理。
    settings.validate_production_config()
    # 调用 validate_application_schema 完成当前阶段的外部交互或状态处理。
    await validate_application_schema()

    # 复用共享边界 app.domains，避免在本模块复制其规则
    from app.domains import load_domain_models

    # 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
    load_domain_models()

    # 复用共享边界 app.domains.supply.default_pools，避免在本模块复制其规则
    from app.domains.supply.default_pools import ensure_default_account_pools

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session:
        # 调用 ensure_default_account_pools 获取 (created_pools, created_memberships)，供后续业务分支继续处理。
        created_pools, created_memberships = await ensure_default_account_pools(session)
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await session.commit()
    # 调用 info 完成当前阶段的外部交互或状态处理。
    logger.info(
        "default pools ready created_pools=%s created_memberships=%s",
        created_pools,
        created_memberships,
    )

    # 复用共享边界 app.domains.platform.services.bootstrap_service，避免在本模块复制其规则
    from app.domains.platform.services.bootstrap_service import initialize_users

    # 调用 initialize_users 完成当前阶段的外部交互或状态处理。
    await initialize_users()


# 业务意图：运行应用异步初始化，并在退出时释放数据库引擎。
async def async_main() -> None:
    """运行应用异步初始化，并在退出时释放数据库引擎。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 initialize_application 完成当前阶段的外部交互或状态处理。
        await initialize_application()
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 发布初始化只释放实际使用的主池，与 API/Poller 共用同一异常传播边界。
        await dispose_database_engines(engine)


# 业务意图：配置基础日志并启动异步应用入口。
def main() -> None:
    """配置基础日志并启动异步应用入口。"""
    # 调用 configure_logging 完成当前阶段的外部交互或状态处理。
    configure_logging()
    # 调用 run 完成当前阶段的外部交互或状态处理。
    asyncio.run(async_main())


# 根据 __name__ == '__main__' 选择对应业务分支。
if __name__ == "__main__":
    # 调用 main 完成当前阶段的外部交互或状态处理。
    main()
