"""BUG-24：使用独立临时 MySQL 验证完整统计路由，不访问业务库。"""

# 模块说明：实现 test_content_safety_provider_statistics_mysql 的职责、边界和可观察行为。

# 装配 Iterator 依赖，使 test_content_safety_provider_statistics_mysql 使用标准接口完成其职责
from collections.abc import Iterator

# 装配 datetime, timedelta, timezone 依赖，使 test_content_safety_provider_statistics_mysql 使用标准接口完成其职责
from datetime import datetime, timedelta, timezone

# 装配 json 依赖，使 test_content_safety_provider_statistics_mysql 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_content_safety_provider_statistics_mysql 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_content_safety_provider_statistics_mysql 使用标准接口完成其职责
from typing import Any

# 装配 pytest 依赖，使 test_content_safety_provider_statistics_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import Connection

# 复用真实实现 app.domains.integrations.content_safety_api，避免在本模块复制其规则
from app.domains.integrations.content_safety_api import statistics

# 复用真实实现 test.integration.test_content_safety_coverage_mysql，避免在本模块复制其规则
from test.integration.test_content_safety_coverage_mysql import AsyncConnection

# 复用真实实现 test.integration.test_content_safety_rule_mysql，避免在本模块复制其规则
from test.integration.test_content_safety_rule_mysql import isolated_mysql as isolated_mysql

# 复用真实实现 test.integration.test_content_safety_rule_mysql，避免在本模块复制其规则
from test.integration.test_content_safety_rule_mysql import pytestmark as pytestmark

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import PRIVATE_CONTENT

# 复用真实实现 test.unit.test_content_safety_provider_statistics，避免在本模块复制其规则
from test.unit.test_content_safety_provider_statistics import attempt, evidence


# 业务意图：在已确认归本测试所有的实例内使用独立库，表类型与生产一致。
@pytest.fixture
def statistics_db(isolated_mysql: Connection) -> Iterator[Connection]:
    """在已确认归本测试所有的实例内使用独立库，表类型与生产一致。"""
    # 调用 execute 完成当前阶段的外部交互或状态处理。
    isolated_mysql.execute(text("CREATE DATABASE bug24"))
    # 调用 execute 完成当前阶段的外部交互或状态处理。
    isolated_mysql.execute(text("USE bug24"))
    # 调用 execute 完成当前阶段的外部交互或状态处理。
    isolated_mysql.execute(
        text(
            "CREATE TABLE content_validation_events (id BIGINT PRIMARY KEY, enterprise_id INT, "
            "created_at DATETIME(6), action VARCHAR(16), metadata_json JSON, matched_paths JSON, "
            "provider VARCHAR(32), latency_ms INT, error_code VARCHAR(64), provider_response_json JSON, llm_response_json JSON)"
        )
    )
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 执行当前表达式，保持其副作用和初始化时序。
        yield isolated_mysql
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        isolated_mysql.execute(text("USE bug05"))
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        isolated_mysql.execute(text("DROP DATABASE bug24"))


# 业务意图：写入合成证据，故意让事件顶层身份、耗时和错误与真实执行字段不一致。
def insert(
    db: Connection, identifier: int, cloud: Any, local: Any = None, *, enterprise: int = 7, old: bool = False
) -> None:
    """写入合成证据，故意让事件顶层身份、耗时和错误与真实执行字段不一致。"""
    # 调用 execute 完成当前阶段的外部交互或状态处理。
    db.execute(
        text(
            "INSERT INTO content_validation_events "
            "(id, enterprise_id, created_at, action, metadata_json, matched_paths, provider, latency_ms, error_code, "
            "provider_response_json, llm_response_json) "
            "VALUES (:id, :enterprise, :created, 'allow', :metadata, '[]', 'wrong-provider', 9999, 'wrong-error', :cloud, :local)"
        ),
        {
            "id": identifier,
            "enterprise": enterprise,
            "created": datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=8 if old else 0),
            "metadata": json.dumps({"coverage": {"version": 1, "status": "error"}}),
            "cloud": json.dumps(cloud),
            "local": json.dumps(local),
        },
    )


