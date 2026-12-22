"""ENTERPRISE-BRANDING-V2 focused safety and contract tests."""

# 模块说明：实现 test_enterprise_branding 的职责、边界和可观察行为。

# 装配 hashlib 依赖，使 test_enterprise_branding 使用标准接口完成其职责
import hashlib

# 装配 hmac 依赖，使 test_enterprise_branding 使用标准接口完成其职责
import hmac

# 装配 io 依赖，使 test_enterprise_branding 使用标准接口完成其职责
import io
import struct
import zlib

import png
import pytest
import pyvips

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.domains.platform.models.branding，避免在本模块复制其规则
from app.domains.platform.models.branding import BrandProfile, EnterpriseBrandDomain

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import branding

# 复用真实实现 app.domains.platform.services.branding，避免在本模块复制其规则
from app.domains.platform.services.branding import BrandingError

# 复用真实实现 app.main，避免在本模块复制其规则
from app.main import app

# 复用真实实现 tools.render_schema，避免在本模块复制其规则
from tools.render_schema import target_metadata


# 业务意图：封装测试场景使用的类型 FakeSession 状态、数据或协议替身。
class FakeSession:
    """封装测试场景使用的类型 FakeSession 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.added，作为当前流程的中间状态或输出数据。
        self.added = []

    # 业务意图：为测试场景构造 方法 add 所需的输入、状态或替身。
    def add(self, value) -> None:
        """为测试场景构造 方法 add 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.added.append(value)

    # 业务意图：为测试场景构造 方法 flush 所需的输入、状态或替身。
    async def flush(self) -> None:
        """为测试场景构造 方法 flush 所需的输入、状态或替身。"""
        # 遍历 enumerate(self.added, 1)，逐项执行当前集合的处理逻辑。
        for index, value in enumerate(self.added, 1):
            # 根据 getattr(value, 'id', None) is None 选择对应业务分支。
            if getattr(value, "id", None) is None:
                # 准备 value.id，作为当前流程的中间状态或输出数据。
                value.id = index


# 业务意图：封装测试场景使用的类型 MemoryObjectStore 状态、数据或协议替身。
class MemoryObjectStore:
    """封装测试场景使用的类型 MemoryObjectStore 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.objects，作为当前流程的中间状态或输出数据。
        self.objects = {}

    # 业务意图：为测试场景构造 方法 put 所需的输入、状态或替身。
    async def put(self, key: str, content: bytes) -> None:
        """为测试场景构造 方法 put 所需的输入、状态或替身。"""
        # 准备 self.objects[key]，作为当前流程的中间状态或输出数据。
        self.objects[key] = content


# 业务意图：为测试场景构造 方法 png_bytes 所需的输入、状态或替身。
def png_bytes(size=(128, 128)) -> bytes:
    """为测试场景构造 方法 png_bytes 所需的输入、状态或替身。"""
    output = io.BytesIO()
    width, height = size
    png.Writer(width, height, greyscale=False, alpha=True).write(output, [[36, 87, 214, 255] * width] * height)
    return output.getvalue()


def oriented_image(size: tuple[int, int], orientation: int, suffix: str = ".jpg") -> bytes:
    """A two-color fixture makes rotation of actual pixels observable."""
    width, height = size
    half = pyvips.Image.black(width // 2, height)
    raster = half.new_from_image([220, 40, 20]).join(half.new_from_image([20, 40, 220]), "horizontal")
    raster = raster.copy(interpretation="srgb")
    raster.set_type(pyvips.GValue.gint_type, "orientation", orientation)
    return raster.write_to_buffer(suffix)


# 业务意图：验证 方法 test_branding_schema_replaces_legacy_table 覆盖的业务场景、约束条件和异常边界。
def test_branding_schema_replaces_legacy_table() -> None:
    """验证 方法 test_branding_schema_replaces_legacy_table 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 target_metadata 获取 metadata，供后续业务分支继续处理。
    metadata = target_metadata()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "brand_configs" not in metadata.tables
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "brand_profiles",
        "brand_profile_versions",
        "brand_assets",
        "enterprise_brand_domains",
    }.issubset(metadata.tables)


