"""Deployment must retain consumers even while asynchronous production is disabled."""

# 装配 deepcopy 依赖，使 test_linux_deploy_consumer_coverage 使用标准接口完成其职责
from copy import deepcopy

# 装配 Path 依赖，使 test_linux_deploy_consumer_coverage 使用标准接口完成其职责
from pathlib import Path

# 装配 pytest 依赖，使 test_linux_deploy_consumer_coverage 使用标准接口完成其职责
import pytest

# 复用真实实现 test.unit.test_linux_deploy_service_roles，避免在本模块复制其规则
from test.unit.test_linux_deploy_service_roles import controller

# 装配 deploy 依赖，使 test_linux_deploy_consumer_coverage 使用标准接口完成其职责
from tools import linux_deploy as deploy


# 定义函数 contract，接收 monkeypatch
@pytest.fixture
def contract(monkeypatch):
    # 为 contract 准备 app 场景数据
    app = Path(__file__).resolve().parents[2]
    # 为 contract 准备 reads 场景数据
    reads = []

    # 定义函数 source，接收 repo, revision, name
    def source(repo, revision, name):
        # 通过 reads.append 维护 source 的阶段集合，使后续成员处理基于最新状态
        reads.append((revision, name))
        # 将 BinOp.read_bytes、app、name.removeprefix、deploy.APP 交还调用方，作为 source 的处理结果
        return (app / name.removeprefix(deploy.APP + "/")).read_bytes()

    # 为 contract 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "git_file", source)
    # 保留 result 的实际执行结果，供 contract 核对行为
    result = deploy.worker_job_contract(app.parent, "f" * 40)
    # 核对 all、len、reads、revision、_ 满足 contract 的预期契约
    assert len(reads) == 2 and all(revision == "f" * 40 for revision, _ in reads)
    # 将 result 交还调用方，作为 contract 的处理结果
    return result


# 验证 deployment_selection_matches_actual_registry 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "role,env,cli",
    [
        ("poller", {}, None),
        ("audit-consumer", {}, None),
        ("poller", {"POLLER_ENABLED_JOBS": "gateway-recovery"}, None),
        ("poller", {"POLLER_ENABLED_JOBS": "*", "POLLER_DISABLED_JOBS": "gateway-settlement"}, None),
        ("poller", {"POLLER_ENABLED_JOBS": "gateway-recovery"}, "gateway-settlement"),
        ("poller", {"POLLER_DISABLED_JOBS": "gateway-settlement"}, "gateway-settlement"),
        ("poller", {}, ""),
        ("audit-consumer", {"AUDIT_CONSUMER_ENABLED_JOBS": "*"}, None),
        ("audit-consumer", {"AUDIT_CONSUMER_DISABLED_JOBS": "content-integrity"}, "*"),
    ],
)
def test_deployment_selection_matches_actual_registry(contract, monkeypatch, role, env, cli):

    # 复用真实实现 app.background，避免在本模块复制其规则
    from app.background import registry

    # 复用真实实现 app.core.config，避免在本模块复制其规则
    from app.core.config import settings

    # 定义 Runners，集中描述该类型的数据与行为
    class Runners:
        # 定义函数 __getattr__，接收 self, name
        def __getattr__(self, name):
            # 将 此分支约定的值 交还调用方，作为 __getattr__ 的处理结果
            return lambda *args, **kwargs: None

    # 为 deployment_selection_matches_actual_registry 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(registry, "import_module", lambda _: Runners())
    # 为 deployment_selection_matches_actual_registry 准备 update 场景数据
    update = dict(env)
    # 为 deployment_selection_matches_actual_registry 准备 defaults 场景数据
    defaults = dict(contract["defaults"])
    # 通过 defaults.update 维护 test_deployment_selection_matches_actual_registry 的阶段集合，使后续成员处理基于最新状态
    defaults.update(update)
    # 依据 cli 区分处理路径，保证 test_deployment_selection_matches_actual_registry 只执行适用分支
    if cli is not None:
        # 为 deployment_selection_matches_actual_registry 准备 defaults[('AUDIT_CONSUMER' if role == 'audit-consumer'… 场景数据
        defaults[("AUDIT_CONSUMER" if role == "audit-consumer" else "POLLER") + "_ENABLED_JOBS"] = cli
    # 按此处筛选与映射规则准备 runtime，限定后续处理的数据范围
    runtime = {job.name for job in registry.get_jobs(settings.model_copy(update=defaults), role=role) if job.enabled}
    # 为 deployment_selection_matches_actual_registry 准备 before 场景数据
    before = deepcopy(env)
    # 核对 runtime、deploy.effective_worker_jobs、role、env、cli 满足 deployment_selection_matches_actual_registry 的预期契约
    assert deploy.effective_worker_jobs(role, env, cli, contract, "worker.service") == runtime
    # 核对 env、before 满足 deployment_selection_matches_actual_registry 的预期契约
    assert env == before


