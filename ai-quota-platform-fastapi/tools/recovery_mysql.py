"""Streamed database fingerprints and explicit MySQL recovery preconditions."""

# Inventory reads and target checks reuse the same explicit endpoint as dump/import.
from __future__ import annotations

# 装配 hashlib 依赖，使 recovery_mysql 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 recovery_mysql 使用标准接口完成其职责
import json

# 装配 Any 依赖，使 recovery_mysql 使用标准接口完成其职责
from typing import Any

# 装配 pymysql 依赖，使 recovery_mysql 使用标准接口完成其职责
import pymysql

# 装配 backup 依赖，使 recovery_mysql 使用标准接口完成其职责
from tools import database_backup as backup

# 复用共享边界 tools.recovery_plan，避免在本模块复制其规则
from tools.recovery_plan import Endpoint


def server_identity() -> dict[str, str]:
    """Read the connected server identity rather than trusting a host string."""
    # Server UUID remains stable across hostname aliases; a restored instance must differ.
    connection = backup._connect()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 connection.cursor() 内，退出时交还上下文管理器收尾
        with connection.cursor() as cursor:
            # 调用 cursor.execute 完成 server_identity 此阶段的边界操作
            cursor.execute("SELECT @@server_uuid, VERSION(), @@event_scheduler")
            # 经 cursor.fetchone 取得 (server_uuid, version, scheduler)，供 server_identity 后续步骤使用
            server_uuid, version, scheduler = cursor.fetchone()
        # 将 str、server_uuid、version、scheduler 交还调用方，作为 server_identity 的处理结果
        return {"server_uuid": str(server_uuid), "mysql_version": str(version), "event_scheduler": str(scheduler)}
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 connection.close 的资源收尾，避免 server_identity 结束后继续占用该资源
        connection.close()


def database_inventory(database: str) -> dict[str, Any]:
    """Fingerprint every row with bounded client memory and deterministic primary-key ordering."""
    # A maintenance window is required; independent snapshots cannot cover external files.
    backup._validate_mysql_identifier(database)
    # 经 backup._connect 取得 connection，供 database_inventory 后续步骤使用
    connection = backup._connect(database=database)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 connection.cursor() 内，退出时交还上下文管理器收尾
        with connection.cursor() as cursor:
            # 调用 cursor.execute 完成 database_inventory 此阶段的边界操作
            cursor.execute(
                "SELECT table_name, table_type, engine FROM information_schema.tables "
                "WHERE table_schema=%s ORDER BY table_name",
                (database,),
            )
            # 按查询约定提取 tables，让后续逻辑区分空结果和实际记录
            tables = cursor.fetchall()
        # 当前应用结构不使用存储程序或触发器；自定义对象必须显式纳入新版本验收，不能漏检。
        with connection.cursor() as cursor:
            # 调用 cursor.execute 完成 database_inventory 此阶段的边界操作
            cursor.execute(
                "SELECT (SELECT COUNT(*) FROM information_schema.routines WHERE routine_schema=%s) + "
                "(SELECT COUNT(*) FROM information_schema.triggers WHERE trigger_schema=%s) + "
                "(SELECT COUNT(*) FROM information_schema.events WHERE event_schema=%s)",
                (database, database, database),
            )
            # 用 cursor.fetchone 守住此处前置约束，不满足合法路径时立即拒绝继续
            if cursor.fetchone()[0]:
                # 终止 database_inventory 此条失败路径，将异常交给调用方决定后续处理
                raise backup.BackupSecurityError(
                    "custom routines, triggers and events need a supported recovery profile"
                )
        # 用 tables 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not tables:
            # 终止 database_inventory 此条失败路径，将异常交给调用方决定后续处理
            raise backup.BackupSecurityError("source database contains no tables")
        # 为 database_inventory 固定 result 的成员与顺序，后续处理以此集合为边界
        result: dict[str, Any] = {}
        # 逐轮处理 tables，使 database_inventory 按声明的范围推进
        for name, table_type, engine in tables:
            # Reject unsupported structures instead of silently declaring partial coverage.
            if table_type != "BASE TABLE" or engine != "InnoDB":
                # 终止 database_inventory 此条失败路径，将异常交给调用方决定后续处理
                raise backup.BackupSecurityError("this backup version requires InnoDB base tables")
            # 经 backup._quote_mysql_identifier 取得 quoted，供 database_inventory 后续步骤使用
            quoted = backup._quote_mysql_identifier(name, label="table")
            # 把资源使用限定在 connection.cursor() 内，退出时交还上下文管理器收尾
            with connection.cursor() as cursor:
                # 调用 cursor.execute 完成 database_inventory 此阶段的边界操作
                cursor.execute(f"SHOW CREATE TABLE {quoted}")
                # 经 str 取得 definition，供 database_inventory 后续步骤使用
                definition = str(cursor.fetchone()[1])
                # 调用 cursor.execute 完成 database_inventory 此阶段的边界操作
                cursor.execute(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema=%s AND table_name=%s ORDER BY ordinal_position",
                    (database, name),
                )
                # 按此处筛选与映射规则准备 columns，限定后续处理的数据范围
                columns = [row[0] for row in cursor.fetchall()]
                # 调用 cursor.execute 完成 database_inventory 此阶段的边界操作
                cursor.execute(
                    "SELECT column_name FROM information_schema.statistics "
                    "WHERE table_schema=%s AND table_name=%s AND index_name='PRIMARY' ORDER BY seq_in_index",
                    (database, name),
                )
                # 按此处筛选与映射规则准备 primary，限定后续处理的数据范围
                primary = [row[0] for row in cursor.fetchall()]
            # 用 primary 守住此处前置约束，不满足合法路径时立即拒绝继续
            if not primary:
                # 终止 database_inventory 此条失败路径，将异常交给调用方决定后续处理
                raise backup.BackupSecurityError("table without primary key cannot be fingerprinted")
            # Project explicit columns; server-side cursors avoid materializing entire tables.
            projection = ",".join(backup._quote_mysql_identifier(x, label="column") for x in columns)
            # 经 Constant.join 取得 ordering，供 database_inventory 后续步骤使用
            ordering = ",".join(backup._quote_mysql_identifier(x, label="column") for x in primary)
            # 经 hashlib.sha256 取得 digest，供 database_inventory 后续步骤使用
            digest = hashlib.sha256()
            # 保存 count 的阶段状态，供 database_inventory 后续判断与输出复用
            count = 0
            # 把资源使用限定在 connection.cursor(pymysql.cursors.SSCursor) 内，退出时交还上下文管理器收尾
            with connection.cursor(pymysql.cursors.SSCursor) as cursor:
                # 调用 cursor.execute 完成 database_inventory 此阶段的边界操作
                cursor.execute(f"SELECT {projection} FROM {quoted} ORDER BY {ordering}")
                # 逐轮处理 rows、cursor.fetchmany，使 database_inventory 按声明的范围推进
                while rows := cursor.fetchmany(256):
                    # 逐轮处理 rows，使 database_inventory 按声明的范围推进
                    for row in rows:
                        # 经 json.dumps(…).encode 取得 encoded，供 database_inventory 后续步骤使用
                        encoded = json.dumps(
                            [(type(value).__name__, repr(value)) for value in row],
                            ensure_ascii=False,
                            separators=(",", ":"),
                        ).encode()
                        # 通过 digest.update 维护 database_inventory 的阶段集合，使后续成员处理基于最新状态
                        digest.update(len(encoded).to_bytes(8, "big"))
                        # 通过 digest.update 维护 database_inventory 的阶段集合，使后续成员处理基于最新状态
                        digest.update(encoded)
                        # 推进 count 的累计状态，让后续判定包含本轮处理结果
                        count += 1
            # 为 database_inventory 固定 result[name] 的成员与顺序，后续处理以此集合为边界
            result[name] = {
                "rows": count,
                "rows_sha256": digest.hexdigest(),
                "ddl_sha256": hashlib.sha256(definition.encode()).hexdigest(),
            }
        # 将 result 交还调用方，作为 database_inventory 的处理结果
        return result
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 connection.close 的资源收尾，避免 database_inventory 结束后继续占用该资源
        connection.close()


