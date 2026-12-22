#!/usr/bin/env bash
# Execute the pinned normal deployment tool without pulling the live checkout.
set -euo pipefail
# 将参数和原始标准输入交给固定 Python 入口；exec 保留其退出状态供调用方判断。
exec "${BUSTOKEN_DEPLOY_PYTHON:-python3}" - "$0" "$@" 3<&0 <<'BUSTOKEN_PYTHON'
# 装配 argparse 依赖，使 deploy 使用标准接口完成其职责
import argparse
# 装配 hashlib 依赖，使 deploy 使用标准接口完成其职责
import hashlib
# 装配 json 依赖，使 deploy 使用标准接口完成其职责
import json
# 装配 os 依赖，使 deploy 使用标准接口完成其职责
import os
# 装配 Path 依赖，使 deploy 使用标准接口完成其职责
from pathlib import Path
# 装配 pwd 依赖，使 deploy 使用标准接口完成其职责
import pwd
# 装配 subprocess 依赖，使 deploy 使用标准接口完成其职责
import subprocess
# 装配 sys 依赖，使 deploy 使用标准接口完成其职责
import sys
# 装配 tempfile 依赖，使 deploy 使用标准接口完成其职责
import tempfile
# 装配 Any 依赖，使 deploy 使用标准接口完成其职责
from typing import Any

# 用 sys.version_info、sys.platform 守住此处前置约束，不满足合法路径时立即拒绝继续
if sys.version_info < (3, 11) or sys.platform != "linux":
    # 终止 deploy 此条失败路径，将异常交给调用方决定后续处理
    raise SystemExit("deploy.sh requires Linux and Python >= 3.11; use BUSTOKEN_DEPLOY_PYTHON=python3.12")
# 经 Path(…).resolve 取得 entry，供 deploy 后续步骤使用
entry = Path(sys.argv[1]).resolve()
# 保存 arguments 的阶段状态，供 deploy 后续判断与输出复用
arguments = sys.argv[2:]
# 经 argparse.ArgumentParser 取得 parser，供 deploy 后续步骤使用
parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
# 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
parser.add_argument("action", nargs="?")
# 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
parser.add_argument("--repo", default=str(entry.parent))
# 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
parser.add_argument("--ref", default="origin/main")
# 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
parser.add_argument("--fetch", action="store_true")
# 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
parser.add_argument("--config", type=Path)
# 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
parser.add_argument("--mode", default="upgrade")
# 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
parser.add_argument("--lang", choices=("zh", "en"), default="zh")
# 经 parser.parse_known_args 取得 (options, _)，供 deploy 后续步骤使用
options, _ = parser.parse_known_args(arguments)
# 经 Path(…).resolve 取得 repo，供 deploy 后续步骤使用
repo = Path(options.repo).resolve()

def ui(chinese: str, english: str) -> str:
    """Keep the standalone entry bilingual before a runner is available."""
    # 将 english、chinese、options.lang 交还调用方，作为 ui 的处理结果
    return english if options.lang == "en" else chinese

# 依据 arguments 区分处理路径，保证 deploy 只执行适用分支
if not arguments or "--help" in arguments or "-h" in arguments:
    # 通过 print 交付 deploy 的输出，使调用方或后续步骤取得结果
    print(ui("""Bustoken 正常升级
  ./deploy.sh plan|apply [--mode upgrade] --ref 完整提交SHA
  ./deploy.sh plan|apply --mode install --ref 完整提交SHA
  ./deploy.sh plan|apply --retry-run 失败运行ID --ref 同一完整提交SHA
  ./deploy.sh verify-current [--record] --ref 当前已部署完整提交SHA
  ./deploy.sh init --config /私有路径/deploy.json --ref 完整提交SHA
  ./deploy.sh show-config|set-default|inspect|status [--config /原路径/deploy.json]
所有命令支持 --repo、--config、--ref、--fetch、--lang zh|en。
显式 --config 优先于仓库保存的默认路径；原配置路径与凭据保持不变。
默认 upgrade 保留应用数据、用户、Redis、日志、配置及令牌截止时间。
需要已验证的 1.12.10+ 部署状态；install 仅用于空应用库和空 Redis 逻辑库。
手工部署完成后用 verify-current 核验；加 --record 仅在全部通过后登记当前状态，不安装或重启服务。
本入口没有清库或 rebuild 功能。一次性内测清空请使用独立 reset-beta.sh。
先审阅 plan，再执行 apply。详见 docs/operations/linux-deploy.md。""", """Bustoken normal upgrade
  ./deploy.sh plan|apply [--mode upgrade] --ref FULL_SHA
  ./deploy.sh plan|apply --mode install --ref FULL_SHA
  ./deploy.sh plan|apply --retry-run FAILED_RUN_ID --ref SAME_FULL_SHA
  ./deploy.sh verify-current [--record] --ref CURRENT_DEPLOYED_FULL_SHA
  ./deploy.sh init --config /private/deploy.json --ref FULL_SHA
  ./deploy.sh show-config|set-default|inspect|status [--config /existing/deploy.json]
Common: --repo CHECKOUT --config ABSOLUTE_PATH --ref FULL_SHA --fetch --lang zh|en.
Explicit --config overrides the saved repository default. Existing configuration paths and credentials remain.
Default upgrade preserves application data, users, Redis, logs, configuration and token cutoff.
Verified deployment state at 1.12.10+ is required. Install requires empty application/Redis databases.
verify-current checks a completed manual installation; --record publishes verified state without installing or restarting services.
No reset/rebuild/restore options exist here. One-time beta reset is a separate reset-beta.sh tool.
See docs/operations/linux-deploy.md."""))
    # 终止 deploy 此条失败路径，将异常交给调用方决定后续处理
    raise SystemExit(0)