# 验证 actual_systemd_argv_and_cli_precedence 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "args,result",
    [
        ("", None),
        ('--jobs ""', ""),
        ("--jobs=", ""),
        ("--jobs gateway-recovery", "gateway-recovery"),
        ("--jobs=gateway-recovery --jobs gateway-settlement", "gateway-settlement"),
        ('--jo "gateway-settlement, business-outbox"', "gateway-settlement, business-outbox"),
    ],
)
def test_actual_systemd_argv_and_cli_precedence(args, result):
    # 为 actual_systemd_argv_and_cli_precedence 准备 command 场景数据
    command = "/srv/venv/bin/python -m app.poller " + args
    # 核对 result、deploy.worker_cli_jobs、command 满足 actual_systemd_argv_and_cli_precedence 的预期契约
    assert deploy.worker_cli_jobs(command, "poller", "custom.service") == result
    # 为 actual_systemd_argv_and_cli_precedence 准备 shown 场景数据
    shown = "{ path=/srv/venv/bin/python ; argv[]=" + command + " ; ignore_errors=no ; }"
    # 核对 result、deploy.worker_cli_jobs、shown 满足 actual_systemd_argv_and_cli_precedence 的预期契约
    assert deploy.worker_cli_jobs(shown, "poller", "custom.service") == result


# 验证 dynamic_or_diagnostic_units_cannot_count_as_consumers 场景，使用独立测试输入和断言
@pytest.mark.parametrize("args", ["--jobs", "--jobs $WORKER_JOBS", "--jobs %i", "--health", "--check", "--status"])
def test_dynamic_or_diagnostic_units_cannot_count_as_consumers(args):
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 dynamic_or_diagnostic_units_cannot_count_as_consumers 通过
    with pytest.raises(deploy.DeploymentError):
        # 调用 deploy.worker_cli_jobs 完成 test_dynamic_or_diagnostic_units_cannot_count_as_consumers 此阶段的边界操作
        deploy.worker_cli_jobs("/srv/python -m app.poller " + args, "poller", "custom.service")


# 定义函数 fixture_workers，接收 tmp_path, monkeypatch, env, commands, inactive
def fixture_workers(tmp_path, monkeypatch, env, *, commands=None, inactive=()):
    # 为 fixture_workers 准备 instance 场景数据
    instance = controller(tmp_path)
    # 为 fixture_workers 准备 commands 场景数据
    commands = commands or {}
    # 为 fixture_workers 准备 info 场景数据
    info = {}
    # 为 fixture_workers 准备 snapshot 场景数据
    snapshot = {}
    # 逐轮处理 instance.config，使 fixture_workers 按声明的范围推进
    for name in instance.config["poller_services"]:
        # 为 fixture_workers 准备 role 场景数据
        role = deploy.service_role(instance.config, name)
        # 为 fixture_workers 准备 info[name] 场景数据
        info[name] = {"ExecStart": "/srv/python -m " + deploy.SERVICE_ENTRIES[role] + commands.get(role, "")}
        # 为 fixture_workers 准备 snapshot[name] 场景数据
        snapshot[name] = {
            "active": role not in inactive,
            "missing": False,
            "fingerprint": deploy.digest(deploy.encode(info[name])),
        }
    # 为 fixture_workers 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "read_environment", lambda _: dict(env))
    # 为 fixture_workers 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "unit_info", lambda name: info[name])
    # 为 fixture_workers 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "systemctl", lambda *args: b"PassEnvironment=\nUnsetEnvironment=\n")
    # 将 instance、snapshot、info 交还调用方，作为 fixture_workers 的处理结果
    return instance, snapshot, info


