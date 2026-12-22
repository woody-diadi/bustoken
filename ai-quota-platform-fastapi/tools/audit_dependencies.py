"""Generate locked-component SBOM/notices and query official package audit services."""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 argparse 依赖，使 audit_dependencies 使用标准接口完成其职责
import argparse

# 装配 base64 依赖，使 audit_dependencies 使用标准接口完成其职责
import base64

# 装配 ThreadPoolExecutor 依赖，使 audit_dependencies 使用标准接口完成其职责
from concurrent.futures import ThreadPoolExecutor

# 装配 metadata 依赖，使 audit_dependencies 使用标准接口完成其职责
import importlib.metadata as metadata

# 装配 json 依赖，使 audit_dependencies 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 audit_dependencies 使用标准接口完成其职责
from pathlib import Path

# 装配 re 依赖，使 audit_dependencies 使用标准接口完成其职责
import re

# 装配 shutil 依赖，使 audit_dependencies 使用标准接口完成其职责
import shutil

# 装配 subprocess 依赖，使 audit_dependencies 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 audit_dependencies 使用标准接口完成其职责
import sys

# 装配 time 依赖，使 audit_dependencies 使用标准接口完成其职责
import time

# 装配 tomllib 依赖，使 audit_dependencies 使用标准接口完成其职责
import tomllib

# 装配 Any 依赖，使 audit_dependencies 使用标准接口完成其职责
from typing import Any

# 装配 quote 依赖，使 audit_dependencies 使用标准接口完成其职责
from urllib.parse import quote

# 装配 Request, urlopen 依赖，使 audit_dependencies 使用标准接口完成其职责
from urllib.request import Request, urlopen


# 工具既可直接执行，也可由 pytest 导入；共用候选与摘要函数。
if str(Path(__file__).resolve().parents[1]) not in sys.path:
    # 调用 sys.path.insert 完成 audit_dependencies 此阶段的边界操作
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# 复用共享边界 tools.release_support，避免在本模块复制其规则
from tools.release_support import ROOT, digest, timestamp, write_json


# 为 audit_dependencies 固定 PYTHON_LOCKS 的成员与顺序，后续处理以此集合为边界
PYTHON_LOCKS = ("requirements.txt", "requirements-dev.txt", "requirements-build.txt")
# 为 audit_dependencies 固定 NODE_LOCKS 的成员与顺序，后续处理以此集合为边界
NODE_LOCKS = ("frontend/package-lock.json", "docs/package-lock.json", "docs/flowcharts/package-lock.json")
# 保存 LOCKS 的阶段状态，供 audit_dependencies 后续判断与输出复用
LOCKS = PYTHON_LOCKS + NODE_LOCKS


def python_lock(path: Path) -> list[dict[str, Any]]:
    """Retain markers and every permitted wheel hash without resolving new versions."""
    # 按完整逻辑行解析固定锁，不能用当前平台过滤掉其他平台组件。
    result = []
    # 经 path.read_text(…).replace 取得 text，供 python_lock 后续步骤使用
    text = path.read_text(encoding="utf-8").replace("\\\n", " ")
    # 逐轮处理 text.splitlines，使 python_lock 按声明的范围推进
    for line in text.splitlines():
        # 经 re.match 取得 match，供 python_lock 后续步骤使用
        match = re.match(r"^([\w.-]+)==([^\s;]+)(.*)", line)
        # 依据 match 区分处理路径，保证 python_lock 只执行适用分支
        if match:
            # 经 match.groups 取得 (name, version, suffix)，供 python_lock 后续步骤使用
            name, version, suffix = match.groups()
            # 经 suffix.split(…)[索引].strip(…).removeprefix(…).strip 取得 marker，供 python_lock 后续步骤使用
            marker = suffix.split("--hash", 1)[0].strip().removeprefix(";").strip()
            # 通过 result.append 维护 python_lock 的阶段集合，使后续成员处理基于最新状态
            result.append({"name": name, "version": version, "marker": marker,
                           "hashes": re.findall(r"--hash=sha256:([0-9a-f]{64})", suffix)})
    # 用 result 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not result:
        # 终止 python_lock 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError(f"empty or unsupported lock: {path.name}")
    # 将 result 交还调用方，作为 python_lock 的处理结果
    return result


