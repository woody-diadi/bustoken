"""Credential display placeholders cannot establish whether systemd credentials exist."""

# 装配 json 依赖，使 test_linux_deploy_credentials 使用标准接口完成其职责
import json

# 装配 pytest 依赖，使 test_linux_deploy_credentials 使用标准接口完成其职责
import pytest

# 装配 deploy 依赖，使 test_linux_deploy_credentials 使用标准接口完成其职责
from tools import linux_deploy as deploy


@pytest.mark.parametrize("field,signature", [
    ("LoadCredential", "a(ss)"), ("LoadCredentialEncrypted", "a(ss)"),
    ("SetCredential", "a(say)"), ("SetCredentialEncrypted", "a(say)"),
    ("ImportCredential", "as"),
])
@pytest.mark.parametrize("populated", [False, True])
def test_credential_presence_uses_typed_array(monkeypatch, field, signature, populated):
    """Only an actual empty array passes; secret payloads never enter diagnostics."""
    # 为 credential_presence_uses_typed_array 准备 calls 场景数据
    calls = []
    # 为 credential_presence_uses_typed_array 准备 path 场景数据
    path = "/org/freedesktop/systemd1/unit/fixture_40one_2eservice"

    # 定义函数 command，接收 args
    def command(args, **kwargs):
        # 通过 calls.append 维护 command 的阶段集合，使后续成员处理基于最新状态
        calls.append(args)
        # 根据 args 识别可提前完成的路径，避免继续执行后续步骤
        if args[3] == "call":
            # 将 json.dumps(…).encode、json.dumps、path 交还调用方，作为 command 的处理结果
            return json.dumps({"type": "o", "data": [path]}).encode()
        # 核对 args、path、field 满足 command 的预期契约
        assert args[3:] == ["get-property", "org.freedesktop.systemd1", path,
                            "org.freedesktop.systemd1.Service", field]
        # 将 json.dumps(…).encode、json.dumps、signature、populated 交还调用方，作为 command 的处理结果
        return json.dumps({"type": signature, "data": [["private-name", "fixture-secret"]] if populated else []}).encode()

    # 为 credential_presence_uses_typed_array 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "command", command)
    # 核对 populated、deploy.empty_unit_credentials、field 满足 credential_presence_uses_typed_array 的预期契约
    assert deploy.empty_unit_credentials("fixture@one.service", field) is not populated
    # 核对 len、calls 满足 credential_presence_uses_typed_array 的预期契约
    assert len(calls) == 2
    # 核对 calls 满足 credential_presence_uses_typed_array 的预期契约
    assert calls[0][-3:] == ["LoadUnit", "s", "fixture@one.service"]


@pytest.mark.parametrize("reply", [
    b"not JSON fixture-secret", b"[]", b'{"type":"s","data":"fixture-secret"}',
    b'{"type":"a(say)","data":null}', b'{"type":"v","data":[]}',
])
def test_invalid_credential_reply_fails_without_disclosing_values(monkeypatch, reply):
    """Unsupported output never silently means no credentials."""
    # 定义函数 command，接收 args
    def command(args, **kwargs):
        # 根据 args 识别可提前完成的路径，避免继续执行后续步骤
        if args[3] == "call":
            # 将 此分支约定的值 交还调用方，作为 command 的处理结果
            return b'{"type":"o","data":["/org/freedesktop/systemd1/unit/fixture_2eservice"]}'
        # 将 reply 交还调用方，作为 command 的处理结果
        return reply

    # 为 invalid_credential_reply_fails_without_disclosing_values 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "command", command)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 invalid_credential_reply_fails_without_disclosing_values 通过
    with pytest.raises(deploy.DeploymentError) as error:
        # 调用 deploy.empty_unit_credentials 完成 test_invalid_credential_reply_fails_without_disclosing_values 此阶段的边界操作
        deploy.empty_unit_credentials("fixture.service", "SetCredential")
    # 核对 str、error.value 满足 invalid_credential_reply_fails_without_disclosing_values 的预期契约
    assert "fixture-secret" not in str(error.value)


@pytest.mark.parametrize("reply", [
    b'{"type":"o","data":[]}', b'{"type":"s","data":["fixture-secret"]}',
    b'{"type":"o","data":["/wrong/path"]}', b'{"type":"o","data":"fixture-secret"}',
])
def test_invalid_unit_resolution_fails_before_property_read(monkeypatch, reply):
    """Resolve the manager's real path instead of guessing escaped custom unit names."""
    # 为 invalid_unit_resolution_fails_before_property_read 准备 calls 场景数据
    calls = []

    # 定义函数 command，接收 args
    def command(args, **kwargs):
        # 通过 calls.append 维护 command 的阶段集合，使后续成员处理基于最新状态
        calls.append(args)
        # 将 reply 交还调用方，作为 command 的处理结果
        return reply

    # 为 invalid_unit_resolution_fails_before_property_read 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "command", command)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 invalid_unit_resolution_fails_before_property_read 通过
    with pytest.raises(deploy.DeploymentError) as error:
        # 调用 deploy.empty_unit_credentials 完成 test_invalid_unit_resolution_fails_before_property_read 此阶段的边界操作
        deploy.empty_unit_credentials("fixture.service", "SetCredential")
    # 核对 str、error.value 满足 invalid_unit_resolution_fails_before_property_read 的预期契约
    assert "fixture-secret" not in str(error.value)
    # 核对 len、calls 满足 invalid_unit_resolution_fails_before_property_read 的预期契约
    assert len(calls) == 1


def test_bus_failure_does_not_fall_back_to_assuming_empty(monkeypatch):
    """A missing tool or denied bus access must preserve the verification gate."""
    # 定义函数 command，封装此处处理步骤
    def command(*args, **kwargs):
        # 终止 command 此条失败路径，将异常交给调用方决定后续处理
        raise deploy.DeploymentError("systemd credential metadata failed")

    # 为 bus_failure_does_not_fall_back_to_assuming_empty 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "command", command)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 bus_failure_does_not_fall_back_to_assuming_empty 通过
    with pytest.raises(deploy.DeploymentError):
        # 调用 deploy.empty_unit_credentials 完成 test_bus_failure_does_not_fall_back_to_assuming_empty 此阶段的边界操作
        deploy.empty_unit_credentials("fixture.service", "SetCredential")
