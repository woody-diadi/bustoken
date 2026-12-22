"""Read-only full-chain verification with explicit independent-checkpoint coverage."""

# 模块说明：实现 content_integrity_verification 的职责、边界和可观察行为。

# 装配 asyncio 依赖，使 content_integrity_verification 使用标准接口完成其职责
import asyncio

# 装配 Mapping 依赖，使 content_integrity_verification 使用标准接口完成其职责
from collections.abc import Mapping

# 装配 Any, cast 依赖，使 content_integrity_verification 使用标准接口完成其职责
from typing import Any, cast

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, or_, select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.background.item_logging，避免在本模块复制其规则
from app.background.item_logging import item_scope, log_item_result

# CPU hashing consumes buffered rows synchronously; periodically allow the Poller lease task to run.
from app.core import performance

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import async_session

# 复用共享边界 app.domains.integrations.content_integrity，避免在本模块复制其规则
from app.domains.integrations.content_integrity import EVENT_FIELDS, genesis, record_status

# 复用共享边界 app.domains.integrations.content_integrity_anchors，避免在本模块复制其规则
from app.domains.integrations.content_integrity_anchors import configured_store

# 复用共享边界 app.domains.integrations.content_integrity_models，避免在本模块复制其规则
from app.domains.integrations.content_integrity_models import ContentEventChainHead as Head

# 复用共享边界 app.domains.integrations.models，避免在本模块复制其规则
from app.domains.integrations.models import ContentValidationEvent as Event

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import utc_naive_now


