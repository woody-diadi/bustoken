"""Shared disposable fixture for old/new real-HTTP gateway benchmarks; never production data."""

# 装配 Iterator 依赖，使 benchmark_gateway_fixture 使用标准接口完成其职责
from collections.abc import Iterator

# 装配 contextmanager 依赖，使 benchmark_gateway_fixture 使用标准接口完成其职责
from contextlib import contextmanager

# 装配 UTC, datetime, timedelta 依赖，使 benchmark_gateway_fixture 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 benchmark_gateway_fixture 使用标准接口完成其职责
from decimal import Decimal

# 装配 json 依赖，使 benchmark_gateway_fixture 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 benchmark_gateway_fixture 使用标准接口完成其职责
from pathlib import Path

# 装配 re 依赖，使 benchmark_gateway_fixture 使用标准接口完成其职责
import re

# 装配 tempfile 依赖，使 benchmark_gateway_fixture 使用标准接口完成其职责
import tempfile

# 装配 Any, cast 依赖，使 benchmark_gateway_fixture 使用标准接口完成其职责
from typing import Any, cast

# 装配 uuid4 依赖，使 benchmark_gateway_fixture 使用标准接口完成其职责
from uuid import uuid4


# Controlled upstream returns exactly 100 input + 10 output tokens, no cache/reasoning.
# Original prices 0.4/1.6 CNY per million × explicit fixture supplier factor 0.2 × FX 1.
# Procurement costs are outside this request-lifecycle benchmark: no cost consumer runs.
EXPECTED_QUOTA_EQ_PER_REQUEST = "0.000011200000"
# 为 benchmark_gateway_fixture 固定 _KEEPALIVE 的成员与顺序，后续处理以此集合为边界
_KEEPALIVE: list[tuple[Any, tempfile.TemporaryDirectory[str], Any]] = []


