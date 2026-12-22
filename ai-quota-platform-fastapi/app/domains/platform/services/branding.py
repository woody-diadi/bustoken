"""Enterprise branding, safe image assets, resolution, and cache handling.

企业品牌定制：安全图片资产、公开品牌解析与缓存。
调用方：app.domains.platform.api.branding 的公开/企业/平台品牌接口，以及 templates 渲染。
公开页按 host / slug / enterprise_id 解析；未命中则回落到平台品牌或 DEFAULT_BRAND。
"""

# 模块说明：实现 branding 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 标准库提供异步 I/O、独占临时文件及不覆盖原始异常的清理机制。
import asyncio

# 装配 suppress 依赖，使 branding 使用标准接口完成其职责
from contextlib import suppress
from dataclasses import dataclass

# 装配 hashlib 依赖，使 branding 使用标准接口完成其职责
import hashlib

# 装配 hmac 依赖，使 branding 使用标准接口完成其职责
import hmac

# 装配 json 依赖，使 branding 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 branding 使用标准接口完成其职责
from pathlib import Path
import re

# 装配 secrets 依赖，使 branding 使用标准接口完成其职责
import secrets

# 装配 NamedTemporaryFile 依赖，使 branding 使用标准接口完成其职责
from tempfile import NamedTemporaryFile

# 装配 Any 依赖，使 branding 使用标准接口完成其职责
from typing import Any

import anyio

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.mysql import insert
from sqlalchemy.exc import IntegrityError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.core.redis_cache_versions，避免在本模块复制其规则
from app.core.redis_cache_versions import REDIS_CACHE_VERSIONS

# 复用共享边界 app.domains.platform.models.branding，避免在本模块复制其规则
from app.domains.platform.models.branding import (
    BrandAsset,
    BrandProfile,
    BrandProfileVersion,
    EnterpriseBrandDomain,
)
from app.domains.platform.models.enterprise import Enterprise

# 复用共享边界 app.utils.redis_client，避免在本模块复制其规则
from app.utils.redis_client import get_redis

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_naive_now as utc_now


# 读写和失效共用版本前缀，升级后冷读重建，旧键由原 TTL 回收。
_CACHE_PREFIX = f"branding:v{REDIS_CACHE_VERSIONS['branding']}:"

# 平台默认文案与配色，库中没有已发布版本时使用。
DEFAULT_BRAND = {
    "scope": "platform",
    "display_name": "AI 额度平台",
    "login_tagline": "企业内部 AI 额度与成本管理",
    "logo_url": None,
    "login_background_url": None,
    "favicon_url": None,
    "primary_color": "#2457D6",
    "secondary_color": "#163A8A",
    "copyright_text": None,
    "support_url": None,
    "asset_version": 0,
}

# 上传上限按资产类型区分，防止超大图与解压炸弹。
ASSET_LIMITS = {
    "logo": {"bytes": 2 * 1024 * 1024, "pixels": 4_000_000, "min_width": 128},
    "favicon": {"bytes": 512 * 1024, "pixels": 1_000_000, "min_width": 32, "max_width": 512},
    "login_background": {"bytes": 5 * 1024 * 1024, "pixels": 20_000_000, "min_width": 1280, "min_height": 720},
}


# 业务意图：品牌域业务错误，code 供 API 映射 HTTP 状态。
class BrandingError(ValueError):
    """品牌域业务错误，code 供 API 映射 HTTP 状态。"""

    # 业务意图：保存错误码与 HTTP 状态码。
    def __init__(self, code: str, status_code: int = 400):
        """保存错误码与 HTTP 状态码。"""
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(code)
        # 准备 self.code，作为当前流程的中间状态或输出数据。
        self.code = code
        # 准备 self.status_code，作为当前流程的中间状态或输出数据。
        self.status_code = status_code


# 业务意图：规范化主机名：去端口、去 IPv6 括号，并做 IDNA 编码。
def normalize_host(value: str | None) -> str:
    """规范化主机名：去端口、去 IPv6 括号，并做 IDNA 编码。"""
    # 调用 rstrip 获取 host，供后续业务分支继续处理。
    host = str(value or "").strip().lower().rstrip(".")
    # 根据 not host 选择对应业务分支。
    if not host:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ""
    # 根据 host.startswith('[') and ']' in host 选择对应业务分支。
    if host.startswith("[") and "]" in host:
        # 准备 host，作为当前流程的中间状态或输出数据。
        host = host[1 : host.index("]")]
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 准备 host，作为当前流程的中间状态或输出数据。
        host = host.split(":", 1)[0]
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return host.encode("idna").decode("ascii")
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except UnicodeError as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BrandingError("BRAND_DOMAIN_INVALID") from exc


# 业务意图：缓存与存储使用的范围键：平台为 platform，企业为 enterprise:{id}。
def _scope_key(enterprise_id: int | None) -> str:
    """缓存与存储使用的范围键：平台为 platform，企业为 enterprise:{id}。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return "platform" if enterprise_id is None else f"enterprise:{enterprise_id}"


# 业务意图：计算两个 号RRGGBB 颜色的对比度，供主色相对白色的可达性检查。
def _contrast_ratio(left: str, right: str) -> float:
    """计算两个 #RRGGBB 颜色的对比度，供主色相对白色的可达性检查。"""

    # 业务意图：按 sRGB 相对亮度公式计算单色亮度。
    def luminance(color: str) -> float:
        """按 sRGB 相对亮度公式计算单色亮度。"""
        # 准备 channels，作为当前流程的中间状态或输出数据。
        channels = [int(color[index : index + 2], 16) / 255 for index in (1, 3, 5)]
        # 准备 values，作为当前流程的中间状态或输出数据。
        values = [item / 12.92 if item <= 0.03928 else ((item + 0.055) / 1.055) ** 2.4 for item in channels]
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return 0.2126 * values[0] + 0.7152 * values[1] + 0.0722 * values[2]

    # 调用 sorted 获取 (first, second)，供后续业务分支继续处理。
    first, second = sorted((luminance(left), luminance(right)), reverse=True)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return (first + 0.05) / (second + 0.05)


