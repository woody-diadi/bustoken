"""BUG-13: actual transactions, protected evidence and independently signed checkpoints."""

# 模块说明：实现 test_content_integrity 的职责、边界和可观察行为。

# 装配 datetime 依赖，使 test_content_integrity 使用标准接口完成其职责
from datetime import datetime

# 装配 json 依赖，使 test_content_integrity 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_content_integrity 使用标准接口完成其职责
from types import SimpleNamespace

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import SecretStr

# 装配 pytest 依赖，使 test_content_integrity 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import delete, select, text, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_integrity as integrity

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_integrity_api as api

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_integrity_verification as verification

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety as safety

# 复用真实实现 app.domains.integrations.content_integrity_anchors，避免在本模块复制其规则
from app.domains.integrations.content_integrity_anchors import configured_store

# 复用真实实现 app.domains.integrations.content_integrity_models，避免在本模块复制其规则
from app.domains.integrations.content_integrity_models import ContentEventChainHead as Head

# 复用真实实现 app.domains.integrations.models，避免在本模块复制其规则
from app.domains.integrations.models import ContentValidationEvent as Event

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import private_event


# 业务意图：Use real independent sessions and a separately provisioned synthetic anchor directory.
@pytest.fixture
async def chain_db(monkeypatch, tmp_path):
    """Use real independent sessions and a separately provisioned synthetic anchor directory."""
    # 调用 create_async_engine 获取 engine，供后续业务分支继续处理。
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'chain.sqlite'}")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with engine.begin() as db:
        # 调用 run_sync 完成当前阶段的外部交互或状态处理。
        await db.run_sync(Event.__table__.create)
        # 调用 run_sync 完成当前阶段的外部交互或状态处理。
        await db.run_sync(Head.__table__.create)
    # 调用 async_sessionmaker 获取 factory，供后续业务分支继续处理。
    factory = async_sessionmaker(engine, expire_on_commit=False)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(verification, "async_session", factory)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety.settings, "CONTENT_INTEGRITY_ANCHOR_DIRECTORY", "")
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety.settings, "CONTENT_INTEGRITY_ANCHOR_KEYS", SecretStr(""))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety.settings, "CONTENT_INTEGRITY_ACTIVE_KEY_ID", "v1")
    # 执行当前表达式，保持其副作用和初始化时序。
    yield factory
    # 调用 dispose 完成当前阶段的外部交互或状态处理。
    await engine.dispose()


# 业务意图：Provision test-only independent storage and a key never stored in the database.
def anchors(monkeypatch, tmp_path):
    """Provision test-only independent storage and a key never stored in the database."""
    # 准备 directory，作为当前流程的中间状态或输出数据。
    directory = tmp_path / "independent"
    # 调用 mkdir 完成当前阶段的外部交互或状态处理。
    directory.mkdir(exist_ok=True)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety.settings, "CONTENT_INTEGRITY_ANCHOR_DIRECTORY", str(directory))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        safety.settings, "CONTENT_INTEGRITY_ANCHOR_KEYS", SecretStr(json.dumps({"v1": "test-only-key-" * 4}))
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return directory


# 业务意图：Seal an event with realistic private evidence and read it back from persisted storage.
async def append(factory, identifier=1, enterprise=7):
    """Seal an event with realistic private evidence and read it back from persisted storage."""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with factory() as db:
        # 调用 private_event 获取 event，供后续业务分支继续处理。
        event = private_event(identifier, enterprise, "input", "block")
        # 调用 append_event 完成当前阶段的外部交互或状态处理。
        await integrity.append_event(db, event)
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with factory() as db:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await db.get(Event, identifier)


# 业务意图：Verify a fresh snapshot, as the production endpoint does.
async def verify(factory, **kwargs):
    """Verify a fresh snapshot, as the production endpoint does."""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with factory() as db:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await verification.verify_chain(db, 7, **kwargs)