def components() -> list[dict[str, Any]]:
    """Produce a CycloneDX component inventory from all committed dependency locks."""
    # 生产、测试、文档工具各自保留来源；同包不同版本不能被覆盖。
    items: list[dict[str, Any]] = []
    # 按此处筛选与映射规则准备 production，限定后续处理的数据范围
    production = {item["name"] for item in python_lock(ROOT / "requirements.txt")}
    # 逐轮处理 PYTHON_LOCKS，使 components 按声明的范围推进
    for lock in PYTHON_LOCKS:
        # 逐轮处理 python_lock、ROOT、lock，使 components 按声明的范围推进
        for item in python_lock(ROOT / lock):
            # 为 components 固定 (name, version) 的成员与顺序，后续处理以此集合为边界
            name, version = item["name"], item["version"]
            # 保存 purl 的阶段状态，供 components 后续判断与输出复用
            purl = f"pkg:pypi/{name}@{version}"
            # 通过 items.append 维护 components 的阶段集合，使后续成员处理基于最新状态
            items.append({
                "type": "library", "bom-ref": f"{lock}:{purl}", "name": name, "version": version, "purl": purl,
                "scope": "required" if name in production else "optional",
                "hashes": [{"alg": "SHA-256", "content": value} for value in item["hashes"]],
                "properties": [{"name": "bustoken:lock", "value": lock},
                               {"name": "bustoken:marker", "value": item["marker"]}],
            })
    # 逐轮处理 NODE_LOCKS，使 components 按声明的范围推进
    for lock in NODE_LOCKS:
        # 恢复 data 的结构化输入，后续逻辑只处理解析后的数据形状
        data = json.loads((ROOT / lock).read_text(encoding="utf-8"))
        # 逐轮处理 sorted、data[索引].items、data，使 components 按声明的范围推进
        for location, item in sorted(data["packages"].items()):
            # 依据 location 区分处理路径，保证 components 只执行适用分支
            if not location:
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 保存 name 的阶段状态，供 components 后续判断与输出复用
            name = item.get("name") or location.rsplit("node_modules/", 1)[-1]
            # 保存 version 的阶段状态，供 components 后续判断与输出复用
            version = item["version"]
            # 为 components 固定 component 的成员与顺序，后续处理以此集合为边界
            component: dict[str, Any] = {
                "type": "library", "bom-ref": f"{lock}:{location}", "name": name, "version": version,
                "purl": f"pkg:npm/{quote(name, safe='/')}@{version}",
                "scope": "optional" if item.get("dev") or item.get("optional") else "required",
                "properties": [{"name": "bustoken:lock", "value": lock},
                               {"name": "bustoken:package-path", "value": location}],
            }
            # 依据 item.get 区分处理路径，保证 components 只执行适用分支
            if item.get("license"):
                # 为 components 固定 component['licenses'] 的成员与顺序，后续处理以此集合为边界
                component["licenses"] = [{"license": {"name": str(item["license"])}}]
            # 依据 item.get 区分处理路径，保证 components 只执行适用分支
            if item.get("resolved"):
                # 为 components 固定 component['externalReferences'] 的成员与顺序，后续处理以此集合为边界
                component["externalReferences"] = [{"type": "distribution", "url": item["resolved"]}]
            # npm 的 SRI 值转换为 CycloneDX 的十六进制摘要。
            integrity = item.get("integrity", "")
            # 依据 integrity.startswith 区分处理路径，保证 components 只执行适用分支
            if integrity.startswith(("sha512-", "sha256-")):
                # 经 integrity.split 取得 (algorithm, value)，供 components 后续步骤使用
                algorithm, value = integrity.split("-", 1)
                # 为 components 固定 component['hashes'] 的成员与顺序，后续处理以此集合为边界
                component["hashes"] = [{"alg": algorithm.upper().replace("SHA", "SHA-"),
                                       "content": base64.b64decode(value).hex()}]
            # 通过 items.append 维护 components 的阶段集合，使后续成员处理基于最新状态
            items.append(component)
    # 将 items 交还调用方，作为 components 的处理结果
    return items


