"""Behavioral coverage for dashboard comparison windows and trend granularity."""

# 模块说明：实现 test_analytics_api 的职责、边界和可观察行为。

# 日期桶必须保留数据库返回的 date 类型，才能捕获 JSON 编码阶段的回归。
from datetime import date, datetime

# 装配 Decimal 依赖，使 test_analytics_api 使用标准接口完成其职责
from decimal import Decimal

# 装配 json 依赖，使 test_analytics_api 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_analytics_api 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_analytics_api 使用标准接口完成其职责
import pytest

# 装配 Request 依赖，使 test_analytics_api 使用标准接口完成其职责
from starlette.requests import Request

# 复用真实实现 app.domains.analytics.api，避免在本模块复制其规则
from app.domains.analytics.api import (
    _comparison_period,
    analytics_overview,
    analytics_trend,
)


# 业务意图：封装测试场景使用的类型 _Result 状态、数据或协议替身。
class _Result:
    """封装测试场景使用的类型 _Result 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, *, row=None, rows=None):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self._row，作为当前流程的中间状态或输出数据。
        self._row = row
        # 准备 self._rows，作为当前流程的中间状态或输出数据。
        self._rows = rows or []

    # 业务意图：为测试场景构造 方法 one 所需的输入、状态或替身。
    def one(self):
        """为测试场景构造 方法 one 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._row

    # 业务意图：为测试场景构造 方法 all 所需的输入、状态或替身。
    def all(self):
        """为测试场景构造 方法 all 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._rows


# 业务意图：封装测试场景使用的类型 _Session 状态、数据或协议替身。
class _Session:
    """封装测试场景使用的类型 _Session 状态、数据或协议替身。"""

    async def get(self, model: type, identity: int):
        """Provide the authoritative calendar alongside queued analytics results."""

        # Analytics queries now read the selected enterprise before their aggregation statements.
        from app.domains.platform.models.enterprise import Enterprise

        # 核对 model、Enterprise 满足 get 的预期契约
        assert model is Enterprise
        # 将 Enterprise、identity 交还调用方，作为 get 的处理结果
        return Enterprise(id=identity, financial_timezone="Asia/Shanghai")

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, results):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.results，供后续业务分支继续处理。
        self.results = list(results)
        # 准备 self.statements，作为当前流程的中间状态或输出数据。
        self.statements = []

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.statements.append(statement)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.results.pop(0)


# 业务意图：为测试场景构造 方法 _request 所需的输入、状态或替身。
def _request(path: str) -> Request:
    """为测试场景构造 方法 _request 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return Request({"type": "http", "method": "GET", "path": path, "headers": []})


# 业务意图：为测试场景构造 方法 _admin 所需的输入、状态或替身。
def _admin():
    """为测试场景构造 方法 _admin 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(role="admin", enterprise_id=None, department_id=None, id=1)


# 业务意图：验证 方法 test_comparison_period_is_immediately_before_current_window 覆盖的业务场景、约束条件和异常边界。
def test_comparison_period_is_immediately_before_current_window() -> None:
    """验证 方法 test_comparison_period_is_immediately_before_current_window 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 datetime 获取 start，供后续业务分支继续处理。
    start = datetime(2026, 7, 8)
    # 调用 datetime 获取 end，供后续业务分支继续处理。
    end = datetime(2026, 7, 15)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert _comparison_period(start, end) == (datetime(2026, 7, 1), start)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _comparison_period(None, end) is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _comparison_period(end, start) is None


