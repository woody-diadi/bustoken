"""F11：将实际 Vue 表单的边界决策和序列化请求与后端用户契约逐项比较。"""

# 装配 json 依赖，使 test_user_username_contract 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_user_username_contract 使用标准接口完成其职责
from pathlib import Path

# 装配 subprocess 依赖，使 test_user_username_contract 使用标准接口完成其职责
import subprocess

# 装配 Any 依赖，使 test_user_username_contract 使用标准接口完成其职责
from typing import Any

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import ValidationError

# 装配 pytest 依赖，使 test_user_username_contract 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.platform.schemas.user，避免在本模块复制其规则
from app.domains.platform.schemas.user import UserCreateRequest, UserUpdateRequest


@pytest.fixture(scope="module")
def frontend_username_contract() -> dict[str, Any]:
    """只运行本地 Vue 回归，获得实际保存路径的判定和 HTTP JSON，不访问业务数据库。"""
    # Node 执行正式组件和校验器，返回前端真正放行的请求，而非手写一套前端规则。
    frontend = Path(__file__).resolve().parents[2] / "frontend"
    # 为 frontend_username_contract 准备 run 场景数据
    run = subprocess.run(
        ["node", "scripts/check-user-username-contract.mjs", "--wire-json"],
        cwd=frontend,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=True,
    )
    # 在类型检查前确认脚本返回结构，不能把解析失败伪装成通过。
    payload = json.loads(run.stdout)
    # 核对 isinstance、payload、dict 满足 frontend_username_contract 的预期契约
    assert isinstance(payload, dict)
    # 将 payload 交还调用方，作为 frontend_username_contract 的处理结果
    return payload


def test_frontend_username_boundaries_match_backend(frontend_username_contract: dict[str, Any]) -> None:
    """空值、非法类型、长度两端及 Unicode 必须获得相同的前后端结果。"""
    # 逐轮处理 frontend_username_contract，使 test_frontend_username_boundaries_match_backend 按声明的范围推进
    for case in frontend_username_contract["contract"]:
        # undefined 经 JSON 序列化后字段缺失，不能误当成显式 null 测试两次。
        body = {"password": "f11-test-password", "role": "employee", "enterprise_id": 1}
        # 依据 case 区分处理路径，保证 test_frontend_username_boundaries_match_backend 只执行适用分支
        if "username" in case:
            # 为 frontend_username_boundaries_match_backend 准备 body['username'] 场景数据
            body["username"] = case["username"]
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 恢复 parsed 的结构化输入，后续逻辑只处理解析后的数据形状
            parsed = UserCreateRequest.model_validate(body)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except ValidationError as error:
            # 核对 case 满足 frontend_username_boundaries_match_backend 的预期契约
            assert case["accepted"] is False, case["name"]
            # 核对 item、error.errors 满足 frontend_username_boundaries_match_backend 的预期契约
            assert {item["loc"] for item in error.errors()} == {("username",)}, case["name"]
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对 case 满足 frontend_username_boundaries_match_backend 的预期契约
            assert case["accepted"] is True, case["name"]
            # 核对 parsed.username、case 满足 frontend_username_boundaries_match_backend 的预期契约
            assert parsed.username == case["username"], case["name"]


def test_frontend_created_user_wire_payloads_remain_valid(frontend_username_contract: dict[str, Any]) -> None:
    """获准提交的真实表单数据应被创建模型接受，用户名不可截断、去空白或转写。"""
    # 逐轮处理 frontend_username_contract，使 test_frontend_created_user_wire_payloads_remain_valid 按声明的范围推进
    for request in frontend_username_contract["requests"]:
        # 除用户名外也校验完整载荷，避免测试字段通过但实际保存仍然失败。
        assert request["method"] == "post" and request["path"] == "/users"
        # 恢复 parsed 的结构化输入，后续逻辑只处理解析后的数据形状
        parsed = UserCreateRequest.model_validate(request["body"])
        # 核对 parsed.username、request 满足 frontend_created_user_wire_payloads_remain_valid 的预期契约
        assert parsed.username == request["body"]["username"]
        # 核对 parsed.requests_per_minute、parsed.max_concurrency 满足 frontend_created_user_wire_payloads_remain_valid 的预期契约
        assert parsed.requests_per_minute == 60 and parsed.max_concurrency == 5


@pytest.mark.parametrize("username", ["a", "ab", "a" * 50, "a" * 64, "😀" * 64])
def test_profile_update_does_not_apply_username_creation_rules(username: str) -> None:
    """编辑契约不修改用户名，因此存量名称不能阻止更新其他资料。"""
    # 长度边界只约束创建；忽略不可写字段后，更新载荷仍包含用户要保存的资料。
    parsed = UserUpdateRequest.model_validate({"username": username, "position": "Updated profile"})
    # 核对 parsed.model_dump 满足 profile_update_does_not_apply_username_creation_rules 的预期契约
    assert parsed.model_dump(exclude_unset=True) == {"position": "Updated profile"}
