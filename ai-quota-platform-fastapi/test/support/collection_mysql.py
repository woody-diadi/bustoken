"""Real MySQL fixtures for collection acceptance, never the configured business schema."""

# 装配 contextmanager 依赖，使 collection_mysql 使用标准接口完成其职责
from contextlib import contextmanager

# 装配 SimpleNamespace 依赖，使 collection_mysql 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 uuid 依赖，使 collection_mysql 使用标准接口完成其职责
import uuid

# 装配 pymysql 依赖，使 collection_mysql 使用标准接口完成其职责
import pymysql

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import create_engine

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import URL

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Session

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import ModelCollection, ModelCollectionSource

# 复用真实实现 app.domains.supply.model_identity，避免在本模块复制其规则
from app.domains.supply.model_identity import binding_endpoint_identity

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountPool, AccountPoolMembership, Provider, ProviderAccount

# 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel, ProviderModel

# 复用真实实现 tools.render_schema，避免在本模块复制其规则
from tools.render_schema import target_metadata


@contextmanager
def collection_database():
    """Create only a cryptographically random absent database; drop only that database."""
    # 为 collection_database 准备 schema 场景数据
    schema = "tokenplatform_sql_review_" + uuid.uuid4().hex[:12]
    # 为 collection_database 准备 connection 场景数据
    connection = pymysql.connect(
        host=settings.MYSQL_HOST,
        port=settings.MYSQL_PORT,
        user=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        autocommit=True,
    )
    # 为 collection_database 准备 owned 场景数据
    owned = False
    # 为 collection_database 准备 engine 场景数据
    engine = None
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 connection.cursor() 内，退出时交还上下文管理器收尾
        with connection.cursor() as cursor:
            # 调用 cursor.execute 完成 collection_database 此阶段的边界操作
            cursor.execute("SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name=%s", (schema,))
            # 用 cursor.fetchone 守住此处前置约束，不满足合法路径时立即拒绝继续
            if cursor.fetchone()[0]:
                # 终止 collection_database 此条失败路径，将异常交给调用方决定后续处理
                raise RuntimeError("random collection schema already exists")
            # 调用 cursor.execute 完成 collection_database 此阶段的边界操作
            cursor.execute(f"CREATE DATABASE `{schema}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci")
            # 为 collection_database 准备 owned 场景数据
            owned = True
        # 为 collection_database 准备 url 场景数据
        url = URL.create(
            "mysql+pymysql",
            username=settings.MYSQL_USER,
            password=settings.MYSQL_PASSWORD,
            host=settings.MYSQL_HOST,
            port=settings.MYSQL_PORT,
            database=schema,
            query={"charset": "utf8mb4"},
        )
        # 为 collection_database 准备 engine 场景数据
        engine = create_engine(url)
        # 调用 target_metadata(…).create_all 完成 collection_database 此阶段的边界操作
        target_metadata().create_all(engine)
        # 向调用方逐项交付 engine
        yield engine
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 依据 engine 区分处理路径，保证 collection_database 只执行适用分支
        if engine is not None:
            # 完成 engine.dispose 的资源收尾，避免 collection_database 结束后继续占用该资源
            engine.dispose()
        # 依据 owned 区分处理路径，保证 collection_database 只执行适用分支
        if owned:
            # 把资源使用限定在 connection.cursor() 内，退出时交还上下文管理器收尾
            with connection.cursor() as cursor:
                # 调用 cursor.execute 完成 collection_database 此阶段的边界操作
                cursor.execute(f"DROP DATABASE `{schema}`")
        # 完成 connection.close 的资源收尾，避免 collection_database 结束后继续占用该资源
        connection.close()


