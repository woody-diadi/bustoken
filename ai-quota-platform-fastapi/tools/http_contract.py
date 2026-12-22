"""Collect the public contract from three isolated HTTP roles, without a combined application."""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 deepcopy 依赖，使 http_contract 使用标准接口完成其职责
from copy import deepcopy

# 装配 lru_cache 依赖，使 http_contract 使用标准接口完成其职责
from functools import lru_cache

# 装配 json 依赖，使 http_contract 使用标准接口完成其职责
import json

# 装配 os 依赖，使 http_contract 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 http_contract 使用标准接口完成其职责
from pathlib import Path

# 装配 subprocess 依赖，使 http_contract 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 http_contract 使用标准接口完成其职责
import sys

# 装配 tempfile 依赖，使 http_contract 使用标准接口完成其职责
import tempfile

# 装配 Any 依赖，使 http_contract 使用标准接口完成其职责
from typing import Any


# 保存 ROOT 的阶段状态，供 http_contract 后续判断与输出复用
ROOT = Path(__file__).resolve().parents[1]
# 为 http_contract 固定 HTTP_ROLES 的成员与顺序，后续处理以此集合为边界
HTTP_ROLES = ("management", "gateway", "audit")
# 固定 _COLLECT 的完整文本契约，避免处理时改变原有语法或占位符
_COLLECT = """import importlib,json,sys
from pathlib import Path
directory=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(directory))
role=sys.argv[2]
module=importlib.import_module('app.'+role)
assert Path(module.__file__).resolve().is_relative_to(directory)
from app.domains.platform.permission_catalog import _iter_api_routes
app=module.app
assert app.state.service_role==role
rows=[{'method':method,'path':route.path,'name':route.name}
      for route in _iter_api_routes(app.routes)
      for method in sorted(set(route.methods or ())-{'HEAD','OPTIONS'})]
rows.extend({'method':'','path':route.path,'name':getattr(route,'name','')}
            for route in app.routes if getattr(route,'path','')=='/uploads')
Path(sys.argv[3]).write_text(json.dumps({'role':role,'schema':app.openapi(),'routes':rows}),encoding='utf-8')
"""


@lru_cache(maxsize=4)
def collect_role_contracts(directory: Path | None = None) -> tuple[dict[str, Any], ...]:
    """Inspect source or an installed candidate with each role's actual entry point and pool identity."""
    # 经 BoolOp.resolve 取得 directory，供 collect_role_contracts 后续步骤使用
    directory = (directory or ROOT).resolve()
    # 为 collect_role_contracts 固定 results 的成员与顺序，后续处理以此集合为边界
    results = []
    # 把资源使用限定在 tempfile.TemporaryDirectory(prefix='bustoken-http… 内，退出时交还上下文管理器收尾
    with tempfile.TemporaryDirectory(prefix="bustoken-http-contract-") as temporary:
        # 逐轮处理 HTTP_ROLES，使 collect_role_contracts 按声明的范围推进
        for role in HTTP_ROLES:
            # 保存 output 的阶段状态，供 collect_role_contracts 后续判断与输出复用
            output = Path(temporary) / (role + ".json")
            # 经 dict 取得 env，供 collect_role_contracts 后续步骤使用
            env = dict(os.environ, BUSTOKEN_PROCESS_ROLE=role, PYTHONDONTWRITEBYTECODE="1")
            # 经 subprocess.run 取得 result，供 collect_role_contracts 后续步骤使用
            result = subprocess.run(
                [sys.executable, "-B", "-c", _COLLECT, str(directory), role, str(output)],
                cwd=directory,
                env=env,
                capture_output=True,
                timeout=90,
                check=False,
            )
            # 用 result.returncode、output.is_file 守住此处前置约束，不满足合法路径时立即拒绝继续
            if result.returncode or not output.is_file():
                # Import errors may include private configuration; do not echo captured diagnostics.
                raise ValueError("HTTP contract collection failed for " + role)
            # 通过 results.append 维护 collect_role_contracts 的阶段集合，使后续成员处理基于最新状态
            results.append(json.loads(output.read_text(encoding="utf-8")))
    # 将 tuple、results 交还调用方，作为 collect_role_contracts 的处理结果
    return tuple(results)


def full_schema(directory: Path | None = None) -> dict[str, Any]:
    """Merge role contracts, rejecting conflicting definitions instead of silently selecting one."""
    # 经 collect_role_contracts 取得 contracts，供 full_schema 后续步骤使用
    contracts = collect_role_contracts(directory)
    # 经 deepcopy 取得 merged，供 full_schema 后续步骤使用
    merged: dict[str, Any] = deepcopy(contracts[0]["schema"])
    # 逐轮处理 contracts，使 full_schema 按声明的范围推进
    for contract in contracts[1:]:
        # 保存 schema 的阶段状态，供 full_schema 后续判断与输出复用
        schema = contract["schema"]
        # 逐轮处理 schema.items，使 full_schema 按声明的范围推进
        for key, value in schema.items():
            # 依据 key 区分处理路径，保证 full_schema 只执行适用分支
            if key in {"paths", "components"}:
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 用 value、merged.get、key 守住此处前置约束，不满足合法路径时立即拒绝继续
            if merged.get(key) != value:
                # 终止 full_schema 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("HTTP role metadata conflicts: " + key)
        # 逐轮处理 此处限定的输入，使 full_schema 按声明的范围推进
        for section in ("paths", "components"):
            # 逐轮处理 schema.get(…).items、schema.get、section，使 full_schema 按声明的范围推进
            for name, entries in schema.get(section, {}).items():
                # 经 merged.setdefault(…).setdefault 取得 destination，供 full_schema 后续步骤使用
                destination = merged.setdefault(section, {}).setdefault(name, {})
                # 逐轮处理 entries.items，使 full_schema 按声明的范围推进
                for key, value in entries.items():
                    # 用 key、destination、value 守住此处前置约束，不满足合法路径时立即拒绝继续
                    if key in destination and destination[key] != value:
                        # 终止 full_schema 此条失败路径，将异常交给调用方决定后续处理
                        raise ValueError(f"HTTP role contract conflicts: {section}/{name}/{key}")
                    # 经 deepcopy 取得 destination[key]，供 full_schema 后续步骤使用
                    destination[key] = deepcopy(value)
    # 将 merged 交还调用方，作为 full_schema 的处理结果
    return merged


def current_routes(directory: Path | None = None) -> list[dict[str, str]]:
    """Return a deduplicated inventory while retaining handler names and static mounts."""
    # 按此处筛选与映射规则准备 rows，限定后续处理的数据范围
    rows = {
        (row["method"], row["path"], row["name"])
        for contract in collect_role_contracts(directory)
        for row in contract["routes"]
    }
    # 将 method、path、name、sorted、rows 交还调用方，作为 current_routes 的处理结果
    return [
        {"method": method, "path": path, "name": name}
        for method, path, name in sorted(rows, key=lambda row: (row[1], row[0], row[2]))
    ]
