"""Export or verify the deterministic BE-08 frontend OpenAPI contract."""

# 模块说明：实现 freeze_openapi 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 argparse 依赖，使 freeze_openapi 使用标准接口完成其职责
import argparse

# 装配 hashlib 依赖，使 freeze_openapi 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 freeze_openapi 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 freeze_openapi 使用标准接口完成其职责
from pathlib import Path

# 装配 sys 依赖，使 freeze_openapi 使用标准接口完成其职责
import sys

# 装配 Any 依赖，使 freeze_openapi 使用标准接口完成其职责
from typing import Any


# 准备 ROOT，作为当前流程的中间状态或输出数据。
ROOT = Path(__file__).resolve().parents[1]
# 根据 str(ROOT) not in sys.path 选择对应业务分支。
if str(ROOT) not in sys.path:
    # 调用 insert 完成当前阶段的外部交互或状态处理。
    sys.path.insert(0, str(ROOT))
# 准备 DEFAULT_CONTRACT，作为当前流程的中间状态或输出数据。
DEFAULT_CONTRACT = ROOT / "docs" / "openapi" / "quota_eq_backend_openapi.json"


# 业务意图：为维护工具提供 方法 canonical_bytes 的输入处理、校验或结果生成。
def canonical_bytes(schema: dict[str, Any]) -> bytes:
    """为维护工具提供 方法 canonical_bytes 的输入处理、校验或结果生成。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return (json.dumps(schema, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


# 业务意图：为维护工具提供 方法 contract_bytes 的输入处理、校验或结果生成。
def contract_bytes() -> bytes:
    """为维护工具提供 方法 contract_bytes 的输入处理、校验或结果生成。"""

    # 复用共享边界 tools.http_contract，避免在本模块复制其规则
    from tools.http_contract import full_schema

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return canonical_bytes(full_schema())


# 业务意图：校验 方法 checksum 负责的输入或发布约束，并在不满足时报告失败。
def checksum(payload: bytes) -> str:
    """校验 方法 checksum 负责的输入或发布约束，并在不满足时报告失败。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return hashlib.sha256(payload).hexdigest()


# 业务意图：为维护工具提供 方法 sidecar_path 的输入处理、校验或结果生成。
def sidecar_path(contract: Path) -> Path:
    """为维护工具提供 方法 sidecar_path 的输入处理、校验或结果生成。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return contract.with_suffix(contract.suffix + ".sha256")


# 业务意图：按 方法 export 的工具约定输出或保存校验结果。
def export(contract: Path) -> str:
    """按 方法 export 的工具约定输出或保存校验结果。"""
    # 调用 contract_bytes 获取 payload，供后续业务分支继续处理。
    payload = contract_bytes()
    # 调用 checksum 获取 digest，供后续业务分支继续处理。
    digest = checksum(payload)
    # 调用 mkdir 完成当前阶段的外部交互或状态处理。
    contract.parent.mkdir(parents=True, exist_ok=True)
    # 调用 write_bytes 完成当前阶段的外部交互或状态处理。
    contract.write_bytes(payload)
    # 调用 write_text 完成当前阶段的外部交互或状态处理。
    sidecar_path(contract).write_text(f"{digest}  {contract.name}\n", encoding="ascii")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return digest


# 业务意图：为维护工具提供 方法 verify 的输入处理、校验或结果生成。
def verify(contract: Path) -> str:
    """为维护工具提供 方法 verify 的输入处理、校验或结果生成。"""
    # 根据 not contract.is_file() 选择对应业务分支。
    if not contract.is_file():
        # 显式终止当前流程并向上层传递可识别的错误。
        raise SystemExit(f"OpenAPI contract is missing: {contract}")
    # 调用 contract_bytes 获取 expected，供后续业务分支继续处理。
    expected = contract_bytes()
    # Git may check out text as CRLF on Windows; hash the canonical LF bytes.
    actual = contract.read_bytes().replace(b"\r\n", b"\n")
    # 根据 actual != expected 选择对应业务分支。
    if actual != expected:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise SystemExit("OpenAPI contract drift detected; run tools/freeze_openapi.py export")
    # 调用 checksum 获取 digest，供后续业务分支继续处理。
    digest = checksum(actual)
    # 调用 sidecar_path 获取 sidecar，供后续业务分支继续处理。
    sidecar = sidecar_path(contract)
    # 准备 expected_sidecar，作为当前流程的中间状态或输出数据。
    expected_sidecar = f"{digest}  {contract.name}\n"
    # 根据 not sidecar.is_file() or sidecar.read_text(encoding='ascii') != expected_sidecar 选择对应业务分支。
    if not sidecar.is_file() or sidecar.read_text(encoding="ascii") != expected_sidecar:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise SystemExit("OpenAPI checksum sidecar is missing or invalid")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return digest


# 业务意图：执行 方法 main 对应的维护工具入口，处理输入并报告结果。
def main() -> None:
    """执行 方法 main 对应的维护工具入口，处理输入并报告结果。"""
    # 调用 ArgumentParser 获取 parser，供后续业务分支继续处理。
    parser = argparse.ArgumentParser(description=__doc__)
    # 调用 add_argument 完成当前阶段的外部交互或状态处理。
    parser.add_argument("command", choices=("export", "check"))
    # 调用 add_argument 完成当前阶段的外部交互或状态处理。
    parser.add_argument("--output", type=Path, default=DEFAULT_CONTRACT)
    # 调用 parse_args 获取 args，供后续业务分支继续处理。
    args = parser.parse_args()
    # 调用 resolve 获取 contract，供后续业务分支继续处理。
    contract = args.output.resolve()
    # 准备 digest，作为当前流程的中间状态或输出数据。
    digest = export(contract) if args.command == "export" else verify(contract)
    # 调用 print 完成当前阶段的外部交互或状态处理。
    print(f"OpenAPI contract {args.command}: {contract}")
    # 调用 print 完成当前阶段的外部交互或状态处理。
    print(f"sha256={digest}")


# 根据 __name__ == '__main__' 选择对应业务分支。
if __name__ == "__main__":
    # 调用 main 完成当前阶段的外部交互或状态处理。
    main()
