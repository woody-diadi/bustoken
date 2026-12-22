"""Portable service isolation and GitHub release evidence regression tests."""

# 装配 Iterator 依赖，使 test_github_actions 使用标准接口完成其职责
from collections.abc import Iterator

# 装配 contextmanager 依赖，使 test_github_actions 使用标准接口完成其职责
from contextlib import contextmanager

# 装配 json 依赖，使 test_github_actions 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_github_actions 使用标准接口完成其职责
from pathlib import Path

# 装配 secrets 依赖，使 test_github_actions 使用标准接口完成其职责
import secrets

# 装配 SimpleNamespace 依赖，使 test_github_actions 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_github_actions 使用标准接口完成其职责
from typing import Any

# 装配 pytest 依赖，使 test_github_actions 使用标准接口完成其职责
import pytest

# 解析 CI 生成的 URL，并用真实异步驱动验证依赖可用性而不建立连接。
from sqlalchemy.engine import make_url

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import create_async_engine

# 装配 github_actions 依赖，使 test_github_actions 使用标准接口完成其职责
from ci import github_actions

# 复用真实实现 test.support.recovery_mysql，避免在本模块复制其规则
from test.support.recovery_mysql import local_socket_options

# 装配 release_check 依赖，使 test_github_actions 使用标准接口完成其职责
from tools import release_check


@pytest.mark.parametrize("platform", ["linux", "darwin"])
def test_posix_mysql_socket_and_pid_are_owned(tmp_path: Path, platform: str) -> None:
    """Two instances must never contend for the system MySQL socket or PID."""
    # 不同实例的所有 Unix 路径都落入各自的临时数据目录。
    first = local_socket_options(tmp_path / "one", platform=platform)
    # 为 posix_mysql_socket_and_pid_are_owned 准备 second 场景数据
    second = local_socket_options(tmp_path / "two", platform=platform)
    # 核对 set、first、second 满足 posix_mysql_socket_and_pid_are_owned 的预期契约
    assert not set(first) & set(second)
    # 逐轮处理 first，使 test_posix_mysql_socket_and_pid_are_owned 按声明的范围推进
    for option in first:
        # 核对 Path(…).parent、tmp_path、Path、option.split 满足 posix_mysql_socket_and_pid_are_owned 的预期契约
        assert Path(option.split("=", 1)[1]).parent == tmp_path / "one"
    # 核对 option、first、option.split 满足 posix_mysql_socket_and_pid_are_owned 的预期契约
    assert {option.split("=", 1)[0] for option in first} == {"--socket", "--pid-file"}


def test_windows_mysql_keeps_existing_process_options(tmp_path: Path) -> None:
    """Native Windows development remains compatible without a Windows CI job."""
    # 开发机继续使用原生 TCP 连接，不传入 Unix 专用路径。
    assert local_socket_options(tmp_path, platform="win32") == []


@pytest.mark.parametrize(
    ("platform", "enabled", "expected"),
    [
        ("linux", False, {release_check.SYSTEMD_OOM_TEST}),
        ("linux", True, set()),
        ("win32", False, {release_check.SYSTEMD_OOM_TEST, release_check.POSIX_PERMISSION_TEST}),
    ],
)
def test_only_explicit_platform_exercises_may_skip(platform: str, enabled: bool, expected: set[str]) -> None:
    """Ubuntu runs permission tests and cannot hide an explicitly enabled OOM failure."""
    # 启用真实环境演练后，其跳过也要重新变成完整检查失败。
    assert release_check.allowed_test_skips(platform=platform, systemd_oom=enabled) == expected


@pytest.mark.parametrize("identifier", [release_check.POSIX_PERMISSION_TEST, "test.integration.mysql_missing"])
def test_ubuntu_junit_rejects_other_skips(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, identifier: str) -> None:
    """A missing Ubuntu prerequisite is not covered by the deferred real-host exercise."""
    # 读取真实 JUnit 结构，确认允许列表不会宽泛放过其他用例。
    monkeypatch.setattr(release_check, "allowed_test_skips", lambda: {release_check.SYSTEMD_OOM_TEST})
    # 为 ubuntu_junit_rejects_other_skips 准备 (classname, name) 场景数据
    classname, name = identifier.rsplit(".", 1)
    # 为 ubuntu_junit_rejects_other_skips 准备 path 场景数据
    path = tmp_path / "backend.xml"
    # 通过 path.write_text 交付 test_ubuntu_junit_rejects_other_skips 的输出，使调用方或后续步骤取得结果
    path.write_text(f"<testsuite><testcase classname='{classname}' name='{name}'><skipped/></testcase></testsuite>")
    # 为 ubuntu_junit_rejects_other_skips 准备 outcome 场景数据
    outcome = release_check.test_outcome(path)
    # 核对 outcome 满足 ubuntu_junit_rejects_other_skips 的预期契约
    assert not outcome["valid"]
    # 核对 identifier、outcome 满足 ubuntu_junit_rejects_other_skips 的预期契约
    assert outcome["unexpected_skips"][0]["id"] == identifier


