"""Current deployment role ownership, coverage, readiness and bounded resources."""

# 装配 Path 依赖，使 test_linux_deploy_service_roles 使用标准接口完成其职责
from pathlib import Path

# 装配 pytest 依赖，使 test_linux_deploy_service_roles 使用标准接口完成其职责
import pytest

# 装配 deploy 依赖，使 test_linux_deploy_service_roles 使用标准接口完成其职责
from tools import linux_deploy as deploy

# 装配 linux_services 依赖，使 test_linux_deploy_service_roles 使用标准接口完成其职责
from tools import linux_services


# 定义函数 profile，接收 tmp_path
def profile(tmp_path: Path) -> dict:
    # 为 profile 准备 config 场景数据
    config = {
        "project_dir": str(tmp_path / "repo"),
        "state_dir": str(tmp_path / "state"),
        "runtime_user": "bustoken",
        "venv": str(tmp_path / "repo/venv"),
        "environment_file": str(tmp_path / "runtime.env"),
        "database": "fixture",
        "mysql_defaults_file": str(tmp_path / "db.cnf"),
    }
    # 调用 deploy.configure_split_layout 完成 profile 此阶段的边界操作
    deploy.configure_split_layout(config)
    # 将 config 交还调用方，作为 profile 的处理结果
    return config


# 定义函数 controller，接收 tmp_path
def controller(tmp_path: Path) -> deploy.Deployment:
    # 为 controller 准备 config 场景数据
    config = profile(tmp_path)
    # 将 deploy.Deployment、config、Path、tmp_path 交还调用方，作为 controller 的处理结果
    return deploy.Deployment(config, Path(config["project_dir"]), "a" * 40, tmp_path / "deploy.sh")


# 验证 split_profile_requires_full_owned_and_bounded_service_set 场景，使用独立测试输入和断言
@pytest.mark.parametrize("corruption", ["missing_role", "wrong_worker", "shared_health", "overcommit"])
def test_split_profile_requires_full_owned_and_bounded_service_set(tmp_path, corruption):
    # 为 split_profile_requires_full_owned_and_bounded_service_set 准备 config 场景数据
    config = profile(tmp_path)
    # 调用 deploy.validate_service_roles 完成 test_split_profile_requires_full_owned_and_bounded_service_set 此阶段的边界操作
    deploy.validate_service_roles(config)
    # 依据 corruption 区分处理路径，保证 test_split_profile_requires_full_owned_and_bounded_service_set 只执行适用分支
    if corruption == "missing_role":
        # 通过 config[索引].pop 维护 test_split_profile_requires_full_owned_and_bounded_service_set 的阶段集合，使后续成员处理基于最新状态
        config["service_roles"].pop("bustoken-audit-consumer.service")
    # 依据 corruption 区分处理路径，保证 test_split_profile_requires_full_owned_and_bounded_service_set 只执行适用分支
    elif corruption == "wrong_worker":
        # 为 split_profile_requires_full_owned_and_bounded_service_set 准备 config['service_roles']['bustoken-poller.servi…
        config["service_roles"]["bustoken-poller.service"] = "management"
    # 依据 corruption 区分处理路径，保证 test_split_profile_requires_full_owned_and_bounded_service_set 只执行适用分支
    elif corruption == "shared_health":
        # 为 split_profile_requires_full_owned_and_bounded_service_set 准备 config['service_health_urls']['bustoken-gatewa…
        config["service_health_urls"]["bustoken-gateway.service"] = config["health_url"]
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 为 split_profile_requires_full_owned_and_bounded_service_set 准备 config['host_memory_mb'] 场景数据
        config["host_memory_mb"] = 4096
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 split_profile_requires_full_owned_and_bounded_service_set 通过
    with pytest.raises(deploy.DeploymentError):
        # 调用 deploy.validate_service_roles 完成 test_split_profile_requires_full_owned_and_bounded_service_set 此阶段的边界操作
        deploy.validate_service_roles(config)


