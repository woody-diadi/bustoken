"""Immutable calendar views preserve the existing evaluator's DST and precedence semantics."""

# Tests compare the original algorithm and its immutable read-only input view without SQL or upstream IO.
from dataclasses import FrozenInstanceError, replace

# 装配 datetime 依赖，使 test_pricing_calendar 使用标准接口完成其职责
from datetime import datetime

# 装配 patch 依赖，使 test_pricing_calendar 使用标准接口完成其职责
from unittest.mock import patch

# 装配 pytest 依赖，使 test_pricing_calendar 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting.payg_schedule，避免在本模块复制其规则
from app.domains.accounting.payg_schedule import PaygSchedule

# 复用真实实现 app.domains.accounting.pricing_calendar，避免在本模块复制其规则
from app.domains.accounting.pricing_calendar import ValidatedCalendar, calendar_json

# 复用真实实现 test.unit.test_payg_original_prices，避免在本模块复制其规则
from test.unit.test_payg_original_prices import rule


@pytest.mark.parametrize(
    "instant",
    [
        "2030-01-06T23:59:00+00:00",
        "2030-01-07T00:00:00+00:00",
        "2030-01-07T01:00:00+00:00",
        "2030-01-07T02:00:00+00:00",
        "2030-01-07T03:00:00+00:00",
        "2030-01-08T00:00:00+00:00",
    ],
)
@pytest.mark.parametrize("model_id,tier", [(1, "default"), (2, "default"), (1, "priority")])
def test_immutable_view_matches_week_wrap_dated_priority_and_half_open(instant, model_id, tier):
    """Specificity only breaks priority ties; timed exceptions still override whole-day/weekly rules."""
    # Sunday overnight wraps into Monday; explicit Monday windows exercise boundaries and fallback.
    payload = {
        "models": [
            {
                "default_multipliers": {"input_tokens": "1"},
                "weekly": [
                    {
                        "label": "wrap",
                        "weekdays": [7],
                        "start": "23:00",
                        "end": "03:00",
                        "multipliers": {"input_tokens": "2"},
                    }
                ],
                "exceptions": [
                    {"date": "2030-01-07", "label": "day", "all_day": True, "multipliers": {"input_tokens": "3"}},
                    {
                        "date": "2030-01-07",
                        "label": "timed",
                        "start": "01:00",
                        "end": "02:00",
                        "multipliers": {"input_tokens": "4"},
                    },
                ],
            },
            {"collection_id": 1, "default_multipliers": {"input_tokens": "5"}},
        ]
    }
    # 为 immutable_view_matches_week_wrap_dated_priority_and_half_open 准备 (parsed, frozen) 场景数据
    parsed, frozen = PaygSchedule.model_validate(payload), ValidatedCalendar(payload)
    # Both paths call the sole evaluator; normalized evidence also has identical JSON values.
    at = datetime.fromisoformat(instant)
    # 核对 frozen.resolve、model_id、tier、at、parsed.resolve 满足 immutable_view_matches_week_wrap_dated_priority_and_half_ope…
    assert frozen.resolve(model_id, tier, at) == parsed.resolve(model_id, tier, at)
    # 核对 calendar_json、frozen、parsed.model_dump 满足 immutable_view_matches_week_wrap_dated_priority_and_half_open 的预期契约
    assert calendar_json(frozen) == parsed.model_dump(mode="json")


@pytest.mark.parametrize(
    "instant",
    [
        "2026-03-08T06:59:00+00:00",
        "2026-03-08T07:00:00+00:00",
        "2026-11-01T05:30:00+00:00",
        "2026-11-01T06:30:00+00:00",
        "2026-11-01T08:00:00+00:00",
    ],
)
def test_immutable_weekly_calendar_preserves_dst_wall_time(instant):
    """DST skips/repeats retain the original weekly wall-time interpretation."""
    # A repeated local hour must receive the same factor in both folds.
    payload = {
        "timezone": "America/New_York",
        "models": [
            {
                "default_multipliers": {"input_tokens": "1"},
                "weekly": [
                    {
                        "label": "dst",
                        "weekdays": [7],
                        "start": "01:00",
                        "end": "03:00",
                        "multipliers": {"input_tokens": "2"},
                    }
                ],
            }
        ],
    }
    # 为 immutable_weekly_calendar_preserves_dst_wall_time 准备 at 场景数据
    at = datetime.fromisoformat(instant)
    # 核对 ValidatedCalendar(…).resolve、at、PaygSchedule.model_validate(…).r… 满足 immutable_weekly_calendar_preserves_dst_w…
    assert ValidatedCalendar(payload).resolve(1, "default", at) == PaygSchedule.model_validate(payload).resolve(
        1, "default", at
    )


def test_validated_calendar_is_reused_without_revalidation_and_output_is_detached():
    """Internal rule replacement reuses only already validated immutable evidence."""
    # The incoming data is copied before reuse, including nested input dicts and output lists.
    source = {"models": [{"default_multipliers": {"input_tokens": "2"}}]}
    # 为 validated_calendar_is_reused_without_revalidation_and_output_is_detached 准备 snapshot 场景数据
    snapshot = rule(payg_schedule=source)
    # 为 validated_calendar_is_reused_without_revalidation_and_output_is_detached 准备 source['models'][0]['default_multip…
    source["models"][0]["default_multipliers"]["input_tokens"] = "9"
    # 把资源使用限定在 patch.object(PaygSchedule, 'model_validate', side… 内，退出时交还上下文管理器收尾
    with patch.object(PaygSchedule, "model_validate", side_effect=AssertionError("unexpected revalidation")):
        # 为 validated_calendar_is_reused_without_revalidation_and_output_is_detached 准备 other 场景数据
        other = replace(snapshot, checksum="a" * 64)
        # 核对 other.payg_schedule、snapshot.payg_schedule 满足 validated_calendar_is_reused_without_revalidation_and_output…
        assert other.payg_schedule is snapshot.payg_schedule
        # 调用 snapshot._schedule_for_calculation 完成 test_validated_calendar_is_reused_without_revalidation_and_output_is…
        snapshot._schedule_for_calculation()
    # A frozen attribute view cannot be changed even through its private model reference.
    with pytest.raises((FrozenInstanceError, AttributeError, TypeError)):
        # 为 validated_calendar_is_reused_without_revalidation_and_output_is_detached 准备 snapshot._validated_schedule._m…
        snapshot._validated_schedule._model.timezone = "UTC"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 validated_calendar_is_reused_without_revalidation_and_output_is_detached 通过
    with pytest.raises(TypeError):
        # 为 validated_calendar_is_reused_without_revalidation_and_output_is_detached 准备 snapshot.payg_schedule['models'…
        snapshot.payg_schedule["models"][0]["default_multipliers"]["input_tokens"] = "9"
    # 保留 output 的实际执行结果，供 validated_calendar_is_reused_without_revalidation_and_output_is_detached 核对行为
    output = snapshot.to_json()
    # 保留 output['payg_schedule']['models'][0]['default_multipli… 的实际执行结果，供 validated_calendar_is_reused_without_revalid…
    output["payg_schedule"]["models"][0]["default_multipliers"]["input_tokens"] = "9"
    # 核对 other.to_json 满足 validated_calendar_is_reused_without_revalidation_and_output_is_detached 的预期契约
    assert other.to_json()["payg_schedule"]["models"][0]["default_multipliers"]["input_tokens"] == "2"