# 业务意图：统计查询显式限定企业主的本企业。
async def query(db: Connection) -> dict[str, Any]:
    """使用本企业筛选，保留其他企业事件作为隔离对照。"""
    # 调用 statistics 获取 response，供后续业务分支继续处理。
    response = await statistics(
        enterprise_id=7,
        start_at=None,
        end_at=None,
        db=AsyncConnection(db),
        current_user=SimpleNamespace(enterprise_id=7, is_admin=lambda: False),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert PRIVATE_CONTENT not in response.body.decode()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return json.loads(response.body)["data"]


# 业务意图：JSON_TABLE 展开各服务，正确分组、排除外企/超期、区分未知耗时和零耗时。
async def test_mysql_service_counts_latency_and_unattributed_failures(statistics_db: Connection) -> None:
    """JSON_TABLE 展开各服务，正确分组、排除外企/超期、区分未知耗时和零耗时。"""
    # 调用 insert 完成当前阶段的外部交互或状态处理。
    insert(statistics_db, 1, evidence([attempt(status="error", latency_ms=30), attempt(provider_id=8, latency_ms=80)]))
    # 调用 insert 完成当前阶段的外部交互或状态处理。
    insert(
        statistics_db,
        2,
        evidence([attempt(), attempt(provider_id=8, latency_ms=None)]),
        evidence(
            [
                attempt(source="local_llm", account_pool_id=3, provider_model_id=4, binding_id=10, latency_ms=20),
                attempt(
                    source="local_llm",
                    account_pool_id=3,
                    provider_model_id=4,
                    binding_id=11,
                    status="error",
                    latency_ms=40,
                ),
                attempt(source="local_llm", account_pool_id=5, provider_model_id=4, latency_ms=None),
                attempt(source="local_llm", account_pool_id=None, provider_model_id=4, status="error"),
            ]
        ),
    )
    # 调用 insert 完成当前阶段的外部交互或状态处理。
    insert(
        statistics_db, 3, evidence([attempt(provider_id=None, status="error"), attempt(provider_id=9, latency_ms=0)])
    )
    # 调用 insert 完成当前阶段的外部交互或状态处理。
    insert(statistics_db, 4, evidence([attempt(status="error")]), enterprise=8)
    # 调用 insert 完成当前阶段的外部交互或状态处理。
    insert(statistics_db, 5, evidence([attempt(status="error")]), old=True)
    # 调用 query 获取 data，供后续业务分支继续处理。
    data = await query(statistics_db)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["provider_unattributed_failures"] == {"cloud": 1, "local_llm": 1}
    # 准备 rows，作为当前流程的中间状态或输出数据。
    rows = data["providers"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(rows) == 5
    # 准备 cloud，作为当前流程的中间状态或输出数据。
    cloud = {row["provider_id"]: row for row in rows if row["source"] == "cloud"}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cloud[7]["requests"] == 2 and cloud[7]["failures"] == 1 and cloud[7]["failure_rate"] == 0.5
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cloud[7]["avg_latency_ms"] == 20 and cloud[8]["avg_latency_ms"] == 80
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cloud[9]["avg_latency_ms"] == 0
    # 准备 local，作为当前流程的中间状态或输出数据。
    local = {row["account_pool_id"]: row for row in rows if row["source"] == "local_llm"}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert local[3]["requests"] == 2 and local[3]["failures"] == 1 and local[3]["avg_latency_ms"] == 30
    # 保证内部不变量成立，避免无效状态继续传播。
    assert local[5]["avg_latency_ms"] is None


# 业务意图：无效 JSON 结构、类型、来源或结果不伪造成功；明确失败且缺身份时单独计数。
async def test_mysql_invalid_json_shapes_do_not_create_false_service_statistics(statistics_db: Connection) -> None:
    """无效 JSON 结构、类型、来源或结果不伪造成功；明确失败且缺身份时单独计数。"""
    # 准备 payloads，作为当前流程的中间状态或输出数据。
    payloads = [
        None,
        [],
        "invalid",
        1,
        {"version": 2, "attempts": [attempt()]},
        {"version": True, "attempts": [attempt()]},
        {"version": 1, "attempts": "invalid"},
        {"version": 1, "attempts": {}},
        evidence([None, "invalid", 1, [], {}, attempt(status="skipped"), attempt(source="regex")]),
        evidence(
            [
                attempt(provider_id=value, status="error")
                for value in (None, 0, -1, True, "7", {"private": PRIVATE_CONTENT})
            ]
        ),
    ]
    # 遍历 enumerate(payloads, 1)，逐项执行当前集合的处理逻辑。
    for identifier, payload in enumerate(payloads, 1):
        # 调用 insert 完成当前阶段的外部交互或状态处理。
        insert(statistics_db, identifier, payload)
    # 调用 query 获取 data，供后续业务分支继续处理。
    data = await query(statistics_db)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["providers"] == []
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["provider_unattributed_failures"] == {"cloud": 6, "local_llm": 0}
