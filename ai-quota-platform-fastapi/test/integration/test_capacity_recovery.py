"""R05 real process loss/replay and opt-in Linux cgroup OOM supervision acceptance."""

# The shared fixture owns a random MySQL schema; no production service is signalled or restarted.
from __future__ import annotations

# 装配 asyncio 依赖，使 test_capacity_recovery 使用标准接口完成其职责
import asyncio

# 装配 json 依赖，使 test_capacity_recovery 使用标准接口完成其职责
import json

# 装配 os 依赖，使 test_capacity_recovery 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_capacity_recovery 使用标准接口完成其职责
from pathlib import Path

# 装配 subprocess 依赖，使 test_capacity_recovery 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 test_capacity_recovery 使用标准接口完成其职责
import sys

# 装配 AsyncMock 依赖，使 test_capacity_recovery 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 uuid 依赖，使 test_capacity_recovery 使用标准接口完成其职责
import uuid

# 装配 pytest 依赖，使 test_capacity_recovery 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.background，避免在本模块复制其规则
from app.background import resources as background_resources

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import Settings, settings

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import settlement_schema as settlement_schema

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import schema_snapshot


async def wait_for_file(path: Path, process: subprocess.Popen[str], log: Path) -> None:
    """Bound fixture startup and report child failure instead of hanging the test."""
    # Only check the process owned by this test; unrelated application processes are untouched.
    async with asyncio.timeout(60):
        # 逐轮处理 path.exists，使 wait_for_file 按声明的范围推进
        while not path.exists():
            # 核对 process.poll 满足 wait_for_file 的预期契约
            assert process.poll() is None, log.read_text(encoding="utf-8")
            # 等待 asyncio.sleep 完成 wait_for_file 此阶段的边界操作
            await asyncio.sleep(0.05)