# 验证 both_renderers_select_actual_entry_and_journal 场景，使用独立测试输入和断言
@pytest.mark.parametrize("role,entry", list(deploy.SERVICE_ENTRIES.items()))
def test_both_renderers_select_actual_entry_and_journal(role, entry, tmp_path):
    # 为 both_renderers_select_actual_entry_and_journal 准备 unit 场景数据
    unit = linux_services.render_unit(
        role=role,
        app_dir="/srv/app",
        python="/srv/venv/bin/python",
        env_file="/etc/bustoken/app.env",
        user="bustoken",
        budget=linux_services.ServiceBudget(256, 512),
        workers=1,
    )
    # 核对 entry、unit 满足 both_renderers_select_actual_entry_and_journal 的预期契约
    assert entry in unit
    # 核对 unit、role、deploy.HTTP_ROLES 满足 both_renderers_select_actual_entry_and_journal 的预期契约
    assert ("--host 127.0.0.1" in unit) == (role in deploy.HTTP_ROLES)
    # 核对 unit 满足 both_renderers_select_actual_entry_and_journal 的预期契约
    assert "StandardOutput=journal" in unit
    # 为 both_renderers_select_actual_entry_and_journal 准备 instance 场景数据
    instance = controller(tmp_path)
    # 为 both_renderers_select_actual_entry_and_journal 准备 generated 场景数据
    generated = instance.service_unit("bustoken-" + role + ".service")
    # 核对 entry、generated 满足 both_renderers_select_actual_entry_and_journal 的预期契约
    assert entry in generated
    # 核对 generated 满足 both_renderers_select_actual_entry_and_journal 的预期契约
    assert "MemoryMax=" in generated and "MemorySwapMax=0" in generated


# 验证 each_http_service_readiness_is_checked 场景，使用独立测试输入和断言
def test_each_http_service_readiness_is_checked(tmp_path, monkeypatch):
    # 为 each_http_service_readiness_is_checked 准备 instance 场景数据
    instance = controller(tmp_path)
    # 为 each_http_service_readiness_is_checked 准备 calls 场景数据
    calls = []
    # 为 each_http_service_readiness_is_checked 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        deploy, "ready", lambda url, expected, **kw: calls.append((url, expected, kw["expected_role"])) or True
    )
    # 核对 instance.http_ready 满足 each_http_service_readiness_is_checked 的预期契约
    assert instance.http_ready("1.12.10")
    # 核对 set、calls、url、deploy.service_role、instance.config 满足 each_http_service_readiness_is_checked 的预期契约
    assert set(calls) == {
        (url, "1.12.10", deploy.service_role(instance.config, name))
        for name, url in instance.config["service_health_urls"].items()
    }
    # 为 each_http_service_readiness_is_checked 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "ready", lambda url, _, **kw: ":8002/" not in url)
    # 核对 instance.http_ready 满足 each_http_service_readiness_is_checked 的预期契约
    assert not instance.http_ready("1.12.10")


# 验证 both_consumers_checked_with_same_startup_boundary 场景，使用独立测试输入和断言
def test_both_consumers_checked_with_same_startup_boundary(tmp_path, monkeypatch):
    # 为 both_consumers_checked_with_same_startup_boundary 准备 instance 场景数据
    instance = controller(tmp_path)
    # 为 both_consumers_checked_with_same_startup_boundary 准备 calls 场景数据
    calls = []
    # 为 both_consumers_checked_with_same_startup_boundary 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        deploy,
        "unit_info",
        lambda name: {
            "ActiveState": "active",
            "ExecStart": "/srv/python -m " + deploy.SERVICE_ENTRIES[deploy.service_role(instance.config, name)],
        },
    )
    # 为 both_consumers_checked_with_same_startup_boundary 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "app_command", lambda args, **kw: calls.append(args))
    # 调用 instance.worker_check 完成 test_both_consumers_checked_with_same_startup_boundary 此阶段的边界操作
    instance.worker_check("--health", startup_at="2026-10-23T00:00:00Z")
    # 核对 calls、entry 满足 both_consumers_checked_with_same_startup_boundary 的预期契约
    assert calls == [
        ["-m", entry, "--health", "--startup-at", "2026-10-23T00:00:00Z"]
        for entry in ("app.audit_consumer", "app.poller")
    ]


