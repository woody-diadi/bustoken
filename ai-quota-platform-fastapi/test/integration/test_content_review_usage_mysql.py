"""Historical upgrade remains immutable; fresh collections use their own review contract."""

# 模块说明：实现 test_content_review_usage_mysql 的职责、边界和可观察行为。

# 装配 os 依赖，使 test_content_review_usage_mysql 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_content_review_usage_mysql 使用标准接口完成其职责
from pathlib import Path

# 装配 pytest 依赖，使 test_content_review_usage_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
# 复用真实实现 test.integration.test_content_safety_rule_mysql，避免在本模块复制其规则
from test.integration.test_content_safety_rule_mysql import isolated_mysql as isolated_mysql




# 调用 skipif 获取 pytestmark，供后续业务分支继续处理。
pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_ISOLATED_MYSQL") != "1", reason="Requires explicitly enabled isolated MySQL"
)
# 准备 ROOT，作为当前流程的中间状态或输出数据。
ROOT = Path(__file__).resolve().parents[2]


# 业务意图：Execute release SQL including MySQL client delimiter directives.
def execute_script(connection, script):
    """Execute release SQL including MySQL client delimiter directives."""
    # 准备 delimiter，作为当前流程的中间状态或输出数据。
    delimiter = ";"
    # 准备 buffer，作为当前流程的中间状态或输出数据。
    buffer = []
    # 遍历 script.splitlines()，逐项执行当前集合的处理逻辑。
    for line in script.splitlines():
        # 根据 line.startswith('DELIMITER ') 选择对应业务分支。
        if line.startswith("DELIMITER "):
            # 准备 delimiter，作为当前流程的中间状态或输出数据。
            delimiter = line.split()[1]
            # 根据当前条件调整循环控制流。
            continue
        # 根据 not line.strip() or line.lstrip().startswith('--') 选择对应业务分支。
        if not line.strip() or line.lstrip().startswith("--"):
            # 根据当前条件调整循环控制流。
            continue
        # 调用 append 完成当前阶段的外部交互或状态处理。
        buffer.append(line)
        # 根据 line.rstrip().endswith(delimiter) 选择对应业务分支。
        if line.rstrip().endswith(delimiter):
            # 准备 statement，作为当前流程的中间状态或输出数据。
            statement = "\n".join(buffer).rstrip()[: -len(delimiter)]
            # 调用 exec_driver_sql 完成当前阶段的外部交互或状态处理。
            connection.exec_driver_sql(statement)
            # 准备 buffer，作为当前流程的中间状态或输出数据。
            buffer = []
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not buffer


# 业务意图：Use only this fixture's private MySQL instance to verify current review columns.
def test_current_schema_review_identity_columns(isolated_mysql):
    """Fresh installation includes the required review identity fields."""
    db = isolated_mysql
    full = (ROOT / "docs/sql/full/initial_schema.sql").read_text(encoding="utf-8")
    execute_script(db, full.replace("tokenplatform", "content_review_current"))
    columns = list(db.execute(text(
        "SELECT column_name,is_nullable FROM information_schema.columns "
        "WHERE table_schema='content_review_current' AND table_name='content_review_calls'"
    )))
    by_name = dict(columns)
    for name in ("collection_id", "provider_id", "endpoint_identity", "request_digest"):
        assert by_name[name] == "NO"


@pytest.mark.asyncio
async def test_concurrent_review_claims_and_success_replay_use_one_consumption(monkeypatch):
    """Real MySQL unique-key arbitration prevents concurrent and uncertain resends."""

    # 装配 asyncio 依赖，使 test_concurrent_review_claims_and_success_replay_use_one_consumption 使用标准接口完成其职责
    import asyncio

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy import func, select

    # 复用真实实现 app.domains.integrations，避免在本模块复制其规则
    from app.domains.integrations import review_usage

    # 复用真实实现 app.domains.integrations.review_usage_models，避免在本模块复制其规则
    from app.domains.integrations.review_usage_models import ContentReviewCall

    # 复用真实实现 test.support.collection_mysql，避免在本模块复制其规则
    from test.support.collection_mysql import async_database, collection_database

    # 复用真实实现 test.unit.test_content_review_usage，避免在本模块复制其规则
    from test.unit.test_content_review_usage import call_values

    # 把资源使用限定在 collection_database() 内，退出时交还上下文管理器收尾
    with collection_database() as database:
        # 为 concurrent_review_claims_and_success_replay_use_one_consumption 准备 (engine, sessions) 场景数据
        engine, sessions = async_database(database)
        # 为 concurrent_review_claims_and_success_replay_use_one_consumption 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(review_usage, "async_session", sessions)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 为 concurrent_review_claims_and_success_replay_use_one_consumption 准备 values 场景数据
            values = call_values()
            # 为 concurrent_review_claims_and_success_replay_use_one_consumption 准备 outcomes 场景数据
            outcomes = await asyncio.gather(
                review_usage.begin_call(values), review_usage.begin_call(values), return_exceptions=True
            )
            # 核对 outcomes.count 满足 concurrent_review_claims_and_success_replay_use_one_consumption 的预期契约
            assert outcomes.count(None) == 1
            # 核对 sum、outcome、outcomes、isinstance、ValueError 满足 concurrent_review_claims_and_success_replay_use_one_cons…
            assert sum(isinstance(outcome, ValueError) and str(outcome) == "content_review_call_unresolved" for outcome in outcomes) == 1
            # 等待 review_usage.finish_call 完成 test_concurrent_review_claims_and_success_replay_use_one_consumption 此阶段的边…
            await review_usage.finish_call(values["id"], response={"usage": {"input_tokens": 9, "output_tokens": 2}}, decision="block", failure=None)
            # 按查询约定提取 replay，让后续逻辑区分空结果和实际记录
            replay = await review_usage.begin_call({**call_values(), "provider_account_id": 999})
            # 核对 replay、replay.decision 满足 concurrent_review_claims_and_success_replay_use_one_consumption 的预期契约
            assert replay is not None and replay.decision == "block"
            # 核对 replay.identity、values 满足 concurrent_review_claims_and_success_replay_use_one_consumption 的预期契约
            assert replay.identity["provider_account_id"] == values["provider_account_id"]
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 concurrent_review_claims_and_success_replay_use_one_consumption 通过
            with pytest.raises(ValueError, match="content_review_request_conflict"):
                # 等待 review_usage.begin_call 完成 test_concurrent_review_claims_and_success_replay_use_one_consumption 此阶…
                await review_usage.begin_call({**values, "request_digest": "f" * 64})
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 核对 db.scalar、select(…).select_from、ContentReviewCall、select、func.co… 满足 concurrent_review_claims_and_…
                assert await db.scalar(select(func.count()).select_from(ContentReviewCall)) == 1
                # 为 concurrent_review_claims_and_success_replay_use_one_consumption 准备 row 场景数据
                row = await db.get(ContentReviewCall, values["id"])
                # 核对 row.input_tokens、row.output_tokens、row.decision 满足 concurrent_review_claims_and_success_replay_use…
                assert (row.input_tokens, row.output_tokens, row.decision) == (9, 2, "block")
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 test_concurrent_review_claims_and_success_replay_use_one_consumption 结束后继续占用该资源
            await engine.dispose()