# 业务意图：Compare event hashes, order, head and every retained independent checkpoint.
@performance.timed("integrity.verify")
async def verify_chain(db: AsyncSession, enterprise_id: int, *, max_events: int | None = None) -> dict[str, Any]:
    """Compare event hashes, order, head and every retained independent checkpoint."""
    # 调用 configured_store 获取 (store, anchor_status)，供后续业务分支继续处理。
    store, anchor_status = configured_store()
    # 准备 anchors，作为当前流程的中间状态或输出数据。
    anchors = []
    # 根据 store 选择对应业务分支。
    if store:
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 to_thread 获取 anchors，供后续业务分支继续处理。
            anchors = await asyncio.to_thread(store.read, enterprise_id)
            # 准备 anchor_status，作为当前流程的中间状态或输出数据。
            anchor_status = "available" if anchors else "missing"
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except LookupError:
            # 准备 anchor_status，作为当前流程的中间状态或输出数据。
            anchor_status = "key_unavailable"
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (ValueError, TypeError, KeyError):
            # 准备 anchor_status，作为当前流程的中间状态或输出数据。
            anchor_status = "invalid"
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except OSError:
            # 准备 anchor_status，作为当前流程的中间状态或输出数据。
            anchor_status = "unavailable"
    # 调用 scalar 获取 head，供后续业务分支继续处理。
    head = await db.scalar(select(Head).where(Head.enterprise_id == enterprise_id))
    # 调用 or_ 获取 protected，供后续业务分支继续处理。
    protected = or_(
        Event.chain_version.is_not(None),
        Event.chain_sequence.is_not(None),
        Event.event_hash.is_not(None),
        Event.event_uid.is_not(None),
        Event.chain_id.is_not(None),
        Event.previous_event_hash.is_not(None),
    )
    # 调用 int 获取 legacy，供后续业务分支继续处理。
    legacy = int(
        await db.scalar(select(func.count()).select_from(Event).where(Event.enterprise_id == enterprise_id, ~protected))
        or 0
    )
    # 准备 result，作为当前流程的中间状态或输出数据。
    result: dict[str, Any] = {
        "status": "unanchored",
        "enterprise_id": enterprise_id,
        "checked": 0,
        "legacy_unverified": legacy,
        "chain_status": "valid",
        "head_sequence": head.last_sequence if head else 0,
        "checkpoint_status": anchor_status,
        "checkpoint_through": max((item["sequence"] for item in anchors), default=0),
        "first_error": None,
        "coverage_complete": False,
        "snapshot": None,
    }
    # 根据 head 选择对应业务分支。
    if head:
        # 调用 genesis 获取 expected，供后续业务分支继续处理。
        expected = genesis(enterprise_id, head.chain_id, head.baseline_event_id)
        # 根据 expected != head.genesis_hash 选择对应业务分支。
        if expected != head.genesis_hash:
            # 准备 result['first_error']，作为当前流程的中间状态或输出数据。
            result["first_error"] = "genesis_mismatch"
        # 准备 result['snapshot']，作为当前流程的中间状态或输出数据。
        result["snapshot"] = {
            "enterprise_id": enterprise_id,
            "chain_id": head.chain_id,
            "baseline_event_id": head.baseline_event_id,
            "genesis_hash": head.genesis_hash,
            "sequence": head.last_sequence,
            "event_hash": head.last_hash,
        }
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 准备 expected，作为当前流程的中间状态或输出数据。
        expected = None
    # 准备 sequence，作为当前流程的中间状态或输出数据。
    sequence = 0
    # 准备 checkpoints，作为当前流程的中间状态或输出数据。
    checkpoints = {item["sequence"]: item for item in anchors}
    # 调用 order_by 获取 query，供后续业务分支继续处理。
    query = (
        # Read every hashed field with its SQL type processor, without ORM hydration or identity-map retention.
        select(
            *(
                getattr(Event, name)
                for name in (
                    *EVENT_FIELDS,
                    "chain_version",
                    "chain_id",
                    "chain_sequence",
                    "previous_event_hash",
                    "event_hash",
                )
            )
        )
        .where(Event.enterprise_id == enterprise_id, protected)
        .order_by(Event.chain_sequence, Event.id)
    )
    # 根据 max_events is not None 选择对应业务分支。
    if max_events is not None:
        # 调用 limit 获取 query，供后续业务分支继续处理。
        query = query.limit(max_events + 1)
    # 调用 stream_scalars 获取 stream，供后续业务分支继续处理。
    stream = (await db.stream(query.execution_options(yield_per=250))).mappings()
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 遍历 stream，逐项执行当前集合的处理逻辑。
        async for event in stream:
            # 根据 max_events is not None and sequence >= max_events 选择对应业务分支。
            if max_events is not None and sequence >= max_events:
                # 准备 result['chain_status']，作为当前流程的中间状态或输出数据。
                result["chain_status"] = "partial"
                # 根据当前条件调整循环控制流。
                break
            # 准备 sequence，作为当前流程的中间状态或输出数据。
            sequence += 1
            # 根据 head is None or event.chain_id != head.chain_id or event.chain_sequence != sequen… 选择对应业务分支。
            if (
                head is None
                or event["chain_id"] != head.chain_id
                or event["chain_sequence"] != sequence
                or event["previous_event_hash"] != expected
                or record_status(cast(Mapping[str, Any], event))["status"] != "record_valid"
            ):
                # 准备 result['first_error']，作为当前流程的中间状态或输出数据。
                result["first_error"] = result["first_error"] or f"event_mismatch:{sequence}"
            # 准备 expected，作为当前流程的中间状态或输出数据。
            expected = event["event_hash"]
            # 调用 get 获取 anchor，供后续业务分支继续处理。
            anchor = checkpoints.get(sequence)
            # 根据 anchor and (not head or any((anchor.get(key) != value for key, value in {'chain_i… 选择对应业务分支。
            if anchor and (
                not head
                or any(
                    anchor.get(key) != value
                    for key, value in {
                        "chain_id": head.chain_id,
                        "baseline_event_id": head.baseline_event_id,
                        "genesis_hash": head.genesis_hash,
                        "event_hash": expected,
                    }.items()
                )
            ):
                # 准备 result['first_error']，作为当前流程的中间状态或输出数据。
                result["first_error"] = result["first_error"] or f"checkpoint_mismatch:{sequence}"
            # Yield without committing, skipping history or publishing a partially verified checkpoint.
            if sequence % 32 == 0:
                # 调用 performance.count 完成 verify_chain 此阶段的边界操作
                performance.count("integrity.events", 32)
                # 等待 asyncio.sleep 完成 verify_chain 此阶段的边界操作
                await asyncio.sleep(0)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 close 完成当前阶段的外部交互或状态处理。
        await stream.close()
    # 调用 performance.count 完成 verify_chain 此阶段的边界操作
    performance.count("integrity.events", sequence % 32)
    # 准备 result['checked']，作为当前流程的中间状态或输出数据。
    result["checked"] = sequence
    # 根据 result['chain_status'] != 'partial' 选择对应业务分支。
    if result["chain_status"] != "partial":
        # 根据 head and (sequence != head.last_sequence or expected != head.last_hash) 选择对应业务分支。
        if head and (sequence != head.last_sequence or expected != head.last_hash):
            # 准备 result['first_error']，作为当前流程的中间状态或输出数据。
            result["first_error"] = result["first_error"] or "head_mismatch"
        # 根据 any((item['sequence'] > sequence for item in anchors)) 选择对应业务分支。
        if any(item["sequence"] > sequence for item in anchors):
            # 准备 result['first_error']，作为当前流程的中间状态或输出数据。
            result["first_error"] = result["first_error"] or "checkpoint_tail_missing"
        # 根据 anchor_status in {'available', 'missing'} and head and head.checkpoint_sequence a… 选择对应业务分支。
        if (
            anchor_status in {"available", "missing"}
            and head
            and head.checkpoint_sequence
            and result["checkpoint_through"] < head.checkpoint_sequence
        ):
            # 准备 result['first_error']，作为当前流程的中间状态或输出数据。
            result["first_error"] = result["first_error"] or "checkpoint_missing"
    # 根据 anchor_status == 'invalid' 选择对应业务分支。
    if anchor_status == "invalid":
        # 准备 result['first_error']，作为当前流程的中间状态或输出数据。
        result["first_error"] = result["first_error"] or "checkpoint_invalid"
    # 根据 result['first_error'] 选择对应业务分支。
    if result["first_error"]:
        # 调用 update 完成当前阶段的外部交互或状态处理。
        result.update(status="failed", chain_status="invalid")
    # 根据 result['chain_status'] == 'partial' 选择对应业务分支。
    elif result["chain_status"] == "partial":
        # 准备 result['status']，作为当前流程的中间状态或输出数据。
        result["status"] = "partial"
    # 根据 anchor_status in {'unavailable', 'key_unavailable', 'misconfigured'} 选择对应业务分支。
    elif anchor_status in {"unavailable", "key_unavailable", "misconfigured"}:
        # 准备 result['status']，作为当前流程的中间状态或输出数据。
        result["status"] = "incomplete"
    # 根据 head is None 选择对应业务分支。
    elif head is None:
        # 准备 result['status']，作为当前流程的中间状态或输出数据。
        result["status"] = "legacy_unverified" if legacy else "empty"
    # 根据 result['checkpoint_through'] == sequence and sequence > 0 选择对应业务分支。
    elif result["checkpoint_through"] == sequence and sequence > 0:
        # 准备 result['status']，作为当前流程的中间状态或输出数据。
        result["status"] = "verified_with_legacy" if legacy else "verified"
        # 准备 result['coverage_complete']，作为当前流程的中间状态或输出数据。
        result["coverage_complete"] = legacy == 0
    # 根据 0 < result['checkpoint_through'] < sequence 选择对应业务分支。
    elif 0 < result["checkpoint_through"] < sequence:
        # 准备 result['status']，作为当前流程的中间状态或输出数据。
        result["status"] = "partially_anchored"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result