# 用 options.action 守住此处前置约束，不满足合法路径时立即拒绝继续
if options.action not in {"inspect", "init", "plan", "apply", "status", "show-config", "set-default", "health", "logs", "verify-current"}:
    # 终止 deploy 此条失败路径，将异常交给调用方决定后续处理
    raise SystemExit("Unsupported action; no automatic reset, resume or rollback")
# 用 options.mode、any、arg、arguments、arg.split 守住此处前置约束，不满足合法路径时立即拒绝继续
if options.mode not in {"install", "upgrade"} or any(arg.split("=", 1)[0] in {"--reset-database", "--reset-redis-db"} for arg in arguments):
    # 终止 deploy 此条失败路径，将异常交给调用方决定后续处理
    raise SystemExit("Normal deployment accepts install/upgrade only; reset selectors and rebuild are forbidden")

def git(*args: str, allow_missing: bool = False) -> bytes:
    """Use the checkout owner's Git identity, without changing global safe.directory or hooks."""
    # 为 git 固定 command 的成员与顺序，后续处理以此集合为边界
    command = ["git", "-c", "core.hooksPath=/dev/null", "-C", str(repo), *args]
    # 依据 repo.stat(…).st_uid、os.geteuid、repo.stat 区分处理路径，保证 git 只执行适用分支
    if os.geteuid() == 0 and repo.stat().st_uid != 0:
        # 为 git 固定 command 的成员与顺序，后续处理以此集合为边界
        command = ["runuser", "-u", pwd.getpwuid(repo.stat().st_uid).pw_name, "--", *command]
    # Capture diagnostics privately so authentication errors cannot expose repository credentials.
    result = subprocess.run(command, capture_output=True, check=False)
    # An unset repository-local default is expected; other Git failures must still stop deployment.
    if allow_missing and result.returncode == 1:
        # 将 此分支约定的值 交还调用方，作为 git 的处理结果
        return b""
    # 用 result.returncode 守住此处前置约束，不满足合法路径时立即拒绝继续
    if result.returncode:
        # 终止 git 此条失败路径，将异常交给调用方决定后续处理
        raise SystemExit("Git operation failed. Check the checkout path, ref and its owner's repository access.")
    # 将 result.stdout 交还调用方，作为 git 的处理结果
    return result.stdout

def private_json(path: Path) -> tuple[dict[str, Any], str]:
    """Reject unsafe/corrupt metadata and bind the later controller to the bytes reviewed here."""
    # 用 path.is_symlink、path.stat(…).st_mode、path.stat(…).st_uid、path.is… 守住此处前置约束，不满足合法路径时立即拒绝继续
    if (
        not path.is_absolute()
        or not path.is_file()
        or path.is_symlink()
        or path.stat().st_mode & 0o077
        or path.stat().st_uid not in {0, os.geteuid()}
    ):
        # 终止 private_json 此条失败路径，将异常交给调用方决定后续处理
        raise SystemExit("Use a regular owner-only (0600) configuration file.")
    # 保存 raw 的本次读取快照，后续校验以同一份输入为准
    raw = path.read_bytes()
    # 恢复 value 的结构化输入，后续逻辑只处理解析后的数据形状
    value = json.loads(raw)
    # 用 isinstance、value、dict 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(value, dict):
        # 终止 private_json 此条失败路径，将异常交给调用方决定后续处理
        raise SystemExit("Invalid deployment metadata; review it before fetching.")
    # 将 value、hashlib.sha256(…).hexdigest、hashlib.sha256、raw 交还调用方，作为 private_json 的处理结果
    return value, hashlib.sha256(raw).hexdigest()

