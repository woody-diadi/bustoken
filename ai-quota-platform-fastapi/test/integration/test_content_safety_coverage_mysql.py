"""BUG-07：在独立临时 MySQL 上执行实际统计路由的 JSON 分组查询。"""

# 模块说明：实现 test_content_safety_coverage_mysql 的职责、边界和可观察行为。

# 装配 datetime, timezone 依赖，使 test_content_safety_coverage_mysql 使用标准接口完成其职责
from datetime import datetime, timezone

# 装配 json 依赖，使 test_content_safety_coverage_mysql 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_content_safety_coverage_mysql 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_content_safety_coverage_mysql 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import Connection

# 复用真实实现 app.domains.integrations.content_safety_api，避免在本模块复制其规则
from app.domains.integrations.content_safety_api import statistics

# 复用真实实现 test.integration.test_content_safety_rule_mysql，避免在本模块复制其规则
from test.integration.test_content_safety_rule_mysql import isolated_mysql as isolated_mysql

# 复用真实实现 test.integration.test_content_safety_rule_mysql，避免在本模块复制其规则
from test.integration.test_content_safety_rule_mysql import pytestmark as pytestmark


# 业务意图：让实际异步统计函数使用已验证属于测试进程的同步 MySQL 连接。
class AsyncConnection:
    """让实际异步统计函数使用已验证属于测试进程的同步 MySQL 连接。"""

    # 业务意图：保存隔离实例中的连接。
    def __init__(self, connection: Connection) -> None:
        """保存隔离实例中的连接。"""
        # 准备 self.connection，作为当前流程的中间状态或输出数据。
        self.connection = connection

    # 业务意图：执行实际 SQLAlchemy 标量查询。
    async def scalar(self, statement: Any) -> Any:
        """执行实际 SQLAlchemy 标量查询。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.connection.scalar(statement)

    # 业务意图：执行实际 SQLAlchemy 结果集查询。
    async def execute(self, statement: Any) -> Any:
        """执行实际 SQLAlchemy 结果集查询。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.connection.execute(statement)

    # 业务意图：提供生产方言，服务统计使用真实 MySQL JSON_TABLE。
    def get_bind(self) -> Any:
        """提供生产方言，服务统计使用真实 MySQL JSON_TABLE。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.connection.engine


# 业务意图：正常通过、失败、跳过、未知 JSON 与企业隔离按真实 MySQL 语义聚合。
async def test_mysql_coverage_statistics_use_detected_stage_denominator(isolated_mysql: Connection) -> None:
    """正常通过、失败、跳过、未知 JSON 与企业隔离按真实 MySQL 语义聚合。"""
    # 准备 connection，作为当前流程的中间状态或输出数据。
    connection = isolated_mysql
    # UNION 多次读取事件表，使用隔离实例内的普通表以匹配生产表语义。
    connection.execute(text("CREATE DATABASE bug07"))
    # 调用 execute 完成当前阶段的外部交互或状态处理。
    connection.execute(text("USE bug07"))
    # 调用 execute 完成当前阶段的外部交互或状态处理。
    connection.execute(
        text(
            "CREATE TABLE content_validation_events (id BIGINT PRIMARY KEY, enterprise_id INT, "
            "created_at DATETIME(6), action VARCHAR(16), metadata_json JSON, matched_paths JSON, "
            "provider VARCHAR(32), latency_ms INT, error_code VARCHAR(64), "
            "provider_response_json JSON, llm_response_json JSON)"
        )
    )
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 准备 entries，作为当前流程的中间状态或输出数据。
        entries = [
            ("allow", {"coverage": {"version": 1, "status": "passed"}}),
            ("block", {"coverage": {"version": 1, "status": "matched"}}),
            ("log", {"coverage": {"version": 1, "status": "error"}}),
            ("allow", {"coverage": {"version": 1, "status": "skipped"}}),
            ("block", {"coverage": {"version": 1, "status": "skipped"}}),
            ("block", None),
            ("block", {"coverage": {"version": 2, "status": "matched"}}),
            ("block", {"coverage": {"version": 1, "status": "other"}}),
            ("block", []),
            ("block", {"coverage": []}),
            ("block", {"coverage": {"version": 1, "status": "matched"}}),
        ]
        # 遍历 (1, 10)，逐项执行当前集合的处理逻辑。
        for index in (1, 10):
            # 准备 entries[index][1]['coverage']['detectors']，作为当前流程的中间状态或输出数据。
            entries[index][1]["coverage"]["detectors"] = [
                {"source": "mask", "status": "matched", "replacements": 2},
            ]
        # 调用 replace 获取 now，供后续业务分支继续处理。
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        # 遍历 enumerate(entries, 1)，逐项执行当前集合的处理逻辑。
        for index, (action, metadata) in enumerate(entries, 1):
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            connection.execute(
                text(
                    "INSERT INTO content_validation_events "
                    "(id, enterprise_id, created_at, action, metadata_json, matched_paths) "
                    "VALUES (:id, :enterprise, :created, :action, :metadata, :paths)"
                ),
                {
                    "id": index,
                    "enterprise": 8 if index == 11 else 7,
                    "created": now,
                    "action": action,
                    "metadata": json.dumps(metadata),
                    "paths": json.dumps(["regex:2"] if index == 2 else []),
                },
            )
        # 调用 statistics 获取 response，供后续业务分支继续处理。
        response = await statistics(
            enterprise_id=7,
            start_at=None,
            end_at=None,
            db=AsyncConnection(connection),
            current_user=SimpleNamespace(enterprise_id=7, is_admin=lambda: False),
        )
        # 准备 data，作为当前流程的中间状态或输出数据。
        data = json.loads(response.body)["data"]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert data["summary"] == {
            "total": 10,
            "detected": 3,
            "skipped": 2,
            "unknown": 5,
            "block_rate": 1 / 3,
            "mask_rate": 1 / 3,
            "actions": {"allow": 1, "block": 1, "log": 1},
        }
        # 保证内部不变量成立，避免无效状态继续传播。
        assert sum(row["count"] for row in data["trend"]) == 3
        # 保证内部不变量成立，避免无效状态继续传播。
        assert data["rule_ranking"] == [{"rule": "regex:2", "count": 1}]
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        connection.execute(text("USE bug05"))
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        connection.execute(text("DROP DATABASE bug07"))