# 业务意图：验证 方法 test_branding_routes_cover_public_and_management_contracts 覆盖的业务场景、约束条件和异常边界。
def test_branding_routes_cover_public_and_management_contracts() -> None:
    """验证 方法 test_branding_routes_cover_public_and_management_contracts 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 set 获取 paths，供后续业务分支继续处理。
    paths = set(app.openapi()["paths"])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "/api/v1/public/branding" in paths
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "/api/v1/public/branding/{brand_slug}" in paths
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "/api/v1/branding/current" in paths
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "/api/v1/enterprise/branding/publish" in paths
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "/api/v1/platform/branding/publish" in paths
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "/api/v1/enterprises/{enterprise_id}/brand-domains/{domain_id}/verify" in paths
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "/api/v1/enterprise/brand" not in paths
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "/api/v1/brand-settings" not in paths


# 业务意图：验证 方法 test_host_normalization_is_stable_and_rejects_invalid_idna 覆盖的业务场景、约束条件和异常边界。
def test_host_normalization_is_stable_and_rejects_invalid_idna() -> None:
    """验证 方法 test_host_normalization_is_stable_and_rejects_invalid_idna 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert branding.normalize_host("Example.COM:443") == "example.com"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert branding.normalize_host("例子.测试") == "xn--fsqu00a.xn--0zwm56d"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(BrandingError):
        # 调用 normalize_host 完成当前阶段的外部交互或状态处理。
        branding.normalize_host("\ud800.example")


