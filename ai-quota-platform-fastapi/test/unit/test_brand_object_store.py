"""品牌对象写入失败清理与并发隔离回归测试。"""

# 标准库用于模拟磁盘满、并发写入和临时文件路径。
import asyncio

# 装配 errno 依赖，使 test_brand_object_store 使用标准接口完成其职责
import errno

# 装配 Path 依赖，使 test_brand_object_store 使用标准接口完成其职责
from pathlib import Path

# 装配 Barrier 依赖，使 test_brand_object_store 使用标准接口完成其职责
from threading import Barrier

# 装配 Any 依赖，使 test_brand_object_store 使用标准接口完成其职责
from typing import Any

# 测试仅访问 pytest 私有目录，不接触用户对象库。
import pytest

# 直接验证生产对象库适配器，避免内存替身掩盖磁盘故障。
from app.domains.platform.services import branding


# 写入和原子替换均可能失败，清理本身失败时也必须保留原始异常。
@pytest.mark.parametrize("failure_stage", ["write", "replace"])
@pytest.mark.parametrize("cleanup_fails", [False, True])
async def test_failed_put_preserves_original_object_and_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure_stage: str, cleanup_fails: bool
) -> None:
    """模拟半文件及替换失败，验证清理范围和原始异常身份。"""
    # 已发布对象和其他写入的临时文件不得受本次失败影响。
    store = branding.BrandObjectStore()
    # 为 failed_put_preserves_original_object_and_error 准备 store.root 场景数据
    store.root = tmp_path
    # 为 failed_put_preserves_original_object_and_error 准备 target 场景数据
    target = tmp_path / "logo.png"
    # 通过 target.write_bytes 交付 test_failed_put_preserves_original_object_and_error 的输出，使调用方或后续步骤取得结果
    target.write_bytes(b"published")
    # 为 failed_put_preserves_original_object_and_error 准备 other_temporary 场景数据
    other_temporary = tmp_path / "logo.png.tmp"
    # 通过 other_temporary.write_bytes 交付 test_failed_put_preserves_original_object_and_error 的输出，使调用方或后续步骤取得结果
    other_temporary.write_bytes(b"other-upload")
    # 为 failed_put_preserves_original_object_and_error 准备 original_error 场景数据
    original_error = OSError(errno.ENOSPC, "disk full")
    # 为 failed_put_preserves_original_object_and_error 准备 create_temporary 场景数据
    create_temporary = branding.NamedTemporaryFile
    # 为 failed_put_preserves_original_object_and_error 准备 created 场景数据
    created: list[Path] = []

    # 保留真实文件写入，只在指定阶段注入磁盘故障。
    def failing_temporary(*args: Any, **kwargs: Any) -> Any:
        """记录当前上传专属路径，并模拟写入部分数据后失败。"""
        # 工厂仍创建真实文件，使 finally 清理经过实际文件系统。
        temporary = create_temporary(*args, **kwargs)
        # 通过 created.append 维护 failing_temporary 的阶段集合，使后续成员处理基于最新状态
        created.append(Path(temporary.name))
        # 为 failing_temporary 准备 original_write 场景数据
        original_write = temporary.write

        # 半文件必须确实存在，避免只验证无副作用的异常替身。
        def partial_write(content: bytes) -> int:
            """写入并刷新部分数据后抛出原始磁盘异常。"""
            # 刷新使模拟失败具有真实的残留文件内容。
            original_write(content[:3])
            # 调用 temporary.flush 执行其约定操作
            temporary.flush()
            # 终止 partial_write 此条失败路径，将异常交给调用方决定后续处理
            raise original_error

        # 仅写入故障场景替换句柄方法，替换故障仍完整写入。
        if failure_stage == "write":
            # 为 failing_temporary 准备 temporary.write 场景数据
            temporary.write = partial_write
        # 上层继续使用真实上下文管理器关闭文件句柄。
        return temporary

    # 替换失败发生在完整写入后，已有对象必须保持原内容。
    def fail_replace(source: Path, destination: Path) -> Path:
        """校验故障前的完整临时文件，再注入替换失败。"""
        # 确认不是提前失败掩盖写入后的清理分支。
        assert source.read_bytes() == b"replacement"
        # 核对 destination、target 满足 fail_replace 的预期契约
        assert destination == target
        # 终止 fail_replace 此条失败路径，将异常交给调用方决定后续处理
        raise original_error

    # 清理失败不能把磁盘满改报为权限错误。
    def fail_unlink(path: Path, missing_ok: bool = False) -> None:
        """只允许清理本次创建的文件，并模拟无删除权限。"""
        # 防止错误清理最终对象或另一个上传的临时文件。
        assert path in created
        # 终止 fail_unlink 此条失败路径，将异常交给调用方决定后续处理
        raise PermissionError("cleanup denied")

    # 将故障局限于本次 put，退出后恢复全局 Path 行为。
    with monkeypatch.context() as patch:
        # 所有场景记录真实的临时文件所有权。
        patch.setattr(branding, "NamedTemporaryFile", failing_temporary)
        # 根据参数分别覆盖写入、替换与清理失败路径。
        if failure_stage == "replace":
            # 为 failed_put_preserves_original_object_and_error 替换此处依赖，使测试输入和外部副作用可控
            patch.setattr(Path, "replace", fail_replace)
        # 依据 cleanup_fails 区分处理路径，保证 test_failed_put_preserves_original_object_and_error 只执行适用分支
        if cleanup_fails:
            # 为 failed_put_preserves_original_object_and_error 替换此处依赖，使测试输入和外部副作用可控
            patch.setattr(Path, "unlink", fail_unlink)
        # 必须传递同一异常实例，避免清理异常掩盖根因。
        with pytest.raises(OSError) as caught:
            # 等待 store.put 完成 test_failed_put_preserves_original_object_and_error 此阶段的边界操作
            await store.put("logo.png", b"replacement")
        # 核对 caught.value、original_error 满足 failed_put_preserves_original_object_and_error 的预期契约
        assert caught.value is original_error

    # 失败不能破坏已发布对象，也不能触碰其他上传的路径。
    assert target.read_bytes() == b"published"
    # 核对 other_temporary.read_bytes 满足 failed_put_preserves_original_object_and_error 的预期契约
    assert other_temporary.read_bytes() == b"other-upload"
    # 核对 len、created 满足 failed_put_preserves_original_object_and_error 的预期契约
    assert len(created) == 1
    # 核对 cleanup_fails、created[索引].exists、created 满足 failed_put_preserves_original_object_and_error 的预期契约
    assert created[0].exists() is cleanup_fails