# 验证 missing_effective_consumers_block_before_deployment 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "env,commands,missing",
    [
        ({"POLLER_ENABLED_JOBS": "gateway-recovery"}, {}, "gateway-settlement"),
        ({"GATEWAY_ASYNC_SETTLEMENT_ENABLED": "false"}, {"poller": " --jobs=gateway-recovery"}, "gateway-settlement"),
        ({"POLLER_DISABLED_JOBS": "gateway-settlement"}, {"poller": " --jobs=*"}, "gateway-settlement"),
        ({"AUDIT_CONSUMER_DISABLED_JOBS": "content-integrity"}, {}, "content-integrity"),
        ({}, {"audit-consumer": " --jobs=request-audit"}, "audit-compliance, audit-outbox, content-integrity"),
        ({"AUDIT_CONSUMER_ENABLED_JOBS": ""}, {}, "audit-compliance, audit-outbox, content-integrity, request-audit"),
    ],
)
def test_missing_effective_consumers_block_before_deployment(contract, tmp_path, monkeypatch, env, commands, missing):
    # 为 missing_effective_consumers_block_before_deployment 准备 (instance, snapshot, _) 场景数据
    instance, snapshot, _ = fixture_workers(tmp_path, monkeypatch, env, commands=commands)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 missing_effective_consumers_block_before_deployment 通过
    with pytest.raises(deploy.DeploymentError, match="Missing durable consumer jobs: " + missing):
        # 调用 instance.validate_worker_job_coverage 完成 test_missing_effective_consumers_block_before_deployment 此阶段的边界操作
        instance.validate_worker_job_coverage("upgrade", "1.12.10", snapshot)


# 验证 union_allows_explicit_worker_partition_without_expanding_lists 场景，使用独立测试输入和断言
def test_union_allows_explicit_worker_partition_without_expanding_lists(contract, tmp_path, monkeypatch):
    # 为 union_allows_explicit_worker_partition_without_expanding_lists 准备 (instance, snapshot, info) 场景数据
    instance, snapshot, info = fixture_workers(
        tmp_path, monkeypatch, {}, commands={"poller": " --jobs=gateway-recovery"}
    )
    # 为 union_allows_explicit_worker_partition_without_expanding_lists 准备 extra 场景数据
    extra = "custom-settlement.service"
    # 通过 instance.config[索引].append 维护 test_union_allows_explicit_worker_partition_without_expanding_lists 的阶段集合，使后续成员处…
    instance.config["poller_services"].append(extra)
    # 为 union_allows_explicit_worker_partition_without_expanding_lists 准备 instance.config['service_roles'][extra] 场景数据
    instance.config["service_roles"][extra] = "poller"
    # 为 union_allows_explicit_worker_partition_without_expanding_lists 准备 info[extra] 场景数据
    info[extra] = {"ExecStart": "/srv/python -m app.poller --jobs=gateway-settlement"}
    # 为 union_allows_explicit_worker_partition_without_expanding_lists 准备 snapshot[extra] 场景数据
    snapshot[extra] = {"active": True, "missing": False, "fingerprint": deploy.digest(deploy.encode(info[extra]))}
    # 为 union_allows_explicit_worker_partition_without_expanding_lists 准备 coverage 场景数据
    coverage = instance.validate_worker_job_coverage("upgrade", "1.12.10", snapshot)
    # 核对 coverage、extra 满足 union_allows_explicit_worker_partition_without_expanding_lists 的预期契约
    assert coverage[extra] == ["gateway-settlement"]
    # 核对 coverage 满足 union_allows_explicit_worker_partition_without_expanding_lists 的预期契约
    assert coverage["bustoken-poller.service"] == ["gateway-recovery"]
    # 为 union_allows_explicit_worker_partition_without_expanding_lists 准备 snapshot[extra]['active'] 场景数据
    snapshot[extra]["active"] = False
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 union_allows_explicit_worker_partition_without_expanding_lists 通过
    with pytest.raises(deploy.DeploymentError, match="gateway-settlement"):
        # 调用 instance.validate_worker_job_coverage 完成 test_union_allows_explicit_worker_partition_without_expanding_lis…
        instance.validate_worker_job_coverage("upgrade", "1.12.10", snapshot)


