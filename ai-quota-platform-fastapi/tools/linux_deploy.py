"""Pinned current-version installation and normal forward upgrade.

The bootstrap freezes this runner from one reviewed Git revision.
Private selectors and runtime data are retained; only verified current-baseline forward SQL is eligible.
"""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# Keep the controller independent of both the old and new application's packages.
import argparse

# 装配 ast 依赖，使 linux_deploy 使用标准接口完成其职责
import ast

# 装配 Iterator 依赖，使 linux_deploy 使用标准接口完成其职责
from collections.abc import Iterator

# 装配 contextmanager, nullcontext 依赖，使 linux_deploy 使用标准接口完成其职责
from contextlib import contextmanager, nullcontext

# 装配 UTC, datetime 依赖，使 linux_deploy 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 fcntl 依赖，使 linux_deploy 使用标准接口完成其职责
import fcntl

# 装配 hashlib 依赖，使 linux_deploy 使用标准接口完成其职责
import hashlib

# 装配 io 依赖，使 linux_deploy 使用标准接口完成其职责
import io

# 装配 json 依赖，使 linux_deploy 使用标准接口完成其职责
import json

# 装配 os 依赖，使 linux_deploy 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 linux_deploy 使用标准接口完成其职责
from pathlib import Path

# 装配 pwd 依赖，使 linux_deploy 使用标准接口完成其职责
import pwd

# 装配 re 依赖，使 linux_deploy 使用标准接口完成其职责
import re

# 装配 shlex 依赖，使 linux_deploy 使用标准接口完成其职责
import shlex

# 装配 shutil 依赖，使 linux_deploy 使用标准接口完成其职责
import shutil

# 装配 signal 依赖，使 linux_deploy 使用标准接口完成其职责
import signal

# 装配 stat 依赖，使 linux_deploy 使用标准接口完成其职责
import stat

# 装配 subprocess 依赖，使 linux_deploy 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 linux_deploy 使用标准接口完成其职责
import sys

# 装配 tarfile 依赖，使 linux_deploy 使用标准接口完成其职责
import tarfile

# 装配 tempfile 依赖，使 linux_deploy 使用标准接口完成其职责
import tempfile

# 装配 termios 依赖，使 linux_deploy 使用标准接口完成其职责
import termios

# 装配 threading 依赖，使 linux_deploy 使用标准接口完成其职责
import threading

# 装配 time 依赖，使 linux_deploy 使用标准接口完成其职责
import time

# 装配 tomllib 依赖，使 linux_deploy 使用标准接口完成其职责
import tomllib

# 装配 Any, cast 依赖，使 linux_deploy 使用标准接口完成其职责
from typing import Any, cast

# 装配 urlparse 依赖，使 linux_deploy 使用标准接口完成其职责
from urllib.parse import urlparse

# 装配 ProxyHandler, build_opener 依赖，使 linux_deploy 使用标准接口完成其职责
from urllib.request import ProxyHandler, build_opener

# 装配 uuid 依赖，使 linux_deploy 使用标准接口完成其职责
import uuid


# Versioned state is private deployment metadata, not an application migration table.
APP = "ai-quota-platform-fastapi"
# 保存 SQL 的阶段状态，供 linux_deploy 后续判断与输出复用
SQL = APP + "/docs/sql"
# 保存 CACHE_VERSIONS_FILE 的阶段状态，供 linux_deploy 后续判断与输出复用
CACHE_VERSIONS_FILE = APP + "/app/core/redis_cache_versions.py"
# 保存 FORMAT 的阶段状态，供 linux_deploy 后续判断与输出复用
FORMAT = 1
# 经 re.compile 取得 UNIT_RE，供 linux_deploy 后续步骤使用
UNIT_RE = re.compile(r"[A-Za-z0-9_.:@-]+\.service\Z")
# 经 re.compile 取得 RUN_RE，供 linux_deploy 后续步骤使用
RUN_RE = re.compile(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{12}\Z")
# 经 re.compile 取得 IDENTIFIER，供 linux_deploy 后续步骤使用
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}\Z")
# 经 re.compile 取得 SHA_RE，供 linux_deploy 后续步骤使用
SHA_RE = re.compile(r"[0-9a-f]{40}\Z")
# 经 re.compile 取得 COMMENTED_ENV_PARAMETER，供 linux_deploy 后续步骤使用
COMMENTED_ENV_PARAMETER = re.compile(r"[#; \t]*([A-Za-z_][A-Za-z0-9_]*)[ \t]*=")
# Human prompts are localized; machine-readable keys, phases and diagnostic details stay stable.
LANGUAGE = "zh"


# Keep these entry identities stable: custom unit names never determine role ownership.
SERVICE_ENTRIES = {
    "management": "app.management:app",
    "gateway": "app.gateway:app",
    "audit": "app.audit:app",
    "poller": "app.poller",
    "audit-consumer": "app.audit_consumer",
}
# 为 linux_deploy 固定 HTTP_ROLES 的成员与顺序，后续处理以此集合为边界
HTTP_ROLES = {"management", "gateway", "audit"}


def service_role(config: dict[str, Any], name: str) -> str:
    """Every current unit has an explicit role."""
    # 将 str、name、config 交还调用方，作为 service_role 的处理结果
    return str(config["service_roles"][name])


# 定义函数 service_health_urls，接收 config
def service_health_urls(config: dict[str, Any]) -> dict[str, str]:
    # 将 cast、dict、config、str 交还调用方，作为 service_health_urls 的处理结果
    return cast(dict[str, str], config["service_health_urls"])


def validate_service_roles(config: dict[str, Any]) -> None:
    """Reject partial split coverage and unchecked HTTP processes before any mutations."""
    # 保存 names 的阶段状态，供 validate_service_roles 后续判断与输出复用
    names = config["api_services"] + config["poller_services"]
    # 经 config.get 取得 roles，供 validate_service_roles 后续步骤使用
    roles = config.get("service_roles")
    # 在 validate_service_roles 继续前校验此处约束，失败即停止当前操作
    require(
        isinstance(roles, dict), "Current five-role service_roles are required; old profiles belong to reset-beta.sh"
    )
    # 核对 isinstance、roles、dict 满足 validate_service_roles 的预期契约
    assert isinstance(roles, dict)
    # 在 validate_service_roles 继续前校验此处约束，失败即停止当前操作
    require(set(roles) == set(names), "service_roles must map every configured service exactly once")
    # 在 validate_service_roles 继续前校验此处约束，失败即停止当前操作
    require(all(role in SERVICE_ENTRIES for role in roles.values()), "Unknown service role")
    # 逐轮处理 roles.items，使 validate_service_roles 按声明的范围推进
    for name, role in roles.items():
        # 在 validate_service_roles 继续前校验此处约束，失败即停止当前操作
        require((role in HTTP_ROLES) == (name in config["api_services"]), "HTTP/worker service role mismatch: " + name)
    # 依据 roles 区分处理路径，保证 validate_service_roles 只执行适用分支
    if roles is not None:
        # 在 validate_service_roles 继续前校验此处约束，失败即停止当前操作
        require(
            set(roles.values()) == {"management", "gateway", "audit", "audit-consumer", "poller"},
            "Split layout requires management, gateway, audit, audit-consumer and Poller, without combined API",
        )
        # 经 config.get 取得 urls，供 validate_service_roles 后续步骤使用
        urls = config.get("service_health_urls", {})
        # 在 validate_service_roles 继续前校验此处约束，失败即停止当前操作
        require(set(urls) == set(config["api_services"]), "Specify a direct readiness URL for every HTTP service")
        # 按此处筛选与映射规则准备 ports，限定后续处理的数据范围
        ports = [urlparse(url).port for url in urls.values()]
        # 在 validate_service_roles 继续前校验此处约束，失败即停止当前操作
        require(
            all(port is not None and 1024 <= port <= 65535 for port in ports) and len(set(ports)) == len(ports),
            "Each HTTP service needs a distinct unprivileged loopback port",
        )
        # 在 validate_service_roles 继续前校验此处约束，失败即停止当前操作
        require(
            config["health_url"] in [urls[name] for name in urls if roles[name] == "management"],
            "health_url must identify a management service",
        )
        # 经 config.get 取得 budgets，供 validate_service_roles 后续步骤使用
        budgets = config.get("service_budgets", {})
        # 在 validate_service_roles 继续前校验此处约束，失败即停止当前操作
        require(set(budgets) == set(names), "Declare memory and worker budgets for every split service")
        # 逐轮处理 budgets.items，使 validate_service_roles 按声明的范围推进
        for name, budget in budgets.items():
            # 在 validate_service_roles 继续前校验此处约束，失败即停止当前操作
            require(
                type(budget.get("memory_max_mb")) is int and budget["memory_max_mb"] >= 128,
                "Service memory limit must be integer MiB >= 128: " + name,
            )
            # 在 validate_service_roles 继续前校验此处约束，失败即停止当前操作
            require(
                type(budget.get("workers", 1)) is int and 1 <= budget.get("workers", 1) <= 32,
                "Service workers must be 1..32: " + name,
            )
            # 在 validate_service_roles 继续前校验此处约束，失败即停止当前操作
            require(
                roles[name] in HTTP_ROLES or budget.get("workers", 1) == 1,
                "Background units run one process; use separate explicit units for replicas: " + name,
            )
        # 在 validate_service_roles 继续前校验此处约束，失败即停止当前操作
        require(
            type(config.get("host_memory_mb")) is int
            and type(config.get("reserved_memory_mb")) is int
            and config["reserved_memory_mb"] > 0
            and sum(item["memory_max_mb"] for item in budgets.values()) + config["reserved_memory_mb"]
            <= config["host_memory_mb"],
            "Service maxima plus OS/database/Redis/proxy reservation exceed declared host memory",
        )
    # 逐轮处理 service_health_urls(…).values、service_health_urls、config，使 validate_service_roles 按声明的范围推进
    for address in service_health_urls(config).values():
        # 经 urlparse 取得 parsed，供 validate_service_roles 后续步骤使用
        parsed = urlparse(address)
        # 在 validate_service_roles 继续前校验此处约束，失败即停止当前操作
        require(
            parsed.scheme == "http"
            and parsed.hostname in {"127.0.0.1", "::1", "localhost"}
            and not parsed.username
            and not parsed.password
            and not parsed.fragment,
            "Use each service's direct loopback HTTP readiness URL",
        )


def validate_consumer_coverage(config: dict[str, Any], target_version: str, environment: dict[str, str]) -> None:
    """Only the current five-role layout may start; old combined units are stop-only inventory."""
    # 调用 version 完成 validate_consumer_coverage 此阶段的边界操作
    version(target_version)
    # 经 normalized_worker_environment 取得 environment，供 validate_consumer_coverage 后续步骤使用
    environment = normalized_worker_environment(environment)
    # 在 validate_consumer_coverage 继续前校验此处约束，失败即停止当前操作
    require(
        set(config.get("service_roles", {}).values()) == {"management", "gateway", "audit", "audit-consumer", "poller"},
        "Current deployment requires all five split roles",
    )
    # 经 Path 取得 spool，供 validate_consumer_coverage 后续步骤使用
    spool = Path(environment.get("REQUEST_AUDIT_SPOOL_DIRECTORY", "runtime/request-audit-spool"))
    # 在 validate_consumer_coverage 继续前校验此处约束，失败即停止当前操作
    require(
        not any(spool.is_relative_to(root) for root in (Path("/tmp"), Path("/var/tmp"))),
        "Shared audit spool cannot use /tmp or /var/tmp because PrivateTmp separates services",
    )


# Deployment coverage is distinct from runtime pause: no allowlist is rewritten here.
CONSUMER_SETTINGS = frozenset(
    {
        "POLLER_ENABLED_JOBS",
        "POLLER_DISABLED_JOBS",
        "AUDIT_CONSUMER_ENABLED_JOBS",
        "AUDIT_CONSUMER_DISABLED_JOBS",
    }
)


def normalized_worker_environment(environment: dict[str, str]) -> dict[str, str]:
    """Resolve Settings' case-insensitive names without guessing conflicting spellings."""
    # 经 dict 取得 result，供 normalized_worker_environment 后续步骤使用
    result = dict(environment)
    # 为 normalized_worker_environment 固定 seen 的成员与顺序，后续处理以此集合为边界
    seen: dict[str, str] = {}
    # 逐轮处理 environment.items，使 normalized_worker_environment 按声明的范围推进
    for key, value in environment.items():
        # 经 key.upper 取得 upper，供 normalized_worker_environment 后续步骤使用
        upper = key.upper()
        # 依据 upper、CONSUMER_SETTINGS 区分处理路径，保证 normalized_worker_environment 只执行适用分支
        if upper in CONSUMER_SETTINGS:
            # 在 normalized_worker_environment 继续前校验此处约束，失败即停止当前操作
            require(upper not in seen or seen[upper] == value, "Conflicting worker environment key: " + upper)
            # 保存 seen[upper] 的阶段状态，供 normalized_worker_environment 后续判断与输出复用
            seen[upper] = value
            # 保存 result[upper] 的阶段状态，供 normalized_worker_environment 后续判断与输出复用
            result[upper] = value
    # 将 result 交还调用方，作为 normalized_worker_environment 的处理结果
    return result


def worker_job_contract(repo: Path, revision: str) -> dict[str, Any]:
    """Read literal job domains/defaults from the fixed target without importing application code."""
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 经 ast.parse 取得 registry，供 worker_job_contract 后续步骤使用
        registry = ast.parse(git_file(repo, revision, APP + "/app/background/registry.py"))
        # 按此处筛选与映射规则准备 assignments，限定后续处理的数据范围
        assignments = {
            node.targets[0].id: node.value
            for node in registry.body
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
        }
        # 经 ast.literal_eval 取得 specs，供 worker_job_contract 后续步骤使用
        specs = ast.literal_eval(assignments["_JOB_SPECS"])
        # 保存 audit_node 的阶段状态，供 worker_job_contract 后续判断与输出复用
        audit_node = assignments["AUDIT_JOBS"]
        # 在 worker_job_contract 继续前校验此处约束，失败即停止当前操作
        require(
            isinstance(audit_node, ast.Call)
            and isinstance(audit_node.func, ast.Name)
            and audit_node.func.id == "frozenset"
            and len(audit_node.args) == 1,
            "Target audit job domain must be a literal frozenset",
        )
        # 核对 isinstance、audit_node、ast.Call 满足 worker_job_contract 的预期契约
        assert isinstance(audit_node, ast.Call)
        # 经 set 取得 audit，供 worker_job_contract 后续步骤使用
        audit = set(ast.literal_eval(audit_node.args[0]))
        # 按此处筛选与映射规则准备 names，限定后续处理的数据范围
        names = {row[0] for row in specs}
        # 经 ast.parse 取得 settings_tree，供 worker_job_contract 后续步骤使用
        settings_tree = ast.parse(git_file(repo, revision, APP + "/app/core/config.py"))
        # 经 next 取得 settings，供 worker_job_contract 后续步骤使用
        settings = next(
            node for node in settings_tree.body if isinstance(node, ast.ClassDef) and node.name == "Settings"
        )
        # 按此处筛选与映射规则准备 defaults，限定后续处理的数据范围
        defaults = {
            node.target.id: ast.literal_eval(node.value)
            for node in settings.body
            if isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id in CONSUMER_SETTINGS
            and node.value is not None
        }
        # 在 worker_job_contract 继续前校验此处约束，失败即停止当前操作
        require(set(defaults) == CONSUMER_SETTINGS, "Target worker selection defaults are incomplete")
        # 在 worker_job_contract 继续前校验此处约束，失败即停止当前操作
        require(
            audit <= names and len(audit) == 4 and "gateway-settlement" in names,
            "Target durable consumer job contract is incomplete",
        )
        # 将 audit、defaults、names 交还调用方，作为 worker_job_contract 的处理结果
        return {"audit": audit, "business": names - audit, "defaults": defaults}
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (SyntaxError, ValueError, TypeError, KeyError, StopIteration) as error:
        # 终止 worker_job_contract 此条失败路径，将异常交给调用方决定后续处理
        raise DeploymentError("Cannot statically verify target worker job contract") from error


def worker_cli_jobs(entry: str, role: str, name: str) -> str | None:
    """Read systemd's argv[] representation or a generated ExecStart; refuse dynamic arguments."""
    # 经 re.search 取得 match，供 worker_cli_jobs 后续步骤使用
    match = re.search(r"argv\[\]=(.*?)\s+;", entry)
    # 保存 command_line 的阶段状态，供 worker_cli_jobs 后续判断与输出复用
    command_line = match.group(1) if match else entry
    # 在 worker_cli_jobs 继续前校验此处约束，失败即停止当前操作
    require(not any(char in command_line for char in "$%\\"), "Review dynamic/escaped worker ExecStart: " + name)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 经 shlex.split 取得 arguments，供 worker_cli_jobs 后续步骤使用
        arguments = shlex.split(command_line)
        # 经 arguments.index 取得 module，供 worker_cli_jobs 后续步骤使用
        module = arguments.index(SERVICE_ENTRIES[role])
        # 在 worker_cli_jobs 继续前校验此处约束，失败即停止当前操作
        require(module > 0 and arguments[module - 1] == "-m", "Use a direct Python worker module: " + name)
        # 保存 arguments 的阶段状态，供 worker_cli_jobs 后续判断与输出复用
        arguments = arguments[module + 1 :]
        # 保存 selected 的阶段状态，供 worker_cli_jobs 后续判断与输出复用
        selected = None
        # 逐轮处理 arguments，使 worker_cli_jobs 按声明的范围推进
        while arguments:
            # 经 arguments.pop 取得 option，供 worker_cli_jobs 后续步骤使用
            option = arguments.pop(0)
            # 经 option.partition 取得 (key, equals, value)，供 worker_cli_jobs 后续步骤使用
            key, equals, value = option.partition("=")
            # argparse in app.poller accepts unambiguous --jobs abbreviations and last occurrence wins.
            require(key in {"--j", "--jo", "--job", "--jobs"}, "Unsupported/non-consuming worker arguments: " + name)
            # 依据 equals 区分处理路径，保证 worker_cli_jobs 只执行适用分支
            if not equals:
                # 在 worker_cli_jobs 继续前校验此处约束，失败即停止当前操作
                require(bool(arguments) and not arguments[0].startswith("-"), "Missing --jobs value: " + name)
                # 经 arguments.pop 取得 value，供 worker_cli_jobs 后续步骤使用
                value = arguments.pop(0)
            # 保存 selected 的阶段状态，供 worker_cli_jobs 后续判断与输出复用
            selected = value
        # 将 selected 交还调用方，作为 worker_cli_jobs 的处理结果
        return selected
    # 捕获此处列出的异常，按该分支的规则处理失败
    except ValueError as error:
        # 终止 worker_cli_jobs 此条失败路径，将异常交给调用方决定后续处理
        raise DeploymentError("Cannot parse worker ExecStart: " + name) from error


def effective_worker_jobs(
    role: str,
    environment: dict[str, str],
    cli_jobs: str | None,
    contract: dict[str, Any],
    name: str,
) -> set[str]:
    """Select only the current role domain, honoring explicit CLI jobs and disabled-list precedence."""
    # 经 dict 取得 values，供 effective_worker_jobs 后续步骤使用
    values = dict(contract["defaults"])
    # 通过 values.update 维护 effective_worker_jobs 的阶段集合，使后续成员处理基于最新状态
    values.update(
        {key: value for key, value in normalized_worker_environment(environment).items() if key in CONSUMER_SETTINGS}
    )
    # 保存 names 的阶段状态，供 effective_worker_jobs 后续判断与输出复用
    names = contract["audit"] if role == "audit-consumer" else contract["business"]
    # 保存 prefix 的阶段状态，供 effective_worker_jobs 后续判断与输出复用
    prefix = "AUDIT_CONSUMER" if role == "audit-consumer" else "POLLER"
    # 依据 cli_jobs 区分处理路径，保证 effective_worker_jobs 只执行适用分支
    if cli_jobs is not None:
        # 保存 values[prefix + '_ENABLED_JOBS'] 的阶段状态，供 effective_worker_jobs 后续判断与输出复用
        values[prefix + "_ENABLED_JOBS"] = cli_jobs

    # 定义函数 selected，接收 key
    def selected(key: str) -> set[str]:
        # 按此处筛选与映射规则准备 result，限定后续处理的数据范围
        result = {item.strip() for item in values[key].split(",") if item.strip()}
        # 依据 key.endswith 区分处理路径，保证 selected 只执行适用分支
        if key.endswith("_ENABLED_JOBS"):
            # 在 selected 继续前校验此处约束，失败即停止当前操作
            require("*" not in result or len(result) == 1, "Use * alone in " + name + "/" + key)
        # 将 result 交还调用方，作为 selected 的处理结果
        return result

    # 经 selected 取得 included，供 effective_worker_jobs 后续步骤使用
    included = selected(prefix + "_ENABLED_JOBS")
    # 经 selected 取得 excluded，供 effective_worker_jobs 后续步骤使用
    excluded = selected(prefix + "_DISABLED_JOBS")
    # 保存 unknown 的阶段状态，供 effective_worker_jobs 后续判断与输出复用
    unknown = ((included - {"*"}) | excluded) - names
    # 在 effective_worker_jobs 继续前校验此处约束，失败即停止当前操作
    require(not unknown, "Unknown/out-of-role worker jobs for " + name + ": " + ", ".join(sorted(unknown)))
    # 将 excluded、names、included 交还调用方，作为 effective_worker_jobs 的处理结果
    return (names if "*" in included else included) - excluded


def configure_split_layout(config: dict[str, Any]) -> None:
    """Create an explicit five-process profile; budgets are examples to review during init."""
    # 为 configure_split_layout 固定 roles 的成员与顺序，后续处理以此集合为边界
    roles = ("management", "gateway", "audit", "audit-consumer", "poller")
    # 按此处筛选与映射规则准备 config['service_roles']，限定后续处理的数据范围
    config["service_roles"] = {"bustoken-" + role + ".service": role for role in roles}
    # 按此处筛选与映射规则准备 config['api_services']，限定后续处理的数据范围
    config["api_services"] = [name for name, role in config["service_roles"].items() if role in HTTP_ROLES]
    # 按此处筛选与映射规则准备 config['poller_services']，限定后续处理的数据范围
    config["poller_services"] = [name for name, role in config["service_roles"].items() if role not in HTTP_ROLES]
    # 按此处筛选与映射规则准备 config['service_health_urls']，限定后续处理的数据范围
    config["service_health_urls"] = {
        name: f"http://127.0.0.1:{8000 + index}/health/ready" for index, name in enumerate(config["api_services"])
    }
    # 保存 config['health_url'] 的阶段状态，供 configure_split_layout 后续判断与输出复用
    config["health_url"] = config["service_health_urls"][config["api_services"][0]]
    # 按此处筛选与映射规则准备 config['service_budgets']，限定后续处理的数据范围
    config["service_budgets"] = {
        name: {"memory_max_mb": 1024 if role == "gateway" else 512, "workers": 1}
        for name, role in config["service_roles"].items()
    }
    # 保存 config['host_memory_mb'] 的阶段状态，供 configure_split_layout 后续判断与输出复用
    config["host_memory_mb"] = 8192
    # 保存 config['reserved_memory_mb'] 的阶段状态，供 configure_split_layout 后续判断与输出复用
    config["reserved_memory_mb"] = 4096


def ui(chinese: str, english: str) -> str:
    """Choose terminal text without changing any deployment decisions or persisted metadata."""
    # 将 english、chinese、LANGUAGE 交还调用方，作为 ui 的处理结果
    return english if LANGUAGE == "en" else chinese


# Human stage counts describe work boundaries, not a fabricated time/byte percentage.
DEPLOY_STAGES = {
    "preflight": (1, "核对配置、目标与当前基线", "Check configuration, target and current baseline"),
    "planned": (1, "检查通过，已保存本次执行计划", "Checks passed; deployment plan recorded"),
    "preparing": (2, "准备代码、依赖、前端及数据库结构校验", "Prepare code, dependencies, frontend and schema checks"),
    "prepared": (2, "准备完成，复核在线环境是否发生变化", "Preparation complete; recheck live environment drift"),
    "stopping": (3, "停止 API/Poller 并确认写入进程退出", "Stop API/Poller and verify writers have exited"),
    "database_running": (5, "初始化数据库结构与生产种子", "Initialize database schema and production seed"),
    "migration_running": (5, "执行已校验的正向数据库增量", "Apply verified forward database SQL"),
    "migration_verified": (5, "增量后置检查通过", "Migration postcondition passed"),
    "database_verified": (5, "数据库校验完成", "Database verification complete"),
    "activating": (
        6,
        "在原目录发布代码、依赖与前端",
        "Publish code, dependencies and frontend in their original paths",
    ),
    "bootstrapping": (7, "执行应用初始化与 Poller 启动检查", "Run application bootstrap and Poller startup checks"),
    "starting": (8, "启动配置中的服务", "Start configured services"),
    "health_check": (
        9,
        "检查 API、数据库、Redis、Poller 与前端访问",
        "Check API, database, Redis, Poller and frontend health",
    ),
    "completed": (9, "全部检查通过，部署完成", "All checks passed; deployment completed"),
}


def progress(message: str) -> None:
    """Keep human progress immediately visible without corrupting stdout JSON."""
    # Local timestamps let operators correlate a long-running stage with host logs.
    print(f"[{datetime.now().astimezone():%H:%M:%S}] {message}", file=sys.stderr, flush=True)


def stage_progress(phase: str, run_id: str | None = None) -> None:
    """Explain durable English phases without changing their stored identifiers."""
    # Failure phases have no forward-progress step number.
    if phase in DEPLOY_STAGES:
        # 保存 (number, chinese, english) 的阶段状态，供 stage_progress 后续判断与输出复用
        number, chinese, english = DEPLOY_STAGES[phase]
        # 经 ui 取得 message，供 stage_progress 后续步骤使用
        message = ui(f"[阶段 {number}/9] {chinese}", f"[Stage {number}/9] {english}")
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 保存 message 的阶段状态，供 stage_progress 后续判断与输出复用
        message = ui("[恢复/状态] ", "[Recovery/status] ") + phase
    # 调用 progress 完成 stage_progress 此阶段的边界操作
    progress(message + f" [{phase}]" + (f" run={run_id}" if run_id else ""))


@contextmanager
def operation_progress(label: str) -> Iterator[None]:
    """Report long preparations periodically while keeping subprocess output private."""
    # 为 operation_progress 固定 (started, stopped) 的成员与顺序，后续处理以此集合为边界
    started, stopped = time.monotonic(), threading.Event()
    # 调用 progress 完成 operation_progress 此阶段的边界操作
    progress(ui("正在执行：", "Running: ") + label)

    def heartbeat() -> None:
        """Confirm the current operation is still running without inventing a completion percentage."""
        # Waiting on the event lets completion/cancellation stop the reporter immediately.
        while not stopped.wait(30):
            # 调用 progress 完成 heartbeat 此阶段的边界操作
            progress(ui("仍在执行：", "Still running: ") + f"{label} ({int(time.monotonic() - started)}s)")

    # 保存 reporter 的本次读取快照，后续校验以同一份输入为准
    reporter = threading.Thread(target=heartbeat, daemon=True)
    # 调用 reporter.start 完成 operation_progress 此阶段的边界操作
    reporter.start()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 空值
        yield
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # The caller determines success; a process returning nonzero must not be labelled successful here.
        stopped.set()
        # 调用 reporter.join 完成 operation_progress 此阶段的边界操作
        reporter.join()
        # 调用 progress 完成 operation_progress 此阶段的边界操作
        progress(ui("操作结束：", "Operation ended: ") + f"{label} ({int(time.monotonic() - started)}s)")


class DeploymentError(RuntimeError):
    """An actionable failure whose message is safe to display without credentials."""


def require(condition: Any, message: str) -> None:
    """Fail closed before a dependent mutation, retaining a specific public reason."""
    # 用 condition 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not condition:
        # 终止 require 此条失败路径，将异常交给调用方决定后续处理
        raise DeploymentError(message)


def now() -> str:
    """Use one unambiguous time base for checkpoints and Poller startup probes."""
    # 将 datetime.now(…).isoformat、datetime.now、UTC 交还调用方，作为 now 的处理结果
    return datetime.now(UTC).isoformat()


def digest(value: bytes) -> str:
    """Bind plans and selected source/configuration to their actual bytes."""
    # 将 hashlib.sha256(…).hexdigest、hashlib.sha256、value 交还调用方，作为 digest 的处理结果
    return hashlib.sha256(value).hexdigest()


def file_digest(path: Path) -> str:
    """Hash selected files with bounded memory on small Linux hosts."""
    # 经 hashlib.sha256 取得 checksum，供 file_digest 后续步骤使用
    checksum = hashlib.sha256()
    # 把资源使用限定在 path.open('rb') 内，退出时交还上下文管理器收尾
    with path.open("rb") as source:
        # 逐轮处理 iter、source.read，使 file_digest 按声明的范围推进
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            # 通过 checksum.update 维护 file_digest 的阶段集合，使后续成员处理基于最新状态
            checksum.update(chunk)
    # 将 checksum.hexdigest 交还调用方，作为 file_digest 的处理结果
    return checksum.hexdigest()


def encode(value: Any) -> bytes:
    """Stable JSON makes drift checks independent of formatting and dictionary order."""
    # 将 BinOp.encode、json.dumps、value 交还调用方，作为 encode 的处理结果
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode()


def atomic_json(path: Path, value: Any) -> None:
    """Fsync a private checkpoint before publishing it with an atomic rename."""
    # 调用 path.parent.mkdir 完成 atomic_json 此阶段的边界操作
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # 经 tempfile.mkstemp 取得 (descriptor, name)，供 atomic_json 后续步骤使用
    descriptor, name = tempfile.mkstemp(prefix="." + path.name + "-", dir=path.parent)
    # 经 Path 取得 temporary，供 atomic_json 后续步骤使用
    temporary = Path(name)
    # 把资源使用限定在 os.fdopen(descriptor, 'wb') 内，退出时交还上下文管理器收尾
    with os.fdopen(descriptor, "wb") as output:
        # 调用 os.chmod 完成 atomic_json 此阶段的边界操作
        os.chmod(temporary, 0o600)
        # 通过 output.write 交付 atomic_json 的输出，使调用方或后续步骤取得结果
        output.write(encode(value))
        # 调用 output.flush 执行其约定操作
        output.flush()
        # 调用 os.fsync 完成 atomic_json 此阶段的边界操作
        os.fsync(output.fileno())
    # 调用 os.replace 完成 atomic_json 此阶段的边界操作
    os.replace(temporary, path)
    # 经 os.open 取得 descriptor，供 atomic_json 后续步骤使用
    descriptor = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 调用 os.fsync 完成 atomic_json 此阶段的边界操作
        os.fsync(descriptor)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 os.close 的资源收尾，避免 atomic_json 结束后继续占用该资源
        os.close(descriptor)


