"""Validate service rendering before Linux-specific systemd acceptance."""

# These tests exercise operator inputs and resource scope, not just template existence.
from pathlib import Path

# 装配 pytest 依赖，使 test_linux_services 使用标准接口完成其职责
import pytest

# 装配 linux_services 依赖，使 test_linux_services 使用标准接口完成其职责
from tools import linux_services


def test_memory_budget_and_unit_scope() -> None:
    """Hard limits cover all workers and OOM/crash handling is owned by systemd."""
    # The budget is an explicit test fixture, not a production sizing recommendation.
    unit = linux_services.render_unit(
        role="management",
        app_dir="/opt/bustoken/backend",
        python="/opt/bustoken/venv/bin/python",
        env_file="/etc/bustoken/service.env",
        user="bustoken",
        budget=linux_services.ServiceBudget(768, 1024),
        workers=2,
    )
    # 核对 unit 满足 memory_budget_and_unit_scope 的预期契约
    assert "MemoryMax=1024M" in unit and "--workers 2" in unit
    # 核对 unit 满足 memory_budget_and_unit_scope 的预期契约
    assert "Restart=on-failure" in unit and "OOMPolicy=kill" in unit
    # 核对 unit 满足 memory_budget_and_unit_scope 的预期契约
    assert "MemorySwapMax=0" in unit and "--host 127.0.0.1" in unit
    # 核对 unit 满足 memory_budget_and_unit_scope 的预期契约
    assert "--limit-concurrency" not in unit
    # 逐轮处理 此处限定的输入，使 test_memory_budget_and_unit_scope 按声明的范围推进
    for high, maximum in ((0, 1024), (1024, 1024), (2048, 1024)):
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 memory_budget_and_unit_scope 通过
        with pytest.raises(ValueError):
            # 调用 linux_services.ServiceBudget(…).validate 完成 test_memory_budget_and_unit_scope 此阶段的边界操作
            linux_services.ServiceBudget(high, maximum).validate()


@pytest.mark.parametrize("path", ["relative", "/opt/../etc", "/opt/bad\nExecStart=/bin/evil", "/opt/%n", "/opt/a b"])
def test_ambiguous_unit_paths_are_rejected(path: str) -> None:
    """Unit directives cannot be injected through operator-provided paths."""
    # Validation happens before any output directory is created.
    with pytest.raises(ValueError):
        # 调用 linux_services.linux_path 完成 test_ambiguous_unit_paths_are_rejected 此阶段的边界操作
        linux_services.linux_path(path)