# 验证 unreviewed_systemd_selection_cannot_override_coverage 场景，使用独立测试输入和断言
@pytest.mark.parametrize("field", ["PassEnvironment", "UnsetEnvironment"])
def test_unreviewed_systemd_selection_cannot_override_coverage(contract, tmp_path, monkeypatch, field):
    # 为 unreviewed_systemd_selection_cannot_override_coverage 准备 (instance, snapshot, _) 场景数据
    instance, snapshot, _ = fixture_workers(tmp_path, monkeypatch, {})
    # 为 unreviewed_systemd_selection_cannot_override_coverage 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "systemctl", lambda *args: (field + "=POLLER_ENABLED_JOBS\n").encode())
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 unreviewed_systemd_selection_cannot_override_coverage 通过
    with pytest.raises(deploy.DeploymentError, match=field):
        # 调用 instance.validate_worker_job_coverage 完成 test_unreviewed_systemd_selection_cannot_override_coverage 此阶段的边界…
        instance.validate_worker_job_coverage("upgrade", "1.12.10", snapshot)


# 验证 fresh_generated_workers_use_target_defaults 场景，使用独立测试输入和断言
def test_fresh_generated_workers_use_target_defaults(contract, tmp_path, monkeypatch):
    # 为 fresh_generated_workers_use_target_defaults 准备 (instance, snapshot, _) 场景数据
    instance, snapshot, _ = fixture_workers(tmp_path, monkeypatch, {})
    # 为 fresh_generated_workers_use_target_defaults 准备 instance.config['create_services'] 场景数据
    instance.config["create_services"] = True
    # 逐轮处理 snapshot.values，使 test_fresh_generated_workers_use_target_defaults 按声明的范围推进
    for item in snapshot.values():
        # 通过 item.update 维护 test_fresh_generated_workers_use_target_defaults 的阶段集合，使后续成员处理基于最新状态
        item.update(active=False, missing=True, fingerprint=None)
    # 为 fresh_generated_workers_use_target_defaults 准备 coverage 场景数据
    coverage = instance.validate_worker_job_coverage("install", "1.12.10", snapshot)
    # 核对 job、jobs、contract、coverage.values 满足 fresh_generated_workers_use_target_defaults 的预期契约
    assert {job for jobs in coverage.values() for job in jobs} == contract["audit"] | contract["business"]


# 验证 role_ownership_and_invalid_wildcards_reject 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "role,env",
    [
        ("poller", {"POLLER_ENABLED_JOBS": "request-audit"}),
        ("audit-consumer", {"AUDIT_CONSUMER_ENABLED_JOBS": "gateway-settlement"}),
        ("poller", {"POLLER_ENABLED_JOBS": "*,gateway-settlement"}),
    ],
)
def test_role_ownership_and_invalid_wildcards_reject(contract, role, env):
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 role_ownership_and_invalid_wildcards_reject 通过
    with pytest.raises(deploy.DeploymentError):
        # 调用 deploy.effective_worker_jobs 完成 test_role_ownership_and_invalid_wildcards_reject 此阶段的边界操作
        deploy.effective_worker_jobs(role, env, None, contract, "custom.service")