# 业务意图：The real role gate prevents employee access; owners cannot select another tenant.
@pytest.mark.parametrize("role", ["admin", "owner", "employee"])
async def test_verification_api_tenant_permissions_and_private_evidence(chain_db, monkeypatch, role):
    """The real role gate prevents employee access; owners cannot select another tenant."""
    # 调用 append 完成当前阶段的外部交互或状态处理。
    await append(chain_db)
    # 调用 append 完成当前阶段的外部交互或状态处理。
    await append(chain_db, 2, enterprise=8)
    # 调用 FastAPI 获取 application，供后续业务分支继续处理。
    application = FastAPI()
    # 调用 include_router 完成当前阶段的外部交互或状态处理。
    application.include_router(api.router, prefix="/api/v1/content-safety")
    # 准备 application.dependency_overrides[get_current_user]，作为当前流程的中间状态或输出数据。
    application.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        enterprise_id=7, is_admin=lambda: role == "admin", is_enterprise_owner=lambda: role == "owner"
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "async_session", chain_db)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
        # 调用 get 获取 response，供后续业务分支继续处理。
        response = await client.get("/api/v1/content-safety/integrity", params={"enterprise_id": 8})
    # 根据 role == 'employee' 选择对应业务分支。
    if role == "employee":
        # 保证内部不变量成立，避免无效状态继续传播。
        assert response.status_code == 403
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert response.status_code == 200
        # 准备 result，作为当前流程的中间状态或输出数据。
        result = response.json()["data"]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert result["enterprise_id"] == (8 if role == "admin" else 7)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert result["status"] == "unanchored" and result["checkpoint_status"] == "not_configured"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert not result["coverage_complete"] and result["checked"] == 1
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "snapshot" not in result
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "AUDIT_PRIVATE" not in response.text
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "signature" not in response.text and "event_hash" not in response.text


# 业务意图：Modifying a decision, identity, timestamp or persisted evidence cannot pass verification.
@pytest.mark.parametrize(
    "field,value",
    [
        ("id", 99),
        ("event_uid", "b" * 32),
        ("user_id", 99),
        ("access_key_id", 99),
        ("request_id", "req-forged"),
        ("protocol_type", "anthropic_messages"),
        ("request_model", "forged-model"),
        ("stage", "output"),
        ("tier", "forged"),
        ("event_type", "forged"),
        ("rule_id", 99),
        ("provider", "forged"),
        ("decision", "allowed"),
        ("action", "allow"),
        ("severity", "low"),
        ("content_hash", "f" * 64),
        ("masked_excerpt", "forged excerpt"),
        ("matched_paths", []),
        ("llm_sensitive", False),
        ("llm_response_json", {"forged": 1}),
        ("provider_response_json", {"forged": 2}),
        ("latency_ms", 999),
        ("error_code", "forged"),
        ("error_message", "forged"),
        ("metadata_json", {"policy_version": 999}),
        ("created_at", datetime(2000, 1, 1)),
        ("chain_version", 99),
        ("chain_id", "c" * 32),
        ("chain_sequence", 5),
        ("previous_event_hash", "d" * 64),
        ("event_hash", "e" * 64),
    ],
)
async def test_every_immutable_field_detects_tampering(chain_db, field, value):
    """Modifying a decision, identity, timestamp or persisted evidence cannot pass verification."""
    # 调用 append 完成当前阶段的外部交互或状态处理。
    await append(chain_db)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await verify(chain_db))["chain_status"] == "valid"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with chain_db() as db:
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        await db.execute(update(Event).where(Event.id == 1).values(**{field: value}))
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
    # 调用 verify 获取 result，供后续业务分支继续处理。
    result = await verify(chain_db)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["status"] == "failed" and result["first_error"]


