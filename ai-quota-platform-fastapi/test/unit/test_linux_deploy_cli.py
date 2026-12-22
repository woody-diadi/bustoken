"""Verify deployment choices without requiring a Linux service manager or a business database."""

# Only terminal/configuration decisions are portable; Linux system calls are never emulated as successful here.
import importlib.util

# 装配 json 依赖，使 test_linux_deploy_cli 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_linux_deploy_cli 使用标准接口完成其职责
from pathlib import Path

# 装配 sys 依赖，使 test_linux_deploy_cli 使用标准接口完成其职责
import sys

# 装配 ModuleType 依赖，使 test_linux_deploy_cli 使用标准接口完成其职责
from types import ModuleType

# 装配 Any 依赖，使 test_linux_deploy_cli 使用标准接口完成其职责
from typing import Any

# 装配 pytest 依赖，使 test_linux_deploy_cli 使用标准接口完成其职责
import pytest


# 为 linux_deploy_cli 准备 ROOT 场景数据
ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def runner(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Load the real runner privately; keep unavailable POSIX imports out of unrelated Windows tests."""
    # Empty Windows imports permit testing pure decisions, but any accidental POSIX operation still fails.
    spec = importlib.util.spec_from_file_location(
        "_deploy_cli_test", ROOT / "ai-quota-platform-fastapi/tools/linux_deploy.py"
    )
    # 核对 spec、spec.loader 满足 runner 的预期契约
    assert spec is not None and spec.loader is not None
    # 为 runner 准备 module 场景数据
    module = importlib.util.module_from_spec(spec)
    # 把资源使用限定在 monkeypatch.context() 内，退出时交还上下文管理器收尾
    with monkeypatch.context() as imports:
        # 依据 sys.platform 区分处理路径，保证 runner 只执行适用分支
        if sys.platform == "win32":
            # 逐轮处理 此处限定的输入，使 runner 按声明的范围推进
            for name in ("fcntl", "pwd", "termios"):
                # 为 runner 替换此处依赖，使测试输入和外部副作用可控
                imports.setitem(sys.modules, name, ModuleType(name))
        # 调用 spec.loader.exec_module 完成 runner 此阶段的边界操作
        spec.loader.exec_module(module)
    # 将 module 交还调用方，作为 runner 的处理结果
    return module


@pytest.mark.parametrize("language", ["zh", "en"])
@pytest.mark.parametrize("missing,extra", [([], []), (["NEW"], []), ([], ["OLD"]), (["NEW"], ["OLD"])])
def test_environment_parameter_report_is_localized_and_preserves_json(
    runner: Any, capsys: pytest.CaptureFixture[str], language: str, missing: list[str], extra: list[str]
) -> None:
    """Both categories remain visible together, while stdout stays machine-readable."""
    # 为 environment_parameter_report_is_localized_and_preserves_json 准备 runner.LANGUAGE 场景数据
    runner.LANGUAGE = language
    # 为 environment_parameter_report_is_localized_and_preserves_json 准备 difference 场景数据
    difference = {"file": "/private/runtime.env", "missing": missing, "extra": extra}
    # 调用 runner.report_environment_parameters 完成 test_environment_parameter_report_is_localized_and_preserves_json 此阶段的…
    runner.report_environment_parameters(difference)
    # 通过 print 交付 test_environment_parameter_report_is_localized_and_preserves_json 的输出，使调用方或后续步骤取得结果
    print(json.dumps({"environment_parameters": difference}))
    # 为 environment_parameter_report_is_localized_and_preserves_json 准备 captured 场景数据
    captured = capsys.readouterr()
    # 核对 difference、json.loads、captured.out 满足 environment_parameter_report_is_localized_and_preserves_json 的预期契约
    assert json.loads(captured.out)["environment_parameters"] == difference
    # 核对 missing、captured.err、language 满足 environment_parameter_report_is_localized_and_preserves_json 的预期契约
    assert (
        ("缺失" if language == "zh" else "missing parameters") in captured.err if missing else "NEW" not in captured.err
    )
    # 核对 extra、captured.err、language 满足 environment_parameter_report_is_localized_and_preserves_json 的预期契约
    assert ("多出" if language == "zh" else "extra parameters") in captured.err if extra else "OLD" not in captured.err
    # 依据 missing、extra 区分处理路径，保证 test_environment_parameter_report_is_localized_and_preserves_json 只执行适用分支
    if not missing and not extra:
        # 核对 captured.err、language 满足 environment_parameter_report_is_localized_and_preserves_json 的预期契约
        assert ("未发现参数差异" if language == "zh" else "No parameter differences") in captured.err


def test_long_operation_failure_stops_reporter_without_claiming_success(
    runner: Any, capsys: pytest.CaptureFixture[str]
):
    """A failed command must not leave a background heartbeat or advertise completion success."""
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 long_operation_failure_stops_reporter_without_claiming_success 通过
    with pytest.raises(ValueError, match="fixture"), runner.operation_progress("fixture build"):
        # 终止 test_long_operation_failure_stops_reporter_without_claiming_success 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("fixture")
    # 为 long_operation_failure_stops_reporter_without_claiming_success 准备 captured 场景数据
    captured = capsys.readouterr()
    # 核对 captured.err 满足 long_operation_failure_stops_reporter_without_claiming_success 的预期契约
    assert "正在执行" in captured.err and "操作结束" in captured.err
    # 核对 captured.err、captured.out 满足 long_operation_failure_stops_reporter_without_claiming_success 的预期契约
    assert "成功" not in captured.err and captured.out == ""


# 验证 current_stage_progress_preserves_json 场景，使用独立测试输入和断言
@pytest.mark.parametrize("language,marker", [("zh", "阶段"), ("en", "Stage")])
def test_current_stage_progress_preserves_json(runner, capsys, language, marker):
    # 为 current_stage_progress_preserves_json 准备 runner.LANGUAGE 场景数据
    runner.LANGUAGE = language
    # 调用 runner.stage_progress 完成 test_current_stage_progress_preserves_json 此阶段的边界操作
    runner.stage_progress("preflight")
    # 调用 runner.stage_progress 完成 test_current_stage_progress_preserves_json 此阶段的边界操作
    runner.stage_progress("health_check", "fixture-run")
    # 通过 print 交付 test_current_stage_progress_preserves_json 的输出，使调用方或后续步骤取得结果
    print(json.dumps({"target_commit": "a" * 40}))
    # 为 current_stage_progress_preserves_json 准备 captured 场景数据
    captured = capsys.readouterr()
    # 核对 json.loads、captured.out 满足 current_stage_progress_preserves_json 的预期契约
    assert json.loads(captured.out) == {"target_commit": "a" * 40}
    # 核对 marker、captured.err 满足 current_stage_progress_preserves_json 的预期契约
    assert marker in captured.err
    # 核对 captured.err 满足 current_stage_progress_preserves_json 的预期契约
    assert "preflight" in captured.err and "health_check" in captured.err
    # 核对 captured.err 满足 current_stage_progress_preserves_json 的预期契约
    assert "run=fixture-run" in captured.err


# 验证 record_flag_cannot_modify_normal_apply 场景，使用独立测试输入和断言
def test_record_flag_cannot_modify_normal_apply(runner, monkeypatch, capsys, tmp_path):
    # 为 record_flag_cannot_modify_normal_apply 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(sys, "argv", ["linux_deploy.py", "apply", "--record", "--repo", str(tmp_path),
                                     "--runner-ref", "a" * 40, "--bootstrap-copy", str(tmp_path / "entry")])
    # 为 record_flag_cannot_modify_normal_apply 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(sys, "platform", "linux")
    # 核对 runner.main 满足 record_flag_cannot_modify_normal_apply 的预期契约
    assert runner.main() == 1
    # 核对 capsys.readouterr(…).err、capsys.readouterr 满足 record_flag_cannot_modify_normal_apply 的预期契约
    assert "--record is only valid with verify-current" in capsys.readouterr().err