# 验证 conflicting_case_spellings_are_not_guessed 场景，使用独立测试输入和断言
def test_conflicting_case_spellings_are_not_guessed(contract):
    # 为 conflicting_case_spellings_are_not_guessed 准备 env 场景数据
    env = {"POLLER_ENABLED_JOBS": "*", "poller_enabled_jobs": "gateway-recovery"}
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 conflicting_case_spellings_are_not_guessed 通过
    with pytest.raises(deploy.DeploymentError):
        # 调用 deploy.effective_worker_jobs 完成 test_conflicting_case_spellings_are_not_guessed 此阶段的边界操作
        deploy.effective_worker_jobs("poller", env, None, contract, "custom.service")


# 验证 worker_configuration_drift_during_review_is_rejected 场景，使用独立测试输入和断言
def test_worker_configuration_drift_during_review_is_rejected(contract, tmp_path, monkeypatch):
    # 为 worker_configuration_drift_during_review_is_rejected 准备 (instance, snapshot, info) 场景数据
    instance, snapshot, info = fixture_workers(tmp_path, monkeypatch, {})
    # 推进 info['bustoken-poller.service']['ExecStart'] 的累计状态，让后续判定包含本轮处理结果
    info["bustoken-poller.service"]["ExecStart"] += " --jobs=gateway-recovery"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 worker_configuration_drift_during_review_is_rejected 通过
    with pytest.raises(deploy.DeploymentError, match="Worker changed during coverage review"):
        # 调用 instance.validate_worker_job_coverage 完成 test_worker_configuration_drift_during_review_is_rejected 此阶段的边界操作
        instance.validate_worker_job_coverage("upgrade", "1.12.10", snapshot)


# 验证 lowercase_inline_override_cannot_bypass_review 场景，使用独立测试输入和断言
def test_lowercase_inline_override_cannot_bypass_review(contract, tmp_path, monkeypatch):
    # 为 lowercase_inline_override_cannot_bypass_review 准备 (instance, snapshot, info) 场景数据
    instance, snapshot, info = fixture_workers(tmp_path, monkeypatch, {})
    # 为 lowercase_inline_override_cannot_bypass_review 准备 name 场景数据
    name = "bustoken-poller.service"
    # 为 lowercase_inline_override_cannot_bypass_review 准备 info[name]['Environment'] 场景数据
    info[name]["Environment"] = "poller_enabled_jobs=gateway-recovery"
    # 为 lowercase_inline_override_cannot_bypass_review 准备 snapshot[name]['fingerprint'] 场景数据
    snapshot[name]["fingerprint"] = deploy.digest(deploy.encode(info[name]))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 lowercase_inline_override_cannot_bypass_review 通过
    with pytest.raises(deploy.DeploymentError, match="Inline worker selection"):
        # 调用 instance.validate_worker_job_coverage 完成 test_lowercase_inline_override_cannot_bypass_review 此阶段的边界操作
        instance.validate_worker_job_coverage("upgrade", "1.12.10", snapshot)


