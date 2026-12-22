"""覆盖测试模块 test openapi contract 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_openapi_contract 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 json 依赖，使 test_openapi_contract 使用标准接口完成其职责
import json

# 装配 pytest 依赖，使 test_openapi_contract 使用标准接口完成其职责
import pytest

# 复用真实实现 tools.freeze_openapi，避免在本模块复制其规则
from tools.freeze_openapi import DEFAULT_CONTRACT, checksum, export, sidecar_path, verify


# 业务意图：验证 方法 test_openapi_contract_export_is_deterministic_and_self_verified 覆盖的业务场景、约束条件和异常边界。
def test_openapi_contract_export_is_deterministic_and_self_verified(tmp_path) -> None:
    """验证 方法 test_openapi_contract_export_is_deterministic_and_self_verified 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 target，作为当前流程的中间状态或输出数据。
    target = tmp_path / "openapi.json"
    # 调用 export 获取 first，供后续业务分支继续处理。
    first = export(target)
    # 调用 read_bytes 获取 first_payload，供后续业务分支继续处理。
    first_payload = target.read_bytes()
    # 调用 export 获取 second，供后续业务分支继续处理。
    second = export(target)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert first == second == checksum(first_payload)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert target.read_bytes() == first_payload
    # 保证内部不变量成立，避免无效状态继续传播。
    assert json.loads(first_payload)["openapi"].startswith("3.")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert verify(target) == first
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sidecar_path(target).read_text(encoding="ascii") == f"{first}  openapi.json\n"


# 业务意图：验证 方法 test_openapi_contract_check_accepts_windows_checkout_line_endings 覆盖的业务场景、约束条件和异常边界。
def test_openapi_contract_check_accepts_windows_checkout_line_endings(tmp_path) -> None:
    """验证 方法 test_openapi_contract_check_accepts_windows_checkout_line_endings 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 target，作为当前流程的中间状态或输出数据。
    target = tmp_path / "openapi.json"
    # 调用 export 获取 digest，供后续业务分支继续处理。
    digest = export(target)
    # 调用 write_bytes 完成当前阶段的外部交互或状态处理。
    target.write_bytes(target.read_bytes().replace(b"\n", b"\r\n"))
    # 调用 sidecar_path 获取 sidecar，供后续业务分支继续处理。
    sidecar = sidecar_path(target)
    # 调用 write_bytes 完成当前阶段的外部交互或状态处理。
    sidecar.write_bytes(sidecar.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))

    # 保证内部不变量成立，避免无效状态继续传播。
    assert verify(target) == digest


# 业务意图：验证 方法 test_openapi_contract_check_fails_closed_on_schema_or_checksum_drift 覆盖的业务场景、约束条件和异常边界。
def test_openapi_contract_check_fails_closed_on_schema_or_checksum_drift(tmp_path) -> None:
    """验证 方法 test_openapi_contract_check_fails_closed_on_schema_or_checksum_drift 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 target，作为当前流程的中间状态或输出数据。
    target = tmp_path / "openapi.json"
    # 调用 export 完成当前阶段的外部交互或状态处理。
    export(target)
    # 调用 write_text 完成当前阶段的外部交互或状态处理。
    target.write_text("{}\n", encoding="utf-8")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(SystemExit, match="drift"):
        # 调用 verify 完成当前阶段的外部交互或状态处理。
        verify(target)

    # 调用 export 完成当前阶段的外部交互或状态处理。
    export(target)
    # 调用 write_text 完成当前阶段的外部交互或状态处理。
    sidecar_path(target).write_text("invalid\n", encoding="ascii")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(SystemExit, match="checksum"):
        # 调用 verify 完成当前阶段的外部交互或状态处理。
        verify(target)


def test_separate_roles_preserve_the_frozen_public_contract() -> None:
    """A management-only import must not silently drop model or audit operations from the release contract."""

    # 复用真实实现 tools.http_contract，避免在本模块复制其规则
    from tools.http_contract import collect_role_contracts

    # 按此处筛选与映射规则准备 roles，限定后续处理的数据范围
    roles = {item["role"]: item["schema"]["paths"] for item in collect_role_contracts()}
    # 核对 set、roles 满足 separate_roles_preserve_the_frozen_public_contract 的预期契约
    assert set(roles) == {"management", "gateway", "audit"}
    # 核对 roles 满足 separate_roles_preserve_the_frozen_public_contract 的预期契约
    assert "/v1/chat/completions" in roles["gateway"]
    # 核对 roles 满足 separate_roles_preserve_the_frozen_public_contract 的预期契约
    assert "/v1/chat/completions" not in roles["management"]
    # 核对 roles 满足 separate_roles_preserve_the_frozen_public_contract 的预期契约
    assert "/api/v1/request-audit" in roles["audit"]
    # 核对 roles 满足 separate_roles_preserve_the_frozen_public_contract 的预期契约
    assert "/api/v1/request-audit" not in roles["management"]
    # 核对 verify、DEFAULT_CONTRACT、checksum、DEFAULT_CONTRACT.read_bytes 满足 separate_roles_preserve_the_frozen_public_cont…
    assert verify(DEFAULT_CONTRACT) == checksum(DEFAULT_CONTRACT.read_bytes())


# 验证 conflicting_role_definitions_cannot_be_silently_merged 场景，使用独立测试输入和断言
def test_conflicting_role_definitions_cannot_be_silently_merged(monkeypatch) -> None:

    # 装配 http_contract 依赖，使 test_conflicting_role_definitions_cannot_be_silently_merged 使用标准接口完成其职责
    from tools import http_contract

    # 为 conflicting_role_definitions_cannot_be_silently_merged 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(http_contract, "collect_role_contracts", lambda directory: (
        {"schema": {"paths": {"/health": {"get": {"summary": "first"}}}}},
        {"schema": {"paths": {"/health": {"get": {"summary": "different"}}}}},
    ))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 conflicting_role_definitions_cannot_be_silently_merged 通过
    with pytest.raises(ValueError, match="contract conflicts"):
        # 调用 http_contract.full_schema 完成 test_conflicting_role_definitions_cannot_be_silently_merged 此阶段的边界操作
        http_contract.full_schema()