def test_renderer_requires_host_headroom_and_refuses_overwrite(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Operator mistakes cannot silently overcommit host memory or replace reviewed units."""
    # Start with an intentionally overcommitted host, then render a valid fixture.
    output = tmp_path / "units"
    # 为 renderer_requires_host_headroom_and_refuses_overwrite 准备 args 场景数据
    args = [
        "linux_services",
        "--app-dir",
        "/opt/bustoken",
        "--python",
        "/opt/venv/bin/python",
        "--env-file",
        "/etc/bustoken/service.env",
        "--user",
        "bustoken",
        "--output",
        str(output),
        "--management-high-mib",
        "768",
        "--management-max-mib",
        "1024",
        "--poller-high-mib",
        "384",
        "--poller-max-mib",
        "512",
        "--host-mib",
        "2048",
        "--reserved-mib",
        "1024",
    ]
    # 逐轮处理 此处限定的输入，使 test_renderer_requires_host_headroom_and_refuses_overwrite 按声明的范围推进
    for role in ("gateway", "audit", "audit-consumer"):
        # 通过 args.extend 维护 test_renderer_requires_host_headroom_and_refuses_overwrite 的阶段集合，使后续成员处理基于最新状态
        args.extend([f"--{role}-high-mib", "128", f"--{role}-max-mib", "256"])
    # 为 renderer_requires_host_headroom_and_refuses_overwrite 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr("sys.argv", args)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 renderer_requires_host_headroom_and_refuses_overwrite 通过
    with pytest.raises(SystemExit):
        # 调用 linux_services.main 完成 test_renderer_requires_host_headroom_and_refuses_overwrite 此阶段的边界操作
        linux_services.main()
    # 核对 output.exists 满足 renderer_requires_host_headroom_and_refuses_overwrite 的预期契约
    assert not output.exists()
    # 为 renderer_requires_host_headroom_and_refuses_overwrite 准备 args[args.index('--host-mib') + 1] 场景数据
    args[args.index("--host-mib") + 1] = "4096"
    # 核对 linux_services.main 满足 renderer_requires_host_headroom_and_refuses_overwrite 的预期契约
    assert linux_services.main() == 0
    # HTTP roles default to one worker each; background roles do not start HTTP workers.
    assert "--workers 1 " in (output / "bustoken-management.service").read_text(encoding="utf-8")
    # 核对 BinOp.read_text、output 满足 renderer_requires_host_headroom_and_refuses_overwrite 的预期契约
    assert "--workers" not in (output / "bustoken-poller.service").read_text(encoding="utf-8")
    # 核对 sorted、p.name、output.iterdir 满足 renderer_requires_host_headroom_and_refuses_overwrite 的预期契约
    assert sorted(p.name for p in output.iterdir()) == [
        "budget.json",
        "bustoken-audit-consumer.service",
        "bustoken-audit.service",
        "bustoken-gateway.service",
        "bustoken-management.service",
        "bustoken-poller.service",
    ]
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 renderer_requires_host_headroom_and_refuses_overwrite 通过
    with pytest.raises(SystemExit):
        # 调用 linux_services.main 完成 test_renderer_requires_host_headroom_and_refuses_overwrite 此阶段的边界操作
        linux_services.main()


@pytest.mark.parametrize(
    "name,maximum,swap,allowed",
    [
        ("bustoken-api.service", "536870912", "0", False),
        ("bustoken-r05-production.service", "536870912", "0", False),
        ("bustoken-r05-" + "a" * 32 + ".service", "max", "0", False),
        ("bustoken-r05-" + "a" * 32 + ".service", "1073741824", "0", False),
        ("bustoken-r05-" + "a" * 32 + ".service", "536870912", "1024", False),
        ("bustoken-r05-" + "a" * 32 + ".service", "536870912", "0", True),
    ],
)
def test_oom_fixture_refuses_unsafe_cgroups(
    name: str,
    maximum: str,
    swap: str,
    allowed: bool,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The OOM helper refuses production names and absent/excessive hard limits before allocating."""

    # Redirect procfs/cgroup reads to disposable plain files; this test never allocates memory pressure.
    from test.support import r05_recovery_process as recovery

    # 为 oom_fixture_refuses_unsafe_cgroups 准备 root 场景数据
    root = tmp_path / "cgroup"
    # 为 oom_fixture_refuses_unsafe_cgroups 准备 group 场景数据
    group = root / name
    # 调用 group.mkdir 完成 test_oom_fixture_refuses_unsafe_cgroups 此阶段的边界操作
    group.mkdir(parents=True)
    # 通过 BinOp.write_text 交付 test_oom_fixture_refuses_unsafe_cgroups 的输出，使调用方或后续步骤取得结果
    (group / "memory.max").write_text(maximum, encoding="ascii")
    # 通过 BinOp.write_text 交付 test_oom_fixture_refuses_unsafe_cgroups 的输出，使调用方或后续步骤取得结果
    (group / "memory.swap.max").write_text(swap, encoding="ascii")
    # 为 oom_fixture_refuses_unsafe_cgroups 准备 proc 场景数据
    proc = tmp_path / "proc-cgroup"
    # 通过 proc.write_text 交付 test_oom_fixture_refuses_unsafe_cgroups 的输出，使调用方或后续步骤取得结果
    proc.write_text("0::/" + name + "\n", encoding="ascii")

    def mapped_path(value: str) -> Path:
        """Map only the two fixed kernel paths the guard may read."""
        # 将 proc、root、value 交还调用方，作为 mapped_path 的处理结果
        return proc if value == "/proc/self/cgroup" else root

    # 为 oom_fixture_refuses_unsafe_cgroups 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(recovery.sys, "platform", "linux")
    # 为 oom_fixture_refuses_unsafe_cgroups 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(recovery, "Path", mapped_path)
    # A legitimate bounded random service must pass without causing allocation during this check.
    if allowed:
        # 核对 group、recovery.cgroup_directory 满足 oom_fixture_refuses_unsafe_cgroups 的预期契约
        assert recovery.cgroup_directory() == group
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 oom_fixture_refuses_unsafe_cgroups 通过
        with pytest.raises(RuntimeError):
            # 调用 recovery.cgroup_directory 完成 test_oom_fixture_refuses_unsafe_cgroups 此阶段的边界操作
            recovery.cgroup_directory()


# 验证 retired_api_role_cannot_render_a_unit 场景，使用独立测试输入和断言
def test_retired_api_role_cannot_render_a_unit() -> None:
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 retired_api_role_cannot_render_a_unit 通过
    with pytest.raises(ValueError, match="invalid service role"):
        # 调用 linux_services.render_unit 完成 test_retired_api_role_cannot_render_a_unit 此阶段的边界操作
        linux_services.render_unit(role="api", app_dir="/opt/bustoken", python="/usr/bin/python3.12",
                                   env_file="/etc/bustoken/service.env", user="bustoken",
                                   budget=linux_services.ServiceBudget(256, 512))
