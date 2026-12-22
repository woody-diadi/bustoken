"""Run the CR-06 request interleavings against the full MySQL release schema."""

# Reuse identical assertions; only the database engine differs from the isolated SQLite suite.
from collections.abc import AsyncIterator

# 装配 pytest 依赖，使 test_quota_source_version_races_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import URL

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_release_schema

# 复用真实实现 test.unit.test_quota_source_version_races，避免在本模块复制其规则
from test.unit.test_quota_source_version_races import (
    source_db as source_db,
)

# 复用真实实现 test.unit.test_quota_source_version_races，避免在本模块复制其规则
from test.unit.test_quota_source_version_races import (
    test_change_before_runtime_read_sends_no_request as test_change_before_runtime_read_sends_no_request,
)

# 复用真实实现 test.unit.test_quota_source_version_races，避免在本模块复制其规则
from test.unit.test_quota_source_version_races import (
    test_delete_during_trial_returns_not_found as test_delete_during_trial_returns_not_found,
)

# 复用真实实现 test.unit.test_quota_source_version_races，避免在本模块复制其规则
from test.unit.test_quota_source_version_races import (
    test_disable_during_trial_prevents_automatic_reenable as test_disable_during_trial_prevents_automatic_reenable,
)

# 复用真实实现 test.unit.test_quota_source_version_races，避免在本模块复制其规则
from test.unit.test_quota_source_version_races import (
    test_edit_during_trial_rejects_old_success_or_failure as test_edit_during_trial_rejects_old_success_or_failure,
)

# 复用真实实现 test.unit.test_quota_source_version_races，避免在本模块复制其规则
from test.unit.test_quota_source_version_races import (
    test_edit_failure_rolls_back_version_and_definition as test_edit_failure_rolls_back_version_and_definition,
)

# 复用真实实现 test.unit.test_quota_source_version_races，避免在本模块复制其规则
from test.unit.test_quota_source_version_races import (
    test_final_read_races as test_final_read_races,
)

# 复用真实实现 test.unit.test_quota_source_version_races，避免在本模块复制其规则
from test.unit.test_quota_source_version_races import (
    test_first_completed_trial_wins as test_first_completed_trial_wins,
)

# 复用真实实现 test.unit.test_quota_source_version_races，避免在本模块复制其规则
from test.unit.test_quota_source_version_races import (
    test_partial_success_verifies_matching_version as test_partial_success_verifies_matching_version,
)

# 复用真实实现 test.unit.test_quota_source_version_races，避免在本模块复制其规则
from test.unit.test_quota_source_version_races import (
    test_stale_editor_preserves_trial_and_defaults as test_stale_editor_preserves_trial_and_defaults,
)

# 复用真实实现 test.unit.test_quota_source_version_races，避免在本模块复制其规则
from test.unit.test_quota_source_version_races import (
    test_unchanged_trial_persists_its_own_result as test_unchanged_trial_persists_its_own_result,
)

# 复用真实实现 test.unit.test_quota_source_version_races，避免在本模块复制其规则
from test.unit.test_quota_source_version_races import (
    test_wrong_result_version_and_other_tenant_do_not_write as test_wrong_result_version_and_other_tenant_do_not_write,
)

# 复用真实实现 tools.validate_mysql_release，避免在本模块复制其规则
from tools.validate_mysql_release import FULL_DDL


# These cases require local MySQL and its CLI; all schemas are independently owned and disposable.
pytestmark = pytest.mark.integration


@pytest.fixture
async def source_engine() -> AsyncIterator[AsyncEngine]:
    """Use guarded temporary schema creation and cleanup, never the configured business database."""
    # The shared helper verifies absence and the temporary-name prefix before installing or dropping tables.
    with temporary_release_schema(sources=(FULL_DDL,)) as schema:
        # 为 source_engine 准备 url 场景数据
        url = URL.create(
            "mysql+aiomysql",
            username=settings.MYSQL_USER,
            password=settings.MYSQL_PASSWORD,
            host=settings.MYSQL_HOST,
            port=settings.MYSQL_PORT,
            database=schema,
        )
        # 为 source_engine 准备 engine 场景数据
        engine = create_async_engine(url, isolation_level="REPEATABLE READ")
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # Full DDL keeps MySQL CHECK/FK constraints and row-lock behavior active for every race.
            yield engine
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Close pooled connections before the helper drops its verified temporary schema.
            await engine.dispose()