def pypi_release(pair: tuple[str, str]) -> dict[str, Any]:
    """Query exact versions; missing/invalid responses are failures, never clean scans."""
    # PyPI 官方精确版本 JSON 包含已知漏洞；不请求最新版代替锁中版本。
    name, version = pair
    # 保存 url 的阶段状态，供 pypi_release 后续判断与输出复用
    url = f"https://pypi.org/pypi/{quote(name)}/{quote(version)}/json"
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 经 Request 取得 request，供 pypi_release 后续步骤使用
        request = Request(url, headers={"User-Agent": "Bustoken-release-audit/1", "Accept": "application/json"})
        # 瞬时 TLS/网络错误最多重试两次，仍失败时保持审计未通过。
        for attempt in range(3):
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 把资源使用限定在 urlopen(request, timeout=20) 内，退出时交还上下文管理器收尾
                with urlopen(request, timeout=20) as response:
                    # 恢复 data 的结构化输入，后续逻辑只处理解析后的数据形状
                    data = json.load(response)
                # 结束当前循环，继续执行循环后的步骤
                break
            # 捕获此处列出的异常，按该分支的规则处理失败
            except OSError:
                # 用 attempt 守住此处前置约束，不满足合法路径时立即拒绝继续
                if attempt == 2:
                    # 终止 pypi_release 此条失败路径，将异常交给调用方决定后续处理
                    raise
                # 调用 time.sleep 完成 pypi_release 此阶段的边界操作
                time.sleep(0.2 * (attempt + 1))
        # 用 version、isinstance、list、data.get 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not isinstance(data.get("vulnerabilities"), list) or data["info"]["version"] != version:
            # 终止 pypi_release 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("invalid exact-version response")
        # 保存 info 的阶段状态，供 pypi_release 后续判断与输出复用
        info = data["info"]
        # 保存 license_name 的阶段状态，供 pypi_release 后续判断与输出复用
        license_name = info.get("license_expression") or info.get("license") or "NOASSERTION"
        # 将 name、version、url、license_name、data 交还调用方，作为 pypi_release 的处理结果
        return {"name": name, "version": version, "url": url, "status": "queried",
                "vulnerabilities": data["vulnerabilities"], "license": license_name}
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception as error:
        # 将 name、version、url、type(…).__name__、type 交还调用方，作为 pypi_release 的处理结果
        return {"name": name, "version": version, "url": url, "status": "error", "error": type(error).__name__}


def installed_node_issues() -> list[dict[str, str]]:
    """Compare installed versions with exact npm lock entries before using build tools."""
    # 锁中未安装的平台可选组件不阻断；所有必需组件和已安装组件必须匹配固定版本。
    issues = []
    # 逐轮处理 NODE_LOCKS，使 installed_node_issues 按声明的范围推进
    for lock in NODE_LOCKS:
        # 保存 entries 的阶段状态，供 installed_node_issues 后续判断与输出复用
        entries = json.loads((ROOT / lock).read_text(encoding="utf-8"))["packages"]
        # 逐轮处理 entries.items，使 installed_node_issues 按声明的范围推进
        for location, expected in entries.items():
            # 依据 location 区分处理路径，保证 installed_node_issues 只执行适用分支
            if not location:
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 保存 package 的阶段状态，供 installed_node_issues 后续判断与输出复用
            package = ROOT / Path(lock).parent / location / "package.json"
            # 保存 actual 的阶段状态，供 installed_node_issues 后续判断与输出复用
            actual = None
            # 依据 package.is_file 区分处理路径，保证 installed_node_issues 只执行适用分支
            if package.is_file():
                # 经 json.loads(…).get 取得 actual，供 installed_node_issues 后续步骤使用
                actual = json.loads(package.read_text(encoding="utf-8")).get("version")
            # 依据 actual、expected.get 区分处理路径，保证 installed_node_issues 只执行适用分支
            if actual is None and expected.get("optional"):
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 依据 actual、expected 区分处理路径，保证 installed_node_issues 只执行适用分支
            if actual != expected["version"]:
                # 通过 issues.append 维护 installed_node_issues 的阶段集合，使后续成员处理基于最新状态
                issues.append({"lock": lock, "package": location, "expected": expected["version"],
                               "installed": str(actual or "missing")})
    # 将 issues 交还调用方，作为 installed_node_issues 的处理结果
    return issues


