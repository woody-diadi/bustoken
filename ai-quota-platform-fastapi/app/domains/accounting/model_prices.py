"""Enterprise original-price drafts, atomic JSON upserts and admission binding."""

# 延迟解析契约类型，允许校验器返回其所在模型而不引入循环导入。
from __future__ import annotations

# All amounts cross the API as decimal text, preserving exact prices through JSON.
from collections import defaultdict

# 装配 replace 依赖，使 model_prices 使用标准接口完成其职责
from dataclasses import replace

# 装配 UTC, datetime 依赖，使 model_prices 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Decimal, localcontext 依赖，使 model_prices 使用标准接口完成其职责
from decimal import Decimal, localcontext

# 装配 SimpleNamespace 依赖，使 model_prices 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Annotated, Literal, get_args 依赖，使 model_prices 使用标准接口完成其职责
from typing import Annotated, Literal, get_args

# 输入校验与事务查询共用同一边界，非法文件必须在任何价格写入前失败。
from pydantic import BaseModel, ConfigDict, Field, model_validator

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import DIMENSION_UNITS, canonical_digest

# 复用共享边界 app.domains.accounting.payg_schedule，避免在本模块复制其规则
from app.domains.accounting.payg_schedule import Dimension

# 复用共享边界 app.domains.accounting.pricing_contracts，避免在本模块复制其规则
from app.domains.accounting.pricing_contracts import GovernancePricingRuleSnapshot, NativeDimensionRateSnapshot

# 复用共享边界 app.domains.accounting.pricing_lock，避免在本模块复制其规则
from app.domains.accounting.pricing_lock import lock_pricing_configuration

# 原价服务复用发布锁、公共模型画像和中央折算，避免供应商形成第二份基础单价。
from app.domains.accounting.pricing_materials import RequestPricingMaterials

# 复用共享边界 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import (
    QuotaEqModelRate,
    QuotaEqRateCatalog,
)

# 复用共享边界 app.domains.accounting.valuation_service，避免在本模块复制其规则
from app.domains.accounting.valuation_service import QuotaEqValuationService

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError


# Match DECIMAL(24,12) exactly; rejecting extra precision is safer than silently rounding an imported price.
Money = Annotated[str, Field(pattern=r"^(?:0|[1-9]\d{0,11})(?:\.\d{1,12})?$")]


class PriceInput(BaseModel):
    """One exact original price and its denominator."""

    # 明确拒绝未知参数；原价可为零，计价分母另由校验器保证大于零。
    model_config = ConfigDict(extra="forbid")
    # 保存 price 的阶段状态，供 model_prices 后续判断与输出复用
    price: Money | None = None
    # 固定 unit_size 的字段类型边界，供构造与后续校验保持一致
    unit_size: Money

    # 定义函数 positive_unit，接收 self
    @model_validator(mode="after")
    def positive_unit(self) -> PriceInput:
        # Free dimensions are allowed explicitly; a zero denominator is never meaningful.
        if Decimal(self.unit_size) <= 0:
            # 终止 positive_unit 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("unit_size must be positive")
        # 将 self 交还调用方，作为 positive_unit 的处理结果
        return self


class ModelPriceInput(BaseModel):
    """A partial dimension update for an explicitly identified canonical model."""

    # 模型 code 与档位确定合并目标；本条币种仅作用于显式提供的维度。
    model_config = ConfigDict(extra="forbid")
    # 经 Field 取得 model，供 model_prices 后续步骤使用
    model: str = Field(min_length=1, max_length=128)
    # 保存 service_tier 的阶段状态，供 model_prices 后续判断与输出复用
    service_tier: Literal["default", "batch", "priority"] = "default"
    # 固定 currency 的字段类型边界，供构造与后续校验保持一致
    currency: Literal["CNY", "USD"]
    # 固定 prices 的字段类型边界，供构造与后续校验保持一致
    prices: dict[Dimension, PriceInput | None]


