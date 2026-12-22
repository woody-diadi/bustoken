"""Policy API decimals must survive form reloads and disabling without precision loss."""

# 装配 json 依赖，使 test_overdraft_policy_serialization 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_overdraft_policy_serialization 使用标准接口完成其职责
from pathlib import Path

# 装配 SimpleNamespace 依赖，使 test_overdraft_policy_serialization 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_overdraft_policy_serialization 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_overdraft_policy_serialization 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.governance，避免在本模块复制其规则
from app.domains.governance import overdraft_api as api

# 复用真实实现 app.domains.governance.overdraft，避免在本模块复制其规则
from app.domains.governance.overdraft import OverdraftPolicy, OverdraftPolicyWrite


# 恢复 CASES 的结构化输入，后续逻辑只处理解析后的数据形状
CASES = json.loads((Path(__file__).parents[1] / "fixtures/overdraft_decimal_cases.json").read_text())


# 验证 policy_read_disable_and_save_preserve_plain_decimal 场景，使用独立测试输入和断言
@pytest.mark.parametrize("case", CASES, ids=lambda case: case["input"])
async def test_policy_read_disable_and_save_preserve_plain_decimal(case, monkeypatch):
    # 为 policy_read_disable_and_save_preserve_plain_decimal 准备 policy 场景数据
    policy = OverdraftPolicy(version=1, enabled=True, max_quota_eq=case["input"])
    # 为 policy_read_disable_and_save_preserve_plain_decimal 准备 enterprise 场景数据
    enterprise = SimpleNamespace(id=1, config={"overdraft": policy.model_dump(mode="json")})
    # 为 policy_read_disable_and_save_preserve_plain_decimal 准备 db 场景数据
    db = SimpleNamespace(scalar=AsyncMock(return_value=enterprise), commit=AsyncMock(), rollback=AsyncMock())
    # 为 policy_read_disable_and_save_preserve_plain_decimal 准备 actor 场景数据
    actor = SimpleNamespace(id=2, role="enterprise_owner", enterprise_id=1)
    # 为 policy_read_disable_and_save_preserve_plain_decimal 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(api.AuditService, "log", AsyncMock())

    # 为 policy_read_disable_and_save_preserve_plain_decimal 准备 first 场景数据
    first = json.loads((await api.get_overdraft_policy(None, db, actor)).body)["data"]
    # 核对 case、first 满足 policy_read_disable_and_save_preserve_plain_decimal 的预期契约
    assert first["settings"]["max_quota_eq"] == case["formatted"]
    # 为 policy_read_disable_and_save_preserve_plain_decimal 准备 body 场景数据
    body = OverdraftPolicyWrite(
        expected_version=first["version"], settings={**first["settings"], "enabled": False}
    )
    # 为 policy_read_disable_and_save_preserve_plain_decimal 准备 saved 场景数据
    saved = json.loads((await api.save_overdraft_policy(body, None, db, actor)).body)["data"]
    # 为 policy_read_disable_and_save_preserve_plain_decimal 准备 reloaded 场景数据
    reloaded = json.loads((await api.get_overdraft_policy(None, db, actor)).body)["data"]
    # 核对 saved、reloaded 满足 policy_read_disable_and_save_preserve_plain_decimal 的预期契约
    assert saved == reloaded
    # 核对 saved 满足 policy_read_disable_and_save_preserve_plain_decimal 的预期契约
    assert saved["settings"]["enabled"] is False
    # 核对 case、saved 满足 policy_read_disable_and_save_preserve_plain_decimal 的预期契约
    assert saved["settings"]["max_quota_eq"] == case["formatted"]
    # 核对 saved 满足 policy_read_disable_and_save_preserve_plain_decimal 的预期契约
    assert saved["version"] == 2
    # 核对 policy_read_disable_and_save_preserve_plain_decimal 的调用或失败契约，防止仅返回成功而漏验副作用
    db.commit.assert_awaited_once()


# 验证 ratio_fields_also_use_exact_plain_decimal_strings 场景，使用独立测试输入和断言
def test_ratio_fields_also_use_exact_plain_decimal_strings():
    # 为 ratio_fields_also_use_exact_plain_decimal_strings 准备 policy 场景数据
    policy = OverdraftPolicy(version=1, ratio="1E-8", warning_ratio="1E-8")
    # 为 ratio_fields_also_use_exact_plain_decimal_strings 准备 settings 场景数据
    settings = api._view(1, policy)["settings"]
    # 核对 settings 满足 ratio_fields_also_use_exact_plain_decimal_strings 的预期契约
    assert settings["ratio"] == settings["warning_ratio"] == "0.00000001"
