"""BUG-05 的真实 MySQL JSON 筛选回归；RUN_ISOLATED_MYSQL=1 时创建并销毁独立临时实例。"""

# 模块说明：实现 test_content_safety_rule_mysql 的职责、边界和可观察行为。

# 装配 Iterator 依赖，使 test_content_safety_rule_mysql 使用标准接口完成其职责
from collections.abc import Iterator

# 装配 json 依赖，使 test_content_safety_rule_mysql 使用标准接口完成其职责
import json

# 装配 os 依赖，使 test_content_safety_rule_mysql 使用标准接口完成其职责
import os

# 装配 SimpleNamespace 依赖，使 test_content_safety_rule_mysql 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_content_safety_rule_mysql 使用标准接口完成其职责
from typing import Any

# 装配 pytest 依赖，使 test_content_safety_rule_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import create_engine, func, select, text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import URL, Connection

# 复用真实实现 app.domains.integrations.content_safety_api，避免在本模块复制其规则
from app.domains.integrations.content_safety_api import _event_rule_condition

# 复用真实实现 app.domains.integrations.models，避免在本模块复制其规则
from app.domains.integrations.models import ContentValidationEvent

# 复用真实实现 test.support.recovery_mysql，避免在本模块复制其规则
from test.support.recovery_mysql import owned_mysql


# 调用 skipif 获取 pytestmark，供后续业务分支继续处理。
pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_ISOLATED_MYSQL") != "1",
    reason="显式设置 RUN_ISOLATED_MYSQL=1 后使用隔离 mysqld，绝不连接业务数据库",
)


# 合成审计表沿用原始数据集，实例启停和归属校验统一复用公共方法。
@pytest.fixture(scope="module")
def isolated_mysql() -> Iterator[Connection]:
    """Create synthetic audit events inside an owned temporary MySQL server."""
    # 隔离实例忽略服务端配置，在任何支持的系统上均不接触部署数据库。
    with owned_mysql("BUSTOKEN_CONTENT_TEST_MYSQL_PASSWORD") as endpoint:
        # 为 isolated_mysql 准备 engine 场景数据
        engine = create_engine(
            URL.create("mysql+pymysql", username=endpoint.user, host=endpoint.host, port=endpoint.port),
            connect_args={"connect_timeout": 1},
        )
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
            with engine.begin() as connection:
                # 调用 execute 完成当前阶段的外部交互或状态处理。
                connection.execute(text("CREATE DATABASE bug05 CHARACTER SET utf8mb4"))
                # 调用 execute 完成当前阶段的外部交互或状态处理。
                connection.execute(text("USE bug05"))
                # 调用 execute 完成当前阶段的外部交互或状态处理。
                connection.execute(
                    text(
                        "CREATE TABLE content_validation_events (id BIGINT PRIMARY KEY, enterprise_id INT, "
                        "rule_id BIGINT NULL, matched_paths JSON)"
                    )
                )
                # 准备 paths，作为当前流程的中间状态或输出数据。
                paths: list[Any] = [
                    ["mask:7"],
                    ["regex:7"],
                    ["cel:7"],
                    ["mask:7", "regex:7", "regex:7"],
                    ["regex:7:error"],
                    ["provider:7", "provider:local:7"],
                    [
                        "regex:7:body",
                        {"content": "regex:7"},
                        ["regex:7"],
                        "mask:7:error",
                        "regex:7\n",
                        "regex:" + "7" * 5000,
                    ],
                    [],
                    ["cel:7"],
                    ["regex:70"],
                    None,
                    "regex:7",
                    {"content": "regex:7"},
                    7,
                ]
                # 遍历 enumerate(paths, 1)，逐项执行当前集合的处理逻辑。
                for identifier, evidence in enumerate(paths, 1):
                    # 调用 execute 完成当前阶段的外部交互或状态处理。
                    connection.execute(
                        text("INSERT INTO content_validation_events VALUES (:id, :enterprise, :primary, :paths)"),
                        {
                            "id": identifier,
                            "enterprise": 8 if identifier == 9 else 7,
                            "primary": 7 if identifier == 8 else None,
                            "paths": json.dumps(evidence),
                        },
                    )
                # 执行当前表达式，保持其副作用和初始化时序。
                yield connection
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 先释放 SQLAlchemy 连接，再由公共上下文关闭它创建的 MySQL 子进程。
            engine.dispose()


# 业务意图：真实 MySQL 上按全部规则筛选，含重复、重号、异常 JSON、租户隔离和分页。
@pytest.mark.parametrize(
    "identifier,source,expected",
    [
        (7, None, [7, 5, 4, 3, 2, 1]),
        (7, "mask", [7, 4, 1]),
        (7, "regex", [5, 4, 2]),
        (7, "cel", [3]),
        (None, "regex", [10, 5, 4, 2]),
        (None, "cel", [3]),
        (None, "mask", [7, 4, 1]),
        (1, None, []),
    ],
)
def test_mysql_rule_filter_count_and_pagination(
    isolated_mysql: Connection,
    identifier: int | None,
    source: str | None,
    expected: list[int],
) -> None:
    """真实 MySQL 上按全部规则筛选，含重复、重号、异常 JSON、租户隔离和分页。"""
    # 调用 SimpleNamespace 获取 database，供后续业务分支继续处理。
    database = SimpleNamespace(get_bind=lambda: isolated_mysql.engine)
    # 准备 criteria，作为当前流程的中间状态或输出数据。
    criteria = [ContentValidationEvent.enterprise_id == 7, _event_rule_condition(database, identifier, source)]
    # 调用 order_by 获取 statement，供后续业务分支继续处理。
    statement = select(ContentValidationEvent.id).where(*criteria).order_by(ContentValidationEvent.id.desc())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert list(isolated_mysql.scalars(statement)) == expected
    # 调用 scalar 获取 total，供后续业务分支继续处理。
    total = isolated_mysql.scalar(select(func.count()).select_from(ContentValidationEvent).where(*criteria))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert total == len(expected)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert list(isolated_mysql.scalars(statement.offset(2).limit(2))) == expected[2:4]
