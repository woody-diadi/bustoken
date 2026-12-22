"""Shared exact-identity reads for request ownership and its provider attempts."""

# Callers own transactions and keep their existing missing-row errors or background skip behavior.
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt


async def request_row(
    session: AsyncSession, *, enterprise_id: int, request_id: str, lock: bool = True, skip_locked: bool = False
) -> GatewayRequest | None:
    """Read one complete request identity, optionally claiming its current row."""
    # Both unique-key columns are explicit even for Poller sessions without tenant context.
    statement = select(GatewayRequest).where(
        GatewayRequest.enterprise_id == enterprise_id, GatewayRequest.request_id == request_id
    )
    # 依据 lock 区分处理路径，保证 request_row 只执行适用分支
    if lock:
        # Locking reads must not return identity-map state from before a concurrent owner's commit.
        statement = statement.with_for_update(skip_locked=skip_locked).execution_options(populate_existing=True)
    # 将 Await.scalar_one_or_none、session.execute、statement 交还调用方，作为 request_row 的处理结果
    return (await session.execute(statement)).scalar_one_or_none()


async def attempt_row(
    session: AsyncSession,
    *,
    enterprise_id: int,
    request_id: str,
    attempt_no: int,
    lock: bool = True,
    skip_locked: bool = False,
) -> ProviderAttempt | None:
    """Read one complete attempt identity after its caller has acquired request ownership."""
    # New-attempt probes retain the existing nonlocking mode under their already-held request guard.
    statement = select(ProviderAttempt).where(
        ProviderAttempt.enterprise_id == enterprise_id,
        ProviderAttempt.request_id == request_id,
        ProviderAttempt.attempt_no == attempt_no,
    )
    # 依据 lock 区分处理路径，保证 attempt_row 只执行适用分支
    if lock:
        # 经 statement.with_for_update(…).execution_options 取得 statement，供 attempt_row 后续步骤使用
        statement = statement.with_for_update(skip_locked=skip_locked).execution_options(populate_existing=True)
    # 将 Await.scalar_one_or_none、session.execute、statement 交还调用方，作为 attempt_row 的处理结果
    return (await session.execute(statement)).scalar_one_or_none()