def test_public_summary_excludes_log_paths_reasons_and_credentials() -> None:
    """Only aggregate result fields can leave the ephemeral runner."""
    # 故意在内部证据的多个字段放入标记，确认公开白名单不复制它们。
    private = "synthetic-private-detail"
    # 为 public_summary_excludes_log_paths_reasons_and_credentials 准备 report 场景数据
    report = {
        "full_validation_passed": True,
        "candidate": {"head": "a" * 40, "files": {"source": private}},
        "checks": [{"name": "backend", "exit_code": 0, "seconds": 2, "log": private}],
        "tests": {"tests": 2, "passed": 1, "failures": 0, "skipped": [{"id": "deferred", "reason": private}]},
        "error": private,
        "environment": {"password": private},
    }
    # 为 public_summary_excludes_log_paths_reasons_and_credentials 准备 summary 场景数据
    summary = github_actions.public_summary(report, 0)
    # 核对 summary 满足 public_summary_excludes_log_paths_reasons_and_credentials 的预期契约
    assert summary["passed"]
    # 核对 summary 满足 public_summary_excludes_log_paths_reasons_and_credentials 的预期契约
    assert summary["skipped_tests"] == ["deferred"]
    # 核对 private、json.dumps、summary 满足 public_summary_excludes_log_paths_reasons_and_credentials 的预期契约
    assert private not in json.dumps(summary)
    # 核对 github_actions.public_summary、report 满足 public_summary_excludes_log_paths_reasons_and_credentials 的预期契约
    assert not github_actions.public_summary(report, 1)["passed"]
    # 核对 github_actions.public_summary 满足 public_summary_excludes_log_paths_reasons_and_credentials 的预期契约
    assert not github_actions.public_summary({}, 0)["passed"]