# 业务意图：校验 号RRGGBB；主色相对白色对比度必须 >= 4.5。
def _validate_color(value: Any, field: str) -> str:
    """校验 #RRGGBB；主色相对白色对比度必须 >= 4.5。"""
    # 调用 upper 获取 text，供后续业务分支继续处理。
    text = str(value or "").strip().upper()
    # 根据 len(text) != 7 or not text.startswith('号') 选择对应业务分支。
    if len(text) != 7 or not text.startswith("#"):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BrandingError("BRAND_COLOR_INVALID")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 int 完成当前阶段的外部交互或状态处理。
        int(text[1:], 16)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BrandingError("BRAND_COLOR_INVALID") from exc
    # 根据 field == 'primary_color' and _contrast_ratio(text, '号FFFFFF') < 4.5 选择对应业务分支。
    if field == "primary_color" and _contrast_ratio(text, "#FFFFFF") < 4.5:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BrandingError("BRAND_COLOR_CONTRAST_LOW")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return text


# 业务意图：支持链接只允许 https，并截断到 512 字符。
def _validate_support_url(value: Any) -> str | None:
    """支持链接只允许 https，并截断到 512 字符。"""
    # 调用 strip 获取 text，供后续业务分支继续处理。
    text = str(value or "").strip()
    # 根据 not text 选择对应业务分支。
    if not text:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 根据 not text.startswith('https://') 选择对应业务分支。
    if not text.startswith("https://"):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BrandingError("BRAND_SUPPORT_URL_INVALID")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return text[:512]


# 业务意图：Content-addressed object-store adapter; never writes to public uploads.
class BrandObjectStore:
    """Content-addressed object-store adapter; never writes to public uploads.

    内容寻址对象存储适配器，根目录为 BRAND_ASSET_OBJECT_ROOT。
    写入前解析路径必须落在根目录内，防止 key 穿越。用 .tmp 写完再 replace，避免读到半文件。
    """

    # 业务意图：解析品牌对象存储根目录。
    def __init__(self) -> None:
        """解析品牌对象存储根目录。"""
        # 调用 resolve 获取 self.root，供后续业务分支继续处理。
        self.root = Path(settings.BRAND_ASSET_OBJECT_ROOT).resolve()

    # 业务意图：把 storage_key 限制在对象库根目录内。
    def _path(self, key: str) -> Path:
        """把 storage_key 限制在对象库根目录内。"""
        # 调用 resolve 获取 candidate，供后续业务分支继续处理。
        candidate = (self.root / key).resolve()
        # 根据 self.root != candidate and self.root not in candidate.parents 选择对应业务分支。
        if self.root != candidate and self.root not in candidate.parents:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise BrandingError("BRAND_ASSET_INVALID")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return candidate

    # 业务意图：把字节写入对象库。目录按 key 分层创建。
    async def put(self, key: str, content: bytes) -> None:
        """把字节写入对象库。目录按 key 分层创建。"""
        # 调用 _path 获取 path，供后续业务分支继续处理。
        path = self._path(key)

        # 业务意图：先写临时文件再原子替换，避免并发读取到不完整对象。
        def write() -> None:
            """先写临时文件再原子替换，避免并发读取到不完整对象。"""
            # 调用 mkdir 完成当前阶段的外部交互或状态处理。
            path.parent.mkdir(parents=True, exist_ok=True)
            # 只有创建成功后才取得清理所有权，不能删除其他上传的临时文件。
            temporary: Path | None = None
            # 写入、关闭刷新和替换任一步失败，都只回收本次创建的临时文件。
            try:
                # 同目录独占创建随机文件，替换前关闭句柄以兼容 Windows。
                with NamedTemporaryFile(
                    dir=path.parent, prefix=".brand-", suffix=".tmp", delete=False
                ) as temporary_file:
                    # 先记录所有权再写入，写入或关闭刷新失败后仍能回收半文件。
                    temporary = Path(temporary_file.name)
                    # 通过 temporary_file.write 交付 write 的输出，使调用方或后续步骤取得结果
                    temporary_file.write(content)
                # 完整内容准备好后才原子发布，读者始终看到完整对象。
                temporary.replace(path)
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # 成功替换后路径已不存在；清理失败也不得遮蔽原始写入异常。
                if temporary is not None:
                    # 无删除权限时保留根因，由运维处理无法回收的文件。
                    with suppress(OSError):
                        # 调用 temporary.unlink 完成 write 此阶段的边界操作
                        temporary.unlink(missing_ok=True)

        # 调用 to_thread 完成当前阶段的外部交互或状态处理。
        await asyncio.to_thread(write)

    # 业务意图：按 storage_key 读取对象字节。
    async def get(self, key: str) -> bytes:
        """按 storage_key 读取对象字节。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await asyncio.to_thread(self._path(key).read_bytes)


# 进程内单例，避免重复解析根路径。
OBJECT_STORE = BrandObjectStore()


# 业务意图：读品牌缓存。键见 resolve_public_brand；未配置 Redis 或异常时返回 None。
async def _cache_get(key: str) -> dict[str, Any] | None:
    """读品牌缓存。键见 resolve_public_brand；未配置 Redis 或异常时返回 None。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 get_redis 获取 redis，供后续业务分支继续处理。
        redis = await get_redis()
        # 根据 redis is None 选择对应业务分支。
        if redis is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 调用 get 获取 value，供后续业务分支继续处理。
        value = await redis.get(key)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return json.loads(value) if value else None
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None