# 业务意图：Actual event writer seals after DB ID allocation; rollback leaves neither an event nor head progress.
async def test_real_content_writer_atomic_rollback_and_duplicate_append(chain_db, monkeypatch):
    """Actual event writer seals after DB ID allocation; rollback leaves neither an event nor head progress."""
    # 调用 ContentSafetyEvaluation 获取 result，供后续业务分支继续处理。
    result = safety.ContentSafetyEvaluation(
        {}, "block", "high", ["regex:1"], "a" * 64, 2, llm_response_json={"value": "PRIVATE", "decimal": 1.0}
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with chain_db() as db:
        # Exercise the authoritative consumer append transaction; production enqueue
        # and source acknowledgement are covered in test_audit_durable_handoff.
        async def append_in_transaction(event):
            # 等待 integrity.append_event 完成 append_in_transaction 此阶段的边界操作
            await integrity.append_event(db, event)
            # 将 此分支约定的值 交还调用方，作为 append_in_transaction 的处理结果
            return True

        # 为 real_content_writer_atomic_rollback_and_duplicate_append 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(integrity, "enqueue_event", append_in_transaction)
        await safety._write_content_event(
            result=result,
            enterprise_id=7,
            user_id=9,
            access_key_id=11,
            request_id="request",
            protocol="openai_chat",
            model="model",
            stage="input",
        )
        # 调用 one 获取 event，供后续业务分支继续处理。
        event = (await db.scalars(select(Event))).one()
        # 保证内部不变量成立，避免无效状态继续传播。
        assert integrity.record_status(event)["status"] == "record_valid"
        # 调用 append_event 完成当前阶段的外部交互或状态处理。
        await integrity.append_event(db, event)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert (await db.get(Head, 7)).last_sequence == 1
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with chain_db() as db:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert (await db.scalars(select(Event))).all() == []
        # 保证内部不变量成立，避免无效状态继续传播。
        assert (await db.scalars(select(Head))).all() == []
    # 调用 append 获取 event，供后续业务分支继续处理。
    event = await append(chain_db)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.chain_sequence == 1 and integrity.record_status(event)["status"] == "record_valid"


# 业务意图：Even recomputed database hashes cannot replace an already signed independent boundary.
@pytest.mark.parametrize("change", ["middle", "tail", "rewrite", "erase_database", "move_enterprise"])
async def test_independent_checkpoint_detects_deleted_or_rebuilt_database(monkeypatch, chain_db, tmp_path, change):
    """Even recomputed database hashes cannot replace an already signed independent boundary."""
    # 调用 anchors 完成当前阶段的外部交互或状态处理。
    anchors(monkeypatch, tmp_path)
    # 遍历 (1, 2, 3)，逐项执行当前集合的处理逻辑。
    for number in (1, 2, 3):
        # 调用 append 完成当前阶段的外部交互或状态处理。
        await append(chain_db, number)
    # 调用 run_content_integrity_pass 完成当前阶段的外部交互或状态处理。
    await verification.run_content_integrity_pass()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await verify(chain_db))["status"] == "verified"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with chain_db() as db:
        # 调用 get 获取 head，供后续业务分支继续处理。
        head = await db.get(Head, 7)
        # 根据 change in {'middle', 'tail'} 选择对应业务分支。
        if change in {"middle", "tail"}:
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            await db.execute(delete(Event).where(Event.id == (2 if change == "middle" else 3)))
            # 根据 change == 'tail' 选择对应业务分支。
            if change == "tail":
                # 调用 get 获取 last，供后续业务分支继续处理。
                last = await db.get(Event, 2)
                # 准备 (head.last_sequence, head.last_hash)，作为当前流程的中间状态或输出数据。
                head.last_sequence, head.last_hash = 2, last.event_hash
                # 准备 head.checkpoint_sequence，作为当前流程的中间状态或输出数据。
                head.checkpoint_sequence = None  # A database writer can erase checkpoint metadata too.
        # 根据 change == 'rewrite' 选择对应业务分支。
        elif change == "rewrite":
            # 调用 all 获取 events，供后续业务分支继续处理。
            events = (await db.scalars(select(Event).order_by(Event.chain_sequence))).all()
            # 准备 previous，作为当前流程的中间状态或输出数据。
            previous = head.genesis_hash
            # 遍历 events，逐项执行当前集合的处理逻辑。
            for event in events:
                # 准备 event.action，作为当前流程的中间状态或输出数据。
                event.action = "allow"
                # 准备 event.previous_event_hash，作为当前流程的中间状态或输出数据。
                event.previous_event_hash = previous
                # 调用 event_digest 获取 event.event_hash，供后续业务分支继续处理。
                event.event_hash = integrity.event_digest(event)
                # 准备 previous，作为当前流程的中间状态或输出数据。
                previous = event.event_hash
            # 准备 head.last_hash，作为当前流程的中间状态或输出数据。
            head.last_hash = previous
        # 根据 change == 'move_enterprise' 选择对应业务分支。
        elif change == "move_enterprise":
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            await db.execute(update(Event).where(Event.id == 2).values(enterprise_id=8))
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            await db.execute(delete(Event))
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            await db.execute(delete(Head))
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
    # 调用 verify 获取 before，供后续业务分支继续处理。
    before = await verify(chain_db)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert before["status"] == "failed"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(RuntimeError, match="verification failed"):
        # 调用 run_content_integrity_pass 完成当前阶段的外部交互或状态处理。
        await verification.run_content_integrity_pass()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await verify(chain_db))["first_error"] == before["first_error"]