@contextmanager
def initialize_schema(schema: str) -> Iterator[str]:
    """Install and finally drop only a verified-absent loopback benchmark schema."""

    # 装配 pymysql 依赖，使 initialize_schema 使用标准接口完成其职责
    import pymysql

    # 复用共享边界 app.core.config，避免在本模块复制其规则
    from app.core.config import settings

    # 复用共享边界 test.support，避免在本模块复制其规则
    from test.support import mysql_schema

    # 复用共享边界 tools.validate_mysql_release，避免在本模块复制其规则
    from tools.validate_mysql_release import FULL_DDL, PRODUCTION_SEED, mysql_client, rewrite_release_database, run_sql

    # 用 re.fullmatch、schema 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not re.fullmatch(r"tokenplatform_sql_review_[0-9a-f]{12}", schema):
        # 终止 initialize_schema 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("unsafe benchmark schema")
    # 用 settings.MYSQL_HOST、settings.MYSQL_PORT 守住此处前置约束，不满足合法路径时立即拒绝继续
    if settings.MYSQL_HOST != "127.0.0.1" or settings.MYSQL_PORT not in {13306, 13310}:
        # 终止 initialize_schema 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("benchmark requires the isolated loopback MySQL endpoint")
    # 经 pymysql.connect 取得 connection，供 initialize_schema 后续步骤使用
    connection = pymysql.connect(
        host=settings.MYSQL_HOST,
        port=settings.MYSQL_PORT,
        user=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        autocommit=True,
        charset="utf8mb4",
    )
    # 保存 owned 的阶段状态，供 initialize_schema 后续判断与输出复用
    owned = False
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 connection.cursor() 内，退出时交还上下文管理器收尾
        with connection.cursor() as cursor:
            # 调用 cursor.execute 完成 initialize_schema 此阶段的边界操作
            cursor.execute("SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name=%s", (schema,))
            # 用 cursor.fetchone 守住此处前置约束，不满足合法路径时立即拒绝继续
            if cursor.fetchone()[0]:
                # 终止 initialize_schema 此条失败路径，将异常交给调用方决定后续处理
                raise RuntimeError("benchmark schema exists; refusing ownership")
        # 保存 owned 的阶段状态，供 initialize_schema 后续判断与输出复用
        owned = True
        # 经 mysql_client 取得 executable，供 initialize_schema 后续步骤使用
        executable = mysql_client()
        # The driver intentionally binds global engines to this absent owned schema before imports.
        # The release rewriter's business-schema guard still needs a different configured name during DDL only.
        configured_schema = settings.MYSQL_DB
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 保存 settings.MYSQL_DB 的阶段状态，供 initialize_schema 后续判断与输出复用
            settings.MYSQL_DB = "benchmark_ddl_guard_placeholder"
            # 逐轮处理 FULL_DDL、PRODUCTION_SEED，使 initialize_schema 按声明的范围推进
            for source in (FULL_DDL, PRODUCTION_SEED):
                # 调用 run_sql 完成 initialize_schema 此阶段的边界操作
                run_sql(executable, rewrite_release_database(Path(source).read_text(), schema))
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 保存 settings.MYSQL_DB 的阶段状态，供 initialize_schema 后续判断与输出复用
            settings.MYSQL_DB = configured_schema
        # 恢复 records 的结构化输入，后续逻辑只处理解析后的数据形状
        records = json.loads(
            (Path(mysql_schema.__file__).resolve().parents[1] / "fixtures/mysql_acceptance_records.json").read_text()
        )
        # 把资源使用限定在 connection.cursor() 内，退出时交还上下文管理器收尾
        with connection.cursor() as cursor:
            # 调用 cursor.execute 完成 initialize_schema 此阶段的边界操作
            cursor.execute(f"USE `{schema}`")
            # 逐轮处理 records.items，使 initialize_schema 按声明的范围推进
            for table, rows in records.items():
                # 核对 re.fullmatch、table 满足 initialize_schema 的预期契约
                assert re.fullmatch(r"[a-z_]+", table)
                # 逐轮处理 rows，使 initialize_schema 按声明的范围推进
                for row in rows:
                    # 核对 all、re.fullmatch、key、row 满足 initialize_schema 的预期契约
                    assert all(re.fullmatch(r"[a-z_0-9]+", key) for key in row)
                    # 经 Constant.join 取得 fields，供 initialize_schema 后续步骤使用
                    fields = ",".join(f"`{key}`" for key in row)
                    # 经 tuple 取得 values，供 initialize_schema 后续步骤使用
                    values = tuple(
                        bytes.fromhex(value["hex"]) if isinstance(value, dict) else value for value in row.values()
                    )
                    # 调用 cursor.execute 完成 initialize_schema 此阶段的边界操作
                    cursor.execute(f"INSERT INTO `{table}` ({fields}) VALUES ({','.join(['%s'] * len(row))})", values)
        # 向调用方逐项交付 schema
        yield schema
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 依据 owned 区分处理路径，保证 initialize_schema 只执行适用分支
        if owned:
            # 把资源使用限定在 connection.cursor() 内，退出时交还上下文管理器收尾
            with connection.cursor() as cursor:
                # 调用 cursor.execute 完成 initialize_schema 此阶段的边界操作
                cursor.execute(f"DROP DATABASE IF EXISTS `{schema}`")
        # 完成 connection.close 的资源收尾，避免 initialize_schema 结束后继续占用该资源
        connection.close()


def _clone(row: Any, **changes: Any) -> Any:
    """Copy immutable fixture inputs while assigning fresh primary identities."""
    # 按此处筛选与映射规则准备 values，限定后续处理的数据范围
    values = {
        column.key: getattr(row, column.key)
        for column in row.__table__.columns
        if column.key != "id" and column.computed is None
    }
    # 将 type、row、values、changes 交还调用方，作为 _clone 的处理结果
    return type(row)(**{**values, **changes})