@pytest.mark.parametrize(
    "fault", ["none", "mysql", "redis", "command", "missing-report", "failed-gate", "cleanup", "non-loopback"]
)
def test_ci_owns_services_and_fails_closed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """Startup, test, evidence and shutdown failures all reject the CI candidate."""
    # CI 平台边界可替换，实际数据库进程由另组集成测试覆盖。
    monkeypatch.setattr(github_actions.sys, "platform", "linux")
    # 为 ci_owns_services_and_fails_closed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    # 为 ci_owns_services_and_fails_closed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setenv("RUNNER_ENVIRONMENT", "github-hosted")
    # 为 ci_owns_services_and_fails_closed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setenv("MYSQL_HOST", "deployment-must-not-be-used")
    # 为 ci_owns_services_and_fails_closed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setenv("REDIS_HOST", "deployment-must-not-be-used")
    # 为 ci_owns_services_and_fails_closed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setenv("BUSTOKEN_R05_SYSTEMD_OOM", "1")
    # 为 ci_owns_services_and_fails_closed 准备 step_summary 场景数据
    step_summary = tmp_path / "step.md"
    # 为 ci_owns_services_and_fails_closed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(step_summary))
    # 为 ci_owns_services_and_fails_closed 准备 events 场景数据
    events: list[str] = []
    # 口令按次生成，测试代码也不增加需要豁免的硬编码凭据。
    private_password = secrets.token_urlsafe(24)

    # 定义函数 database，接收 _password_env
    @contextmanager
    def database(_password_env: str) -> Iterator[SimpleNamespace]:
        # 服务未成功创建也进入清理分支，模拟共享上下文的 finally 行为。
        events.append("mysql-start")
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 用 fault 守住此处前置约束，不满足合法路径时立即拒绝继续
            if fault == "mysql":
                # 终止 database 此条失败路径，将异常交给调用方决定后续处理
                raise RuntimeError("synthetic private startup detail")
            # 错误目标必须在任何测试命令运行前被拒绝，不能退回业务数据库。
            host = "deployment-must-not-be-used" if fault == "non-loopback" else "127.0.0.1"
            # 向调用方逐项交付 SimpleNamespace(host=host, port=12345, user='root')
            yield SimpleNamespace(host=host, port=12345, user="root")
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 通过 events.append 维护 database 的阶段集合，使后续成员处理基于最新状态
            events.append("mysql-stop")
            # 用 fault 守住此处前置约束，不满足合法路径时立即拒绝继续
            if fault == "cleanup":
                # 终止 database 此条失败路径，将异常交给调用方决定后续处理
                raise RuntimeError("synthetic private cleanup detail")

    # 定义函数 cache，封装此处处理步骤
    @contextmanager
    def cache() -> Iterator[SimpleNamespace]:
        # Redis 初始化失败时，外层 MySQL 仍必须释放。
        events.append("redis-start")
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 用 fault 守住此处前置约束，不满足合法路径时立即拒绝继续
            if fault == "redis":
                # 终止 cache 此条失败路径，将异常交给调用方决定后续处理
                raise RuntimeError("synthetic private startup detail")
            # 向调用方逐项交付 SimpleNamespace(port=23456, password=private_password)
            yield SimpleNamespace(port=23456, password=private_password)
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 通过 events.append 维护 cache 的阶段集合，使后续成员处理基于最新状态
            events.append("redis-stop")

    # 保留 output 的实际执行结果，供 ci_owns_services_and_fails_closed 核对行为
    output = tmp_path / "release"

    # 定义函数 command，接收 args
    def command(args: list[str], **kwargs: Any) -> SimpleNamespace:
        # 完整门禁只收到隔离服务的端口和口令，且要求干净候选。
        events.append("command")
        # 为 command 准备 env 场景数据
        env = kwargs["env"]
        # 核对 env 满足 command 的预期契约
        assert env["MYSQL_HOST"] == env["REDIS_HOST"] == "127.0.0.1"
        # 核对 env 满足 command 的预期契约
        assert env["MYSQL_PORT"] == "12345" and env["REDIS_PORT"] == "23456"
        # 核对 private_password、env 满足 command 的预期契约
        assert env["REDIS_PASSWORD"] == private_password
        # 核对 env 满足 command 的预期契约
        assert env["BUSTOKEN_R05_SYSTEMD_OOM"] == "0"
        # 需要显式 opt-in 的测试只获得当前受控实例，且 URL 不携带部署口令。
        assert env["RUN_MYSQL_CLEANUP_TESTS"] == "1"
        # 为 command 准备 cap_url 场景数据
        cap_url = make_url(env["PY11_CAP_BATCH_MYSQL_URL"])
        # 引擎构造会导入锁定驱动，缺失依赖必须在本地单测失败，而非等到真实 MySQL 夹具。
        engine = create_async_engine(cap_url)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 只验证异步方言，不打开连接或执行数据库操作。
            assert engine.dialect.driver == "aiomysql" and engine.dialect.is_async
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 空连接池可同步释放；该测试始终不访问任何 MySQL 实例。
            engine.sync_engine.dispose()
        # 核对 cap_url.drivername、cap_url.host、cap_url.port、cap_url.username 满足 command 的预期契约
        assert (cap_url.drivername, cap_url.host, cap_url.port, cap_url.username) == (
            "mysql+aiomysql",
            "127.0.0.1",
            12345,
            "root",
        )
        # 核对 cap_url.password、cap_url.database 满足 command 的预期契约
        assert cap_url.password is None and cap_url.database is None
        # All opt-in regressions must use the owned instance instead of skipping in CI.
        for variable in ("PY0204_MYSQL_URL", "PY11_LOCAL_LIST_MYSQL_URL", "PY11_ROUTING_MYSQL_URL"):
            # 核对 cap_url、make_url、env、variable 满足 command 的预期契约
            assert make_url(env[variable]) == cap_url
        # 核对 args 满足 command 的预期契约
        assert "--require-clean" in args and "--quick" not in args
        # 用 fault 守住此处前置约束，不满足合法路径时立即拒绝继续
        if fault == "command":
            # 终止 command 此条失败路径，将异常交给调用方决定后续处理
            raise OSError("synthetic private subprocess detail")
        # 依据 fault 区分处理路径，保证 command 只执行适用分支
        if fault != "missing-report":
            # 调用 output.mkdir 完成 command 此阶段的边界操作
            output.mkdir()
            # 通过 BinOp.write_text 交付 command 的输出，使调用方或后续步骤取得结果
            (output / "manifest.json").write_text(json.dumps({"full_validation_passed": fault != "failed-gate"}))
        # 将 SimpleNamespace 交还调用方，作为 command 的处理结果
        return SimpleNamespace(returncode=0)

    # 为 ci_owns_services_and_fails_closed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(github_actions, "owned_mysql", database)
    # 为 ci_owns_services_and_fails_closed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(github_actions, "owned_redis", cache)
    # 为 ci_owns_services_and_fails_closed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(github_actions.subprocess, "run", command)
    # 为 ci_owns_services_and_fails_closed 准备 summary_path 场景数据
    summary_path = tmp_path / "summary.json"
    # 为 ci_owns_services_and_fails_closed 准备 code 场景数据
    code = github_actions.run(output, summary_path)
    # 恢复 summary 的结构化输入，后续逻辑只处理解析后的数据形状
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    # 核对 code、fault 满足 ci_owns_services_and_fails_closed 的预期契约
    assert code == (0 if fault == "none" else 1)
    # 核对 summary、fault 满足 ci_owns_services_and_fails_closed 的预期契约
    assert summary["passed"] is (fault == "none")
    # 核对 events 满足 ci_owns_services_and_fails_closed 的预期契约
    assert events[-1] == "mysql-stop"
    # 依据 events 区分处理路径，保证 test_ci_owns_services_and_fails_closed 只执行适用分支
    if "redis-start" in events:
        # 核对 events.index 满足 ci_owns_services_and_fails_closed 的预期契约
        assert events.index("redis-stop") < events.index("mysql-stop")
    # 核对 private_password、summary_path.read_text 满足 ci_owns_services_and_fails_closed 的预期契约
    assert private_password not in summary_path.read_text(encoding="utf-8")
    # 核对 step_summary.is_file 满足 ci_owns_services_and_fails_closed 的预期契约
    assert step_summary.is_file()