def version(value: str) -> tuple[int, int, int]:
    """Order patches numerically and reject ambiguous or prerelease labels."""
    # 在 version 继续前校验此处约束，失败即停止当前操作
    require(bool(re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", value)), "Invalid release version")
    # 将 tuple、int、part、value.split 交还调用方，作为 version 的处理结果
    return tuple(int(part) for part in value.split("."))  # type: ignore[return-value]


def absolute(value: str) -> Path:
    """Keep persistent selectors absolute, without silently changing their symlink identity."""
    # 经 Path 取得 path，供 absolute 后续步骤使用
    path = Path(value)
    # 在 absolute 继续前校验此处约束，失败即停止当前操作
    require(
        path.is_absolute() and ".." not in path.parts and "\n" not in value,
        "Use absolute paths without '..' or newlines",
    )
    # 将 path 交还调用方，作为 absolute 的处理结果
    return path


def private_file(path: Path) -> None:
    """Controller configuration and SQL client credentials must not be writable by other users."""
    # 在 private_file 继续前校验此处约束，失败即停止当前操作
    require(path.is_file() and not path.is_symlink(), f"Expected a regular private file: {path}")
    # 保存 mode 的阶段状态，供 private_file 后续判断与输出复用
    mode = path.stat().st_mode
    # 在 private_file 继续前校验此处约束，失败即停止当前操作
    require(mode & 0o077 == 0 and path.stat().st_uid in {0, os.geteuid()}, f"Use owner-only permissions (0600): {path}")


def command(
    args: list[str],
    *,
    cwd: Path | None = None,
    user: str | None = None,
    env: dict[str, str] | None = None,
    data: bytes | None = None,
    timeout: int = 120,
    log: Path | None = None,
    label: str = "command",
) -> bytes:
    """Run argv without a shell; secrets are never interpolated into command text or public errors."""
    # 依据 user、pwd.getpwnam(…).pw_uid、os.geteuid、pwd.getpwnam 区分处理路径，保证 command 只执行适用分支
    if user and pwd.getpwnam(user).pw_uid != os.geteuid():
        # 在 command 继续前校验此处约束，失败即停止当前操作
        require(os.geteuid() == 0, "Run application deployment as root when the runtime user differs")
        # 为 command 固定 args 的成员与顺序，后续处理以此集合为边界
        args = ["runuser", "-u", user, "--", *args]
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Long tool calls report their label and elapsed time; raw arguments/output remain private.
        with operation_progress(label) if timeout >= 900 else nullcontext():
            # 经 subprocess.run 取得 result，供 command 后续步骤使用
            result = subprocess.run(
                args, cwd=cwd, env=env, input=data, capture_output=True, timeout=timeout, check=False
            )
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (OSError, subprocess.TimeoutExpired) as error:
        # 终止 command 此条失败路径，将异常交给调用方决定后续处理
        raise DeploymentError(
            f"{label} failed ({type(error).__name__}); services/state were not silently reset"
        ) from error
    # 依据 log 区分处理路径，保证 command 只执行适用分支
    if log:
        # Raw tool diagnostics stay in the owner's private run directory, never in a public plan.
        with log.open("ab") as output:
            # 调用 os.chmod 完成 command 此阶段的边界操作
            os.chmod(log, 0o600)
            # 通过 output.write 交付 command 的输出，使调用方或后续步骤取得结果
            output.write(f"\n--- {label} ---\n".encode() + result.stdout + result.stderr)
    # 在 command 继续前校验此处约束，失败即停止当前操作
    require(result.returncode == 0, f"{label} failed (exit {result.returncode})" + (f"; see {log}" if log else ""))
    # 将 result.stdout 交还调用方，作为 command 的处理结果
    return result.stdout


def git(repo: Path, *args: str) -> bytes:
    """Respect the repository owner's credentials and suppress deployment-time Git hooks."""
    # 保存 owner 的阶段状态，供 git 后续判断与输出复用
    owner = pwd.getpwuid(repo.stat().st_uid).pw_name
    # 将 command、owner、str、repo、args 交还调用方，作为 git 的处理结果
    return command(["git", "-c", "core.hooksPath=/dev/null", "-C", str(repo), *args], user=owner, label="Git")


def git_file(repo: Path, revision: str, name: str) -> bytes:
    """Read a pinned tracked object; never read a newly edited worktree as release authority."""
    # 将 git、repo、revision、name 交还调用方，作为 git_file 的处理结果
    return git(repo, "show", f"{revision}:{name}")


def path_layout(path: Path) -> dict[str, Any]:
    """Record directory/link identities and access metadata, excluding changing content timestamps."""
    # 经 path.resolve 取得 resolved，供 path_layout 后续步骤使用
    resolved = path.resolve()
    # 为 path_layout 固定 nodes 的成员与顺序，后续处理以此集合为边界
    nodes = {}
    # 逐轮处理 sorted、path、resolved、path.parents、resolved.parents，使 path_layout 按声明的范围推进
    for item in sorted({path, *path.parents, resolved, *resolved.parents}):
        # 依据 item.exists、item.is_symlink 区分处理路径，保证 path_layout 只执行适用分支
        if not item.exists() and not item.is_symlink():
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 经 item.lstat 取得 info，供 path_layout 后续步骤使用
        info = item.lstat()
        # 为 path_layout 固定 nodes[str(item)] 的成员与顺序，后续处理以此集合为边界
        nodes[str(item)] = {
            "device": info.st_dev,
            "inode": info.st_ino,
            "mode": info.st_mode,
            "uid": info.st_uid,
            "gid": info.st_gid,
            "link": os.readlink(item) if item.is_symlink() else None,
            "xattrs": {
                name: os.getxattr(item, name, follow_symlinks=False).hex()
                for name in sorted(os.listxattr(item, follow_symlinks=False))
            },
        }
    # 将 nodes、str、path、resolved、path.exists 交还调用方，作为 path_layout 的处理结果
    return {"path": str(path), "resolved": str(resolved), "existed": path.exists(), "nodes": nodes}


def verify_layout(layout: dict[str, Any]) -> None:
    """Publication may change contents while preserving the configured directory identity and link chain."""
    # 经 path_layout 取得 current，供 verify_layout 后续步骤使用
    current = path_layout(Path(layout["path"]))
    # 在 verify_layout 继续前校验此处约束，失败即停止当前操作
    require(current["resolved"] == layout["resolved"], "Artifact link destination changed")
    # 在 verify_layout 继续前校验此处约束，失败即停止当前操作
    require(
        all(current["nodes"].get(name) == info for name, info in layout["nodes"].items()),
        "Artifact directory, ownership, permissions, ACL or link chain changed",
    )


def tree_digest(root: Path) -> str:
    """Fingerprint directory contents, links and access metadata without exposing file values."""
    # 经 root.resolve 取得 root，供 tree_digest 后续步骤使用
    root = root.resolve()
    # 为 tree_digest 固定 rows 的成员与顺序，后续处理以此集合为边界
    rows = []
    # 逐轮处理 os.walk、root，使 tree_digest 按声明的范围推进
    for directory, folders, files in os.walk(root, followlinks=False):
        # 调用 folders.sort 完成 tree_digest 此阶段的边界操作
        folders.sort()
        # 逐轮处理 Path、directory、name、sorted、folders，使 tree_digest 按声明的范围推进
        for item in [Path(directory), *(Path(directory) / name for name in sorted(folders + files))]:
            # 经 item.lstat 取得 info，供 tree_digest 后续步骤使用
            info = item.lstat()
            # 在 tree_digest 继续前校验此处约束，失败即停止当前操作
            require(
                stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode),
                "Artifact contains an unsupported special file",
            )
            # 通过 rows.append 维护 tree_digest 的阶段集合，使后续成员处理基于最新状态
            rows.append(
                [
                    str(item.relative_to(root)),
                    info.st_mode,
                    info.st_uid,
                    info.st_gid,
                    os.readlink(item) if item.is_symlink() else file_digest(item) if item.is_file() else None,
                    {
                        name: os.getxattr(item, name, follow_symlinks=False).hex()
                        for name in sorted(os.listxattr(item, follow_symlinks=False))
                    },
                ]
            )
    # 将 digest、encode、rows 交还调用方，作为 tree_digest 的处理结果
    return digest(encode(rows))


# 为 linux_deploy 固定 SENSITIVE_ARTIFACT_SUFFIXES 的成员与顺序，后续处理以此集合为边界
SENSITIVE_ARTIFACT_SUFFIXES = {
    ".key",
    ".pem",
    ".crt",
    ".cer",
    ".p12",
    ".pfx",
    ".p7b",
    ".p7c",
    ".der",
    ".jks",
    ".keystore",
}
# 为 linux_deploy 固定 TLS_REFERENCE_FILES 的成员与顺序，后续处理以此集合为边界
TLS_REFERENCE_FILES = {"SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "PIP_CERT", "NODE_EXTRA_CA_CERTS", "CURL_CA_BUNDLE"}


# 定义函数 sensitive_artifact_name，接收 path
def sensitive_artifact_name(path: Path) -> bool:
    # 经 path.name.lower 取得 name，供 sensitive_artifact_name 后续步骤使用
    name = path.name.lower()
    # 将 SENSITIVE_ARTIFACT_SUFFIXES、name.startswith、path.suff… 交还调用方，作为 sensitive_artifact_name 的处理结果
    return (
        path.suffix.lower() in SENSITIVE_ARTIFACT_SUFFIXES
        or name.startswith(".env")
        or name
        in {
            "id_rsa",
            "id_ed25519",
            "id_ecdsa",
            "id_dsa",
            "keyring",
            "credentials",
            "credential",
            "secrets",
            "secret",
            "keys",
            "certs",
            "certificates",
        }
    )


def validate_frontend_materials(root: Path) -> None:
    """Static output is public and must never contain private material that publication could remove."""
    # 逐轮处理 root.rglob，使 validate_frontend_materials 按声明的范围推进
    for item in root.rglob("*"):
        # 在 validate_frontend_materials 继续前校验此处约束，失败即停止当前操作
        require(
            not sensitive_artifact_name(item),
            "Private/certificate material in frontend publication directory; move it to a preserved private path: "
            + str(item),
        )


def publication_references(config: dict[str, Any], repo: Path, config_path: Path | None = None) -> set[Path]:
    """Resolve effective file/ambient references without printing any secret values."""
    # 按此处筛选与映射规则准备 result，限定后续处理的数据范围
    result = {Path(config[key]) for key in ("environment_file", "mysql_defaults_file")}
    # 依据 config_path 区分处理路径，保证 publication_references 只执行适用分支
    if config_path is not None:
        # 通过 result.add 维护 publication_references 的阶段集合，使后续成员处理基于最新状态
        result.add(config_path)
    # 经 application_environment 取得 environment，供 publication_references 后续步骤使用
    environment = application_environment(Path(config["environment_file"]))
    # 逐轮处理 environment.items，使 publication_references 按声明的范围推进
    for key, value in environment.items():
        # 经 key.upper 取得 upper，供 publication_references 后续步骤使用
        upper = key.upper()
        # 保存 selected 的阶段状态，供 publication_references 后续判断与输出复用
        selected = (
            upper in TLS_REFERENCE_FILES
            or upper == "SSL_CERT_DIR"
            or (
                any(marker in upper for marker in ("KEY", "CERT", "CREDENTIAL", "VAULT", "SECRET"))
                and upper.endswith(("_FILE", "_PATH", "_DIRECTORY", "_DIR"))
            )
        )
        # 依据 selected、value 区分处理路径，保证 publication_references 只执行适用分支
        if not selected or not value:
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 保存 paths 的阶段状态，供 publication_references 后续判断与输出复用
        paths = value.split(os.pathsep) if upper == "SSL_CERT_DIR" else [value]
        # 在 publication_references 继续前校验此处约束，失败即停止当前操作
        require(all(paths), "SSL_CERT_DIR contains an implicit empty search path; configure explicit directories")
        # 逐轮处理 paths，使 publication_references 按声明的范围推进
        for text in paths:
            # 经 Path(…).expanduser 取得 path，供 publication_references 后续步骤使用
            path = Path(text).expanduser()
            # 通过 result.add 维护 publication_references 的阶段集合，使后续成员处理基于最新状态
            result.add(path if path.is_absolute() else repo / APP / path)
    # 将 result、path.resolve 交还调用方，作为 publication_references 的处理结果
    return result | {path.resolve() for path in result}


def publication_boundaries(
    config: dict[str, Any], repo: Path, revision: str | None = None, config_path: Path | None = None
) -> None:
    """Refuse publication that could overwrite private paths; this never cleans files."""
    # 经 publication_references 取得 references，供 publication_boundaries 后续步骤使用
    references = publication_references(config, repo, config_path)
    # 逐轮处理 此处限定的输入，使 publication_boundaries 按声明的范围推进
    for key in ("venv", "frontend_dist"):
        # 经 Path(…).resolve 取得 root，供 publication_boundaries 后续步骤使用
        root = Path(config[key]).resolve()
        # 逐轮处理 references，使 publication_boundaries 按声明的范围推进
        for protected in references:
            # 在 publication_boundaries 继续前校验此处约束，失败即停止当前操作
            require(
                not protected.resolve().is_relative_to(root) and not root.is_relative_to(protected.resolve()),
                "Configured private/TLS reference overlaps " + key + ": " + str(protected),
            )
    # 调用 validate_frontend_materials 完成 publication_boundaries 此阶段的边界操作
    validate_frontend_materials(Path(config["frontend_dist"]))
    # 依据 revision 区分处理路径，保证 publication_boundaries 只执行适用分支
    if revision is not None:
        # 经 git(…).decode(…).split 取得 changes，供 publication_boundaries 后续步骤使用
        changes = git(repo, "diff", "--name-only", "-z", "HEAD", revision).decode().split("\0")
        # 逐轮处理 filter、changes，使 publication_boundaries 按声明的范围推进
        for name in filter(None, changes):
            # 保存 target 的阶段状态，供 publication_boundaries 后续判断与输出复用
            target = repo / name
            # 逐轮处理 references，使 publication_boundaries 按声明的范围推进
            for protected in references:
                # 在 publication_boundaries 继续前校验此处约束，失败即停止当前操作
                require(
                    not target.is_relative_to(protected)
                    and not protected.is_relative_to(target)
                    and not target.resolve().is_relative_to(protected.resolve())
                    and not protected.resolve().is_relative_to(target.resolve()),
                    "Git publication changes a protected private path: " + name,
                )
            # Existing private-looking tracked files must not be removed/replaced by a fast-forward.
            if target.exists() and target.name not in {".env.example", ".env.sample", ".env.template"}:
                # 在 publication_boundaries 继续前校验此处约束，失败即停止当前操作
                require(
                    not sensitive_artifact_name(target), "Git publication changes private/certificate material: " + name
                )


def publish_frontend(source: Path, destination: Path) -> None:
    """Update generated files in the existing directory; retain existing directory and file access metadata."""
    # 在 publish_frontend 继续前校验此处约束，失败即停止当前操作
    require(source.is_dir() and destination.is_dir(), "Frontend source/destination must be directories")
    # Static build output must not redirect writes outside the reviewed destination.
    for root in (source, destination):
        # 在 publish_frontend 继续前校验此处约束，失败即停止当前操作
        require(
            not any(item.is_symlink() for item in root.rglob("*")),
            "Nested frontend links need explicit review before an in-place build publication",
        )

    # 保存 template 的阶段状态，供 publish_frontend 后续判断与输出复用
    template = destination / "index.html" if (destination / "index.html").is_file() else None

    # 调用 validate_frontend_materials 完成 publish_frontend 此阶段的边界操作
    validate_frontend_materials(destination)
    # 调用 validate_frontend_materials 完成 publish_frontend 此阶段的边界操作
    validate_frontend_materials(source)

    def copy_new_access(existing: Path, created: Path) -> None:
        """New nodes follow the deployment's access rules without changing any existing node."""
        # 经 existing.stat 取得 info，供 copy_new_access 后续步骤使用
        info = existing.stat()
        # 调用 os.chown 完成 copy_new_access 此阶段的边界操作
        os.chown(created, info.st_uid, info.st_gid)
        # 调用 os.chmod 完成 copy_new_access 此阶段的边界操作
        os.chmod(created, stat.S_IMODE(info.st_mode))
        # Named access ACLs need not have a default/inheritable counterpart.
        # Preserve those rules on newly generated directories/files as well.
        attributes = os.listxattr(existing)
        # 逐轮处理 此处限定的输入，使 copy_new_access 按声明的范围推进
        for name in ("system.posix_acl_access", "system.posix_acl_default"):
            # 依据 name、attributes 区分处理路径，保证 copy_new_access 只执行适用分支
            if name in attributes:
                # 调用 os.setxattr 完成 copy_new_access 此阶段的边界操作
                os.setxattr(created, name, os.getxattr(existing, name))

    # 定义函数 update，接收 incoming, live
    def update(incoming: Path, live: Path) -> None:
        # 经 live.stat 取得 owner，供 update 后续步骤使用
        owner = live.stat()
        # 逐轮处理 sorted、incoming.iterdir，使 update 按声明的范围推进
        for item in sorted(incoming.iterdir()):
            # 保存 target 的阶段状态，供 update 后续判断与输出复用
            target = live / item.name
            # 在 update 继续前校验此处约束，失败即停止当前操作
            require(
                not target.exists() or item.is_dir() == target.is_dir(),
                "Frontend file/directory type changed; review before publication",
            )
            # 依据 item.is_dir 区分处理路径，保证 update 只执行适用分支
            if item.is_dir():
                # 依据 target.exists 区分处理路径，保证 update 只执行适用分支
                if not target.exists():
                    # 调用 target.mkdir 完成 update 此阶段的边界操作
                    target.mkdir(mode=stat.S_IMODE(owner.st_mode))
                    # 调用 copy_new_access 完成 update 此阶段的边界操作
                    copy_new_access(live, target)
                # 调用 update 完成 update 此阶段的边界操作
                update(item, target)
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 在 update 继续前校验此处约束，失败即停止当前操作
                require(item.is_file(), "Frontend build contains a non-file artifact")
                # 经 target.exists 取得 existed，供 update 后续步骤使用
                existed = target.exists()
                # Writing the existing inode retains its owner, mode and ACL; new files
                # inherit the original deployment directory's default ACL and ownership.
                with item.open("rb") as src, target.open("wb") as dst:
                    # 调用 shutil.copyfileobj 完成 update 此阶段的边界操作
                    shutil.copyfileobj(src, dst)
                # 依据 existed 区分处理路径，保证 update 只执行适用分支
                if not existed:
                    # Match the existing served index, independent of the controller's
                    # umask. This never changes an existing file or ancestor's access.
                    if template:
                        # 调用 copy_new_access 完成 update 此阶段的边界操作
                        copy_new_access(template, target)
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else:
                        # 调用 os.chown 完成 update 此阶段的边界操作
                        os.chown(target, owner.st_uid, owner.st_gid)
                        # 调用 os.chmod 完成 update 此阶段的边界操作
                        os.chmod(target, 0o644)
        # 逐轮处理 sorted、live.iterdir，使 update 按声明的范围推进
        for item in sorted(live.iterdir()):
            # 依据 BinOp.exists、incoming、item.name 区分处理路径，保证 update 只执行适用分支
            if not (incoming / item.name).exists():
                # 依据 item.is_dir 区分处理路径，保证 update 只执行适用分支
                if item.is_dir():
                    # Retain existing directory identities even when a build empties them.
                    for child in item.rglob("*"):
                        # 依据 child.is_file 区分处理路径，保证 update 只执行适用分支
                        if child.is_file():
                            # 调用 child.unlink 完成 update 此阶段的边界操作
                            child.unlink()
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # 调用 item.unlink 完成 update 此阶段的边界操作
                    item.unlink()

    # 调用 update 完成 publish_frontend 此阶段的边界操作
    update(source, destination)


def read_environment(path: Path) -> dict[str, str]:
    """Read systemd EnvironmentFile values without shell execution or variable expansion."""
    # 将 parse_environment、path.read_bytes 交还调用方，作为 read_environment 的处理结果
    return parse_environment(path.read_bytes())


def parse_environment(data: bytes, *, include_commented: bool = False) -> dict[str, str]:
    """Parse literal values; inventory mode also records commented parameter names with empty values."""
    # Match the service manager, including CRLF and literal backslashes inside single quotes.
    try:
        # 经 data.decode 取得 source，供 parse_environment 后续步骤使用
        source = data.decode("utf-8")
    # 捕获此处列出的异常，按该分支的规则处理失败
    except UnicodeError:
        # 终止 parse_environment 此条失败路径，将异常交给调用方决定后续处理
        raise DeploymentError("Environment file must contain valid UTF-8") from None
    # 在 parse_environment 继续前校验此处约束，失败即停止当前操作
    require("\x00" not in source and "\ufeff" not in source, "Environment file contains a NUL or byte-order mark")
    # 为 parse_environment 固定 values 的成员与顺序，后续处理以此集合为边界
    values: dict[str, str] = {}
    # 为 parse_environment 固定 (state, key) 的成员与顺序，后续处理以此集合为边界
    state, key = "before_key", ""
    # 为 parse_environment 固定 value 的成员与顺序，后续处理以此集合为边界
    value: list[str] = []
    # 保存 number, start_line 的阶段状态，供 parse_environment 后续判断与输出复用
    number = start_line = 1
    # 保存 trailing 的阶段状态，供 parse_environment 后续判断与输出复用
    trailing: int | None = None
    # 保存 legacy_comments 的阶段状态，供 parse_environment 后续判断与输出复用
    legacy_comments: bool | None = None
    # 逐轮处理 enumerate、source，使 parse_environment 按声明的范围推进
    for index, char in enumerate(source):
        # Physical line numbers identify bad syntax without echoing any secret-bearing input.
        line = number
        # 依据 char、source、index 区分处理路径，保证 parse_environment 只执行适用分支
        if char == "\n" or (char == "\r" and source[index + 1 : index + 2] != "\n"):
            # 推进 number 的累计状态，让后续判定包含本轮处理结果
            number += 1
        # 依据 state 区分处理路径，保证 parse_environment 只执行适用分支
        if state == "before_key":
            # 依据 char 区分处理路径，保证 parse_environment 只执行适用分支
            if char in "#;":
                # 依据 include_commented、match、COMMENTED_ENV_PARAMETER.match、source、ind… 区分处理路径，保证 parse_environment 只执行适…
                if include_commented and (match := COMMENTED_ENV_PARAMETER.match(source, index)):
                    # Names only: a commented placeholder need not contain a valid runtime value.
                    values.setdefault(match[1], "")
                # 保存 state 的阶段状态，供 parse_environment 后续判断与输出复用
                state = "comment"
            # 依据 char 区分处理路径，保证 parse_environment 只执行适用分支
            elif char not in " \t\r\n":
                # 为 parse_environment 固定 (state, key, start_line) 的成员与顺序，后续处理以此集合为边界
                state, key, start_line = "key", char, line
        # 依据 state 区分处理路径，保证 parse_environment 只执行适用分支
        elif state == "key":
            # 依据 char 区分处理路径，保证 parse_environment 只执行适用分支
            if char == "=":
                # 经 key.rstrip 取得 key，供 parse_environment 后续步骤使用
                key = key.rstrip(" \t")
                # 在 parse_environment 继续前校验此处约束，失败即停止当前操作
                require(
                    bool(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key)), f"Invalid environment key at line {start_line}"
                )
                # 为 parse_environment 固定 (state, value, trailing) 的成员与顺序，后续处理以此集合为边界
                state, value, trailing = "before_value", [], None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 在 parse_environment 继续前校验此处约束，失败即停止当前操作
                require(char not in "\r\n", f"Unsupported environment-file syntax at line {start_line}")
                # 推进 key 的累计状态，让后续判定包含本轮处理结果
                key += char
        # 依据 state 区分处理路径，保证 parse_environment 只执行适用分支
        elif state in {"before_value", "value"}:
            # 依据 char 区分处理路径，保证 parse_environment 只执行适用分支
            if char in "\r\n":
                # Trim only unescaped trailing whitespace; quoted/escaped spaces remain significant.
                values[key] = "".join(value[:trailing] if state == "value" and trailing is not None else value)
                # 保存 state 的阶段状态，供 parse_environment 后续判断与输出复用
                state = "before_key"
            # 依据 char 区分处理路径，保证 parse_environment 只执行适用分支
            elif char == "\\":
                # 为 parse_environment 固定 (state, trailing) 的成员与顺序，后续处理以此集合为边界
                state, trailing = "escape", None
            # 依据 state、char 区分处理路径，保证 parse_environment 只执行适用分支
            elif state == "before_value" and char in "'\"":
                # 保存 state 的阶段状态，供 parse_environment 后续判断与输出复用
                state = "single" if char == "'" else "double"
            # 依据 state、char 区分处理路径，保证 parse_environment 只执行适用分支
            elif state == "before_value" and char in " \t":
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # Quotes after the first unquoted character are literal, as in unquoted JSON.
                if char not in " \t":
                    # 保存 trailing 的阶段状态，供 parse_environment 后续判断与输出复用
                    trailing = None
                # 依据 trailing 区分处理路径，保证 parse_environment 只执行适用分支
                elif trailing is None:
                    # 经 len 取得 trailing，供 parse_environment 后续步骤使用
                    trailing = len(value)
                # 通过 value.append 维护 parse_environment 的阶段集合，使后续成员处理基于最新状态
                value.append(char)
                # 保存 state 的阶段状态，供 parse_environment 后续判断与输出复用
                state = "value"
        # 依据 state 区分处理路径，保证 parse_environment 只执行适用分支
        elif state == "escape":
            # Outside quotes, backslash escapes any next character; an escaped newline is removed.
            if char not in "\r\n":
                # 通过 value.append 维护 parse_environment 的阶段集合，使后续成员处理基于最新状态
                value.append(char)
            # 保存 state 的阶段状态，供 parse_environment 后续判断与输出复用
            state = "value"
        # 依据 state 区分处理路径，保证 parse_environment 只执行适用分支
        elif state == "single":
            # Single-quoted JSON, passwords and multiline values are completely literal.
            if char == "'":
                # 保存 state 的阶段状态，供 parse_environment 后续判断与输出复用
                state = "before_value"
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 通过 value.append 维护 parse_environment 的阶段集合，使后续成员处理基于最新状态
                value.append(char)
        # 依据 state 区分处理路径，保证 parse_environment 只执行适用分支
        elif state == "double":
            # 依据 char 区分处理路径，保证 parse_environment 只执行适用分支
            if char == '"':
                # 保存 state 的阶段状态，供 parse_environment 后续判断与输出复用
                state = "before_value"
            # 依据 char 区分处理路径，保证 parse_environment 只执行适用分支
            elif char == "\\":
                # 保存 state 的阶段状态，供 parse_environment 后续判断与输出复用
                state = "double_escape"
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 通过 value.append 维护 parse_environment 的阶段集合，使后续成员处理基于最新状态
                value.append(char)
        # 依据 state 区分处理路径，保证 parse_environment 只执行适用分支
        elif state == "double_escape":
            # systemd follows shell double-quote escapes, not Python/JSON unicode_escape rules.
            if char in '"\\`$':
                # 通过 value.append 维护 parse_environment 的阶段集合，使后续成员处理基于最新状态
                value.append(char)
            # 依据 char 区分处理路径，保证 parse_environment 只执行适用分支
            elif char != "\n":
                # 通过 value.extend 维护 parse_environment 的阶段集合，使后续成员处理基于最新状态
                value.extend(("\\", char))
            # 保存 state 的阶段状态，供 parse_environment 后续判断与输出复用
            state = "double"
        # 依据 state 区分处理路径，保证 parse_environment 只执行适用分支
        elif state == "comment":
            # Inventory checks presence, independently of whether systemd enables the following line.
            if char == "\\" and not include_commented:
                # 保存 state 的阶段状态，供 parse_environment 后续判断与输出复用
                state = "comment_escape"
            # 依据 char 区分处理路径，保证 parse_environment 只执行适用分支
            elif char in "\r\n":
                # 保存 state 的阶段状态，供 parse_environment 后续判断与输出复用
                state = "before_key"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # systemd 254 changed comment continuation; ask the running manager only for this rare syntax.
            state = "comment"
            # 依据 char 区分处理路径，保证 parse_environment 只执行适用分支
            if char in "\r\n":
                # 依据 legacy_comments 区分处理路径，保证 parse_environment 只执行适用分支
                if legacy_comments is None:
                    # 经 systemctl(…).decode(…).strip 取得 manager，供 parse_environment 后续步骤使用
                    manager = systemctl("show", "--property=Version", "--value").decode().strip()
                    # 经 re.match 取得 major，供 parse_environment 后续步骤使用
                    major = re.match(r"v?(\d+)(?:\D|$)", manager)
                    # 在 parse_environment 继续前校验此处约束，失败即停止当前操作
                    require(major is not None, "Cannot determine systemd comment-continuation semantics")
                    # 核对 major 满足 parse_environment 的预期契约
                    assert major is not None
                    # 保存 legacy_comments 的阶段状态，供 parse_environment 后续判断与输出复用
                    legacy_comments = int(major[1]) < 254
                # 依据 legacy_comments 区分处理路径，保证 parse_environment 只执行适用分支
                if not legacy_comments:
                    # 保存 state 的阶段状态，供 parse_environment 后续判断与输出复用
                    state = "before_key"
    # Fail on incomplete input instead of silently guessing a truncated password or private key.
    require(
        state not in {"key", "single", "double", "escape", "double_escape"},
        f"Unfinished environment value at line {start_line}",
    )
    # 依据 state 区分处理路径，保证 parse_environment 只执行适用分支
    if state in {"before_value", "value"}:
        # 经 Constant.join 取得 values[key]，供 parse_environment 后续步骤使用
        values[key] = "".join(value[:trailing] if state == "value" and trailing is not None else value)
    # 将 values 交还调用方，作为 parse_environment 的处理结果
    return values


def report_environment_parameters(difference: dict[str, Any]) -> None:
    """Show only parameter names, keeping private values out of terminal output and plan JSON."""
    # 调用 progress 完成 report_environment_parameters 此阶段的边界操作
    progress(ui("环境参数检查：", "Environment parameter check: ") + difference["file"])
    # 依据 difference 区分处理路径，保证 report_environment_parameters 只执行适用分支
    if difference["missing"]:
        # 保存 names 的阶段状态，供 report_environment_parameters 后续判断与输出复用
        names = "、".join(difference["missing"]) if LANGUAGE == "zh" else ", ".join(difference["missing"])
        # 调用 progress 完成 report_environment_parameters 此阶段的边界操作
        progress(
            ui(
                f"配置文件缺失 {names} 参数，请确认是否需要补充。",
                f"Configuration is missing parameters {names}; please confirm whether to add them.",
            )
        )
    # 依据 difference 区分处理路径，保证 report_environment_parameters 只执行适用分支
    if difference["extra"]:
        # 保存 names 的阶段状态，供 report_environment_parameters 后续判断与输出复用
        names = "、".join(difference["extra"]) if LANGUAGE == "zh" else ", ".join(difference["extra"])
        # 调用 progress 完成 report_environment_parameters 此阶段的边界操作
        progress(
            ui(
                f"配置文件多出 {names} 参数，请确认是否需要移除。",
                f"Configuration has extra parameters {names}; please confirm whether to remove them.",
            )
        )
    # 依据 difference 区分处理路径，保证 report_environment_parameters 只执行适用分支
    if not difference["missing"] and not difference["extra"]:
        # 调用 progress 完成 report_environment_parameters 此阶段的边界操作
        progress(ui("未发现参数差异。", "No parameter differences found."))


def confirm_environment_parameters(difference: dict[str, Any]) -> bool:
    """Require an explicit terminal choice for differences before any deployment preparation."""
    # 调用 report_environment_parameters 完成 confirm_environment_parameters 此阶段的边界操作
    report_environment_parameters(difference)
    # 根据 difference 识别可提前完成的路径，避免继续执行后续步骤
    if not difference["missing"] and not difference["extra"]:
        # 将 此分支约定的值 交还调用方，作为 confirm_environment_parameters 的处理结果
        return False
    # 经 ui 取得 cancelled，供 confirm_environment_parameters 后续步骤使用
    cancelled = ui(
        "已中断升级，请核对环境配置后重新执行；尚未停止服务。",
        "Deployment cancelled; review the environment file and rerun. Services have not been stopped.",
    )
    # 在 confirm_environment_parameters 继续前校验此处约束，失败即停止当前操作
    require(
        sys.stdin.isatty(),
        ui(
            "存在环境参数差异，非交互执行不能自动跳过。请核对配置或在终端重新执行。",
            "Environment parameter differences cannot be skipped unattended. Review the configuration or rerun in a terminal.",
        ),
    )
    # 逐轮处理 此处限定的输入，使 confirm_environment_parameters 按声明的范围推进
    while True:
        # 通过 print 交付 confirm_environment_parameters 的输出，使调用方或后续步骤取得结果
        print(
            ui(
                "是否跳过上述参数差异提示并继续升级？输入 y 继续，n 或回车中断后自行配置 [y/N] ",
                "Skip these parameter warnings and continue? Enter y to continue, or n/Enter to cancel and review configuration [y/N] ",
            ),
            end="",
            file=sys.stderr,
            flush=True,
        )
        # 经 sys.stdin.readline 取得 answer，供 confirm_environment_parameters 后续步骤使用
        answer = sys.stdin.readline()
        # 在 confirm_environment_parameters 继续前校验此处约束，失败即停止当前操作
        require(bool(answer), cancelled)
        # 经 answer.strip(…).lower 取得 answer，供 confirm_environment_parameters 后续步骤使用
        answer = answer.strip().lower()
        # 依据 answer 区分处理路径，保证 confirm_environment_parameters 只执行适用分支
        if answer in {"y", "yes"}:
            # 调用 progress 完成 confirm_environment_parameters 此阶段的边界操作
            progress(
                ui(
                    "本次已确认跳过环境参数差异提示，继续升级。",
                    "Environment parameter warnings acknowledged for this deployment; continuing.",
                )
            )
            # 将 此分支约定的值 交还调用方，作为 confirm_environment_parameters 的处理结果
            return True
        # 在 confirm_environment_parameters 继续前校验此处约束，失败即停止当前操作
        require(answer not in {"", "n", "no"}, cancelled)
        # 调用 progress 完成 confirm_environment_parameters 此阶段的边界操作
        progress(ui("请输入 y 或 n；直接回车中断升级。", "Enter y or n; press Enter to cancel deployment."))


def read_frontend_environment(path: Path) -> dict[str, str]:
    """Retain the existing conservative dotenv guard for Vite's separate private input files."""
    # Vite uses dotenv/expansion rather than systemd; do not reinterpret these files as service settings.
    values: dict[str, str] = {}
    # 逐轮处理 enumerate、path.read_text(…).splitlines、path.read_text，使 read_frontend_environment 按声明的范围推进
    for number, line in enumerate(path.read_text().splitlines(), 1):
        # 经 line.strip 取得 line，供 read_frontend_environment 后续步骤使用
        line = line.strip()
        # 依据 line、line.startswith 区分处理路径，保证 read_frontend_environment 只执行适用分支
        if not line or line.startswith("#"):
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 经 re.fullmatch 取得 match，供 read_frontend_environment 后续步骤使用
        match = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)=(.*)", line)
        # 用 match 守住此处前置约束，不满足合法路径时立即拒绝继续
        if match is None:
            # 终止 read_frontend_environment 此条失败路径，将异常交给调用方决定后续处理
            raise DeploymentError(f"Unsupported environment-file syntax at line {number}")
        # 经 match.groups 取得 (key, value)，供 read_frontend_environment 后续步骤使用
        key, value = match.groups()
        # 经 value.strip 取得 value，供 read_frontend_environment 后续步骤使用
        value = value.strip()
        # 依据 value.startswith 区分处理路径，保证 read_frontend_environment 只执行适用分支
        if value.startswith(("'", '"')):
            # 在 read_frontend_environment 继续前校验此处约束，失败即停止当前操作
            require(
                len(value) >= 2 and value[-1] == value[0], f"Multiline/unfinished environment value at line {number}"
            )
            # 保存 value 的阶段状态，供 read_frontend_environment 后续判断与输出复用
            value = value[1:-1]
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 在 read_frontend_environment 继续前校验此处约束，失败即停止当前操作
            require(not re.search(r"\s+#", value), f"Use a separate comment line at line {number}")
        # 在 read_frontend_environment 继续前校验此处约束，失败即停止当前操作
        require("\\" not in value, f"Escaped environment values need normalization at line {number}")
        # 在 read_frontend_environment 继续前校验此处约束，失败即停止当前操作
        require("${" not in value and "\x00" not in value, f"Environment expansion is unsupported at line {number}")
        # 保存 values[key] 的阶段状态，供 read_frontend_environment 后续判断与输出复用
        values[key] = value
    # 将 values 交还调用方，作为 read_frontend_environment 的处理结果
    return values