@pytest.mark.parametrize("role", ["poller", "audit-consumer"])
def test_worker_health_checks_cli_selected_jobs_even_when_environment_disables_them(
    contract, tmp_path, monkeypatch, capsys, role
):
    """Exercise the real CLI health path: failed configured work must fail deployment."""

    # 装配 asyncio 依赖，使 test_worker_health_checks_cli_selected_jobs_even_when_environment_disables_them 使用标准接口完成其职责
    import asyncio

    # 装配 AsyncMock 依赖，使 test_worker_health_checks_cli_selected_jobs_even_when_environment_disables_them 使用标准接口完成其职责
    from unittest.mock import AsyncMock

    # 装配 poller 依赖，使 test_worker_health_checks_cli_selected_jobs_even_when_environment_disables_them 使用标准接口完成其职责
    from app import poller

    # 复用真实实现 app.background，避免在本模块复制其规则
    from app.background import health, status

    # 复用真实实现 app.core.config，避免在本模块复制其规则
    from app.core.config import settings

    # 为 worker_health_checks_cli_selected_jobs_even_when_environment_disables_them 准备 env 场景数据
    env = {"POLLER_ENABLED_JOBS": "", "AUDIT_CONSUMER_ENABLED_JOBS": ""}
    # 为 worker_health_checks_cli_selected_jobs_even_when_environment_disables_them 准备 (instance, snapshot, info) 场景数据
    instance, snapshot, info = fixture_workers(
        tmp_path, monkeypatch, env, commands={"poller": " --jobs=*", "audit-consumer": " --jobs=*"}
    )
    # 核对 instance.validate_worker_job_coverage、snapshot 满足 worker_health_checks_cli_selected_jobs_even_when_environment…
    assert instance.validate_worker_job_coverage("upgrade", "1.12.10", snapshot)
    # 为 worker_health_checks_cli_selected_jobs_even_when_environment_disables_them 准备 selected 场景数据
    selected = "bustoken-" + role + ".service"
    # 为 worker_health_checks_cli_selected_jobs_even_when_environment_disables_them 准备 instance.config['poller_services'…
    instance.config["poller_services"] = [selected]
    # 为 worker_health_checks_cli_selected_jobs_even_when_environment_disables_them 准备 info[selected]['ActiveState'] 场景数据
    info[selected]["ActiveState"] = "active"
    # 逐轮处理 env.items，使 test_worker_health_checks_cli_selected_jobs_even_when_environment_disables_them 按声明的范围推进
    for key, value in env.items():
        # 为 worker_health_checks_cli_selected_jobs_even_when_environment_disables_them 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(settings, key, value)
    # 为 worker_health_checks_cli_selected_jobs_even_when_environment_disables_them 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(poller, "prepare_process", lambda _: None)
    # 为 worker_health_checks_cli_selected_jobs_even_when_environment_disables_them 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(type(settings), "validate_production_config", lambda _: None)

    # 定义异步函数 failed_jobs，接收 jobs
    async def failed_jobs(jobs, **kwargs):
        # 将 job.name、job.enabled、job.interval_seconds、jobs 交还调用方，作为 failed_jobs 的处理结果
        return {
            "checked_at": "2026-10-24T00:00:00Z",
            "jobs": [
                {
                    "name": job.name,
                    "enabled_here": job.enabled,
                    "state": "waiting",
                    "consecutive_failures": 99,
                    "configured_interval_seconds": job.interval_seconds,
                }
                for job in jobs
            ],
        }

    # 为 worker_health_checks_cli_selected_jobs_even_when_environment_disables_them 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(status, "read_job_status", failed_jobs)
    # 为 worker_health_checks_cli_selected_jobs_even_when_environment_disables_them 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(health, "read_job_status", failed_jobs)

    # 复用真实实现 app.utils，避免在本模块复制其规则
    from app.utils import redis_client

    # 为 worker_health_checks_cli_selected_jobs_even_when_environment_disables_them 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "close_redis", AsyncMock())

    # 定义函数 run_health，接收 args
    def run_health(args, **kwargs):
        # 为 run_health 准备 selected_jobs 场景数据
        selected_jobs = args[args.index("--jobs") + 1] if "--jobs" in args else None
        # 为 run_health 准备 code 场景数据
        code = asyncio.run(poller.async_main(health=True, enabled_jobs=selected_jobs, role=role))
        # 调用 deploy.require 完成 run_health 此阶段的边界操作
        deploy.require(code == 0, "worker health failed")

    # 为 worker_health_checks_cli_selected_jobs_even_when_environment_disables_them 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "app_command", run_health)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 worker_health_checks_cli_selected_jobs_even_when_environment_disables_them 通过
    with pytest.raises(deploy.DeploymentError, match="worker health failed"):
        # 调用 instance.worker_check 完成 test_worker_health_checks_cli_selected_jobs_even_when_environment_disables_them 此…
        instance.worker_check("--health")

    # 装配 json 依赖，使 test_worker_health_checks_cli_selected_jobs_even_when_environment_disables_them 使用标准接口完成其职责
    import json

    # 恢复 result 的结构化输入，后续逻辑只处理解析后的数据形状
    result = json.loads(capsys.readouterr().out)
    # 核对 result 满足 worker_health_checks_cli_selected_jobs_even_when_environment_disables_them 的预期契约
    assert result["healthy"] is False
    # 核对 result、all、job 满足 worker_health_checks_cli_selected_jobs_even_when_environment_disables_them 的预期契约
    assert result["jobs"] and all(job["reason"] == "repeated_failures" for job in result["jobs"])