def require_empty_target(endpoint: Endpoint, expected_uuid: str, source_uuid: str) -> dict[str, str]:
    """Verify identity, event isolation and an absent target schema before importing SQL."""
    # An empty-but-existing schema may contain routines/events, so require complete absence.
    identity = server_identity()
    # 用 identity[索引].lower、expected_uuid.lower、identity 守住此处前置约束，不满足合法路径时立即拒绝继续
    if identity["server_uuid"].lower() != expected_uuid.lower():
        # 终止 require_empty_target 此条失败路径，将异常交给调用方决定后续处理
        raise backup.BackupSecurityError("restore target server UUID does not match the reviewed plan")
    # 用 identity[索引].lower、source_uuid.lower、identity 守住此处前置约束，不满足合法路径时立即拒绝继续
    if identity["server_uuid"].lower() == source_uuid.lower():
        # 终止 require_empty_target 此条失败路径，将异常交给调用方决定后续处理
        raise backup.BackupSecurityError("restore target must be a different MySQL instance from the source")
    # 用 identity[索引].upper、identity 守住此处前置约束，不满足合法路径时立即拒绝继续
    if identity["event_scheduler"].upper() not in {"OFF", "DISABLED"}:
        # 终止 require_empty_target 此条失败路径，将异常交给调用方决定后续处理
        raise backup.BackupSecurityError("restore target event scheduler must be disabled")
    # 用 backup.DISALLOWED_DATABASES、endpoint.database.lower 守住此处前置约束，不满足合法路径时立即拒绝继续
    if endpoint.database.lower() in backup.DISALLOWED_DATABASES:
        # 终止 require_empty_target 此条失败路径，将异常交给调用方决定后续处理
        raise backup.BackupSecurityError("refusing protected target database")
    # 经 backup._connect 取得 connection，供 require_empty_target 后续步骤使用
    connection = backup._connect()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 connection.cursor() 内，退出时交还上下文管理器收尾
        with connection.cursor() as cursor:
            # 调用 cursor.execute 完成 require_empty_target 此阶段的边界操作
            cursor.execute(
                "SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name=%s", (endpoint.database,)
            )
            # 用 cursor.fetchone 守住此处前置约束，不满足合法路径时立即拒绝继续
            if cursor.fetchone()[0]:
                # 终止 require_empty_target 此条失败路径，将异常交给调用方决定后续处理
                raise backup.BackupSecurityError("restore target database must not exist")
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 connection.close 的资源收尾，避免 require_empty_target 结束后继续占用该资源
        connection.close()
    # 将 identity 交还调用方，作为 require_empty_target 的处理结果
    return identity