@pytest.mark.integration
async def test_real_process_death_then_idempotent_recovery(settlement_schema: str, tmp_path: Path) -> None:
    """Kill after durable financial commit, then recover/replay in two fresh interpreters."""
    # DB credentials stay in the inherited environment/.env, never command-line arguments.
    root = Path(__file__).resolve().parents[2]
    # 为 real_process_death_then_idempotent_recovery 准备 (marker, log_path) 场景数据
    marker, log_path = tmp_path / "prepared.json", tmp_path / "process.log"
    # 为 real_process_death_then_idempotent_recovery 准备 command 场景数据
    command = [
        sys.executable,
        "-m",
        "test.support.r05_recovery_process",
        "--schema",
        settlement_schema,
        "--marker",
        str(marker),
    ]
    # 把资源使用限定在 log_path.open('w', encoding='utf-8') 内，退出时交还上下文管理器收尾
    with log_path.open("w", encoding="utf-8") as log:
        # 为 real_process_death_then_idempotent_recovery 准备 process 场景数据
        process = subprocess.Popen(command, cwd=root, stdout=log, stderr=subprocess.STDOUT, text=True)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 wait_for_file 完成 test_real_process_death_then_idempotent_recovery 此阶段的边界操作
            await wait_for_file(marker, process, log_path)
            # 恢复 original 的结构化输入，后续逻辑只处理解析后的数据形状
            original = json.loads(marker.read_text(encoding="utf-8"))
            # 完成 process.kill 的资源收尾，避免 test_real_process_death_then_idempotent_recovery 结束后继续占用该资源
            process.kill()
            # 等待 asyncio.to_thread 完成 test_real_process_death_then_idempotent_recovery 此阶段的边界操作
            await asyncio.to_thread(process.wait, timeout=10)
            # 核对 process.returncode 满足 real_process_death_then_idempotent_recovery 的预期契约
            assert process.returncode != 0
            # Both fresh processes assert single financial/outbox/supply facts after repeated worker passes.
            for _ in range(2):
                # 保存 result 的本次读取快照，后续校验以同一份输入为准
                result = await asyncio.to_thread(
                    subprocess.run, command, cwd=root, stdout=log, stderr=subprocess.STDOUT, timeout=60
                )
                # 核对 result.returncode 满足 real_process_death_then_idempotent_recovery 的预期契约
                assert result.returncode == 0, log_path.read_text(encoding="utf-8")
                # 恢复 report 的结构化输入，后续逻辑只处理解析后的数据形状
                report = json.loads(marker.with_suffix(".result.json").read_text(encoding="utf-8"))
                # 核对 report、original 满足 real_process_death_then_idempotent_recovery 的预期契约
                assert report["status"] == "accounted_once" and report["recovered_pid"] != original["original_pid"]
                # 核对 report 满足 real_process_death_then_idempotent_recovery 的预期契约
                assert report["original_role"] == "gateway" and report["recovered_role"] == "poller"
            # 调用 BinOp.mkdir 完成 test_real_process_death_then_idempotent_recovery 此阶段的边界操作
            (root / "var").mkdir(exist_ok=True)
            # 通过 BinOp.write_text 交付 test_real_process_death_then_idempotent_recovery 的输出，使调用方或后续步骤取得结果
            (root / "var/r05-process-recovery.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 依据 process.poll 区分处理路径，保证 test_real_process_death_then_idempotent_recovery 只执行适用分支
            if process.poll() is None:
                # 完成 process.kill 的资源收尾，避免 test_real_process_death_then_idempotent_recovery 结束后继续占用该资源
                process.kill()
                # 等待 asyncio.to_thread 完成 test_real_process_death_then_idempotent_recovery 此阶段的边界操作
                await asyncio.to_thread(process.wait, timeout=10)


@pytest.mark.integration
async def test_backlog_sample_is_read_only(settlement_schema: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Use real MySQL field types and compare the whole scratch database before/after sampling."""
    # Keep health deterministic here; R04 already exercises its real shared-state queries separately.
    engine = _account_engine(settlement_schema)
    # 为 backlog_sample_is_read_only 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(background_resources, "async_session", async_sessionmaker(engine, expire_on_commit=False))
    # 为 backlog_sample_is_read_only 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(background_resources, "read_poller_health", AsyncMock(return_value={"healthy": True}))
    # 保存 before 的本次读取快照，后续校验以同一份输入为准
    before = await asyncio.to_thread(schema_snapshot, settlement_schema)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 asyncio.timeout(5) 内，退出时交还上下文管理器收尾
        async with asyncio.timeout(5):
            # 为 backlog_sample_is_read_only 准备 sample 场景数据
            sample = await background_resources.read_background_resources((), Settings(_env_file=None, DEBUG=True))
        # 核对 sample 满足 backlog_sample_is_read_only 的预期契约
        assert sample["status"] == "available"
        # 核对 set、sample 满足 backlog_sample_is_read_only 的预期契约
        assert set(sample["queues"]) == {"gateway_unfinished", "outbox_due"}
        # 核对 all、item、isinstance、bool、sample[索引].values 满足 backlog_sample_is_read_only 的预期契约
        assert all(item["count"] >= 0 and isinstance(item["count_capped"], bool) for item in sample["queues"].values())
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_backlog_sample_is_read_only 结束后继续占用该资源
        await engine.dispose()
    # 核对 before、asyncio.to_thread、schema_snapshot、settlement_schema 满足 backlog_sample_is_read_only 的预期契约
    assert await asyncio.to_thread(schema_snapshot, settlement_schema) == before


def systemctl(*arguments: str) -> subprocess.CompletedProcess[str]:
    """Execute only explicit systemd arguments with a bounded command timeout."""
    # No shell interpolation, sudo prompt or inherited arbitrary service name is used.
    return subprocess.run(["systemctl", *arguments], capture_output=True, text=True, timeout=15, check=False)


@pytest.mark.integration
@pytest.mark.skipif(
    not sys.platform.startswith("linux") or os.environ.get("BUSTOKEN_R05_SYSTEMD_OOM") != "1",
    reason="requires opt-in isolated Linux systemd/cgroup-v2 host; portable kill is not OOM evidence",
)
async def test_linux_oom_restart_preserves_single_settlement(settlement_schema: str, tmp_path: Path) -> None:
    """Require a real kernel OOM result, automatic restart and idempotent durable recovery."""
    # Operators must intentionally opt in on a test host with sufficient free physical memory.
    assert os.geteuid() == 0, "run the isolated acceptance suite with system systemd privileges"
    # 核对 Path(…).exists、Path 满足 linux_oom_restart_preserves_single_settlement 的预期契约
    assert Path("/sys/fs/cgroup/cgroup.controllers").exists()
    # 为 linux_oom_restart_preserves_single_settlement 准备 available_kib 场景数据
    available_kib = next(
        int(line.split()[1])
        for line in Path("/proc/meminfo").read_text().splitlines()
        if line.startswith("MemAvailable:")
    )
    # 核对 available_kib 满足 linux_oom_restart_preserves_single_settlement 的预期契约
    assert available_kib > 2 * 1024 * 1024, "retain at least 2 GiB available before the 512 MiB fixture"
    # 为 linux_oom_restart_preserves_single_settlement 准备 root 场景数据
    root = Path(__file__).resolve().parents[2]
    # 为 linux_oom_restart_preserves_single_settlement 准备 unit 场景数据
    unit = "bustoken-r05-" + uuid.uuid4().hex + ".service"
    # 为 linux_oom_restart_preserves_single_settlement 准备 marker 场景数据
    marker = tmp_path / "prepared.json"
    # A private environment file passes test DB credentials without exposing them in process arguments.
    env_path = tmp_path / "fixture.env"
    # 按此处筛选与映射规则准备 values，限定后续处理的数据范围
    values = {
        key: str(getattr(settings, key))
        for key in (
            "MYSQL_HOST",
            "MYSQL_PORT",
            "MYSQL_USER",
            "MYSQL_PASSWORD",
            "MYSQL_DB",
        )
    }
    # 核对 all、value、values.values、character、ord 满足 linux_oom_restart_preserves_single_settlement 的预期契约
    assert all(all(ord(character) >= 32 and ord(character) != 127 for character in value) for value in values.values())
    # 通过 env_path.write_text 交付 test_linux_oom_restart_preserves_single_settlement 的输出，使调用方或后续步骤取得结果
    env_path.write_text(
        "\n".join(key + "=" + json.dumps(value, ensure_ascii=False) for key, value in values.items()) + "\n",
        encoding="utf-8",
    )
    # 调用 env_path.chmod 完成 test_linux_oom_restart_preserves_single_settlement 此阶段的边界操作
    env_path.chmod(0o600)
    # 为 linux_oom_restart_preserves_single_settlement 准备 command 场景数据
    command = [
        "systemd-run",
        "--unit",
        unit,
        "--service-type=exec",
        "--property=Restart=on-failure",
        "--property=RestartSec=5",
        "--property=OOMPolicy=kill",
        "--property=KillMode=control-group",
        "--property=MemoryAccounting=true",
        "--property=MemoryHigh=448M",
        "--property=MemoryMax=512M",
        "--property=MemorySwapMax=0",
        "--property=StartLimitIntervalSec=300",
        "--property=StartLimitBurst=3",
        "--property=RemainAfterExit=yes",
        "--property=TimeoutStopSec=10",
        "--property=WorkingDirectory=" + str(root),
        "--property=EnvironmentFile=" + str(env_path),
        sys.executable,
        "-m",
        "test.support.r05_recovery_process",
        "--schema",
        settlement_schema,
        "--marker",
        str(marker),
        "--oom",
    ]
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 保存 launched 的本次读取快照，后续校验以同一份输入为准
        launched = await asyncio.to_thread(subprocess.run, command, capture_output=True, text=True, timeout=20)
        # 核对 launched.returncode 满足 linux_oom_restart_preserves_single_settlement 的预期契约
        assert launched.returncode == 0, launched.stderr
        # 把资源使用限定在 asyncio.timeout(180) 内，退出时交还上下文管理器收尾
        async with asyncio.timeout(180):
            # 逐轮处理 marker.with_suffix(…).exists、marker.with_suffix，使 test_linux_oom_restart_preserves_single_settlement…
            while not marker.with_suffix(".result.json").exists():
                # 保存 state 的本次读取快照，后续校验以同一份输入为准
                state = await asyncio.to_thread(systemctl, "show", unit, "--property=ActiveState", "--value")
                # 核对 state.stdout.strip 满足 linux_oom_restart_preserves_single_settlement 的预期契约
                assert state.stdout.strip() != "failed", "isolated service failed; inspect its retained journal"
                # 等待 asyncio.sleep 完成 test_linux_oom_restart_preserves_single_settlement 此阶段的边界操作
                await asyncio.sleep(0.2)
        # 恢复 report 的结构化输入，后续逻辑只处理解析后的数据形状
        report = json.loads(marker.with_suffix(".result.json").read_text(encoding="utf-8"))
        # 保存 restarted 的本次读取快照，后续校验以同一份输入为准
        restarted = await asyncio.to_thread(systemctl, "show", unit, "--property=NRestarts", "--value")
        # 核对 int、report、restarted.stdout.strip 满足 linux_oom_restart_preserves_single_settlement 的预期契约
        assert int(restarted.stdout.strip()) >= 1 and report["recovered_pid"] != report["original_pid"]
        # A SIGKILL, Python MemoryError or nonzero exit is insufficient: require the manager's OOM result.
        journal = await asyncio.to_thread(
            subprocess.run,
            ["journalctl", "-u", unit, "--no-pager", "-o", "cat"],
            capture_output=True,
            text=True,
            timeout=20,
        )
        # 核对 journal.stdout.lower 满足 linux_oom_restart_preserves_single_settlement 的预期契约
        assert "oom-kill" in journal.stdout.lower()
        # 通过 report.update 维护 test_linux_oom_restart_preserves_single_settlement 的阶段集合，使后续成员处理基于最新状态
        report.update(unit=unit, automatic_restarts=int(restarted.stdout.strip()), oom_result_confirmed=True)
        # 通过 BinOp.write_text 交付 test_linux_oom_restart_preserves_single_settlement 的输出，使调用方或后续步骤取得结果
        (root / "var/r05-linux-oom.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Clean only the random unit and private credentials created by this test, even after failed assertions.
        await asyncio.to_thread(systemctl, "stop", unit)
        # 等待 asyncio.to_thread 完成 test_linux_oom_restart_preserves_single_settlement 此阶段的边界操作
        await asyncio.to_thread(systemctl, "reset-failed", unit)
        # 调用 env_path.unlink 完成 test_linux_oom_restart_preserves_single_settlement 此阶段的边界操作
        env_path.unlink(missing_ok=True)