def systemctl(*args: str) -> bytes:
    """Manage only explicit unit names through the system manager."""
    # 将 command、args 交还调用方，作为 systemctl 的处理结果
    return command(["systemctl", "--no-pager", *args], label="systemd", timeout=150)


def empty_unit_credentials(name: str, field: str) -> bool:
    """Resolve unprintable credential arrays without exposing their names, paths or bytes."""
    # 在 empty_unit_credentials 继续前校验此处约束，失败即停止当前操作
    require(bool(UNIT_RE.fullmatch(name)), "Invalid service name")
    # 在 empty_unit_credentials 继续前校验此处约束，失败即停止当前操作
    require(field in {
        "LoadCredential", "LoadCredentialEncrypted", "SetCredential", "SetCredentialEncrypted", "ImportCredential",
    }, "Invalid credential property")
    # 保存 label 的阶段状态，供 empty_unit_credentials 后续判断与输出复用
    label = "systemd credential metadata: " + name + "/" + field

    # 定义函数 query，封装此处处理步骤
    def query(*args: str) -> dict[str, Any]:
        # 经 command 取得 raw，供 query 后续步骤使用
        raw = command(["busctl", "--system", "--json=short", *args], label=label)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 恢复 reply 的结构化输入，后续逻辑只处理解析后的数据形状
            reply = json.loads(raw)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except (ValueError, UnicodeError):
            # 终止 query 此条失败路径，将异常交给调用方决定后续处理
            raise DeploymentError("Invalid " + label) from None
        # 在 query 继续前校验此处约束，失败即停止当前操作
        require(isinstance(reply, dict), "Invalid " + label)
        # 将 cast、reply、dict、str、Any 交还调用方，作为 query 的处理结果
        return cast(dict[str, Any], reply)

    # 经 query 取得 unit，供 empty_unit_credentials 后续步骤使用
    unit = query(
        "call", "org.freedesktop.systemd1", "/org/freedesktop/systemd1",
        "org.freedesktop.systemd1.Manager", "LoadUnit", "s", name,
    )
    # 经 unit.get 取得 paths，供 empty_unit_credentials 后续步骤使用
    paths = unit.get("data")
    # 在 empty_unit_credentials 继续前校验此处约束，失败即停止当前操作
    require(
        unit.get("type") == "o" and isinstance(paths, list) and len(paths) == 1
        and isinstance(paths[0], str) and paths[0].startswith("/org/freedesktop/systemd1/unit/"),
        "Invalid " + label,
    )
    # 保存 path 的阶段状态，供 empty_unit_credentials 后续判断与输出复用
    path = cast(list[str], paths)[0]
    # 经 query 取得 value，供 empty_unit_credentials 后续步骤使用
    value = query(
        "get-property", "org.freedesktop.systemd1", path, "org.freedesktop.systemd1.Service", field,
    )
    # 在 empty_unit_credentials 继续前校验此处约束，失败即停止当前操作
    require(
        isinstance(value.get("type"), str) and value["type"].startswith("a")
        and isinstance(value.get("data"), list),
        "Invalid " + label,
    )
    # 将 value 交还调用方，作为 empty_unit_credentials 的处理结果
    return not value["data"]


def unit_info(name: str) -> dict[str, str]:
    """Read effective properties, including drop-ins; never print inline environment secrets."""
    # 在 unit_info 继续前校验此处约束，失败即停止当前操作
    require(bool(UNIT_RE.fullmatch(name)), "Invalid service name; wildcards and shell characters are forbidden")
    # 保存 properties 的阶段状态，供 unit_info 后续判断与输出复用
    properties = "Id,LoadState,ActiveState,SubState,MainPID,User,WorkingDirectory,ExecStart,ExecStartPre,ExecStartPost,ExecStop,ExecStopPost,EnvironmentFiles,Environment,FragmentPath,DropInPaths,TriggeredBy,KillMode"
    # 经 systemctl(…).decode(…).splitlines 取得 lines，供 unit_info 后续步骤使用
    lines = systemctl("show", "--property=" + properties, name).decode().splitlines()
    # 经 dict 取得 info，供 unit_info 后续步骤使用
    info = dict(line.split("=", 1) for line in lines if "=" in line)
    # systemd also reports the last process PID/timestamps inside ExecStart; those are not unit configuration.
    for key in ("ExecStart", "ExecStartPre", "ExecStartPost", "ExecStop", "ExecStopPost"):
        # 经 re.sub 取得 info[key]，供 unit_info 后续步骤使用
        info[key] = re.sub(r" ; start_time=[^}]*", " ", info.get(key, ""))
    # 将 info 交还调用方，作为 unit_info 的处理结果
    return info


def discover(repo: Path) -> list[dict[str, Any]]:
    """Find services by real working directory and entry point, regardless of their names."""
    # 经 BinOp.resolve 取得 app，供 discover 后续步骤使用
    app = (repo / APP).resolve()
    # 经 systemctl(…).decode 取得 listing，供 discover 后续步骤使用
    listing = systemctl("list-units", "--all", "--type=service", "--plain", "--no-legend").decode()
    # 经 systemctl(…).decode 取得 installed，供 discover 后续步骤使用
    installed = systemctl("list-unit-files", "--type=service", "--no-legend").decode()
    # 按此处筛选与映射规则准备 names，限定后续处理的数据范围
    names = {line.split()[0] for line in (listing + "\n" + installed).splitlines() if line.split()}
    # 为 discover 固定 result 的成员与顺序，后续处理以此集合为边界
    result = []
    # 逐轮处理 sorted、names，使 discover 按声明的范围推进
    for name in sorted(names):
        # 依据 name、UNIT_RE.fullmatch 区分处理路径，保证 discover 只执行适用分支
        if not UNIT_RE.fullmatch(name) or "@.service" in name:
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 经 unit_info 取得 info，供 discover 后续步骤使用
        info = unit_info(name)
        # 依据 info.get、app、Path(…).resolve、Path 区分处理路径，保证 discover 只执行适用分支
        if info.get("WorkingDirectory") and Path(info["WorkingDirectory"]).resolve() == app:
            # 经 next 取得 role，供 discover 后续步骤使用
            role = next(
                (role for role, entry in SERVICE_ENTRIES.items() if entry in info.get("ExecStart", "")), "unknown"
            )
            # 通过 result.append 维护 discover 的阶段集合，使后续成员处理基于最新状态
            result.append(
                {
                    "name": info["Id"],
                    "role": role,
                    "user": info.get("User") or "root",
                    "working_directory": str(app),
                    "active": info.get("ActiveState"),
                    "environment_files": info.get("EnvironmentFiles", ""),
                }
            )
    # 将 result 交还调用方，作为 discover 的处理结果
    return result


def load_config(path: Path, repo: Path, *, role_validator: Any = None) -> dict[str, Any]:
    """Validate local deployment selectors before creating state or changing any service."""
    # 调用 private_file 完成 load_config 此阶段的边界操作
    private_file(path)
    # 恢复 config 的结构化输入，后续逻辑只处理解析后的数据形状
    config: dict[str, Any] = json.loads(path.read_text())
    # 在 load_config 继续前校验此处约束，失败即停止当前操作
    require(config.get("format_version") == FORMAT, "Unsupported deployment configuration version")
    # 在 load_config 继续前校验此处约束，失败即停止当前操作
    require(
        absolute(config["project_dir"]).resolve() == repo.resolve(), "Configuration belongs to a different checkout"
    )
    # 在 load_config 继续前校验此处约束，失败即停止当前操作
    require(
        config.get("manager") == "systemd",
        "Only systemd is supported; Supervisor/Compose/nohup need an explicit adapter",
    )
    # 在 load_config 继续前校验此处约束，失败即停止当前操作
    require(
        config.get("single_host_writers") is True,
        "Confirm that this profile covers every writer to this database; multi-host upgrades need coordinated maintenance",
    )
    # 在 load_config 继续前校验此处约束，失败即停止当前操作
    require(
        bool(IDENTIFIER.fullmatch(config["database"]))
        and config["database"].lower() not in {"mysql", "sys", "information_schema", "performance_schema"},
        "System/non-application database is forbidden",
    )
    # 逐轮处理 此处限定的输入，使 load_config 按声明的范围推进
    for key in ("state_dir", "python", "venv", "environment_file", "frontend_dist", "mysql_defaults_file"):
        # 调用 absolute 完成 load_config 此阶段的边界操作
        absolute(config[key])
    # 经 Path 取得 state，供 load_config 后续步骤使用
    state = Path(config["state_dir"])
    # 在 load_config 继续前校验此处约束，失败即停止当前操作
    require(not state.resolve().is_relative_to(repo.resolve()), "Deployment state must be outside the Git checkout")
    # 逐轮处理 此处限定的输入，使 load_config 按声明的范围推进
    for key in ("venv", "frontend_dist"):
        # 经 Path 取得 item，供 load_config 后续步骤使用
        item = Path(config[key])
        # 在 load_config 继续前校验此处约束，失败即停止当前操作
        require(len(item.parts) >= 4 and item != repo and item != repo / APP, f"Unsafe {key} destination")
        # 在 load_config 继续前校验此处约束，失败即停止当前操作
        require(not state.resolve().is_relative_to(item.resolve()), f"State cannot be inside {key}")
        # 在 load_config 继续前校验此处约束，失败即停止当前操作
        require(not item.resolve().is_relative_to(state / "runs"), f"{key} cannot overwrite private checkpoints")
    # 在 load_config 继续前校验此处约束，失败即停止当前操作
    require(Path(config["venv"]) != Path(config["frontend_dist"]), "Venv and frontend destinations must differ")
    # Artifact publication must not overlap source, secrets, another artifact or its phase journals.
    destinations = [Path(config[key]) for key in ("venv", "frontend_dist")]
    # 逐轮处理 destinations，使 load_config 按声明的范围推进
    for item in destinations:
        # 在 load_config 继续前校验此处约束，失败即停止当前操作
        require(
            not Path(config["environment_file"]).resolve().is_relative_to(item.resolve()),
            "An artifact contains the private environment file",
        )
        # 在 load_config 继续前校验此处约束，失败即停止当前操作
        require(
            not any(other != item and other.resolve().is_relative_to(item.resolve()) for other in destinations),
            "Artifact destinations overlap",
        )
        # 依据 item.is_relative_to、repo 区分处理路径，保证 load_config 只执行适用分支
        if item.is_relative_to(repo):
            # 经 item.relative_to(…).as_posix 取得 relative，供 load_config 后续步骤使用
            relative = item.relative_to(repo).as_posix()
            # 在 load_config 继续前校验此处约束，失败即停止当前操作
            require(
                not git(repo, "ls-files", "--", relative, relative + "/"),
                "Artifact destination contains tracked project files",
            )
    # 在 load_config 继续前校验此处约束，失败即停止当前操作
    require(1 <= config.get("api_workers", 2) <= 32, "api_workers must be 1..32")
    # 在 load_config 继续前校验此处约束，失败即停止当前操作
    require(
        all(
            type(config.get(key, default)) is int and config.get(key, default) >= 128
            for key, default in (("api_memory_max_mb", 1024), ("poller_memory_max_mb", 384))
        ),
        "Service memory limits must be integer MiB >= 128",
    )
    # 在 load_config 继续前校验此处约束，失败即停止当前操作
    require(config["api_services"] and config["poller_services"], "List at least one API and one Poller service")
    # 保存 names 的阶段状态，供 load_config 后续判断与输出复用
    names = config["api_services"] + config["poller_services"]
    # 调用 BoolOp 完成 load_config 此阶段的边界操作
    (role_validator or validate_service_roles)(config)
    # 在 load_config 继续前校验此处约束，失败即停止当前操作
    require(
        len(set(names)) == len(names) and all(UNIT_RE.fullmatch(name) for name in names),
        "Service names must be unique, explicit .service units",
    )
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 调用 pwd.getpwnam 完成 load_config 此阶段的边界操作
        pwd.getpwnam(config["runtime_user"])
    # 捕获此处列出的异常，按该分支的规则处理失败
    except KeyError as error:
        # 终止 load_config 此条失败路径，将异常交给调用方决定后续处理
        raise DeploymentError("Create the configured runtime account before application installation") from error
    # 在 load_config 继续前校验此处约束，失败即停止当前操作
    require(10 <= config.get("health_timeout", 120) <= 600, "health_timeout must be 10..600 seconds")
    # 经 urlparse 取得 address，供 load_config 后续步骤使用
    address = urlparse(config["health_url"])
    # 在 load_config 继续前校验此处约束，失败即停止当前操作
    require(
        address.scheme == "http" and address.hostname in {"127.0.0.1", "::1", "localhost"} and not address.username,
        "Use the application's direct loopback HTTP readiness URL, without credentials or Nginx",
    )
    # 调用 private_file 完成 load_config 此阶段的边界操作
    private_file(Path(config["mysql_defaults_file"]))
    # 经 Path 取得 environment，供 load_config 后续步骤使用
    environment = Path(config["environment_file"])
    # 在 load_config 继续前校验此处约束，失败即停止当前操作
    require(environment.is_file(), "Prepare the private application environment file first")
    # 在 load_config 继续前校验此处约束，失败即停止当前操作
    require(environment.stat().st_mode & 0o007 == 0, "The application environment must not be readable by other users")
    # 将 config 交还调用方，作为 load_config 的处理结果
    return config


def unit_log_files(source: str, name: str, user: str) -> list[Path]:
    """Read effective file stdout/stderr destinations without executing unit content."""
    # 经 pwd.getpwnam 取得 identity，供 unit_log_files 后续步骤使用
    identity = pwd.getpwnam(user)
    # 经 name.removesuffix 取得 stem，供 unit_log_files 后续步骤使用
    stem = name.removesuffix(".service")
    # 经 stem.partition 取得 (prefix, _, instance)，供 unit_log_files 后续步骤使用
    prefix, _, instance = stem.partition("@")
    # 为 unit_log_files 固定 specifiers 的成员与顺序，后续处理以此集合为边界
    specifiers = {
        "%": "%", "n": name, "N": stem, "p": prefix, "P": prefix,
        "i": instance, "I": instance, "u": user, "U": str(identity.pw_uid),
        "h": identity.pw_dir, "H": os.uname().nodename,
        "L": "/var/log", "S": "/var/lib", "C": "/var/cache", "E": "/etc", "t": "/run",
    }

    # 定义函数 expand，接收 match
    def expand(match: re.Match[str]) -> str:
        # 在 expand 继续前校验此处约束，失败即停止当前操作
        require(match[1] in specifiers, "Unsupported systemd specifier in application log destination")
        # 将 specifiers、match 交还调用方，作为 expand 的处理结果
        return specifiers[match[1]]

    # 为 unit_log_files 固定 settings 的成员与顺序，后续处理以此集合为边界
    settings: dict[str, str] = {}
    # 保存 section 的阶段状态，供 unit_log_files 后续判断与输出复用
    section = ""
    # 保存 continued 的阶段状态，供 unit_log_files 后续判断与输出复用
    continued = ""
    # 逐轮处理 source.splitlines，使 unit_log_files 按声明的范围推进
    for line in source.splitlines():
        # 保存 text 的阶段状态，供 unit_log_files 后续判断与输出复用
        text = continued + line.strip()
        # 依据 len、text、text.rstrip 区分处理路径，保证 unit_log_files 只执行适用分支
        if len(text) - len(text.rstrip("\\")) & 1:
            # 保存 continued 的阶段状态，供 unit_log_files 后续判断与输出复用
            continued = text[:-1] + " "
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 保存 continued 的阶段状态，供 unit_log_files 后续判断与输出复用
        continued = ""
        # 依据 text、text.startswith 区分处理路径，保证 unit_log_files 只执行适用分支
        if not text or text.startswith(("#", ";")):
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 依据 text.startswith、text.endswith 区分处理路径，保证 unit_log_files 只执行适用分支
        if text.startswith("[") and text.endswith("]"):
            # 保存 section 的阶段状态，供 unit_log_files 后续判断与输出复用
            section = text
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 依据 section、text 区分处理路径，保证 unit_log_files 只执行适用分支
        if section != "[Service]" or "=" not in text:
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 经 text.split 取得 (key, value)，供 unit_log_files 后续步骤使用
        key, value = text.split("=", 1)
        # 依据 key.strip 区分处理路径，保证 unit_log_files 只执行适用分支
        if key.strip() in {"StandardOutput", "StandardError"}:
            # 保存 settings[key.strip()] 的阶段状态，供 unit_log_files 后续判断与输出复用
            settings[key.strip()] = parse_environment(("LOG=" + value.strip() + "\n").encode())["LOG"]
    # 为 unit_log_files 固定 result 的成员与顺序，后续处理以此集合为边界
    result: list[Path] = []
    # 逐轮处理 此处限定的输入，使 unit_log_files 按声明的范围推进
    for key in ("StandardOutput", "StandardError"):
        # 经 settings.get 取得 value，供 unit_log_files 后续步骤使用
        value = settings.get(key, "")
        # 依据 key、value 区分处理路径，保证 unit_log_files 只执行适用分支
        if key == "StandardError" and value in {"", "inherit"}:
            # 经 settings.get 取得 value，供 unit_log_files 后续步骤使用
            value = settings.get("StandardOutput", "")
        # 依据 value.startswith 区分处理路径，保证 unit_log_files 只执行适用分支
        if not value.startswith(("append:", "file:", "truncate:")):
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 保存 raw 的阶段状态，供 unit_log_files 后续判断与输出复用
        raw = value.partition(":")[2]
        # 依据 raw.startswith 区分处理路径，保证 unit_log_files 只执行适用分支
        if raw.startswith(("'", '"')):
            # 保存 raw 的阶段状态，供 unit_log_files 后续判断与输出复用
            raw = parse_environment(("LOG=" + raw + "\n").encode())["LOG"]
        # 经 Path 取得 path，供 unit_log_files 后续步骤使用
        path = Path(re.sub(r"%(.)", expand, raw))
        # 在 unit_log_files 继续前校验此处约束，失败即停止当前操作
        require(path.is_absolute(), "Application file log destination must be absolute")
        # 依据 path、result 区分处理路径，保证 unit_log_files 只执行适用分支
        if path not in result:
            # 通过 result.append 维护 unit_log_files 的阶段集合，使后续成员处理基于最新状态
            result.append(path)
    # 将 result 交还调用方，作为 unit_log_files 的处理结果
    return result


def http_log_configuration(app: Path, entry: str) -> Path | None:
    """Locate a declared Uvicorn logging file without interpreting command content."""
    # 经 re.search 取得 match，供 http_log_configuration 后续步骤使用
    match = re.search(r'''--log-config(?:=|\s+)("(?:\\.|[^"\\])*"|'[^']*'|[^\s;]+)''', entry)
    # 根据 match 识别可提前完成的路径，避免继续执行后续步骤
    if match is None:
        # 将 此分支约定的值 交还调用方，作为 http_log_configuration 的处理结果
        return None
    # 经 Path 取得 filename，供 http_log_configuration 后续步骤使用
    filename = Path(shlex.split(match[1])[0])
    # 将 filename、filename.is_absolute、app 交还调用方，作为 http_log_configuration 的处理结果
    return filename if filename.is_absolute() else app / filename


def http_log_files(config: dict[str, Any], app: Path, entry: str) -> list[Path]:
    """Inspect only handler filenames; never print logging configuration credentials."""
    # 经 http_log_configuration 取得 filename，供 http_log_files 后续步骤使用
    filename = http_log_configuration(app, entry)
    # 根据 filename 识别可提前完成的路径，避免继续执行后续步骤
    if filename is None:
        # 将 此分支约定的值 交还调用方，作为 http_log_files 的处理结果
        return []
    # 固定 code 的完整文本契约，避免处理时改变原有语法或占位符
    code = """import json,pathlib,sys
try:
 p=pathlib.Path(sys.argv[1])
 if p.suffix.lower()=='.json': value=json.loads(p.read_text())
 elif p.suffix.lower() in {'.yaml','.yml'}:
  import yaml
  value=yaml.safe_load(p.read_text())
 else: raise ValueError('unsupported format')
 assert isinstance(value,dict) and isinstance(value.get('handlers',{}),dict)
 paths=[v['filename'] for v in value.get('handlers',{}).values() if isinstance(v,dict) and isinstance(v.get('filename'),str)]
 print(json.dumps(paths))
except Exception:
 print('HTTP log destination inspection failed; configuration values are hidden',file=sys.stderr); sys.exit(1)
"""
    # 恢复 values 的结构化输入，后续逻辑只处理解析后的数据形状
    values = json.loads(command(
        [str(Path(config["venv"]) / "bin/python"), "-c", code, str(filename)],
        cwd=app, user=config["runtime_user"], env=application_environment(Path(config["environment_file"])),
        label="HTTP log destinations",
    ))
    # 在 http_log_files 继续前校验此处约束，失败即停止当前操作
    require(isinstance(values, list) and all(isinstance(item, str) for item in values), "Invalid HTTP log destinations")
    # 将 item、values、Path(…).is_absolute、Path、app 交还调用方，作为 http_log_files 的处理结果
    return [Path(item) if Path(item).is_absolute() else app / item for item in values]


def application_logs(config: dict[str, Any], repo: Path) -> str:
    """Show configured application files plus systemd events, preserving the logging setup."""
    # 经 BinOp.resolve 取得 app，供 application_logs 后续步骤使用
    app = (repo / APP).resolve()
    # 经 publication_references 取得 protected，供 application_logs 后续步骤使用
    protected = publication_references(config, repo)
    # 为 application_logs 固定 sources 的成员与顺序，后续处理以此集合为边界
    sources: dict[Path, str] = {}
    # 为 application_logs 固定 warnings 的成员与顺序，后续处理以此集合为边界
    warnings: list[str] = []
    # 保存 names 的阶段状态，供 application_logs 后续判断与输出复用
    names = config["api_services"] + config["poller_services"]
    # 逐轮处理 names，使 application_logs 按声明的范围推进
    for name in names:
        # 经 unit_info 取得 info，供 application_logs 后续步骤使用
        info = unit_info(name)
        # 依据 info.get 区分处理路径，保证 application_logs 只执行适用分支
        if info.get("LoadState") != "loaded":
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 在 application_logs 继续前校验此处约束，失败即停止当前操作
        require(Path(info.get("WorkingDirectory", "/")).resolve() == app, "Log service belongs to a different checkout")
        # 经 systemctl(…).decode 取得 raw，供 application_logs 后续步骤使用
        raw = systemctl("cat", name).decode()
        # 经 unit_log_files 取得 files，供 application_logs 后续步骤使用
        files = unit_log_files(raw, name, config["runtime_user"])
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 通过 files.extend 维护 application_logs 的阶段集合，使后续成员处理基于最新状态
            files.extend(http_log_files(config, app, info.get("ExecStart", "")))
        # 捕获此处列出的异常，按该分支的规则处理失败
        except (DeploymentError, OSError, ValueError):
            # 通过 warnings.append 维护 application_logs 的阶段集合，使后续成员处理基于最新状态
            warnings.append(name + ": HTTP log config could not be inspected; showing stdout/stderr and systemd events")
        # 逐轮处理 files，使 application_logs 按声明的范围推进
        for path in files:
            # 经 path.resolve 取得 resolved，供 application_logs 后续步骤使用
            resolved = path.resolve()
            # 在 application_logs 继续前校验此处约束，失败即停止当前操作
            require(
                not any(resolved == item.resolve() or (item.is_dir() and resolved.is_relative_to(item.resolve()))
                        for item in protected),
                "Application log destination overlaps protected private configuration",
            )
            # 通过 sources.setdefault 维护 application_logs 的阶段集合，使后续成员处理基于最新状态
            sources.setdefault(resolved, name)
    # 保存 output 的阶段状态，供 application_logs 后续判断与输出复用
    output = warnings
    # 逐轮处理 sources.items，使 application_logs 按声明的范围推进
    for path, name in sources.items():
        # 通过 output.append 维护 application_logs 的阶段集合，使后续成员处理基于最新状态
        output.append(name + " — " + str(path))
        # 依据 path.exists 区分处理路径，保证 application_logs 只执行适用分支
        if not path.exists():
            # 通过 output.append 维护 application_logs 的阶段集合，使后续成员处理基于最新状态
            output.append("Log file is not present yet")
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 在 application_logs 继续前校验此处约束，失败即停止当前操作
        require(path.is_file(), "Application log destination is not a regular file")
        # 通过 output.append 维护 application_logs 的阶段集合，使后续成员处理基于最新状态
        output.append(command(
            ["tail", "--lines=200", "--", str(path)], user=config["runtime_user"], label="application file log",
        ).decode(errors="replace"))
    # 通过 output.append 维护 application_logs 的阶段集合，使后续成员处理基于最新状态
    output.append("systemd service events")
    # 通过 output.append 维护 application_logs 的阶段集合，使后续成员处理基于最新状态
    output.append(command(
        ["journalctl", "--no-pager", "-n", "200", *[item for name in names for item in ("-u", name)]],
        label="application journals",
    ).decode(errors="replace"))
    # 将 Constant.join、output 交还调用方，作为 application_logs 的处理结果
    return "\n".join(output)


def current_runtime_processes(
    config: dict[str, Any], repo: Path, *, proc: Path = Path("/proc")
) -> dict[str, dict[str, Any]]:
    """Prove current processes started after their source, dependencies and environment publication."""
    # 保存 names 的阶段状态，供 current_runtime_processes 后续判断与输出复用
    names = config["api_services"] + config["poller_services"]
    # 经 git(…).split 取得 tracked，供 current_runtime_processes 后续步骤使用
    tracked = git(repo, "ls-files", "-z", "--", APP + "/app").split(b"\0")
    # 按此处筛选与映射规则准备 sources，限定后续处理的数据范围
    sources = [repo / os.fsdecode(path) for path in tracked if path.endswith(b".py")]
    # 在 current_runtime_processes 继续前校验此处约束，失败即停止当前操作
    require(bool(sources), "Current application source files are missing")
    # 经 Path 取得 venv，供 current_runtime_processes 后续步骤使用
    venv = Path(config["venv"])
    # 经 list 取得 records，供 current_runtime_processes 后续步骤使用
    records = list(venv.glob("lib/python*/site-packages/*.dist-info/RECORD"))
    # 在 current_runtime_processes 继续前校验此处约束，失败即停止当前操作
    require(bool(records), "Current virtual environment has no installed distribution records")
    # 为 current_runtime_processes 固定 markers 的成员与顺序，后续处理以此集合为边界
    markers = [*sources, *records, venv / "pyvenv.cfg", Path(config["python"]), Path(config["environment_file"])]
    # 经 max 取得 latest，供 current_runtime_processes 后续步骤使用
    latest = max(path.stat().st_mtime for path in markers)
    # 经 pwd.getpwnam 取得 identity，供 current_runtime_processes 后续步骤使用
    identity = pwd.getpwnam(config["runtime_user"])
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 经 int 取得 boot，供 current_runtime_processes 后续步骤使用
        boot = int(next(line.split()[1] for line in (proc / "stat").read_text().splitlines() if line.startswith("btime ")))
        # 经 os.sysconf 取得 ticks，供 current_runtime_processes 后续步骤使用
        ticks = os.sysconf("SC_CLK_TCK")
        # 为 current_runtime_processes 固定 result 的成员与顺序，后续处理以此集合为边界
        result: dict[str, dict[str, Any]] = {}
        # 逐轮处理 names，使 current_runtime_processes 按声明的范围推进
        for name in names:
            # 经 unit_info 取得 info，供 current_runtime_processes 后续步骤使用
            info = unit_info(name)
            # 在 current_runtime_processes 继续前校验此处约束，失败即停止当前操作
            require(info.get("ActiveState") == "active", "Current service is not active: " + name)
            # 经 info.get 取得 raw_pid，供 current_runtime_processes 后续步骤使用
            raw_pid = info.get("MainPID", "")
            # 在 current_runtime_processes 继续前校验此处约束，失败即停止当前操作
            require(raw_pid.isdigit() and int(raw_pid) > 0, "Current service has no main PID: " + name)
            # 保存 process 的阶段状态，供 current_runtime_processes 后续判断与输出复用
            process = proc / raw_pid
            # 在 current_runtime_processes 继续前校验此处约束，失败即停止当前操作
            require(process.stat().st_uid == identity.pw_uid, "Current process runtime user differs: " + name)
            # 经 BinOp.read_bytes(…).rstrip(…).decode(…).split 取得 argv，供 current_runtime_processes 后续步骤使用
            argv = (process / "cmdline").read_bytes().rstrip(b"\0").decode().split("\0")
            # 经 info.get 取得 entry，供 current_runtime_processes 后续步骤使用
            entry = info.get("ExecStart", "")
            # 在 current_runtime_processes 继续前校验此处约束，失败即停止当前操作
            require("argv[]=" in entry, "Current executable arguments cannot be verified: " + name)
            # 经 shlex.split 取得 declared，供 current_runtime_processes 后续步骤使用
            declared = shlex.split(entry.partition("argv[]=")[2].partition(" ; ")[0])
            # 在 current_runtime_processes 继续前校验此处约束，失败即停止当前操作
            require(argv == declared, "Running arguments differ from the configured current service: " + name)
            # 经 service_role 取得 role，供 current_runtime_processes 后续步骤使用
            role = service_role(config, name)
            # 保存 required 的阶段状态，供 current_runtime_processes 后续判断与输出复用
            required = ["-m", "uvicorn", SERVICE_ENTRIES[role]] if role in HTTP_ROLES else ["-m", SERVICE_ENTRIES[role]]
            # 在 current_runtime_processes 继续前校验此处约束，失败即停止当前操作
            require(
                argv[1:1 + len(required)] == required and argv[0].startswith(str(venv / "bin") + "/"),
                "Running process does not use its current role/virtual environment: " + name,
            )
            # 经 BinOp.read_text(…).rpartition(…)[索引].split 取得 fields，供 current_runtime_processes 后续步骤使用
            fields = (process / "stat").read_text().rpartition(")")[2].split()
            # 保存 started 的阶段状态，供 current_runtime_processes 后续判断与输出复用
            started = boot + int(fields[19]) / ticks
            # 经 http_log_configuration 取得 log_config，供 current_runtime_processes 后续步骤使用
            log_config = http_log_configuration(repo / APP, entry)
            # 经 max 取得 boundary，供 current_runtime_processes 后续步骤使用
            boundary = max(latest, log_config.stat().st_mtime if log_config is not None else latest)
            # 在 current_runtime_processes 继续前校验此处约束，失败即停止当前操作
            require(started >= boundary, "Restart current service after publishing source/environment/dependencies: " + name)
            # 为 current_runtime_processes 固定 result[name] 的成员与顺序，后续处理以此集合为边界
            result[name] = {
                "pid": int(raw_pid),
                "started_at_lower_bound": datetime.fromtimestamp(started, UTC).isoformat(),
            }
        # 将 result 交还调用方，作为 current_runtime_processes 的处理结果
        return result
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (OSError, ValueError, IndexError, StopIteration):
        # 终止 current_runtime_processes 此条失败路径，将异常交给调用方决定后续处理
        raise DeploymentError("Current process identity/start time could not be verified") from None


def mysql_client_environment() -> dict[str, str]:
    """Keep MySQL clients bound to the selected private file, without inherited login-path overrides."""
    # MySQL 8.0 lacks --no-login-paths; its documented alternate login-file selector works on 8.0 and 8.4.
    environment = {key: value for key, value in os.environ.items() if key != "MYSQL_PWD"}
    # 保存 environment['MYSQL_TEST_LOGIN_FILE'] 的阶段状态，供 mysql_client_environment 后续判断与输出复用
    environment["MYSQL_TEST_LOGIN_FILE"] = os.devnull
    # 将 environment 交还调用方，作为 mysql_client_environment 的处理结果
    return environment


