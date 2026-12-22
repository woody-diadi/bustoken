"""Preview-bound atomic imports with durable replay and provenance receipts."""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 UTC, datetime 依赖，使 models_dev_import 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 hashlib 依赖，使 models_dev_import 使用标准接口完成其职责
import hashlib

# 装配 hmac 依赖，使 models_dev_import 使用标准接口完成其职责
import hmac

# 装配 Literal 依赖，使 models_dev_import 使用标准接口完成其职责
from typing import Literal

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel, ConfigDict, Field

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import canonical_digest

# 复用共享边界 app.domains.accounting.model_prices，避免在本模块复制其规则
from app.domains.accounting.model_prices import (
    ModelPriceInput,
    ModelPriceService,
    PriceDocument,
    PriceImport,
    PriceImportTarget,
    price_key,
    price_payload,
)

# 复用共享边界 app.domains.accounting.models_dev，避免在本模块复制其规则
from app.domains.accounting.models_dev import cache, provider_rows

# 复用共享边界 app.domains.accounting.models_dev_models，避免在本模块复制其规则
from app.domains.accounting.models_dev_models import ModelsDevImportReceipt

# 复用共享边界 app.domains.accounting.pricing_lock，避免在本模块复制其规则
from app.domains.accounting.pricing_lock import lock_pricing_configuration

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError


# 定义 ModelsDevSelection，集中描述该类型的数据与行为
class ModelsDevSelection(BaseModel):
    # 经 ConfigDict 取得 model_config，供 models_dev_import 后续步骤使用
    model_config = ConfigDict(extra="forbid")
    # 经 Field 取得 model_id，供 models_dev_import 后续步骤使用
    model_id: str = Field(min_length=1, max_length=512)
    # 保存 service_tier 的阶段状态，供 models_dev_import 后续判断与输出复用
    service_tier: Literal["default", "priority"] = "default"
    # 经 Field 取得 target_model，供 models_dev_import 后续步骤使用
    target_model: str = Field(default="", max_length=128)
    # 经 Field 取得 dimensions，供 models_dev_import 后续步骤使用
    dimensions: list[str] | None = Field(default=None, max_length=32)


# 定义 ModelsDevImport，集中描述该类型的数据与行为
class ModelsDevImport(BaseModel):
    # 经 ConfigDict 取得 model_config，供 models_dev_import 后续步骤使用
    model_config = ConfigDict(extra="forbid")
    # 经 Field 取得 enterprise_id，供 models_dev_import 后续步骤使用
    enterprise_id: int | None = Field(default=None, gt=0)
    # 经 Field 取得 catalog_id，供 models_dev_import 后续步骤使用
    catalog_id: int | None = Field(default=None, gt=0)
    # 经 Field 取得 provider_id，供 models_dev_import 后续步骤使用
    provider_id: str = Field(min_length=1, max_length=256)
    # 经 Field 取得 snapshot_id，供 models_dev_import 后续步骤使用
    snapshot_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    # 经 Field 取得 selections，供 models_dev_import 后续步骤使用
    selections: list[ModelsDevSelection] = Field(min_length=1, max_length=2000)
    # 保存 preview 的阶段状态，供 models_dev_import 后续判断与输出复用
    preview: bool = True
    # 经 Field 取得 preview_token，供 models_dev_import 后续步骤使用
    preview_token: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


