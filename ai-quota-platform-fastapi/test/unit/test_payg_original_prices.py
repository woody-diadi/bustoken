"""Original-currency billing and calendar cutovers must remain reproducible."""

# 使用明确 UTC 时点和 Decimal 期望值，边界断言不依赖测试机本地时区或浮点误差。
from dataclasses import replace

# 装配 UTC, datetime 依赖，使 test_payg_original_prices 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Decimal 依赖，使 test_payg_original_prices 使用标准接口完成其职责
from decimal import Decimal

# 拒绝分支使用异常断言，成功分支直接调用生产日历和冻结契约。
import pytest

# 复用生产原价、规则解析和快照恢复代码，测试不另写一套计费公式。
from app.domains.accounting.contracts import NormalizedQuantitySnapshot

# 复用真实实现 app.domains.accounting.gateway_pricing，避免在本模块复制其规则
from app.domains.accounting.gateway_pricing import FrozenAttemptPricing

# 复用真实实现 app.domains.accounting.model_prices，避免在本模块复制其规则
from app.domains.accounting.model_prices import PriceDocument

# 复用真实实现 app.domains.accounting.payg_schedule，避免在本模块复制其规则
from app.domains.accounting.payg_schedule import PaygSchedule

# 复用真实实现 app.domains.accounting.pricing_contracts，避免在本模块复制其规则
from app.domains.accounting.pricing_contracts import (
    BillableUsageSnapshot,
    GovernancePricingRuleSnapshot,
    NativeDimensionRateSnapshot,
)

# 复用真实实现 app.domains.accounting.pricing_resolver，避免在本模块复制其规则
from app.domains.accounting.pricing_resolver import GovernancePricingRuleResolver, PricingRuleResolutionContext


def calendar():
    """Sydney working days peak; all remaining local periods use the dimension defaults."""
    # Input/output intentionally differ to catch accidental use of a shared scalar.
    return {
        "timezone": "Australia/Sydney",
        "models": [
            {
                "collection_id": 1,
                "service_tier": "default",
                "default_multipliers": {"input_tokens": "0.5", "output_tokens": "0.8"},
                "weekly": [
                    {
                        "label": "peak",
                        "weekdays": [1, 2, 3, 4, 5],
                        "start": "09:00",
                        "end": "16:00",
                        "multipliers": {"input_tokens": "1", "output_tokens": "2"},
                    }
                ],
                "exceptions": [],
            }
        ],
    }


def rule(**changes):
    """A frozen request binds the enterprise originals and automatic conversion evidence."""
    # 构造带目录和折算身份的完整准入契约，缺少来源的按量规则不作为有效夹具。
    value = GovernancePricingRuleSnapshot(
        id=10,
        enterprise_id=1,
        provider_id=2,
        scope_type="provider_default",
        version_no=1,
        pricing_mode="payg",
        native_unit_kind="currency",
        native_unit_code="USD",
        # 固定折算率 7 与倍率 0.8，使原币种、供应商倍率、分维度峰谷的结果可手算。
        native_to_quota_eq_rate=Decimal("7"),
        upstream_billing_multiplier=Decimal("0.8"),
        effective_from=datetime(2026, 1, 1, tzinfo=UTC),
        checksum="a" * 64,
        catalog_snapshot={"id": 3, "checksum": "b" * 64, "conversion_version_id": 4},
        payg_schedule=calendar(),
        # 两维采用不同百万 Token 原价，防止误将输入价用于输出或忽略分母。
        rate_lines=(
            NativeDimensionRateSnapshot("input_tokens", "token", Decimal(1000000), Decimal(2), 1),
            NativeDimensionRateSnapshot("output_tokens", "token", Decimal(1000000), Decimal(8), 1),
        ),
    )
    # 用独立副本覆盖场景参数，避免不同测试共享可变规则状态。
    return replace(value, **changes)


