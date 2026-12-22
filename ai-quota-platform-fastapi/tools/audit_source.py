"""Redacted source/history scan and safe source export; never rewrite repository history."""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 argparse 依赖，使 audit_source 使用标准接口完成其职责
import argparse

# 装配 Counter 依赖，使 audit_source 使用标准接口完成其职责
from collections import Counter

# 装配 BytesIO 依赖，使 audit_source 使用标准接口完成其职责
from io import BytesIO

# 装配 json 依赖，使 audit_source 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 audit_source 使用标准接口完成其职责
from pathlib import Path

# 装配 re 依赖，使 audit_source 使用标准接口完成其职责
import re

# 装配 subprocess 依赖，使 audit_source 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 audit_source 使用标准接口完成其职责
import sys

# 装配 Any 依赖，使 audit_source 使用标准接口完成其职责
from typing import Any

# 装配 zipfile 依赖，使 audit_source 使用标准接口完成其职责
import zipfile


# 依据 sys.path、str、Path(…).resolve(…).parents、Path(…).resolve、Path 区分处理路径，保证 audit_source 只执行适用分支
if str(Path(__file__).resolve().parents[1]) not in sys.path:
    # 调用 sys.path.insert 完成 audit_source 此阶段的边界操作
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# 复用共享边界 tools.release_support，避免在本模块复制其规则
from tools.release_support import (
    REPOSITORY,
    ROOT,
    digest,
    git,
    private_path,
    source_paths,
    source_snapshot,
    timestamp,
    write_json,
)