# 业务意图：Old events remain unverified; a valid hash alone never implies complete checkpoint coverage.
async def test_legacy_boundary_partial_range_and_checkpoint_coverage(monkeypatch, chain_db, tmp_path):
    """Old events remain unverified; a valid hash alone never implies complete checkpoint coverage."""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with chain_db() as db:
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(private_event(1, 7, "input", "block"))
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await verify(chain_db))["status"] == "legacy_unverified"
    # 调用 append 获取 event，供后续业务分支继续处理。
    event = await append(chain_db, 2)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.chain_sequence == 1
    # 调用 verify 获取 result，供后续业务分支继续处理。
    result = await verify(chain_db)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["legacy_unverified"] == 1 and result["status"] == "unanchored"
    # 调用 anchors 获取 directory，供后续业务分支继续处理。
    directory = anchors(monkeypatch, tmp_path)
    # 调用 run_content_integrity_pass 完成当前阶段的外部交互或状态处理。
    await verification.run_content_integrity_pass()
    # 调用 append 完成当前阶段的外部交互或状态处理。
    await append(chain_db, 3)
    # 调用 verify 获取 result，供后续业务分支继续处理。
    result = await verify(chain_db)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["status"] == "partially_anchored" and result["checkpoint_through"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await verify(chain_db, max_events=1))["status"] == "partial"
    # 调用 run_content_integrity_pass 完成当前阶段的外部交互或状态处理。
    await verification.run_content_integrity_pass()
    # 调用 configured_store 获取 (store, _)，供后续业务分支继续处理。
    store, _ = configured_store()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(store.read(7)) == 2
    # 准备 before，作为当前流程的中间状态或输出数据。
    before = {path.name: path.read_bytes() for path in (directory / "7").glob("*.json")}
    # 调用 run_content_integrity_pass 完成当前阶段的外部交互或状态处理。
    await verification.run_content_integrity_pass()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert before == {path.name: path.read_bytes() for path in (directory / "7").glob("*.json")}
    # 调用 verify 获取 result，供后续业务分支继续处理。
    result = await verify(chain_db)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["status"] == "verified_with_legacy" and result["legacy_unverified"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not result["coverage_complete"]


# 业务意图：Missing, unreadable, unverifiable and corrupted anchors have distinct outcomes.
@pytest.mark.parametrize(
    "failure,expected",
    [("missing", "failed"), ("unavailable", "incomplete"), ("key", "incomplete"), ("corrupt", "failed")],
)
async def test_unavailable_or_invalid_checkpoints_never_pass(monkeypatch, chain_db, tmp_path, failure, expected):
    """Missing, unreadable, unverifiable and corrupted anchors have distinct outcomes."""
    # 调用 anchors 获取 directory，供后续业务分支继续处理。
    directory = anchors(monkeypatch, tmp_path)
    # 调用 append 完成当前阶段的外部交互或状态处理。
    await append(chain_db)
    # 调用 run_content_integrity_pass 完成当前阶段的外部交互或状态处理。
    await verification.run_content_integrity_pass()
    # 调用 glob 获取 (path,)，供后续业务分支继续处理。
    (path,) = (directory / "7").glob("*.json")
    # 根据 failure == 'missing' 选择对应业务分支。
    if failure == "missing":
        # 调用 unlink 完成当前阶段的外部交互或状态处理。
        path.unlink()
    # 根据 failure == 'unavailable' 选择对应业务分支。
    elif failure == "unavailable":
        # 调用 setattr 完成当前阶段的外部交互或状态处理。
        monkeypatch.setattr(safety.settings, "CONTENT_INTEGRITY_ANCHOR_DIRECTORY", str(tmp_path / "not-mounted"))
    # 根据 failure == 'key' 选择对应业务分支。
    elif failure == "key":
        # 调用 setattr 完成当前阶段的外部交互或状态处理。
        monkeypatch.setattr(
            safety.settings, "CONTENT_INTEGRITY_ANCHOR_KEYS", SecretStr(json.dumps({"v2": "test-v2-" * 8}))
        )
        # 调用 setattr 完成当前阶段的外部交互或状态处理。
        monkeypatch.setattr(safety.settings, "CONTENT_INTEGRITY_ACTIVE_KEY_ID", "v2")
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 write_text 完成当前阶段的外部交互或状态处理。
        path.write_text("{}", encoding="utf-8")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await verify(chain_db))["status"] == expected


# 业务意图：Deleting enterprise/user/key identities no longer cascades or nulls protected history.
async def test_business_identity_deletion_preserves_audit_snapshots(chain_db):
    """Deleting enterprise/user/key identities no longer cascades or nulls protected history."""
    # 调用 append 完成当前阶段的外部交互或状态处理。
    await append(chain_db)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with chain_db() as db:
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        await db.execute(text("PRAGMA foreign_keys=ON"))
        # 遍历 ('enterprises', 'users', 'access_keys')，逐项执行当前集合的处理逻辑。
        for table in ("enterprises", "users", "access_keys"):
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            await db.execute(text(f"CREATE TABLE {table} (id INTEGER PRIMARY KEY)"))
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            await db.execute(text(f"INSERT INTO {table} VALUES (7)"))
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            await db.execute(text(f"DELETE FROM {table}"))
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
        # 调用 get 获取 event，供后续业务分支继续处理。
        event = await db.get(Event, 1)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert (event.enterprise_id, event.user_id, event.access_key_id) == (7, 9, 11)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await verify(chain_db))["chain_status"] == "valid"