# 验证 spool_probe_runs_with_application_privileges_without_permission_repair 场景，使用独立测试输入和断言
def test_spool_probe_runs_with_application_privileges_without_permission_repair(tmp_path, monkeypatch):
    # 为 spool_probe_runs_with_application_privileges_without_permission_repair 准备 instance 场景数据
    instance = controller(tmp_path)
    # 为 spool_probe_runs_with_application_privileges_without_permission_repair 准备 calls 场景数据
    calls = []
    # 为 spool_probe_runs_with_application_privileges_without_permission_repair 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "app_command", lambda args, **kw: calls.append(args))
    # 调用 instance.verify_spool 完成 test_spool_probe_runs_with_application_privileges_without_permission_repair 此阶段的边界操作
    instance.verify_spool()
    # 为 spool_probe_runs_with_application_privileges_without_permission_repair 准备 script 场景数据
    script = calls[0][1]
    # 核对 script 满足 spool_probe_runs_with_application_privileges_without_permission_repair 的预期契约
    assert "REQUEST_AUDIT_SPOOL_DIRECTORY" in script and "fsync" in script
    # 核对 script 满足 spool_probe_runs_with_application_privileges_without_permission_repair 的预期契约
    assert "chmod" not in script and "chown" not in script


# 验证 split_spool_cannot_be_isolated_by_private_tmp 场景，使用独立测试输入和断言
@pytest.mark.parametrize("spool", ["/tmp/audit", "/var/tmp/audit"])
def test_split_spool_cannot_be_isolated_by_private_tmp(tmp_path, spool):
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 split_spool_cannot_be_isolated_by_private_tmp 通过
    with pytest.raises(deploy.DeploymentError, match="PrivateTmp"):
        # 调用 deploy.validate_consumer_coverage 完成 test_split_spool_cannot_be_isolated_by_private_tmp 此阶段的边界操作
        deploy.validate_consumer_coverage(profile(tmp_path), "1.12.10", {"REQUEST_AUDIT_SPOOL_DIRECTORY": spool})


# 验证 nginx_example_dispatches_actual_role_routes 场景，使用独立测试输入和断言
@pytest.mark.parametrize("role", ["management", "gateway", "audit"])
def test_nginx_example_dispatches_actual_role_routes(role):

    # 装配 json 依赖，使 test_nginx_example_dispatches_actual_role_routes 使用标准接口完成其职责
    import json

    # 装配 os 依赖，使 test_nginx_example_dispatches_actual_role_routes 使用标准接口完成其职责
    import os

    # 装配 re 依赖，使 test_nginx_example_dispatches_actual_role_routes 使用标准接口完成其职责
    import re

    # 装配 subprocess 依赖，使 test_nginx_example_dispatches_actual_role_routes 使用标准接口完成其职责
    import subprocess

    # 装配 sys 依赖，使 test_nginx_example_dispatches_actual_role_routes 使用标准接口完成其职责
    import sys

    # 为 nginx_example_dispatches_actual_role_routes 准备 root 场景数据
    root = Path(__file__).resolve().parents[2]
    # 保存 example 的本次读取快照，后续校验以同一份输入为准
    example = (root / "docs/operations/examples/nginx-service-routing.conf").read_text()
    # 按查询约定提取 rules，让后续逻辑区分空结果和实际记录
    rules = re.findall(r"location ~ (\S+) \{\s*proxy_pass http://bustoken_(\w+);", example)
    # 核对 len、rules 满足 nginx_example_dispatches_actual_role_routes 的预期契约
    assert len(rules) == 2
    # 为 nginx_example_dispatches_actual_role_routes 准备 source 场景数据
    source = (
        "import importlib,json,sys; app=importlib.import_module('app.'+sys.argv[1]).app; "
        "print(json.dumps(sorted(app.openapi()['paths'])))"
    )
    # 按此处筛选与映射规则准备 env，限定后续处理的数据范围
    env = {key: value for key, value in os.environ.items() if key != "BUSTOKEN_PROCESS_ROLE"}
    # 保留 result 的实际执行结果，供 nginx_example_dispatches_actual_role_routes 核对行为
    result = subprocess.run(
        [sys.executable, "-c", source, role], env=env, capture_output=True, text=True, check=True, timeout=30
    )
    # 逐轮处理 json.loads、result.stdout.splitlines，使 test_nginx_example_dispatches_actual_role_routes 按声明的范围推进
    for path in json.loads(result.stdout.splitlines()[-1]):
        # 依据 path 区分处理路径，保证 test_nginx_example_dispatches_actual_role_routes 只执行适用分支
        if path in {"/health/live", "/health/ready"}:
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 保留 actual 的实际执行结果，供 nginx_example_dispatches_actual_role_routes 核对行为
        actual = next(
            (owner for pattern, owner in rules if re.match(pattern, path)),
            "management" if path.startswith("/api/v1/") else "unrouted",
        )
        # 核对 actual、role 满足 nginx_example_dispatches_actual_role_routes 的预期契约
        assert actual == role, (path, role, actual)