def valid_npm_audit(data: dict[str, Any], exit_code: int) -> bool:
    """A missing summary or failed query is never a zero-vulnerability result."""
    # 官方报告的总数必须与实际组件条目一致，空错误对象也不能掩盖失败。
    total = data.get("metadata", {}).get("vulnerabilities", {}).get("total")
    # 经 data.get 取得 vulnerabilities，供 valid_npm_audit 后续步骤使用
    vulnerabilities = data.get("vulnerabilities")
    # 将 int、total、isinstance、vulnerabilities、dict 交还调用方，作为 valid_npm_audit 的处理结果
    return (not data.get("error") and type(total) is int and total >= 0
            and isinstance(vulnerabilities, dict) and len(vulnerabilities) == total
            and exit_code == (0 if total == 0 else 1))


def scan_dependencies(output: Path) -> dict[str, Any]:
    """Save a dated SBOM, original license text where installed, and audit evidence."""
    # 锁摘要绑定清单与查询结果；扫描失败或命中都使总结果失败。
    output.mkdir(parents=True, exist_ok=True)
    # 经 components 取得 items，供 scan_dependencies 后续步骤使用
    items = components()
    # 经 sorted 取得 pairs，供 scan_dependencies 后续步骤使用
    pairs = sorted({(item["name"], item["version"]) for item in items if item["purl"].startswith("pkg:pypi/")})
    # 把资源使用限定在 ThreadPoolExecutor(max_workers=8) 内，退出时交还上下文管理器收尾
    with ThreadPoolExecutor(max_workers=8) as executor:
        # 经 list 取得 python_results，供 scan_dependencies 后续步骤使用
        python_results = list(executor.map(pypi_release, pairs))
    # 按此处筛选与映射规则准备 lookup，限定后续处理的数据范围
    lookup = {(row["name"], row["version"]): row for row in python_results}
    # 逐轮处理 items，使 scan_dependencies 按声明的范围推进
    for item in items:
        # 经 lookup.get 取得 row，供 scan_dependencies 后续步骤使用
        row = lookup.get((item["name"], item["version"]))
        # 依据 row、row.get 区分处理路径，保证 scan_dependencies 只执行适用分支
        if row and row.get("license") and row["license"] != "NOASSERTION":
            # 为 scan_dependencies 固定 item['licenses'] 的成员与顺序，后续处理以此集合为边界
            item["licenses"] = [{"license": {"name": row["license"]}}]
    # 产品版本取自发布权威文件，避免后续审计继续标记为旧版本。
    app_version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    # 为 scan_dependencies 固定 sbom 的成员与顺序，后续处理以此集合为边界
    sbom = {"bomFormat": "CycloneDX", "specVersion": "1.6", "version": 1,
            "metadata": {"timestamp": timestamp(), "component": {"type": "application", "name": "bustoken", "version": app_version}},
            "components": items}
    # 调用 write_json 完成 scan_dependencies 此阶段的边界操作
    write_json(output / "sbom.cdx.json", sbom)
    # 为 scan_dependencies 固定 npm_results 的成员与顺序，后续处理以此集合为边界
    npm_results = []
    # 保存 npm 的阶段状态，供 scan_dependencies 后续判断与输出复用
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    # 逐轮处理 此处限定的输入，使 scan_dependencies 按声明的范围推进
    for area in ("frontend", "docs", "docs/flowcharts"):
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 用 npm 守住此处前置约束，不满足合法路径时立即拒绝继续
            if not npm:
                # 终止 scan_dependencies 此条失败路径，将异常交给调用方决定后续处理
                raise RuntimeError("npm unavailable")
            # 经 subprocess.run 取得 result，供 scan_dependencies 后续步骤使用
            result = subprocess.run([npm, "audit", "--json", "--ignore-scripts", "--registry=https://registry.npmjs.org"],
                                    cwd=ROOT / area, capture_output=True, text=True, encoding="utf-8", timeout=120)
            # 恢复 data 的结构化输入，后续逻辑只处理解析后的数据形状
            data = json.loads(result.stdout)
            # npm audit 漏洞退出 1；非预期退出和错误字段必须单独报告。
            valid = valid_npm_audit(data, result.returncode)
            # 通过 npm_results.append 维护 scan_dependencies 的阶段集合，使后续成员处理基于最新状态
            npm_results.append({"area": area, "status": "queried" if valid else "error", "result": data})
        # 捕获此处列出的异常，按该分支的规则处理失败
        except Exception as error:
            # 通过 npm_results.append 维护 scan_dependencies 的阶段集合，使后续成员处理基于最新状态
            npm_results.append({"area": area, "status": "error", "error": type(error).__name__})
    # 经 sum 取得 findings，供 scan_dependencies 后续步骤使用
    findings = sum(len(row.get("vulnerabilities", [])) for row in python_results)
    # 推进 findings 的累计状态，让后续判定包含本轮处理结果
    findings += sum(row.get("result", {}).get("metadata", {}).get("vulnerabilities", {}).get("total", 0) for row in npm_results)
    # 经 sum 取得 errors，供 scan_dependencies 后续步骤使用
    errors = sum(row["status"] != "queried" for row in [*python_results, *npm_results])
    # 为 scan_dependencies 固定 report 的成员与顺序，后续处理以此集合为边界
    report = {"generated_at": timestamp(), "locks": {name: digest((ROOT / name).read_bytes()) for name in LOCKS},
              "components": len(items), "unique_python_versions": len(pairs), "python": python_results, "npm": npm_results,
              "findings": findings, "errors": errors, "passed": findings == 0 and errors == 0}
    # 调用 write_json 完成 scan_dependencies 此阶段的边界操作
    write_json(output / "dependency-audit.json", report)
    # 调用 write_notices 完成 scan_dependencies 此阶段的边界操作
    write_notices(output, items)
    # 将 report 交还调用方，作为 scan_dependencies 的处理结果
    return report


