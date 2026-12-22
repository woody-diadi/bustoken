"""Shared SQL session affinity, constrained by membership and successful completion."""

# Reuse the existing binding table inside the caller's transaction.
from collections.abc import Mapping

# 装配 dataclass 依赖，使 stickiness 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 UTC, datetime, timedelta 依赖，使 stickiness 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Any 依赖，使 stickiness 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import case, func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects.mysql import insert as mysql_insert

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountPool, AccountPoolMembership, StickyBinding


# One idle hour expires affinity; replay uses the original success time and cannot extend it.
STICKY_TTL = timedelta(hours=1)


@dataclass(frozen=True)
class StickyRoute:
    """Persisted pool boundary and conversation digest without client plaintext."""

    # HMAC input additionally separates callers sharing a system pool.
    scope_key: str
    # 固定 pool_id 的字段类型边界，供构造与后续校验保持一致
    pool_id: int
    # 固定 key_hash 的字段类型边界，供构造与后续校验保持一致
    key_hash: bytes

    @classmethod
    def from_snapshot(cls, snapshot: Mapping[str, Any], *, pool_id: int | None = None) -> "StickyRoute | None":
        """Bind affinity to an enterprise collection revision and one explicit target."""

        # 装配 hashlib 依赖，使 from_snapshot 使用标准接口完成其职责
        import hashlib

        # 经 snapshot.get 取得 owner，供 from_snapshot 后续步骤使用
        owner = snapshot.get("enterprise_id")
        # 经 snapshot.get 取得 collection，供 from_snapshot 后续步骤使用
        collection = snapshot.get("collection_id")
        # 经 snapshot.get 取得 policy，供 from_snapshot 后续步骤使用
        policy = snapshot.get("policy_id")
        # 经 snapshot.get 取得 revision，供 from_snapshot 后续步骤使用
        revision = snapshot.get("policy_revision")
        # 经 snapshot.get 取得 digest，供 from_snapshot 后续步骤使用
        digest = snapshot.get("sticky_key_hash")
        # 根据 any、value、isinstance、bool、owner 识别可提前完成的路径，避免继续执行后续步骤
        if any(
            isinstance(value, bool) or not isinstance(value, int) or value <= 0
            for value in (owner, collection, policy, revision)
        ):
            # 将 此分支约定的值 交还调用方，作为 from_snapshot 的处理结果
            return None
        # 按此处筛选与映射规则准备 targets，限定后续处理的数据范围
        targets = {item.get("target_pool_id") for item in snapshot.get("candidates", []) if isinstance(item, Mapping)}
        # 根据 pool_id、targets、isinstance、bool、int 识别可提前完成的路径，避免继续执行后续步骤
        if pool_id not in targets or not isinstance(pool_id, int) or isinstance(pool_id, bool) or pool_id <= 0:
            # 将 此分支约定的值 交还调用方，作为 from_snapshot 的处理结果
            return None
        # 根据 isinstance、digest、str、len 识别可提前完成的路径，避免继续执行后续步骤
        if not isinstance(digest, str) or len(digest) != 64:
            # 将 此分支约定的值 交还调用方，作为 from_snapshot 的处理结果
            return None
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 经 bytes.fromhex 取得 raw，供 from_snapshot 后续步骤使用
            raw = bytes.fromhex(digest)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except ValueError:
            # 将 此分支约定的值 交还调用方，作为 from_snapshot 的处理结果
            return None
        # 经 hashlib.sha256(…).digest 取得 key_hash，供 from_snapshot 后续步骤使用
        key_hash = hashlib.sha256(f"{owner}:{collection}:{policy}:{revision}:".encode() + raw).digest()
        # 将 cls、pool_id、key_hash、owner 交还调用方，作为 from_snapshot 的处理结果
        return cls(f"enterprise:{owner}", pool_id, key_hash)


def _db_time(value: datetime) -> datetime:
    """Normalize aware input while preserving the database's naive UTC convention."""
    # No local-time conversion is allowed for an already normalized database timestamp.
    return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo else value


async def load_sticky_account_id(session: AsyncSession, route: StickyRoute, *, at: datetime) -> int | None:
    """Read an unexpired binding in exactly one scope, pool and conversation."""
    # Callers must still enforce account health, model, capacity and lease gates.
    account_id = await session.scalar(
        select(StickyBinding.account_id)
        .join(
            AccountPoolMembership,
            (
                (AccountPoolMembership.pool_id == StickyBinding.pool_id)
                & (AccountPoolMembership.account_id == StickyBinding.account_id)
                & (AccountPoolMembership.scope_key == StickyBinding.scope_key)
            ),
        )
        .join(AccountPool, AccountPool.id == StickyBinding.pool_id)
        .where(
            AccountPoolMembership.enabled.is_(True),
            AccountPool.status == "active",
            StickyBinding.scope_key == route.scope_key,
            StickyBinding.pool_id == route.pool_id,
            StickyBinding.sticky_key_hash == route.key_hash,
            StickyBinding.expires_at > _db_time(at),
        )
    )

    # SQLAlchemy exposes scalar results as Any; normalize the public repository contract.
    return int(account_id) if account_id is not None else None


async def save_sticky_binding(session: AsyncSession, route: StickyRoute, *, account_id: int, at: datetime) -> None:
    """Upsert in the success transaction; a later success wins concurrent completions."""
    # Lock the live membership to prevent deletion or disabling between checking and upserting.
    membership = await session.scalar(
        select(AccountPoolMembership.id)
        .join(AccountPool, AccountPool.id == AccountPoolMembership.pool_id)
        .where(
            AccountPoolMembership.scope_key == route.scope_key,
            AccountPoolMembership.pool_id == route.pool_id,
            AccountPoolMembership.account_id == account_id,
            AccountPoolMembership.enabled.is_(True),
            AccountPool.status == "active",
        )
        .with_for_update(read=True)
    )
    # 根据 membership 识别可提前完成的路径，避免继续执行后续步骤
    if membership is None:
        # 在 save_sticky_binding 此路径结束处理，避免落入后续不适用的操作
        return
    # The unique key handles concurrent first inserts; old completions cannot overwrite newer ones.
    completed_at = _db_time(at)
    # 保存 scope 的阶段状态，供 save_sticky_binding 后续判断与输出复用
    scope = "system" if route.scope_key == "system" else "enterprise"
    # 经 mysql_insert(…).values 取得 statement，供 save_sticky_binding 后续步骤使用
    statement = mysql_insert(StickyBinding).values(
        scope=scope,
        scope_key=route.scope_key,
        enterprise_id=None if scope == "system" else int(route.scope_key.split(":", 1)[1]),
        pool_id=route.pool_id,
        sticky_key_hash=route.key_hash,
        account_id=account_id,
        created_at=completed_at,
        updated_at=completed_at,
        expires_at=completed_at + STICKY_TTL,
        version=1,
    )
    # Historical rows may have no updated_at; their creation time remains the ordering fence.
    last_success = func.coalesce(StickyBinding.updated_at, StickyBinding.created_at)
    # 保存 newer 的阶段状态，供 save_sticky_binding 后续判断与输出复用
    newer = last_success < completed_at
    # MySQL evaluates assignments in order: update the time fence last.
    await session.execute(
        statement.on_duplicate_key_update(
            [
                ("account_id", case((newer, account_id), else_=StickyBinding.account_id)),
                ("version", case((newer, StickyBinding.version + 1), else_=StickyBinding.version)),
                ("expires_at", func.greatest(StickyBinding.expires_at, completed_at + STICKY_TTL)),
                ("updated_at", func.greatest(last_success, completed_at)),
            ]
        )
    )