# 验证 readiness_rejects_a_different_role_at_the_same_version 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "actual,expected,accepted",
    [("gateway", "gateway", True), ("management", "gateway", False), (None, "audit", False), (None, None, True)],
)
def test_readiness_rejects_a_different_role_at_the_same_version(monkeypatch, actual, expected, accepted):

    # 装配 nullcontext 依赖，使 test_readiness_rejects_a_different_role_at_the_same_version 使用标准接口完成其职责
    from contextlib import nullcontext

    # 装配 io 依赖，使 test_readiness_rejects_a_different_role_at_the_same_version 使用标准接口完成其职责
    import io

    # 装配 json 依赖，使 test_readiness_rejects_a_different_role_at_the_same_version 使用标准接口完成其职责
    import json

    # 装配 SimpleNamespace 依赖，使 test_readiness_rejects_a_different_role_at_the_same_version 使用标准接口完成其职责
    from types import SimpleNamespace

    # 保留 response 的实际执行结果，供 readiness_rejects_a_different_role_at_the_same_version 核对行为
    response = io.BytesIO(
        json.dumps(
            {"data": {"version": "1.12.10", "process_role": actual, "database": "connected", "redis": "connected"}}
        ).encode()
    )
    # 保留 response.status 的实际执行结果，供 readiness_rejects_a_different_role_at_the_same_version 核对行为
    response.status = 200
    # 为 readiness_rejects_a_different_role_at_the_same_version 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "build_opener", lambda *a: SimpleNamespace(open=lambda *a, **kw: nullcontext(response)))
    # 核对 accepted、deploy.ready、expected 满足 readiness_rejects_a_different_role_at_the_same_version 的预期契约
    assert deploy.ready("http://127.0.0.1:8001/health/ready", "1.12.10", expected_role=expected) is accepted


# 验证 split_service_snapshot_checks_effective_budgets_and_binding 场景，使用独立测试输入和断言
@pytest.mark.parametrize("drift", [None, "memory", "port", "workers", "credential", "inherited_environment",
                                  "empty_credentials", "hidden_credentials"])
