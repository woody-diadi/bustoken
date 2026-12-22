"""Read-only inventory of enterprise, internal-rule and supplier-contract timezones.

Run from the backend root: python -B tools/audit_business_timezones.py
Only identifiers, status and timezone columns are read; no business rows are modified.
"""

# Load the normal model registry; never connect or run DDL during module import.
import asyncio

# 装配 json 依赖，使 audit_business_timezones 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 audit_business_timezones 使用标准接口完成其职责
from pathlib import Path

# 装配 sys 依赖，使 audit_business_timezones 使用标准接口完成其职责
import sys

# 装配 Any 依赖，使 audit_business_timezones 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select, text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession


# Direct CLI execution needs the backend package root, matching other maintenance tools.
ROOT = Path(__file__).resolve().parents[1]
# 依据 sys.path、str、ROOT 区分处理路径，保证 audit_business_timezones 只执行适用分支
if str(ROOT) not in sys.path:
    # 调用 sys.path.insert 完成 audit_business_timezones 此阶段的边界操作
    sys.path.insert(0, str(ROOT))

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings  # noqa: E402

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import async_session  # noqa: E402

# 复用共享边界 app.domains，避免在本模块复制其规则
from app.domains import load_domain_models  # noqa: E402

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base  # noqa: E402

# 复用共享边界 app.utils.business_calendar，避免在本模块复制其规则
from app.utils.business_calendar import timezone_name  # noqa: E402


# External pricing and subscription contract zones intentionally remain independent.
INTERNAL_TABLES = frozenset({"quota_cycle_policies", "export_schedules"})


def classify(table: str, zone: str | None, enterprise_zone: str | None) -> str:
    """Distinguish invalid configuration, historical internal differences and supplier exceptions."""
    # Invalid names need explicit repair; a differing valid supplier zone is expected contract data.
    try:
        # 根据 isinstance、zone、str 识别可提前完成的路径，避免继续执行后续步骤
        if not isinstance(zone, str):
            # 将 此分支约定的值 交还调用方，作为 classify 的处理结果
            return "invalid_timezone"
        # 调用 timezone_name 完成 classify 此阶段的边界操作
        timezone_name(zone)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except ValueError:
        # 将 此分支约定的值 交还调用方，作为 classify 的处理结果
        return "invalid_timezone"
    # 根据 table 识别可提前完成的路径，避免继续执行后续步骤
    if table == "enterprises":
        # 将 此分支约定的值 交还调用方，作为 classify 的处理结果
        return "enterprise_calendar"
    # 根据 table、INTERNAL_TABLES 识别可提前完成的路径，避免继续执行后续步骤
    if table not in INTERNAL_TABLES:
        # 将 此分支约定的值 交还调用方，作为 classify 的处理结果
        return "supplier_contract_retained"
    # 将 zone、enterprise_zone 交还调用方，作为 classify 的处理结果
    return "aligned" if zone == enterprise_zone else "historical_snapshot_review"


async def inventory(db: AsyncSession) -> dict[str, Any]:
    """Read timezone-bearing tables without rewriting legacy timestamps or snapshots."""
    # Whitelisted fields exclude configuration JSON, credentials and business content.
    load_domain_models()
    # 保存 enterprise_table 的阶段状态，供 inventory 后续判断与输出复用
    enterprise_table = Base.metadata.tables["enterprises"]
    # 按此处筛选与映射规则准备 enterprises，限定后续处理的数据范围
    enterprises: dict[int, str] = {
        row[0]: row[1]
        for row in (await db.execute(select(enterprise_table.c.id, enterprise_table.c.financial_timezone))).all()
    }
    # 为 inventory 固定 rows 的成员与顺序，后续处理以此集合为边界
    rows = []
    # 逐轮处理 sorted、Base.metadata.tables.values、value.name，使 inventory 按声明的范围推进
    for table in sorted(Base.metadata.tables.values(), key=lambda value: value.name):
        # 按此处筛选与映射规则准备 zone_columns，限定后续处理的数据范围
        zone_columns = [
            column for column in table.c if column.name in {"timezone", "billing_timezone", "financial_timezone"}
        ]
        # 依据 zone_columns 区分处理路径，保证 inventory 只执行适用分支
        if not zone_columns:
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 按此处筛选与映射规则准备 columns，限定后续处理的数据范围
        columns = [table.c[name] for name in ("id", "enterprise_id", "status") if name in table.c]
        # 逐轮处理 Await.mappings、db.execute、select、columns、zone_columns，使 inventory 按声明的范围推进
        for row in (await db.execute(select(*columns, *zone_columns))).mappings():
            # 保存 enterprise_id 的阶段状态，供 inventory 后续判断与输出复用
            enterprise_id = row["id"] if table.name == "enterprises" else row.get("enterprise_id")
            # 保存 owner_zone 的阶段状态，供 inventory 后续判断与输出复用
            owner_zone = settings.BUSINESS_TIMEZONE if enterprise_id is None else enterprises.get(int(enterprise_id))
            # 逐轮处理 zone_columns，使 inventory 按声明的范围推进
            for column in zone_columns:
                # 保存 zone 的阶段状态，供 inventory 后续判断与输出复用
                zone = row[column.name]
                # Optional billing zones are absent for non-subscription costs and need no repair.
                if zone is None and column.nullable:
                    # 跳过本轮剩余步骤，继续处理下一个循环成员
                    continue
                # 通过 rows.append 维护 inventory 的阶段集合，使后续成员处理基于最新状态
                rows.append(
                    {
                        "table": table.name,
                        "id": row.get("id"),
                        "enterprise_id": enterprise_id,
                        "status": row.get("status"),
                        "field": column.name,
                        "timezone": zone,
                        "enterprise_timezone": owner_zone,
                        "assessment": classify(table.name, zone, owner_zone),
                    }
                )
    # 将 settings.BUSINESS_TIMEZONE、rows 交还调用方，作为 inventory 的处理结果
    return {"platform_timezone": settings.BUSINESS_TIMEZONE, "read_only": True, "items": rows}


async def main() -> None:
    """Execute the inventory inside a database-enforced read-only transaction."""
    # Production writes are prohibited by the transaction itself, then rolled back on exit.
    async with async_session() as db:
        # 等待 db.execute 完成 main 此阶段的边界操作
        await db.execute(text("SET TRANSACTION READ ONLY"))
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
            print(json.dumps(await inventory(db), ensure_ascii=False, indent=2))
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 回滚事务，撤销尚未提交的数据库变更
            await db.rollback()


# 依据 __name__ 区分处理路径，保证 audit_business_timezones 只执行适用分支
if __name__ == "__main__":
    # This tool never starts workers, runs migrations or updates rule snapshots.
    asyncio.run(main())