# 在替换点同步两个工作线程，保证测试实际覆盖同键写入重叠。
async def test_concurrent_put_uses_independent_temporary_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """同键并发上传应各自完整发布且无临时文件残留。"""
    # 私有对象库允许直接核对最终文件及所有残留文件。
    store = branding.BrandObjectStore()
    # 为 concurrent_put_uses_independent_temporary_files 准备 store.root 场景数据
    store.root = tmp_path
    # 为 concurrent_put_uses_independent_temporary_files 准备 barrier 场景数据
    barrier = Barrier(2)
    # 为 concurrent_put_uses_independent_temporary_files 准备 replace 场景数据
    replace = Path.replace
    # 为 concurrent_put_uses_independent_temporary_files 准备 sources 场景数据
    sources: list[Path] = []
    # 为 concurrent_put_uses_independent_temporary_files 准备 payloads 场景数据
    payloads = [b"first" * 1024, b"second" * 1024]

    # 两个临时文件都完成写入后再竞争原子替换。
    def overlapping_replace(source: Path, destination: Path) -> Path:
        """让两个写入同时到达发布阶段。"""
        # 独立路径必须承载完整内容，不能共享或截断同一个临时文件。
        sources.append(source)
        # 调用 barrier.wait 完成 overlapping_replace 此阶段的边界操作
        barrier.wait(timeout=10)
        # 核对 payloads、source.read_bytes 满足 overlapping_replace 的预期契约
        assert source.read_bytes() in payloads
        # 将 replace、source、destination 交还调用方，作为 overlapping_replace 的处理结果
        return replace(source, destination)

    # 真实线程与真实文件系统验证最后完成的完整写入获胜。
    monkeypatch.setattr(Path, "replace", overlapping_replace)
    # 等待 asyncio.gather 完成 test_concurrent_put_uses_independent_temporary_files 此阶段的边界操作
    await asyncio.gather(*(store.put("logo.png", payload) for payload in payloads))
    # 核对 len、set、sources 满足 concurrent_put_uses_independent_temporary_files 的预期契约
    assert len(set(sources)) == 2
    # 核对 payloads、store.get 满足 concurrent_put_uses_independent_temporary_files 的预期契约
    assert await store.get("logo.png") in payloads
    # 核对 list、tmp_path.iterdir 满足 concurrent_put_uses_independent_temporary_files 的预期契约
    assert list(tmp_path.iterdir()) == [tmp_path / "logo.png"]