# 业务意图：验证 方法 test_list_versions_returns_empty_when_profile_is_not_initialized 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_list_versions_returns_empty_when_profile_is_not_initialized() -> None:
    """验证 方法 test_list_versions_returns_empty_when_profile_is_not_initialized 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 list_versions 获取 result，供后续业务分支继续处理。
    result = await branding.list_versions(FakeSession(), None, page=1, per_page=20)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result == {"items": [], "page": 1, "per_page": 20, "total": 0}


# 业务意图：验证 方法 test_asset_upload_decodes_reencodes_and_uses_content_addressing 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_asset_upload_decodes_reencodes_and_uses_content_addressing(monkeypatch) -> None:
    """验证 方法 test_asset_upload_decodes_reencodes_and_uses_content_addressing 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 MemoryObjectStore 获取 store，供后续业务分支继续处理。
    store = MemoryObjectStore()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(branding, "OBJECT_STORE", store)
    # 调用 FakeSession 获取 session，供后续业务分支继续处理。
    session = FakeSession()
    # 调用 BrandProfile 获取 profile，供后续业务分支继续处理。
    profile = BrandProfile(id=7, scope_type="enterprise", enterprise_id=12, scope_key="enterprise:12")
    # 调用 upload_asset 获取 asset，供后续业务分支继续处理。
    asset = await branding.upload_asset(
        session,
        profile,
        asset_type="logo",
        content=png_bytes(),
        claimed_mime="image/png",
        user_id=9,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert asset.scope_key == "enterprise:12"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert asset.mime_type == "image/png"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert asset.width == 128 and asset.height == 128
    # 保证内部不变量成立，避免无效状态继续传播。
    assert asset.sha256 in asset.storage_key
    # 保证内部不变量成立，避免无效状态继续传播。
    assert store.objects[asset.storage_key].startswith(b"\x89PNG")


# 业务意图：验证 方法 test_asset_upload_rejects_svg_mime_spoofing_and_corruption 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("content", "mime"),
    [
        (b'<svg xmlns="http://www.w3.org/2000/svg"><script/></svg>', "image/png"),
        (png_bytes(), "image/jpeg"),
        (b"not-an-image", "image/png"),
    ],
)
async def test_asset_upload_rejects_svg_mime_spoofing_and_corruption(content, mime) -> None:
    """验证 方法 test_asset_upload_rejects_svg_mime_spoofing_and_corruption 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 BrandProfile 获取 profile，供后续业务分支继续处理。
    profile = BrandProfile(id=7, scope_type="enterprise", enterprise_id=12, scope_key="enterprise:12")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(BrandingError, match="BRAND_ASSET_INVALID"):
        # 调用 upload_asset 完成当前阶段的外部交互或状态处理。
        await branding.upload_asset(
            FakeSession(),
            profile,
            asset_type="logo",
            content=content,
            claimed_mime=mime,
            user_id=9,
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("asset_type", "size", "orientation", "expected_size", "expected_format"),
    [
        ("logo", (256, 128), 6, (128, 256), "PNG"),
        ("login_background", (1280, 720), 3, (1280, 720), "WEBP"),
    ],
)
async def test_asset_upload_applies_exif_orientation_and_reencodes(
    monkeypatch, asset_type, size, orientation, expected_size, expected_format
) -> None:
    """普通 JPEG 经真实上传流程转正并输出 PNG/WEBP，不保留方向标签。"""
    # 为 asset_upload_applies_exif_orientation_and_reencodes 准备 store 场景数据
    store = MemoryObjectStore()
    # 为 asset_upload_applies_exif_orientation_and_reencodes 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(branding, "OBJECT_STORE", store)
    original = oriented_image(size, orientation)
    session = FakeSession()
    # 为 asset_upload_applies_exif_orientation_and_reencodes 准备 profile 场景数据
    profile = BrandProfile(id=7, scope_type="enterprise", enterprise_id=12, scope_key="enterprise:12")

    # 为 asset_upload_applies_exif_orientation_and_reencodes 准备 asset 场景数据
    asset = await branding.upload_asset(
        session,
        profile,
        asset_type=asset_type,
        content=original,
        claimed_mime="image/jpeg",
        user_id=9,
    )

    # 为 asset_upload_applies_exif_orientation_and_reencodes 准备 encoded 场景数据
    encoded = store.objects[asset.storage_key]
    # 核对 asset、session.added 满足 asset_upload_applies_exif_orientation_and_reencodes 的预期契约
    assert asset in session.added
    # 核对 asset.mime_type、expected_format.lower 满足 asset_upload_applies_exif_orientation_and_reencodes 的预期契约
    assert asset.mime_type == f"image/{expected_format.lower()}"
    # 核对 asset.sha256、hashlib.sha256(…).hexdigest、hashlib.sha256、encoded 满足 asset_upload_applies_exif_orientation_and_r…
    assert asset.sha256 == hashlib.sha256(encoded).hexdigest()
    if expected_format == "PNG":
        assert encoded.startswith(b"\x89PNG")
        result = pyvips.Image.pngload_buffer(encoded)
    else:
        assert encoded[8:12] == b"WEBP"
        result = pyvips.Image.webpload_buffer(encoded)
        assert not result.hasalpha()
    assert (result.width, result.height) == expected_size
    assert not result.get_typeof("orientation") and not result.get_typeof("exif-data")
    red_point = (
        (expected_size[0] // 2, expected_size[1] // 4)
        if orientation == 6
        else (expected_size[0] * 3 // 4, expected_size[1] // 2)
    )
    red, _, blue, *_ = result.getpoint(*red_point)
    assert red > blue + 100


@pytest.mark.asyncio
async def test_asset_upload_preserves_logo_alpha(monkeypatch) -> None:
    """PNG 规范化保留透明和半透明像素，避免升级后出现不透明底色。"""
    # 为 asset_upload_preserves_logo_alpha 准备 store 场景数据
    store = MemoryObjectStore()
    # 为 asset_upload_preserves_logo_alpha 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(branding, "OBJECT_STORE", store)
    original = io.BytesIO()
    rows = [[36, 87, 214, 0] * 128 for _ in range(128)]
    rows[64][64 * 4 + 3] = 128
    png.Writer(128, 128, greyscale=False, alpha=True).write(original, rows)
    profile = BrandProfile(id=7, scope_type="enterprise", enterprise_id=12, scope_key="enterprise:12")
    # 为 asset_upload_preserves_logo_alpha 准备 asset 场景数据
    asset = await branding.upload_asset(
        FakeSession(),
        profile,
        asset_type="logo",
        content=original.getvalue(),
        claimed_mime="image/png",
        user_id=9,
    )
    width, height, pixels, info = png.Reader(bytes=store.objects[asset.storage_key]).read()
    assert (width, height) == (128, 128) and info["alpha"] and info["planes"] == 4
    rows = list(pixels)
    assert rows[0][3] == 0
    assert tuple(rows[64][64 * 4 : 65 * 4]) == (36, 87, 214, 128)


@pytest.mark.asyncio
@pytest.mark.parametrize(("size", "accepted"), [((32, 32), True), ((64, 32), False), ((16, 16), False)])
async def test_asset_upload_enforces_favicon_shape_before_persistence(monkeypatch, size, accepted) -> None:
    """最小合法方形图标可存储，非方形和低于最小尺寸的普通图片拒绝落库。"""
    # 为 asset_upload_enforces_favicon_shape_before_persistence 准备 store 场景数据
    store = MemoryObjectStore()
    # 为 asset_upload_enforces_favicon_shape_before_persistence 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(branding, "OBJECT_STORE", store)
    # 为 asset_upload_enforces_favicon_shape_before_persistence 准备 session 场景数据
    session = FakeSession()
    # 为 asset_upload_enforces_favicon_shape_before_persistence 准备 profile 场景数据
    profile = BrandProfile(id=7, scope_type="enterprise", enterprise_id=12, scope_key="enterprise:12")
    # 依据 accepted 区分处理路径，保证 test_asset_upload_enforces_favicon_shape_before_persistence 只执行适用分支
    if not accepted:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 asset_upload_enforces_favicon_shape_before_persistence 通过
        with pytest.raises(BrandingError, match="BRAND_ASSET_INVALID"):
            # 等待 branding.upload_asset 完成 test_asset_upload_enforces_favicon_shape_before_persistence 此阶段的边界操作
            await branding.upload_asset(
                session,
                profile,
                asset_type="favicon",
                content=png_bytes(size),
                claimed_mime="image/png",
                user_id=9,
            )
        # 核对 store.objects 满足 asset_upload_enforces_favicon_shape_before_persistence 的预期契约
        assert not store.objects
        # 核对 session.added 满足 asset_upload_enforces_favicon_shape_before_persistence 的预期契约
        assert not session.added
        # 在 test_asset_upload_enforces_favicon_shape_before_persistence 此路径结束处理，避免落入后续不适用的操作
        return
    # 为 asset_upload_enforces_favicon_shape_before_persistence 准备 asset 场景数据
    asset = await branding.upload_asset(
        session,
        profile,
        asset_type="favicon",
        content=png_bytes(size),
        claimed_mime="image/png",
        user_id=9,
    )
    # 核对 size、asset.width、asset.height 满足 asset_upload_enforces_favicon_shape_before_persistence 的预期契约
    assert (asset.width, asset.height) == size
    width, height, pixels, _ = png.Reader(bytes=store.objects[asset.storage_key]).read()
    assert (width, height) == size
    assert len(list(pixels)) == height


# 业务意图：验证 方法 test_domain_verification_requires_trusted_signed_proof 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_domain_verification_requires_trusted_signed_proof(monkeypatch) -> None:
    """验证 方法 test_domain_verification_requires_trusted_signed_proof 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(settings, "BRAND_DOMAIN_VERIFIER_SECRET", "test-verifier-secret")
    # 准备 token，作为当前流程的中间状态或输出数据。
    token = "challenge-token"
    # 调用 EnterpriseBrandDomain 获取 domain，供后续业务分支继续处理。
    domain = EnterpriseBrandDomain(
        id=3,
        enterprise_id=12,
        host="login.example.com",
        status="pending",
        verification_token_hash=hashlib.sha256(token.encode()).hexdigest(),
        verification_method="dns_txt",
        created_by=9,
    )
    # 调用 encode 获取 payload，供后续业务分支继续处理。
    payload = f"{domain.host}:{domain.verification_method}:{token}".encode()
    # 调用 hexdigest 获取 proof，供后续业务分支继续处理。
    proof = hmac.new(b"test-verifier-secret", payload, hashlib.sha256).hexdigest()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(branding, "invalidate_brand_cache", lambda **_kwargs: _async_none())
    # 调用 verify_domain 完成当前阶段的外部交互或状态处理。
    await branding.verify_domain(domain, token=token, verifier_proof=proof)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert domain.status == "verified"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(BrandingError):
        # 调用 verify_domain 完成当前阶段的外部交互或状态处理。
        await branding.verify_domain(domain, token=token, verifier_proof="bad-proof")


