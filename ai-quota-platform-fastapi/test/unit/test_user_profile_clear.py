"""F05：可空资料字段的清空与省略必须区别处理，不能扩展到权限或限流字段。"""

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import ValidationError

# 装配 pytest 依赖，使 test_user_profile_clear 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import users as api

# 复用真实实现 app.domains.platform.schemas.user，避免在本模块复制其规则
from app.domains.platform.schemas.user import UserCreateRequest, UserUpdateRequest

# 复用真实实现 test.unit.test_be08_platform_users，避免在本模块复制其规则
from test.unit.test_be08_platform_users import mock_update_locks, payload, target

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result, Session, user


# 两个入口必须共享规范化规则，同时保留各字段原有的长度和类型约束。
PROFILE_FIELDS = ("email", "employee_no", "position")
# 为 user_profile_clear 准备 MODELS 场景数据
MODELS = (UserCreateRequest, UserUpdateRequest)


def request(model, values):
    """仅为创建入口补齐必填凭据，不替换生产字段验证器。"""
    # 测试凭据不连接登录服务，也不使用真实用户信息。
    required = {"username": "f05-test", "password": "f05-test-password"} if model is UserCreateRequest else {}
    # 将 model、required、values 交还调用方，作为 request 的处理结果
    return model(**required, **values)


@pytest.mark.parametrize("model", MODELS)
@pytest.mark.parametrize("field", PROFILE_FIELDS)
@pytest.mark.parametrize(
    "value,expected",
    [(None, None), ("", None), (" \t\r\n ", None), ("\u3000", None), ("value", "value"), (" value ", "value")],
)
def test_profile_normalization_retains_explicit_field(model, field, value, expected):
    """空白变为 NULL；字段仍算显式提交，非空文本只移除首尾空白。"""
    # 为 profile_normalization_retains_explicit_field 准备 body 场景数据
    body = request(model, {field: value})
    # 核对 expected、getattr、body、field 满足 profile_normalization_retains_explicit_field 的预期契约
    assert getattr(body, field) == expected
    # 核对 field、body.model_fields_set 满足 profile_normalization_retains_explicit_field 的预期契约
    assert field in body.model_fields_set
    # 核对 expected、field、body.model_dump 满足 profile_normalization_retains_explicit_field 的预期契约
    assert body.model_dump(exclude_unset=True)[field] == expected


@pytest.mark.parametrize("model", MODELS)
def test_omitted_profile_fields_remain_unset(model):
    """模型默认 None 不能被误认为用户主动清空。"""
    # 为 omitted_profile_fields_remain_unset 准备 body 场景数据
    body = request(model, {})
    # 核对 body.model_fields_set、set、PROFILE_FIELDS 满足 omitted_profile_fields_remain_unset 的预期契约
    assert not set(PROFILE_FIELDS) & body.model_fields_set
    # 核对 set、PROFILE_FIELDS、body.model_dump(…).keys、body.model_dump 满足 omitted_profile_fields_remain_unset 的预期契约
    assert not set(PROFILE_FIELDS) & body.model_dump(exclude_unset=True).keys()


@pytest.mark.parametrize("model", MODELS)
@pytest.mark.parametrize("field", PROFILE_FIELDS)
@pytest.mark.parametrize("value", [0, False, [], {}, ["text"]])
def test_non_text_profile_input_is_rejected_instead_of_cleared(model, field, value):
    """非法 JSON 类型不能被真值判断静默转换为清空操作。"""
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 non_text_profile_input_is_rejected_instead_of_cleared 通过
    with pytest.raises(ValidationError):
        # 调用 request 完成 test_non_text_profile_input_is_rejected_instead_of_cleared 此阶段的边界操作
        request(model, {field: value})


@pytest.mark.parametrize("model", MODELS)
@pytest.mark.parametrize("field,maximum", [("email", 255), ("employee_no", 64), ("position", 64)])
def test_profile_length_limit_applies_after_trimming(model, field, maximum):
    """规范化不会绕过长度上限，也不会让两侧空格拒绝合法边界值。"""
    # 核对 getattr、field、maximum、request、model 满足 profile_length_limit_applies_after_trimming 的预期契约
    assert getattr(request(model, {field: " " + "x" * maximum + " "}), field) == "x" * maximum
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 profile_length_limit_applies_after_trimming 通过
    with pytest.raises(ValidationError):
        # 调用 request 完成 test_profile_length_limit_applies_after_trimming 此阶段的边界操作
        request(model, {field: "x" * (maximum + 1)})


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "values,expected",
    [
        ({}, {}),
        ({field: None for field in PROFILE_FIELDS}, {field: None for field in PROFILE_FIELDS}),
        ({field: " \t " for field in PROFILE_FIELDS}, {field: None for field in PROFILE_FIELDS}),
        (
            dict.fromkeys(UserUpdateRequest.model_fields),
            {field: None for field in PROFILE_FIELDS},
        ),
        (
            {"position": None, "role": None, "is_active": False, "requests_per_minute": 0, "max_concurrency": 0},
            {"position": None, "is_active": False, "requests_per_minute": 0, "max_concurrency": 0},
        ),
    ],
)
async def test_api_preserves_only_authorized_null_fields(monkeypatch, values, expected):
    """检查实际路由传给服务及审计的补丁，不以模型序列化替代端点行为。"""
    # 只替换数据库与写服务；保留实际请求模型、权限分支和路由参数生成。
    actor, row = user("admin"), target()
    # 调用 mock_update_locks 完成 test_api_preserves_only_authorized_null_fields 此阶段的边界操作
    mock_update_locks(monkeypatch, actor, row)
    # 为 api_preserves_only_authorized_null_fields 准备 (writes, audits) 场景数据
    writes, audits = [], []

    # 定义异步函数 update，接收 _db, user_id
    async def update(_db, user_id, **kwargs):
        # 捕获服务收到的完整字段集，检测无关 NULL 被错误放行。
        writes.append((user_id, kwargs))

    # 定义异步函数 audit，接收 _db
    async def audit(_db, **kwargs):
        # 清空动作必须保留在审计意图中，不能记录成空补丁。
        audits.append(kwargs["detail"]["updated_fields"])

    # 为 api_preserves_only_authorized_null_fields 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(api.UserService, "update_user", update)
    # 为 api_preserves_only_authorized_null_fields 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(api.AuditService, "log", audit)
    # 保留 response 的实际执行结果，供 api_preserves_only_authorized_null_fields 核对行为
    response = await api.update_user(
        row.id, UserUpdateRequest(**values), current_user=actor, db=Session((Result((row,)), Result((row,))))
    )
    # 核对 payload、response 满足 api_preserves_only_authorized_null_fields 的预期契约
    assert payload(response)["code"] == 200
    # 核对 writes、row.id、expected 满足 api_preserves_only_authorized_null_fields 的预期契约
    assert writes == [(row.id, expected)]
    # 核对 audits、expected 满足 api_preserves_only_authorized_null_fields 的预期契约
    assert audits == [expected]