def collection_fixture(engine, *, count=2, pools=2):
    """A supports astra+sol; other accounts support only sol, all in each explicit pool."""
    # 为 collection_fixture 准备 metadata 场景数据
    metadata = target_metadata()
    # 将数据库操作限定在 Session(engine, expire_on_commit=False) 的生命周期内，由上下文完成退出处理
    with Session(engine, expire_on_commit=False) as db:
        # 调用 db.execute 完成 collection_fixture 此阶段的边界操作
        db.execute(
            metadata.tables["enterprises"].insert(),
            [
                {"id": 7101, "code": "collection-x", "name": "Collection X"},
                {"id": 7102, "code": "collection-y", "name": "Collection Y"},
            ],
        )
        # 为 collection_fixture 准备 provider 场景数据
        provider = Provider(
            enterprise_id=7101,
            scope="enterprise",
            scope_key="enterprise:7101",
            code="mock",
            name="Controlled mock",
            api_base_url="http://127.0.0.1:18081/v1",
            provider_type="openai",
        )
        # 通过 db.add 维护 collection_fixture 的阶段集合，使后续成员处理基于最新状态
        db.add(provider)
        # 调用 db.execute 完成 collection_fixture 此阶段的边界操作
        db.execute(
            metadata.tables["users"].insert(),
            [
                {
                    "id": 7101,
                    "enterprise_id": 7101,
                    "username": "collection-owner-x",
                    "password_hash": "disabled-test-only",
                    "role": "enterprise_owner",
                },
                {
                    "id": 7102,
                    "enterprise_id": 7102,
                    "username": "collection-owner-y",
                    "password_hash": "disabled-test-only",
                    "role": "enterprise_owner",
                },
            ],
        )
        # 调用 db.execute 完成 collection_fixture 此阶段的边界操作
        db.execute(metadata.tables["quota_eq_valuation_policies"].insert(), {"id": 1, "quota_eq_currency": "CNY"})
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        db.flush()
        # 按此处筛选与映射规则准备 accounts，限定后续处理的数据范围
        accounts = [
            ProviderAccount(
                enterprise_id=7101,
                scope="enterprise",
                scope_key="enterprise:7101",
                provider_id=provider.id,
                provider_scope_key=provider.scope_key,
                account_label=f"account-{i}",
                availability_mode="unlimited",
                auth_scheme="none",
                unknown_usage_policy_version="unknown-v1",
                manual_status="enabled",
                max_concurrency=1,
            )
            for i in range(count)
        ]
        # 按此处筛选与映射规则准备 groups，限定后续处理的数据范围
        groups = [
            AccountPool(
                enterprise_id=7101,
                scope="enterprise",
                scope_key="enterprise:7101",
                provider_id=provider.id,
                provider_scope_key=provider.scope_key,
                code=f"pool-{i}",
                name=f"Pool {i}",
                routing_policy="priority",
            )
            for i in range(pools)
        ]
        # 按此处筛选与映射规则准备 models，限定后续处理的数据范围
        models = [ProviderModel(provider_id=provider.id, model_name=name) for name in ("astra", "sol")]
        # 按此处筛选与映射规则准备 collections，限定后续处理的数据范围
        collections = [
            ModelCollection(enterprise_id=7101, code=name, display_name=name, status="active")
            for name in ("astra", "sol")
        ]
        # 调用 db.add_all 完成 collection_fixture 此阶段的边界操作
        db.add_all([*accounts, *groups, *models, *collections])
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        db.flush()
        # 为 collection_fixture 准备 bindings 场景数据
        bindings = []
        # 为 collection_fixture 准备 sources 场景数据
        sources = []
        # 逐轮处理 enumerate、accounts，使 collection_fixture 按声明的范围推进
        for i, account in enumerate(accounts):
            # 逐轮处理 groups，使 collection_fixture 按声明的范围推进
            for pool in groups:
                # 通过 db.add 维护 collection_fixture 的阶段集合，使后续成员处理基于最新状态
                db.add(
                    AccountPoolMembership(
                        enterprise_id=7101,
                        scope="enterprise",
                        scope_key="enterprise:7101",
                        provider_id=provider.id,
                        pool_id=pool.id,
                        account_id=account.id,
                        enabled=True,
                    )
                )
            # 逐轮处理 zip、models、collections，使 collection_fixture 按声明的范围推进
            for model, collection in zip(models, collections, strict=True):
                # 依据 i、model.model_name 区分处理路径，保证 collection_fixture 只执行适用分支
                if i and model.model_name == "astra":
                    # 跳过本轮剩余步骤，继续处理下一个循环成员
                    continue
                # 为 collection_fixture 准备 binding 场景数据
                binding = ProviderAccountModel(
                    enterprise_id=7101,
                    provider_id=provider.id,
                    provider_account_id=account.id,
                    provider_model_id=model.id,
                    remote_model_id=model.model_name,
                    endpoint_identity=binding_endpoint_identity(account, provider),
                    is_active=True,
                    discovery_status="available",
                    discovery_evidence={"kind": "controlled_mock"},
                )
                # 通过 db.add 维护 collection_fixture 的阶段集合，使后续成员处理基于最新状态
                db.add(binding)
                # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
                db.flush()
                # 通过 bindings.append 维护 collection_fixture 的阶段集合，使后续成员处理基于最新状态
                bindings.append(binding)
                # 为 collection_fixture 准备 source 场景数据
                source = ModelCollectionSource(
                    enterprise_id=7101,
                    collection_id=collection.id,
                    account_model_binding_id=binding.id,
                    endpoint_identity=binding.endpoint_identity,
                    status="active",
                )
                # 通过 db.add 维护 collection_fixture 的阶段集合，使后续成员处理基于最新状态
                db.add(source)
                # 通过 sources.append 维护 collection_fixture 的阶段集合，使后续成员处理基于最新状态
                sources.append(source)
        # 提交事务，使本次数据库变更生效
        db.commit()
        # 将 SimpleNamespace、provider、accounts、groups、models 交还调用方，作为 collection_fixture 的处理结果
        return SimpleNamespace(
            provider=provider,
            accounts=accounts,
            pools=groups,
            models=models,
            collections=collections,
            bindings=bindings,
            sources=sources,
        )


# 定义函数 policy_for，接收 fixture, collection, pools
def policy_for(fixture, collection=0, pools=None):
    # 为 policy_for 准备 selected 场景数据
    selected = fixture.pools if pools is None else pools
    # 将 SimpleNamespace、fixture.collections[索引].id、fixture.co… 交还调用方，作为 policy_for 的处理结果
    return SimpleNamespace(
        enterprise_id=7101,
        collection_id=fixture.collections[collection].id,
        enabled=True,
        targets=[
            {"id": i + 1, "provider_id": fixture.provider.id, "pool_id": pool.id, "priority": 100, "weight": 1}
            for i, pool in enumerate(selected)
        ],
    )


# 定义函数 async_database，接收 engine
def async_database(engine):
    # 为 async_database 准备 async_engine 场景数据
    async_engine = create_async_engine(engine.url.set(drivername="mysql+aiomysql"))
    # 将 async_engine、async_sessionmaker 交还调用方，作为 async_database 的处理结果
    return async_engine, async_sessionmaker(async_engine, expire_on_commit=False)
