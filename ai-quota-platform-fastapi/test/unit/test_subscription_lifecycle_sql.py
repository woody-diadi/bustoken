"""覆盖测试模块 test subscription lifecycle sql 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_subscription_lifecycle_sql 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 UTC, datetime 依赖，使 test_subscription_lifecycle_sql 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Decimal 依赖，使 test_subscription_lifecycle_sql 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_subscription_lifecycle_sql 使用标准接口完成其职责
from types import SimpleNamespace

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import load_domain_models

# 复用真实实现 app.domains.costing.background，避免在本模块复制其规则
from app.domains.costing.background import SubscriptionScheduleDefinition

# 复用真实实现 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import BillingCycleBoundary

# 复用真实实现 app.domains.costing.lifecycle，避免在本模块复制其规则
from app.domains.costing.lifecycle import SqlAlchemySubscriptionLifecycle

# 复用真实实现 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import SubscriptionBillingCycle, SubscriptionCostPeriod

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 app.domains.supply.subscription_models，避免在本模块复制其规则
from app.domains.supply.subscription_models import ProviderSubscriptionProductVersion


# 准备 UTC，作为当前流程的中间状态或输出数据。
UTC = UTC
# 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
load_domain_models()


# 业务意图：封装测试场景使用的类型 _Result 状态、数据或协议替身。
class _Result:
    """封装测试场景使用的类型 _Result 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, value):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.value，作为当前流程的中间状态或输出数据。
        self.value = value

    # 业务意图：为测试场景构造 方法 scalars 所需的输入、状态或替身。
    def scalars(self):
        """为测试场景构造 方法 scalars 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：为测试场景构造 方法 all 所需的输入、状态或替身。
    def all(self):
        """为测试场景构造 方法 all 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return list(self.value)

    # 业务意图：为测试场景构造 方法 one 所需的输入、状态或替身。
    def one(self):
        """为测试场景构造 方法 one 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.value

    # 业务意图：为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。
    def scalar_one_or_none(self):
        """为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.value


# 业务意图：封装测试场景使用的类型 _Context 状态、数据或协议替身。
class _Context:
    """封装测试场景使用的类型 _Context 状态、数据或协议替身。"""

    # 业务意图：为测试场景构造 方法 __aenter__ 所需的输入、状态或替身。
    async def __aenter__(self):
        """为测试场景构造 方法 __aenter__ 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：为测试场景构造 方法 __aexit__ 所需的输入、状态或替身。
    async def __aexit__(self, *args):
        """为测试场景构造 方法 __aexit__ 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False


# 业务意图：封装测试场景使用的类型 _Session 状态、数据或协议替身。
class _Session(_Context):
    """封装测试场景使用的类型 _Session 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, results, *, enterprise=None, product_version=None):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.results，供后续业务分支继续处理。
        self.results = list(results)
        # 准备 self.enterprise，作为当前流程的中间状态或输出数据。
        self.enterprise = enterprise
        # 准备 self.product_version，作为当前流程的中间状态或输出数据。
        self.product_version = product_version
        # 准备 self.added，作为当前流程的中间状态或输出数据。
        self.added = []
        # 准备 self.flushes，作为当前流程的中间状态或输出数据。
        self.flushes = 0

    # 业务意图：为测试场景构造 方法 begin 所需的输入、状态或替身。
    def begin(self):
        """为测试场景构造 方法 begin 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _Context()

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _Result(self.results.pop(0))

    # 业务意图：为测试场景构造 方法 scalar 所需的输入、状态或替身。
    async def scalar(self, statement):
        """为测试场景构造 方法 scalar 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.results.pop(0)

    # 业务意图：为测试场景构造 方法 get 所需的输入、状态或替身。
    async def get(self, model, identity):
        """为测试场景构造 方法 get 所需的输入、状态或替身。"""
        # 根据 model is Enterprise 选择对应业务分支。
        if model is Enterprise:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self.enterprise
        # 根据 model is ProviderSubscriptionProductVersion 选择对应业务分支。
        if model is ProviderSubscriptionProductVersion:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self.product_version
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 业务意图：为测试场景构造 方法 add 所需的输入、状态或替身。
    def add(self, model):
        """为测试场景构造 方法 add 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.added.append(model)

    # 业务意图：为测试场景构造 方法 flush 所需的输入、状态或替身。
    async def flush(self):
        """为测试场景构造 方法 flush 所需的输入、状态或替身。"""
        # 准备 self.flushes，作为当前流程的中间状态或输出数据。
        self.flushes += 1
        # 遍历 enumerate(self.added, start=1)，逐项执行当前集合的处理逻辑。
        for index, model in enumerate(self.added, start=1):
            # 根据 isinstance(model, SubscriptionBillingCycle) and model.id is None 选择对应业务分支。
            if isinstance(model, SubscriptionBillingCycle) and model.id is None:
                # 准备 model.id，作为当前流程的中间状态或输出数据。
                model.id = 100 + index


# 业务意图：封装测试场景使用的类型 _Factory 状态、数据或协议替身。
class _Factory:
    """封装测试场景使用的类型 _Factory 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, session):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.session，作为当前流程的中间状态或输出数据。
        self.session = session

    # 业务意图：为测试场景构造 方法 __call__ 所需的输入、状态或替身。
    def __call__(self):
        """为测试场景构造 方法 __call__ 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.session