class PriceDocument(BaseModel):
    """Bustoken's JSON contract; no external product format guessing."""

    # 格式版本必须显式声明，2,000 条上限限制一次校验与事务持锁的规模。
    model_config = ConfigDict(extra="forbid")
    # 固定 format_version 的字段类型边界，供构造与后续校验保持一致
    format_version: Literal[1]
    # 经 Field 取得 models，供 model_prices 后续步骤使用
    models: list[ModelPriceInput] = Field(min_length=1, max_length=2000)

    # 定义函数 unique_models，接收 self
    @model_validator(mode="after")
    def unique_models(self) -> PriceDocument:
        # Duplicate identities would make update ordering significant, so fail the whole file.
        keys = [(item.model, item.service_tier) for item in self.models]
        # 用 len、keys、set 守住此处前置约束，不满足合法路径时立即拒绝继续
        if len(keys) != len(set(keys)):
            # 终止 unique_models 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("duplicate model/tier")
        # 将 self 交还调用方，作为 unique_models 的处理结果
        return self


class PriceImportTarget(BaseModel):
    """Catalog identity observed during price import preview."""

    # 经 ConfigDict 取得 model_config，供 model_prices 后续步骤使用
    model_config = ConfigDict(extra="forbid")
    catalog_id: int | None = Field(gt=0)
    version: int | None = Field(gt=0)

    @classmethod
    def from_catalog(cls, catalog: QuotaEqRateCatalog | None) -> PriceImportTarget:
        """Represent an empty catalog state explicitly so it can also be checked."""
        if catalog is None:
            return cls(catalog_id=None, version=None)
        return cls(catalog_id=catalog.id, version=catalog.version)

    # 定义函数 matching_identity，接收 self
    @model_validator(mode="after")
    def matching_identity(self) -> PriceImportTarget:
        # 用 self.catalog_id、self.version 守住此处前置约束，不满足合法路径时立即拒绝继续
        if (self.catalog_id is None) != (self.version is None):
            # 终止 matching_identity 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("catalog_id and version must both be null or both be positive integers")
        # 将 self 交还调用方，作为 matching_identity 的处理结果
        return self


class PriceImport(BaseModel):
    """Preview and apply use the same parser and transactional merge."""

    # 租户最终由 API 授权边界确认；缺省预览，未指定草稿时基于当前目录合并。
    model_config = ConfigDict(extra="forbid")
    # 经 Field 取得 enterprise_id，供 model_prices 后续步骤使用
    enterprise_id: int | None = Field(default=None, gt=0)
    # 经 Field 取得 catalog_id，供 model_prices 后续步骤使用
    catalog_id: int | None = Field(default=None, gt=0)
    # 保存 preview 的阶段状态，供 model_prices 后续判断与输出复用
    preview: bool = True
    # 固定 document 的字段类型边界，供构造与后续校验保持一致
    document: PriceDocument
    expected_target: PriceImportTarget | None = Field(default=None, description="Required when preview is false.")

    @model_validator(mode="after")
    def require_preview_target(self) -> PriceImport:
        if not self.preview and self.expected_target is None:
            raise ValueError("expected_target is required when applying a price import")
        return self


class PriceImportResult(BaseModel):
    """Atomic merge counts; a preview never creates a catalog."""

    # 按维度价格行统计结果；无变化且无目录时允许返回空 ID，不制造空版本。
    added: int
    # 固定 updated 的字段类型边界，供构造与后续校验保持一致
    updated: int
    # 固定 skipped 的字段类型边界，供构造与后续校验保持一致
    skipped: int
    # 固定 catalog_id 的字段类型边界，供构造与后续校验保持一致
    catalog_id: int | None
    # 固定 preview 的字段类型边界，供构造与后续校验保持一致
    preview: bool
    # 经 Field 取得 items，供 model_prices 后续步骤使用
    items: list[dict] = Field(default_factory=list)
    # 经 Field 取得 warnings，供 model_prices 后续步骤使用
    warnings: list[str] = Field(default_factory=list)
    target: PriceImportTarget


def price_key(row: QuotaEqModelRate) -> tuple[int, str, str]:
    """Identity excludes currency/price so changing either is an update."""
    # 金额或币种变化仍命中原行，不能把一次调价误判为新增维度。
    return row.collection_id, row.service_tier, row.usage_dimension