def test_dimension_formula_and_recovery_keep_admission_time():
    """Crossing the peak boundary during processing cannot change settlement or retries."""
    # Sydney Monday 15:59 is still peak; settlement happens after 16:00.
    admitted = datetime.fromisoformat("2026-10-19T04:59:00+00:00")
    # 为 dimension_formula_and_recovery_keep_admission_time 准备 source 场景数据
    source = rule()
    # 为 dimension_formula_and_recovery_keep_admission_time 准备 estimate 场景数据
    estimate = source.calculate_payg(
        BillableUsageSnapshot({"input_tokens": Decimal(100), "output_tokens": Decimal(50)}),
        collection_id=1,
        occurred_at=admitted,
    )
    # 峰时输入按 1、输出按 2，再乘 0.8 和 7，应得到固定额度结果。
    assert estimate.quota_eq_amount == Decimal("0.0056")
    # 先经 JSON 往返模拟持久化恢复，再用跨过峰谷边界的完成时间结算。
    frozen = FrozenAttemptPricing(2, 5, 6, 1, "default", source, estimate)
    # 为 dimension_formula_and_recovery_keep_admission_time 准备 restored 场景数据
    restored = FrozenAttemptPricing.from_json(frozen.to_json())
    # 保留 actual 的实际执行结果，供 dimension_formula_and_recovery_keep_admission_time 核对行为
    actual = restored.value_actual(
        NormalizedQuantitySnapshot(input_tokens=100, output_tokens=50),
        evidence={},
        occurred_at=datetime.fromisoformat("2026-10-19T06:00:00+00:00"),
    )
    # 恢复后的金额及倍率必须仍属于准入峰时，不能按完成时的谷时重算。
    assert actual.quota_eq_amount == estimate.quota_eq_amount
    # 核对 actual.time_factors 满足 dimension_formula_and_recovery_keep_admission_time 的预期契约
    assert actual.time_factors["multipliers"] == {"input_tokens": "1", "output_tokens": "2"}
    # A new logical request after the boundary gets valley factors from the same published calendar.
    later = source.calculate_payg(
        BillableUsageSnapshot({"input_tokens": Decimal(100), "output_tokens": Decimal(50)}),
        collection_id=1,
        occurred_at=datetime.fromisoformat("2026-10-19T05:00:00+00:00"),
    )
    # 核对 later.quota_eq_amount、Decimal 满足 dimension_formula_and_recovery_keep_admission_time 的预期契约
    assert later.quota_eq_amount == Decimal("0.002352")


def test_future_exception_can_begin_inside_current_peak_and_replaces_weekly():
    """At 14:00, a 15:00 exception is valid; current/past start instants are rejected."""
    # 临时豁免设在当前峰时内部的未来时刻，覆盖用户确认的发布场景。
    data = calendar()
    # 为 future_exception_can_begin_inside_current_peak_and_replaces_weekly 准备 data['models'][0]['exceptions'] 场景数据
    data["models"][0]["exceptions"] = [
        {
            "date": "2026-10-19",
            "start": "15:00",
            "end": "16:00",
            "label": "temporary valley",
            "multipliers": {"input_tokens": "0.25", "output_tokens": "0.4"},
        },
    ]
    # 14:00 发布允许 15:00 开始，但 15:00 发布不满足严格晚于条件。
    schedule = PaygSchedule.model_validate(data)
    # 调用 schedule.validate_publication 完成 test_future_exception_can_begin_inside_current_peak_and_replaces_weekly 此阶段的边…
    schedule.validate_publication(datetime.fromisoformat("2026-10-19T03:00:00+00:00"))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 future_exception_can_begin_inside_current_peak_and_replaces_weekly 通过
    with pytest.raises(ValueError, match="strictly after"):
        # 调用 schedule.validate_publication 完成 test_future_exception_can_begin_inside_current_peak_and_replaces_weekly 此…
        schedule.validate_publication(datetime.fromisoformat("2026-10-19T04:00:00+00:00"))
    # 豁免开始瞬间命中临时谷价，结束瞬间退出，验证左闭右开边界。
    assert (
        schedule.resolve(1, "default", datetime.fromisoformat("2026-10-19T04:00:00+00:00"))["label"]
        == "temporary valley"
    )
    # 核对 schedule.resolve、datetime.fromisoformat 满足 future_exception_can_begin_inside_current_peak_and_replaces_weekly …
    assert schedule.resolve(1, "default", datetime.fromisoformat("2026-10-19T05:00:00+00:00"))["label"] == "default"