def configuration_path(value: Path) -> Path:
    """Keep selectors explicit and prevent ambiguous paths or terminal control characters."""
    # A configured path must not depend on cwd or alter the meaning of subsequent terminal output.
    if not value.is_absolute() or ".." in value.parts or any(ord(char) < 32 for char in str(value)):
        # 终止 configuration_path 此条失败路径，将异常交给调用方决定后续处理
        raise SystemExit(ui(
            "配置必须使用不含 .. 或控制字符的绝对路径。",
            "Use an absolute configuration path without '..' or control characters.",
        ))
    # 将 value 交还调用方，作为 configuration_path 的处理结果
    return value

def select_config() -> None:
    """Resolve defaults before readiness/fetch and forward one exact profile to the pinned runner."""
    # 根据 options.action 识别可提前完成的路径，避免继续执行后续步骤
    if options.action == "inspect":
        # 在 select_config 此路径结束处理，避免落入后续不适用的操作
        return
    # Setting a default is a local-only operation; it never fetches, initializes or deploys anything.
    if options.action == "set-default":
        # 用 options.config 守住此处前置约束，不满足合法路径时立即拒绝继续
        if options.config is None:
            # 终止 select_config 此条失败路径，将异常交给调用方决定后续处理
            raise SystemExit(ui(
                "请用 --config 指定要保存的绝对路径。", "Supply --config with the absolute default path to save.",
            ))
        # 经 configuration_path 取得 selected，供 select_config 后续步骤使用
        selected = configuration_path(options.config)
        # 依据 selected.exists、selected.is_symlink 区分处理路径，保证 select_config 只执行适用分支
        if selected.exists() or selected.is_symlink():
            # 经 private_json 取得 (config, _)，供 select_config 后续步骤使用
            config, _ = private_json(selected)
            # 用 repo、config.get、Path(…).resolve、Path 守住此处前置约束，不满足合法路径时立即拒绝继续
            if config.get("format_version") != 1 or Path(config.get("project_dir", "")).resolve() != repo:
                # 终止 select_config 此条失败路径，将异常交给调用方决定后续处理
                raise SystemExit(ui("配置格式无效或不属于当前仓库。", "Invalid configuration or a different repository."))
        # 调用 git 完成 select_config 此阶段的边界操作
        git("config", "--local", "bustoken.deployConfig", str(selected))
        # 通过 print 交付 select_config 的输出，使调用方或后续步骤取得结果
        print(ui("已保存本仓库默认配置：", "Saved repository default configuration: ") + str(selected))
        # 终止 select_config 此条失败路径，将异常交给调用方决定后续处理
        raise SystemExit(0)
    # Explicit selectors never fall back silently, even if the selected file is missing or invalid.
    if options.config is not None:
        # 经 configuration_path 取得 options.config，供 select_config 后续步骤使用
        options.config = configuration_path(options.config)
        # 在 select_config 此路径结束处理，避免落入后续不适用的操作
        return
    # 经 git(…).decode(…).strip 取得 saved，供 select_config 后续步骤使用
    saved = git("config", "--local", "--get", "bustoken.deployConfig", allow_missing=True).decode().strip()
    # 保存 selected 的阶段状态，供 select_config 后续判断与输出复用
    selected = configuration_path(Path(saved)) if saved else None
    # 依据 selected、options.action、selected.exists 区分处理路径，保证 select_config 只执行适用分支
    if selected is None or (options.action != "init" and not selected.exists()):
        # 保存 reason 的阶段状态，供 select_config 后续判断与输出复用
        reason = (
            ui("未设置默认配置路径。", "No default configuration path is set.") if selected is None else ui(
                f"默认配置不存在：{selected}。", f"Default configuration not found: {selected}.",
            )
        )
        # 用 os.isatty 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not os.isatty(3):
            # 终止 select_config 此条失败路径，将异常交给调用方决定后续处理
            raise SystemExit(reason + ui("请提供 --config /绝对路径/deploy.json。", " Supply --config /absolute/deploy.json."))
        # EOF/blank cancels; a missing default must never initialize a replacement profile implicitly.
        print(
            reason + ui("\n配置文件绝对路径（留空取消）: ", "\nAbsolute configuration path (blank cancels): "),
            end="", file=sys.stderr, flush=True,
        )
        # 把资源使用限定在 os.fdopen(os.dup(3)) 内，退出时交还上下文管理器收尾
        with os.fdopen(os.dup(3)) as terminal:
            # 经 terminal.readline(…).strip 取得 answer，供 select_config 后续步骤使用
            answer = terminal.readline().strip()
        # 用 answer 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not answer:
            # 终止 select_config 此条失败路径，将异常交给调用方决定后续处理
            raise SystemExit(ui("已取消，未拉取或修改部署。", "Cancelled without fetching or changing deployment."))
        # 经 configuration_path 取得 selected，供 select_config 后续步骤使用
        selected = configuration_path(Path(answer))
    # 保存 options.config 的阶段状态，供 select_config 后续判断与输出复用
    options.config = selected
    # 通过 arguments.extend 维护 select_config 的阶段集合，使后续成员处理基于最新状态
    arguments.extend(["--config", str(selected)])