def price_payload(row: QuotaEqModelRate) -> dict:
    """Canonical persisted values used by copy, equality and publication checksum."""
    # Normalize Decimal text to make numerically equal imports idempotent.
    return {
        "collection_id": row.collection_id,
        "service_tier": row.service_tier,
        "usage_dimension": row.usage_dimension,
        "quantity_unit": row.quantity_unit,
        "unit_size": str(Decimal(row.unit_size).normalize()),
        "price_amount": str(Decimal(row.price_amount).normalize()),
        "currency": row.currency,
    }


class ModelPriceService:
    """One current catalog per enterprise, with immutable published prices."""

    # 定义函数 __init__，接收 self, session, materials
    def __init__(self, session: AsyncSession, *, materials: RequestPricingMaterials | None = None):
        # The caller owns commit/rollback so import validation cannot partially persist a file.
        self.session = session
        # 保存 self._materials 的阶段状态，供 __init__ 后续判断与输出复用
        self._materials = materials

    # 定义异步函数 catalog，接收 self, owner, catalog_id, read_only
    async def catalog(self, owner: int, catalog_id: int, *, read_only: bool = False) -> QuotaEqRateCatalog:
        # Scope every lookup, including draft reads, to prevent cross-enterprise imports.
        row = await self.session.scalar(
            select(QuotaEqRateCatalog)
            .where(
                QuotaEqRateCatalog.id == catalog_id,
                QuotaEqRateCatalog.enterprise_id == owner,
            )
            # Binding immutable prices must not upgrade the admission catalog S lock to X.
            # Editing/import/publication callers retain the default exclusive current read.
            .with_for_update(read=read_only)
            .execution_options(populate_existing=True)
        )
        # 不区分不存在与属于其他租户，避免通过目录 ID 探测企业配置。
        if row is None:
            # 终止 catalog 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("quota_eq_catalog_not_found", status_code=404)
        # 将 row 交还调用方，作为 catalog 的处理结果
        return row

    # 定义异步函数 current，接收 self, owner
    async def current(self, owner: int) -> QuotaEqRateCatalog | None:
        # Callers use the publication gate; a locking read also avoids a stale repeatable-read view.
        rows = (
            (
                await self.session.execute(
                    select(QuotaEqRateCatalog)
                    .where(
                        QuotaEqRateCatalog.enterprise_id == owner,
                        QuotaEqRateCatalog.status == "published",
                    )
                    .with_for_update(read=True)
                    .execution_options(populate_existing=True)
                )
            )
            .scalars()
            .all()
        )
        # 多个生效目录属于配置损坏，禁止任意取一条参与扣额。
        if len(rows) > 1:
            # 终止 current 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("quota_eq_catalog_ambiguous", status_code=409)
        # 将 rows 交还调用方，作为 current 的处理结果
        return rows[0] if rows else None

    # 定义异步函数 rates，接收 self, catalog_id
    async def rates(self, catalog_id: int) -> list[QuotaEqModelRate]:
        # Published children are immutable; parent ownership is checked before this helper is called.
        return list(
            (
                await self.session.execute(
                    select(QuotaEqModelRate)
                    .where(
                        QuotaEqModelRate.catalog_id == catalog_id,
                    )
                    .order_by(
                        QuotaEqModelRate.collection_id,
                        QuotaEqModelRate.service_tier,
                        QuotaEqModelRate.usage_dimension,
                    )
                    .with_for_update(read=True)
                    .execution_options(populate_existing=True)
                )
            ).scalars()
        )

    # 定义异步函数 draft，接收 self, owner, name
    async def draft(self, owner: int, name: str = "Model original prices") -> QuotaEqRateCatalog:
        # Serialize version allocation, and copy the entire published catalog before partial updates.
        at = await lock_pricing_configuration(self.session, owner, intent="draft")
        # 异步调用完成后保留 current，供 draft 后续步骤使用
        current = await self.current(owner)
        # A locking current read avoids an authentication-era REPEATABLE READ view allocating an old number.
        version = await self.session.scalar(
            select(QuotaEqRateCatalog.version_no)
            .where(
                QuotaEqRateCatalog.enterprise_id == owner,
            )
            .order_by(QuotaEqRateCatalog.version_no.desc())
            .limit(1)
            .with_for_update()
        )
        # 草稿记录当前基准币种和来源版本；首次发布时还会重新核验折算策略。
        policy = await QuotaEqValuationService(self.session).policy(current=True)
        # 经 QuotaEqRateCatalog 取得 row，供 draft 后续步骤使用
        row = QuotaEqRateCatalog(
            enterprise_id=owner,
            catalog_code="model-prices",
            version_no=int(version or 0) + 1,
            name=name,
            source_type="official",
            status="draft",
            effective_from=at.replace(tzinfo=None),
            quota_eq_currency=policy.quota_eq_currency,
            base_catalog_id=current.id if current else None,
        )
        # 先取得父目录 ID，再复制全部价格，确保未出现在导入中的维度被保留。
        self.session.add(row)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await self.session.flush()
        # 首份目录没有可复制来源；已有目录只复制值，不复用已发布子行身份。
        if current is not None:
            # 逐轮处理 self.rates、current.id，使 draft 按声明的范围推进
            for price in await self.rates(current.id):
                # 通过 self.session.add 维护 draft 的阶段集合，使后续成员处理基于最新状态
                self.session.add(
                    QuotaEqModelRate(
                        **price_payload(price),
                        enterprise_id=owner,
                        catalog_id=row.id,
                        created_at=at.replace(tzinfo=None),
                    )
                )
        # 在调用方提交前暴露外键或唯一键错误，整份草稿仍可一起回滚。
        await self.session.flush()
        # 将 row 交还调用方，作为 draft 的处理结果
        return row

    # 定义异步函数 import_prices，接收 self, owner, body
    async def import_prices(self, owner: int, body: PriceImport) -> dict:
        # Preview never writes; applying holds the same gate used by publication and admission.
        if not body.preview:
            # 等待 lock_pricing_configuration 完成 import_prices 此阶段的边界操作
            await lock_pricing_configuration(self.session, owner, intent="draft")
        # 显式选择的目录必须属于当前企业；省略目录时只以当前发布版本为基底。
        catalog = await self.catalog(owner, body.catalog_id) if body.catalog_id else await self.current(owner)
        if not body.preview and catalog is not None:
            await self.session.refresh(catalog, with_for_update={"read": body.catalog_id is None})
        observed = PriceImportTarget.from_catalog(catalog)
        if not body.preview and body.expected_target != observed:
            raise ApiBoundaryError("payg_import_target_stale", status_code=409)
        # 发布目录不可原位覆盖，即使此次只是预览也不能把它作为可写草稿。
        target = observed.model_dump()
        if body.catalog_id and catalog is not None and catalog.status != "draft":
            # 终止 import_prices 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("quota_eq_catalog_not_draft", status_code=409)
        # 先在内存收集差异，任意后续条目校验失败都不会留下已写入的半份文件。
        existing = {price_key(row): row for row in await self.rates(catalog.id)} if catalog else {}

        # 复用共享边界 app.domains.accounting.price_imports，避免在本模块复制其规则
        from app.domains.accounting.price_imports import load_import_metadata, plan_import_item

        # 异步调用完成后保留 metadata，供 import_prices 后续步骤使用
        metadata = await load_import_metadata(self.session, owner, body.document.models)
        # 为 import_prices 固定 (changes, items, warnings) 的成员与顺序，后续处理以此集合为边界
        changes, items, warnings = [], [], []
        # 为 import_prices 固定 counts 的成员与顺序，后续处理以此集合为边界
        counts = {"added": 0, "updated": 0, "skipped": 0}
        # 逐轮处理 body.document.models，使 import_prices 按声明的范围推进
        for item in body.document.models:
            # 经 plan_import_item 取得 (result, planned)，供 import_prices 后续步骤使用
            result, planned = plan_import_item(item, metadata, existing)
            # 通过 changes.extend 维护 import_prices 的阶段集合，使后续成员处理基于最新状态
            changes.extend(planned)
            # 通过 items.extend 维护 import_prices 的阶段集合，使后续成员处理基于最新状态
            items.extend(result["items"])
            # 通过 warnings.extend 维护 import_prices 的阶段集合，使后续成员处理基于最新状态
            warnings.extend(result["warnings"])
            # 逐轮处理 counts，使 import_prices 按声明的范围推进
            for key in counts:
                # 推进 counts[key] 的累计状态，让后续判定包含本轮处理结果
                counts[key] += result[key]
        # 预览或全量相同都不创建目录，也不修改既有草稿。
        if body.preview or not changes:
            # 将 counts、items、warnings、target、body.preview 交还调用方，作为 import_prices 的处理结果
            return {
                **counts,
                "items": items,
                "warnings": warnings,
                "target": target,
                "catalog_id": catalog.id if catalog else None,
                "preview": body.preview,
            }
        # Validation completed for every entry; only now create or mutate the working draft.
        if body.catalog_id is None:
            # 异步调用完成后保留 catalog，供 import_prices 后续步骤使用
            catalog = await self.draft(owner)
            # 按此处筛选与映射规则准备 existing，限定后续处理的数据范围
            existing = {price_key(row): row for row in await self.rates(catalog.id)}
        # 应用阶段必须已经取得可写目录，否则停止而不是写入无归属价格。
        if catalog is None:
            # 终止 import_prices 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("quota_eq_catalog_not_found", status_code=404)
        # 数据库存 naive UTC；新增时间不承担发布切换时点的职责。
        now = datetime.now(UTC).replace(tzinfo=None)
        # 逐轮处理 changes，使 import_prices 按声明的范围推进
        for key, data in changes:
            # 同一草稿内新增缺失维度，已有维度原位更新并递增其乐观版本。
            old = existing.get(key)
            # 依据 old 区分处理路径，保证 import_prices 只执行适用分支
            if old is None:
                # 通过 self.session.add 维护 import_prices 的阶段集合，使后续成员处理基于最新状态
                self.session.add(QuotaEqModelRate(**data, enterprise_id=owner, catalog_id=catalog.id, created_at=now))
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 逐轮处理 data.items，使 import_prices 按声明的范围推进
                for name, value in data.items():
                    # 调用 setattr 完成 import_prices 此阶段的边界操作
                    setattr(old, name, value)
                # 推进 old.version 的累计状态，让后续判定包含本轮处理结果
                old.version += 1
        # 父目录也标记修改；flush 仍属于调用方事务，失败时整次导入回滚。
        catalog.version += 1
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await self.session.flush()
        # 将 counts、items、warnings、target、catalog.id 交还调用方，作为 import_prices 的处理结果
        return {
            **counts,
            "items": items,
            "warnings": warnings,
            "target": target,
            "catalog_id": catalog.id,
            "preview": False,
        }

    # 定义异步函数 publish，接收 self, owner, catalog_id, user_id, locked_at
    async def publish(
        self,
        owner: int,
        catalog_id: int,
        user_id: int,
        *,
        locked_at: datetime | None = None,
    ) -> QuotaEqRateCatalog:
        # Lock before choosing the server cutover instant; in-flight admission transactions finish first.
        # A coordinated publication supplies its already-held gate and common cutover instant.
        at = locked_at if locked_at is not None else await lock_pricing_configuration(self.session, owner, publish=True)
        # 异步调用完成后保留 row，供 publish 后续步骤使用
        row = await self.catalog(owner, catalog_id)
        # 异步调用完成后保留 current，供 publish 后续步骤使用
        current = await self.current(owner)
        # 发布只能从草稿进入，重复点击不能改写已冻结的版本和摘要。
        if row.status != "draft":
            # 终止 publish 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("quota_eq_catalog_not_draft", status_code=409)
        # 草稿来源已被替换时拒绝，防止旧草稿覆盖另一操作者刚发布的价格。
        if row.base_catalog_id != (current.id if current else None):
            # 终止 publish 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("payg_catalog_draft_stale", status_code=409)
        # 空目录没有可计费依据，不能替换当前有效目录。
        rates = await self.rates(row.id)
        # 用 rates 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not rates:
            # 终止 publish 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("pricing_rule_rates_missing")
        # 完整性按模型/档位检查，允许同一企业内不同模型采用不同原币种。
        groups = defaultdict(list)
        # 逐轮处理 rates，使 publish 按声明的范围推进
        for rate in rates:
            # 通过 groups[索引].append 维护 publish 的阶段集合，使后续成员处理基于最新状态
            groups[(rate.collection_id, rate.service_tier)].append(rate)
        # 逐轮处理 groups.values，使 publish 按声明的范围推进
        for values in groups.values():
            # 用 len、value.currency、values 守住此处前置约束，不满足合法路径时立即拒绝继续
            if len({value.currency for value in values}) != 1:
                # 终止 publish 此条失败路径，将异常交给调用方决定后续处理
                raise ApiBoundaryError("payg_catalog_model_inconsistent")
            # 用 any、value.quantity_unit、values、DIMENSION_UNITS.get、value.usage_d… 守住此处前置约束，不满足合法路径时立即拒绝继续
            if any(DIMENSION_UNITS.get(value.usage_dimension) != value.quantity_unit for value in values):
                # 终止 publish 此条失败路径，将异常交给调用方决定后续处理
                raise ApiBoundaryError("payg_import_dimension_unknown")
            # 每个原币种都要能在服务器发布时间折算，避免发布后首个请求才发现缺率。
            conversion = await QuotaEqValuationService(self.session).resolve(
                values[0].currency, at=at, current_policy=True
            )
            # The base may have changed while this first catalog was still a draft; freeze publication truth.
            row.quota_eq_currency = conversion.quota_eq_currency
        # 同一事务在同一时点退役旧目录并激活新目录，不出现双重生效窗口。
        if current is not None:
            # 为 publish 固定 (current.status, current.effective_to) 的成员与顺序，后续处理以此集合为边界
            current.status, current.effective_to = "retired", at.replace(tzinfo=None)
        # 为 publish 固定 (row.effective_from, row.effective_to) 的成员与顺序，后续处理以此集合为边界
        row.effective_from, row.effective_to = at.replace(tzinfo=None), None
        # 为 publish 固定 (row.status, row.published_by_user_id, row.published_a… 的成员与顺序，后续处理以此集合为边界
        row.status, row.published_by_user_id, row.published_at = "published", user_id, at.replace(tzinfo=None)
        # 固定排序的原价行形成可重放摘要，后续准入引用此发布证据。
        row.checksum = canonical_digest({"prices": [price_payload(rate) for rate in rates]})
        # 推进 row.version 的累计状态，让后续判定包含本轮处理结果
        row.version += 1
        # Freeze the central base currency once an original-price catalog becomes usable.
        await QuotaEqValuationService(self.session).lock_policy(reason="model_price_catalog", at=at)
        # 将 row 交还调用方，作为 publish 的处理结果
        return row

    async def bind(
        self,
        rule: GovernancePricingRuleSnapshot,
        model_id: int,
        tier: str,
        at: datetime,
        *,
        catalog_id: int | None = None,
    ) -> GovernancePricingRuleSnapshot:
        """Resolve one effective tier without mutating published original prices."""

        # 复用共享边界 app.domains.accounting.rate_resolver，避免在本模块复制其规则
        from app.domains.accounting.rate_resolver import normalize_service_tier

        # 复用共享边界 app.domains.accounting.tier_pricing，避免在本模块复制其规则
        from app.domains.accounting.tier_pricing import TierPricing

        # 经 normalize_service_tier 取得 tier，供 bind 后续步骤使用
        tier = normalize_service_tier(tier)
        # 保存 materials 的阶段状态，供 bind 后续判断与输出复用
        materials = self._materials
        # 依据 materials 区分处理路径，保证 bind 只执行适用分支
        if materials is not None:
            # 调用 materials.check 完成 bind 此阶段的边界操作
            materials.check(self.session, rule.enterprise_id, at)

        # 定义异步函数 load_catalog，封装此处处理步骤
        async def load_catalog():
            # 将 catalog_id、self.catalog、rule.enterprise_id、self.curre… 交还调用方，作为 load_catalog 的处理结果
            return (
                await self.catalog(rule.enterprise_id, catalog_id, read_only=True)
                if catalog_id
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else await self.current(rule.enterprise_id)
            )

        # 保存 catalog 的阶段状态，供 bind 后续判断与输出复用
        catalog = (
            await materials.read(("catalog", catalog_id), load_catalog)
            if materials is not None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else await load_catalog()
        )
        # 用 catalog 守住此处前置约束，不满足合法路径时立即拒绝继续
        if catalog is None:
            # 终止 bind 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("quota_eq_rate_catalog_unavailable", status_code=503)

        # 定义异步函数 load_rates，封装此处处理步骤
        async def load_rates():
            # 经 select(…).where 取得 statement，供 load_rates 后续步骤使用
            statement = select(QuotaEqModelRate).where(
                QuotaEqModelRate.catalog_id == catalog.id,
                QuotaEqModelRate.collection_id == model_id,
            )
            # A request-local load serves every frozen downgrade without another query.
            if materials is None:
                # 经 statement.where 取得 statement，供 load_rates 后续步骤使用
                statement = statement.where(QuotaEqModelRate.service_tier.in_({"default", tier}))
            # 将 list、Await.scalars、self.session.execute、statement.ord… 交还调用方，作为 load_rates 的处理结果
            return list(
                (
                    await self.session.execute(
                        statement.order_by(QuotaEqModelRate.usage_dimension).with_for_update(read=True)
                    )
                ).scalars()
            )

        # 保存 loaded_rows 的阶段状态，供 bind 后续判断与输出复用
        loaded_rows = (
            await materials.read(("rates", catalog.id, model_id), load_rates)
            if materials is not None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else await load_rates()
        )
        # 按此处筛选与映射规则准备 rows，限定后续处理的数据范围
        rows = [row for row in loaded_rows if row.service_tier in {"default", tier}]
        # 按此处筛选与映射规则准备 base，限定后续处理的数据范围
        base = {row.usage_dimension: row for row in rows if row.service_tier == "default"}
        # 保存 overrides 的阶段状态，供 bind 后续判断与输出复用
        overrides = {row.usage_dimension: row for row in rows if row.service_tier == tier} if tier != "default" else {}
        # 依据 tier 区分处理路径，保证 bind 只执行适用分支
        if tier == "batch":
            # 经 dict 取得 base，供 bind 后续步骤使用
            base = dict(overrides)
        # 用 base、len、row.currency、base.values 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not base or len({row.currency for row in base.values()}) != 1:
            # 终止 bind 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("pricing_rule_model_rates_missing", status_code=503)
        # 经 TierPricing.model_validate(…).multiplier 取得 explicit，供 bind 后续步骤使用
        explicit = TierPricing.model_validate(dict(rule.tier_pricing)).multiplier(model_id, tier)
        # 保存 multiplier 的阶段状态，供 bind 后续判断与输出复用
        multiplier = explicit
        # 保存 source 的阶段状态，供 bind 后续判断与输出复用
        source = "base"
        # 依据 explicit 区分处理路径，保证 bind 只执行适用分支
        if explicit is not None:
            # 保存 source 的阶段状态，供 bind 后续判断与输出复用
            source = "explicit_multiplier"
        # 依据 overrides 区分处理路径，保证 bind 只执行适用分支
        elif overrides:
            # 为 multiplier 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
            multiplier = Decimal("1")
            # 保存 source 的阶段状态，供 bind 后续判断与输出复用
            source = "independent_tier_prices"
        # 依据 tier 区分处理路径，保证 bind 只执行适用分支
        elif tier in {"priority", "flex", "ultrafast"}:
            # 为 multiplier 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
            multiplier = Decimal("1")
            # 保存 source 的阶段状态，供 bind 后续判断与输出复用
            source = "neutral_default"
        # 用 tier 守住此处前置约束，不满足合法路径时立即拒绝继续
        elif tier == "batch":
            # 终止 bind 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("pricing_rule_model_rates_missing", status_code=503)
        # 保存 multiplier 的阶段状态，供 bind 后续判断与输出复用
        multiplier = multiplier if multiplier is not None else Decimal("1")
        # 保存 selected 的阶段状态，供 bind 后续判断与输出复用
        selected = {} if tier == "batch" or (overrides and explicit is None) else dict(base)
        # Explicit multipliers supersede token overrides; non-token quotes remain independent.
        selected.update({dim: row for dim, row in overrides.items() if explicit is None or not dim.endswith("_tokens")})
        # 用 len、row.currency、selected.values 守住此处前置约束，不满足合法路径时立即拒绝继续
        if len({row.currency for row in selected.values()}) != 1:
            # 终止 bind 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("pricing_rule_model_rates_currency_mismatch", status_code=503)
        # 保存 currency 的阶段状态，供 bind 后续判断与输出复用
        currency = next(iter(selected.values())).currency
        # A saved tier plan is independent; missing known dimensions never inherit a reference price.
        for dimension in get_args(Dimension):
            # 通过 selected.setdefault 维护 bind 的阶段集合，使后续成员处理基于最新状态
            selected.setdefault(
                dimension,
                SimpleNamespace(
                    id=None,
                    quantity_unit=DIMENSION_UNITS[dimension],
                    unit_size=Decimal("1000000") if dimension.endswith("_tokens") else Decimal(1),
                    price_amount=Decimal(0),
                ),
            )

        # 定义异步函数 load_conversion，封装此处处理步骤
        async def load_conversion():
            # 将 QuotaEqValuationService(…).resolve、currency、at、QuotaE… 交还调用方，作为 load_conversion 的处理结果
            return await QuotaEqValuationService(self.session).resolve(currency, at=at, current_policy=True)

        # 保存 conversion 的阶段状态，供 bind 后续判断与输出复用
        conversion = (
            await materials.read(("conversion", currency), load_conversion)
            if materials is not None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else await load_conversion()
        )
        # DECIMAL(24,12) originals and factors can produce 48 significant digits.
        # Freeze their exact product before final valuation rounding, independent of ambient precision.
        with localcontext() as context:
            # 保存 context.prec 的阶段状态，供 bind 后续判断与输出复用
            context.prec = 64
            # 经 tuple 取得 rate_lines，供 bind 后续步骤使用
            rate_lines = tuple(
                NativeDimensionRateSnapshot(
                    id=row.id,
                    usage_dimension=dimension,
                    quantity_unit=row.quantity_unit,
                    unit_size=Decimal(row.unit_size),
                    native_unit_rate=Decimal(row.price_amount)
                    * (multiplier if dimension.endswith("_tokens") else Decimal("1")),
                    collection_id=model_id,
                    service_tier=tier,
                )
                for dimension, row in sorted(selected.items())
            )
        # 将 replace、rule、currency、conversion.rate、rate_lines 交还调用方，作为 bind 的处理结果
        return replace(
            rule,
            native_unit_code=currency,
            native_to_quota_eq_rate=conversion.rate,
            rate_lines=rate_lines,
            catalog_snapshot={
                "id": catalog.id,
                "version_no": catalog.version_no,
                "checksum": catalog.checksum,
                "currency": currency,
                "quota_eq_currency": conversion.quota_eq_currency,
                "conversion_rate": str(conversion.rate),
                "conversion_version_id": conversion.version_id,
                "conversion_checksum": conversion.checksum,
                "tier_price_source": source,
                "tier_multiplier": str(multiplier),
                "price_explanation": {
                    "base_price_source": "enterprise_catalog_batch"
                    if tier == "batch"
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else "enterprise_catalog_default",
                    "base_prices": [price_payload(row) for _, row in sorted(base.items())],
                    "independent_tier_prices": [price_payload(row) for _, row in sorted(overrides.items())],
                    "overridden_token_prices": [
                        price_payload(row)
                        for dimension, row in sorted(overrides.items())
                        if explicit is not None and dimension.endswith("_tokens")
                    ],
                },
            },
        )
