"""Resolve the single business timezone for enterprise and platform operations."""

# Reuse the existing enterprise column to preserve every historical value without a data migration.
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用共享边界 app.utils.business_calendar，避免在本模块复制其规则
from app.utils.business_calendar import timezone_name


def validate_business_timezone(value: str) -> str:
    """Map invalid IANA names to a stable API validation failure."""
    # Do not let ZoneInfo internals or filesystem paths escape at the HTTP boundary.
    try:
        # 将 timezone_name、value 交还调用方，作为 validate_business_timezone 的处理结果
        return timezone_name(value)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except ValueError as exc:
        # 终止 validate_business_timezone 此条失败路径，将异常交给调用方决定后续处理
        raise ApiBoundaryError("business_timezone_invalid") from exc


async def business_timezone(db: AsyncSession, enterprise_id: int | None) -> str:
    """Read an enterprise's authoritative timezone, or the configured platform timezone."""
    # Cross-enterprise reports use the platform calendar, never the viewer's browser.
    if enterprise_id is None:
        # 将 validate_business_timezone、settings.BUSINESS_TIMEZONE 交还调用方，作为 business_timezone 的处理结果
        return validate_business_timezone(settings.BUSINESS_TIMEZONE)
    # 异步调用完成后保留 enterprise，供 business_timezone 后续步骤使用
    enterprise = await db.get(Enterprise, enterprise_id)
    # 用 enterprise 守住此处前置约束，不满足合法路径时立即拒绝继续
    if enterprise is None:
        # 终止 business_timezone 此条失败路径，将异常交给调用方决定后续处理
        raise ApiBoundaryError("enterprise_not_found", status_code=404)
    # 将 validate_business_timezone、enterprise.financial_timez… 交还调用方，作为 business_timezone 的处理结果
    return validate_business_timezone(enterprise.financial_timezone)


async def inherited_timezone(db: AsyncSession, enterprise_id: int | None, supplied: str | None = None) -> str:
    """Resolve a new internal rule snapshot and reject independent timezone overrides."""
    # Old clients may echo the inherited value; a different value is an explicit conflict.
    resolved = await business_timezone(db, enterprise_id)
    # 用 supplied、resolved 守住此处前置约束，不满足合法路径时立即拒绝继续
    if supplied is not None and supplied != resolved:
        # 终止 inherited_timezone 此条失败路径，将异常交给调用方决定后续处理
        raise ApiBoundaryError("business_timezone_inherited")
    # 将 resolved 交还调用方，作为 inherited_timezone 的处理结果
    return resolved