async def setup(sessions: Any, size: int, upstream_url: str, *, keys: int = 1) -> list[str]:
    """Publish actual prices, activate a real Key and clone exact-sized candidate supply."""
    # 用 size、keys 守住此处前置约束，不满足合法路径时立即拒绝继续
    if size not in (1, 10, 100, 500) or keys not in (1, 10):
        # 终止 setup 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("unsupported benchmark scale")
    # 用 upstream_url 守住此处前置约束，不满足合法路径时立即拒绝继续
    if upstream_url not in {"http://127.0.0.1:18191/v1", "http://127.0.0.1:18193/v1"}:
        # 终止 setup 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("benchmark requires the controlled loopback upstream")

    # 装配 pytest 依赖，使 setup 使用标准接口完成其职责
    import pytest

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy import select

    # 复用共享边界 app.domains.accounting，避免在本模块复制其规则
    from app.domains.accounting import rate_models

    # 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
    from app.domains.governance.models import AccessKey, QuotaCycle

    # 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
    from app.domains.platform.models.user import User

    # 复用共享边界 app.domains.runtime，避免在本模块复制其规则
    from app.domains.runtime import AccessKeyKeyring

    # 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
    from app.domains.supply.models import AccountPool, AccountPoolMembership, Provider, ProviderAccount, RoutingPolicy

    # 复用共享边界 app.domains.supply.provider_catalog，避免在本模块复制其规则
    from app.domains.supply.provider_catalog import ProviderAccountModel

    # 复用共享边界 test.support.component_licensing，避免在本模块复制其规则
    from test.support.component_licensing import install_component_license

    # 复用共享边界 test.support.payg，避免在本模块复制其规则
    from test.support.payg import publish_fixture_payg

    # 复用共享边界 test.unit.test_licensing_p1，避免在本模块复制其规则
    from test.unit.test_licensing_p1 import issuer as issuer_fixture

    # 保存 raw_key 的阶段状态，供 setup 后续判断与输出复用
    raw_key = "benchmark-key-" + uuid4().hex
    # 为 setup 固定 raw_keys 的成员与顺序，后续处理以此集合为边界
    raw_keys = [raw_key]
    # 经 AccessKeyKeyring.from_environment 取得 ring，供 setup 后续步骤使用
    ring = AccessKeyKeyring.from_environment()
    # 为 now 捕获时间基准，后续时间比较复用这一时点
    now = datetime.now(UTC)
    # 经 hasattr 取得 collection_mode，供 setup 后续步骤使用
    collection_mode = hasattr(rate_models, "ModelCollectionSource")
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as db:
        # 等待 publish_fixture_payg 完成 setup 此阶段的边界操作
        await publish_fixture_payg(db)
        # 依据 collection_mode 区分处理路径，保证 setup 只执行适用分支
        if not collection_mode:

            # The historical release ships draft global aliases; publish through its actual service.
            from app.domains.accounting import rate_api

            # 异步调用完成后保留 administrator，供 setup 后续步骤使用
            administrator = await db.scalar(select(User).where(User.username == "payg-fixture-admin"))
            # 经 cast 取得 historical_api，供 setup 后续步骤使用
            historical_api = cast(Any, rate_api)
            # 等待 historical_api.PlatformRateMetadataService(…).publish_alias 完成 setup 此阶段的边界操作
            await historical_api.PlatformRateMetadataService(db).publish_alias(
                10301, principal=historical_api.PlatformRateMetadataPrincipal(administrator.id, "admin"), published_at=now
            )
        # 异步调用完成后保留 user，供 setup 后续步骤使用
        user = await db.get(User, 100)
        # 保存 user.is_active 的阶段状态，供 setup 后续判断与输出复用
        user.is_active = True
        # 保存 user.role 的阶段状态，供 setup 后续判断与输出复用
        user.role = "employee"
        # 保存 user.max_concurrency 的阶段状态，供 setup 后续判断与输出复用
        user.max_concurrency = 64
        # 异步调用完成后保留 key，供 setup 后续步骤使用
        key = await db.get(AccessKey, 40)
        # 保存 key.key_prefix 的阶段状态，供 setup 后续判断与输出复用
        key.key_prefix = raw_key[:16]
        # 经 ring.digest 取得 key.key_hash，供 setup 后续步骤使用
        key.key_hash = ring.digest(raw_key, key_id=ring.active_key_id)
        # 保存 key.pepper_key_id 的阶段状态，供 setup 后续判断与输出复用
        key.pepper_key_id = ring.active_key_id
        # 保存 key.hash_version 的阶段状态，供 setup 后续判断与输出复用
        key.hash_version = 1
        # 保存 key.status 的阶段状态，供 setup 后续判断与输出复用
        key.status = "active"
        # 为 setup 固定 key.allowed_client_types 的成员与顺序，后续处理以此集合为边界
        key.allowed_client_types = ["openai_chat"]
        # 为 setup 固定 key.request_policy 的成员与顺序，后续处理以此集合为边界
        key.request_policy = {"max_parallel": 64}
        # 经 now.replace 取得 key.claimed_at，供 setup 后续步骤使用
        key.claimed_at = now.replace(tzinfo=None)
        # 异步调用完成后保留 provider，供 setup 后续步骤使用
        provider = await db.get(Provider, 1001)
        # 保存 provider.status 的阶段状态，供 setup 后续判断与输出复用
        provider.status = "active"
        # 保存 provider.api_base_url 的阶段状态，供 setup 后续判断与输出复用
        provider.api_base_url = upstream_url
        # 异步调用完成后保留 account，供 setup 后续步骤使用
        account = await db.get(ProviderAccount, 3101)
        # 保存 account.manual_status 的阶段状态，供 setup 后续判断与输出复用
        account.manual_status = "enabled"
        # 保存 account.availability_mode 的阶段状态，供 setup 后续判断与输出复用
        account.availability_mode = "unlimited"
        # 保存 account.base_url 的阶段状态，供 setup 后续判断与输出复用
        account.base_url = upstream_url

        # 复用共享边界 app.domains.supply.provider_credentials，避免在本模块复制其规则
        from app.domains.supply.provider_credentials import create_api_key_credential

        # 异步调用完成后保留 credential_id，供 setup 后续步骤使用
        credential_id = await create_api_key_credential(
            db,
            enterprise_id=1,
            provider_id=1001,
            label="controlled-benchmark-only",
            secret="synthetic-benchmark-upstream-not-a-real-credential",
        )
        # 保存 account.auth_scheme 的阶段状态，供 setup 后续判断与输出复用
        account.auth_scheme = "api_key"
        # 保存 account.credential_id 的阶段状态，供 setup 后续判断与输出复用
        account.credential_id = credential_id
        # 保存 account.max_concurrency 的阶段状态，供 setup 后续判断与输出复用
        account.max_concurrency = 64
        # 异步调用完成后保留 pool，供 setup 后续步骤使用
        pool = await db.get(AccountPool, 3001)
        # 保存 pool.status 的阶段状态，供 setup 后续判断与输出复用
        pool.status = "active"
        # 保存 pool.routing_policy 的阶段状态，供 setup 后续判断与输出复用
        pool.routing_policy = "priority"
        # 异步调用完成后保留 member，供 setup 后续步骤使用
        member = await db.get(AccountPoolMembership, 3201)
        # 保存 member.enabled 的阶段状态，供 setup 后续判断与输出复用
        member.enabled = True
        # 异步调用完成后保留 binding，供 setup 后续步骤使用
        binding = await db.get(ProviderAccountModel, 3111)
        # 保存 binding.is_active 的阶段状态，供 setup 后续判断与输出复用
        binding.is_active = True
        # 保存 binding.is_manually_disabled 的阶段状态，供 setup 后续判断与输出复用
        binding.is_manually_disabled = False
        # 保存 binding.discovery_status 的阶段状态，供 setup 后续判断与输出复用
        binding.discovery_status = "available"
        # 保存 binding.remote_model_id 的阶段状态，供 setup 后续判断与输出复用
        binding.remote_model_id = "deepseek-chat"
        # 异步调用完成后保留 policy，供 setup 后续步骤使用
        policy = await db.get(RoutingPolicy, 3311)
        # 保存 policy.condition_type 的阶段状态，供 setup 后续判断与输出复用
        policy.condition_type = "default"
        # 异步调用完成后保留 cycle，供 setup 后续步骤使用
        cycle = await db.get(QuotaCycle, 4201)
        # 经 BinOp.replace 取得 cycle.period_start，供 setup 后续步骤使用
        cycle.period_start = (now - timedelta(days=1)).replace(tzinfo=None)
        # 经 BinOp.replace 取得 cycle.period_end，供 setup 后续步骤使用
        cycle.period_end = (now + timedelta(days=30)).replace(tzinfo=None)
        # The fixture's real20 QUOTA-EQ credit/cap is ample for cheap100+10token requests;
        # retain its ledger/projection consistency rather than fabricating extra balances.
        if collection_mode:

            # 复用共享边界 app.domains.supply.model_identity，避免在本模块复制其规则
            from app.domains.supply.model_identity import binding_endpoint_identity

            # 异步调用完成后保留 source，供 setup 后续步骤使用
            source = await db.get(rate_models.ModelCollectionSource, 3121)
            # 经 binding_endpoint_identity 取得 binding.endpoint_identity，供 setup 后续步骤使用
            binding.endpoint_identity = binding_endpoint_identity(account, provider)
            # 保存 source.endpoint_identity 的阶段状态，供 setup 后续判断与输出复用
            source.endpoint_identity = binding.endpoint_identity
        # 逐轮处理 range、size，使 setup 按声明的范围推进
        for index in range(1, size):
            # 经 _clone 取得 added，供 setup 后续步骤使用
            added = _clone(account, account_label=f"benchmark-account-{index}", priority=100 + index)
            # 通过 db.add 维护 setup 的阶段集合，使后续成员处理基于最新状态
            db.add(added)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 通过 db.add 维护 setup 的阶段集合，使后续成员处理基于最新状态
            db.add(_clone(member, account_id=added.id))
            # 经 _clone 取得 added_binding，供 setup 后续步骤使用
            added_binding = _clone(binding, provider_account_id=added.id)
            # 依据 collection_mode 区分处理路径，保证 setup 只执行适用分支
            if collection_mode:
                # 经 binding_endpoint_identity 取得 added_binding.endpoint_identity，供 setup 后续步骤使用
                added_binding.endpoint_identity = binding_endpoint_identity(added, provider)
            # 通过 db.add 维护 setup 的阶段集合，使后续成员处理基于最新状态
            db.add(added_binding)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 依据 collection_mode 区分处理路径，保证 setup 只执行适用分支
            if collection_mode:
                # 通过 db.add 维护 setup 的阶段集合，使后续成员处理基于最新状态
                db.add(
                    _clone(
                        source,
                        account_model_binding_id=added_binding.id,
                        endpoint_identity=added_binding.endpoint_identity,
                    )
                )

        # Ten separate employees and Keys eliminate intentional per-Key quota locks as a benchmark confounder.
        from app.domains.governance.models import (
            QuotaAccount,
            QuotaBalanceProjection,
            QuotaCyclePolicy,
            QuotaLedgerEntry,
            QuotaTransaction,
        )

        # 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
        from app.domains.supply.models import ProviderUsageCapPolicy, ProviderUsageCapPolicyLine

        # 异步调用完成后保留 quota_template，供 setup 后续步骤使用
        quota_template = await db.get(QuotaAccount, 4005)
        # 异步调用完成后保留 cycle_policy_template，供 setup 后续步骤使用
        cycle_policy_template = await db.get(QuotaCyclePolicy, 4101)
        # 异步调用完成后保留 transaction_template，供 setup 后续步骤使用
        transaction_template = await db.get(QuotaTransaction, 7501)
        # 异步调用完成后保留 ledger_template，供 setup 后续步骤使用
        ledger_template = await db.get(QuotaLedgerEntry, 7603)
        # 异步调用完成后保留 projection_template，供 setup 后续步骤使用
        projection_template = await db.get(QuotaBalanceProjection, 7801)
        # 异步调用完成后保留 cap_template，供 setup 后续步骤使用
        cap_template = await db.get(ProviderUsageCapPolicy, 4301)
        # 异步调用完成后保留 cap_line_template，供 setup 后续步骤使用
        cap_line_template = await db.get(ProviderUsageCapPolicyLine, 4311)
        # 逐轮处理 range、keys，使 setup 按声明的范围推进
        for index in range(1, keys):
            # 保存 raw 的阶段状态，供 setup 后续判断与输出复用
            raw = "benchmark-key-" + uuid4().hex
            # 通过 raw_keys.append 维护 setup 的阶段集合，使后续成员处理基于最新状态
            raw_keys.append(raw)
            # 经 _clone 取得 person，供 setup 后续步骤使用
            person = _clone(user, username=f"benchmark-worker-{index}", employee_no=f"BENCH-{index}")
            # 通过 db.add 维护 setup 的阶段集合，使后续成员处理基于最新状态
            db.add(person)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 经 _clone 取得 added_key，供 setup 后续步骤使用
            added_key = _clone(
                key, owner_user_id=person.id, key_prefix=raw[:16], key_hash=ring.digest(raw, key_id=ring.active_key_id)
            )
            # 通过 db.add 维护 setup 的阶段集合，使后续成员处理基于最新状态
            db.add(added_key)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 经 _clone 取得 quota，供 setup 后续步骤使用
            quota = _clone(
                quota_template,
                code=f"BENCH-KEY-{index}",
                name=f"Benchmark Key {index}",
                subject_key=f"access_key:{added_key.id}",
                access_key_id=added_key.id,
            )
            # 通过 db.add 维护 setup 的阶段集合，使后续成员处理基于最新状态
            db.add(quota)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 经 _clone 取得 cycle_policy，供 setup 后续步骤使用
            cycle_policy = _clone(cycle_policy_template, quota_account_id=quota.id)
            # 通过 db.add 维护 setup 的阶段集合，使后续成员处理基于最新状态
            db.add(cycle_policy)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 经 _clone 取得 added_cycle，供 setup 后续步骤使用
            added_cycle = _clone(cycle, policy_id=cycle_policy.id, quota_account_id=quota.id)
            # 通过 db.add 维护 setup 的阶段集合，使后续成员处理基于最新状态
            db.add(added_cycle)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 经 _clone 取得 transaction，供 setup 后续步骤使用
            transaction = _clone(
                transaction_template,
                transaction_no=f"BENCH-{index}",
                idempotency_key=f"benchmark-credit-{index}",
                target_quota_account_id=quota.id,
                quota_cycle_id=added_cycle.id,
            )
            # 通过 db.add 维护 setup 的阶段集合，使后续成员处理基于最新状态
            db.add(transaction)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 经 _clone 取得 ledger，供 setup 后续步骤使用
            ledger = _clone(ledger_template, transaction_id=transaction.id, quota_account_id=quota.id, entry_no=1)
            # 通过 db.add 维护 setup 的阶段集合，使后续成员处理基于最新状态
            db.add(ledger)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 通过 db.add 维护 setup 的阶段集合，使后续成员处理基于最新状态
            db.add(
                _clone(
                    projection_template,
                    quota_account_id=quota.id,
                    credited_quota_eq=Decimal(20),
                    debited_quota_eq=Decimal(0),
                    reserved_quota_eq=Decimal(0),
                    available_quota_eq=Decimal(20),
                    last_ledger_entry_id=ledger.id,
                    last_reservation_event_id=None,
                )
            )
            # 经 _clone 取得 cap，供 setup 后续步骤使用
            cap = _clone(cap_template, scope_id=added_key.id)
            # 通过 db.add 维护 setup 的阶段集合，使后续成员处理基于最新状态
            db.add(cap)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 通过 db.add 维护 setup 的阶段集合，使后续成员处理基于最新状态
            db.add(_clone(cap_line_template, policy_id=cap.id))
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
    # 经 pytest.MonkeyPatch 取得 patch，供 setup 后续步骤使用
    patch = pytest.MonkeyPatch()
    # 经 tempfile.TemporaryDirectory 取得 directory，供 setup 后续步骤使用
    directory = tempfile.TemporaryDirectory(prefix="gateway-benchmark-license-")
    # 经 cast(…).__wrapped__ 取得 issuer，供 setup 后续步骤使用
    issuer = cast(Any, issuer_fixture).__wrapped__(patch, Path(directory.name))
    # 通过 _KEEPALIVE.append 维护 setup 的阶段集合，使后续成员处理基于最新状态
    _KEEPALIVE.append((patch, directory, issuer))
    # 等待 install_component_license 完成 setup 此阶段的边界操作
    await install_component_license(sessions, issuer, patch, components=())
    # 将 raw_keys 交还调用方，作为 setup 的处理结果
    return raw_keys