def test_ci_entry_refuses_non_hosted_runner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An operator cannot accidentally run CI-specific setup on a deployment host."""
    # 平台检查在启动任何服务之前完成。
    monkeypatch.setattr(github_actions.sys, "platform", "linux")
    # 为 ci_entry_refuses_non_hosted_runner 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    # 为 ci_entry_refuses_non_hosted_runner 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setenv("RUNNER_ENVIRONMENT", "self-hosted")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 ci_entry_refuses_non_hosted_runner 通过
    with pytest.raises(RuntimeError, match="GitHub-hosted"):
        # 调用 github_actions.run 完成 test_ci_entry_refuses_non_hosted_runner 此阶段的边界操作
        github_actions.run(tmp_path / "release", tmp_path / "summary.json")
    # 核对 BinOp.exists、tmp_path 满足 ci_entry_refuses_non_hosted_runner 的预期契约
    assert not (tmp_path / "summary.json").exists()


@pytest.mark.parametrize("outcome", ["pass", "failed-test", "unexpected-skip", "empty", "exit", "missing", "cleanup"])
def test_focused_preflight_remains_fail_closed_and_does_not_claim_full_pass(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    outcome: str,
) -> None:
    """Focused failures, empty evidence and cleanup errors must stop the later full gate."""
    # 仅模拟生命周期和子命令；不会为单元测试启动真实数据库或浏览器。
    monkeypatch.setattr(github_actions.sys, "platform", "linux")
    # 为 focused_preflight_remains_fail_closed_and_does_not_claim_full_pass 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    # 为 focused_preflight_remains_fail_closed_and_does_not_claim_full_pass 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setenv("RUNNER_ENVIRONMENT", "github-hosted")
    # 为 focused_preflight_remains_fail_closed_and_does_not_claim_full_pass 准备 private 场景数据
    private = secrets.token_urlsafe(24)
    # 为 focused_preflight_remains_fail_closed_and_does_not_claim_full_pass 准备 events 场景数据
    events: list[str] = []

    # 定义函数 database，接收 _password_env
    @contextmanager
    def database(_password_env: str) -> Iterator[SimpleNamespace]:
        # 清理失败同样阻断预检，不能被较早的 pytest 成功覆盖。
        try:
            # 向调用方逐项交付 SimpleNamespace(host='127.0.0.1', port=12345, user='root')
            yield SimpleNamespace(host="127.0.0.1", port=12345, user="root")
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 通过 events.append 维护 database 的阶段集合，使后续成员处理基于最新状态
            events.append("database-closed")
            # 用 outcome 守住此处前置约束，不满足合法路径时立即拒绝继续
            if outcome == "cleanup":
                # 终止 database 此条失败路径，将异常交给调用方决定后续处理
                raise RuntimeError(private)

    # 定义函数 cache，封装此处处理步骤
    @contextmanager
    def cache() -> Iterator[SimpleNamespace]:
        # 临时口令只进入子进程环境，绝不能进入公开预检摘要。
        yield SimpleNamespace(port=23456, password=private)

    # 定义函数 command，接收 args
    def command(args: list[str], **kwargs: Any) -> SimpleNamespace:
        # 预检使用固定模块集与独立 JUnit，不删除或替代随后完整验证的覆盖率要求。
        assert args[:3] == [github_actions.sys.executable, "-m", "pytest"]
        # 核对 all、path、args、github_actions.FOCUSED_TESTS 满足 command 的预期契约
        assert all(path in args for path in github_actions.FOCUSED_TESTS)
        # 核对 kwargs 满足 command 的预期契约
        assert kwargs["env"]["RUN_MYSQL_CLEANUP_TESTS"] == "1"
        # 核对 github_actions.subprocess.STDOUT、kwargs 满足 command 的预期契约
        assert kwargs["stdout"] is not None and kwargs["stderr"] == github_actions.subprocess.STDOUT
        # 核对 kwargs 满足 command 的预期契约
        assert kwargs["timeout"] == 1800
        # 通过 kwargs[索引].write 交付 command 的输出，使调用方或后续步骤取得结果
        kwargs["stdout"].write(private)
        # 不同证据错误必须能在退出码为零时仍被检测出来。
        junit = Path(next(value.split("=", 1)[1] for value in args if value.startswith("--junitxml=")))
        # 为 command 准备 child 场景数据
        child = '<failure message="private"/>' if outcome == "failed-test" else ""
        # 依据 outcome 区分处理路径，保证 command 只执行适用分支
        if outcome == "unexpected-skip":
            # 为 command 准备 child 场景数据
            child = '<skipped message="private"/>'
        # 为 command 准备 cases 场景数据
        cases = "" if outcome == "empty" else f'<testcase classname="focused" name="case">{child}</testcase>'
        # 依据 outcome 区分处理路径，保证 command 只执行适用分支
        if outcome != "missing":
            # 通过 junit.write_text 交付 command 的输出，使调用方或后续步骤取得结果
            junit.write_text(f"<testsuite>{cases}</testsuite>")
        # 将 SimpleNamespace、outcome 交还调用方，作为 command 的处理结果
        return SimpleNamespace(returncode=2 if outcome == "exit" else 0)

    # 所有变体都走生产入口的服务授权、证据判定与清理路径。
    monkeypatch.setattr(github_actions, "owned_mysql", database)
    # 为 focused_preflight_remains_fail_closed_and_does_not_claim_full_pass 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(github_actions, "owned_redis", cache)
    # 为 focused_preflight_remains_fail_closed_and_does_not_claim_full_pass 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(github_actions.subprocess, "run", command)
    # 为 focused_preflight_remains_fail_closed_and_does_not_claim_full_pass 准备 summary_path 场景数据
    summary_path = tmp_path / "focused-summary.json"
    # 为 focused_preflight_remains_fail_closed_and_does_not_claim_full_pass 准备 code 场景数据
    code = github_actions.run(tmp_path / "focused", summary_path, focused=True)
    # 恢复 summary 的结构化输入，后续逻辑只处理解析后的数据形状
    summary = json.loads(summary_path.read_text())
    # 核对 code、outcome 满足 focused_preflight_remains_fail_closed_and_does_not_claim_full_pass 的预期契约
    assert code == (0 if outcome == "pass" else 1)
    # 核对 summary、outcome 满足 focused_preflight_remains_fail_closed_and_does_not_claim_full_pass 的预期契约
    assert summary["passed"] is (outcome == "pass")
    # 核对 summary 满足 focused_preflight_remains_fail_closed_and_does_not_claim_full_pass 的预期契约
    assert summary["scope"] == "focused-regressions"
    # 核对 summary 满足 focused_preflight_remains_fail_closed_and_does_not_claim_full_pass 的预期契约
    assert summary["full_validation_passed"] is False
    # 核对 private、summary_path.read_text 满足 focused_preflight_remains_fail_closed_and_does_not_claim_full_pass 的预期契约
    assert private not in summary_path.read_text()
    # 核对 events 满足 focused_preflight_remains_fail_closed_and_does_not_claim_full_pass 的预期契约
    assert events == ["database-closed"]