class Database:
    """Real MySQL CLI transport, schema fingerprints and owned reference-schema validation."""

    # 定义函数 __init__，接收 self, config, log
    def __init__(self, config: dict[str, Any], log: Path | None = None) -> None:
        # 为 __init__ 固定 (self.config, self.log) 的成员与顺序，后续处理以此集合为边界
        self.config, self.log = config, log
        # 保存 self.name 的阶段状态，供 __init__ 后续判断与输出复用
        self.name = config["database"]
        # 保存 self.defaults 的阶段状态，供 __init__ 后续判断与输出复用
        self.defaults = "--defaults-file=" + config["mysql_defaults_file"]

    def sql(self, source: str, *, database: str | None = None) -> str:
        """Never enable --force; preserve the first SQL error and keep passwords in a private defaults file."""
        # 为 sql 固定 args 的成员与顺序，后续处理以此集合为边界
        args = [
            "mysql",
            self.defaults,
            "--skip-force",
            "--batch",
            "--raw",
            "--skip-column-names",
            "--default-character-set=utf8mb4",
        ]
        # 依据 database 区分处理路径，保证 sql 只执行适用分支
        if database:
            # 在 sql 继续前校验此处约束，失败即停止当前操作
            require(bool(IDENTIFIER.fullmatch(database)), "Invalid SQL database selector")
            # 通过 args.append 维护 sql 的阶段集合，使后续成员处理基于最新状态
            args.append(database)
        # 将 command(…).decode(…).strip、command(…).decode、command、… 交还调用方，作为 sql 的处理结果
        return (
            command(
                args, data=source.encode(), env=mysql_client_environment(), label="MySQL", timeout=600, log=self.log
            )
            .decode()
            .strip()
        )

    def identity(self) -> dict[str, str]:
        """Bind deployment state to a server UUID and a database, not just a configurable hostname."""
        # 经 self.sql(…).split 取得 (major, server_uuid)，供 identity 后续步骤使用
        major, server_uuid = self.sql("SELECT SUBSTRING_INDEX(VERSION(),'.',1), @@server_uuid").split("\t")
        # 在 identity 继续前校验此处约束，失败即停止当前操作
        require(major in {"8", "9"}, "MySQL 8 or 9 is required (MariaDB is not accepted)")
        # 将 server_uuid、self.name 交还调用方，作为 identity 的处理结果
        return {"server_uuid": server_uuid, "database": self.name}

    def exists(self, name: str | None = None) -> bool:
        """Identifiers are restricted before reaching literals or backtick quoting."""
        # 保存 name 的阶段状态，供 exists 后续判断与输出复用
        name = name or self.name
        # 将 self.sql、name 交还调用方，作为 exists 的处理结果
        return self.sql(f"SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name='{name}'") == "1"

    def structure(self, name: str | None = None) -> dict[str, Any]:
        """Ignore mutable row counts/auto-increment watermarks, retain columns, keys, FKs, checks and routines."""
        # 保存 name 的阶段状态，供 structure 后续判断与输出复用
        name = name or self.name
        # 为 structure 固定 selectors 的成员与顺序，后续处理以此集合为边界
        selectors = {
            "tables": ("tables", "TABLE_NAME,TABLE_TYPE,ENGINE,TABLE_COLLATION", "TABLE_NAME"),
            "columns": (
                "columns",
                "TABLE_NAME,COLUMN_NAME,ORDINAL_POSITION,COLUMN_TYPE,IS_NULLABLE,COLUMN_DEFAULT,EXTRA,COLLATION_NAME,GENERATION_EXPRESSION",
                "TABLE_NAME,ORDINAL_POSITION",
            ),
            "indexes": (
                "statistics",
                "TABLE_NAME,INDEX_NAME,NON_UNIQUE,SEQ_IN_INDEX,COLUMN_NAME,SUB_PART,INDEX_TYPE,IS_VISIBLE,EXPRESSION",
                "TABLE_NAME,INDEX_NAME,SEQ_IN_INDEX",
            ),
            "keys": (
                "key_column_usage",
                "TABLE_NAME,CONSTRAINT_NAME,COLUMN_NAME,ORDINAL_POSITION,REFERENCED_TABLE_NAME,REFERENCED_COLUMN_NAME",
                "TABLE_NAME,CONSTRAINT_NAME,ORDINAL_POSITION",
            ),
            "references": (
                "referential_constraints",
                "TABLE_NAME,CONSTRAINT_NAME,REFERENCED_TABLE_NAME,UPDATE_RULE,DELETE_RULE",
                "TABLE_NAME,CONSTRAINT_NAME",
            ),
        }
        # 为 structure 固定 result 的成员与顺序，后续处理以此集合为边界
        result: dict[str, Any] = {}
        # 逐轮处理 selectors.items，使 structure 按声明的范围推进
        for key, (table, fields, order) in selectors.items():
            # 保存 schema_column 的阶段状态，供 structure 后续判断与输出复用
            schema_column = "CONSTRAINT_SCHEMA" if key == "references" else "TABLE_SCHEMA"
            # 经 self.sql 取得 output，供 structure 后续步骤使用
            output = self.sql(
                f"SELECT JSON_ARRAY({fields}) FROM information_schema.{table} WHERE {schema_column}='{name}' ORDER BY {order}"
            )
            # 按此处筛选与映射规则准备 result[key]，限定后续处理的数据范围
            result[key] = [json.loads(line) for line in output.splitlines()]
        # 经 self.sql 取得 output，供 structure 后续步骤使用
        output = self.sql(
            f"SELECT JSON_ARRAY(CONSTRAINT_NAME,CHECK_CLAUSE) FROM information_schema.check_constraints WHERE CONSTRAINT_SCHEMA='{name}' ORDER BY CONSTRAINT_NAME"
        )
        # 按此处筛选与映射规则准备 result['checks']，限定后续处理的数据范围
        result["checks"] = [json.loads(line) for line in output.splitlines()]
        # Server-side writers and views must also match the release; their names alone are insufficient.
        for table, schema_column, fields, order in (
            (
                "triggers",
                "TRIGGER_SCHEMA",
                "TRIGGER_NAME,EVENT_MANIPULATION,EVENT_OBJECT_TABLE,ACTION_TIMING,ACTION_STATEMENT",
                "TRIGGER_NAME",
            ),
            (
                "routines",
                "ROUTINE_SCHEMA",
                "ROUTINE_NAME,ROUTINE_TYPE,DTD_IDENTIFIER,ROUTINE_DEFINITION,SQL_DATA_ACCESS",
                "ROUTINE_NAME",
            ),
            (
                "events",
                "EVENT_SCHEMA",
                "EVENT_NAME,EVENT_DEFINITION,EVENT_TYPE,INTERVAL_VALUE,INTERVAL_FIELD,STATUS",
                "EVENT_NAME",
            ),
            ("views", "TABLE_SCHEMA", "TABLE_NAME,VIEW_DEFINITION,CHECK_OPTION,IS_UPDATABLE", "TABLE_NAME"),
        ):
            # 经 self.sql 取得 output，供 structure 后续步骤使用
            output = self.sql(
                f"SELECT JSON_ARRAY({fields}) FROM information_schema.{table} WHERE {schema_column}='{name}' ORDER BY {order}"
            )
            # 按此处筛选与映射规则准备 result[table]，限定后续处理的数据范围
            result[table] = [json.loads(line) for line in output.splitlines()]
        # 将 result 交还调用方，作为 structure 的处理结果
        return result

    def fingerprint(self) -> str:
        """Persist the complete structural evidence separately from the application version."""
        # 将 digest、encode、self.structure 交还调用方，作为 fingerprint 的处理结果
        return digest(encode(self.structure()))

    def execute_release(self, source: str, name: str) -> None:
        """Rewrite only the release's fixed database token, preserving guarded DDL and row values."""
        # 在 execute_release 继续前校验此处约束，失败即停止当前操作
        require(bool(IDENTIFIER.fullmatch(name)), "Invalid release database name")
        # 调用 self.sql 完成 execute_release 此阶段的边界操作
        self.sql(source.replace("`tokenplatform`", f"`{name}`").replace("'tokenplatform'", f"'{name}'"))

    def reference(self, source: str) -> dict[str, Any]:
        """Build expected structure in a verified-absent private schema on this exact server version."""
        # 保存 name 的阶段状态，供 reference 后续判断与输出复用
        name = "bustoken_deploy_check_" + uuid.uuid4().hex[:16]
        # 在 reference 继续前校验此处约束，失败即停止当前操作
        require(not self.exists(name), "Reference schema unexpectedly exists")
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 调用 self.execute_release 完成 reference 此阶段的边界操作
            self.execute_release(source, name)
            # 将 self.structure、name 交还调用方，作为 reference 的处理结果
            return self.structure(name)
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Only the freshly generated reference name can ever reach this cleanup branch.
            self.sql(f"DROP DATABASE IF EXISTS `{name}`")


def schema_differences(current: dict[str, Any], expected: dict[str, Any]) -> list[str]:
    """Compare release semantics without making physical table-column order a contract."""

    # ADD COLUMN and fresh DDL may place a column differently. Keep every definition field;
    # index/FK column order remains significant. Raw fingerprints still detect any live drift.
    def comparable(key: str, value: Any) -> Any:
        # 根据 key、value 识别可提前完成的路径，避免继续执行后续步骤
        if key == "columns" and value is not None:
            # 将 sorted、row、value 交还调用方，作为 comparable 的处理结果
            return sorted((row[:2] + row[3:] for row in value), key=lambda row: (row[0], row[1]))
        # 将 value 交还调用方，作为 comparable 的处理结果
        return value

    # 将 key、sorted、current、expected、current.keys 交还调用方，作为 schema_differences 的处理结果
    return [
        key
        for key in sorted(current.keys() | expected.keys())
        if key not in current or key not in expected or comparable(key, current[key]) != comparable(key, expected[key])
    ]


def extract_snapshot(repo: Path, revision: str, destination: Path, user: str) -> None:
    """Build from the pinned tracked tree, with no inherited venv, node_modules or private .env."""
    # 经 git 取得 raw，供 extract_snapshot 后续步骤使用
    raw = git(repo, "archive", "--format=tar", revision)
    # 调用 destination.mkdir 完成 extract_snapshot 此阶段的边界操作
    destination.mkdir(parents=True, mode=0o755)
    # 把资源使用限定在 tarfile.open(fileobj=io.BytesIO(raw)) 内，退出时交还上下文管理器收尾
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        # 逐轮处理 archive.getmembers，使 extract_snapshot 按声明的范围推进
        for member in archive.getmembers():
            # 经 Path 取得 path，供 extract_snapshot 后续步骤使用
            path = Path(member.name)
            # 在 extract_snapshot 继续前校验此处约束，失败即停止当前操作
            require(
                not path.is_absolute() and ".." not in path.parts and (member.isfile() or member.isdir()),
                "Target archive contains unsupported links or paths",
            )
        # 调用 archive.extractall 完成 extract_snapshot 此阶段的边界操作
        archive.extractall(destination, filter="data")
    # Build as the configured service identity; release code never receives root merely to run npm/pip.
    identity = pwd.getpwnam(user)
    # 依据 os.geteuid 区分处理路径，保证 extract_snapshot 只执行适用分支
    if os.geteuid() == 0:
        # 逐轮处理 os.walk、destination，使 extract_snapshot 按声明的范围推进
        for directory, _folders, files in os.walk(destination):
            # 调用 os.chown 完成 extract_snapshot 此阶段的边界操作
            os.chown(directory, identity.pw_uid, identity.pw_gid)
            # 逐轮处理 files，使 extract_snapshot 按声明的范围推进
            for name in files:
                # 调用 os.chown 完成 extract_snapshot 此阶段的边界操作
                os.chown(Path(directory) / name, identity.pw_uid, identity.pw_gid)


def readiness_version(url: str, *, expected_role: str | None = None) -> str | None:
    """Read a healthy application's canonical version; failures are unknown, never an older release."""
    # Readiness must include live MySQL/Redis connectivity before its version can be a baseline.
    try:
        # 把资源使用限定在 build_opener(ProxyHandler({})).open(url, timeout=… 内，退出时交还上下文管理器收尾
        with build_opener(ProxyHandler({})).open(url, timeout=3) as response:
            # 恢复 payload 的结构化输入，后续逻辑只处理解析后的数据形状
            payload = json.load(response)
            # 保存 data 的阶段状态，供 readiness_version 后续判断与输出复用
            data = payload.get("data", {}) if isinstance(payload, dict) else {}
            # 依据 response.status、isinstance、data、dict、str 区分处理路径，保证 readiness_version 只执行适用分支
            if (
                response.status == 200
                and isinstance(data, dict)
                and isinstance(data.get("version"), str)
                and data.get("database") == data.get("redis") == "connected"
                and (expected_role is None or data.get("process_role") == expected_role)
            ):
                # 调用 version 完成 readiness_version 此阶段的边界操作
                version(data["version"])
                # 将 str、data 交还调用方，作为 readiness_version 的处理结果
                return str(data["version"])
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (OSError, ValueError, DeploymentError):
        # Neither an unavailable endpoint nor malformed JSON authorizes version reconciliation.
        return None
    # 将 此分支约定的值 交还调用方，作为 readiness_version 的处理结果
    return None


def ready(url: str, expected: str, *, expected_role: str | None = None) -> bool:
    """Keep readiness probes bound to the exact expected application release."""
    # 将 expected、readiness_version、url、expected_role 交还调用方，作为 ready 的处理结果
    return readiness_version(url, expected_role=expected_role) == expected


def current_release(repo: Path, revision: str) -> dict[str, Any]:
    """Bind the current full schema and seed; historical migrations are never deployment input."""
    # 保存 current 的阶段状态，供 current_release 后续判断与输出复用
    current = tomllib.loads(git_file(repo, revision, APP + "/pyproject.toml").decode())["project"]["version"]
    # 调用 version 完成 current_release 此阶段的边界操作
    version(current)
    # 逐轮处理 此处限定的输入，使 current_release 按声明的范围推进
    for name in ("frontend/package.json", "frontend/package-lock.json", "docs/documentation.json"):
        # 在 current_release 继续前校验此处约束，失败即停止当前操作
        require(
            json.loads(git_file(repo, revision, APP + "/" + name))["version"] == current,
            "Target version declarations differ",
        )
    # 将 current、digest、git_file、repo、revision 交还调用方，作为 current_release 的处理结果
    return {
        "version": current,
        "full_sha256": digest(git_file(repo, revision, SQL + "/full/initial_schema.sql")),
        "seed_sha256": digest(git_file(repo, revision, SQL + "/seed/seed_data_full.sql")),
    }


# 经 frozenset 取得 APPLICATION_AMBIENT_ENVIRONMENT，供 linux_deploy 后续步骤使用
APPLICATION_AMBIENT_ENVIRONMENT = frozenset(
    {
        "PATH",
        "LANG",
        "LC_ALL",
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "NO_PROXY",
        "http_proxy",
        "https_proxy",
        "no_proxy",
        *TLS_REFERENCE_FILES,
        "SSL_CERT_DIR",
    }
)


def application_environment(environment_file: Path) -> dict[str, str]:
    """Use one effective environment for subprocesses and protection of their private path references."""
    # 按此处筛选与映射规则准备 result，限定后续处理的数据范围
    result = {key: value for key, value in os.environ.items() if key in APPLICATION_AMBIENT_ENVIRONMENT}
    # 通过 result.update 维护 application_environment 的阶段集合，使后续成员处理基于最新状态
    result.update(read_environment(environment_file))
    # 通过 result.pop 维护 application_environment 的阶段集合，使后续成员处理基于最新状态
    result.pop("BUSTOKEN_PROCESS_ROLE", None)
    # 通过 result.update 维护 application_environment 的阶段集合，使后续成员处理基于最新状态
    result.update(PYTHONDONTWRITEBYTECODE="1", PYTHONUNBUFFERED="1")
    # 将 result 交还调用方，作为 application_environment 的处理结果
    return result


def review_plan(plan: dict[str, Any]) -> dict[str, Any]:
    """Public plans expose reviewed selectors, never arbitrary private profile fields."""
    # 经 dict 取得 result，供 review_plan 后续步骤使用
    result = dict(plan)
    # 为 review_plan 固定 allowed 的成员与顺序，后续处理以此集合为边界
    allowed = {
        "project_dir",
        "state_dir",
        "runtime_user",
        "python",
        "venv",
        "environment_file",
        "frontend_dist",
        "mysql_defaults_file",
        "database",
        "api_services",
        "poller_services",
        "service_roles",
        "service_health_urls",
        "health_url",
        "service_budgets",
        "host_memory_mb",
        "reserved_memory_mb",
    }
    # 按此处筛选与映射规则准备 result['target_configuration']，限定后续处理的数据范围
    result["target_configuration"] = {
        key: value for key, value in plan["target_configuration"].items() if key in allowed
    }
    # 将 result 交还调用方，作为 review_plan 的处理结果
    return result


# 保存 MINIMUM_BASELINE 的阶段状态，供 linux_deploy 后续判断与输出复用
MINIMUM_BASELINE = "1.12.10"


def forward_migrations(repo: Path, revision: str, before_version: str) -> list[dict[str, Any]]:
    """Select immutable, verified increments after the current supported baseline."""
    # 保存 target 的阶段状态，供 forward_migrations 后续判断与输出复用
    target = current_release(repo, revision)["version"]
    # 为 forward_migrations 固定 (before, after) 的成员与顺序，后续处理以此集合为边界
    before, after = version(before_version), version(target)
    # 在 forward_migrations 继续前校验此处约束，失败即停止当前操作
    require(before >= version(MINIMUM_BASELINE), "Unsupported baseline; historical beta schemas are not upgrade inputs")
    # 在 forward_migrations 继续前校验此处约束，失败即停止当前操作
    require(before[:2] == after[:2] == (1, 12) and after >= before, "Unsupported series or version downgrade")
    # 恢复 manifest 的结构化输入，后续逻辑只处理解析后的数据形状
    manifest = json.loads(git_file(repo, revision, APP + "/release-migrations.json"))
    # 在 forward_migrations 继续前校验此处约束，失败即停止当前操作
    require(
        manifest.get("format_version") == 1 and manifest.get("automatic_series") == "1.12",
        "Unsupported forward migration manifest",
    )
    # 为 forward_migrations 固定 selected 的成员与顺序，后续处理以此集合为边界
    selected = []
    # 经 set 取得 seen，供 forward_migrations 后续步骤使用
    seen: set[str] = set()
    # 逐轮处理 manifest，使 forward_migrations 按声明的范围推进
    for row in manifest["migrations"]:
        # 经 version 取得 number，供 forward_migrations 后续步骤使用
        number = version(row["version"])
        # 依据 number、version、MINIMUM_BASELINE、before、after 区分处理路径，保证 forward_migrations 只执行适用分支
        if number <= version(MINIMUM_BASELINE) or not before < number <= after:
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 保存 name 的阶段状态，供 forward_migrations 后续判断与输出复用
        name = row["file"]
        # 在 forward_migrations 继续前校验此处约束，失败即停止当前操作
        require(
            re.fullmatch(r"v" + re.escape(row["version"]) + r"__[A-Za-z0-9_]+\.sql", name), "Unsafe migration filename"
        )
        # 在 forward_migrations 继续前校验此处约束，失败即停止当前操作
        require(
            name not in seen and not row.get("conditional_bridge"), "Duplicate or unsupported conditional migration"
        )
        # 通过 seen.add 维护 forward_migrations 的阶段集合，使后续成员处理基于最新状态
        seen.add(name)
        # 在 forward_migrations 继续前校验此处约束，失败即停止当前操作
        require(
            isinstance(row.get("verify_sql"), str) and row["verify_sql"].strip(),
            "Migration requires an explicit verify_sql postcondition",
        )
        # 在 forward_migrations 继续前校验此处约束，失败即停止当前操作
        require(
            digest(git_file(repo, revision, APP + "/migrations/" + name)) == row.get("sha256"),
            "Migration checksum mismatch",
        )
        # 通过 selected.append 维护 forward_migrations 的阶段集合，使后续成员处理基于最新状态
        selected.append(dict(row))
    # 将 sorted、selected、version、row 交还调用方，作为 forward_migrations 的处理结果
    return sorted(selected, key=lambda row: (version(row["version"]), row["file"]))