def test_split_service_snapshot_checks_effective_budgets_and_binding(tmp_path, monkeypatch, drift):

    # 装配 re 依赖，使 test_split_service_snapshot_checks_effective_budgets_and_binding 使用标准接口完成其职责
    import re

    # 为 split_service_snapshot_checks_effective_budgets_and_binding 准备 instance 场景数据
    instance = controller(tmp_path)
    # 为 split_service_snapshot_checks_effective_budgets_and_binding 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "read_environment", lambda _: {})
    # 为 split_service_snapshot_checks_effective_budgets_and_binding 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "discover", lambda _: [])
    # 为 split_service_snapshot_checks_effective_budgets_and_binding 准备 credential_queries 场景数据
    credential_queries = []

    # 定义函数 empty_credentials，接收 name, field
    def empty_credentials(name, field):
        # 通过 credential_queries.append 维护 empty_credentials 的阶段集合，使后续成员处理基于最新状态
        credential_queries.append((name, field))
        # 将 drift 交还调用方，作为 empty_credentials 的处理结果
        return drift == "empty_credentials"

    # 为 split_service_snapshot_checks_effective_budgets_and_binding 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "empty_unit_credentials", empty_credentials)

    # 定义函数 info，接收 name
    def info(name):
        # 为 info 准备 unit 场景数据
        unit = instance.service_unit(name)
        # 为 info 准备 entry 场景数据
        entry = re.search(r"^ExecStart=(.+)$", unit, re.MULTILINE).group(1)
        # 依据 name 区分处理路径，保证 info 只执行适用分支
        if name == "bustoken-gateway.service":
            # 依据 drift 区分处理路径，保证 info 只执行适用分支
            if drift == "port":
                # 为 info 准备 entry 场景数据
                entry = entry.replace("--port 8001", "--port 8002")
            # 依据 drift 区分处理路径，保证 info 只执行适用分支
            if drift == "workers":
                # 为 info 准备 entry 场景数据
                entry = entry.replace("--workers 1", "--workers 3")
        # 将 name、instance.user、entry、str、instance.app 交还调用方，作为 info 的处理结果
        return {
            "Id": name,
            "LoadState": "loaded",
            "ActiveState": "active",
            "User": instance.user,
            "WorkingDirectory": str(instance.app),
            "ExecStart": entry,
            "EnvironmentFiles": instance.config["environment_file"] + " (ignore_errors=no)",
            "KillMode": "control-group",
        }

    # 定义函数 systemctl，封装此处处理步骤
    def systemctl(*args):
        # 依据 args[索引].startswith、args 区分处理路径，保证 systemctl 只执行适用分支
        if args[1].startswith("--property=LoadCredential,"):
            # 核对 instance.units、args 满足 systemctl 的预期契约
            assert args[0] == "show" and args[-1] in instance.units
            # 根据 drift 识别可提前完成的路径，避免继续执行后续步骤
            if drift == "credential":
                # 将 此分支约定的值 交还调用方，作为 systemctl 的处理结果
                return b"LoadCredential=private:/fixture/credential\n"
            # 根据 drift 识别可提前完成的路径，避免继续执行后续步骤
            if drift == "inherited_environment":
                # 将 此分支约定的值 交还调用方，作为 systemctl 的处理结果
                return b"PassEnvironment=SECRET_KEY\n"
            # 根据 drift 识别可提前完成的路径，避免继续执行后续步骤
            if drift in {"empty_credentials", "hidden_credentials"}:
                # 将 此分支约定的值 交还调用方，作为 systemctl 的处理结果
                return b"SetCredential=[unprintable]\nLoadCredential=[unprintable]\nUnsetEnvironment=BUSTOKEN_PROCESS_ROLE\n"
            # 将 此分支约定的值 交还调用方，作为 systemctl 的处理结果
            return b""
        # 核对 args 满足 systemctl 的预期契约
        assert args[:3] == ("show", "--property=MemoryMax", "--value")
        # 为 systemctl 准备 maximum 场景数据
        maximum = instance.config["service_budgets"][args[-1]]["memory_max_mb"]
        # 将 str(…).encode、str、maximum、drift 交还调用方，作为 systemctl 的处理结果
        return str((maximum + (128 if drift == "memory" else 0)) * 1024 * 1024).encode()

    # 为 split_service_snapshot_checks_effective_budgets_and_binding 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "unit_info", info)
    # 为 split_service_snapshot_checks_effective_budgets_and_binding 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "systemctl", systemctl)
    # 依据 drift 区分处理路径，保证 test_split_service_snapshot_checks_effective_budgets_and_binding 只执行适用分支
    if drift and drift != "empty_credentials":
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 split_service_snapshot_checks_effective_budgets_and_binding 通过
        with pytest.raises(deploy.DeploymentError):
            # 调用 instance.service_snapshot 完成 test_split_service_snapshot_checks_effective_budgets_and_binding 此阶段的边界操作
            instance.service_snapshot("upgrade")
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 为 split_service_snapshot_checks_effective_budgets_and_binding 准备 snapshot 场景数据
        snapshot = instance.service_snapshot("upgrade")
        # 核对 set、snapshot、instance.units 满足 split_service_snapshot_checks_effective_budgets_and_binding 的预期契约
        assert set(snapshot) == set(instance.units)
        # 核对 all、row、snapshot.values 满足 split_service_snapshot_checks_effective_budgets_and_binding 的预期契约
        assert all(row["active"] and not row["missing"] for row in snapshot.values())
        # 依据 drift 区分处理路径，保证 test_split_service_snapshot_checks_effective_budgets_and_binding 只执行适用分支
        if drift == "empty_credentials":
            # 核对 len、credential_queries、instance.units 满足 split_service_snapshot_checks_effective_budgets_and_binding 的…
            assert len(credential_queries) == len(instance.units) * 2
