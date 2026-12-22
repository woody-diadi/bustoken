"""Calendar boundary coverage beyond the original-price scenario tests."""

# 所有断言使用带 UTC 偏移的明确时点，避免测试机时区干扰。
from datetime import datetime

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import ValidationError

# 装配 pytest 依赖，使 test_quota_eq_time_modifiers 使用标准接口完成其职责
import pytest

# 复用生产日历校验器和同一悉尼夹具，验证边界而非复制实现。
from app.domains.accounting.payg_schedule import PaygSchedule

# 复用真实实现 test.unit.test_payg_original_prices，避免在本模块复制其规则
from test.unit.test_payg_original_prices import calendar


# 覆盖峰时起点、终点和周末，验证半开窗口及默认谷价。
@pytest.mark.parametrize("stamp,label", [
    ("2026-10-18T22:00:00+00:00", "peak"),
    ("2026-10-19T05:00:00+00:00", "default"),
    ("2026-10-17T00:00:00+00:00", "default"),
])
def test_weekday_half_open_window(stamp,label):
    # Monday 09:00 is included, Monday 16:00 and Saturday use the default vector.
    assert PaygSchedule.model_validate(calendar()).resolve(1,"default",datetime.fromisoformat(stamp))["label"] == label

# 验证 invalid_timezone_is_a_validation_error 场景，使用独立测试输入和断言
def test_invalid_timezone_is_a_validation_error():
    # Unknown zones must be a validation response, not an unhandled server exception.
    with pytest.raises(ValidationError):
        # 调用 PaygSchedule 完成 test_invalid_timezone_is_a_validation_error 此阶段的边界操作
        PaygSchedule(timezone="Invalid/Unknown")

# 验证 exception_identity_does_not_depend_on_json_key_order 场景，使用独立测试输入和断言
def test_exception_identity_does_not_depend_on_json_key_order():
    # Saving identical factors with reordered keys is not an edit to an active exception.
    data=calendar()
    # 为 exception_identity_does_not_depend_on_json_key_order 准备 data['models'][0]['exceptions'] 场景数据
    data["models"][0]["exceptions"]=[{"date":"2026-10-19","all_day":True,"label":"holiday",
        "multipliers":{"output_tokens":"0.8","input_tokens":"0.5"}}]
    # 先保存旧日历，再仅改变 JSON 键序；活动豁免身份应保持不变。
    prior=PaygSchedule.model_validate(data)
    # 为 exception_identity_does_not_depend_on_json_key_order 准备 data['models'][0]['exceptions'][0]['multipliers'] 场景数据
    data["models"][0]["exceptions"][0]["multipliers"]={"input_tokens":"0.5","output_tokens":"0.8"}
    # 调用 PaygSchedule.model_validate(…).validate_publication 完成 test_exception_identity_does_not_depend_on_json_key_ord…
    PaygSchedule.model_validate(data).validate_publication(datetime.fromisoformat("2026-10-19T01:00:00+00:00"),prior)