# 验证 worker_probes_preserve_partition_denylist_and_environment_defaults 场景，使用独立测试输入和断言
def test_worker_probes_preserve_partition_denylist_and_environment_defaults(contract, tmp_path, monkeypatch):

    # 复用真实实现 app.background.registry，避免在本模块复制其规则
    from app.background.registry import get_jobs

    # 复用真实实现 app.core.config，避免在本模块复制其规则
    from app.core.config import settings

    # 为 worker_probes_preserve_partition_denylist_and_environment_defaults 准备 env 场景数据
    env = {"POLLER_ENABLED_JOBS": "gateway-recovery", "POLLER_DISABLED_JOBS": "exports"}
    # 为 worker_probes_preserve_partition_denylist_and_environment_defaults 准备 (instance, _snapshot, info) 场景数据
    instance, _snapshot, info = fixture_workers(tmp_path, monkeypatch, env)
    # 为 worker_probes_preserve_partition_denylist_and_environment_defaults 准备 extra 场景数据
    extra = "settlement.service"
    # 通过 instance.config[索引].append 维护 test_worker_probes_preserve_partition_denylist_and_environment_defaults 的阶段集合，使后…
    instance.config["poller_services"].append(extra)
    # 为 worker_probes_preserve_partition_denylist_and_environment_defaults 准备 instance.config['service_roles'][extra] 场…
    instance.config["service_roles"][extra] = "poller"
    # 为 worker_probes_preserve_partition_denylist_and_environment_defaults 准备 info[extra] 场景数据
    info[extra] = {"ExecStart": "/srv/python -m app.poller --jobs=gateway-settlement,exports"}
    # 逐轮处理 info.values，使 test_worker_probes_preserve_partition_denylist_and_environment_defaults 按声明的范围推进
    for value in info.values():
        # 为 worker_probes_preserve_partition_denylist_and_environment_defaults 准备 value['ActiveState'] 场景数据
        value["ActiveState"] = "active"
    # 保留 actual 的实际执行结果，供 worker_probes_preserve_partition_denylist_and_environment_defaults 核对行为
    actual = {}

    # 定义函数 run_check，接收 args
    def run_check(args, **kwargs):
        # 为 run_check 准备 role 场景数据
        role = "audit-consumer" if args[1] == "app.audit_consumer" else "poller"
        # 为 run_check 准备 update 场景数据
        update = {**contract["defaults"], **env}
        # 依据 args 区分处理路径，保证 run_check 只执行适用分支
        if "--jobs" in args:
            # 为 run_check 准备 prefix 场景数据
            prefix = "AUDIT_CONSUMER" if role == "audit-consumer" else "POLLER"
            # 为 run_check 准备 update[prefix + '_ENABLED_JOBS'] 场景数据
            update[prefix + "_ENABLED_JOBS"] = args[args.index("--jobs") + 1]
        # 按此处筛选与映射规则准备 actual[kwargs['label'].split()[0]]，限定后续处理的数据范围
        actual[kwargs["label"].split()[0]] = {
            job.name for job in get_jobs(settings.model_copy(update=update), role=role) if job.enabled
        }
        # 核对 args 满足 run_check 的预期契约
        assert args[-2:] == ["--startup-at", "2026-10-24T00:00:00Z"]

    # 为 worker_probes_preserve_partition_denylist_and_environment_defaults 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "app_command", run_check)
    # 调用 instance.worker_check 完成 test_worker_probes_preserve_partition_denylist_and_environment_defaults 此阶段的边界操作
    instance.worker_check("--health", startup_at="2026-10-24T00:00:00Z")
    # 核对 actual 满足 worker_probes_preserve_partition_denylist_and_environment_defaults 的预期契约
    assert actual["bustoken-poller.service"] == {"gateway-recovery"}
    # 核对 actual、extra 满足 worker_probes_preserve_partition_denylist_and_environment_defaults 的预期契约
    assert actual[extra] == {"gateway-settlement"}
    # 核对 actual、contract 满足 worker_probes_preserve_partition_denylist_and_environment_defaults 的预期契约
    assert actual["bustoken-audit-consumer.service"] == contract["audit"]