def test_full_day_exception_timed_priority_and_expiry():
    """A Sunday publication can exempt all Monday, with a more specific Monday time window."""
    # 同一天同时配置全天假日价与一小时临时峰价，用于验证优先级而非叠乘。
    data = calendar()
    # 为 full_day_exception_timed_priority_and_expiry 准备 data['models'][0]['exceptions'] 场景数据
    data["models"][0]["exceptions"] = [
        {
            "date": "2026-10-19",
            "all_day": True,
            "label": "holiday",
            "multipliers": {"input_tokens": "0.5", "output_tokens": "0.5"},
        },
        {
            "date": "2026-10-19",
            "start": "12:00",
            "end": "13:00",
            "label": "temporary peak",
            "multipliers": {"input_tokens": "2", "output_tokens": "3"},
        },
    ]
    # 在周日发布周一豁免，普通时段命中全天价，临时时段优先覆盖。
    schedule = PaygSchedule.model_validate(data)
    # 调用 schedule.validate_publication 完成 test_full_day_exception_timed_priority_and_expiry 此阶段的边界操作
    schedule.validate_publication(datetime.fromisoformat("2026-10-18T09:00:00+00:00"))
    # 核对 schedule.resolve、datetime.fromisoformat 满足 full_day_exception_timed_priority_and_expiry 的预期契约
    assert schedule.resolve(1, "default", datetime.fromisoformat("2026-10-19T00:00:00+00:00"))["label"] == "holiday"
    # 核对 schedule.resolve、datetime.fromisoformat 满足 full_day_exception_timed_priority_and_expiry 的预期契约
    assert (
        schedule.resolve(1, "default", datetime.fromisoformat("2026-10-19T01:00:00+00:00"))["label"] == "temporary peak"
    )
    # 次日豁免失效后恢复周历，不能把日期规则变成永久覆盖。
    assert schedule.resolve(1, "default", datetime.fromisoformat("2026-10-20T00:00:00+00:00"))["label"] == "peak"
    # Publishing another revision preserves active exceptions exactly, but cannot delete them.
    schedule.validate_publication(datetime.fromisoformat("2026-10-19T00:00:00+00:00"), schedule)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 full_day_exception_timed_priority_and_expiry 通过
    with pytest.raises(ValueError, match="active exception"):
        # 调用 PaygSchedule.model_validate(…).validate_publication 完成 test_full_day_exception_timed_priority_and_expiry 此…
        PaygSchedule.model_validate(calendar()).validate_publication(
            datetime.fromisoformat("2026-10-19T00:00:00+00:00"), schedule
        )


# 覆盖悉尼夏令时跳空和重复的 02:30，两者均不能直接作为日期豁免端点。
@pytest.mark.parametrize("day,clock", [("2026-10-04", "02:30"), ("2026-04-05", "02:30")])
def test_dated_dst_nonexistent_and_ambiguous_boundaries_fail(day, clock):
    """Dated exceptions must have unambiguous actual instants in Australia/Sydney."""
    # 让另一个端点保持有效，仅改变问题时刻以隔离 DST 校验行为。
    data = calendar()
    # 为 dated_dst_nonexistent_and_ambiguous_boundaries_fail 准备 data['models'][0]['exceptions'] 场景数据
    data["models"][0]["exceptions"] = [
        {
            "date": day,
            "label": "DST",
            "start": clock,
            "end": "04:00",
            "multipliers": {"input_tokens": "1", "output_tokens": "1"},
        }
    ]
    # 必须明确拒绝不唯一的实际时点，不能让时区库静默向前或向后调整。
    with pytest.raises(ValueError, match="ambiguous or nonexistent"):
        # 调用 PaygSchedule.model_validate 完成 test_dated_dst_nonexistent_and_ambiguous_boundaries_fail 此阶段的边界操作
        PaygSchedule.model_validate(data)


def test_weekly_overnight_wrap_overlap_and_missing_dimensions_fail():
    """Sunday overnight intersects Monday early morning despite differing ISO start days."""
    # 周日跨夜与周一凌晨的窗口存在交集，即使起始星期不同也必须拒绝。
    data = calendar()
    # 为 weekly_overnight_wrap_overlap_and_missing_dimensions_fail 准备 weekly 场景数据
    weekly = data["models"][0]["weekly"]
    # 通过 weekly.extend 维护 test_weekly_overnight_wrap_overlap_and_missing_dimensions_fail 的阶段集合，使后续成员处理基于最新状态
    weekly.extend(
        [
            {**weekly[0], "weekdays": [7], "start": "23:00", "end": "02:00"},
            {**weekly[0], "weekdays": [1], "start": "01:00", "end": "03:00"},
        ]
    )
    # 重叠检测按循环周段完成，不依赖两个窗口配置顺序。
    with pytest.raises(ValueError, match="overlap"):
        # 调用 PaygSchedule.model_validate 完成 test_weekly_overnight_wrap_overlap_and_missing_dimensions_fail 此阶段的边界操作
        PaygSchedule.model_validate(data)
    # 独立验证倍率维度缺失，不能由默认值或另一个窗口补齐。
    data = calendar()
    # 删除 data['models'][0]['weekly'][0]['multipliers']['output_tokens']
    del data["models"][0]["weekly"][0]["multipliers"]["output_tokens"]
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 weekly_overnight_wrap_overlap_and_missing_dimensions_fail 通过
    with pytest.raises(ValueError, match="same dimensions"):
        # 调用 PaygSchedule.model_validate 完成 test_weekly_overnight_wrap_overlap_and_missing_dimensions_fail 此阶段的边界操作
        PaygSchedule.model_validate(data)