# 业务意图：为测试场景构造 方法 _async_none 所需的输入、状态或替身。
async def _async_none() -> None:
    """为测试场景构造 方法 _async_none 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return None


@pytest.mark.asyncio
async def test_asset_format_and_post_rotation_dimensions_are_checked_before_storage(monkeypatch):
    store = MemoryObjectStore()
    monkeypatch.setattr(branding, "OBJECT_STORE", store)
    session = FakeSession()
    profile = BrandProfile(id=7, scope_type="enterprise", enterprise_id=12, scope_key="enterprise:12")
    for content in (b"GIF89a", oriented_image((160, 64), 6)):
        with pytest.raises(BrandingError, match="BRAND_ASSET_INVALID"):
            await branding.upload_asset(
                session,
                profile,
                asset_type="logo",
                content=content,
                claimed_mime="application/octet-stream",
                user_id=9,
            )
    assert not session.added and not store.objects


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))


@pytest.mark.parametrize("suffix", [".png", ".webp"])
def test_normalize_static_inputs_and_strip_exif(suffix):
    original = oriented_image((256, 128), 6, suffix)
    encoded, mime, extension, width, height = branding._transcode_asset("logo", original, "application/octet-stream")
    assert (mime, extension, width, height) == ("image/png", "png", 128, 256)
    assert b"eXIf" not in [tag for tag, _ in png.Reader(bytes=encoded).chunks()]
    _, _, pixels, info = png.Reader(bytes=encoded).asRGBA8()
    assert info["alpha"]
    red, _, blue, alpha = list(pixels)[64][256:260]
    assert red > blue + 100 and alpha == 255


def test_reject_container_corruption_animation_and_non_whitelisted_codecs():
    plain = png_bytes()
    # The first 33 bytes contain the PNG signature and IHDR.
    animated = plain[:33] + _png_chunk(b"acTL", struct.pack(">II", 2, 0)) + plain[33:]
    corrupt = bytearray(plain)
    corrupt[29] ^= 1
    colored = pyvips.Image.black(128, 128).new_from_image([25, 80, 120]).copy(interpretation="srgb")
    webp = colored.webpsave_buffer()
    animated_webp = colored.join(255 - colored, "vertical").webpsave_buffer(page_height=128)
    assert b"ANIM" in animated_webp
    for bad in (
        bytes(corrupt),
        animated,
        plain[:-12],
        plain + b"trailing",
        animated_webp,
        webp[:-4],
        colored.jpegsave_buffer()[:24],
        b"II*\x00" + bytes(124),
    ):
        with pytest.raises(BrandingError, match="BRAND_ASSET_INVALID"):
            branding._transcode_asset("logo", bad, "application/octet-stream")
    assert branding._transcode_asset("favicon", webp, "image/webp")[1:] == ("image/png", "png", 128, 128)
    with pytest.raises(BrandingError, match="BRAND_ASSET_INVALID"):
        branding._transcode_asset("favicon", colored.jpegsave_buffer(), "image/jpeg")


def test_asset_enforces_pixel_input_and_reencoded_byte_limits(monkeypatch):
    image = png_bytes()
    bounds = branding.ASSET_LIMITS["logo"]
    for limit in ({"pixels": 128**2 - 1}, {"bytes": len(image) - 1}):
        monkeypatch.setitem(branding.ASSET_LIMITS, "logo", {**bounds, **limit})
        with pytest.raises(BrandingError, match="BRAND_ASSET_INVALID"):
            branding._transcode_asset("logo", image, "image/png")

    # A compact grayscale PNG becomes larger after normalization to RGBA.
    compact = io.BytesIO()
    png.Writer(128, 128, greyscale=True, bitdepth=1).write(compact, [[1] * 128] * 128)
    monkeypatch.setitem(branding.ASSET_LIMITS, "logo", {**bounds, "bytes": len(compact.getvalue())})
    with pytest.raises(BrandingError, match="BRAND_ASSET_INVALID"):
        branding._transcode_asset("logo", compact.getvalue(), "image/png")