# 定义 ModelsDevImportService，集中描述该类型的数据与行为
class ModelsDevImportService:
    # 定义函数 __init__，接收 self, session
    def __init__(self, session):
        # 保存 self.session 的阶段状态，供 __init__ 后续判断与输出复用
        self.session = session
        # 经 ModelPriceService 取得 self.prices，供 __init__ 后续步骤使用
        self.prices = ModelPriceService(session)

    # 定义异步函数 _replay，接收 self, owner, actor, body, input_digest, current
    async def _replay(self, owner, actor, body, input_digest, *, current=False):
        # 经 select(…).where 取得 statement，供 _replay 后续步骤使用
        statement = select(ModelsDevImportReceipt).where(
            ModelsDevImportReceipt.enterprise_id == owner,
            ModelsDevImportReceipt.preview_token == body.preview_token,
        )
        # 依据 current 区分处理路径，保证 _replay 只执行适用分支
        if current:
            # Called only after the publication gate, including when an earlier
            # authentication read established a stale REPEATABLE READ snapshot.
            statement = statement.with_for_update().execution_options(populate_existing=True)
        # 异步调用完成后保留 receipt，供 _replay 后续步骤使用
        receipt = await self.session.scalar(statement)
        # 根据 receipt 识别可提前完成的路径，避免继续执行后续步骤
        if receipt is None:
            # 将 此分支约定的值 交还调用方，作为 _replay 的处理结果
            return None
        # 用 receipt.actor_user_id、actor 守住此处前置约束，不满足合法路径时立即拒绝继续
        if receipt.actor_user_id != actor:
            # 终止 _replay 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("models_dev_preview_actor_mismatch", status_code=403)
        # 用 input_digest、receipt.payload 守住此处前置约束，不满足合法路径时立即拒绝继续
        if receipt.payload["input_digest"] != input_digest:
            # 终止 _replay 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("models_dev_preview_stale", status_code=409)
        # 将 receipt.payload 交还调用方，作为 _replay 的处理结果
        return receipt.payload["result"]

    # 定义异步函数 run，接收 self, owner, actor, body
    async def run(self, owner, actor, body):
        # 生成 selection_input 的传输或持久化表示，保持边界上的数据形状明确
        selection_input = body.model_dump(exclude={"preview", "preview_token", "enterprise_id"})
        # 经 canonical_digest 取得 input_digest，供 run 后续步骤使用
        input_digest = canonical_digest(selection_input)
        # 依据 body.preview 区分处理路径，保证 run 只执行适用分支
        if not body.preview:
            # 用 body.preview_token 守住此处前置约束，不满足合法路径时立即拒绝继续
            if not body.preview_token:
                # 终止 run 此条失败路径，将异常交给调用方决定后续处理
                raise ApiBoundaryError("models_dev_preview_required", status_code=409)
            # Durable replay needs neither a live source nor the global write gate.
            replay = await self._replay(owner, actor, body, input_digest)
            # 根据 replay 识别可提前完成的路径，避免继续执行后续步骤
            if replay is not None:
                # 将 replay 交还调用方，作为 run 的处理结果
                return replay
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # A cold worker may fetch from the network. Freeze and convert that
            # source before acquiring any publication locks; never fetch again
            # while applying or checking the preview against current target data.
            snapshot = await cache.get(snapshot_id=body.snapshot_id)
            # 按此处筛选与映射规则准备 sources，限定后续处理的数据范围
            sources = {(row["model_id"], row["service_tier"]): row for row in provider_rows(snapshot, body.provider_id)}
        # 捕获此处列出的异常，按该分支的规则处理失败
        except ApiBoundaryError:
            # 依据 body.preview 区分处理路径，保证 run 只执行适用分支
            if not body.preview:
                # A concurrent apply may have committed after the fast lookup,
                # or auth may have pinned an older read view. Check its receipt
                # using a current read, with all external waiting already over.
                await lock_pricing_configuration(self.session, owner, intent="draft")
                # 异步调用完成后保留 replay，供 run 后续步骤使用
                replay = await self._replay(owner, actor, body, input_digest, current=True)
                # 根据 replay 识别可提前完成的路径，避免继续执行后续步骤
                if replay is not None:
                    # 将 replay 交还调用方，作为 run 的处理结果
                    return replay
            # 终止 run 此条失败路径，将异常交给调用方决定后续处理
            raise
        # 依据 body.preview 区分处理路径，保证 run 只执行适用分支
        if not body.preview:
            # 等待 lock_pricing_configuration 完成 run 此阶段的边界操作
            await lock_pricing_configuration(self.session, owner, intent="draft")
            # Two callers can fetch simultaneously; only the first may apply.
            replay = await self._replay(owner, actor, body, input_digest, current=True)
            # 根据 replay 识别可提前完成的路径，避免继续执行后续步骤
            if replay is not None:
                # 将 replay 交还调用方，作为 run 的处理结果
                return replay
        # 保存 catalog 的阶段状态，供 run 后续判断与输出复用
        catalog = (
            await self.prices.catalog(owner, body.catalog_id) if body.catalog_id else await self.prices.current(owner)
        )
        # 依据 catalog、body.preview 区分处理路径，保证 run 只执行适用分支
        if catalog is not None and not body.preview:
            # A current SELECT can still reuse an ORM instance loaded earlier
            # by this caller. Refresh the version under the same target lock
            # so an edit during source retrieval cannot validate an old token.
            await self.session.refresh(catalog, with_for_update={"read": body.catalog_id is None})
        # Bind target values and version, including published base when creating a new draft.
        rates = await self.prices.rates(catalog.id) if catalog else []
        # 保存 target 的阶段状态，供 run 后续判断与输出复用
        target = (
            {
                "id": catalog.id,
                "version": catalog.version,
                "status": catalog.status,
                "prices": [price_payload(row) for row in rates],
            }
            if catalog
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else None
        )
        # 为 run 固定 (items, documents, targets, pending) 的成员与顺序，后续处理以此集合为边界
        items, documents, targets, pending = [], [], set(), []
        # Stream tenant/provider history until every requested mapping is found;
        # an arbitrary recent-receipt limit would silently forget older mappings.
        missing_mappings = {(item.model_id, item.service_tier) for item in body.selections if not item.target_model}
        # 为 run 固定 mappings 的成员与顺序，后续处理以此集合为边界
        mappings: dict[tuple[str, str], str] = {}
        # 依据 missing_mappings 区分处理路径，保证 run 只执行适用分支
        if missing_mappings:
            # 经 select(…).where(…).order_by 取得 mapping_query，供 run 后续步骤使用
            mapping_query = (
                select(ModelsDevImportReceipt)
                .where(
                    ModelsDevImportReceipt.enterprise_id == owner,
                    ModelsDevImportReceipt.payload["provider_id"].as_string() == body.provider_id,
                )
                .order_by(ModelsDevImportReceipt.id.desc())
            )
            # 依据 body.preview 区分处理路径，保证 run 只执行适用分支
            if not body.preview:
                # The fast replay read must not pin mapping lookup to an older
                # view after another import committed while we fetched source.
                mapping_query = mapping_query.with_for_update(read=True)
            # 按查询约定提取 receipts，让后续逻辑区分空结果和实际记录
            receipts = await self.session.stream_scalars(
                mapping_query.execution_options(yield_per=50, populate_existing=True)
            )
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 逐轮处理 receipts，使 run 按声明的范围推进
                async for receipt in receipts:
                    # 逐轮处理 receipt.payload.get，使 run 按声明的范围推进
                    for item in receipt.payload.get("items", []):
                        # 为 run 固定 key 的成员与顺序，后续处理以此集合为边界
                        key = (item["model_id"], item["service_tier"])
                        # 依据 key、missing_mappings 区分处理路径，保证 run 只执行适用分支
                        if key in missing_mappings:
                            # 保存 mappings[key] 的阶段状态，供 run 后续判断与输出复用
                            mappings[key] = item["target_model"]
                            # 通过 missing_mappings.remove 维护 run 的阶段集合，使后续成员处理基于最新状态
                            missing_mappings.remove(key)
                    # 依据 missing_mappings 区分处理路径，保证 run 只执行适用分支
                    if not missing_mappings:
                        # 结束当前循环，继续执行循环后的步骤
                        break
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # 完成 receipts.close 的资源收尾，避免 run 结束后继续占用该资源
                await receipts.close()
        # 逐轮处理 body.selections，使 run 按声明的范围推进
        for selected in body.selections:
            # 经 sources.get 取得 source，供 run 后续步骤使用
            source = sources.get((selected.model_id, selected.service_tier))
            # 保存 target_model 的阶段状态，供 run 后续判断与输出复用
            target_model = selected.target_model or mappings.get((selected.model_id, selected.service_tier), "")
            # 为 run 固定 item 的成员与顺序，后续处理以此集合为边界
            item = {
                "model_id": selected.model_id,
                "service_tier": selected.service_tier,
                "target_model": target_model,
                "blockers": [],
                "warnings": [],
                "changes": [],
            }
            # 通过 items.append 维护 run 的阶段集合，使后续成员处理基于最新状态
            items.append(item)
            # 依据 source 区分处理路径，保证 run 只执行适用分支
            if source is None:
                # 通过 item[索引].append 维护 run 的阶段集合，使后续成员处理基于最新状态
                item["blockers"].append("来源条目不属于所选供应商或快照")
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 通过 item[索引].extend 维护 run 的阶段集合，使后续成员处理基于最新状态
            item["blockers"].extend(source["blockers"])
            # 保存 item['source'] 的阶段状态，供 run 后续判断与输出复用
            item["source"] = source
            # 依据 target_model 区分处理路径，保证 run 只执行适用分支
            if not target_model:
                # 通过 item[索引].append 维护 run 的阶段集合，使后续成员处理基于最新状态
                item["blockers"].append("请关联企业模型集合；完整代码相同可作为建议核对")
            # 为 run 固定 key 的成员与顺序，后续处理以此集合为边界
            key = (target_model, selected.service_tier)
            # 依据 key、targets 区分处理路径，保证 run 只执行适用分支
            if key in targets:
                # 通过 item[索引].append 维护 run 的阶段集合，使后续成员处理基于最新状态
                item["blockers"].append("相同目标模型与档位存在多个来源，请消除冲突")
            # 通过 targets.add 维护 run 的阶段集合，使后续成员处理基于最新状态
            targets.add(key)
            # 保存 dimensions 的阶段状态，供 run 后续判断与输出复用
            dimensions = selected.dimensions if selected.dimensions is not None else list(source["prices"])
            # 依据 len、dimensions、set、source 区分处理路径，保证 run 只执行适用分支
            if len(dimensions) != len(set(dimensions)) or set(dimensions) - set(source["prices"]):
                # 通过 item[索引].append 维护 run 的阶段集合，使后续成员处理基于最新状态
                item["blockers"].append("请选择来源明确提供且不重复的价格维度")
            # 依据 item 区分处理路径，保证 run 只执行适用分支
            if item["blockers"]:
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 为 run 固定 document 的成员与顺序，后续处理以此集合为边界
            document = {
                "model": target_model,
                "service_tier": selected.service_tier,
                "currency": "USD",
                "prices": {dimension: source["prices"][dimension] for dimension in dimensions},
            }
            # 通过 pending.append 维护 run 的阶段集合，使后续成员处理基于最新状态
            pending.append((item, ModelPriceInput.model_validate(document)))

        # 复用共享边界 app.domains.accounting.price_imports，避免在本模块复制其规则
        from app.domains.accounting.price_imports import load_import_metadata, plan_import_item

        # 异步调用完成后保留 metadata，供 run 后续步骤使用
        metadata = await load_import_metadata(self.session, owner, [document for _, document in pending])
        # 按此处筛选与映射规则准备 existing，限定后续处理的数据范围
        existing = {price_key(row): row for row in rates}
        # 逐轮处理 pending，使 run 按声明的范围推进
        for item, parsed_document in pending:
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 用 body.catalog_id、catalog、catalog.status 守住此处前置约束，不满足合法路径时立即拒绝继续
                if body.catalog_id and catalog is not None and catalog.status != "draft":
                    # 终止 run 此条失败路径，将异常交给调用方决定后续处理
                    raise ApiBoundaryError("quota_eq_catalog_not_draft", status_code=409)
                # 经 plan_import_item 取得 (preview, _)，供 run 后续步骤使用
                preview, _ = plan_import_item(parsed_document, metadata, existing)
                # 保存 item['changes'] 的阶段状态，供 run 后续判断与输出复用
                item["changes"] = preview["items"]
                # 保存 item['warnings'] 的阶段状态，供 run 后续判断与输出复用
                item["warnings"] = preview["warnings"]
                # 通过 documents.append 维护 run 的阶段集合，使后续成员处理基于最新状态
                documents.append(parsed_document.model_dump())
            # 捕获此处列出的异常，按该分支的规则处理失败
            except ApiBoundaryError as exc:
                # 通过 item[索引].append 维护 run 的阶段集合，使后续成员处理基于最新状态
                item["blockers"].append(str(exc))
        # 经 any 取得 blocked，供 run 后续步骤使用
        blocked = any(item["blockers"] for item in items)
        # 为 run 固定 token_data 的成员与顺序，后续处理以此集合为边界
        token_data = {"owner": owner, "actor": actor, "input": input_digest, "target": target, "items": items}
        # 经 hmac.new(…).hexdigest 得到 token，保持认证材料在既有转换边界内流转
        token = hmac.new(
            settings.SECRET_KEY.encode(), canonical_digest(token_data).encode(), hashlib.sha256
        ).hexdigest()
        # 为 run 固定 result 的成员与顺序，后续处理以此集合为边界
        result = {
            "preview_token": token,
            "blocked": blocked,
            "items": items,
            "added": sum(change["outcome"] == "added" for item in items for change in item["changes"]),
            "updated": sum(change["outcome"] == "updated" for item in items for change in item["changes"]),
            "skipped": sum(change["outcome"] == "skipped" for item in items for change in item["changes"]),
            "catalog_id": catalog.id if catalog else None,
            "preview": body.preview,
            "scope_notice": "修改企业基础价格目录，适用于引用此目录的计费；不会配置路由供应商专属价格。导入不会发布。显式 Fast 倍率优先于独立 Priority 价。",
            "dependency_links": {"collections": "/quota-eq-catalogs"},
        }
        # 根据 body.preview 识别可提前完成的路径，避免继续执行后续步骤
        if body.preview:
            # 将 result 交还调用方，作为 run 的处理结果
            return result
        # 用 blocked、hmac.compare_digest、body.preview_token、token 守住此处前置约束，不满足合法路径时立即拒绝继续
        if blocked or not hmac.compare_digest(body.preview_token, token):
            # 终止 run 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("models_dev_preview_stale_or_blocked", status_code=409)
        # 异步调用完成后保留 applied，供 run 后续步骤使用
        applied = await self.prices.import_prices(
            owner,
            PriceImport(
                catalog_id=body.catalog_id,
                preview=False,
                expected_target=PriceImportTarget.from_catalog(catalog),
                document=PriceDocument.model_validate({"format_version": 1, "models": documents}),
            ),
        )
        # 通过 result.update 维护 run 的阶段集合，使后续成员处理基于最新状态
        result.update({key: applied[key] for key in ("added", "updated", "skipped", "catalog_id")})
        # 通过 self.session.add 维护 run 的阶段集合，使后续成员处理基于最新状态
        self.session.add(
            ModelsDevImportReceipt(
                enterprise_id=owner,
                actor_user_id=actor,
                preview_token=token,
                created_at=datetime.now(UTC).replace(tzinfo=None),
                payload={
                    "input_digest": input_digest,
                    "provider_id": body.provider_id,
                    "snapshot_id": snapshot.id,
                    "fetched_at": snapshot.fetched_at,
                    "items": items,
                    "result": result,
                },
            )
        )
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await self.session.flush()
        # 将 result 交还调用方，作为 run 的处理结果
        return result