# 执行受保护的操作，并按下方异常分支处理失败或完成收尾
try:
    # 调用 select_config 完成 deploy 此阶段的边界操作
    select_config()
    # 依据 options.config 区分处理路径，保证 deploy 只执行适用分支
    if options.config:
        # 通过 print 交付 deploy 的输出，使调用方或后续步骤取得结果
        print(ui("使用配置：", "Configuration: ") + str(options.config), file=sys.stderr, flush=True)
    # 依据 options.action 区分处理路径，保证 deploy 只执行适用分支
    if options.action == "show-config":
        # 经 private_json 取得 (profile, _)，供 deploy 后续步骤使用
        profile, _ = private_json(options.config)
        # 用 repo、profile.get、Path(…).resolve、Path 守住此处前置约束，不满足合法路径时立即拒绝继续
        if profile.get("format_version") != 1 or Path(profile.get("project_dir", "")).resolve() != repo:
            # 终止 deploy 此条失败路径，将异常交给调用方决定后续处理
            raise SystemExit(ui("配置格式无效或不属于当前仓库。", "Invalid configuration or a different repository."))
        # 为 deploy 固定 fields 的成员与顺序，后续处理以此集合为边界
        fields = ("project_dir", "state_dir", "runtime_user", "python", "venv", "environment_file", "mysql_defaults_file", "database", "frontend_dist", "api_services", "poller_services", "service_roles")
        # 通过 print 交付 deploy 的输出，使调用方或后续步骤取得结果
        print(json.dumps({"configuration": str(options.config), **{key: profile[key] for key in fields if key in profile}}, ensure_ascii=False, indent=2))
        # 终止 deploy 此条失败路径，将异常交给调用方决定后续处理
        raise SystemExit(0)
# 捕获此处列出的异常，按该分支的规则处理失败
except (OSError, ValueError, KeyError, TypeError, KeyboardInterrupt):
    # 终止 deploy 此条失败路径，将异常交给调用方决定后续处理
    raise SystemExit("Configuration selection failed; check the private profile path and permissions.") from None

# 依据 options.fetch 区分处理路径，保证 deploy 只执行适用分支
if options.fetch:
    # 通过 print 交付 deploy 的输出，使调用方或后续步骤取得结果
    print(ui("[准备] 获取 origin 对象，不切换在线代码。", "[Prepare] Fetching origin without changing live code."), file=sys.stderr, flush=True)
    # 调用 git 完成 deploy 此阶段的边界操作
    git("fetch", "--no-tags", "origin")
# 经 git(…).decode(…).strip 取得 revision，供 deploy 后续步骤使用
revision = git("rev-parse", "--verify", "--end-of-options", options.ref + "^{commit}").decode().strip()
# 通过 print 交付 deploy 的输出，使调用方或后续步骤取得结果
print(ui("[准备] 固定目标提交：", "[Prepare] Pinned target commit: ") + revision, file=sys.stderr, flush=True)
# 把资源使用限定在 tempfile.TemporaryDirectory(prefix='bustoken-depl… 内，退出时交还上下文管理器收尾
with tempfile.TemporaryDirectory(prefix="bustoken-deploy-") as temporary:
    # 经 Path 取得 directory，供 deploy 后续步骤使用
    directory = Path(temporary)
    # 逐轮处理 此处限定的输入，使 deploy 按声明的范围推进
    for name in ("linux_deploy.py",):
        # 经 git 取得 source，供 deploy 后续步骤使用
        source = git("show", revision + ":ai-quota-platform-fastapi/tools/" + name)
        # 调用 compile 完成 deploy 此阶段的边界操作
        compile(source, name, "exec")
        # 通过 BinOp.write_bytes 交付 deploy 的输出，使调用方或后续步骤取得结果
        (directory / name).write_bytes(source)
    # 保存 frozen_entry 的阶段状态，供 deploy 后续判断与输出复用
    frozen_entry = directory / "entry.sh"
    # 通过 frozen_entry.write_bytes 交付 deploy 的输出，使调用方或后续步骤取得结果
    frozen_entry.write_bytes(entry.read_bytes())
    # 为 deploy 固定 command 的成员与顺序，后续处理以此集合为边界
    command = [sys.executable, str(directory / "linux_deploy.py"), *arguments, "--repo", str(repo), "--runner-ref", revision, "--bootstrap-copy", str(frozen_entry)]
    # 终止 deploy 此条失败路径，将异常交给调用方决定后续处理
    raise SystemExit(subprocess.call(command, stdin=3))
BUSTOKEN_PYTHON