class Deployment:
    """Own one current full installation, its reviewed service scope and durable diagnostic phases."""

    # 定义函数 __init__，接收 self, config, repo, revision, bootstrap, confirmation,…
    def __init__(
        self,
        config: dict[str, Any],
        repo: Path,
        revision: str,
        bootstrap: Path,
        *,
        confirmation: dict[str, str] | None = None,
        version_check: dict[str, Any] | None = None,
        config_path: Path | None = None,
    ) -> None:
        # An application baseline confirmation is per invocation; it never edits deployment configuration.
        self.confirmation, self.version_check, self.config_path = confirmation, version_check, config_path
        # 为 __init__ 固定 (self.config, self.repo, self.revision, self.bootstrap) 的成员与顺序，后续处理以此集合为边界
        self.config, self.repo, self.revision, self.bootstrap = config, repo, revision, bootstrap
        # 保存 self.app 的阶段状态，供 __init__ 后续判断与输出复用
        self.app = repo / APP
        # 经 Path 取得 self.state_dir，供 __init__ 后续步骤使用
        self.state_dir = Path(config["state_dir"])
        # 保存 self.state_file 的阶段状态，供 __init__ 后续判断与输出复用
        self.state_file = self.state_dir / "state.json"
        # 保存 self.user 的阶段状态，供 __init__ 后续判断与输出复用
        self.user = config["runtime_user"]
        # 保存 self.units 的阶段状态，供 __init__ 后续判断与输出复用
        self.units = config["api_services"] + config["poller_services"]
        # 经 Database 取得 self.db，供 __init__ 后续步骤使用
        self.db = Database(config)
        # 为 __init__ 固定 self.run 的成员与顺序，后续处理以此集合为边界
        self.run: dict[str, Any] = {}
        # 保存 self.run_dir 的阶段状态，供 __init__ 后续判断与输出复用
        self.run_dir: Path | None = None
        # 保存 self.log 的阶段状态，供 __init__ 后续判断与输出复用
        self.log: Path | None = None

    def state(self) -> dict[str, Any] | None:
        """Read current installation/failed-run metadata without inferring a database migration baseline."""
        # 根据 self.state_file.exists 识别可提前完成的路径，避免继续执行后续步骤
        if not self.state_file.exists():
            # 将 此分支约定的值 交还调用方，作为 state 的处理结果
            return None
        # 调用 private_file 完成 state 此阶段的边界操作
        private_file(self.state_file)
        # 恢复 state 的结构化输入，后续逻辑只处理解析后的数据形状
        state: dict[str, Any] = json.loads(self.state_file.read_text())
        # 在 state 继续前校验此处约束，失败即停止当前操作
        require(
            state.get("format_version") == FORMAT and state.get("project_dir") == str(self.repo),
            "Invalid or foreign deployment state",
        )
        # 将 state 交还调用方，作为 state 的处理结果
        return state

    def check_version_metadata(self) -> None:
        """Refuse a decision made against metadata superseded during fetch or before lock acquisition."""
        # 依据 self.version_check 区分处理路径，保证 check_version_metadata 只执行适用分支
        if self.version_check is not None:
            # Check both loaded values and on-disk bytes so the controller cannot use an intervening profile.
            require(
                self.config_path is not None
                and file_digest(self.config_path) == self.version_check["config_sha256"]
                and digest(encode(self.config)) == self.version_check["profile_sha256"],
                "Configuration changed after the pre-fetch version check; run plan/apply again",
            )
            # 保存 current 的阶段状态，供 check_version_metadata 后续判断与输出复用
            current = file_digest(self.state_file) if self.state_file.exists() else None
            # 在 check_version_metadata 继续前校验此处约束，失败即停止当前操作
            require(
                current == self.version_check["state_sha256"],
                "Deployment state changed after the pre-fetch version check; run plan/apply again",
            )

    @contextmanager
    def locked(self) -> Iterator[None]:
        """Serialize the local installation and hold a database advisory lock across all SQL connections."""
        # 在 locked 继续前校验此处约束，失败即停止当前操作
        require(
            os.geteuid() == 0, "apply requires root to manage the selected application services and private journal"
        )
        # 在 locked 继续前校验此处约束，失败即停止当前操作
        require(not self.state_dir.is_symlink(), "State directory must not be a symlink")
        # 依据 self.state_dir.exists 区分处理路径，保证 locked 只执行适用分支
        if not self.state_dir.exists():
            # 调用 self.state_dir.mkdir 完成 locked 此阶段的边界操作
            self.state_dir.mkdir(parents=True, mode=0o711)
            # 调用 os.chmod 完成 locked 此阶段的边界操作
            os.chmod(self.state_dir, 0o711)
        # 在 locked 继续前校验此处约束，失败即停止当前操作
        require(
            self.state_dir.stat().st_uid == os.geteuid() and self.state_dir.stat().st_mode & 0o022 == 0,
            "State directory must be owned by the deployment controller and not writable by others",
        )
        # 在 (self.state_dir / 'deploy.lock').open('a') 的协调范围内处理共享状态，避免未受控的并发交错
        with (self.state_dir / "deploy.lock").open("a") as lock:
            # 调用 os.chmod 完成 locked 此阶段的边界操作
            os.chmod(lock.name, 0o600)
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 调用 fcntl.flock 完成 locked 此阶段的边界操作
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            # 捕获此处列出的异常，按该分支的规则处理失败
            except BlockingIOError as error:
                # 终止 locked 此条失败路径，将异常交给调用方决定后续处理
                raise DeploymentError("Another deployment holds this installation's lock") from error
            # The long-lived CLI holds the server lock while separate clients execute the selected full schema.
            name = "bustoken-deploy-" + digest(encode(self.db.identity()))[:40]
            # 经 subprocess.Popen 取得 process，供 locked 后续步骤使用
            process = subprocess.Popen(
                [
                    "mysql",
                    self.db.defaults,
                    "--skip-force",
                    "--batch",
                    "--skip-column-names",
                    "--unbuffered",
                ],
                env=mysql_client_environment(),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
            )
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 核对 process.stdin、process.stdout 满足 locked 的预期契约
                assert process.stdin is not None and process.stdout is not None
                # 通过 process.stdin.write 交付 locked 的输出，使调用方或后续步骤取得结果
                process.stdin.write(f"SET SESSION wait_timeout=14400; SELECT GET_LOCK('{name}',0);\n")
                # 调用 process.stdin.flush 执行其约定操作
                process.stdin.flush()

                # 装配 select 依赖，使 locked 使用标准接口完成其职责
                import select

                # 在 locked 继续前校验此处约束，失败即停止当前操作
                require(
                    bool(select.select([process.stdout], [], [], 10)[0]) and process.stdout.readline().strip() == "1",
                    "Another deployment holds this database lock, or MySQL lock acquisition failed",
                )
                # 保存 self.lock_process 的阶段状态，供 locked 后续判断与输出复用
                self.lock_process = process
                # 保存 self.lock_name 的阶段状态，供 locked 后续判断与输出复用
                self.lock_name = name
                # 向调用方逐项交付 空值
                yield
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # 依据 process.poll 区分处理路径，保证 locked 只执行适用分支
                if process.poll() is None:
                    # 完成 process.terminate 的资源收尾，避免 locked 结束后继续占用该资源
                    process.terminate()
                    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                    try:
                        # 调用 process.wait 完成 locked 此阶段的边界操作
                        process.wait(timeout=5)
                    # 捕获此处列出的异常，按该分支的规则处理失败
                    except subprocess.TimeoutExpired:
                        # 完成 process.kill 的资源收尾，避免 locked 结束后继续占用该资源
                        process.kill()
                        # 调用 process.wait 完成 locked 此阶段的边界操作
                        process.wait(timeout=5)

    def check_lock(self) -> None:
        """Do not continue after the lock connection disappears during a long build or full initialization."""

        # 装配 select 依赖，使 check_lock 使用标准接口完成其职责
        import select

        # 保存 process 的阶段状态，供 check_lock 后续判断与输出复用
        process = self.lock_process
        # 核对 process.stdin、process.stdout 满足 check_lock 的预期契约
        assert process.stdin is not None and process.stdout is not None
        # 在 check_lock 继续前校验此处约束，失败即停止当前操作
        require(process.poll() is None, "Lost database deployment lock")
        # 通过 process.stdin.write 交付 check_lock 的输出，使调用方或后续步骤取得结果
        process.stdin.write(f"SELECT IS_USED_LOCK('{self.lock_name}')=CONNECTION_ID();\n")
        # 调用 process.stdin.flush 执行其约定操作
        process.stdin.flush()
        # 在 check_lock 继续前校验此处约束，失败即停止当前操作
        require(
            bool(select.select([process.stdout], [], [], 10)[0]) and process.stdout.readline().strip() == "1",
            "Lost database deployment lock",
        )

    def checkpoint(self, phase: str, **values: Any) -> None:
        """Write intent before each irreversible boundary and preserve the last verified database version."""
        # 核对 self.run_dir 满足 checkpoint 的预期契约
        assert self.run_dir is not None
        # 经 self.run.get 取得 previous_phase，供 checkpoint 后续步骤使用
        previous_phase = self.run.get("phase")
        # 通过 self.run.update 维护 checkpoint 的阶段集合，使后续成员处理基于最新状态
        self.run.update(values, phase=phase, updated_at=now())
        # 调用 atomic_json 完成 checkpoint 此阶段的边界操作
        atomic_json(self.run_dir / "run.json", self.run)
        # 保存 state 的阶段状态，供 checkpoint 后续判断与输出复用
        state = self.run["state"]
        # 通过 state.update 维护 checkpoint 的阶段集合，使后续成员处理基于最新状态
        state.update(pending_run=self.run["id"], last_phase=phase)
        # 调用 atomic_json 完成 checkpoint 此阶段的边界操作
        atomic_json(self.state_file, state)
        # Repeated artifact checkpoints retain durability without repeating the same stage announcement.
        if phase != previous_phase:
            # 调用 stage_progress 完成 checkpoint 此阶段的边界操作
            stage_progress(phase, self.run["id"])

    def service_snapshot(self, mode: str, *, recovery: bool = False) -> dict[str, Any]:
        """Validate effective service bindings, including identities, environment and automatic triggers."""
        # 为 service_snapshot 固定 result 的成员与顺序，后续处理以此集合为边界
        result: dict[str, Any] = {}
        # 经 Path(…).resolve 取得 configured_env，供 service_snapshot 后续步骤使用
        configured_env = Path(self.config["environment_file"]).resolve()
        # 经 read_environment 取得 environment，供 service_snapshot 后续步骤使用
        environment = read_environment(configured_env)
        # 逐轮处理 self.units，使 service_snapshot 按声明的范围推进
        for name in self.units:
            # 经 unit_info 取得 info，供 service_snapshot 后续步骤使用
            info = unit_info(name)
            # 依据 mode、self.config.get、info.get 区分处理路径，保证 service_snapshot 只执行适用分支
            if mode == "install" and self.config.get("create_services") and info.get("LoadState") == "not-found":
                # 为 service_snapshot 固定 result[name] 的成员与顺序，后续处理以此集合为边界
                result[name] = {"active": False, "missing": True, "fingerprint": None}
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 在 service_snapshot 继续前校验此处约束，失败即停止当前操作
            require(info.get("LoadState") == "loaded", f"Service is missing or cannot be loaded: {name}")
            # 在 service_snapshot 继续前校验此处约束，失败即停止当前操作
            require((info.get("User") or "root") == self.user, f"Service runtime user differs from the profile: {name}")
            # 在 service_snapshot 继续前校验此处约束，失败即停止当前操作
            require(
                Path(info.get("WorkingDirectory", "/")).resolve() == self.app.resolve(),
                f"Service belongs to another application directory: {name}",
            )
            # 保存 role 的阶段状态，供 service_snapshot 后续判断与输出复用
            role = SERVICE_ENTRIES[service_role(self.config, name)]
            # 在 service_snapshot 继续前校验此处约束，失败即停止当前操作
            require(
                role in info.get("ExecStart", "") and str(Path(self.config["venv"]) / "bin") + "/" in info["ExecStart"],
                f"Unsupported/wrong service entry or virtual environment: {name}",
            )
            # 依据 self.config.get 区分处理路径，保证 service_snapshot 只执行适用分支
            if self.config.get("service_budgets"):
                # 保存 budget 的阶段状态，供 service_snapshot 后续判断与输出复用
                budget = self.config["service_budgets"][name]
                # 经 systemctl(…).decode(…).strip 取得 maximum，供 service_snapshot 后续步骤使用
                maximum = systemctl("show", "--property=MemoryMax", "--value", name).decode().strip()
                # 在 service_snapshot 继续前校验此处约束，失败即停止当前操作
                require(
                    maximum.isdigit() and int(maximum) == budget["memory_max_mb"] * 1024 * 1024,
                    "Effective MemoryMax differs from the reviewed per-service budget: " + name,
                )
                # 依据 name、self.config 区分处理路径，保证 service_snapshot 只执行适用分支
                if name in self.config["api_services"]:
                    # 经 re.search 取得 match，供 service_snapshot 后续步骤使用
                    match = re.search(r"--workers(?:=|\s+)([0-9]+)(?:\s|;|$)", info["ExecStart"])
                    # 在 service_snapshot 继续前校验此处约束，失败即停止当前操作
                    require(
                        match is not None and int(match.group(1)) == budget.get("workers", 1),
                        "Set explicit HTTP --workers matching the reviewed budget: " + name,
                    )
                    # 经 re.search 取得 port，供 service_snapshot 后续步骤使用
                    port = re.search(r"--port(?:=|\s+)([0-9]+)(?:\s|;|$)", info["ExecStart"])
                    # 在 service_snapshot 继续前校验此处约束，失败即停止当前操作
                    require(
                        port is not None
                        and int(port.group(1)) == urlparse(service_health_urls(self.config)[name]).port,
                        "Service port differs from its configured readiness endpoint: " + name,
                    )
            # Extra environment files and critical inline overrides need explicit review, not a guessed merge.
            files = re.findall(r"(\S+)\s+\(ignore_errors=(?:yes|no)\)", info.get("EnvironmentFiles", ""))
            # 在 service_snapshot 继续前校验此处约束，失败即停止当前操作
            require(
                files and all(Path(path).resolve() == configured_env for path in files),
                f"Configure the effective single environment file for {name}",
            )
            # 逐轮处理 shlex.split、info.get，使 service_snapshot 按声明的范围推进
            for item in shlex.split(info.get("Environment", "")):
                # 经 item.partition 取得 (key, _, value)，供 service_snapshot 后续步骤使用
                key, _, value = item.partition("=")
                # 在 service_snapshot 继续前校验此处约束，失败即停止当前操作
                require(
                    key in {"PYTHONUNBUFFERED", "PYTHONDONTWRITEBYTECODE", "BUSTOKEN_PROCESS_ROLE"}
                    or environment.get(key) == value,
                    f"Inline application setting differs from configured environment: {name}/{key}",
                )
            # 经 systemctl(…).decode 取得 directives，供 service_snapshot 后续步骤使用
            directives = systemctl(
                "show",
                "--property=LoadCredential,LoadCredentialEncrypted,SetCredential,SetCredentialEncrypted,ImportCredential,PassEnvironment,UnsetEnvironment",
                name,
            ).decode()
            # 逐轮处理 directives.splitlines，使 service_snapshot 按声明的范围推进
            for line in directives.splitlines():
                # 经 line.partition 取得 (field, _, value)，供 service_snapshot 后续步骤使用
                field, _, value = line.partition("=")
                # 依据 value、field 区分处理路径，保证 service_snapshot 只执行适用分支
                if value == "[unprintable]" and field in {
                    "LoadCredential", "LoadCredentialEncrypted", "SetCredential", "SetCredentialEncrypted", "ImportCredential",
                }:
                    # 在 service_snapshot 继续前校验此处约束，失败即停止当前操作
                    require(
                        empty_unit_credentials(name, field),
                        "Effective service environment cannot be reproduced by deployment probes: " + name + "/" + field,
                    )
                    # 跳过本轮剩余步骤，继续处理下一个循环成员
                    continue
                # 在 service_snapshot 继续前校验此处约束，失败即停止当前操作
                require(
                    not value or (field == "UnsetEnvironment" and set(shlex.split(value)) <= {"BUSTOKEN_PROCESS_ROLE"}),
                    "Effective service environment cannot be reproduced by deployment probes: " + name + "/" + field,
                )
            # 在 service_snapshot 继续前校验此处约束，失败即停止当前操作
            require(
                not info.get("TriggeredBy"),
                f"A socket/timer can restart {name}; coordinate and remove that trigger from this deployment first",
            )
            # 在 service_snapshot 继续前校验此处约束，失败即停止当前操作
            require(
                info.get("KillMode") in {"control-group", "mixed"},
                f"Use a KillMode that stops all service workers: {name}",
            )
            # 在 service_snapshot 继续前校验此处约束，失败即停止当前操作
            require(
                info.get("ActiveState") in ({"active", "inactive", "failed"} if recovery else {"active", "inactive"}),
                f"Resolve the existing failed/transitioning service first: {name}",
            )
            # 按此处筛选与映射规则准备 binding，限定后续处理的数据范围
            binding = {key: value for key, value in info.items() if key not in {"MainPID", "ActiveState", "SubState"}}
            # 为 service_snapshot 固定 result[name] 的成员与顺序，后续处理以此集合为边界
            result[name] = {
                "active": info["ActiveState"] == "active",
                "missing": False,
                "fingerprint": digest(encode(binding)),
            }
        # A second API or Poller in this checkout must not keep writing through a schema change.
        extra = [
            item["name"]
            for item in discover(self.repo)
            if item["name"] not in self.units and item.get("active") not in {"inactive", "failed"}
        ]
        # 在 service_snapshot 继续前校验此处约束，失败即停止当前操作
        require(not extra, "Unregistered services use this checkout: " + ", ".join(extra))
        # 将 result 交还调用方，作为 service_snapshot 的处理结果
        return result

    def validate_worker_job_coverage(
        self,
        mode: str,
        target_version: str,
        snapshot: dict[str, Any],
    ) -> dict[str, list[str]]:
        """Require durable consumers among workers this deployment actually starts, not dormant units."""
        # 经 worker_job_contract 取得 contract，供 validate_worker_job_coverage 后续步骤使用
        contract = worker_job_contract(self.repo, self.revision)
        # 经 read_environment 取得 environment，供 validate_worker_job_coverage 后续步骤使用
        environment = read_environment(Path(self.config["environment_file"]))
        # 为 validate_worker_job_coverage 固定 coverage 的成员与顺序，后续处理以此集合为边界
        coverage: dict[str, list[str]] = {}
        # 逐轮处理 self.config，使 validate_worker_job_coverage 按声明的范围推进
        for name in self.config["poller_services"]:
            # 依据 mode、snapshot、name 区分处理路径，保证 validate_worker_job_coverage 只执行适用分支
            if mode != "install" and not snapshot[name]["active"]:
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 依据 snapshot、name 区分处理路径，保证 validate_worker_job_coverage 只执行适用分支
            if snapshot[name]["missing"]:
                # 在 validate_worker_job_coverage 继续前校验此处约束，失败即停止当前操作
                require(mode == "install" and self.config.get("create_services"), "Worker service is missing: " + name)
                # 经 next 取得 entry，供 validate_worker_job_coverage 后续步骤使用
                entry = next(
                    line.removeprefix("ExecStart=")
                    for line in self.service_unit(name).splitlines()
                    if line.startswith("ExecStart=")
                )
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 经 unit_info 取得 info，供 validate_worker_job_coverage 后续步骤使用
                info = unit_info(name)
                # 按此处筛选与映射规则准备 binding，限定后续处理的数据范围
                binding = {
                    key: value for key, value in info.items() if key not in {"MainPID", "ActiveState", "SubState"}
                }
                # 在 validate_worker_job_coverage 继续前校验此处约束，失败即停止当前操作
                require(
                    digest(encode(binding)) == snapshot[name]["fingerprint"],
                    "Worker changed during coverage review: " + name,
                )
                # 经 info.get 取得 entry，供 validate_worker_job_coverage 后续步骤使用
                entry = info.get("ExecStart", "")
                # 逐轮处理 shlex.split、info.get，使 validate_worker_job_coverage 按声明的范围推进
                for item in shlex.split(info.get("Environment", "")):
                    # 经 item.partition 取得 (key, _, value)，供 validate_worker_job_coverage 后续步骤使用
                    key, _, value = item.partition("=")
                    # 依据 CONSUMER_SETTINGS、key.upper 区分处理路径，保证 validate_worker_job_coverage 只执行适用分支
                    if key.upper() in CONSUMER_SETTINGS:
                        # 在 validate_worker_job_coverage 继续前校验此处约束，失败即停止当前操作
                        require(
                            environment.get(key) == value,
                            "Inline worker selection differs from the reviewed environment: " + name + "/" + key,
                        )
                # Query separately: preserve historical saved service fingerprint contracts.
                inherited = systemctl("show", "--property=PassEnvironment,UnsetEnvironment", name).decode()
                # 逐轮处理 inherited.splitlines，使 validate_worker_job_coverage 按声明的范围推进
                for line in inherited.splitlines():
                    # 经 line.partition 取得 (field, _, value)，供 validate_worker_job_coverage 后续步骤使用
                    field, _, value = line.partition("=")
                    # 在 validate_worker_job_coverage 继续前校验此处约束，失败即停止当前操作
                    require(
                        not any(item.partition("=")[0].upper() in CONSUMER_SETTINGS for item in shlex.split(value)),
                        "Review worker selection in effective " + field + ": " + name,
                    )
            # 经 service_role 取得 role，供 validate_worker_job_coverage 后续步骤使用
            role = service_role(self.config, name)
            # 经 effective_worker_jobs 取得 jobs，供 validate_worker_job_coverage 后续步骤使用
            jobs = effective_worker_jobs(role, environment, worker_cli_jobs(entry, role, name), contract, name)
            # 经 sorted 取得 coverage[name]，供 validate_worker_job_coverage 后续步骤使用
            coverage[name] = sorted(jobs)
        # 按此处筛选与映射规则准备 enabled，限定后续处理的数据范围
        enabled = {job for jobs in coverage.values() for job in jobs}
        # 保存 missing 的阶段状态，供 validate_worker_job_coverage 后续判断与输出复用
        missing = (contract["audit"] | {"gateway-settlement"}) - enabled
        # 在 validate_worker_job_coverage 继续前校验此处约束，失败即停止当前操作
        require(
            not missing,
            "Missing durable consumer jobs: "
            + ", ".join(sorted(missing))
            + ". Review active worker ExecStart --jobs, enabled/disabled lists before deployment. "
            "Normal synchronous requests also require gateway-settlement recovery; no job settings were changed.",
        )
        # 将 coverage 交还调用方，作为 validate_worker_job_coverage 的处理结果
        return coverage

    def no_unmanaged_writers(self, *, stopped: bool = False) -> None:
        """Reject unregistered nohup/other-manager processes without killing anything by name."""
        # 逐轮处理 Path(…).iterdir、Path，使 no_unmanaged_writers 按声明的范围推进
        for entry in Path("/proc").iterdir():
            # 依据 entry.name.isdigit 区分处理路径，保证 no_unmanaged_writers 只执行适用分支
            if not entry.name.isdigit():
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 依据 BinOp.resolve、self.app.resolve、entry 区分处理路径，保证 no_unmanaged_writers 只执行适用分支
                if (entry / "cwd").resolve() != self.app.resolve():
                    # 跳过本轮剩余步骤，继续处理下一个循环成员
                    continue
                # 经 BinOp.read_bytes(…).decode(…).split 取得 parts，供 no_unmanaged_writers 后续步骤使用
                parts = (entry / "cmdline").read_bytes().decode(errors="replace").split("\x00")
                # 依据 any、part.startswith、parts 区分处理路径，保证 no_unmanaged_writers 只执行适用分支
                if not any(part.startswith("app.") for part in parts):
                    # 跳过本轮剩余步骤，继续处理下一个循环成员
                    continue
                # 保存 groups 的本次读取快照，后续校验以同一份输入为准
                groups = (entry / "cgroup").read_text()
                # 在 no_unmanaged_writers 继续前校验此处约束，失败即停止当前操作
                require(
                    not stopped and any("/" + name in groups for name in self.units),
                    f"Unmanaged or still-running application writer PID {entry.name}; stop or register it explicitly",
                )
            # 捕获此处列出的异常，按该分支的规则处理失败
            except (FileNotFoundError, ProcessLookupError):
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 捕获此处列出的异常，按该分支的规则处理失败
            except PermissionError as error:
                # 终止 no_unmanaged_writers 此条失败路径，将异常交给调用方决定后续处理
                raise DeploymentError(
                    "Cannot inspect application processes; run deployment preflight as root"
                ) from error

    def clean_checkout(self) -> None:
        """Provide a strict read-only checkout diagnostic for callers that require an unchanged tree."""
        # 经 git(…).decode(…).splitlines 取得 changes，供 clean_checkout 后续步骤使用
        changes = git(self.repo, "status", "--porcelain", "--untracked-files=normal").decode().splitlines()
        # 在 clean_checkout 继续前校验此处约束，失败即停止当前操作
        require(
            all(line == "?? deploy.sh" for line in changes),
            "Checkout changed locally during deployment; preserve and review those files",
        )
        # 依据 changes 区分处理路径，保证 clean_checkout 只执行适用分支
        if changes:
            # 在 clean_checkout 继续前校验此处约束，失败即停止当前操作
            require(
                file_digest(self.repo / "deploy.sh") == file_digest(self.bootstrap),
                "Manually uploaded entry changed during deployment",
            )

    def frontend_files(self) -> dict[str, str]:
        """Include private Vite environment files from manual installations without putting them in Git."""
        # 为 frontend_files 固定 result 的成员与顺序，后续处理以此集合为边界
        result = {}
        # 逐轮处理 此处限定的输入，使 frontend_files 按声明的范围推进
        for name in (".env", ".env.local", ".env.production", ".env.production.local"):
            # 保存 path 的阶段状态，供 frontend_files 后续判断与输出复用
            path = self.app / "frontend" / name
            # 依据 path.exists、git(…).strip、git、self.repo、str 区分处理路径，保证 frontend_files 只执行适用分支
            if path.exists() and not git(self.repo, "ls-files", "--", str(path.relative_to(self.repo))).strip():
                # 在 frontend_files 继续前校验此处约束，失败即停止当前操作
                require(path.is_file(), "Frontend environment input must be a regular file")
                # 调用 read_frontend_environment 完成 frontend_files 此阶段的边界操作
                read_frontend_environment(path)
                # 经 file_digest 取得 result[name]，供 frontend_files 后续步骤使用
                result[name] = file_digest(path)
        # 将 result 交还调用方，作为 frontend_files 的处理结果
        return result

    def retry_baseline(self, mode: str, retry_run: str | None) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        """Use failed journals to distinguish untouched preparation from verified publication retries."""
        # 经 self.state 取得 state，供 retry_baseline 后续步骤使用
        state = self.state()
        # 保存 pending 的阶段状态，供 retry_baseline 后续判断与输出复用
        pending = state.get("pending_run") if state else None
        # 依据 pending 区分处理路径，保证 retry_baseline 只执行适用分支
        if not pending:
            # 在 retry_baseline 继续前校验此处约束，失败即停止当前操作
            require(retry_run is None, "No failed pending run matches --retry-run")
            # 将 state 交还调用方，作为 retry_baseline 的处理结果
            return state, None
        # 在 retry_baseline 继续前校验此处约束，失败即停止当前操作
        require(isinstance(pending, str) and re.fullmatch(r"[A-Za-z0-9_-]+", pending), "Invalid pending run identifier")
        # 保存 journal 的阶段状态，供 retry_baseline 后续判断与输出复用
        journal = self.state_dir / "runs" / pending / "run.json"
        # 调用 private_file 完成 retry_baseline 此阶段的边界操作
        private_file(journal)
        # 恢复 failed_run 的结构化输入，后续逻辑只处理解析后的数据形状
        failed_run = json.loads(journal.read_text())
        # 在 retry_baseline 继续前校验此处约束，失败即停止当前操作
        require(
            failed_run.get("id") == pending
            and failed_run.get("phase") == "failed"
            and failed_run.get("operation") == "normal-deployment",
            "Pending deployment requires investigation; unknown SQL is never automatically replayed",
        )
        # 在 retry_baseline 继续前校验此处约束，失败即停止当前操作
        require(failed_run["plan"]["mode"] == mode, "Retry must use the failed operation mode")
        # 依据 failed_run.get 区分处理路径，保证 retry_baseline 只执行适用分支
        if failed_run.get("services_touched") is False and failed_run.get("database_changed") is False:
            # 在 retry_baseline 继续前校验此处约束，失败即停止当前操作
            require(retry_run in {None, pending}, "Retry run differs from pending journal")
            # 将 failed_run[索引].get、failed_run 交还调用方，作为 retry_baseline 的处理结果
            return failed_run["plan"].get("baseline"), None
        # 在 retry_baseline 继续前校验此处约束，失败即停止当前操作
        require(
            retry_run == pending,
            "Pending deployment requires explicit --retry-run "
            + pending
            + " after verified database publication; unknown SQL cannot be retried",
        )
        # 在 retry_baseline 继续前校验此处约束，失败即停止当前操作
        require(
            failed_run.get("database_verified") is True or failed_run.get("database_changed") is False,
            "Database SQL is not verified; automatic replay is forbidden",
        )
        # 在 retry_baseline 继续前校验此处约束，失败即停止当前操作
        require(
            failed_run["plan"]["target_commit"] == self.revision,
            "Publication retry requires the same fixed target commit",
        )
        # 依据 failed_run.get 区分处理路径，保证 retry_baseline 只执行适用分支
        if failed_run.get("database_verified"):
            # 在 retry_baseline 继续前校验此处约束，失败即停止当前操作
            require(
                failed_run["state"].get("database_version") == failed_run["plan"]["target_version"],
                "Verified database version is inconsistent",
            )
        # 在 retry_baseline 继续前校验此处约束，失败即停止当前操作
        require(
            self.config_path is not None and file_digest(self.config_path) == failed_run["plan"]["profile_file_sha256"],
            "Profile changed since the failed publication",
        )
        # 在 retry_baseline 继续前校验此处约束，失败即停止当前操作
        require(
            file_digest(Path(self.config["environment_file"])) == failed_run["environment_sha256"],
            "Environment changed since the failed publication",
        )
        # 将 failed_run 交还调用方，作为 retry_baseline 的处理结果
        return failed_run["state"], failed_run

    def verify_current(self, *, record: bool = False) -> dict[str, Any]:
        """Verify a completed current manual installation; never replay SQL or change services/configuration."""
        # 在 verify_current 继续前校验此处约束，失败即停止当前操作
        require(self.config_path is not None, "Keep the original explicit profile path")
        # 核对 self.config_path 满足 verify_current 的预期契约
        assert self.config_path is not None
        # 在 self.locked() 的协调范围内处理共享状态，避免未受控的并发交错
        with self.locked():
            # 经 self.state 取得 previous，供 verify_current 后续步骤使用
            previous = self.state()
            # 在 verify_current 继续前校验此处约束，失败即停止当前操作
            require(not previous or not previous.get("pending_run"), "Pending deployment must be investigated before registration")
            # 保存 previous_hash 的阶段状态，供 verify_current 后续判断与输出复用
            previous_hash = file_digest(self.state_file) if self.state_file.exists() else None
            # 经 file_digest 取得 profile_hash，供 verify_current 后续步骤使用
            profile_hash = file_digest(self.config_path)
            # 经 file_digest 取得 environment_hash，供 verify_current 后续步骤使用
            environment_hash = file_digest(Path(self.config["environment_file"]))
            # 调用 self.check_version_metadata 完成 verify_current 此阶段的边界操作
            self.check_version_metadata()
            # 调用 validate_service_roles 完成 verify_current 此阶段的边界操作
            validate_service_roles(self.config)
            # 保存 observed_memory 的阶段状态，供 verify_current 后续判断与输出复用
            observed_memory = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") // (1024 * 1024)
            # 在 verify_current 继续前校验此处约束，失败即停止当前操作
            require(self.config["host_memory_mb"] <= observed_memory, "Declared host memory exceeds actual host memory")
            # 在 verify_current 继续前校验此处约束，失败即停止当前操作
            require(SHA_RE.fullmatch(self.revision), "Use the exact current full commit")
            # 调用 self.clean_checkout 完成 verify_current 此阶段的边界操作
            self.clean_checkout()
            # 在 verify_current 继续前校验此处约束，失败即停止当前操作
            require(git(self.repo, "rev-parse", "HEAD").decode().strip() == self.revision, "Verify the deployed checkout itself, not a future target")
            # 经 current_release 取得 release，供 verify_current 后续步骤使用
            release = current_release(self.repo, self.revision)
            # 在 verify_current 继续前校验此处约束，失败即停止当前操作
            require(version(release["version"])[:2] == (1, 12) and version(release["version"]) >= version(MINIMUM_BASELINE),
                    "Only current 1.12.10+ installations can be registered")
            # 调用 publication_boundaries 完成 verify_current 此阶段的边界操作
            publication_boundaries(self.config, self.repo, self.revision, self.config_path)
            # 保存 local_env 的阶段状态，供 verify_current 后续判断与输出复用
            local_env = self.app / ".env"
            # 在 verify_current 继续前校验此处约束，失败即停止当前操作
            require(not local_env.exists() or file_digest(local_env) == environment_hash,
                    "Checkout .env differs from the configured environment")
            # 经 self.service_snapshot 取得 snapshots，供 verify_current 后续步骤使用
            snapshots = self.service_snapshot("upgrade")
            # 在 verify_current 继续前校验此处约束，失败即停止当前操作
            require(all(item["active"] and not item["missing"] for item in snapshots.values()),
                    "Every current role must be active before registration")
            # 经 current_runtime_processes 取得 processes，供 verify_current 后续步骤使用
            processes = current_runtime_processes(self.config, self.repo)
            # 调用 self.no_unmanaged_writers 完成 verify_current 此阶段的边界操作
            self.no_unmanaged_writers()
            # 调用 self.validate_worker_job_coverage 完成 verify_current 此阶段的边界操作
            self.validate_worker_job_coverage("upgrade", release["version"], snapshots)
            # 调用 self.app_command 完成 verify_current 此阶段的边界操作
            self.app_command(["-m", "pip", "check"], label="installed dependency consistency")
            # 调用 self.app_command 完成 verify_current 此阶段的边界操作
            self.app_command(["-m", "app.dependencies", "--strict"], label="current dependency contract")
            # 经 self.db.identity 取得 identity，供 verify_current 后续步骤使用
            identity = self.db.identity()
            # 固定 application_identity_code 的完整文本契约，避免处理时改变原有语法或占位符
            application_identity_code = """import asyncio,json,sys
from sqlalchemy import text
from app.core.database import engine
async def probe():
 try:
  async with engine.connect() as connection:
   row=(await connection.execute(text('SELECT @@server_uuid,DATABASE()'))).one()
  print(json.dumps({'server_uuid':row[0],'database':row[1]}))
 finally:
  await engine.dispose()
try: asyncio.run(probe())
except Exception:
 print('Application database identity validation failed; values are hidden',file=sys.stderr); sys.exit(1)
"""
            # 恢复 application_identity 的结构化输入，后续逻辑只处理解析后的数据形状
            application_identity = json.loads(self.app_command(
                ["-c", application_identity_code], label="application database identity",
            ).decode().splitlines()[-1])
            # 在 verify_current 继续前校验此处约束，失败即停止当前操作
            require(application_identity == identity, "Application and deployment credentials identify different databases")
            # 在 verify_current 继续前校验此处约束，失败即停止当前操作
            require(not previous or previous.get("database_identity") == identity,
                    "Existing deployment metadata identifies a different database server")
            # 经 self.db.reference 取得 expected，供 verify_current 后续步骤使用
            expected = self.db.reference(git_file(self.repo, self.revision, SQL + "/full/initial_schema.sql").decode())
            # 调用 self.verify_structure 完成 verify_current 此阶段的边界操作
            self.verify_structure(expected, label="Current installed")
            # 经 self.db.fingerprint 取得 schema_hash，供 verify_current 后续步骤使用
            schema_hash = self.db.fingerprint()
            # 经 self.db.sql 取得 count，供 verify_current 后续步骤使用
            count = self.db.sql("SELECT COUNT(*) FROM users WHERE role='admin' AND is_active=1 AND deleted_at IS NULL",
                                database=self.db.name)
            # 在 verify_current 继续前校验此处约束，失败即停止当前操作
            require(count.isdigit() and int(count) > 0, "Initialize the current administrator before registration")
            # 经 self.redis_probe 取得 redis，供 verify_current 后续步骤使用
            redis = self.redis_probe()
            # 在 verify_current 继续前校验此处约束，失败即停止当前操作
            require(self.http_ready(release["version"]), "Current HTTP role readiness/version verification failed")
            # 调用 self.worker_check 完成 verify_current 此阶段的边界操作
            self.worker_check("--check")
            # 调用 self.worker_check 完成 verify_current 此阶段的边界操作
            self.worker_check("--health")
            # 调用 self.verify_spool 完成 verify_current 此阶段的边界操作
            self.verify_spool()
            # 在 verify_current 继续前校验此处约束，失败即停止当前操作
            require(self.config.get("frontend_health_url"), "Set the existing frontend_health_url before verification")
            # 经 urlparse 取得 parsed，供 verify_current 后续步骤使用
            parsed = urlparse(self.config["frontend_health_url"])
            # 在 verify_current 继续前校验此处约束，失败即停止当前操作
            require(parsed.scheme in {"http", "https"} and parsed.hostname and not parsed.username
                    and not parsed.password and not parsed.query and not parsed.fragment,
                    "Use the existing local frontend URL without credentials or query parameters")
            # 调用 self.verify_frontend 完成 verify_current 此阶段的边界操作
            self.verify_frontend()
            # 经 command 取得 body_status，供 verify_current 后续步骤使用
            body_status = command(
                ["curl", "--noproxy", "*", "--silent", "--show-error", "--compressed", "--max-time", "15",
                 "--resolve", f"{parsed.hostname}:{parsed.port or (443 if parsed.scheme == 'https' else 80)}:127.0.0.1",
                 "--write-out", "\n%{http_code}", self.config["frontend_health_url"]],
                env=self.application_env(), label="current frontend content",
            )
            # 经 body_status.rpartition 取得 (body, separator, status)，供 verify_current 后续步骤使用
            body, separator, status = body_status.rpartition(b"\n")
            # 在 verify_current 继续前校验此处约束，失败即停止当前操作
            require(separator and status == b"200" and body == (Path(self.config["frontend_dist"]) / "index.html").read_bytes(),
                    "Frontend HTTP response differs from the installed current index")
            # 调用 self.check_lock 完成 verify_current 此阶段的边界操作
            self.check_lock()
            # 调用 self.clean_checkout 完成 verify_current 此阶段的边界操作
            self.clean_checkout()
            # 在 verify_current 继续前校验此处约束，失败即停止当前操作
            require(git(self.repo, "rev-parse", "HEAD").decode().strip() == self.revision, "Checkout changed during verification")
            # 在 verify_current 继续前校验此处约束，失败即停止当前操作
            require(file_digest(self.config_path) == profile_hash and file_digest(Path(self.config["environment_file"])) == environment_hash,
                    "Profile/environment changed during verification")
            # 在 verify_current 继续前校验此处约束，失败即停止当前操作
            require((file_digest(self.state_file) if self.state_file.exists() else None) == previous_hash,
                    "Deployment state changed during verification")
            # 在 verify_current 继续前校验此处约束，失败即停止当前操作
            require(self.db.identity() == identity and self.db.fingerprint() == schema_hash,
                    "Database identity/schema changed during verification")
            # 调用 self.redis_probe 完成 verify_current 此阶段的边界操作
            self.redis_probe(expected=redis)
            # 在 verify_current 继续前校验此处约束，失败即停止当前操作
            require(self.service_snapshot("upgrade") == snapshots and current_runtime_processes(self.config, self.repo) == processes,
                    "Current services/processes changed during verification")
            # 保存 run_id 的阶段状态，供 verify_current 后续判断与输出复用
            run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:12]
            # 为 verify_current 固定 state 的成员与顺序，后续处理以此集合为边界
            state = {
                "format_version": FORMAT, "project_dir": str(self.repo),
                "database_identity": identity, "database_version": release["version"], "schema_sha256": schema_hash,
                "full_schema_baseline": {"version": release["version"], "sha256": release["full_sha256"]},
                "migrations": [], "application_version": release["version"], "application_commit": self.revision,
                "environment_sha256": environment_hash, "profile_file_sha256": profile_hash,
                "pending_run": None, "last_phase": "verified-current", "last_run": run_id, "verified_at": now(),
                "frontend_probe": {"url": self.config["frontend_health_url"], "index_sha256": digest(body)},
            }
            # 为 verify_current 固定 report 的成员与顺序，后续处理以此集合为边界
            report = {
                "operation": "verify-current", "status": "verified", "registered": record,
                "application_commit": self.revision, "version": release["version"],
                "database_identity": identity, "schema_sha256": schema_hash,
                "redis": {key: redis[key] for key in ("run_id", "database")},
                "services": {name: service_role(self.config, name) for name in self.units},
                "processes": processes, "frontend": state["frontend_probe"],
            }
            # 依据 record 区分处理路径，保证 verify_current 只执行适用分支
            if record:
                # 保存 directory 的阶段状态，供 verify_current 后续判断与输出复用
                directory = self.state_dir / "runs" / run_id
                # 调用 directory.mkdir 完成 verify_current 此阶段的边界操作
                directory.mkdir(parents=True, mode=0o700)
                # 调用 atomic_json 完成 verify_current 此阶段的边界操作
                atomic_json(directory / "run.json", {
                    "format_version": FORMAT, "operation": "verify-current", "id": run_id, "phase": "verified",
                    "verified_at": state["verified_at"], "previous_state_sha256": previous_hash,
                    "verified_state_sha256": digest(encode(state)), "verification": report,
                })
                # 调用 atomic_json 完成 verify_current 此阶段的边界操作
                atomic_json(self.state_file, state)
            # 将 report 交还调用方，作为 verify_current 的处理结果
            return report

    def preflight(self, mode: str = "upgrade", *, retry_run: str | None = None) -> dict[str, Any]:
        """Verify the current managed baseline without changing application state."""
        # 在 preflight 继续前校验此处约束，失败即停止当前操作
        require(mode in {"install", "upgrade"}, "Normal deployment supports install or upgrade only")
        # 经 self.retry_baseline 取得 (baseline, retry)，供 preflight 后续步骤使用
        baseline, retry = self.retry_baseline(mode, retry_run)
        # 依据 mode、retry 区分处理路径，保证 preflight 只执行适用分支
        if mode == "upgrade" and not retry:
            # 在 preflight 继续前校验此处约束，失败即停止当前操作
            require(
                baseline and baseline.get("database_version") and baseline.get("application_commit"),
                "Upgrade requires verified current deployment state; a completed current manual installation must pass verify-current --record first",
            )
            # 核对 baseline 满足 preflight 的预期契约
            assert baseline is not None
            # 在 preflight 继续前校验此处约束，失败即停止当前操作
            require(
                version(baseline["database_version"]) >= version(MINIMUM_BASELINE),
                "Unsupported database baseline; do not edit version fields. A completed current manual installation must pass verify-current --record",
            )
        # 依据 retry 区分处理路径，保证 preflight 只执行适用分支
        elif not retry:
            # 在 preflight 继续前校验此处约束，失败即停止当前操作
            require(not baseline, "Install requires a new empty deployment state")
        # 调用 validate_service_roles 完成 preflight 此阶段的边界操作
        validate_service_roles(self.config)
        # 调用 publication_boundaries 完成 preflight 此阶段的边界操作
        publication_boundaries(self.config, self.repo, self.revision, self.config_path)
        # 在 preflight 继续前校验此处约束，失败即停止当前操作
        require(SHA_RE.fullmatch(self.revision), "Use a fixed full target commit")
        # 在 preflight 继续前校验此处约束，失败即停止当前操作
        require(self.config_path is not None, "Keep the original explicit profile path")
        # 核对 self.config_path 满足 preflight 的预期契约
        assert self.config_path is not None
        # 调用 self.check_version_metadata 完成 preflight 此阶段的边界操作
        self.check_version_metadata()
        # 逐轮处理 此处限定的输入，使 preflight 按声明的范围推进
        for executable in ("git", "mysql", "systemctl", "node", "npm", "runuser", "curl"):
            # 在 preflight 继续前校验此处约束，失败即停止当前操作
            require(shutil.which(executable), "Install host prerequisite: " + executable)
        # 调用 self.clean_checkout 完成 preflight 此阶段的边界操作
        self.clean_checkout()
        # 经 git(…).decode(…).strip 取得 head，供 preflight 后续步骤使用
        head = git(self.repo, "rev-parse", "HEAD").decode().strip()
        # 在 preflight 继续前校验此处约束，失败即停止当前操作
        require(
            git(self.repo, "rev-parse", "--show-toplevel").decode().strip() == str(self.repo),
            "Select the exact Git repository root",
        )
        # 调用 git 完成 preflight 此阶段的边界操作
        git(self.repo, "merge-base", "--is-ancestor", head, self.revision)
        # 经 current_release 取得 target，供 preflight 后续步骤使用
        target = current_release(self.repo, self.revision)
        # 在 preflight 继续前校验此处约束，失败即停止当前操作
        require(
            version(target["version"]) >= version(MINIMUM_BASELINE), "Target predates the current supported baseline"
        )
        # 保存 migrations 的阶段状态，供 preflight 后续判断与输出复用
        migrations = (
            forward_migrations(self.repo, self.revision, baseline["database_version"])
            if baseline and baseline.get("database_version")
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else []
        )
        # 经 self.db.identity 取得 identity，供 preflight 后续步骤使用
        identity = self.db.identity()
        # 经 self.db.structure 取得 structure，供 preflight 后续步骤使用
        structure = self.db.structure()
        # 依据 baseline 区分处理路径，保证 preflight 只执行适用分支
        if baseline:
            # 在 preflight 继续前校验此处约束，失败即停止当前操作
            require(identity == baseline.get("database_identity"), "Database server identity differs from baseline")
            # 在 preflight 继续前校验此处约束，失败即停止当前操作
            require(
                head
                in (
                    {retry["plan"]["head_before"], self.revision}
                    if retry.get("database_verified")
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else {retry["plan"]["head_before"]}
                )
                if retry
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else head == baseline["application_commit"],
                "Checkout differs from deployed application commit",
            )
            # 在 preflight 继续前校验此处约束，失败即停止当前操作
            require(
                digest(encode(structure))
                == (baseline.get("schema_sha256") or (retry["plan"]["database_schema_sha256"] if retry else None)),
                "Database schema differs from verified baseline",
            )
            # 依据 retry 区分处理路径，保证 preflight 只执行适用分支
            if not retry:
                # 在 preflight 继续前校验此处约束，失败即停止当前操作
                require(
                    self.http_ready(baseline["application_version"]),
                    "Current five-role HTTP readiness/version differs from baseline",
                )
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 在 preflight 继续前校验此处约束，失败即停止当前操作
            require(not structure["tables"], "Install requires an empty application database")
        # 在 preflight 继续前校验此处约束，失败即停止当前操作
        require(Path(self.config["python"]).is_file(), "Configured Python is missing")
        # 恢复 interpreter 的结构化输入，后续逻辑只处理解析后的数据形状
        interpreter = json.loads(
            command(
                [
                    self.config["python"],
                    "-c",
                    "import sys,json; print(json.dumps({'version':list(sys.version_info[:2]),'executable':sys._base_executable}))",
                ],
                label="Bootstrap Python identity",
            ).decode()
        )
        # 在 preflight 继续前校验此处约束，失败即停止当前操作
        require(tuple(interpreter["version"]) >= (3, 12), "Python >= 3.12 is required")
        # 经 str 取得 bootstrap_python，供 preflight 后续步骤使用
        bootstrap_python = str(Path(interpreter["executable"]).resolve(strict=True))
        # 经 self.application_env 取得 env，供 preflight 后续步骤使用
        env = self.application_env()
        # 调用 validate_consumer_coverage 完成 preflight 此阶段的边界操作
        validate_consumer_coverage(self.config, target["version"], env)
        # 保存 snapshots 的阶段状态，供 preflight 后续判断与输出复用
        snapshots = self.service_snapshot(mode, recovery=True) if retry else self.service_snapshot(mode)
        # 调用 self.validate_worker_job_coverage 完成 preflight 此阶段的边界操作
        self.validate_worker_job_coverage("install" if retry else mode, target["version"], snapshots)
        # 调用 self.no_unmanaged_writers 完成 preflight 此阶段的边界操作
        self.no_unmanaged_writers()
        # 依据 mode、retry 区分处理路径，保证 preflight 只执行适用分支
        if mode == "install" and not retry:
            # 在 preflight 继续前校验此处约束，失败即停止当前操作
            require(
                not any(item["active"] for item in snapshots.values()), "Install requires stopped application services"
            )
            # 逐轮处理 self.units，使 preflight 按声明的范围推进
            for name in self.units:
                # 调用 self.service_unit 完成 preflight 此阶段的边界操作
                self.service_unit(name)
        # 在 preflight 继续前校验此处约束，失败即停止当前操作
        require(
            self.config.get("frontend_health_url"), "Set frontend_health_url to the actual local static HTTP endpoint"
        )
        # 经 urlparse 取得 address，供 preflight 后续步骤使用
        address = urlparse(self.config["frontend_health_url"])
        # 在 preflight 继续前校验此处约束，失败即停止当前操作
        require(
            not address.username and not address.password and not address.query and not address.fragment,
            "Frontend probe URL must not contain credentials, query parameters or fragments",
        )
        # 保存 local_env 的阶段状态，供 preflight 后续判断与输出复用
        local_env = self.app / ".env"
        # 在 preflight 继续前校验此处约束，失败即停止当前操作
        require(
            not local_env.exists() or file_digest(local_env) == file_digest(Path(self.config["environment_file"])),
            "Checkout .env differs from the configured environment",
        )
        # 保存 redis_state 的阶段状态，供 preflight 后续判断与输出复用
        redis_state = (
            self.redis_probe()
            if (Path(self.config["venv"]) / "bin/python").is_file()
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else {"database": int(env.get("REDIS_DB", "0"))}
        )
        # 依据 mode、retry、redis_state 区分处理路径，保证 preflight 只执行适用分支
        if mode == "install" and not retry and "dbsize" in redis_state:
            # 在 preflight 继续前校验此处约束，失败即停止当前操作
            require(redis_state["dbsize"] == 0, "Install requires empty Redis")
        # 经 self.frontend_files 取得 files，供 preflight 后续步骤使用
        files = self.frontend_files()
        # 将 FORMAT、mode、self.revision、target、bootstrap_python 交还调用方，作为 preflight 的处理结果
        return {
            "format_version": FORMAT,
            "operation": "normal-deployment",
            "mode": mode,
            "run_id": datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:12],
            "project_dir": str(self.repo),
            "target_commit": self.revision,
            "target_version": target["version"],
            "target_release": target,
            "bootstrap_python": bootstrap_python,
            "target_configuration": self.config,
            "head_before": head,
            "checkout_branch": git(self.repo, "rev-parse", "--abbrev-ref", "HEAD").decode().strip(),
            "database_identity": identity,
            "database_schema_sha256": digest(encode(structure)),
            "baseline": baseline,
            "retry_run": retry["id"] if retry else None,
            "retry_skip_database": bool(retry and retry.get("database_verified")),
            "forward_migrations": migrations,
            "redis": redis_state,
            "services": snapshots,
            "artifact_layouts": {key: path_layout(Path(self.config[key])) for key in ("venv", "frontend_dist")},
            "rebuild_venv": True,
            "rebuild_frontend": True,
            "initialize_database": mode == "install",
            "frontend_files": files,
            "frontend_environment_sha256": digest(encode(files)),
            "environment_parameters": self.environment_parameter_diff(),
            "config_sha256": digest(encode(self.config)),
            "profile_file_sha256": file_digest(self.config_path),
            "database_action": "current full + seed into empty schema"
            if mode == "install"
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else "verified forward migrations only",
            "redis_action": "read-only identity check; preserve keys",
            "preserve": ["users", "data", "logs", "spool", "configuration", "keys", "certificates", "token cutoff"],
        }

    def redis_probe(
        self, *, python: Path | None = None, directory: Path | None = None, expected: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Read identity and size without mutating Redis keys."""
        # 固定 code 的完整文本契约，避免处理时改变原有语法或占位符
        code = """import json,sys
try:
 import redis
 from app.core.config import settings as s
 r=redis.Redis(host=s.REDIS_HOST,port=s.REDIS_PORT,db=s.REDIS_DB,password=s.REDIS_PASSWORD or None,socket_timeout=5,socket_connect_timeout=5)
 info=r.info('server'); cluster=r.info('cluster')
 assert not cluster.get('cluster_enabled',0)
 value={'run_id':info['run_id'],'database':s.REDIS_DB,'dbsize':r.dbsize()}
 expected=json.loads(sys.argv[1])
 if expected: assert value['run_id']==expected['run_id'] and value['database']==expected['database']
 print(json.dumps(value)); r.close()
except Exception:
 print('Redis identity validation failed; values are hidden',file=sys.stderr); sys.exit(1)
"""
        # 恢复 value 的结构化输入，后续逻辑只处理解析后的数据形状
        value: dict[str, Any] = json.loads(
            self.app_command(
                ["-c", code, json.dumps(expected or {})],
                python=python,
                directory=directory,
                label="Redis read-only identity",
            )
            .decode()
            .splitlines()[-1]
        )
        # 在 redis_probe 继续前校验此处约束，失败即停止当前操作
        require(isinstance(value.get("run_id"), str) and value["run_id"], "Redis server identity unavailable")
        # 将 value 交还调用方，作为 redis_probe 的处理结果
        return value

    def install_database(self) -> None:
        """Initialize an empty schema or apply verified forward SQL once."""
        # 保存 plan 的阶段状态，供 install_database 后续判断与输出复用
        plan = self.run["plan"]
        # 在 install_database 继续前校验此处约束，失败即停止当前操作
        require(plan["mode"] in {"install", "upgrade"}, "Unsupported normal database operation")
        # 在 install_database 继续前校验此处约束，失败即停止当前操作
        require(
            bool(IDENTIFIER.fullmatch(self.db.name))
            and self.db.name.lower() not in {"mysql", "sys", "information_schema", "performance_schema"},
            "System/non-application database is forbidden",
        )
        # 调用 self.check_lock 完成 install_database 此阶段的边界操作
        self.check_lock()
        # 在 install_database 继续前校验此处约束，失败即停止当前操作
        require(self.db.identity() == plan["database_identity"], "Database identity changed before SQL")
        # 依据 plan 区分处理路径，保证 install_database 只执行适用分支
        if plan["mode"] == "install":
            # 在 install_database 继续前校验此处约束，失败即停止当前操作
            require(not self.db.structure()["tables"], "Install database must still be empty")
            # 调用 self.checkpoint 完成 install_database 此阶段的边界操作
            self.checkpoint("database_running", database_changed=True)
            # 逐轮处理 此处限定的输入，使 install_database 按声明的范围推进
            for filename in ("full/initial_schema.sql", "seed/seed_data_full.sql"):
                # 调用 self.db.execute_release 完成 install_database 此阶段的边界操作
                self.db.execute_release(git_file(self.repo, self.revision, SQL + "/" + filename).decode(), self.db.name)
            # 通过 self.run[索引].update 维护 install_database 的阶段集合，使后续成员处理基于最新状态
            self.run["state"].update(
                full_schema_baseline={
                    "version": plan["target_version"],
                    "sha256": plan["target_release"]["full_sha256"],
                },
                migrations=[],
            )
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 逐轮处理 plan，使 install_database 按声明的范围推进
            for migration in plan["forward_migrations"]:
                # 调用 self.check_lock 完成 install_database 此阶段的边界操作
                self.check_lock()
                # 经 git_file 取得 source，供 install_database 后续步骤使用
                source = git_file(self.repo, self.revision, APP + "/migrations/" + migration["file"])
                # 在 install_database 继续前校验此处约束，失败即停止当前操作
                require(digest(source) == migration["sha256"], "Migration fixed-object checksum differs")
                # 调用 self.checkpoint 完成 install_database 此阶段的边界操作
                self.checkpoint("migration_running", database_changed=True, current_migration=migration["file"])
                # 调用 self.db.sql 完成 install_database 此阶段的边界操作
                self.db.sql(source.decode(), database=self.db.name)
                # 在 install_database 继续前校验此处约束，失败即停止当前操作
                require(
                    self.db.sql(migration["verify_sql"], database=self.db.name).strip() == "1",
                    "Migration postcondition failed: " + migration["file"],
                )
                # 通过 self.run[索引].setdefault(…).append 维护 install_database 的阶段集合，使后续成员处理基于最新状态
                self.run["state"].setdefault("migrations", []).append(
                    {key: migration[key] for key in ("file", "version", "sha256")} | {"applied_at": now()}
                )
                # 通过 self.run[索引].update 维护 install_database 的阶段集合，使后续成员处理基于最新状态
                self.run["state"].update(database_version=migration["version"], schema_sha256=self.db.fingerprint())
                # 调用 self.checkpoint 完成 install_database 此阶段的边界操作
                self.checkpoint("migration_verified")
        # 调用 self.verify_structure 完成 install_database 此阶段的边界操作
        self.verify_structure(self.run["target_structure"], label="Target schema")
        # 通过 self.run[索引].update 维护 install_database 的阶段集合，使后续成员处理基于最新状态
        self.run["state"].update(database_version=plan["target_version"], schema_sha256=self.db.fingerprint())
        # 调用 self.checkpoint 完成 install_database 此阶段的边界操作
        self.checkpoint("database_verified", database_verified=True)

    def install_services(self) -> None:
        """Create explicitly selected current units only for a fresh installation."""
        # 根据 self.run 识别可提前完成的路径，避免继续执行后续步骤
        if self.run["plan"]["mode"] != "install":
            # 在 install_services 此路径结束处理，避免落入后续不适用的操作
            return
        # 逐轮处理 self.units，使 install_services 按声明的范围推进
        for name in self.units:
            # 保存 path 的阶段状态，供 install_services 后续判断与输出复用
            path = Path("/etc/systemd/system") / name
            # 依据 self.run[索引].get、self.run、name 区分处理路径，保证 install_services 只执行适用分支
            if self.run["plan"].get("retry_run") and not self.run["plan"]["services"][name]["missing"]:
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 在 install_services 继续前校验此处约束，失败即停止当前操作
            require(
                not path.exists() and not path.is_symlink() and unit_info(name).get("LoadState") == "not-found",
                "Install unit already exists: " + name,
            )
            # 通过 path.write_text 交付 install_services 的输出，使调用方或后续步骤取得结果
            path.write_text(self.service_unit(name))
            # 调用 os.chmod 完成 install_services 此阶段的边界操作
            os.chmod(path, 0o644)
        # 调用 command 完成 install_services 此阶段的边界操作
        command(
            ["systemd-analyze", "verify", *[str(Path("/etc/systemd/system") / name) for name in self.units]],
            label="current units",
            log=self.log,
        )
        # 调用 systemctl 完成 install_services 此阶段的边界操作
        systemctl("daemon-reload")

    def activate(self) -> None:
        """Publish a fast-forward revision while retaining configuration and data."""
        # 核对 self.run_dir 满足 activate 的预期契约
        assert self.run_dir is not None
        # 调用 self.check_lock 完成 activate 此阶段的边界操作
        self.check_lock()
        # 调用 self.validate_checkout 完成 activate 此阶段的边界操作
        self.validate_checkout()
        # 调用 publication_boundaries 完成 activate 此阶段的边界操作
        publication_boundaries(self.config, self.repo, self.revision, self.config_path)
        # 调用 self.checkpoint 完成 activate 此阶段的边界操作
        self.checkpoint("activating")
        # 调用 git 完成 activate 此阶段的边界操作
        git(self.repo, "merge", "--ff-only", "--no-edit", self.revision)
        # 依据 BinOp.exists、self.app 区分处理路径，保证 activate 只执行适用分支
        if not (self.app / ".env").exists():
            # 调用 BinOp.symlink_to 完成 activate 此阶段的边界操作
            (self.app / ".env").symlink_to(self.config["environment_file"])
        # 逐轮处理 此处限定的输入，使 activate 按声明的范围推进
        for key in ("venv", "frontend_dist"):
            # 调用 self.publish_artifact 完成 activate 此阶段的边界操作
            self.publish_artifact(key, self.run["new_venv" if key == "venv" else "new_frontend"])
        # 调用 self.verify_frontend 完成 activate 此阶段的边界操作
        self.verify_frontend()
        # 调用 self.install_services 完成 activate 此阶段的边界操作
        self.install_services()
        # 依据 self.run 区分处理路径，保证 activate 只执行适用分支
        if self.run["plan"]["mode"] == "install":
            # 调用 self.checkpoint 完成 activate 此阶段的边界操作
            self.checkpoint("bootstrapping")
            # 调用 self.app_command 完成 activate 此阶段的边界操作
            self.app_command(["-m", "app.bootstrap"], timeout=180, label="initial application bootstrap")
        # 经 self.service_snapshot 取得 snapshots，供 activate 后续步骤使用
        snapshots = self.service_snapshot("install")
        # 调用 self.validate_worker_job_coverage 完成 activate 此阶段的边界操作
        self.validate_worker_job_coverage("install", self.run["plan"]["target_version"], snapshots)
        # 调用 self.worker_check 完成 activate 此阶段的边界操作
        self.worker_check("--check", services=self.units)
        # 调用 self.verify_spool 完成 activate 此阶段的边界操作
        self.verify_spool()
        # 调用 self.checkpoint 完成 activate 此阶段的边界操作
        self.checkpoint("starting", startup_at=now())
        # 逐轮处理 sorted、self.units、HTTP_ROLES、service_role、self.config，使 activate 按声明的范围推进
        for name in sorted(self.units, key=lambda name: service_role(self.config, name) in HTTP_ROLES):
            # 调用 systemctl 完成 activate 此阶段的边界操作
            systemctl("start", name)
        # 调用 self.checkpoint 完成 activate 此阶段的边界操作
        self.checkpoint("health_check")
        # 保存 deadline 的阶段状态，供 activate 后续判断与输出复用
        deadline = time.monotonic() + self.config.get("health_timeout", 120)
        # 逐轮处理 deadline、time.monotonic，使 activate 按声明的范围推进
        while time.monotonic() < deadline:
            # 依据 self.http_ready、self.run 区分处理路径，保证 activate 只执行适用分支
            if self.http_ready(self.run["plan"]["target_version"]):
                # 结束当前循环，继续执行循环后的步骤
                break
            # 调用 time.sleep 完成 activate 此阶段的边界操作
            time.sleep(1)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 终止 activate 此条失败路径，将异常交给调用方决定后续处理
            raise DeploymentError("Current HTTP readiness/version timed out")
        # 在 activate 继续前校验此处约束，失败即停止当前操作
        require(
            all(unit_info(name).get("ActiveState") == "active" for name in self.units), "A current role is inactive"
        )
        # 调用 self.worker_check 完成 activate 此阶段的边界操作
        self.worker_check("--health", startup_at=self.run["startup_at"], services=self.units)
        # 调用 self.verify_frontend 完成 activate 此阶段的边界操作
        self.verify_frontend()
        # 调用 systemctl 完成 activate 此阶段的边界操作
        systemctl("enable", *self.units)
        # 保存 state 的阶段状态，供 activate 后续判断与输出复用
        state = self.run["state"]
        # 通过 state.update 维护 activate 的阶段集合，使后续成员处理基于最新状态
        state.update(
            application_version=self.run["plan"]["target_version"],
            application_commit=self.revision,
            pending_run=None,
            last_phase="completed",
            last_run=self.run["id"],
            deployed_at=now(),
            environment_sha256=self.run["environment_sha256"],
        )
        # 通过 self.run.update 维护 activate 的阶段集合，使后续成员处理基于最新状态
        self.run.update(phase="completed", completed_at=now())
        # 调用 atomic_json 完成 activate 此阶段的边界操作
        atomic_json(self.run_dir / "run.json", self.run)
        # 调用 atomic_json 完成 activate 此阶段的边界操作
        atomic_json(self.state_file, state)
        # 调用 stage_progress 完成 activate 此阶段的边界操作
        stage_progress("completed", self.run["id"])

    def apply(self, mode: str = "upgrade", *, retry_run: str | None = None) -> None:
        """Normal publication never clears application data or replays an uncertain run."""
        # 在 apply 继续前校验此处约束，失败即停止当前操作
        require(mode in {"upgrade", "install"}, "Normal deployment supports install or upgrade only")
        # 在 apply 继续前校验此处约束，失败即停止当前操作
        require(self.config_path is not None, "Original profile path is required")
        # 核对 self.config_path 满足 apply 的预期契约
        assert self.config_path is not None
        # 在 self.locked() 的协调范围内处理共享状态，避免未受控的并发交错
        with self.locked():
            # 保存 plan 的阶段状态，供 apply 后续判断与输出复用
            plan = self.preflight(mode, retry_run=retry_run) if retry_run else self.preflight(mode)
            # 通过 print 交付 apply 的输出，使调用方或后续步骤取得结果
            print(json.dumps(review_plan(plan), ensure_ascii=False, indent=2))
            # 保存 self.run_dir 的阶段状态，供 apply 后续判断与输出复用
            self.run_dir = self.state_dir / "runs" / plan["run_id"]
            # 调用 self.run_dir.mkdir 完成 apply 此阶段的边界操作
            self.run_dir.mkdir(parents=True, mode=0o700)
            # 保存 self.log 的阶段状态，供 apply 后续判断与输出复用
            self.log = self.run_dir / "commands.log"
            # 保存 self.db.log 的阶段状态，供 apply 后续判断与输出复用
            self.db.log = self.log
            # 为 apply 固定 self.run 的成员与顺序，后续处理以此集合为边界
            self.run = {
                "format_version": FORMAT,
                "operation": "normal-deployment",
                "id": plan["run_id"],
                "plan": plan,
                "state": json.loads(
                    json.dumps(
                        plan.get("baseline")
                        or {
                            "format_version": FORMAT,
                            "project_dir": str(self.repo),
                            "database_identity": plan["database_identity"],
                        }
                    )
                ),
                "environment_sha256": plan["environment_parameters"]["environment_sha256"],
                "created_at": now(),
                "services_touched": bool(plan.get("retry_run")),
                "database_changed": bool(plan.get("retry_skip_database")),
                "database_verified": bool(plan.get("retry_skip_database")),
            }
            # 调用 self.checkpoint 完成 apply 此阶段的边界操作
            self.checkpoint("planned")
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 调用 self.prepare 完成 apply 此阶段的边界操作
                self.prepare()
                # 调用 self.check_lock 完成 apply 此阶段的边界操作
                self.check_lock()
                # 调用 self.validate_checkout 完成 apply 此阶段的边界操作
                self.validate_checkout()
                # 在 apply 继续前校验此处约束，失败即停止当前操作
                require(
                    file_digest(self.config_path) == plan["profile_file_sha256"], "Profile changed during preparation"
                )
                # 在 apply 继续前校验此处约束，失败即停止当前操作
                require(
                    file_digest(Path(self.config["environment_file"])) == self.run["environment_sha256"],
                    "Environment changed during preparation",
                )
                # 在 apply 继续前校验此处约束，失败即停止当前操作
                require(
                    self.frontend_files() == plan["frontend_files"], "Frontend configuration changed during preparation"
                )
                # 保存 snapshot 的阶段状态，供 apply 后续判断与输出复用
                snapshot = (
                    self.service_snapshot(mode, recovery=True) if plan.get("retry_run") else self.service_snapshot(mode)
                )
                # 在 apply 继续前校验此处约束，失败即停止当前操作
                require(snapshot == plan["services"], "Services changed during preparation")
                # 在 apply 继续前校验此处约束，失败即停止当前操作
                require(self.db.identity() == plan["database_identity"], "Database identity changed during preparation")
                # 在 apply 继续前校验此处约束，失败即停止当前操作
                require(
                    self.db.fingerprint() == plan["database_schema_sha256"],
                    "Database structure changed during preparation",
                )
                # 调用 self.no_unmanaged_writers 完成 apply 此阶段的边界操作
                self.no_unmanaged_writers()
                # 经 self.redis_probe 取得 redis_state，供 apply 后续步骤使用
                redis_state = self.redis_probe(
                    python=Path(self.run["new_venv"]) / "bin/python",
                    directory=Path(self.run["runtime"]) / "source" / APP,
                    expected=plan["redis"] if "run_id" in plan["redis"] else None,
                )
                # 依据 mode、plan.get 区分处理路径，保证 apply 只执行适用分支
                if mode == "install" and not plan.get("retry_skip_database"):
                    # 在 apply 继续前校验此处约束，失败即停止当前操作
                    require(redis_state["dbsize"] == 0, "Install requires empty Redis")
                # 调用 self.checkpoint 完成 apply 此阶段的边界操作
                self.checkpoint("stopping", services_touched=True)
                # 完成 self.stop 的资源收尾，避免 apply 结束后继续占用该资源
                self.stop()
                # 逐轮处理 plan[索引].items、plan，使 apply 按声明的范围推进
                for name, item in plan["services"].items():
                    # 依据 item 区分处理路径，保证 apply 只执行适用分支
                    if not item["missing"]:
                        # 调用 systemctl 完成 apply 此阶段的边界操作
                        systemctl("disable", name)
                # 按此处筛选与映射规则准备 self.run['artifacts']，限定后续处理的数据范围
                self.run["artifacts"] = {
                    key: {"kind": "in-place-v2", "layout": layout, "mutation_started": False}
                    for key, layout in plan["artifact_layouts"].items()
                }
                # 依据 plan.get 区分处理路径，保证 apply 只执行适用分支
                if plan.get("retry_skip_database"):
                    # 调用 self.verify_structure 完成 apply 此阶段的边界操作
                    self.verify_structure(self.run["target_structure"], label="Previously verified retry schema")
                    # 调用 self.checkpoint 完成 apply 此阶段的边界操作
                    self.checkpoint("database_verified", database_verified=True)
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # 调用 self.install_database 完成 apply 此阶段的边界操作
                    self.install_database()
                # 调用 self.activate 完成 apply 此阶段的边界操作
                self.activate()
            # 捕获此处列出的异常，按该分支的规则处理失败
            except BaseException as error:
                # 调用 self.failed 完成 apply 此阶段的边界操作
                self.failed(error)
                # 终止 apply 此条失败路径，将异常交给调用方决定后续处理
                raise

    def environment_parameter_diff(self) -> dict[str, Any]:
        """Compare names in the configured file with the pinned target's template, including comments."""
        # 经 Path(…).resolve 取得 path，供 environment_parameter_diff 后续步骤使用
        path = Path(self.config["environment_file"]).resolve()
        # 保存 data 的本次读取快照，后续校验以同一份输入为准
        data = path.read_bytes()
        # 保存 template 的阶段状态，供 environment_parameter_diff 后续判断与输出复用
        template = APP + "/.env.example"
        # 经 set 取得 actual，供 environment_parameter_diff 后续步骤使用
        actual = set(parse_environment(data, include_commented=True))
        # 经 set 取得 expected，供 environment_parameter_diff 后续步骤使用
        expected = set(parse_environment(git_file(self.repo, self.revision, template), include_commented=True))
        # 将 template、self.revision、str、path、digest 交还调用方，作为 environment_parameter_diff 的处理结果
        return {
            "file": str(path),
            "template": template,
            "template_commit": self.revision,
            "environment_sha256": digest(data),
            "missing": sorted(expected - actual),
            "extra": sorted(actual - expected),
        }

    def application_env(self) -> dict[str, str]:
        """Use selected file settings over the explicitly allowed ambient environment."""
        # 将 application_environment、Path、self.config 交还调用方，作为 application_env 的处理结果
        return application_environment(Path(self.config["environment_file"]))

    def app_command(
        self,
        args: list[str],
        *,
        directory: Path | None = None,
        python: Path | None = None,
        timeout: int = 120,
        label: str,
    ) -> bytes:
        """Bootstrap and diagnostics run with application privileges and explicit configuration."""
        # 保存 executable 的阶段状态，供 app_command 后续判断与输出复用
        executable = python or Path(self.config["venv"]) / "bin/python"
        # 将 command、self.user、timeout、self.log、label 交还调用方，作为 app_command 的处理结果
        return command(
            [str(executable), *args],
            cwd=directory or self.app,
            user=self.user,
            env=self.application_env(),
            timeout=timeout,
            log=self.log,
            label=label,
        )

    # 定义函数 http_ready，接收 self, expected
    def http_ready(self, expected: str) -> bool:
        # 经 service_health_urls 取得 urls，供 http_ready 后续步骤使用
        urls = service_health_urls(self.config)
        # 根据 self.config.get 识别可提前完成的路径，避免继续执行后续步骤
        if self.config.get("service_roles"):
            # 将 all、ready、url、expected、name 交还调用方，作为 http_ready 的处理结果
            return all(
                ready(url, expected, expected_role=service_role(self.config, name)) for name, url in urls.items()
            )
        # 将 all、ready、url、expected、urls.values 交还调用方，作为 http_ready 的处理结果
        return all(ready(url, expected) for url in urls.values())

    def worker_check(self, option: str, *, startup_at: str | None = None, services: list[str] | None = None) -> None:
        """Probe each current-role unit's actual selection and disabled-list semantics."""
        # 逐轮处理 self.config，使 worker_check 按声明的范围推进
        for name in self.config["poller_services"]:
            # 依据 services、name 区分处理路径，保证 worker_check 只执行适用分支
            if services is not None and name not in services:
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 经 unit_info 取得 info，供 worker_check 后续步骤使用
            info = unit_info(name)
            # A worker exiting after the caller's active-state check must not silently disappear.
            if option == "--health":
                # 在 worker_check 继续前校验此处约束，失败即停止当前操作
                require(info.get("ActiveState") == "active", "Expected worker is not active: " + name)
            # 经 service_role 取得 role，供 worker_check 后续步骤使用
            role = service_role(self.config, name)
            # 经 worker_cli_jobs 取得 selected，供 worker_check 后续步骤使用
            selected = worker_cli_jobs(info.get("ExecStart", ""), role, name)
            # 为 worker_check 固定 args 的成员与顺序，后续处理以此集合为边界
            args = ["-m", SERVICE_ENTRIES[role], option]
            # 依据 selected 区分处理路径，保证 worker_check 只执行适用分支
            if selected is not None:
                # 推进 args 的累计状态，让后续判定包含本轮处理结果
                args += ["--jobs", selected]
            # 依据 startup_at 区分处理路径，保证 worker_check 只执行适用分支
            if startup_at:
                # 推进 args 的累计状态，让后续判定包含本轮处理结果
                args += ["--startup-at", startup_at]
            # 调用 self.app_command 完成 worker_check 此阶段的边界操作
            self.app_command(args, label=name + " " + option)

    def verify_spool(self) -> None:
        """Probe shared persistence as the actual runtime user without chmod/chown or moving paths."""
        # 根据 self.config.get(…).values、self.config.get 识别可提前完成的路径，避免继续执行后续步骤
        if "audit-consumer" not in self.config.get("service_roles", {}).values():
            # 在 verify_spool 此路径结束处理，避免落入后续不适用的操作
            return
        # 调用 self.app_command 完成 verify_spool 此阶段的边界操作
        self.app_command(
            [
                "-c",
                "from pathlib import Path; import tempfile; "
                "from app.core.config import settings; "
                "p=Path(settings.REQUEST_AUDIT_SPOOL_DIRECTORY); "
                "p.mkdir(parents=True,exist_ok=True); "
                "f=tempfile.TemporaryFile(dir=p); f.write(b'probe'); f.flush(); "
                "import os; os.fsync(f.fileno()); f.close()",
            ],
            label="shared audit spool access",
        )

    def verify_structure(self, expected: dict[str, Any], *, label: str) -> None:
        """Check every release definition, allowing only physical table-column reordering."""
        # 经 self.db.structure 取得 current，供 verify_structure 后续步骤使用
        current = self.db.structure()
        # 经 schema_differences 取得 differences，供 verify_structure 后续步骤使用
        differences = schema_differences(current, expected)
        # 在 verify_structure 继续前校验此处约束，失败即停止当前操作
        require(not differences, label + " schema mismatch: " + ", ".join(differences))

    def prepare(self) -> None:
        """Prepare locked dependencies and static assets before stopping the old services."""
        # 保存 plan 的阶段状态，供 prepare 后续判断与输出复用
        plan = self.run["plan"]
        # 保存 runtime 的阶段状态，供 prepare 后续判断与输出复用
        runtime = self.state_dir / "runtime" / self.run["id"]
        # Record and announce preparation before snapshot extraction, including failure during directory creation.
        self.run["runtime"] = str(runtime)
        # 调用 self.checkpoint 完成 prepare 此阶段的边界操作
        self.checkpoint("preparing")
        # 依据 runtime.parent.exists 区分处理路径，保证 prepare 只执行适用分支
        if not runtime.parent.exists():
            # 调用 runtime.parent.mkdir 完成 prepare 此阶段的边界操作
            runtime.parent.mkdir(mode=0o711)
            # 调用 os.chmod 完成 prepare 此阶段的边界操作
            os.chmod(runtime.parent, 0o711)
        # 调用 runtime.mkdir 完成 prepare 此阶段的边界操作
        runtime.mkdir(mode=0o700)
        # 经 pwd.getpwnam 取得 identity，供 prepare 后续步骤使用
        identity = pwd.getpwnam(self.user)
        # 调用 os.chown 完成 prepare 此阶段的边界操作
        os.chown(runtime, identity.pw_uid, identity.pw_gid)
        # 保存 source 的阶段状态，供 prepare 后续判断与输出复用
        source = runtime / "source"
        # 调用 extract_snapshot 完成 prepare 此阶段的边界操作
        extract_snapshot(self.repo, self.revision, source, self.user)
        # 保存 app 的阶段状态，供 prepare 后续判断与输出复用
        app = source / APP
        # 调用 BinOp.symlink_to 完成 prepare 此阶段的边界操作
        (app / ".env").symlink_to(self.config["environment_file"])
        # The target's metadata checker runs with stdlib only and never imports the running application.
        command(
            [plan["bootstrap_python"], str(app / "tools/check_release_version.py")],
            cwd=app,
            user=self.user,
            log=self.log,
            label="release metadata",
        )
        # 保存 venv 的阶段状态，供 prepare 后续判断与输出复用
        venv = runtime / "venv" if plan["rebuild_venv"] else Path(self.config["venv"])
        # 依据 plan 区分处理路径，保证 prepare 只执行适用分支
        if plan["rebuild_venv"]:
            # The old venv may depend on an interpreter inside the tree being discarded.
            interpreter = plan["bootstrap_python"]
            # 调用 command 完成 prepare 此阶段的边界操作
            command(
                [interpreter, "-m", "venv", str(venv)],
                user=self.user,
                log=self.log,
                label="create preparation-only venv",
            )
            # 保存 wheels 的阶段状态，供 prepare 后续判断与输出复用
            wheels = runtime / "wheels"
            # 经 str 取得 self.run['wheelhouse']，供 prepare 后续步骤使用
            self.run["wheelhouse"] = str(wheels)
            progress(ui("准备并校验离线依赖包。", "Preparing and verifying offline wheels."))
            command(
                [str(venv / "bin/python"), "-I", "tools/prepare_runtime_wheels.py", "--destination", str(wheels)],
                user=self.user,
                cwd=app,
                timeout=1800,
                log=self.log,
                label="prepare locked runtime wheels",
            )
            self.run["wheel_lock_sha256"] = file_digest(wheels / "requirements.txt")
            command(
                [str(venv / "bin/python"), *self.offline_install_args()],
                user=self.user,
                cwd=app,
                timeout=1800,
                log=self.log,
                label="install locked Python dependencies",
            )
            command(
                [str(venv / "bin/python"), "-I", "tools/prepare_runtime_wheels.py", "--verify"],
                user=self.user,
                cwd=app,
                log=self.log,
                label="verify candidate image codecs",
            )
        # 调用 self.app_command 完成 prepare 此阶段的边界操作
        self.app_command(
            ["-m", "pip", "check"], directory=app, python=venv / "bin/python", label="Python dependency consistency"
        )
        # 调用 self.app_command 完成 prepare 此阶段的边界操作
        self.app_command(
            ["-m", "app.dependencies", "--strict"],
            directory=app,
            python=venv / "bin/python",
            label="application dependency contract",
        )
        # 依据 plan 区分处理路径，保证 prepare 只执行适用分支
        if plan["rebuild_frontend"]:
            # Keep existing local Vite inputs; the generated bundle still lives in the prepared snapshot.
            for name, checksum in plan["frontend_files"].items():
                # 保存 original 的阶段状态，供 prepare 后续判断与输出复用
                original = self.app / "frontend" / name
                # 在 prepare 继续前校验此处约束，失败即停止当前操作
                require(file_digest(original) == checksum, "Frontend configuration changed during preparation")
                # 保存 destination 的阶段状态，供 prepare 后续判断与输出复用
                destination = app / "frontend" / name
                # 在 prepare 继续前校验此处约束，失败即停止当前操作
                require(not destination.exists(), "A target tracked frontend file conflicts with private configuration")
                # 调用 shutil.copyfile 完成 prepare 此阶段的边界操作
                shutil.copyfile(original, destination)
                # 调用 os.chown 完成 prepare 此阶段的边界操作
                os.chown(destination, identity.pw_uid, identity.pw_gid)
                # 调用 os.chmod 完成 prepare 此阶段的边界操作
                os.chmod(destination, 0o600)
            # 按此处筛选与映射规则准备 build_env，限定后续处理的数据范围
            build_env = {key: value for key, value in os.environ.items() if not key.startswith("VITE_")}
            # 通过 build_env.update 维护 prepare 的阶段集合，使后续成员处理基于最新状态
            build_env.update(
                {
                    key: value
                    for key, value in read_environment(Path(self.config["environment_file"])).items()
                    if key.startswith("VITE_")
                }
            )
            # 调用 command 完成 prepare 此阶段的边界操作
            command(
                ["npm", "ci", "--cache", str(runtime / "npm-cache")],
                cwd=app / "frontend",
                user=self.user,
                env=build_env,
                timeout=1800,
                log=self.log,
                label="install locked frontend dependencies",
            )
            # 调用 command 完成 prepare 此阶段的边界操作
            command(
                ["npm", "run", "build"],
                cwd=app / "frontend",
                user=self.user,
                env=build_env,
                timeout=900,
                log=self.log,
                label="build frontend",
            )
            # 在 prepare 继续前校验此处约束，失败即停止当前操作
            require((app / "frontend/dist/index.html").is_file(), "Frontend build produced no index.html")
            # 逐轮处理 app、Path、self.config，使 prepare 按声明的范围推进
            for root in (app / "frontend/dist", Path(self.config["frontend_dist"])):
                # 在 prepare 继续前校验此处约束，失败即停止当前操作
                require(
                    not any(item.is_symlink() for item in root.rglob("*")),
                    "Nested frontend links need explicit review before publication",
                )
        # 依据 plan 区分处理路径，保证 prepare 只执行适用分支
        if plan["rebuild_frontend"]:
            # 调用 validate_frontend_materials 完成 prepare 此阶段的边界操作
            validate_frontend_materials(app / "frontend/dist")
        # 调用 publication_boundaries 完成 prepare 此阶段的边界操作
        publication_boundaries(self.config, self.repo, config_path=self.config_path)
        # Invoke the fixed target's official password validator before stopping or deleting anything.
        admin_code = """import sys
try:
 from app.core.config import settings as s
 from app.domains.platform.services.bootstrap_service import _validate_password
 assert s.INIT_ADMIN_USERNAME and s.INIT_ADMIN_USERNAME == s.INIT_ADMIN_USERNAME.strip() and len(s.INIT_ADMIN_USERNAME) <= 50
 assert s.INIT_ADMIN_PASSWORD
 _validate_password('INIT_ADMIN_PASSWORD', s.INIT_ADMIN_PASSWORD)
except Exception:
 print('Initial administrator settings are missing/invalid; edit INIT_ADMIN_USERNAME/INIT_ADMIN_PASSWORD in the configured environment file. Values are hidden.',file=sys.stderr)
 sys.exit(1)
"""
        # 依据 plan.get 区分处理路径，保证 prepare 只执行适用分支
        if plan.get("initialize_database", plan["mode"] == "install"):
            # 调用 self.app_command 完成 prepare 此阶段的边界操作
            self.app_command(
                ["-c", admin_code],
                directory=app,
                python=venv / "bin/python",
                label="current initial administrator validation",
            )
        # Check the exact effective database endpoint with the application's own driver and account.
        code = (
            "import json,pymysql; from app.core.config import settings as s; s.validate_production_config(); "
            "from app.domains.credentials.config import load_key_provider_from_env; load_key_provider_from_env(); "
            "c=pymysql.connect(host=s.MYSQL_HOST,port=s.MYSQL_PORT,user=s.MYSQL_USER,password=s.MYSQL_PASSWORD); "
            "q=c.cursor(); q.execute('SELECT @@server_uuid'); print(json.dumps({'server_uuid':q.fetchone()[0],'database':s.MYSQL_DB,'application_version':s.APP_VERSION})); c.close()"
        )
        # 经 self.app_command 取得 output，供 prepare 后续步骤使用
        output = self.app_command(
            ["-c", code], directory=app, python=venv / "bin/python", label="private configuration and database identity"
        )
        # 在 prepare 继续前校验此处约束，失败即停止当前操作
        require(
            json.loads(output.decode().splitlines()[-1])
            == {**plan["database_identity"], "application_version": plan["target_version"]},
            "Application database/version differs from the target; remove a stale APP_VERSION override or correct the endpoint",
        )
        # Reference schemas use random absent names; the application schema is only read here.
        expected = self.db.reference(
            git_file(self.repo, self.revision, SQL + "/full/initial_schema.sql").decode()
            + "\n"
            + git_file(self.repo, self.revision, SQL + "/seed/seed_data_full.sql").decode()
        )
        # 保存 self.run['target_structure'] 的阶段状态，供 prepare 后续判断与输出复用
        self.run["target_structure"] = expected
        # 保存 self.run['new_venv'] 的阶段状态，供 prepare 后续判断与输出复用
        self.run["new_venv"] = str(venv) if plan["rebuild_venv"] else None
        # 保存 self.run['new_frontend'] 的阶段状态，供 prepare 后续判断与输出复用
        self.run["new_frontend"] = str(app / "frontend/dist") if plan["rebuild_frontend"] else None
        # 调用 self.checkpoint 完成 prepare 此阶段的边界操作
        self.checkpoint("prepared")

    def stop(self) -> None:
        """Stop precisely the reviewed source and target units; never touch infrastructure services."""
        # 经 self.run.get(…).get 取得 names，供 stop 后续步骤使用
        names = self.run.get("plan", {}).get("services", dict.fromkeys(self.units))
        # 逐轮处理 names，使 stop 按声明的范围推进
        for name in names:
            # 经 unit_info 取得 info，供 stop 后续步骤使用
            info = unit_info(name)
            # 依据 info.get 区分处理路径，保证 stop 只执行适用分支
            if info.get("LoadState") == "not-found":
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 在 stop 继续前校验此处约束，失败即停止当前操作
            require(
                Path(info.get("WorkingDirectory", "/")).resolve() == self.app.resolve(),
                "Service ownership changed before stop: " + name,
            )
            # 调用 systemctl 完成 stop 此阶段的边界操作
            systemctl("stop", name)
            # 经 unit_info 取得 info，供 stop 后续步骤使用
            info = unit_info(name)
            # 在 stop 继续前校验此处约束，失败即停止当前操作
            require(
                info.get("ActiveState") in {"inactive", "failed"} and info.get("MainPID", "0") == "0",
                "Service did not stop: " + name,
            )
        # 调用 self.no_unmanaged_writers 完成 stop 此阶段的边界操作
        self.no_unmanaged_writers(stopped=True)

    def artifact_destination(self, key: str) -> Path:
        """Retain existing roots and links; only fresh installation creates missing directories."""
        # 保存 record 的阶段状态，供 artifact_destination 后续判断与输出复用
        record = self.run["artifacts"][key]
        # 在 artifact_destination 继续前校验此处约束，失败即停止当前操作
        require(record.get("kind") == "in-place-v2", "Legacy artifact journal requires layout repair")
        # 保存 layout 的阶段状态，供 artifact_destination 后续判断与输出复用
        layout = record["layout"]
        # 调用 verify_layout 完成 artifact_destination 此阶段的边界操作
        verify_layout(layout)
        # 经 Path 取得 path，供 artifact_destination 后续步骤使用
        path = Path(layout["path"])
        # 依据 layout 区分处理路径，保证 artifact_destination 只执行适用分支
        if not layout["existed"]:
            # 依据 path.exists 区分处理路径，保证 artifact_destination 只执行适用分支
            if path.exists():
                # 在 artifact_destination 继续前校验此处约束，失败即停止当前操作
                require(record.get("created_layout"), "Unrecorded artifact appeared during installation")
                # 调用 verify_layout 完成 artifact_destination 此阶段的边界操作
                verify_layout(record["created_layout"])
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 按此处筛选与映射规则准备 missing，限定后续处理的数据范围
                missing = [item for item in (path, *path.parents) if not item.exists()]
                # 调用 path.mkdir 完成 artifact_destination 此阶段的边界操作
                path.mkdir(parents=True, mode=0o755)
                # 经 pwd.getpwnam 取得 identity，供 artifact_destination 后续步骤使用
                identity = pwd.getpwnam(self.user)
                # 逐轮处理 missing，使 artifact_destination 按声明的范围推进
                for item in missing:
                    # 调用 os.chown 完成 artifact_destination 此阶段的边界操作
                    os.chown(item, identity.pw_uid, identity.pw_gid)
                    # 调用 os.chmod 完成 artifact_destination 此阶段的边界操作
                    os.chmod(item, 0o755)
                # 经 path_layout 取得 record['created_layout']，供 artifact_destination 后续步骤使用
                record["created_layout"] = path_layout(path)
        # 保存 record['mutation_started'] 的阶段状态，供 artifact_destination 后续判断与输出复用
        record["mutation_started"] = True
        # 调用 self.checkpoint 完成 artifact_destination 此阶段的边界操作
        self.checkpoint("activating")
        # 将 path 交还调用方，作为 artifact_destination 的处理结果
        return path

    def offline_install_args(self) -> list[str]:
        """Use exactly the reviewed, per-run binary closure at both installation stages."""
        wheels = Path(self.run["wheelhouse"])
        lock = wheels / "requirements.txt"
        require(
            lock.is_file() and not lock.is_symlink() and file_digest(lock) == self.run["wheel_lock_sha256"],
            "Prepared runtime lock has changed",
        )
        return [
            "-I",
            "-m",
            "pip",
            "--require-virtualenv",
            "install",
            "--no-index",
            "--only-binary=:all:",
            "--find-links",
            str(wheels),
            "--require-hashes",
            "--no-cache-dir",
            "-r",
            str(lock),
        ]

    def publish_artifact(self, key: str, candidate: str | None) -> None:
        """Install into the original venv and publish files inside the original frontend directory."""
        # 根据 candidate 识别可提前完成的路径，避免继续执行后续步骤
        if not candidate:
            # 在 publish_artifact 此路径结束处理，避免落入后续不适用的操作
            return
        # 调用 publication_boundaries 完成 publish_artifact 此阶段的边界操作
        publication_boundaries(self.config, self.repo, config_path=self.config_path)
        # 经 self.artifact_destination 取得 path，供 publish_artifact 后续步骤使用
        path = self.artifact_destination(key)
        # 保存 record 的阶段状态，供 publish_artifact 后续判断与输出复用
        record = self.run["artifacts"][key]
        # 依据 key 区分处理路径，保证 publish_artifact 只执行适用分支
        if key == "venv":
            # 依据 BinOp.exists、path 区分处理路径，保证 publish_artifact 只执行适用分支
            if not (path / "bin/python").exists():
                # 调用 command 完成 publish_artifact 此阶段的边界操作
                command(
                    [self.run["plan"]["bootstrap_python"], "-m", "venv", str(path.resolve())],
                    user=self.user,
                    log=self.log,
                    label="create venv at configured path",
                )
            # 通过 print 交付 publish_artifact 的输出，使调用方或后续步骤取得结果
            print(
                ui("在原虚拟环境安装已核验依赖。", "Installing verified dependencies into the original venv."),
                flush=True,
            )
            self.app_command(self.offline_install_args(), timeout=1800, label="update original Python environment")
            if self.run["plan"]["mode"] == "upgrade":
                # An in-place pip install leaves removed requirements behind. Never touch a system interpreter.
                self.app_command(
                    ["-I", "-m", "pip", "--require-virtualenv", "uninstall", "--yes", "Pillow"],
                    label="remove retired image dependency from managed venv",
                )
            self.app_command(
                ["-I", "tools/prepare_runtime_wheels.py", "--verify"], label="verify installed image codecs"
            )
            self.app_command(["-m", "pip", "check"], label="updated Python dependency consistency")
            # 调用 self.app_command 完成 publish_artifact 此阶段的边界操作
            self.app_command(["-m", "app.dependencies", "--strict"], label="updated dependency contract")
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 调用 publish_frontend 完成 publish_artifact 此阶段的边界操作
            publish_frontend(Path(candidate), path)
        # 调用 verify_layout 完成 publish_artifact 此阶段的边界操作
        verify_layout(record.get("created_layout", record["layout"]))
        # 保存 record['activated'] 的阶段状态，供 publish_artifact 后续判断与输出复用
        record["activated"] = True
        # 调用 self.checkpoint 完成 publish_artifact 此阶段的边界操作
        self.checkpoint("activating")

    def verify_frontend(self, *, reader: str | None = None, url: str | None = None) -> None:
        """Verify actual static-file readers and, when configured, the existing local HTTP endpoint."""
        # 经 BoolOp.get 取得 saved_probe，供 verify_frontend 后续步骤使用
        saved_probe = (self.state() or {}).get("frontend_probe", {})
        # 保存 reader 的阶段状态，供 verify_frontend 后续判断与输出复用
        reader = reader or self.config.get("frontend_user") or saved_probe.get("user")
        # 为 verify_frontend 固定 readers 的成员与顺序，后续处理以此集合为边界
        readers = {reader or self.user}
        # 依据 reader 区分处理路径，保证 verify_frontend 只执行适用分支
        if reader is None:
            # Read-only discovery; no Nginx/Apache configuration or service is changed.
            for entry in Path("/proc").iterdir():
                # 依据 entry.name.isdigit 区分处理路径，保证 verify_frontend 只执行适用分支
                if not entry.name.isdigit():
                    # 跳过本轮剩余步骤，继续处理下一个循环成员
                    continue
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 依据 BinOp.read_text(…).strip、BinOp.read_text、entry 区分处理路径，保证 verify_frontend 只执行适用分支
                    if (entry / "comm").read_text().strip() in {"nginx", "apache2", "caddy"}:
                        # 保存 uid 的阶段状态，供 verify_frontend 后续判断与输出复用
                        uid = entry.stat().st_uid
                        # 依据 uid 区分处理路径，保证 verify_frontend 只执行适用分支
                        if uid:
                            # 通过 readers.add 维护 verify_frontend 的阶段集合，使后续成员处理基于最新状态
                            readers.add(pwd.getpwuid(uid).pw_name)
                # 捕获此处列出的异常，按该分支的规则处理失败
                except (FileNotFoundError, ProcessLookupError):
                    # 跳过本轮剩余步骤，继续处理下一个循环成员
                    continue
        # 经 Path 取得 root，供 verify_frontend 后续步骤使用
        root = Path(self.config["frontend_dist"])
        # 在 verify_frontend 继续前校验此处约束，失败即停止当前操作
        require((root / "index.html").is_file(), "Frontend index is missing")
        # 按此处筛选与映射规则准备 files，限定后续处理的数据范围
        files = [str(item.relative_to(root)) for item in root.rglob("*") if item.is_file()]
        # Enumerate as controller, then open every expected asset as the actual reader.
        # A reader-side glob can silently skip an inaccessible assets directory.
        code = (
            "import json,pathlib,sys; p=pathlib.Path(sys.argv[1]); "
            "files=json.load(sys.stdin); assert 'index.html' in files; "
            "[((p/f).open('rb').read(1)) for f in files]"
        )
        # 逐轮处理 sorted、readers，使 verify_frontend 按声明的范围推进
        for user in sorted(readers):
            # 调用 command 完成 verify_frontend 此阶段的边界操作
            command(
                [self.config["python"], "-c", code, self.config["frontend_dist"]],
                user=user,
                data=encode(files),
                log=self.log,
                label="frontend file access for " + user,
            )
        # 保存 address 的阶段状态，供 verify_frontend 后续判断与输出复用
        address = url or self.config.get("frontend_health_url") or saved_probe.get("url")
        # 依据 address 区分处理路径，保证 verify_frontend 只执行适用分支
        if address:
            # 经 urlparse 取得 parsed，供 verify_frontend 后续步骤使用
            parsed = urlparse(address)
            # 在 verify_frontend 继续前校验此处约束，失败即停止当前操作
            require(
                parsed.scheme in {"http", "https"} and parsed.hostname and not parsed.username and not parsed.password,
                "Frontend health URL must be HTTP(S), without credentials",
            )
            # 保存 port 的阶段状态，供 verify_frontend 后续判断与输出复用
            port = parsed.port or (443 if parsed.scheme == "https" else 80)
            # 在 verify_frontend 继续前校验此处约束，失败即停止当前操作
            require(shutil.which("curl"), "Install curl for the configured frontend HTTP probe")
            # 经 command(…).decode(…).strip 取得 status，供 verify_frontend 后续步骤使用
            status = (
                command(
                    [
                        "curl",
                        "--noproxy",
                        "*",
                        "--silent",
                        "--show-error",
                        "--max-time",
                        "15",
                        "--resolve",
                        f"{parsed.hostname}:{port}:127.0.0.1",
                        "--output",
                        "/dev/null",
                        "--write-out",
                        "%{http_code}",
                        address,
                    ],
                    log=self.log,
                    label="existing local frontend HTTP endpoint",
                    env=self.application_env(),
                )
                .decode()
                .strip()
            )
            # 在 verify_frontend 继续前校验此处约束，失败即停止当前操作
            require(status == "200", "Frontend HTTP probe returned " + status)

    def validate_checkout(self) -> None:
        """Reject concurrent branch or checkout changes before publishing the selected full target."""
        # 保存 plan 的阶段状态，供 validate_checkout 后续判断与输出复用
        plan = self.run["plan"]
        # 在 validate_checkout 继续前校验此处约束，失败即停止当前操作
        require(
            git(self.repo, "rev-parse", "--abbrev-ref", "HEAD").decode().strip() == plan["checkout_branch"],
            "Checkout branch changed during deployment",
        )
        # 在 validate_checkout 继续前校验此处约束，失败即停止当前操作
        require(
            git(self.repo, "rev-parse", "HEAD").decode().strip() in {plan["head_before"], self.revision},
            "Checkout commit changed during deployment",
        )

    def service_unit(self, name: str) -> str:
        """Render only; installations must still prove the destination unit is absent."""
        # Refuse ambiguous unit quoting rather than generating a different executable command.
        paths = [str(self.app), self.config["venv"], self.config["environment_file"]]
        # 在 service_unit 继续前校验此处约束，失败即停止当前操作
        require(
            all(re.fullmatch(r"/[A-Za-z0-9_./-]+", value) for value in paths),
            "Generated units require paths without whitespace or systemd specifiers",
        )
        # 经 service_role 取得 role，供 service_unit 后续步骤使用
        role = service_role(self.config, name)
        # 保存 api 的阶段状态，供 service_unit 后续判断与输出复用
        api = role in HTTP_ROLES
        # 保存 entry 的阶段状态，供 service_unit 后续判断与输出复用
        entry = SERVICE_ENTRIES[role]
        # 经 self.config.get(…).get 取得 budget，供 service_unit 后续步骤使用
        budget = self.config.get("service_budgets", {}).get(name, {})
        # 经 budget.get 取得 workers，供 service_unit 后续步骤使用
        workers = budget.get("workers", self.config.get("api_workers", 2))
        # 保存 address 的阶段状态，供 service_unit 后续判断与输出复用
        address = urlparse(service_health_urls(self.config)[name]) if api else None
        # 在 service_unit 继续前校验此处约束，失败即停止当前操作
        require(
            address is None or address.hostname != "::1", "Generated units bind IPv4 loopback; use 127.0.0.1 readiness"
        )
        # 保存 port 的阶段状态，供 service_unit 后续判断与输出复用
        port = (address.port or 8000) if address else None
        # 保存 args 的阶段状态，供 service_unit 后续判断与输出复用
        args = (
            f"-m uvicorn {entry} --host 127.0.0.1 --port {port} --workers {workers} --timeout-graceful-shutdown 60"
            if api
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else f"-m {entry}"
        )
        # 经 budget.get 取得 memory，供 service_unit 后续步骤使用
        memory = budget.get(
            "memory_max_mb",
            self.config.get("api_memory_max_mb", 1024) if api else self.config.get("poller_memory_max_mb", 384),
        )
        # 将 role、self.user、self.app、args、memory 交还调用方，作为 service_unit 的处理结果
        return f"""# Managed by the initial Bustoken deployment; current full installs regenerate only these reviewed application units.
[Unit]
Description=Bustoken {role}
After=network-online.target
Wants=network-online.target
[Service]
Type=exec
User={self.user}
WorkingDirectory={self.app}
EnvironmentFile={self.config["environment_file"]}
Environment=PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
UnsetEnvironment=BUSTOKEN_PROCESS_ROLE
ExecStart={self.config["venv"]}/bin/python {args}
Restart=on-failure
RestartSec=5
KillMode=control-group
TimeoutStopSec=75
MemoryHigh={max(1, memory * 3 // 4)}M
MemoryMax={memory}M
MemorySwapMax=0
OOMPolicy=kill
StandardOutput=journal
StandardError=journal
NoNewPrivileges=true
PrivateTmp=true
UMask=0077
[Install]
WantedBy=multi-user.target
"""

    def failed(self, error: BaseException) -> None:
        """A failed full install retains its diagnostic journal; no restore or automatic replay is available."""
        # 核对 self.run_dir 满足 failed 的预期契约
        assert self.run_dir is not None
        # 经 self.run.get 取得 phase，供 failed 后续步骤使用
        phase = self.run.get("phase", "unknown")
        # 保存 stop_error 的阶段状态，供 failed 后续判断与输出复用
        stop_error = None
        # 依据 self.run.get 区分处理路径，保证 failed 只执行适用分支
        if self.run.get("services_touched"):
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 完成 self.stop 的资源收尾，避免 failed 结束后继续占用该资源
                self.stop()
                # 逐轮处理 self.run，使 failed 按声明的范围推进
                for name in self.run["plan"]["services"]:
                    # 依据 unit_info(…).get、unit_info、name 区分处理路径，保证 failed 只执行适用分支
                    if unit_info(name).get("LoadState") == "loaded":
                        # 调用 systemctl 完成 failed 此阶段的边界操作
                        systemctl("disable", name)
            # 捕获此处列出的异常，按该分支的规则处理失败
            except DeploymentError as failure:
                # 经 str 取得 stop_error，供 failed 后续步骤使用
                stop_error = str(failure)
        # 调用 self.checkpoint 完成 failed 此阶段的边界操作
        self.checkpoint("failed", failed_at=phase, error=str(error), stop_error=stop_error)
        # 通过 print 交付 failed 的输出，使调用方或后续步骤取得结果
        print(
            ui(
                f"部署在 {phase} 阶段停止；无备份或自动恢复。阶段记录：",
                f"Deployment stopped at {phase}; no backup or automatic recovery. Journal: ",
            )
            + str(self.run_dir / "run.json"),
            file=sys.stderr,
        )


def configuration_draft(repo: Path) -> tuple[dict[str, Any], list[dict[str, Any]], str]:
    """Discover selectors without confusing the checkout candidate with the running release."""
    # 经 discover 取得 found，供 configuration_draft 后续步骤使用
    found = discover(repo)
    # 按此处筛选与映射规则准备 api，限定后续处理的数据范围
    api = [item["name"] for item in found if item["role"] in HTTP_ROLES]
    # 按此处筛选与映射规则准备 pollers，限定后续处理的数据范围
    pollers = [item["name"] for item in found if item["role"] in {"poller", "audit-consumer"}]
    # 经 next 取得 identity，供 configuration_draft 后续步骤使用
    identity = next((item["user"] for item in found), "bustoken")
    # 经 str 取得 venv，供 configuration_draft 后续步骤使用
    venv = str(repo / APP / "venv")
    # 保存 env_file 的阶段状态，供 configuration_draft 后续判断与输出复用
    env_file = "/etc/bustoken/bustoken.env"
    # Derive a custom API port from its effective command; the wizard still reviews the loopback URL.
    port = "8000"
    # 依据 api 区分处理路径，保证 configuration_draft 只执行适用分支
    if api:
        # 经 unit_info 取得 info，供 configuration_draft 后续步骤使用
        info = unit_info(api[0])
        # 经 re.search 取得 match，供 configuration_draft 后续步骤使用
        match = re.search(r"argv\[\]=([^ ]+)/bin/(?:python[^ ]*|uvicorn|gunicorn)", info.get("ExecStart", ""))
        # 依据 match 区分处理路径，保证 configuration_draft 只执行适用分支
        if match:
            # 经 match.group 取得 venv，供 configuration_draft 后续步骤使用
            venv = match.group(1)
        # 按查询约定提取 paths，让后续逻辑区分空结果和实际记录
        paths = re.findall(r"(\S+)\s+\(ignore_errors=(?:yes|no)\)", info.get("EnvironmentFiles", ""))
        # 依据 len、paths 区分处理路径，保证 configuration_draft 只执行适用分支
        if len(paths) == 1:
            # 保存 env_file 的阶段状态，供 configuration_draft 后续判断与输出复用
            env_file = paths[0]
        # 经 re.search 取得 match，供 configuration_draft 后续步骤使用
        match = re.search(r"--port(?:=|\s+)([0-9]+)(?:\s|;|$)", info.get("ExecStart", ""))
        # 依据 match 区分处理路径，保证 configuration_draft 只执行适用分支
        if match:
            # 经 match.group 取得 port，供 configuration_draft 后续步骤使用
            port = match.group(1)
    # 经 git(…).decode(…).strip 取得 current，供 configuration_draft 后续步骤使用
    current = git(repo, "rev-parse", "HEAD").decode().strip()
    # 为 configuration_draft 固定 config 的成员与顺序，后续处理以此集合为边界
    config: dict[str, Any] = {
        "format_version": FORMAT,
        "project_dir": str(repo),
        "state_dir": "/var/lib/bustoken/deploy",
        "manager": "systemd",
        "runtime_user": identity,
        "python": shutil.which("python3.12") or "/usr/bin/python3.12",
        "venv": venv,
        "environment_file": env_file,
        "frontend_dist": str(repo / APP / "frontend/dist"),
        "mysql_defaults_file": "/etc/bustoken/deploy-mysql.cnf",
        "database": "tokenplatform",
        "api_services": api or ["bustoken-api.service"],
        "poller_services": pollers or ["bustoken-poller@1.service", "bustoken-poller@2.service"],
        "create_services": not bool(found),
        "health_url": f"http://127.0.0.1:{port}/health/ready",
        "health_timeout": 120,
        "single_host_writers": False,
        "api_workers": 2,
        "api_memory_max_mb": 1024,
        "poller_memory_max_mb": 384,
    }
    # 依据 any、item、found 区分处理路径，保证 configuration_draft 只执行适用分支
    if any(item["role"] in {"management", "gateway", "audit", "audit-consumer"} for item in found):
        # 按此处筛选与映射规则准备 config['service_roles']，限定后续处理的数据范围
        config["service_roles"] = {item["name"]: item["role"] for item in found}
        # 为 configuration_draft 固定 config['service_health_urls'] 的成员与顺序，后续处理以此集合为边界
        config["service_health_urls"] = {}
        # 为 configuration_draft 固定 config['service_budgets'] 的成员与顺序，后续处理以此集合为边界
        config["service_budgets"] = {}
        # 逐轮处理 api，使 configuration_draft 按声明的范围推进
        for name in api:
            # 经 unit_info 取得 info，供 configuration_draft 后续步骤使用
            info = unit_info(name)
            # 经 re.search 取得 match，供 configuration_draft 后续步骤使用
            match = re.search(r"--port(?:=|\s+)([0-9]+)(?:\s|;|$)", info.get("ExecStart", ""))
            # 在 configuration_draft 继续前校验此处约束，失败即停止当前操作
            require(match, "Cannot discover HTTP port for " + name)
            # 核对 match 满足 configuration_draft 的预期契约
            assert match is not None
            # 保存 config['service_health_urls'][name] 的阶段状态，供 configuration_draft 后续判断与输出复用
            config["service_health_urls"][name] = f"http://127.0.0.1:{match.group(1)}/health/ready"
        # 经 next 取得 config['health_url']，供 configuration_draft 后续步骤使用
        config["health_url"] = next(
            (config["service_health_urls"][name] for name in api if config["service_roles"][name] == "management"),
            config["health_url"],
        )
    # 将 config、found、current 交还调用方，作为 configuration_draft 的处理结果
    return config, found, current


def prompt(message: str, default: str = "") -> str:
    """Read only an attached terminal; EOF cancels rather than accepting an unseen default."""
    # 在 prompt 继续前校验此处约束，失败即停止当前操作
    require(sys.stdin.isatty(), "Interactive initialization requires a terminal; use --draft for automation")
    # 通过 print 交付 prompt 的输出，使调用方或后续步骤取得结果
    print(message, end="", file=sys.stderr, flush=True)
    # 经 sys.stdin.readline 取得 answer，供 prompt 后续步骤使用
    answer = sys.stdin.readline()
    # 在 prompt 继续前校验此处约束，失败即停止当前操作
    require(bool(answer), "Initialization cancelled; existing configuration is unchanged")
    # 将 default、answer.strip 交还调用方，作为 prompt 的处理结果
    return answer.strip() or default


def password_prompt() -> str:
    """Disable terminal echo explicitly and restore it on cancellation or interrupted input."""
    # 在 password_prompt 继续前校验此处约束，失败即停止当前操作
    require(sys.stdin.isatty(), "A terminal is required to enter database credentials privately")
    # 经 sys.stdin.fileno 取得 descriptor，供 password_prompt 后续步骤使用
    descriptor = sys.stdin.fileno()
    # 经 termios.tcgetattr 取得 previous，供 password_prompt 后续步骤使用
    previous = termios.tcgetattr(descriptor)
    # 经 list 取得 hidden，供 password_prompt 后续步骤使用
    hidden = list(previous)
    # 推进 hidden[3] 的累计状态，让后续判定包含本轮处理结果
    hidden[3] &= ~termios.ECHO
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 调用 termios.tcsetattr 完成 password_prompt 此阶段的边界操作
        termios.tcsetattr(descriptor, termios.TCSAFLUSH, hidden)
        # 通过 print 交付 password_prompt 的输出，使调用方或后续步骤取得结果
        print(ui("数据库密码（不显示）: ", "Database password (hidden): "), end="", file=sys.stderr, flush=True)
        # 经 sys.stdin.readline 取得 answer，供 password_prompt 后续步骤使用
        answer = sys.stdin.readline()
        # 在 password_prompt 继续前校验此处约束，失败即停止当前操作
        require(bool(answer), "Initialization cancelled while reading database credentials")
        # 将 answer.rstrip 交还调用方，作为 password_prompt 的处理结果
        return answer.rstrip("\r\n")
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # A signal must not leave the user's login terminal with echo disabled.
        termios.tcsetattr(descriptor, termios.TCSADRAIN, previous)
        # 通过 print 交付 password_prompt 的输出，使调用方或后续步骤取得结果
        print(file=sys.stderr)


def mysql_client_text(values: dict[str, str]) -> str:
    """Quote MySQL option values without shell expansion, option injection or password disclosure."""
    # mysqldump 8.0 does not accept connect-timeout in the shared [client] group.
    lines = ["[client]", "default-character-set=utf8mb4"]
    # 逐轮处理 values.items，使 mysql_client_text 按声明的范围推进
    for key, value in values.items():
        # Only selectors collected by this controller can become client options.
        require(key in {"host", "port", "user", "password", "protocol", "socket"}, "Unsupported MySQL option")
        # 在 mysql_client_text 继续前校验此处约束，失败即停止当前操作
        require(not any(ord(char) < 32 or ord(char) == 127 for char in value), "Invalid MySQL option value")
        # 经 value.replace(…).replace 取得 escaped，供 mysql_client_text 后续步骤使用
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        # 通过 lines.append 维护 mysql_client_text 的阶段集合，使后续成员处理基于最新状态
        lines.append(f'{key}="{escaped}"')
    # 将 Constant.join、lines 交还调用方，作为 mysql_client_text 的处理结果
    return "\n".join([*lines, "[mysql]", "connect-timeout=10"]) + "\n"


def private_text(path: Path, value: str) -> None:
    """Create a new private file exclusively; never truncate an existing selector or symlink."""
    # 经 os.open 取得 descriptor，供 private_text 后续步骤使用
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    # 把资源使用限定在 os.fdopen(descriptor, 'w') 内，退出时交还上下文管理器收尾
    with os.fdopen(descriptor, "w") as output:
        # 通过 output.write 交付 private_text 的输出，使调用方或后续步骤取得结果
        output.write(value)
        # 调用 output.flush 执行其约定操作
        output.flush()
        # 调用 os.fsync 完成 private_text 此阶段的边界操作
        os.fsync(output.fileno())


def grant_privileges(grants: str, database: str, *, literal_patterns: bool) -> set[str]:
    """Resolve schema/global grants conservatively, excluding table/column grants and partial revokes."""
    # 在 grant_privileges 继续前校验此处约束，失败即停止当前操作
    require(
        not any(line.startswith("REVOKE ") for line in grants.splitlines()), "Partial MySQL revokes need DBA review"
    )
    # 经 set 取得 available，供 grant_privileges 后续步骤使用
    available: set[str] = set()
    # 逐轮处理 grants.splitlines，使 grant_privileges 按声明的范围推进
    for line in grants.splitlines():
        # 经 re.match 取得 match，供 grant_privileges 后续步骤使用
        match = re.match(r"GRANT ([A-Z ,_]+) ON (\*|`(?:``|[^`])+`)\.\* TO ", line)
        # 依据 match 区分处理路径，保证 grant_privileges 只执行适用分支
        if not match:
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 经 match.groups 取得 (privileges, scope)，供 grant_privileges 后续步骤使用
        privileges, scope = match.groups()
        # 依据 scope 区分处理路径，保证 grant_privileges 只执行适用分支
        if scope != "*":
            # MySQL treats escaped '_'/'%' literally; partial_revokes changes wildcard semantics.
            scope = scope[1:-1].replace("``", "`")
            # 为 grant_privileges 固定 (pattern, index) 的成员与顺序，后续处理以此集合为边界
            pattern, index = "", 0
            # 逐轮处理 index、len、scope，使 grant_privileges 按声明的范围推进
            while index < len(scope):
                # 保存 char 的阶段状态，供 grant_privileges 后续判断与输出复用
                char = scope[index]
                # 依据 literal_patterns、char、index、len、scope 区分处理路径，保证 grant_privileges 只执行适用分支
                if not literal_patterns and char == "\\" and index + 1 < len(scope):
                    # 推进 index 的累计状态，让后续判定包含本轮处理结果
                    index += 1
                    # 推进 pattern 的累计状态，让后续判定包含本轮处理结果
                    pattern += re.escape(scope[index])
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # 推进 pattern 的累计状态，让后续判定包含本轮处理结果
                    pattern += (
                        (".*" if char == "%" else "." if char == "_" else re.escape(char))
                        if not literal_patterns
                        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                        else re.escape(char)
                    )
                # 推进 index 的累计状态，让后续判定包含本轮处理结果
                index += 1
            # 依据 re.fullmatch、pattern、database 区分处理路径，保证 grant_privileges 只执行适用分支
            if not re.fullmatch(pattern, database):
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
        # 通过 available.update 维护 grant_privileges 的阶段集合，使后续成员处理基于最新状态
        available.update(privileges.split(", "))
    # 将 available 交还调用方，作为 grant_privileges 的处理结果
    return available


def check_database_permissions(database: Database) -> None:
    """Check effective full-schema/seed privileges without creating or probing backups."""
    # Active default roles must participate; accepting merely assigned, inactive roles is unsafe.
    roles = database.sql("SELECT CURRENT_ROLE()")
    # 保存 role_name 的阶段状态，供 check_database_permissions 后续判断与输出复用
    role_name = r"`(?:``|[^`])+`@`(?:``|[^`])+`"
    # 在 check_database_permissions 继续前校验此处约束，失败即停止当前操作
    require(
        roles == "NONE" or re.fullmatch(role_name + r"(?:," + role_name + r")*", roles), "Unsupported MySQL role list"
    )
    # 经 database.sql 取得 grants，供 check_database_permissions 后续步骤使用
    grants = database.sql("SHOW GRANTS FOR CURRENT_USER" + (" USING " + roles if roles != "NONE" else ""))
    # 保存 literal 的阶段状态，供 check_database_permissions 后续判断与输出复用
    literal = database.sql("SELECT @@partial_revokes") == "1"
    # 为 check_database_permissions 固定 required 的成员与顺序，后续处理以此集合为边界
    required = {
        "SELECT",
        "INSERT",
        "UPDATE",
        "DELETE",
        "CREATE",
        "DROP",
        "ALTER",
        "INDEX",
        "REFERENCES",
        "CREATE ROUTINE",
        "ALTER ROUTINE",
        "EXECUTE",
        "SHOW VIEW",
        "TRIGGER",
        "EVENT",
    }
    # Reference schemas are necessary for exact schema verification on this server's MySQL version.
    reference = "bustoken_deploy_check_" + uuid.uuid4().hex[:16]
    # 逐轮处理 database.name、required、reference，使 check_database_permissions 按声明的范围推进
    for name, needed in ((database.name, required), (reference, required - {"SHOW VIEW", "TRIGGER", "EVENT"})):
        # 经 grant_privileges 取得 available，供 check_database_permissions 后续步骤使用
        available = grant_privileges(grants, name, literal_patterns=literal)
        # 保存 missing 的阶段状态，供 check_database_permissions 后续判断与输出复用
        missing = needed - available if "ALL PRIVILEGES" not in available else set()
        # 在 check_database_permissions 继续前校验此处约束，失败即停止当前操作
        require(
            not missing,
            "Missing deployment privileges for "
            + ("application database" if name == database.name else "reference schemas")
            + ": "
            + ", ".join(sorted(missing)),
        )


def initialization_database(
    config: dict[str, Any],
    environment: dict[str, str],
    temporary: Path,
    target_sql: str,
) -> tuple[Database, dict[str, Any], str]:
    """Try project credentials first, requesting a separate deployment account only on failure."""
    # 在 initialization_database 继续前校验此处约束，失败即停止当前操作
    require(
        environment.get("MYSQL_USER") and "MYSQL_PASSWORD" in environment,
        "Set MYSQL_USER and MYSQL_PASSWORD in the existing application environment",
    )
    # 经 environment.get 取得 port，供 initialization_database 后续步骤使用
    port = environment.get("MYSQL_PORT", "3306")
    # 在 initialization_database 继续前校验此处约束，失败即停止当前操作
    require(port.isdecimal() and 1 <= int(port) <= 65535, "Invalid project MYSQL_PORT")
    # 为 initialization_database 固定 values 的成员与顺序，后续处理以此集合为边界
    values = {
        "host": environment.get("MYSQL_HOST", "localhost"),
        "port": port,
        "protocol": "TCP",
        "user": environment["MYSQL_USER"],
        "password": environment["MYSQL_PASSWORD"],
    }
    # A failed application login is configuration trouble, not permission to deploy to a guessed database.
    application_file = temporary / "application.cnf"
    # 调用 private_text 完成 initialization_database 此阶段的边界操作
    private_text(application_file, mysql_client_text(values))
    # 经 Database 取得 application，供 initialization_database 后续步骤使用
    application = Database({**config, "mysql_defaults_file": str(application_file)})
    # 经 application.identity 取得 identity，供 initialization_database 后续步骤使用
    identity = application.identity()
    # 经 Path 取得 existing，供 initialization_database 后续步骤使用
    existing = Path(config["mysql_defaults_file"])
    # 保存 (selected, source) 的阶段状态，供 initialization_database 后续判断与输出复用
    selected, source = (
        (existing, "existing private client file") if existing.exists() else (application_file, "project environment")
    )
    # 逐轮处理 此处限定的输入，使 initialization_database 按声明的范围推进
    while True:
        # 经 Database 取得 database，供 initialization_database 后续步骤使用
        database = Database({**config, "mysql_defaults_file": str(selected)})
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 调用 private_file 完成 initialization_database 此阶段的边界操作
            private_file(selected)
            # 在 initialization_database 继续前校验此处约束，失败即停止当前操作
            require(database.identity() == identity, "Deployment account connects to a different MySQL server")
            # 调用 check_database_permissions 完成 initialization_database 此阶段的边界操作
            check_database_permissions(database)
            # Executing the target DDL only in an owned random schema verifies actual DDL privileges too.
            print(
                ui(
                    "账号权限检查通过，正在核验完整数据库结构，请稍候。",
                    "Privileges verified; checking the complete database schema. Please wait.",
                ),
                file=sys.stderr,
                flush=True,
            )
            # 经 database.reference 取得 expected，供 initialization_database 后续步骤使用
            expected = database.reference(target_sql)
            # 将 database、expected、source 交还调用方，作为 initialization_database 的处理结果
            return database, expected, source
        # 捕获此处列出的异常，按该分支的规则处理失败
        except DeploymentError as error:
            # 通过 print 交付 initialization_database 的输出，使调用方或后续步骤取得结果
            print(
                ui("当前数据库连接不能用于部署：", "This database connection cannot be used for deployment: ")
                + str(error),
                file=sys.stderr,
            )
        # Reuse a reviewed private client file, without silently replacing it with supplied credentials.
        if source == "project environment" and (existing.exists() or existing.is_symlink()):
            # 为 initialization_database 固定 (selected, source) 的成员与顺序，后续处理以此集合为边界
            selected, source = existing, "existing private client file"
            # 通过 print 交付 initialization_database 的输出，使调用方或后续步骤取得结果
            print(
                ui("正在核验已有的部署数据库连接。", "Checking the existing deployment database connection."),
                file=sys.stderr,
            )
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 经 prompt 取得 choice，供 initialization_database 后续步骤使用
        choice = prompt(
            ui(
                "1) 输入部署管理员账号  2) 本机 root socket  3) 已有私有客户端文件  4) DBA 授权后重试项目账号  0) 取消\n选择 [0]: ",
                "1) Deployment administrator  2) Local root socket  3) Existing private client file  4) Retry project account after DBA grants  0) Cancel\nChoice [0]: ",
            ),
            "0",
        )
        # 在 initialization_database 继续前校验此处约束，失败即停止当前操作
        require(choice in {"1", "2", "3", "4"}, "Database authorization cancelled; configuration is unchanged")
        # 依据 choice 区分处理路径，保证 initialization_database 只执行适用分支
        if choice == "3":
            # 为 initialization_database 固定 (selected, source) 的成员与顺序，后续处理以此集合为边界
            selected, source = (
                absolute(
                    prompt(ui("私有 MySQL 客户端文件的绝对路径: ", "Absolute path to the private MySQL client file: "))
                ),
                "provided private client file",
            )
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 依据 choice 区分处理路径，保证 initialization_database 只执行适用分支
        if choice == "4":
            # 为 initialization_database 固定 (selected, source) 的成员与顺序，后续处理以此集合为边界
            selected, source = application_file, "retry project environment"
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 依据 choice 区分处理路径，保证 initialization_database 只执行适用分支
        if choice == "2":
            # Local authentication is optional and still must resolve to the application's server UUID.
            supplied = {"user": "root", "protocol": "SOCKET"}
            # 经 prompt 取得 socket，供 initialization_database 后续步骤使用
            socket = prompt(ui("Socket 路径（回车使用 MySQL 默认路径）: ", "Socket path (Enter for MySQL default): "))
            # 依据 socket 区分处理路径，保证 initialization_database 只执行适用分支
            if socket:
                # 经 str 取得 supplied['socket']，供 initialization_database 后续步骤使用
                supplied["socket"] = str(absolute(socket))
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 为 initialization_database 固定 supplied 的成员与顺序，后续处理以此集合为边界
            supplied = {
                **values,
                "user": prompt(ui("部署管理员用户名 [root]: ", "Deployment administrator username [root]: "), "root"),
                "password": password_prompt(),
            }
        # 保存 selected 的阶段状态，供 initialization_database 后续判断与输出复用
        selected = temporary / ("administrator-" + uuid.uuid4().hex + ".cnf")
        # 调用 private_text 完成 initialization_database 此阶段的边界操作
        private_text(selected, mysql_client_text(supplied))
        # 保存 source 的阶段状态，供 initialization_database 后续判断与输出复用
        source = "separate deployment account"


def complete_configuration(
    repo: Path, output: Path, config: dict[str, Any], current: str, revision: str, mode: str
) -> None:
    """Complete a first-installation draft without editing live services, application settings or successful state."""
    # 在 complete_configuration 继续前校验此处约束，失败即停止当前操作
    require(os.geteuid() == 0, "Run interactive initialization with sudo to inspect private settings")
    # 在 complete_configuration 继续前校验此处约束，失败即停止当前操作
    require(not output.resolve().is_relative_to(repo), "Keep deployment configuration outside the Git checkout")
    # 保存 original 的阶段状态，供 complete_configuration 后续判断与输出复用
    original = output.read_bytes() if output.exists() else None
    # Refuse initialized/pending deployments instead of resetting successful metadata through init.
    state = absolute(config["state_dir"]) / "state.json"
    # 在 complete_configuration 继续前校验此处约束，失败即停止当前操作
    require(
        not state.exists() and not state.is_symlink(),
        "Deployment state exists; inspect status and use plan/apply upgrade, not init",
    )
    # 按此处筛选与映射规则准备 summary，限定后续处理的数据范围
    summary = {
        key: config[key]
        for key in (
            "project_dir",
            "runtime_user",
            "venv",
            "environment_file",
            "frontend_dist",
            "state_dir",
            "api_services",
            "poller_services",
            "health_url",
        )
    }
    # 通过 print 交付 complete_configuration 的输出，使调用方或后续步骤取得结果
    print(json.dumps(summary, ensure_ascii=False, indent=2), file=sys.stderr)
    # 经 prompt 取得 choice，供 complete_configuration 后续步骤使用
    choice = prompt(
        ui(
            "1) 使用以上路径和服务  2) 逐项调整  0) 取消\n选择 [1]: ",
            "1) Use these paths and services  2) Edit each setting  0) Cancel\nChoice [1]: ",
        ),
        "1",
    )
    # 在 complete_configuration 继续前校验此处约束，失败即停止当前操作
    require(choice in {"1", "2"}, "Initialization cancelled")
    # 依据 choice 区分处理路径，保证 complete_configuration 只执行适用分支
    if choice == "2":
        # Advanced manual deployments can correct discovered selectors in this same terminal flow.
        for key in ("runtime_user", "python", "venv", "environment_file", "frontend_dist", "state_dir", "health_url"):
            # 经 prompt 取得 config[key]，供 complete_configuration 后续步骤使用
            config[key] = prompt(f"{key} [{config[key]}]: ", config[key])
        # 逐轮处理 此处限定的输入，使 complete_configuration 按声明的范围推进
        for key in ("api_services", "poller_services"):
            # 经 prompt 取得 answer，供 complete_configuration 后续步骤使用
            answer = prompt(
                ui(
                    f"{key}，多个值用逗号分隔 [{','.join(config[key])}]: ",
                    f"{key}, comma-separated values [{','.join(config[key])}]: ",
                ),
                ",".join(config[key]),
            )
            # 按此处筛选与映射规则准备 config[key]，限定后续处理的数据范围
            config[key] = [item.strip() for item in answer.split(",") if item.strip()]
    # 依据 config.get 区分处理路径，保证 complete_configuration 只执行适用分支
    if config.get("service_roles"):
        # 保存 roles 的阶段状态，供 complete_configuration 后续判断与输出复用
        roles = config["service_roles"]
        # 依据 choice 区分处理路径，保证 complete_configuration 只执行适用分支
        if choice == "2":
            # 为 complete_configuration 固定 renamed 的成员与顺序，后续处理以此集合为边界
            renamed = {}
            # 逐轮处理 roles.items，使 complete_configuration 按声明的范围推进
            for name, role in roles.items():
                # 经 prompt 取得 selected，供 complete_configuration 后续步骤使用
                selected = prompt(f"{role} unit [{name}]: ", name)
                # 保存 renamed[selected] 的阶段状态，供 complete_configuration 后续判断与输出复用
                renamed[selected] = role
                # 逐轮处理 此处限定的输入，使 complete_configuration 按声明的范围推进
                for key in ("service_health_urls", "service_budgets"):
                    # 依据 name、config.get、key 区分处理路径，保证 complete_configuration 只执行适用分支
                    if name in config.get(key, {}):
                        # 经 config[索引].pop 取得 config[key][selected]，供 complete_configuration 后续步骤使用
                        config[key][selected] = config[key].pop(name)
            # 保存 config['service_roles'], roles 的阶段状态，供 complete_configuration 后续判断与输出复用
            config["service_roles"] = roles = renamed
            # 按此处筛选与映射规则准备 config['api_services']，限定后续处理的数据范围
            config["api_services"] = [name for name, role in roles.items() if role in HTTP_ROLES]
            # 按此处筛选与映射规则准备 config['poller_services']，限定后续处理的数据范围
            config["poller_services"] = [name for name, role in roles.items() if role not in HTTP_ROLES]
        # 逐轮处理 roles.items，使 complete_configuration 按声明的范围推进
        for name, role in roles.items():
            # 依据 role、HTTP_ROLES 区分处理路径，保证 complete_configuration 只执行适用分支
            if role in HTTP_ROLES:
                # 经 config.setdefault(…).get 取得 address，供 complete_configuration 后续步骤使用
                address = config.setdefault("service_health_urls", {}).get(name, config["health_url"])
                # 经 prompt 取得 config['service_health_urls'][name]，供 complete_configuration 后续步骤使用
                config["service_health_urls"][name] = prompt(f"{name} direct readiness URL [{address}]: ", address)
            # 经 config.setdefault(…).setdefault 取得 budget，供 complete_configuration 后续步骤使用
            budget = config.setdefault("service_budgets", {}).setdefault(name, {"workers": 1, "memory_max_mb": 512})
            # 逐轮处理 此处限定的输入，使 complete_configuration 按声明的范围推进
            for key in ("workers", "memory_max_mb"):
                # 经 int 取得 budget[key]，供 complete_configuration 后续步骤使用
                budget[key] = int(prompt(f"{name} {key} [{budget[key]}]: ", str(budget[key])))
        # 经 next 取得 config['health_url']，供 complete_configuration 后续步骤使用
        config["health_url"] = next(
            config["service_health_urls"][name] for name, role in roles.items() if role == "management"
        )
        # 逐轮处理 此处限定的输入，使 complete_configuration 按声明的范围推进
        for key, default in (("host_memory_mb", 8192), ("reserved_memory_mb", 4096)):
            # 经 config.get 取得 value，供 complete_configuration 后续步骤使用
            value = config.get(key, default)
            # 经 int 取得 config[key]，供 complete_configuration 后续步骤使用
            config[key] = int(prompt(f"{key} [{value}]: ", str(value)))
        # 调用 validate_service_roles 完成 complete_configuration 此阶段的边界操作
        validate_service_roles(config)
    # Never infer that there are no remote writers from the list of services on this host.
    require(
        prompt(
            ui(
                "确认这些服务覆盖本项目全部写入进程，且没有其他机器写入同一个数据库？[y/N]: ",
                "Confirm these services cover ALL project writers and no other host writes to this database? [y/N]: ",
            )
        ).lower()
        == "y",
        "Single-host writer confirmation is required",
    )
    # 保存 config['single_host_writers'] 的阶段状态，供 complete_configuration 后续判断与输出复用
    config["single_host_writers"] = True
    # 经 absolute 取得 environment_file，供 complete_configuration 后续步骤使用
    environment_file = absolute(config["environment_file"])
    # 在 complete_configuration 继续前校验此处约束，失败即停止当前操作
    require(
        environment_file.is_file() and environment_file.stat().st_mode & 0o007 == 0,
        "Application environment must exist and not be world-readable",
    )
    # Freeze the complete private file, not just database values, across a potentially long wizard.
    environment_hash = file_digest(environment_file)
    # 经 read_environment 取得 environment，供 complete_configuration 后续步骤使用
    environment = read_environment(environment_file)
    # 经 environment.get 取得 config['database']，供 complete_configuration 后续步骤使用
    config["database"] = environment.get("MYSQL_DB", "tokenplatform")
    # 在 complete_configuration 继续前校验此处约束，失败即停止当前操作
    require(
        bool(IDENTIFIER.fullmatch(config["database"]))
        and config["database"].lower() not in {"mysql", "sys", "information_schema", "performance_schema"},
        "System/non-application database is forbidden",
    )
    # Validate the URL before making any request; nginx and external endpoints are not version authorities.
    address = urlparse(config["health_url"])
    # 在 complete_configuration 继续前校验此处约束，失败即停止当前操作
    require(
        address.scheme == "http" and address.hostname in {"127.0.0.1", "::1", "localhost"} and not address.username,
        "Use direct loopback readiness",
    )
    # Keep provisional credentials private and remove them on cancellation, failed checks, or exceptions.
    output.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # 把资源使用限定在 tempfile.TemporaryDirectory(prefix='.bustoken-ini… 内，退出时交还上下文管理器收尾
    with tempfile.TemporaryDirectory(prefix=".bustoken-init-", dir=output.parent) as directory:
        # 经 Path 取得 temporary，供 complete_configuration 后续步骤使用
        temporary = Path(directory)
        # 经 initialization_database 取得 (database, _expected, source)，供 complete_configuration 后续步骤使用
        database, _expected, source = initialization_database(
            config, environment, temporary, git_file(repo, revision, SQL + "/full/initial_schema.sql").decode()
        )
        # 在 complete_configuration 继续前校验此处约束，失败即停止当前操作
        require(mode in {"install", "upgrade"}, "Legacy initialization/upgrade is retired")
        # 依据 mode 区分处理路径，保证 complete_configuration 只执行适用分支
        if mode == "install":
            # 在 complete_configuration 继续前校验此处约束，失败即停止当前操作
            require(not database.structure()["tables"], "Install requires an empty application schema")
        # 保存 config['mysql_defaults_file'] 的阶段状态，供 complete_configuration 后续判断与输出复用
        config["mysql_defaults_file"] = database.config["mysql_defaults_file"]
        # Apply the same path, privacy and effective-service checks used by an actual deployment.
        reviewed = temporary / "deploy.json"
        # 调用 atomic_json 完成 complete_configuration 此阶段的边界操作
        atomic_json(reviewed, config)
        # 调用 load_config 完成 complete_configuration 此阶段的边界操作
        load_config(reviewed, repo)
        # 经 Deployment 取得 controller，供 complete_configuration 后续步骤使用
        controller = Deployment(config, repo, revision, repo / "deploy.sh")
        # 调用 controller.service_snapshot 完成 complete_configuration 此阶段的边界操作
        controller.service_snapshot(mode)
        # 调用 controller.no_unmanaged_writers 完成 complete_configuration 此阶段的边界操作
        controller.no_unmanaged_writers()
        # 在 complete_configuration 继续前校验此处约束，失败即停止当前操作
        require(
            not controller.state_file.exists() and not controller.state_file.is_symlink(),
            "Deployment state appeared during initialization",
        )
        # 通过 print 交付 complete_configuration 的输出，使调用方或后续步骤取得结果
        print(
            json.dumps(
                {
                    "database": config["database"],
                    "credential_source": source,
                    "mode": mode,
                },
                ensure_ascii=False,
                indent=2,
            ),
            file=sys.stderr,
        )
        # 在 complete_configuration 继续前校验此处约束，失败即停止当前操作
        require(
            prompt(
                ui(
                    "检查通过。保存本机部署配置（不执行升级、不重启服务）？[y/N]: ",
                    "Checks passed. Save local deployment configuration (no installation or service restart)? [y/N]: ",
                )
            ).lower()
            == "y",
            "Initialization cancelled; configuration is unchanged",
        )
        # 在 complete_configuration 继续前校验此处约束，失败即停止当前操作
        require(
            (output.read_bytes() if output.exists() else None) == original,
            "Configuration changed during initialization",
        )
        # 在 complete_configuration 继续前校验此处约束，失败即停止当前操作
        require(file_digest(environment_file) == environment_hash, "Environment changed during initialization")
        # 在 complete_configuration 继续前校验此处约束，失败即停止当前操作
        require(
            not controller.state_file.exists() and not controller.state_file.is_symlink(),
            "Deployment state appeared while confirmation was pending",
        )
        # Generated credentials get a distinct private filename; existing administrator files stay untouched.
        selected_credentials = Path(config["mysql_defaults_file"])
        # 保存 saved 的阶段状态，供 complete_configuration 后续判断与输出复用
        saved: Path | None = None
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 依据 selected_credentials.is_relative_to、temporary 区分处理路径，保证 complete_configuration 只执行适用分支
            if selected_credentials.is_relative_to(temporary):
                # 经 output.with_name 取得 saved，供 complete_configuration 后续步骤使用
                saved = output.with_name(output.stem + "-mysql-" + uuid.uuid4().hex[:12] + ".cnf")
                # 调用 private_text 完成 complete_configuration 此阶段的边界操作
                private_text(saved, selected_credentials.read_text())
                # 经 str 取得 config['mysql_defaults_file']，供 complete_configuration 后续步骤使用
                config["mysql_defaults_file"] = str(saved)
            # 调用 atomic_json 完成 complete_configuration 此阶段的边界操作
            atomic_json(output, config)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except BaseException:
            # A failed publication must not leave an unreferenced administrator password behind.
            if saved is not None and saved.exists() and (not output.exists() or output.read_bytes() != encode(config)):
                # 调用 saved.unlink 完成 complete_configuration 此阶段的边界操作
                saved.unlink()
            # 终止 complete_configuration 此条失败路径，将异常交给调用方决定后续处理
            raise


def initialize_config(
    repo: Path,
    output: Path,
    *,
    revision: str = "",
    mode: str = "install",
    draft: bool = False,
    interactive: bool = False,
    service_layout: str | None = None,
) -> None:
    """Generate an automation draft or finish an existing first-installation profile on a terminal."""
    # 在 initialize_config 继续前校验此处约束，失败即停止当前操作
    require(not (draft and interactive), "Choose --draft or --interactive, not both")
    # 在 initialize_config 继续前校验此处约束，失败即停止当前操作
    require(not interactive or sys.stdin.isatty(), "--interactive requires a terminal")
    # 经 configuration_draft 取得 (config, found, current)，供 initialize_config 后续步骤使用
    config, found, current = configuration_draft(repo)
    # 依据 mode 区分处理路径，保证 initialize_config 只执行适用分支
    if mode == "install":
        # 保存 service_layout 的阶段状态，供 initialize_config 后续判断与输出复用
        service_layout = "split"
    # 依据 service_layout 区分处理路径，保证 initialize_config 只执行适用分支
    if service_layout == "split":
        # 在 initialize_config 继续前校验此处约束，失败即停止当前操作
        require(
            mode == "install" and not found and not output.exists(),
            "--service-layout split is for a new installation; existing services must use their existing current profile",
        )
        # 调用 configure_split_layout 完成 initialize_config 此阶段的边界操作
        configure_split_layout(config)
    # 保存 wizard 的阶段状态，供 initialize_config 后续判断与输出复用
    wizard = not draft and sys.stdin.isatty()
    # 依据 output.exists、output.is_symlink 区分处理路径，保证 initialize_config 只执行适用分支
    if output.exists() or output.is_symlink():
        # 在 initialize_config 继续前校验此处约束，失败即停止当前操作
        require(wizard, "Configuration already exists; run init --interactive to finish an uninitialized draft")
        # 调用 private_file 完成 initialize_config 此阶段的边界操作
        private_file(output)
        # 恢复 config 的结构化输入，后续逻辑只处理解析后的数据形状
        config = json.loads(output.read_text())
        # 在 initialize_config 继续前校验此处约束，失败即停止当前操作
        require(
            config.get("format_version") == FORMAT and config.get("project_dir") == str(repo),
            "Invalid or foreign initialization draft",
        )
    # 依据 wizard 区分处理路径，保证 initialize_config 只执行适用分支
    if wizard:
        # 在 initialize_config 继续前校验此处约束，失败即停止当前操作
        require(bool(SHA_RE.fullmatch(revision)), "Interactive initialization requires a pinned runner revision")
        # 调用 complete_configuration 完成 initialize_config 此阶段的边界操作
        complete_configuration(repo, output, config, current, revision, mode)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # Noninteractive callers retain the original predictable draft-only behavior, never a hidden prompt.
        atomic_json(output, config)
    # 通过 print 交付 initialize_config 的输出，使调用方或后续步骤取得结果
    print(
        json.dumps(
            {
                "configuration": str(output),
                "checkout_commit_candidate": current,
                "checkout_version_candidate": tomllib.loads(git_file(repo, current, APP + "/pyproject.toml").decode())[
                    "project"
                ]["version"],
                "discovered_services": found,
                "next": ui("使用同一个已核实的目标提交执行 plan。", "Run plan with the same reviewed target ref.")
                if wizard
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else ui(
                    "当前仅为草稿：执行 init --interactive 完成配置，或通过自动化提供已核实的配置。",
                    "Draft only: run init --interactive to complete configuration, or provision reviewed settings through automation.",
                ),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def main() -> int:
    """Normal install/upgrade entry has no destructive reset options."""
    # 明确修改模块级状态 LANGUAGE
    global LANGUAGE
    # 经 argparse.ArgumentParser 取得 language_parser，供 main 后续步骤使用
    language_parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    language_parser.add_argument("--lang", choices=("zh", "en"), default="zh")
    # 保存 LANGUAGE 的阶段状态，供 main 后续判断与输出复用
    LANGUAGE = language_parser.parse_known_args()[0].lang
    # 经 argparse.ArgumentParser 取得 parser，供 main 后续步骤使用
    parser = argparse.ArgumentParser(
        description="Current Bustoken normal upgrade and empty-database installation", allow_abbrev=False
    )
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("action")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--lang", choices=("zh", "en"), default="zh")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--repo", required=True, type=Path)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--config", type=Path)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--ref", default="origin/main")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--fetch", action="store_true")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--mode", choices=("install", "upgrade"), default="upgrade")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--retry-run", help="Retry publication of this failed verified run without replaying SQL")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--record", action="store_true", help="Record a successfully verified current manual installation")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--service-layout", choices=("split",))
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--draft", action="store_true")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--interactive", action="store_true")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--runner-ref", required=True, help=argparse.SUPPRESS)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--bootstrap-copy", required=True, type=Path, help=argparse.SUPPRESS)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--version-check", type=Path, help=argparse.SUPPRESS)
    # 经 parser.parse_args 取得 args，供 main 后续步骤使用
    args = parser.parse_args()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 在 main 继续前校验此处约束，失败即停止当前操作
        require(sys.platform == "linux", "This entry supports Linux only")
        # 在 main 继续前校验此处约束，失败即停止当前操作
        require(
            args.action in {"inspect", "init", "status", "plan", "apply", "health", "logs", "verify-current"},
            "Unsupported deployment action. Investigate failed journals; no automatic SQL replay or rollback",
        )
        # 在 main 继续前校验此处约束，失败即停止当前操作
        require(args.mode in {"install", "upgrade"}, "Choose install or upgrade")
        # 在 main 继续前校验此处约束，失败即停止当前操作
        require(not args.record or args.action == "verify-current", "--record is only valid with verify-current")
        # 在 main 继续前校验此处约束，失败即停止当前操作
        require(
            not (args.draft or args.interactive or args.service_layout) or args.action == "init",
            "Initialization options apply only to init",
        )

        # 定义函数 interrupted，接收 signum, _frame
        def interrupted(signum: int, _frame: Any) -> None:
            # 终止 interrupted 此条失败路径，将异常交给调用方决定后续处理
            raise DeploymentError(f"Deployment interrupted by signal {signum}")

        # 逐轮处理 signal.SIGTERM、signal.SIGHUP，使 main 按声明的范围推进
        for signum in (signal.SIGTERM, signal.SIGHUP):
            # 调用 signal.signal 完成 main 此阶段的边界操作
            signal.signal(signum, interrupted)
        # 经 args.repo.resolve 取得 repo，供 main 后续步骤使用
        repo = args.repo.resolve()
        # 依据 args.action 区分处理路径，保证 main 只执行适用分支
        if args.action == "inspect":
            # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
            print(
                json.dumps(
                    {
                        "project_dir": str(repo),
                        "checkout_commit": git(repo, "rev-parse", "HEAD").decode().strip(),
                        "services": discover(repo),
                        "deployment_policy": "normal upgrade from verified 1.12.10+ baseline; install only empty databases",
                    },
                    indent=2,
                )
            )
            # 将 此分支约定的值 交还调用方，作为 main 的处理结果
            return 0
        # 在 main 继续前校验此处约束，失败即停止当前操作
        require(args.config and args.config.is_absolute(), "Supply the original absolute --config path")
        # 依据 args.action 区分处理路径，保证 main 只执行适用分支
        if args.action == "init":
            # 调用 initialize_config 完成 main 此阶段的边界操作
            initialize_config(
                repo,
                args.config,
                revision=args.runner_ref,
                mode="install",
                draft=args.draft,
                interactive=args.interactive,
                service_layout=args.service_layout,
            )
            # 将 此分支约定的值 交还调用方，作为 main 的处理结果
            return 0
        # 经 load_config 取得 config，供 main 后续步骤使用
        config = load_config(args.config, repo)
        # 保存 checked 的阶段状态，供 main 后续判断与输出复用
        checked = None
        # 依据 args.version_check 区分处理路径，保证 main 只执行适用分支
        if args.version_check:
            # 调用 private_file 完成 main 此阶段的边界操作
            private_file(args.version_check)
            # 恢复 checked 的结构化输入，后续逻辑只处理解析后的数据形状
            checked = json.loads(args.version_check.read_text())
        # 经 Deployment 取得 deploy，供 main 后续步骤使用
        deploy = Deployment(
            config, repo, args.runner_ref, args.bootstrap_copy, config_path=args.config, version_check=checked
        )
        # 依据 args.action 区分处理路径，保证 main 只执行适用分支
        if args.action == "verify-current":
            # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
            print(json.dumps(deploy.verify_current(record=args.record), ensure_ascii=False, indent=2))
            # 将 此分支约定的值 交还调用方，作为 main 的处理结果
            return 0
        # 依据 args.action 区分处理路径，保证 main 只执行适用分支
        if args.action == "status":
            # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
            print(json.dumps(deploy.state() or {"status": "not_installed"}, indent=2))
            # 将 此分支约定的值 交还调用方，作为 main 的处理结果
            return 0
        # 依据 args.action 区分处理路径，保证 main 只执行适用分支
        if args.action == "logs":
            # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
            print(application_logs(config, repo))
            # 将 此分支约定的值 交还调用方，作为 main 的处理结果
            return 0
        # 依据 args.action 区分处理路径，保证 main 只执行适用分支
        if args.action == "health":
            # 在 main 继续前校验此处约束，失败即停止当前操作
            require(
                set(config.get("service_roles", {}).values())
                == {"management", "gateway", "audit", "audit-consumer", "poller"},
                "Current health requires the five-role profile",
            )
            # 经 deploy.state 取得 state，供 main 后续步骤使用
            state = deploy.state()
            # 在 main 继续前校验此处约束，失败即停止当前操作
            require(
                state and state.get("application_version") and not state.get("pending_run"),
                "Application installation is incomplete",
            )
            # 核对 state 满足 main 的预期契约
            assert state is not None
            # 在 main 继续前校验此处约束，失败即停止当前操作
            require(deploy.http_ready(state["application_version"]), "Split HTTP readiness failed")
            # 调用 deploy.worker_check 完成 main 此阶段的边界操作
            deploy.worker_check("--health")
            # 调用 deploy.verify_spool 完成 main 此阶段的边界操作
            deploy.verify_spool()
            # 调用 deploy.verify_frontend 完成 main 此阶段的边界操作
            deploy.verify_frontend()
            # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
            print(json.dumps({"status": "healthy", "services": deploy.units}))
            # 将 此分支约定的值 交还调用方，作为 main 的处理结果
            return 0
        # 依据 args.action 区分处理路径，保证 main 只执行适用分支
        if args.action == "plan":
            # 经 deploy.preflight 取得 plan，供 main 后续步骤使用
            plan = deploy.preflight(args.mode, retry_run=args.retry_run)
            # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
            print(json.dumps(review_plan(plan), ensure_ascii=False, indent=2))
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 调用 deploy.apply 完成 main 此阶段的边界操作
            deploy.apply(args.mode, retry_run=args.retry_run)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (DeploymentError, KeyError, ValueError, OSError, KeyboardInterrupt) as error:
        # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
        print(ui("部署已拒绝或失败：", "Deployment refused/failed: ") + str(error), file=sys.stderr)
        # 将 此分支约定的值 交还调用方，作为 main 的处理结果
        return 1
    # 将 此分支约定的值 交还调用方，作为 main 的处理结果
    return 0


# 用 __name__ 守住此处前置约束，不满足合法路径时立即拒绝继续
if __name__ == "__main__":
    # 终止 linux_deploy 此条失败路径，将异常交给调用方决定后续处理
    raise SystemExit(main())