# 业务意图：Verify before signing new boundaries; never repair mismatched records or hashes.
async def run_content_integrity_pass() -> dict[str, Any]:
    """Verify before signing new boundaries; never repair mismatched records or hashes."""
    # 调用 configured_store 获取 (store, status)，供后续业务分支继续处理。
    store, status = configured_store()
    # 根据 store is None 选择对应业务分支。
    if store is None:
        # 根据 status == 'misconfigured' 选择对应业务分支。
        if status == "misconfigured":
            # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
            log_item_result(
                "failed",
                entity="content_checkpoint_store",
                identifiers={"scope": "system"},
                reason_code="checkpoint_configuration_invalid",
            )
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("content integrity checkpoint configuration invalid")
        # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
        log_item_result(
            "skipped",
            entity="content_checkpoint_store",
            identifiers={"scope": "system"},
            reason_code=status,
            routine=True,
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"checkpoint_status": status, "verified": 0, "failed": 0}
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as db:
        # 调用 set 获取 enterprise_ids，供后续业务分支继续处理。
        enterprise_ids = set((await db.scalars(select(Head.enterprise_id))).all())
    # 根据 store.directory.is_dir() 选择对应业务分支。
    if store.directory.is_dir():
        # 调用 update 完成当前阶段的外部交互或状态处理。
        enterprise_ids.update(
            int(path.name) for path in store.directory.iterdir() if path.is_dir() and path.name.isdecimal()
        )
    # 准备 verified, failed，作为当前流程的中间状态或输出数据。
    verified = failed = 0
    # 遍历 sorted(enterprise_ids)，逐项执行当前集合的处理逻辑。
    for enterprise_id in sorted(enterprise_ids):
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with item_scope("content_integrity", {"enterprise_id": enterprise_id}):
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            async with async_session() as db:
                # 调用 verify_chain 获取 result，供后续业务分支继续处理。
                result = await verify_chain(db, enterprise_id)
            # 根据 result['chain_status'] != 'valid' or result['status'] in {'failed', 'incomplete'} 选择对应业务分支。
            if result["chain_status"] != "valid" or result["status"] in {"failed", "incomplete"}:
                # 准备 failed，作为当前流程的中间状态或输出数据。
                failed += 1
                # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
                log_item_result(
                    "failed",
                    entity="content_integrity",
                    identifiers={"enterprise_id": enterprise_id},
                    reason_code=result["first_error"] or result["checkpoint_status"],
                )
                # 根据当前条件调整循环控制流。
                continue
            # 准备 snapshot，作为当前流程的中间状态或输出数据。
            snapshot = result["snapshot"]
            # 根据 snapshot is None or snapshot['sequence'] == 0 选择对应业务分支。
            if snapshot is None or snapshot["sequence"] == 0:
                # 根据当前条件调整循环控制流。
                continue
            # 调用 to_thread 完成当前阶段的外部交互或状态处理。
            await asyncio.to_thread(store.write, snapshot)
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            async with async_session() as db:
                # 调用 execute 完成当前阶段的外部交互或状态处理。
                await db.execute(
                    update(Head)
                    .where(
                        Head.enterprise_id == enterprise_id,
                        Head.chain_id == snapshot["chain_id"],
                        or_(Head.checkpoint_sequence.is_(None), Head.checkpoint_sequence < snapshot["sequence"]),
                    )
                    .values(checkpoint_sequence=snapshot["sequence"], checkpoint_at=utc_naive_now())
                )
                # 调用 commit 完成当前阶段的外部交互或状态处理。
                await db.commit()
            # 准备 verified，作为当前流程的中间状态或输出数据。
            verified += 1
    # 根据 failed 选择对应业务分支。
    if failed:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError(f"content integrity verification failed for {failed} enterprise scopes")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {"checkpoint_status": status, "verified": verified, "failed": failed}