# 业务意图：写品牌缓存，TTL 为 settings.BRAND_CACHE_TTL_SECONDS（默认 300 秒）。
async def _cache_set(key: str, value: dict[str, Any]) -> None:
    """写品牌缓存，TTL 为 settings.BRAND_CACHE_TTL_SECONDS（默认 300 秒）。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 get_redis 获取 redis，供后续业务分支继续处理。
        redis = await get_redis()
        # 根据 redis is not None 选择对应业务分支。
        if redis is not None:
            # 使用 SET + EX 保留原有缓存/票据有效期。
            await redis.set(key, json.dumps(value, ensure_ascii=False), ex=settings.BRAND_CACHE_TTL_SECONDS)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return


# 业务意图：失效公开品牌缓存。
async def invalidate_brand_cache(
    profile: BrandProfile | None = None,
    host: str | None = None,
    *,
    old_slug: str | None = None,
    hosts: tuple[str, ...] = (),
) -> None:
    """Evict committed routing aliases. Reads also verify the immutable active version."""
    keys = {f"{_CACHE_PREFIX}public:platform"}
    if profile is not None:
        keys.add(f"{_CACHE_PREFIX}profile:{profile.id}")
        keys.update(f"{_CACHE_PREFIX}slug:{slug}" for slug in (old_slug, profile.brand_slug) if slug)
    keys.update(f"{_CACHE_PREFIX}host:{normalize_host(value)}" for value in (*hosts, host) if value)
    for _ in range(3):
        try:
            redis = await get_redis()
            if redis is not None:
                await redis.delete(*sorted(keys))
            return
        except Exception:
            continue


async def affected_hosts(db: AsyncSession, profile: BrandProfile) -> tuple[str, ...]:
    if profile.enterprise_id is None:
        return ()
    return tuple(
        (
            await db.scalars(
                select(EnterpriseBrandDomain.host).where(
                    EnterpriseBrandDomain.enterprise_id == profile.enterprise_id,
                    EnterpriseBrandDomain.status == "verified",
                )
            )
        ).all()
    )


@dataclass
class BrandChange:
    """Before-image captured under lock for post-commit audit and eviction decisions."""

    revision: int | None = None
    old_slug: str | None = None


async def _lock_profile(
    db: AsyncSession, profile: BrandProfile, change: BrandChange | None = None
) -> Enterprise | None:
    """Always acquire tenant, profile and version locks in this order."""
    if not profile:
        raise BrandingError("BRAND_VERSION_NOT_FOUND", 404)
    tenant = None
    if profile.enterprise_id is not None:
        tenant = await db.get(Enterprise, profile.enterprise_id, with_for_update=True, populate_existing=True)
        if tenant is None:
            raise BrandingError("BRAND_SCOPE_FORBIDDEN", 403)
    locked = await db.scalar(
        select(BrandProfile)
        .where(
            BrandProfile.id == profile.id,
            BrandProfile.scope_key == profile.scope_key,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if locked is None:
        raise BrandingError("BRAND_VERSION_NOT_FOUND", 404)
    if change is not None:
        change.revision = locked.revision
        change.old_slug = locked.brand_slug
    return tenant


async def _version(db: AsyncSession, profile: BrandProfile, version_id: int | None) -> BrandProfileVersion | None:
    if version_id is None:
        return None
    version: BrandProfileVersion | None = await db.scalar(
        select(BrandProfileVersion)
        .where(BrandProfileVersion.profile_id == profile.id, BrandProfileVersion.id == version_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return version


def _slugs(tenant: Enterprise | None) -> dict[str, str | None]:
    return dict(((tenant.config or {}) if tenant else {}).get("brand_version_slugs", {}))


def _remember_slug(tenant: Enterprise | None, version_id: int, slug: str | None) -> None:
    if tenant:
        tenant.config = {**(tenant.config or {}), "brand_version_slugs": {**_slugs(tenant), str(version_id): slug}}


async def _activate(db, tenant, profile, version) -> None:
    if tenant:
        slugs = _slugs(tenant)
        if str(version.id) not in slugs:
            raise BrandingError("BRAND_VERSION_CONFLICT", 409)
        profile.brand_slug = slugs[str(version.id)]
    profile.active_version_id = version.id
    profile.revision += 1
    try:
        # The unique slug index arbitrates even concurrent publishers in different tenants.
        await db.flush()
    except IntegrityError as exc:
        raise BrandingError("BRAND_SLUG_IN_USE", 409) from exc


def _receipt(key: str, actor: int, data: dict) -> str:
    if not isinstance(key, str) or not key.strip() or len(key) > 128:
        raise BrandingError("BRAND_VERSION_CONFLICT", 409)
    identity = hashlib.sha256(key.encode()).hexdigest()[:32]
    payload = json.dumps([actor, data], sort_keys=True, separators=(",", ":"))
    return identity + "." + hashlib.sha256(payload.encode()).hexdigest()


async def _replay(
    db: AsyncSession, profile: BrandProfile, receipt: str, *, publish: bool
) -> BrandProfileVersion | None:
    column = BrandProfileVersion.publish_idempotency_key if publish else BrandProfileVersion.edit_idempotency_key
    saved = await db.scalar(
        select(BrandProfileVersion)
        .where(BrandProfileVersion.profile_id == profile.id, column.startswith(receipt.split(".")[0] + "."))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if saved is not None and getattr(saved, column.key) != receipt:
        raise BrandingError("BRAND_VERSION_CONFLICT", 409)
    return saved


async def _ensure_profile(db: AsyncSession, key: str, enterprise_id: int | None):
    if enterprise_id is not None:
        tenant = await db.get(Enterprise, enterprise_id, with_for_update=True, populate_existing=True)
        if tenant is None:
            raise BrandingError("BRAND_SCOPE_FORBIDDEN", 403)
    stmt = insert(BrandProfile).values(
        scope_type="enterprise" if enterprise_id else "platform", enterprise_id=enterprise_id, scope_key=key, revision=0
    )
    await db.execute(stmt.on_duplicate_key_update(scope_key=BrandProfile.scope_key))
    return await db.scalar(
        select(BrandProfile)
        .where(BrandProfile.scope_key == key)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def _asset_url(asset: BrandAsset | None, *, public: bool) -> str | None:
    """拼资源 URL：已发布走 /api/v1/public/brand-assets，草稿走 /api/v1/branding/assets。"""
    # 根据 asset is None 选择对应业务分支。
    if asset is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 准备 prefix，作为当前流程的中间状态或输出数据。
    prefix = "/api/v1/public/brand-assets" if public else "/api/v1/branding/assets"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return f"{prefix}/{asset.id}/{asset.sha256[:16]}"


# 业务意图：按版本上的资产 ID 批量加载 BrandAsset。
async def _assets_for_version(
    db: AsyncSession, version: BrandProfileVersion, *, lock: bool = False
) -> dict[int, BrandAsset]:
    """按版本上的资产 ID 批量加载 BrandAsset。"""
    # 准备 ids，作为当前流程的中间状态或输出数据。
    ids = {
        item for item in (version.logo_asset_id, version.login_background_asset_id, version.favicon_asset_id) if item
    }
    # 根据 not ids 选择对应业务分支。
    if not ids:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {}
    # 调用 list 获取 rows，供后续业务分支继续处理。
    statement = select(BrandAsset).where(BrandAsset.id.in_(ids))
    if lock:
        statement = statement.order_by(BrandAsset.id).with_for_update().execution_options(populate_existing=True)
    rows = list((await db.execute(statement)).scalars().all())
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {row.id: row for row in rows}


# 业务意图：把已发布版本序列化为公开品牌 JSON，资源 URL 使用 public 前缀。
async def public_version(db: AsyncSession, profile: BrandProfile, version: BrandProfileVersion) -> dict[str, Any]:
    """把已发布版本序列化为公开品牌 JSON，资源 URL 使用 public 前缀。"""
    # 调用 _assets_for_version 获取 assets，供后续业务分支继续处理。
    assets = await _assets_for_version(db, version)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "scope": profile.scope_type,
        "display_name": version.display_name,
        "login_tagline": version.login_tagline,
        "logo_url": _asset_url(
            assets.get(version.logo_asset_id) if version.logo_asset_id is not None else None, public=True
        ),
        "login_background_url": _asset_url(
            assets.get(version.login_background_asset_id) if version.login_background_asset_id is not None else None,
            public=True,
        ),
        "favicon_url": _asset_url(
            assets.get(version.favicon_asset_id) if version.favicon_asset_id is not None else None, public=True
        ),
        "primary_color": version.primary_color,
        "secondary_color": version.secondary_color,
        "copyright_text": version.copyright_text,
        "support_url": version.support_url,
        "asset_version": version.version_no,
    }


# 业务意图：读取 profile 当前已发布版本；无 active 或状态不是 published 则返回 None。
async def _active_brand(db: AsyncSession, profile: BrandProfile | None) -> dict[str, Any] | None:
    """读取 profile 当前已发布版本；无 active 或状态不是 published 则返回 None。"""
    # 根据 profile is None or profile.active_version_id is None 选择对应业务分支。
    if profile is None or profile.active_version_id is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 调用 get 获取 version，供后续业务分支继续处理。
    version = await db.get(BrandProfileVersion, profile.active_version_id)
    # 根据 version is None or version.status != 'published' 选择对应业务分支。
    if version is None or version.profile_id != profile.id or version.status != "published":
        return None
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return await public_version(db, profile, version)


# 业务意图：读取平台品牌 profile；create=True 时若不存在则插入 scope_key=platform。
async def platform_profile(db: AsyncSession, *, create: bool = False) -> BrandProfile | None:
    """读取平台品牌 profile；create=True 时若不存在则插入 scope_key=platform。

    调用方：平台品牌管理接口与公开回落。
    """
    # 调用 scalar 获取 profile，供后续业务分支继续处理。
    profile = await db.scalar(select(BrandProfile).where(BrandProfile.scope_key == "platform"))
    # 根据 profile is None and create 选择对应业务分支。
    if profile is None and create:
        # 调用 BrandProfile 获取 profile，供后续业务分支继续处理。
        profile = await _ensure_profile(db, "platform", None)
    return profile


# 业务意图：读取企业品牌 profile；create=True 时按 enterprise:{id} 创建。
async def enterprise_profile(db: AsyncSession, enterprise_id: int, *, create: bool = False) -> BrandProfile | None:
    """读取企业品牌 profile；create=True 时按 enterprise:{id} 创建。

    调用方：企业品牌管理接口与按企业解析。
    """
    # 调用 _scope_key 获取 key，供后续业务分支继续处理。
    key = _scope_key(enterprise_id)
    # 调用 scalar 获取 profile，供后续业务分支继续处理。
    profile = await db.scalar(select(BrandProfile).where(BrandProfile.scope_key == key))
    # 根据 profile is None and create 选择对应业务分支。
    if profile is None and create:
        # 调用 BrandProfile 获取 profile，供后续业务分支继续处理。
        profile = await _ensure_profile(db, key, enterprise_id)
    return profile


# 业务意图：解析当前请求应展示的公开品牌。
async def resolve_public_brand(
    db: AsyncSession,
    *,
    host: str | None = None,
    slug: str | None = None,
    enterprise_id: int | None = None,
) -> dict[str, Any]:
    """解析当前请求应展示的公开品牌。

    调用方：GET /public/branding、/public/branding/{slug}、/branding/current，以及模板渲染。
    优先级：enterprise_id > slug > 已验证 host > 平台品牌 > DEFAULT_BRAND。
    缓存键统一带当前格式版本，按 profile / slug / host / public:platform 隔离。
    """
    # 准备 cache_key，作为当前流程的中间状态或输出数据。
    cache_key = f"{_CACHE_PREFIX}public:platform"
    # 准备 profile，作为当前流程的中间状态或输出数据。
    profile: BrandProfile | None = None
    # 根据 enterprise_id is not None 选择对应业务分支。
    if enterprise_id is not None:
        # 调用 enterprise_profile 获取 profile，供后续业务分支继续处理。
        profile = await enterprise_profile(db, enterprise_id)
        # 准备 cache_key，作为当前流程的中间状态或输出数据。
        cache_key = f"{_CACHE_PREFIX}profile:{profile.id}" if profile else cache_key
    # 根据 slug 选择对应业务分支。
    elif slug:
        # 调用 lower 获取 normalized_slug，供后续业务分支继续处理。
        normalized_slug = slug.strip().lower()
        # 准备 cache_key，作为当前流程的中间状态或输出数据。
        cache_key = f"{_CACHE_PREFIX}slug:{normalized_slug}"
        # 调用 scalar 获取 profile，供后续业务分支继续处理。
        profile = await db.scalar(select(BrandProfile).where(BrandProfile.brand_slug == normalized_slug))
    # 根据 host 选择对应业务分支。
    elif host:
        # 调用 normalize_host 获取 normalized，供后续业务分支继续处理。
        normalized = normalize_host(host)
        # 准备 cache_key，作为当前流程的中间状态或输出数据。
        cache_key = f"{_CACHE_PREFIX}host:{normalized}"
        # 调用 scalar 获取 domain，供后续业务分支继续处理。
        domain = await db.scalar(
            select(EnterpriseBrandDomain).where(
                EnterpriseBrandDomain.host == normalized,
                EnterpriseBrandDomain.status == "verified",
            )
        )
        # 根据 domain is not None 选择对应业务分支。
        if domain is not None:
            # 调用 enterprise_profile 获取 profile，供后续业务分支继续处理。
            profile = await enterprise_profile(db, domain.enterprise_id)
    # 缓存命中直接返回，避免每次公开页都打库。
    if profile is None or profile.active_version_id is None:
        profile = await platform_profile(db)
    active_id = profile.active_version_id if profile else None
    cached = await _cache_get(cache_key)
    if cached and cached.get("version_id") == active_id and isinstance(cached.get("value"), dict):
        return dict(cached["value"])
    result = await _active_brand(db, profile) or DEFAULT_BRAND.copy()
    await _cache_set(cache_key, {"version_id": active_id, "value": result})
    return result


async def management_snapshot(db: AsyncSession, profile: BrandProfile | None) -> dict[str, Any]:
    """管理端快照：profile + 当前发布版 + 草稿。草稿 URL 走鉴权资产接口。

    调用方：GET /enterprise/branding、/platform/branding。
    """
    # 根据 profile is None 选择对应业务分支。
    if profile is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"profile": None, "active": None, "draft": None}
    # 准备 active，作为当前流程的中间状态或输出数据。
    active = await db.get(BrandProfileVersion, profile.active_version_id) if profile.active_version_id else None
    # 准备 draft，作为当前流程的中间状态或输出数据。
    draft = await db.get(BrandProfileVersion, profile.draft_version_id) if profile.draft_version_id else None

    # 业务意图：序列化单个版本及其资产预览 URL。
    tenant = await db.get(Enterprise, profile.enterprise_id) if profile.enterprise_id else None
    slugs = _slugs(tenant)

    async def serialize(version: BrandProfileVersion | None) -> dict[str, Any] | None:
        """序列化单个版本及其资产预览 URL。"""
        # 根据 version is None 选择对应业务分支。
        if version is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 调用 _assets_for_version 获取 assets，供后续业务分支继续处理。
        assets = await _assets_for_version(db, version)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "id": version.id,
            "version_no": version.version_no,
            "brand_slug": slugs.get(str(version.id)),
            "status": version.status,
            "display_name": version.display_name,
            "login_tagline": version.login_tagline,
            "primary_color": version.primary_color,
            "secondary_color": version.secondary_color,
            "copyright_text": version.copyright_text,
            "support_url": version.support_url,
            "logo_asset_id": version.logo_asset_id,
            "login_background_asset_id": version.login_background_asset_id,
            "favicon_asset_id": version.favicon_asset_id,
            "logo_url": _asset_url(
                assets.get(version.logo_asset_id) if version.logo_asset_id is not None else None,
                public=version.status == "published",
            ),
            "login_background_url": _asset_url(
                assets.get(version.login_background_asset_id)
                if version.login_background_asset_id is not None
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else None,
                public=version.status == "published",
            ),
            "favicon_url": _asset_url(
                assets.get(version.favicon_asset_id) if version.favicon_asset_id is not None else None,
                public=version.status == "published",
            ),
            "published_at": version.published_at.isoformat() if version.published_at else None,
            "publish_note": version.publish_note,
        }

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "profile": {
            "id": profile.id,
            "scope_type": profile.scope_type,
            "enterprise_id": profile.enterprise_id,
            "brand_slug": profile.brand_slug,
            "revision": profile.revision,
        },
        "active": await serialize(active),
        "draft": await serialize(draft),
    }


# 业务意图：草稿引用的资产必须属于同一 scope 且未 retired，防止跨企业盗用资产 ID。
async def _validate_asset_scope(db: AsyncSession, profile: BrandProfile, version: BrandProfileVersion) -> None:
    """草稿引用的资产必须属于同一 scope 且未 retired，防止跨企业盗用资产 ID。"""
    # 调用 _assets_for_version 获取 assets，供后续业务分支继续处理。
    assets = await _assets_for_version(db, version, lock=True)
    for kind in ASSET_LIMITS:
        asset_id = getattr(version, f"{kind}_asset_id")
        if asset_id is not None and (
            asset_id not in assets
            or assets[asset_id].scope_key != profile.scope_key
            or assets[asset_id].asset_type != kind
            or assets[asset_id].status == "retired"
        ):
            raise BrandingError("BRAND_SCOPE_FORBIDDEN", 403)


async def save_draft(
    db: AsyncSession,
    profile: BrandProfile,
    *,
    body: dict[str, Any],
    user_id: int,
    idempotency_key: str,
    change: BrandChange | None = None,
) -> BrandProfileVersion:
    """保存不可变草稿快照，每次有效编辑生成一个新版本。

    调用方：PUT /enterprise/branding/draft 与平台/管理端对应接口。
    相同 edit_idempotency_key 直接返回已有草稿，避免重复提交长出版本号。
    slug 只允许字母数字与短横线，最长 96。
    """
    tenant = await _lock_profile(db, profile, change)
    expected = body.get("expected_profile_version")
    if type(expected) is not int or expected < 0:
        raise BrandingError("BRAND_VERSION_CONFLICT", 409)
    receipt = _receipt(idempotency_key, user_id, body)
    replay = await _replay(db, profile, receipt, publish=False)
    if replay is not None:
        return replay
    source = await _version(db, profile, profile.draft_version_id or profile.active_version_id)
    if profile.revision != expected:
        raise BrandingError("BRAND_VERSION_CONFLICT", 409)
    slugs = _slugs(tenant)
    inherited = slugs.get(str(source.id), profile.brand_slug) if source else None
    raw_slug = body.get("brand_slug", inherited)
    if raw_slug is not None and not isinstance(raw_slug, str):
        raise BrandingError("BRAND_SLUG_INVALID")
    slug = (raw_slug or "").strip().lower() or None
    if slug and (not tenant or len(slug) > 96 or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug)):
        raise BrandingError("BRAND_SLUG_INVALID")
    latest = await db.scalar(
        select(BrandProfileVersion.version_no)
        .where(BrandProfileVersion.profile_id == profile.id)
        .order_by(BrandProfileVersion.version_no.desc())
        .limit(1)
        .with_for_update()
    )
    draft = BrandProfileVersion(
        profile_id=profile.id,
        version_no=int(latest or 0) + 1,
        status="draft",
        created_by=user_id,
        display_name=source.display_name if source else DEFAULT_BRAND["display_name"],
        login_tagline=source.login_tagline if source else DEFAULT_BRAND["login_tagline"],
        primary_color=source.primary_color if source else DEFAULT_BRAND["primary_color"],
        secondary_color=source.secondary_color if source else DEFAULT_BRAND["secondary_color"],
        copyright_text=source.copyright_text if source else None,
        support_url=source.support_url if source else None,
        logo_asset_id=source.logo_asset_id if source else None,
        login_background_asset_id=source.login_background_asset_id if source else None,
        favicon_asset_id=source.favicon_asset_id if source else None,
    )
    if "display_name" in body and not isinstance(body["display_name"], str):
        raise BrandingError("BRAND_PUBLISH_INCOMPLETE")
    draft.display_name = str(body.get("display_name", draft.display_name)).strip()[:128]
    # 根据 not draft.display_name 选择对应业务分支。
    if not draft.display_name:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BrandingError("BRAND_PUBLISH_INCOMPLETE")
    # 准备 draft.login_tagline，作为当前流程的中间状态或输出数据。
    draft.login_tagline = str(body.get("login_tagline", draft.login_tagline) or "").strip()[:256] or None
    # 调用 _validate_color 获取 draft.primary_color，供后续业务分支继续处理。
    draft.primary_color = _validate_color(body.get("primary_color", draft.primary_color), "primary_color")
    # 调用 _validate_color 获取 draft.secondary_color，供后续业务分支继续处理。
    draft.secondary_color = _validate_color(body.get("secondary_color", draft.secondary_color), "secondary_color")
    # 准备 draft.copyright_text，作为当前流程的中间状态或输出数据。
    draft.copyright_text = str(body.get("copyright_text", draft.copyright_text) or "").strip()[:512] or None
    # 调用 _validate_support_url 获取 draft.support_url，供后续业务分支继续处理。
    draft.support_url = _validate_support_url(body.get("support_url", draft.support_url))
    # 遍历 ('logo_asset_id', 'login_background_asset_id', 'favicon_asset_id')，逐项执行当前集合的处理逻辑。
    for field in ("logo_asset_id", "login_background_asset_id", "favicon_asset_id"):
        # 根据 field in body 选择对应业务分支。
        if field in body:
            # 调用 setattr 完成当前阶段的外部交互或状态处理。
            asset_id = body[field]
            if asset_id is not None and (type(asset_id) is not int or asset_id < 1):
                raise BrandingError("BRAND_ASSET_INVALID")
            setattr(draft, field, asset_id)
    draft.edit_idempotency_key = receipt
    await _validate_asset_scope(db, profile, draft)
    db.add(draft)
    await db.flush()
    profile.draft_version_id = draft.id
    profile.revision += 1
    _remember_slug(tenant, draft.id, slug)
    await db.flush()
    return draft


async def publish_draft(
    db: AsyncSession,
    profile: BrandProfile,
    *,
    draft_version_id: int,
    expected_revision: int,
    idempotency_key: str,
    publish_note: str | None,
    user_id: int,
    change: BrandChange | None = None,
) -> BrandProfileVersion:
    """发布草稿为当前生效版本。

    调用方：POST .../branding/publish。
    revision 必须匹配，防止丢失中间草稿。相同 publish_idempotency_key 返回已发布版本。
    缓存清理由提交事务的调用方执行。
    """
    tenant = await _lock_profile(db, profile, change)
    receipt = _receipt(
        idempotency_key, user_id, {"draft": draft_version_id, "revision": expected_revision, "note": publish_note}
    )
    replay = await _replay(db, profile, receipt, publish=True)
    if replay is not None:
        return replay
    if profile.revision != expected_revision:
        raise BrandingError("BRAND_VERSION_CONFLICT", 409)
    draft = await _version(db, profile, draft_version_id)
    if draft is None or draft.id != profile.draft_version_id or draft.status != "draft":
        raise BrandingError("BRAND_PUBLISH_INCOMPLETE", 409)
    await _validate_asset_scope(db, profile, draft)
    # 准备 draft.status，作为当前流程的中间状态或输出数据。
    draft.status = "published"
    # 调用 utc_now 获取 draft.published_at，供后续业务分支继续处理。
    draft.published_at = utc_now()
    # 准备 draft.published_by，作为当前流程的中间状态或输出数据。
    draft.published_by = user_id
    # 准备 draft.publish_idempotency_key，作为当前流程的中间状态或输出数据。
    draft.publish_idempotency_key = receipt
    # 准备 draft.publish_note，作为当前流程的中间状态或输出数据。
    draft.publish_note = str(publish_note or "").strip()[:512] or None
    # 准备 profile.active_version_id，作为当前流程的中间状态或输出数据。
    profile.draft_version_id = None
    await _activate(db, tenant, profile, draft)
    for asset in (await _assets_for_version(db, draft)).values():
        asset.status = "active"
    await db.flush()
    return draft


# 业务意图：把指定已发布版本重新设为当前生效版本。
async def rollback_brand(
    db: AsyncSession,
    profile: BrandProfile,
    *,
    version_id: int,
    expected_revision: int,
    change: BrandChange | None = None,
) -> BrandProfileVersion:
    """把指定已发布版本重新设为当前生效版本。

    只允许回滚到本档案已发布且短名仍可用的版本。
    """
    tenant = await _lock_profile(db, profile, change)
    version = await _version(db, profile, version_id)
    if version is None or version.status != "published":
        raise BrandingError("BRAND_VERSION_NOT_FOUND", 404)
    if profile.active_version_id == version.id and profile.revision in (expected_revision, expected_revision + 1):
        return version
    if profile.revision != expected_revision:
        raise BrandingError("BRAND_VERSION_CONFLICT", 409)
    await _validate_asset_scope(db, profile, version)
    await _activate(db, tenant, profile, version)
    return version


async def restore_default(
    db: AsyncSession, profile: BrandProfile, *, expected_revision: int, change: BrandChange | None = None
) -> None:
    """企业品牌恢复为平台默认：清空 active_version_id。

    调用方：POST .../branding/restore-default。平台 scope 禁止调用。
    """
    # 根据 profile.scope_type != 'enterprise' 选择对应业务分支。
    await _lock_profile(db, profile, change)
    if profile.scope_type != "enterprise":
        raise BrandingError("BRAND_SCOPE_FORBIDDEN", 403)
    if profile.active_version_id is None and profile.revision in (expected_revision, expected_revision + 1):
        return
    if profile.revision != expected_revision:
        raise BrandingError("BRAND_VERSION_CONFLICT", 409)
    profile.active_version_id = None
    profile.brand_slug = None
    profile.revision += 1
    await db.flush()


_IMAGE_LIMITER = anyio.CapacityLimiter(2)


def _transcode_asset(asset_type: str, content: bytes, claimed_mime: str | None) -> tuple[bytes, str, str, int, int]:
    """Accept one image, normalize EXIF orientation, strip metadata and bound the saved object."""
    if asset_type not in ASSET_LIMITS:
        raise BrandingError("BRAND_ASSET_INVALID")
    limit = ASSET_LIMITS[asset_type]
    if not content or len(content) > limit["bytes"]:
        raise BrandingError("BRAND_ASSET_INVALID")
    if content.lstrip().startswith(b"<svg") or b"<script" in content[:4096].lower():
        raise BrandingError("BRAND_ASSET_INVALID")
    # Only the upload worker needs the native image library.
    from app.domains.platform.services.brand_images import normalize

    try:
        encoded, mime_type, extension, width, height = normalize(asset_type, content, claimed_mime, limit)
    except ValueError as exc:
        raise BrandingError("BRAND_ASSET_INVALID") from exc
    if not encoded or len(encoded) > limit["bytes"]:
        raise BrandingError("BRAND_ASSET_INVALID")
    return encoded, mime_type, extension, width, height


async def upload_asset(
    db: AsyncSession,
    profile: BrandProfile,
    *,
    asset_type: str,
    content: bytes,
    claimed_mime: str | None,
    user_id: int,
) -> BrandAsset:
    """校验并转码上传图片，写入对象库后登记 BrandAsset。

    调用方：POST .../branding/assets。
    拒绝 SVG 与脚本片段；按类型限制字节、像素、宽高比；favicon 必须正方形。
    解码后重编码为 PNG（logo/favicon）或 WEBP（背景），去掉 EXIF 与原文件里的可执行内容。
    存储键：{scope_key}/{asset_type}/{sha256前2位}/{随机}-{sha256}.{ext}，随机段防止被枚举。
    本函数不删除旧文件；下线走 retire_asset，且仅改状态不删磁盘对象。
    """
    encoded, mime_type, extension, width, height = await anyio.to_thread.run_sync(
        _transcode_asset,
        asset_type,
        content,
        claimed_mime,
        limiter=_IMAGE_LIMITER,
    )
    digest = hashlib.sha256(encoded).hexdigest()
    # 内容哈希分片 + 随机文件名，既去重可追踪又避免直接猜 SHA 下载。
    key = (
        f"{profile.scope_key.replace(':', '/')}/{asset_type}/{digest[:2]}/{secrets.token_hex(12)}-{digest}.{extension}"
    )
    # 调用 put 完成当前阶段的外部交互或状态处理。
    await OBJECT_STORE.put(key, encoded)
    # 调用 BrandAsset 获取 asset，供后续业务分支继续处理。
    asset = BrandAsset(
        enterprise_id=profile.enterprise_id,
        scope_key=profile.scope_key,
        asset_type=asset_type,
        storage_key=key,
        mime_type=mime_type,
        byte_size=len(encoded),
        width=width,
        height=height,
        sha256=digest,
        status="ready",
        created_by=user_id,
    )
    # 调用 add 完成当前阶段的外部交互或状态处理。
    db.add(asset)
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await db.flush()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return asset


# 业务意图：下线未被任何版本引用的资产。
async def retire_asset(db: AsyncSession, profile: BrandProfile, asset_id: int) -> None:
    """下线未被任何版本引用的资产。

    调用方：DELETE /enterprise/branding/assets/{id}。仍被引用则 409，且不删对象库文件。
    """
    # 调用 get 获取 asset，供后续业务分支继续处理。
    await _lock_profile(db, profile)
    asset = await db.get(BrandAsset, asset_id, with_for_update=True, populate_existing=True)
    # 根据 asset is None 选择对应业务分支。
    if asset is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BrandingError("BRAND_ASSET_NOT_FOUND", 404)
    # 根据 asset.scope_key != profile.scope_key 选择对应业务分支。
    if asset.scope_key != profile.scope_key:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BrandingError("BRAND_SCOPE_FORBIDDEN", 403)
    # 调用 scalar 获取 in_use，供后续业务分支继续处理。
    in_use = await db.scalar(
        select(BrandProfileVersion.id)
        .with_for_update()
        .where(
            or_(
                BrandProfileVersion.logo_asset_id == asset.id,
                BrandProfileVersion.login_background_asset_id == asset.id,
                BrandProfileVersion.favicon_asset_id == asset.id,
            )
        )
    )
    # 根据 in_use is not None 选择对应业务分支。
    if in_use is not None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BrandingError("BRAND_ASSET_IN_USE", 409)
    # 准备 asset.status，作为当前流程的中间状态或输出数据。
    asset.status = "retired"
    # 调用 utc_now 获取 asset.retired_at，供后续业务分支继续处理。
    asset.retired_at = utc_now()


# 业务意图：分页列出品牌版本历史。
async def list_versions(db: AsyncSession, profile: BrandProfile | None, page: int, per_page: int) -> dict[str, Any]:
    """分页列出品牌版本历史。

    调用方：GET .../branding/versions。
    """
    # 根据 profile is None 选择对应业务分支。
    if profile is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"items": [], "page": page, "per_page": per_page, "total": 0}
    # 调用 int 获取 total，供后续业务分支继续处理。
    total = int(
        await db.scalar(
            select(func.count()).select_from(BrandProfileVersion).where(BrandProfileVersion.profile_id == profile.id)
        )
        or 0
    )
    # 调用 list 获取 rows，供后续业务分支继续处理。
    rows = list(
        (
            await db.execute(
                select(BrandProfileVersion)
                .where(BrandProfileVersion.profile_id == profile.id)
                .order_by(BrandProfileVersion.version_no.desc())
                .offset((page - 1) * per_page)
                .limit(per_page)
            )
        )
        .scalars()
        .all()
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    slugs = _slugs(await db.get(Enterprise, profile.enterprise_id) if profile.enterprise_id else None)
    return {
        "items": [
            {
                "id": row.id,
                "brand_slug": slugs.get(str(row.id)),
                "version_no": row.version_no,
                "status": row.status,
                "display_name": row.display_name,
                "published_at": row.published_at.isoformat() if row.published_at else None,
                "publish_note": row.publish_note,
            }
            for row in rows
        ],
        "page": page,
        "per_page": per_page,
        "total": total,
    }


# 业务意图：登记待验证的品牌域名，只存 token 的 SHA-256。
async def create_domain(
    db: AsyncSession, enterprise_id: int, host: str, method: str, user_id: int
) -> tuple[EnterpriseBrandDomain, str]:
    """登记待验证的品牌域名，只存 token 的 SHA-256。

    调用方：POST /enterprises/{id}/brand-domains。
    method 仅允许 dns_txt / https_file。明文 token 只返回一次给调用方做 DNS/文件部署。
    """
    # 调用 normalize_host 获取 normalized，供后续业务分支继续处理。
    normalized = normalize_host(host)
    # 根据 not normalized or '.' not in normalized or method not in {'dns_txt', 'https_file'} 选择对应业务分支。
    if not normalized or "." not in normalized or method not in {"dns_txt", "https_file"}:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BrandingError("BRAND_DOMAIN_INVALID")
    # 调用 token_urlsafe 获取 token，供后续业务分支继续处理。
    token = secrets.token_urlsafe(32)
    # 调用 EnterpriseBrandDomain 获取 domain，供后续业务分支继续处理。
    domain = EnterpriseBrandDomain(
        enterprise_id=enterprise_id,
        host=normalized,
        status="pending",
        verification_token_hash=hashlib.sha256(token.encode()).hexdigest(),
        verification_method=method,
        created_by=user_id,
    )
    # 调用 add 完成当前阶段的外部交互或状态处理。
    db.add(domain)
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await db.flush()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return domain, token


# 业务意图：校验域名所有权证明。
async def verify_domain(domain: EnterpriseBrandDomain, *, token: str, verifier_proof: str) -> None:
    """校验域名所有权证明。

    调用方：POST .../brand-domains/{id}/verify。
    先比对 token 哈希，再用 BRAND_DOMAIN_VERIFIER_SECRET 对 host:method:token 做 HMAC。
    验证成功后失效该 host 的公开品牌缓存。
    """
    # 根据 hashlib.sha256(token.encode()).hexdigest() != domain.verification_token_hash 选择对应业务分支。
    if hashlib.sha256(token.encode()).hexdigest() != domain.verification_token_hash:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BrandingError("BRAND_DOMAIN_NOT_VERIFIED", 409)
    # 准备 secret，作为当前流程的中间状态或输出数据。
    secret = settings.BRAND_DOMAIN_VERIFIER_SECRET
    # 根据 not secret 选择对应业务分支。
    if not secret:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BrandingError("BRAND_DOMAIN_VERIFIER_UNAVAILABLE", 503)
    # 调用 encode 获取 payload，供后续业务分支继续处理。
    payload = f"{domain.host}:{domain.verification_method}:{token}".encode()
    # 调用 hexdigest 获取 expected，供后续业务分支继续处理。
    expected = hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()
    # 根据 not hmac.compare_digest(expected, verifier_proof) 选择对应业务分支。
    if not hmac.compare_digest(expected, verifier_proof):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BrandingError("BRAND_DOMAIN_NOT_VERIFIED", 409)
    # 准备 domain.status，作为当前流程的中间状态或输出数据。
    domain.status = "verified"
    # 调用 utc_now 获取 domain.verified_at，供后续业务分支继续处理。
    domain.verified_at = utc_now()
    # 调用 invalidate_brand_cache 完成当前阶段的外部交互或状态处理。


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "DEFAULT_BRAND",
    "OBJECT_STORE",
    "BrandingError",
    "create_domain",
    "enterprise_profile",
    "list_versions",
    "management_snapshot",
    "platform_profile",
    "publish_draft",
    "resolve_public_brand",
    "restore_default",
    "retire_asset",
    "rollback_brand",
    "save_draft",
    "upload_asset",
    "verify_domain",
]