# 规则只输出规则名/路径/行号/摘要，不记录匹配值或带秘密的上下文。
RULES = {
    "private-key": re.compile(rb"-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----"),
    "provider-key": re.compile(rb"\b(?:sk-proj-|sk-ant-api\d+-|gh[pousr]_)[A-Za-z0-9_-]{24,}"),
    "aws-access-key": re.compile(rb"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    "credential-url": re.compile(rb"(?:mysql|postgres(?:ql)?|redis|https?)://[^\s/:\"']+:[^\s/@\"']{4,}@"),
    "assigned-secret": re.compile(
        rb"(?i)(?:secret[_-]?key|api[_-]?key|access[_-]?token|client[_-]?secret|password)"
        rb"[\"']?\s*[:=]\s*[\"']([A-Za-z0-9_+/=.-]{24,})[\"']"
    ),
}
# 保存 MAX_BYTES 的阶段状态，供 audit_source 后续判断与输出复用
MAX_BYTES = 20 * 1024 * 1024
# 保存 ALLOWLIST 的阶段状态，供 audit_source 后续判断与输出复用
ALLOWLIST = ROOT / "security" / "secret-allowlist.json"


def load_allowlist() -> dict[tuple[str, str], str]:
    """Allow only reviewed exact content hashes, never entire source directories."""
    # 每条例外必须有明确原因；值变更后摘要失配将重新报警。
    if not ALLOWLIST.exists():
        # 将 此分支约定的值 交还调用方，作为 load_allowlist 的处理结果
        return {}
    # 恢复 rows 的结构化输入，后续逻辑只处理解析后的数据形状
    rows = json.loads(ALLOWLIST.read_text(encoding="utf-8"))
    # 将 path、row、rows、row.get 交还调用方，作为 load_allowlist 的处理结果
    return {(row["fingerprint"], path): row["reason"] for row in rows if row.get("reason") for path in row["paths"]}


def inspect_bytes(name: str, data: bytes, *, depth: int = 0) -> tuple[list[dict[str, Any]], list[str]]:
    """Scan text and bounded ZIP/XLSX members without extracting files."""
    # 压缩成员只在内存中读取，拒绝超限或递归压缩，防止审查工具造成资源耗尽。
    if len(data) > MAX_BYTES:
        # 将 name 交还调用方，作为 inspect_bytes 的处理结果
        return [], [f"oversize:{name}"]
    # 为 inspect_bytes 固定 findings 的成员与顺序，后续处理以此集合为边界
    findings: list[dict[str, Any]] = []
    # 为 inspect_bytes 固定 limitations 的成员与顺序，后续处理以此集合为边界
    limitations: list[str] = []
    # 逐轮处理 RULES.items，使 inspect_bytes 按声明的范围推进
    for rule, pattern in RULES.items():
        # 逐轮处理 pattern.finditer、data，使 inspect_bytes 按声明的范围推进
        for match in pattern.finditer(data):
            # 经 match.group 取得 value，供 inspect_bytes 后续步骤使用
            value = match.group(0)
            # 通过 findings.append 维护 inspect_bytes 的阶段集合，使后续成员处理基于最新状态
            findings.append({"path": name, "rule": rule, "line": data.count(b"\n", 0, match.start()) + 1,
                             "fingerprint": digest(rule.encode() + b"\0" + value)})
    # 依据 zipfile.is_zipfile、BytesIO、data 区分处理路径，保证 inspect_bytes 只执行适用分支
    if zipfile.is_zipfile(BytesIO(data)):
        # 根据 depth 识别可提前完成的路径，避免继续执行后续步骤
        if depth >= 2:
            # 将 findings、name 交还调用方，作为 inspect_bytes 的处理结果
            return findings, [f"nested-archive:{name}"]
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 把资源使用限定在 zipfile.ZipFile(BytesIO(data)) 内，退出时交还上下文管理器收尾
            with zipfile.ZipFile(BytesIO(data)) as archive:
                # 经 archive.infolist 取得 entries，供 inspect_bytes 后续步骤使用
                entries = archive.infolist()
                # 根据 MAX_BYTES、len、entries、sum、entry.file_size 识别可提前完成的路径，避免继续执行后续步骤
                if len(entries) > 5000 or sum(entry.file_size for entry in entries) > MAX_BYTES:
                    # 将 findings、name 交还调用方，作为 inspect_bytes 的处理结果
                    return findings, [f"archive-limit:{name}"]
                # 逐轮处理 entries，使 inspect_bytes 按声明的范围推进
                for entry in entries:
                    # 依据 entry.is_dir 区分处理路径，保证 inspect_bytes 只执行适用分支
                    if entry.is_dir():
                        # 跳过本轮剩余步骤，继续处理下一个循环成员
                        continue
                    # 经 inspect_bytes 取得 (child, gaps)，供 inspect_bytes 后续步骤使用
                    child, gaps = inspect_bytes(name + "!" + entry.filename, archive.read(entry), depth=depth + 1)
                    # 通过 findings.extend 维护 inspect_bytes 的阶段集合，使后续成员处理基于最新状态
                    findings.extend(child)
                    # 通过 limitations.extend 维护 inspect_bytes 的阶段集合，使后续成员处理基于最新状态
                    limitations.extend(gaps)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except (RuntimeError, OSError, zipfile.BadZipFile):
            # 通过 limitations.append 维护 inspect_bytes 的阶段集合，使后续成员处理基于最新状态
            limitations.append(f"unreadable-archive:{name}")
    # 将 findings、limitations 交还调用方，作为 inspect_bytes 的处理结果
    return findings, limitations


def historical_blobs() -> list[tuple[str, str]]:
    """Resolve every blob reachable from every local ref, once per unique object."""
    # 对全部本地 refs 扫描；未获取的远端对象和已经不可达的对象明确不在范围。
    objects = git("rev-list", "--objects", "--all").decode("utf-8", errors="replace").splitlines()
    # 按此处筛选与映射规则准备 names，限定后续处理的数据范围
    names = {line.split(" ", 1)[0]: line.partition(" ")[2] for line in objects}
    # 经 subprocess.check_output(…).decode(…).splitlines 取得 raw，供 historical_blobs 后续步骤使用
    raw = subprocess.check_output(
        ["git", "cat-file", "--batch-check=%(objectname) %(objecttype) %(objectsize)"],
        input=("\n".join(names) + "\n").encode(), cwd=REPOSITORY,
    ).decode().splitlines()
    # 将 line、raw、names、line.split 交还调用方，作为 historical_blobs 的处理结果
    return [(line.split()[0], names[line.split()[0]]) for line in raw if line.split()[1] == "blob"]


def material_path(name: str) -> bool:
    """Distinguish private runtime data from intentionally excluded tooling."""
    # 工作区规则/归档可以排除导出，运行数据才需要材料阻断。
    path = Path(name)
    # 经 path.name.lower 取得 base，供 material_path 后续步骤使用
    base = path.name.lower()
    # 将 path.parts、base、base.endswith、base.startswith 交还调用方，作为 material_path 的处理结果
    return (bool({"uploads", "private", "private-tools", "licensing-issuer", ".sync", "archived-file"} & set(path.parts))
            or base in {"license.key", "licensing_issuer.py"}
            or base.endswith((".license", ".license.json", ".key", ".pkcs8", ".p8"))
            or (base.startswith(".env") and not base.endswith((".example", ".sample", ".template")))
            or base.endswith((".p12", ".pfx", ".pem")))


def scan(*, history: bool) -> dict[str, Any]:
    """Return redacted current and historical findings with explicit scope limitations."""
    # 工作树包含未提交的新源码；本地运行原件只列为私有材料，不装入发行包。
    allowed = load_allowlist()
    # 为 scan 固定 current 的成员与顺序，后续处理以此集合为边界
    current: list[dict[str, Any]] = []
    # 为 scan 固定 gaps 的成员与顺序，后续处理以此集合为边界
    gaps: list[str] = []
    # 保存 files 的阶段状态，供 scan 后续判断与输出复用
    files = 0
    # 逐轮处理 source_paths，使 scan 按声明的范围推进
    for path in source_paths():
        # 依据 path.is_file 区分处理路径，保证 scan 只执行适用分支
        if not path.is_file():
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 经 path.relative_to(…).as_posix 取得 name，供 scan 后续步骤使用
        name = path.relative_to(REPOSITORY).as_posix()
        # 推进 files 的累计状态，让后续判定包含本轮处理结果
        files += 1
        # 依据 path.is_symlink、path.resolve(…).is_relative_to、REPOSITORY.resolv… 区分处理路径，保证 scan 只执行适用分支
        if path.is_symlink() or not path.resolve().is_relative_to(REPOSITORY.resolve()):
            # 通过 gaps.append 维护 scan 的阶段集合，使后续成员处理基于最新状态
            gaps.append(f"unsafe-path:{name}")
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 依据 material_path、name 区分处理路径，保证 scan 只执行适用分支
        if material_path(name):
            # 通过 current.append 维护 scan 的阶段集合，使后续成员处理基于最新状态
            current.append({"path": name, "rule": "private-material", "line": 0,
                            "fingerprint": digest(name.encode())})
        # 依据 path.stat(…).st_size、MAX_BYTES、path.stat 区分处理路径，保证 scan 只执行适用分支
        if path.stat().st_size > MAX_BYTES:
            # 通过 gaps.append 维护 scan 的阶段集合，使后续成员处理基于最新状态
            gaps.append(f"oversize:{name}")
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 经 inspect_bytes 取得 (hits, skipped)，供 scan 后续步骤使用
        hits, skipped = inspect_bytes(name, path.read_bytes())
        # 通过 current.extend 维护 scan 的阶段集合，使后续成员处理基于最新状态
        current.extend(hits)
        # 通过 gaps.extend 维护 scan 的阶段集合，使后续成员处理基于最新状态
        gaps.extend(skipped)
    # 为 scan 固定 historic 的成员与顺序，后续处理以此集合为边界
    historic: list[dict[str, Any]] = []
    # 保存 historical_count 的阶段状态，供 scan 后续判断与输出复用
    historical_count = 0
    # 依据 history 区分处理路径，保证 scan 只执行适用分支
    if history:
        # 持久 cat-file 子进程逐对象读取，不把整段历史一次性载入内存。
        process = subprocess.Popen(["git", "cat-file", "--batch"], cwd=REPOSITORY,
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        # 核对 process.stdin、process.stdout 满足 scan 的预期契约
        assert process.stdin is not None and process.stdout is not None
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 逐轮处理 historical_blobs，使 scan 按声明的范围推进
            for oid, name in historical_blobs():
                # 通过 process.stdin.write 交付 scan 的输出，使调用方或后续步骤取得结果
                process.stdin.write((oid + "\n").encode())
                # 调用 process.stdin.flush 执行其约定操作
                process.stdin.flush()
                # 经 process.stdout.readline(…).split 取得 header，供 scan 后续步骤使用
                header = process.stdout.readline().split()
                # 经 int 取得 size，供 scan 后续步骤使用
                size = int(header[2])
                # 推进 historical_count 的累计状态，让后续判定包含本轮处理结果
                historical_count += 1
                # 依据 size、MAX_BYTES 区分处理路径，保证 scan 只执行适用分支
                if size > MAX_BYTES:
                    # 超大对象按块排空以保持协议同步，不能先读入再宣称有界。
                    remaining = size
                    # 逐轮处理 remaining，使 scan 按声明的范围推进
                    while remaining:
                        # 保存 chunk 的本次读取快照，后续校验以同一份输入为准
                        chunk = process.stdout.read(min(remaining, 1024 * 1024))
                        # 用 chunk 守住此处前置约束，不满足合法路径时立即拒绝继续
                        if not chunk:
                            # 终止 scan 此条失败路径，将异常交给调用方决定后续处理
                            raise RuntimeError("truncated Git blob")
                        # 推进 remaining 的累计状态，让后续判定包含本轮处理结果
                        remaining -= len(chunk)
                    # 调用 process.stdout.read 完成 scan 此阶段的边界操作
                    process.stdout.read(1)
                    # 通过 gaps.append 维护 scan 的阶段集合，使后续成员处理基于最新状态
                    gaps.append(f"oversize:{name or oid}")
                    # 跳过本轮剩余步骤，继续处理下一个循环成员
                    continue
                # 保存 data 的本次读取快照，后续校验以同一份输入为准
                data = process.stdout.read(size)
                # 调用 process.stdout.read 完成 scan 此阶段的边界操作
                process.stdout.read(1)
                # 经 inspect_bytes 取得 (hits, skipped)，供 scan 后续步骤使用
                hits, skipped = inspect_bytes(name or oid, data)
                # 逐轮处理 hits，使 scan 按声明的范围推进
                for hit in hits:
                    # 保存 hit['object'] 的阶段状态，供 scan 后续判断与输出复用
                    hit["object"] = oid
                # 依据 material_path、name 区分处理路径，保证 scan 只执行适用分支
                if material_path(name):
                    # 通过 hits.append 维护 scan 的阶段集合，使后续成员处理基于最新状态
                    hits.append({"path": name, "rule": "private-material", "line": 0,
                                 "fingerprint": digest(name.encode()), "object": oid})
                # 通过 historic.extend 维护 scan 的阶段集合，使后续成员处理基于最新状态
                historic.extend(hits)
                # 通过 gaps.extend 维护 scan 的阶段集合，使后续成员处理基于最新状态
                gaps.extend(skipped)
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 process.stdin.close 的资源收尾，避免 scan 结束后继续占用该资源
            process.stdin.close()
            # 完成 process.stdout.close 的资源收尾，避免 scan 结束后继续占用该资源
            process.stdout.close()
            # 调用 process.wait 完成 scan 此阶段的边界操作
            process.wait(timeout=10)
    # 同内容的已复核合成样本允许重复出现在历史，报告仍保留例外理由。
    for item in [*current, *historic]:
        # 经 allowed.get 取得 item['review']，供 scan 后续步骤使用
        item["review"] = allowed.get((item["fingerprint"], item["path"]))
    # 按此处筛选与映射规则准备 open_current，限定后续处理的数据范围
    open_current = [row for row in current if not row["review"]]
    # 按此处筛选与映射规则准备 open_history，限定后续处理的数据范围
    open_history = [row for row in historic if not row["review"]]
    # 将 files、historical_count、current、historic、timestamp 交还调用方，作为 scan 的处理结果
    return {"generated_at": timestamp(), "head": git("rev-parse", "HEAD").decode().strip(),
            "scope": "visible worktree and all locally reachable refs" if history else "visible worktree",
            "method": "built-in pattern scan plus ZIP/XLSX member inspection; not a credential validity or ownership audit",
            "worktree_files": files, "history_blobs": historical_count,
            "current": current, "history": historic, "unreviewed_current": len(open_current),
            "unreviewed_history": len(open_history), "limitations": sorted(set(gaps)),
            "current_passed": not open_current and not gaps,
            "history_passed": history and not open_history and not gaps}


def export_source(output: Path) -> dict[str, Any]:
    """Export a reviewed working snapshot without Git history or private runtime data."""
    # 导出前对确切工作树执行审查；历史命中不能伪装成已被抹除。
    report = scan(history=False)
    # 用 report 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not report["current_passed"]:
        # 终止 export_source 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("source scan incomplete or unreviewed findings remain")
    # 经 source_snapshot 取得 snapshot，供 export_source 后续步骤使用
    snapshot = source_snapshot()
    # 为 export_source 固定 files 的成员与顺序，后续处理以此集合为边界
    files = []
    # 逐轮处理 source_paths，使 export_source 按声明的范围推进
    for path in source_paths():
        # 经 path.relative_to(…).as_posix 取得 name，供 export_source 后续步骤使用
        name = path.relative_to(REPOSITORY).as_posix()
        # 依据 path.is_file、private_path、name 区分处理路径，保证 export_source 只执行适用分支
        if path.is_file() and not private_path(name):
            # 在读取前拒绝链接和越界路径，不能先把外部文件加载进报告。
            if path.is_symlink() or not path.resolve().is_relative_to(REPOSITORY.resolve()):
                # 终止 export_source 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("unsafe export path")
            # 通过 files.append 维护 export_source 的阶段集合，使后续成员处理基于最新状态
            files.append((name, path))
    # 调用 output.parent.mkdir 完成 export_source 此阶段的边界操作
    output.parent.mkdir(parents=True, exist_ok=True)
    # 保存 created 的阶段状态，供 export_source 后续判断与输出复用
    created = False
    # 经 load_allowlist 取得 allowed，供 export_source 后续步骤使用
    allowed = load_allowlist()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 独占创建防止覆盖旧制品；逐文件写入避免整仓库字节驻留内存。
        with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED) as archive:
            # 保存 created 的阶段状态，供 export_source 后续判断与输出复用
            created = True
            # 逐轮处理 files，使 export_source 按声明的范围推进
            for name, path in files:
                # 保存 data 的本次读取快照，后续校验以同一份输入为准
                data = path.read_bytes()
                # 用 digest、data、snapshot[索引].get、name、snapshot 守住此处前置约束，不满足合法路径时立即拒绝继续
                if digest(data) != snapshot["files"].get(name):
                    # 终止 export_source 此条失败路径，将异常交给调用方决定后续处理
                    raise ValueError("source changed between review and export")
                # 打包的是刚读到的字节，必须再次检查，关闭扫描与快照之间的竞态窗口。
                hits, gaps = inspect_bytes(name, data)
                # 用 gaps、any、allowed、hit、hits 守住此处前置约束，不满足合法路径时立即拒绝继续
                if gaps or any((hit["fingerprint"], hit["path"]) not in allowed for hit in hits):
                    # 终止 export_source 此条失败路径，将异常交给调用方决定后续处理
                    raise ValueError("unreviewed material appeared during export")
                # 经 zipfile.ZipInfo 取得 info，供 export_source 后续步骤使用
                info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = (0o100755 if path.stat().st_mode & 0o111 else 0o100644) << 16
                # 保存 info.compress_type 的阶段状态，供 export_source 后续判断与输出复用
                info.compress_type = zipfile.ZIP_DEFLATED
                # 调用 archive.writestr 完成 export_source 此阶段的边界操作
                archive.writestr(info, data)
            # 调用 archive.writestr 完成 export_source 此阶段的边界操作
            archive.writestr("SOURCE_MANIFEST.json", json.dumps(snapshot, ensure_ascii=False, indent=2))
    # 捕获此处列出的异常，按该分支的规则处理失败
    except BaseException:
        # 只删除本次独占创建的未完成文件，不动既有用户制品。
        if created:
            # 调用 output.unlink 完成 export_source 此阶段的边界操作
            output.unlink(missing_ok=True)
        # 终止 export_source 此条失败路径，将异常交给调用方决定后续处理
        raise
    # 将 str、output、digest、len、files 交还调用方，作为 export_source 的处理结果
    return {"path": str(output), "sha256": digest(output.read_bytes()), "files": len(files),
            "source_sha256": snapshot["source_sha256"], "contains_git_history": False}



def main() -> int:
    """Print counts only; private reports retain redacted evidence."""
    # 默认检查公开源码；历史扫描为只读操作，绝不重写或强推。
    parser = argparse.ArgumentParser(description=__doc__)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--history", action="store_true")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--output", type=Path, default=ROOT / "var/local-hardening/material-audit.json")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--export", type=Path)
    # 经 parser.parse_args 取得 args，供 main 后续步骤使用
    args = parser.parse_args()
    # 经 scan 取得 report，供 main 后续步骤使用
    report = scan(history=args.history)
    # 调用 write_json 完成 main 此阶段的边界操作
    write_json(args.output, report)
    # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
    print(json.dumps({key: report[key] for key in (
        "worktree_files", "history_blobs", "unreviewed_current", "unreviewed_history", "current_passed", "history_passed"
    )}))
    # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
    print("Current finding rules:", dict(Counter(row["rule"] for row in report["current"] if not row["review"])))
    # 依据 args.export 区分处理路径，保证 main 只执行适用分支
    if args.export:
        # 调用 write_json 完成 main 此阶段的边界操作
        write_json(args.output.with_name("source-export.json"), export_source(args.export))
    # 将 report、args.history 交还调用方，作为 main 的处理结果
    return 0 if report["current_passed"] and (not args.history or report["history_passed"]) else 1


# 用 __name__ 守住此处前置约束，不满足合法路径时立即拒绝继续
if __name__ == "__main__":
    # 终止 audit_source 此条失败路径，将异常交给调用方决定后续处理
    raise SystemExit(main())