async def test_account_multiplier_inherits_supplier_calendar():
    """An account M override cannot discard the supplier's per-dimension peak factors."""
    # 账号合同只改变倍率，供应商仍提供有区别的输入/输出日历。
    supplier = rule()
    # 为 account_multiplier_inherits_supplier_calendar 准备 account 场景数据
    account = rule(
        id=11,
        scope_type="account_contract",
        provider_account_id=5,
        upstream_billing_multiplier=Decimal("0.6"),
        payg_schedule={},
    )

    # 定义 Source，集中描述该类型的数据与行为
    class Source:
        # 定义异步函数 find_candidates，接收 self, context
        async def find_candidates(self, context):
            # Return both scopes as persistence does; subscription paths remain whole-rule selections.
            return [supplier, account]

    # 使用真实规则解析器确认账号优先级，同时继承供应商日历及版本证据。
    result = await GovernancePricingRuleResolver(Source()).resolve(
        PricingRuleResolutionContext(1, 2, 5, datetime(2026, 10, 19, tzinfo=UTC))
    )
    # 账号身份和倍率保留，日历来源仍能追溯到供应商规则。
    assert result.id == 11 and result.upstream_billing_multiplier == Decimal("0.6")
    # 核对 result.payg_schedule、supplier.payg_schedule 满足 account_multiplier_inherits_supplier_calendar 的预期契约
    assert result.payg_schedule == supplier.payg_schedule
    # 核对 supplier.id、result.supplier_rule_snapshot 满足 account_multiplier_inherits_supplier_calendar 的预期契约
    assert result.supplier_rule_snapshot["id"] == supplier.id


def test_json_rejects_external_formats_duplicates_and_precision_loss():
    """Only a declared custom original-price document is accepted."""
    # 合法样本只含自定义格式及十进制价格字符串，避免外部格式猜测。
    data = {
        "format_version": 1,
        "models": [
            {"model": "demo", "currency": "USD", "prices": {"input_tokens": {"price": "2", "unit_size": "1000000"}}}
        ],
    }
    # 核对 PriceDocument.model_validate(…).models[索引].prices…、PriceDocument… 满足 json_rejects_external_formats_duplicates_…
    assert PriceDocument.model_validate(data).models[0].prices["input_tokens"].price == "2"
    # 外部工具的附加字段必须拒绝，不能静默兼容另一套同步契约。
    with pytest.raises(ValueError):
        # 调用 PriceDocument.model_validate 完成 test_json_rejects_external_formats_duplicates_and_precision_loss 此阶段的边界操作
        PriceDocument.model_validate({**data, "lastSyncError": "Failed to fetch"})
    # 重复模型/档位不能依靠最后一条获胜，否则导入顺序会影响价格。
    with pytest.raises(ValueError, match="duplicate"):
        # 调用 PriceDocument.model_validate 完成 test_json_rejects_external_formats_duplicates_and_precision_loss 此阶段的边界操作
        PriceDocument.model_validate({**data, "models": data["models"] * 2})
    # 超出数据库十二位小数精度的价格必须报错，不能入库时静默舍入。
    data["models"][0]["prices"]["input_tokens"]["price"] = "0.0000000000001"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 json_rejects_external_formats_duplicates_and_precision_loss 通过
    with pytest.raises(ValueError):
        # 调用 PriceDocument.model_validate 完成 test_json_rejects_external_formats_duplicates_and_precision_loss 此阶段的边界操作
        PriceDocument.model_validate(data)