# 业务意图：为测试场景构造 方法 _version 所需的输入、状态或替身。
def _version(**overrides):
    """为测试场景构造 方法 _version 所需的输入、状态或替身。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        "id": 7,
        "enterprise_id": 1,
        "provider_account_id": 9,
        "status": "active",
        "cost_mode": "subscription",
        "subscription_fee_amount": Decimal("1200"),
        "settlement_currency": "CNY",
        "billing_interval": "monthly",
        "billing_interval_count": 1,
        "billing_cycle_anchor_at": datetime(2026, 1, 15),
        "billing_timezone": "Asia/Shanghai",
        "custom_billing_rrule": None,
        "recognition_method": "calendar_month_straight_line",
        "subscription_product_version_id": 11,
        "effective_from": datetime(2026, 1, 15),
        "effective_to": None,
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(overrides)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(**values)


# 业务意图：验证 方法 test_due_schedule_resumes_from_last_materialized_boundary 覆盖的业务场景、约束条件和异常边界。
async def test_due_schedule_resumes_from_last_materialized_boundary() -> None:
    """验证 方法 test_due_schedule_resumes_from_last_materialized_boundary 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _version 获取 version，供后续业务分支继续处理。
    version = _version()
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session([[version], (datetime(2026, 3, 15), 2)])
    # 调用 SqlAlchemySubscriptionLifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = SqlAlchemySubscriptionLifecycle(_Factory(session), late_arrival_grace_seconds=60)

    # 调用 due_schedules 获取 schedules，供后续业务分支继续处理。
    schedules = await lifecycle.due_schedules(through=datetime(2026, 5, 1, tzinfo=UTC))

    # 保证内部不变量成立，避免无效状态继续传播。
    assert schedules == (
        SubscriptionScheduleDefinition(
            cost_version_id=7,
            anchor_at=datetime(2026, 3, 15, tzinfo=UTC),
            timezone_name="Asia/Shanghai",
            billing_interval="monthly",
            interval_count=1,
            custom_billing_rrule=None,
            next_cycle_no=3,
        ),
    )


# 业务意图：验证 方法 test_append_cycle_freezes_fx_and_materializes_calendar_periods 覆盖的业务场景、约束条件和异常边界。
async def test_append_cycle_freezes_fx_and_materializes_calendar_periods() -> None:
    """验证 方法 test_append_cycle_freezes_fx_and_materializes_calendar_periods 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _version 获取 version，供后续业务分支继续处理。
    version = _version()
    # 调用 SimpleNamespace 获取 enterprise，供后续业务分支继续处理。
    enterprise = SimpleNamespace(
        base_currency="CNY", cost_rounding_scale=6, cost_rounding_mode="ROUND_HALF_UP", is_active=True
    )
    # 调用 SimpleNamespace 获取 product_version，供后续业务分支继续处理。
    product_version = SimpleNamespace(
        id=11,
        enterprise_id=1,
        provider_id=2,
        status="published",
        checksum="a" * 64,
        subscription_amount=Decimal("1200"),
        payment_currency="CNY",
        billing_interval="monthly",
        billing_interval_count=1,
        custom_billing_rrule=None,
    )
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session(
        [version, None],
        enterprise=enterprise,
        product_version=product_version,
    )
    # 调用 SqlAlchemySubscriptionLifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = SqlAlchemySubscriptionLifecycle(_Factory(session), late_arrival_grace_seconds=3600)
    # 调用 SubscriptionScheduleDefinition 获取 schedule，供后续业务分支继续处理。
    schedule = SubscriptionScheduleDefinition(
        7, datetime(2026, 1, 15, tzinfo=UTC), "Asia/Shanghai", "monthly", 1, None, 1
    )
    # 调用 BillingCycleBoundary 获取 boundary，供后续业务分支继续处理。
    boundary = BillingCycleBoundary(1, datetime(2026, 1, 15, tzinfo=UTC), datetime(2026, 3, 15, tzinfo=UTC))

    # 保证内部不变量成立，避免无效状态继续传播。
    assert await lifecycle.append_cycles(schedule, (boundary,)) == 1

    # 调用 next 获取 cycle，供后续业务分支继续处理。
    cycle = next(item for item in session.added if isinstance(item, SubscriptionBillingCycle))
    # 准备 periods，作为当前流程的中间状态或输出数据。
    periods = [item for item in session.added if isinstance(item, SubscriptionCostPeriod)]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cycle.base_fee_amount == Decimal("1200.000000000000000000")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cycle.idle_base_cost == cycle.base_fee_amount
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cycle.fx_rate_to_base == Decimal("1")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "governance_pricing_rule_id" not in cycle.__table__.c
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(periods) == 3
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sum((item.recognition_base_amount for item in periods), Decimal("0")) == cycle.base_fee_amount
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(item.subscription_cycle_id == cycle.id for item in periods)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(item.idle_base_cost == item.recognition_base_amount for item in periods)




# 业务意图：验证 方法 test_ready_transition_updates_direct_cycles_and_formal_periods 覆盖的业务场景、约束条件和异常边界。
async def test_ready_transition_updates_direct_cycles_and_formal_periods() -> None:
    """验证 方法 test_ready_transition_updates_direct_cycles_and_formal_periods 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 cycle，供后续业务分支继续处理。
    cycle = SimpleNamespace(status="open", version=1)
    # 调用 SimpleNamespace 获取 period，供后续业务分支继续处理。
    period = SimpleNamespace(status="open", version=4)
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session([[cycle], [period]])
    # 调用 SqlAlchemySubscriptionLifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = SqlAlchemySubscriptionLifecycle(_Factory(session), late_arrival_grace_seconds=0)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert await lifecycle.mark_finished_cycles_ready(at=datetime(2026, 8, 8, tzinfo=UTC)) == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (cycle.status, cycle.version) == ("ready", 2)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (period.status, period.version) == ("ready", 5)