def write_notices(output: Path, items: list[dict[str, Any]]) -> None:
    """Retain actual installed license notices without inventing copyright holders."""
    # 安装包原文以独立文本保存；未安装的平台可选组件保留元数据和分发来源。
    lines = ["# Locked third-party components / 固定第三方组件", "", "Generated from locks; package licenses govern their respective components. / 由依赖锁生成，各组件遵循自身许可。",
             "This inventory is not a legal compatibility determination. / 本清单不作许可兼容性认定。", "",
             "| Component / 组件 | Version / 版本 | Lock / 依赖锁 | Declared license / 声明许可 | Notice / 通知 |", "| --- | --- | --- | --- | --- |"]
    # 保存 notices 的阶段状态，供 write_notices 后续判断与输出复用
    notices = output / "licenses"
    # 调用 notices.mkdir 完成 write_notices 此阶段的边界操作
    notices.mkdir(exist_ok=True)
    # 经 set 取得 seen，供 write_notices 后续步骤使用
    seen: set[str] = set()
    # 逐轮处理 items，使 write_notices 按声明的范围推进
    for item in items:
        # 按此处筛选与映射规则准备 properties，限定后续处理的数据范围
        properties = {entry["name"]: entry["value"] for entry in item["properties"]}
        # 保存 lock 的阶段状态，供 write_notices 后续判断与输出复用
        lock = properties["bustoken:lock"]
        # 保存 key 的阶段状态，供 write_notices 后续判断与输出复用
        key = item["purl"]
        # 保存 filename 的阶段状态，供 write_notices 后续判断与输出复用
        filename = re.sub(r"[^a-zA-Z0-9._-]+", "_", key) + ".txt"
        # 为 write_notices 固定 texts 的成员与顺序，后续处理以此集合为边界
        texts: list[str] = []
        # 依据 key、seen 区分处理路径，保证 write_notices 只执行适用分支
        if key not in seen:
            # 依据 key.startswith 区分处理路径，保证 write_notices 只执行适用分支
            if key.startswith("pkg:pypi/"):
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 经 metadata.distribution 取得 dist，供 write_notices 后续步骤使用
                    dist = metadata.distribution(item["name"])
                    # 依据 dist.version、item 区分处理路径，保证 write_notices 只执行适用分支
                    if dist.version == item["version"]:
                        # 逐轮处理 dist.files，使 write_notices 按声明的范围推进
                        for entry in dist.files or []:
                            # 只读取 distribution 声明的许可文件，避免扫描任意工作区数据。
                            if re.match(r"(?i)^(licen[cs]e|copying|notice)([._-]|$)", entry.name):
                                # 经 Path 取得 path，供 write_notices 后续步骤使用
                                path = Path(dist.locate_file(entry))
                                # 依据 path.is_file、path.stat(…).st_size、path.stat 区分处理路径，保证 write_notices 只执行适用分支
                                if path.is_file() and path.stat().st_size <= 2_000_000:
                                    # 通过 texts.append 维护 write_notices 的阶段集合，使后续成员处理基于最新状态
                                    texts.append(path.read_text(encoding="utf-8", errors="replace"))
                # 捕获此处列出的异常，按该分支的规则处理失败
                except metadata.PackageNotFoundError:
                    # 此分支无需额外操作，保留合法的空语句体
                    pass
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 保存 directory 的阶段状态，供 write_notices 后续判断与输出复用
                directory = ROOT / Path(lock).parent / properties["bustoken:package-path"]
                # 依据 directory.is_dir 区分处理路径，保证 write_notices 只执行适用分支
                if directory.is_dir():
                    # 逐轮处理 sorted、directory.iterdir，使 write_notices 按声明的范围推进
                    for path in sorted(directory.iterdir()):
                        # 依据 path.is_file、re.match、path.name 区分处理路径，保证 write_notices 只执行适用分支
                        if path.is_file() and re.match(r"(?i)^(licen[cs]e|copying|notice)([._-]|$)", path.name):
                            # 通过 texts.append 维护 write_notices 的阶段集合，使后续成员处理基于最新状态
                            texts.append(path.read_text(encoding="utf-8", errors="replace"))
            # 依据 texts 区分处理路径，保证 write_notices 只执行适用分支
            if texts:
                # 通过 BinOp.write_text 交付 write_notices 的输出，使调用方或后续步骤取得结果
                (notices / filename).write_text("\n\n".join(texts), encoding="utf-8")
            # 通过 seen.add 维护 write_notices 的阶段集合，使后续成员处理基于最新状态
            seen.add(key)
        # 经 str 取得 license_name，供 write_notices 后续步骤使用
        license_name = str(item.get("licenses", [{}])[0].get("license", {}).get("name", "NOASSERTION"))
        # 经 license_name.splitlines(…)[索引][索引].replace 取得 license_name，供 write_notices 后续步骤使用
        license_name = license_name.splitlines()[0][:120].replace("|", "/")
        # 保存 notice 的阶段状态，供 write_notices 后续判断与输出复用
        notice = f"[original text](licenses/{filename})" if (notices / filename).exists() else "not installed / upstream distribution"
        # 通过 lines.append 维护 write_notices 的阶段集合，使后续成员处理基于最新状态
        lines.append(f"| {item['name']} | {item['version']} | {lock} | {license_name} | {notice} |")
    # 通过 BinOp.write_text 交付 write_notices 的输出，使调用方或后续步骤取得结果
    (output / "THIRD_PARTY_NOTICES.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    """Return a nonzero status for vulnerable, incomplete or unavailable scans."""
    # 输出路径默认私有；只有经审查的 SBOM/通知进入发行包。
    parser = argparse.ArgumentParser(description=__doc__)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--output", type=Path, default=ROOT / "var/local-hardening/dependencies")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--check-installed", action="store_true", help="only check local npm versions against locks")
    # 经 parser.parse_args 取得 args，供 main 后续步骤使用
    args = parser.parse_args()
    # 依据 args.check_installed 区分处理路径，保证 main 只执行适用分支
    if args.check_installed:
        # 经 installed_node_issues 取得 issues，供 main 后续步骤使用
        issues = installed_node_issues()
        # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
        print(json.dumps({"issues": issues}, ensure_ascii=False))
        # 将 issues 交还调用方，作为 main 的处理结果
        return 1 if issues else 0
    # 经 scan_dependencies 取得 result，供 main 后续步骤使用
    result = scan_dependencies(args.output)
    # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
    print(json.dumps({key: result[key] for key in ("components", "unique_python_versions", "findings", "errors", "passed")}))
    # 将 result 交还调用方，作为 main 的处理结果
    return 0 if result["passed"] else 1


# 用 __name__ 守住此处前置约束，不满足合法路径时立即拒绝继续
if __name__ == "__main__":
    # 终止 audit_dependencies 此条失败路径，将异常交给调用方决定后续处理
    raise SystemExit(main())