# 验证 worker_checks_honor_caller_scope_and_reject_expected_worker_exiting 场景，使用独立测试输入和断言
def test_worker_checks_honor_caller_scope_and_reject_expected_worker_exiting(tmp_path, monkeypatch):
    # 为 worker_checks_honor_caller_scope_and_reject_expected_worker_exiting 准备 (instance, snapshot, info) 场景数据
    instance, snapshot, info = fixture_workers(tmp_path, monkeypatch, {}, inactive=("poller",))
    # 按此处筛选与映射规则准备 active，限定后续处理的数据范围
    active = [name for name, item in snapshot.items() if item["active"]]
    # 逐轮处理 info.values，使 test_worker_checks_honor_caller_scope_and_reject_expected_worker_exiting 按声明的范围推进
    for value in info.values():
        # 为 worker_checks_honor_caller_scope_and_reject_expected_worker_exiting 准备 value['ActiveState'] 场景数据
        value["ActiveState"] = "inactive"
    # 为 worker_checks_honor_caller_scope_and_reject_expected_worker_exiting 准备 calls 场景数据
    calls = []
    # 为 worker_checks_honor_caller_scope_and_reject_expected_worker_exiting 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "app_command", lambda args, **kwargs: calls.append(kwargs["label"]))
    # 调用 instance.worker_check 完成 test_worker_checks_honor_caller_scope_and_reject_expected_worker_exiting 此阶段的边界操作
    instance.worker_check("--check", services=active)
    # 核对 calls 满足 worker_checks_honor_caller_scope_and_reject_expected_worker_exiting 的预期契约
    assert calls == ["bustoken-audit-consumer.service --check"]
    # 通过 calls.clear 维护 test_worker_checks_honor_caller_scope_and_reject_expected_worker_exiting 的阶段集合，使后续成员处理基于最新状态
    calls.clear()
    # 为 worker_checks_honor_caller_scope_and_reject_expected_worker_exiting 准备 info['bustoken-audit-consumer.service'][…
    info["bustoken-audit-consumer.service"]["ActiveState"] = "active"
    # 调用 instance.worker_check 完成 test_worker_checks_honor_caller_scope_and_reject_expected_worker_exiting 此阶段的边界操作
    instance.worker_check("--health", services=active)
    # 核对 calls 满足 worker_checks_honor_caller_scope_and_reject_expected_worker_exiting 的预期契约
    assert calls == ["bustoken-audit-consumer.service --health"]
    # 通过 calls.clear 维护 test_worker_checks_honor_caller_scope_and_reject_expected_worker_exiting 的阶段集合，使后续成员处理基于最新状态
    calls.clear()
    # 调用 instance.worker_check 完成 test_worker_checks_honor_caller_scope_and_reject_expected_worker_exiting 此阶段的边界操作
    instance.worker_check("--check")
    # 核对 calls 满足 worker_checks_honor_caller_scope_and_reject_expected_worker_exiting 的预期契约
    assert calls == ["bustoken-audit-consumer.service --check", "bustoken-poller.service --check"]
    # 为 worker_checks_honor_caller_scope_and_reject_expected_worker_exiting 准备 info['bustoken-audit-consumer.service'][…
    info["bustoken-audit-consumer.service"]["ActiveState"] = "failed"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 worker_checks_honor_caller_scope_and_reject_expected_worker_exiting 通过
    with pytest.raises(deploy.DeploymentError, match="Expected worker is not active"):
        # 调用 instance.worker_check 完成 test_worker_checks_honor_caller_scope_and_reject_expected_worker_exiting 此阶段的边界操作
        instance.worker_check("--health", services=active)