# 业务意图：验证 方法 test_overview_returns_previous_period_metrics 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_overview_returns_previous_period_metrics() -> None:
    """验证 方法 test_overview_returns_previous_period_metrics 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 current_usage，作为当前流程的中间状态或输出数据。
    current_usage = (10, 100, 50, 20, 10, 5, 12.5, 8, 2, 3, 2, 10)
    # 准备 previous_usage，作为当前流程的中间状态或输出数据。
    previous_usage = (5, 40, 20, 5, 2, 1, 9.5, 4, 1, 2, 1, 5)
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session(
        [
            _Result(row=current_usage),
            _Result(row=previous_usage),
            _Result(row=(Decimal("20"), Decimal("8"), Decimal("2"))),
            _Result(rows=[("CNY", "payg_usage", Decimal("3"), Decimal("2"))]),
            _Result(rows=[("CNY", 1)]),
        ]
    )

    # 调用 analytics_overview 获取 response，供后续业务分支继续处理。
    response = await analytics_overview(
        request=_request("/api/v1/analytics/overview"),
        enterprise_id=3,
        start_at=datetime(2026, 7, 8),
        end_at=datetime(2026, 7, 15),
        department_id=None,
        project_id=None,
        user_id=None,
        access_key_id=None,
        provider_id=None,
        provider_account_id=None,
        requested_model_raw=None,
        client_type=None,
        availability_mode=None,
        cost_mode=None,
        usage_quality=None,
        stream=None,
        db=session,
        current_user=_admin(),
    )

    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload = json.loads(response.body)["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["governance_usage"]["requests"] == 10
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["governance_usage_previous"]["requests"] == 5
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["governance_usage"]["total_tokens"] == 185
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["governance_usage_previous"]["total_tokens"] == 68
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["governance_usage_previous"]["quota_eq_amount"] == "9.5"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["actual_cost"]["by_base_currency"][0]["recognized_base_cost"] == "3"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["actual_cost"]["by_base_currency"][0]["payg_base_cost"] == "3"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["actual_cost"]["by_base_currency"][0]["pending_subscription_allocation_count"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["quota_utilization"]["utilization_ratio"] == "0.5"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["previous_period_start"] == "2026-07-01T00:00:00+00:00"


# 业务意图：验证 方法 test_hour_trend_uses_hourly_projection_and_returns_previous_items 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_hour_trend_uses_hourly_projection_and_returns_previous_items() -> None:
    """验证 方法 test_hour_trend_uses_hourly_projection_and_returns_previous_items 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session(
        [
            _Result(rows=[(datetime(2026, 7, 8, 10), 4, 80, 1.25)]),
            _Result(rows=[(datetime(2026, 7, 8, 10), "CNY", Decimal("3"), Decimal("2"))]),
            _Result(rows=[(datetime(2026, 7, 1, 10), 2, 30, 0.75)]),
            _Result(rows=[(datetime(2026, 7, 1, 10), "CNY", Decimal("1"), Decimal("1"))]),
        ]
    )

    # 调用 analytics_trend 获取 response，供后续业务分支继续处理。
    response = await analytics_trend(
        request=_request("/api/v1/analytics/trend"),
        enterprise_id=3,
        start_at=datetime(2026, 7, 8),
        end_at=datetime(2026, 7, 15),
        project_id=None,
        department_id=None,
        provider_id=None,
        granularity="hour",
        db=session,
        current_user=_admin(),
    )

    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload = json.loads(response.body)["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["granularity"] == "hour"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["items"][0]["tokens"] == 80
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["previous_items"][0]["requests"] == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["items"][0]["actual_cost_by_base_currency"][0]["recognized_base_cost"] == "3"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert any("usage_records" in str(statement) for statement in session.statements)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert any("usage_cost_entries" in str(statement) for statement in session.statements)


# 对照三种权限及空序列，确保日期修复覆盖实际 JSON 响应而非仅验证查询结果。
@pytest.mark.parametrize("role", ["admin", "enterprise_owner", "department_admin"])
@pytest.mark.parametrize("granularity", ["day", "hour"])
@pytest.mark.parametrize("has_usage", [True, False], ids=["nonempty", "empty"])
@pytest.mark.asyncio
async def test_trend_encodes_database_buckets_for_each_role(role: str, granularity: str, has_usage: bool) -> None:
    """验证真实日期桶和小时字符串在当前、对比窗口中的 JSON 输出及成本脱敏。"""
    # MySQL DATE 返回 date，DATE_FORMAT 返回字符串；不预先格式化日期以免掩盖故障。
    buckets = (
        [date(2026, 7, 8), date(2026, 7, 1)] if granularity == "day" else ["2026-07-08 10:00:00", "2026-07-01 10:00:00"]
    )
    # 部门管理员不查询成本，因此替身结果必须与真实权限分支的查询次序一致。
    cost_visible = role != "department_admin"
    # 保留 results 的实际执行结果，供 trend_encodes_database_buckets_for_each_role 核对行为
    results = []
    # 逐轮处理 buckets，使 test_trend_encodes_database_buckets_for_each_role 按声明的范围推进
    for bucket in buckets:
        # 用量保留非零请求、token 和小数额度，验证日期转换不损失相邻聚合字段。
        results.append(_Result(rows=[(bucket, 4, 80, Decimal("1.25"))] if has_usage else []))
        # 依据 cost_visible 区分处理路径，保证 test_trend_encodes_database_buckets_for_each_role 只执行适用分支
        if cost_visible:
            # 成本使用同一桶，确保序列化后仍合并到用量行。
            results.append(_Result(rows=[(bucket, "CNY", Decimal("3"), Decimal("2"))] if has_usage else []))
    # 所有数据库访问均由内存替身接管，角色属性仍沿用实际权限筛选逻辑。
    session = _Session(results)
    # 为 trend_encodes_database_buckets_for_each_role 准备 user 场景数据
    user = SimpleNamespace(role=role, enterprise_id=3, department_id=7, id=1)
    # 保留 response 的实际执行结果，供 trend_encodes_database_buckets_for_each_role 核对行为
    response = await analytics_trend(
        request=_request("/api/v1/analytics/trend"),
        enterprise_id=3,
        start_at=datetime(2026, 7, 8),
        end_at=datetime(2026, 7, 15),
        project_id=None,
        department_id=None,
        provider_id=None,
        granularity=granularity,
        db=session,
        current_user=user,
    )
    # 读取真正 JSONResponse 的字节正文，避免框架或测试提前转换 date 导致假通过。
    assert response.status_code == 200
    # 为 trend_encodes_database_buckets_for_each_role 准备 payload 场景数据
    payload = json.loads(response.body)["data"]
    # 核对 granularity、payload 满足 trend_encodes_database_buckets_for_each_role 的预期契约
    assert payload["granularity"] == granularity
    # 核对 payload、cost_visible 满足 trend_encodes_database_buckets_for_each_role 的预期契约
    assert payload["actual_cost_redacted"] is (not cost_visible)
    # 核对 session.results 满足 trend_encodes_database_buckets_for_each_role 的预期契约
    assert not session.results
    # 当前与前期都必须输出完整结果，空数据则保持空数组。
    for field, bucket in zip(("items", "previous_items"), buckets, strict=True):
        # 为 trend_encodes_database_buckets_for_each_role 准备 expected_items 场景数据
        expected_items = []
        # 依据 has_usage 区分处理路径，保证 test_trend_encodes_database_buckets_for_each_role 只执行适用分支
        if has_usage:
            # 日期采用 ISO 自然日，小时字符串原样保留；金额仍按已有协议输出字符串。
            expected_items = [
                {
                    "bucket": str(bucket),
                    "requests": 4,
                    "tokens": 80,
                    "quota_eq_amount": "1.25",
                    "actual_cost_by_base_currency": [
                        {
                            "base_currency": "CNY",
                            "recognized_base_cost": "3",
                            "statement_confirmed_base_cost": "2",
                        }
                    ]
                    if cost_visible
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else [],
                }
            ]
        # 完整比较也验证没有因成本合并生成重复桶。
        assert payload[field] == expected_items


# 业务意图：验证 方法 test_filtered_hour_trend_falls_back_to_usage_records 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_filtered_hour_trend_falls_back_to_usage_records() -> None:
    """验证 方法 test_filtered_hour_trend_falls_back_to_usage_records 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session([_Result(rows=[]), _Result(rows=[]), _Result(rows=[]), _Result(rows=[])])

    # 调用 analytics_trend 完成当前阶段的外部交互或状态处理。
    await analytics_trend(
        request=_request("/api/v1/analytics/trend"),
        enterprise_id=3,
        start_at=datetime(2026, 7, 8),
        end_at=datetime(2026, 7, 15),
        project_id=9,
        department_id=None,
        provider_id=None,
        granularity="hour",
        db=session,
        current_user=_admin(),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert any("usage_records" in str(statement) for statement in session.statements)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert any("usage_cost_entries" in str(statement) for statement in session.statements)
