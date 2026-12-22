"""覆盖测试模块 test sla operations runtime 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_sla_operations_runtime 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 datetime, timedelta 依赖，使 test_sla_operations_runtime 使用标准接口完成其职责
from datetime import datetime, timedelta

# 装配 Decimal 依赖，使 test_sla_operations_runtime 使用标准接口完成其职责
from decimal import Decimal

# 装配 Path 依赖，使 test_sla_operations_runtime 使用标准接口完成其职责
from pathlib import Path

# 装配 SimpleNamespace 依赖，使 test_sla_operations_runtime 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_sla_operations_runtime 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.analytics，避免在本模块复制其规则
from app.domains.analytics import sla_api, sla_service

# 复用真实实现 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError


# 此模块验证既有内容/角色行为，授权准入由独立真实签名场景覆盖。
pytestmark = pytest.mark.usefixtures("licensed_sla_content")


# 业务意图：封装测试场景使用的类型 Result 状态、数据或协议替身。
class Result:
    """封装测试场景使用的类型 Result 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, rows):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.rows，供后续业务分支继续处理。
        self.rows = list(rows)

    # 业务意图：为测试场景构造 方法 scalars 所需的输入、状态或替身。
    def one(self):
        """Return the checked aggregate from the shared query preflight."""
        # 核对 len、self.rows 满足 one 的预期契约
        assert len(self.rows) == 1
        # 将 self.rows 交还调用方，作为 one 的处理结果
        return self.rows[0]

    def mappings(self):
        """Expose named rows for shared keyset membership queries."""
        # 将 self 交还调用方，作为 mappings 的处理结果
        return self

    def scalars(self):
        """为测试场景构造 方法 scalars 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：为测试场景构造 方法 all 所需的输入、状态或替身。
    def all(self):
        """为测试场景构造 方法 all 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return list(self.rows)

    # 业务意图：为测试场景构造 方法 __iter__ 所需的输入、状态或替身。
    def __iter__(self):
        """为测试场景构造 方法 __iter__ 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return iter(self.rows)


# 业务意图：封装测试场景使用的类型 Database 状态、数据或协议替身。
class Database:
    """封装测试场景使用的类型 Database 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, *, execute_results=(), scalar_results=(), objects=None):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.execute_results，供后续业务分支继续处理。
        self.execute_results = list(execute_results)
        # 调用 list 获取 self.scalar_results，供后续业务分支继续处理。
        self.scalar_results = list(scalar_results)
        # 准备 self.objects，作为当前流程的中间状态或输出数据。
        self.objects = objects or {}
        # 准备 self.added，作为当前流程的中间状态或输出数据。
        self.added = []
        # 准备 self.flush_count，作为当前流程的中间状态或输出数据。
        self.flush_count = 0

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return Result(self.execute_results.pop(0))

    # 业务意图：为测试场景构造 方法 scalar 所需的输入、状态或替身。
    async def scalar(self, _statement):
        """为测试场景构造 方法 scalar 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.scalar_results.pop(0)

    # 业务意图：为测试场景构造 方法 get 所需的输入、状态或替身。
    async def get(self, _model, object_id):
        """为测试场景构造 方法 get 所需的输入、状态或替身。"""

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        # Calendar resolution requires an actual enterprise owner even for aggregate-only fixtures.
        from app.domains.platform.models.enterprise import Enterprise

        # 根据 _model、Enterprise 识别可提前完成的路径，避免继续执行后续步骤
        if _model is Enterprise:
            # 将 Enterprise、object_id 交还调用方，作为 get 的处理结果
            return Enterprise(id=object_id, financial_timezone="UTC")
        # 将 self.objects.get、object_id 交还调用方，作为 get 的处理结果
        return self.objects.get(object_id)

    # 业务意图：为测试场景构造 方法 add 所需的输入、状态或替身。
    def add(self, value):
        """为测试场景构造 方法 add 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.added.append(value)

    # 业务意图：为测试场景构造 方法 flush 所需的输入、状态或替身。
    async def flush(self):
        """为测试场景构造 方法 flush 所需的输入、状态或替身。"""
        # 准备 self.flush_count，作为当前流程的中间状态或输出数据。
        self.flush_count += 1


# 业务意图：为测试场景构造 方法 account 所需的输入、状态或替身。
def account(**overrides):
    """为测试场景构造 方法 account 所需的输入、状态或替身。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        "id": 11,
        "account_label": "primary",
        "enterprise_id": 7,
        "provider_id": 3,
        "scope": "enterprise",
        "scope_key": "enterprise:7",
        "manual_status": "enabled",
        "last_probe_status": "healthy",
        "last_probe_at": datetime(2026, 8, 11, 11, 59),
        "last_probe_latency_ms": 42,
        "last_probe_code": "ok",
        "last_probe_message": None,
        "updated_at": None,
        "version": 1,
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(overrides)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(**values)


# 业务意图：为测试场景构造 方法 runtime 所需的输入、状态或替身。
def runtime(**overrides):
    """为测试场景构造 方法 runtime 所需的输入、状态或替身。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        "circuit_state": "closed",
        "rate_limited_until": None,
        "temp_unavailable_until": None,
        "failure_score": 0,
        "reason": None,
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(overrides)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(**values)


# 业务意图：为测试场景构造 方法 report_payload 所需的输入、状态或替身。
def report_payload():
    """为测试场景构造 方法 report_payload 所需的输入、状态或替身。"""
    # 准备 summary，作为当前流程的中间状态或输出数据。
    summary = {
        "requests": 2,
        "success_rate": Decimal("0.5"),
        "error_rate": Decimal("0.5"),
        "p50_latency_ms": 10,
        "p95_latency_ms": 20,
        "p99_latency_ms": 20,
        "healthy_accounts": 1,
        "unavailable_pools": 0,
        "watermark_at": datetime(2026, 8, 11, 12),
        "data_fresh_until": datetime(2026, 8, 11, 12),
        "is_stale": False,
    }
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "summary": summary,
        "trends": [],
        "account_health": [],
        "statistical_window": {
            "start_at": datetime(2026, 8, 10, 12),
            "end_at": datetime(2026, 8, 11, 12),
            "timezone": "UTC",
        },
        "watermark_at": summary["watermark_at"],
        "data_fresh_until": summary["data_fresh_until"],
        "is_stale": False,
        "definition_version": sla_service.DEFINITION_VERSION,
    }


# 业务意图：验证 方法 test_health_status_and_condition_helpers_cover_all_states 覆盖的业务场景、约束条件和异常边界。
def test_health_status_and_condition_helpers_cover_all_states() -> None:
    """验证 方法 test_health_status_and_condition_helpers_cover_all_states 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 datetime 获取 now，供后续业务分支继续处理。
    now = datetime(2026, 8, 11, 12)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sla_service._account_health_status(account(manual_status="disabled")) == "unavailable"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sla_service._account_health_status(account(last_probe_status="unauthorized")) == "unavailable"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sla_service._account_health_status(account(last_probe_status="degraded")) == "degraded"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sla_service._account_health_status(account(last_probe_status="healthy")) == "healthy"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sla_service._account_health_status(account(last_probe_status=None)) == "unknown"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sla_service._bucket_start(now.replace(minute=17), "hour").minute == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sla_service._bucket_start(now.replace(hour=17), "day").hour == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sla_service._decimal_ratio(1, 3) == Decimal("0.333333")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sla_service._decimal_ratio(1, 0) == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        len(sla_service._request_conditions(enterprise_id=7, start_at=now, end_at=now, model_id=2, protocol="openai"))
        == 5
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        len(sla_service._attempt_conditions(enterprise_id=7, start_at=now, end_at=now, provider_id=3, account_id=11))
        == 5
    )


# 业务意图：验证 方法 test_account_health_summary_and_trends 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_account_health_summary_and_trends(monkeypatch: pytest.MonkeyPatch) -> None:
    """验证 方法 test_account_health_summary_and_trends 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 datetime 获取 now，供后续业务分支继续处理。
    now = datetime(2026, 8, 11, 12)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_service, "utc_now", lambda: now)
    # 调用 SimpleNamespace 获取 provider，供后续业务分支继续处理。
    provider = SimpleNamespace(id=3, name="Provider")
    # 调用 Database 获取 db，供后续业务分支继续处理。
    db = Database(
        execute_results=[
            [(account(last_probe_status="degraded"), provider)],
            [(1, 100)],
            [{"membership_id": 1, "account_id": 11, "pool_id": 9, "pool_name": "Pool"}],
        ],
        scalar_results=[1],
    )
    # 调用 account_health_rows 获取 health，供后续业务分支继续处理。
    health = await sla_service.account_health_rows(db, enterprise_id=7, page=1, per_page=50)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert health["total"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert health["items"][0]["health_status"] == "degraded"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert health["items"][0]["pools"] == [{"id": 9, "name": "Pool"}]

    # 准备 requests，作为当前流程的中间状态或输出数据。
    requests = [
        SimpleNamespace(status="accounted", failure_code=None, received_at=now - timedelta(minutes=2)),
        SimpleNamespace(status="failed", failure_code="route_unavailable", received_at=now - timedelta(minutes=1)),
    ]
    # 准备 attempts，作为当前流程的中间状态或输出数据。
    attempts = [
        SimpleNamespace(latency_ms=10, prepared_at=now - timedelta(minutes=2), terminal_at=now - timedelta(minutes=1)),
        SimpleNamespace(latency_ms=30, prepared_at=now - timedelta(minutes=1), terminal_at=now),
    ]

    # 业务意图：为测试场景构造 方法 request_rows 所需的输入、状态或替身。
    async def request_rows(_db, **_filters):
        """为测试场景构造 方法 request_rows 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return requests

    # 业务意图：为测试场景构造 方法 attempt_rows 所需的输入、状态或替身。
    async def attempt_rows(_db, **_filters):
        """为测试场景构造 方法 attempt_rows 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return attempts

    # 业务意图：为测试场景构造 方法 health_rows 所需的输入、状态或替身。
    async def health_rows(_db, **_filters):
        """为测试场景构造 方法 health_rows 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"items": [{"account_id": 11, "health_status": "healthy", "last_probe_at": now}], "total": 1}

    # 业务意图：为测试场景构造 方法 unavailable 所需的输入、状态或替身。
    async def unavailable(_db, **_filters):
        """为测试场景构造 方法 unavailable 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return 2

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_service, "_request_rows", request_rows)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_service, "_attempt_rows", attempt_rows)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_service, "_account_health_rows", health_rows)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_service, "_unavailable_pool_count", unavailable)
    # 调用 Database 获取 summary_db，供后续业务分支继续处理。
    summary_db = Database(scalar_results=[now])
    # 调用 summary 获取 result，供后续业务分支继续处理。
    result = await sla_service.summary(
        summary_db,
        enterprise_id=7,
        start_at=None,
        end_at=None,
        provider_id=None,
        pool_id=None,
        account_id=None,
        model_id=None,
        protocol=None,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["requests"] == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["success_rate"] == Decimal("0.500000")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["p95_latency_ms"] == 30
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["unavailable_pools"] == 2

    # 调用 SimpleNamespace 获取 health_hour，供后续业务分支继续处理。
    health_hour = SimpleNamespace(
        id=1,
        bucket_start=(now - timedelta(minutes=2)).replace(minute=0),
        bucket_end=now,
        success_count=3,
        error_count=1,
    )
    # 调用 Database 获取 trends_db，供后续业务分支继续处理。
    trends_db = Database(execute_results=[[(1, 100)], [health_hour]])
    # 调用 trends 获取 trend，供后续业务分支继续处理。
    trend = await sla_service.trends(
        trends_db,
        granularity="hour",
        enterprise_id=7,
        start_at=now - timedelta(hours=1),
        end_at=now + timedelta(hours=1),
        provider_id=None,
        pool_id=None,
        account_id=None,
        model_id=None,
        protocol=None,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert trend["points"][0]["routing_failures"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert trend["points"][0]["account_availability_rate"] == Decimal("0.750000")


# 业务意图：验证 方法 test_events_jobs_preview_and_serialization 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_events_jobs_preview_and_serialization(monkeypatch: pytest.MonkeyPatch) -> None:
    """验证 方法 test_events_jobs_preview_and_serialization 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 datetime 获取 now，供后续业务分支继续处理。
    now = datetime(2026, 8, 11, 12)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_service, "utc_now", lambda: now)
    # 调用 SimpleNamespace 获取 probe，供后续业务分支继续处理。
    probe = SimpleNamespace(
        id="probe-1",
        status="failed",
        enterprise_id=7,
        error_code="timeout",
        finished_at=now - timedelta(minutes=1),
        created_at=now - timedelta(minutes=2),
    )
    # 调用 Database 获取 event_db，供后续业务分支继续处理。
    event_db = Database(execute_results=[[probe]])
    # 调用 events 获取 result，供后续业务分支继续处理。
    result = await sla_service.events(event_db, enterprise_id=7, page=1, per_page=10)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["total"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["items"][0]["event_type"] == "manual_probe"

    # 调用 SimpleNamespace 获取 user，供后续业务分支继续处理。
    user = SimpleNamespace(id=19)
    # 调用 Database 获取 create_db，供后续业务分支继续处理。
    create_db = Database(scalar_results=[None])
    # 调用 create_job 获取 (job, created)，供后续业务分支继续处理。
    job, created = await sla_service.create_job(
        create_db,
        user=user,
        enterprise_id=7,
        job_type="report",
        target_type="report",
        target_id=None,
        idempotency_key="request-123",
        filters={"granularity": "day"},
        output_format="json",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert created is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert create_db.added == [job]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert create_db.flush_count == 1
    # 准备 job.created_at，作为当前流程的中间状态或输出数据。
    job.created_at = now
    # 调用 serialize_job 获取 serialized，供后续业务分支继续处理。
    serialized = sla_service.serialize_job(job)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert serialized["download_ready"] is False

    # 调用 Database 获取 same_db，供后续业务分支继续处理。
    same_db = Database(scalar_results=[job])
    # 调用 create_job 获取 (same, created)，供后续业务分支继续处理。
    same, created = await sla_service.create_job(
        same_db,
        user=user,
        enterprise_id=7,
        job_type="report",
        target_type="report",
        target_id=None,
        idempotency_key="request-123",
        filters={"granularity": "day"},
        output_format="json",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert same is job and created is False
    # 准备 job.request_hash，作为当前流程的中间状态或输出数据。
    job.request_hash = "different"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="idempotency_conflict"):
        # 调用 create_job 完成当前阶段的外部交互或状态处理。
        await sla_service.create_job(
            Database(scalar_results=[job]),
            user=user,
            enterprise_id=7,
            job_type="report",
            target_type="report",
            target_id=None,
            idempotency_key="request-123",
            filters={"granularity": "day"},
            output_format="json",
        )

    # 业务意图：为测试场景构造 方法 summary 所需的输入、状态或替身。
    async def summary(_db, **_filters):
        """为测试场景构造 方法 summary 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return report_payload()["summary"]

    # 业务意图：为测试场景构造 方法 trends 所需的输入、状态或替身。
    async def trends(_db, **_filters):
        """为测试场景构造 方法 trends 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"points": [{"requests": 2}]}

    # 业务意图：为测试场景构造 方法 health 所需的输入、状态或替身。
    async def health(_db, **_filters):
        """为测试场景构造 方法 health 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"items": [{"account_id": 11}]}

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_service, "_summary", summary)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_service, "_trends", trends)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_service, "_account_health_rows", health)
    # 调用 report_preview 获取 preview，供后续业务分支继续处理。
    preview = await sla_service.report_preview(
        Database(),
        {
            "enterprise_id": 7,
            "start_at": now - timedelta(days=1),
            "end_at": now,
            "timezone": "Asia/Shanghai",
            "granularity": "day",
        },
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert preview["definition_version"] == sla_service.DEFINITION_VERSION
    # 保证内部不变量成立，避免无效状态继续传播。
    assert preview["statistical_window"]["timezone"] == "Asia/Shanghai"


# 业务意图：验证 方法 test_probe_targets_and_execution 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_probe_targets_and_execution(monkeypatch: pytest.MonkeyPatch) -> None:
    """验证 方法 test_probe_targets_and_execution 覆盖的业务场景、约束条件和异常边界。"""

    # 装配 AsyncMock 依赖，使 test_probe_targets_and_execution 使用标准接口完成其职责
    from unittest.mock import AsyncMock

    # 调用 SimpleNamespace 获取 job，供后续业务分支继续处理。
    job = SimpleNamespace(target_type="provider_account", target_id=11, enterprise_id=7)
    # 调用 AsyncMock 获取 probe，供后续业务分支继续处理。
    probe = AsyncMock(return_value={"status": "healthy", "diagnostic_code": "healthy", "safe_message": "healthy"})
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_service, "probe_account", probe)
    # 调用 AsyncMock 获取 probe_db，供后续业务分支继续处理。
    probe_db = AsyncMock()
    # 调用 account 获取 probe_db.get.return_value，供后续业务分支继续处理。
    probe_db.get.return_value = account()
    # 调用 AsyncMock 获取 session_context，供后续业务分支继续处理。
    session_context = AsyncMock()
    # 准备 session_context.__aenter__.return_value，作为当前流程的中间状态或输出数据。
    session_context.__aenter__.return_value = probe_db
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_service, "async_session", lambda: session_context)
    # 调用 _execute_probe_job 完成当前阶段的外部交互或状态处理。
    await sla_service._execute_probe_job(Database(execute_results=[[(account(), "ollama")]]), job)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert job.result_snapshot["items"][0]["status"] == "succeeded"
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    probe.assert_awaited_once()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert probe.await_args.args[0] is probe_db
    # 调用 reset_mock 完成当前阶段的外部交互或状态处理。
    probe.reset_mock()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="probe_failed"):
        # 调用 _execute_probe_job 完成当前阶段的外部交互或状态处理。
        await sla_service._execute_probe_job(Database(execute_results=[[(account(), "openai_api")]]), job)
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    probe.assert_not_awaited()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="probe_target_not_found"):
        # 调用 _execute_probe_job 完成当前阶段的外部交互或状态处理。
        await sla_service._execute_probe_job(Database(execute_results=[[]]), job)


# 业务意图：验证 方法 test_report_files_scheduled_files_and_job_pass 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
# 本用例只验证已授权后的内容/日历，真实门禁由 P2 独立场景覆盖。
@pytest.mark.usefixtures("licensed_report_content")
async def test_report_files_scheduled_files_and_job_pass(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """验证 方法 test_report_files_scheduled_files_and_job_pass 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_service.settings, "EXPORT_OUTPUT_DIRECTORY", str(tmp_path))
    # 调用 datetime 获取 now，供后续业务分支继续处理。
    now = datetime(2026, 8, 11, 12)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_service, "utc_now", lambda: now)

    # 业务意图：为测试场景构造 方法 preview 所需的输入、状态或替身。
    async def preview(_db, _filters):
        """为测试场景构造 方法 preview 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return report_payload()

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_service, "_report_preview", preview)
    # 调用 SimpleNamespace 获取 json_job，供后续业务分支继续处理。
    json_job = SimpleNamespace(
        id="json-job",
        output_format="json",
        filter_snapshot={},
        object_key=None,
        file_sha256=None,
        result_snapshot=None,
        expires_at=None,
    )
    # 调用 _write_report_job 完成当前阶段的外部交互或状态处理。
    await sla_service._write_report_job(Database(), json_job)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sla_service.report_path(json_job).suffix == ".json"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert json_job.file_sha256

    # 调用 SimpleNamespace 获取 csv_job，供后续业务分支继续处理。
    csv_job = SimpleNamespace(
        id="csv-job",
        output_format="csv",
        filter_snapshot={},
        object_key=None,
        file_sha256=None,
        result_snapshot=None,
        expires_at=None,
    )
    # 调用 _write_report_job 完成当前阶段的外部交互或状态处理。
    await sla_service._write_report_job(Database(), csv_job)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sla_service.report_path(csv_job).suffix == ".csv"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(FileNotFoundError, match="sla_report_not_ready"):
        # 调用 _report_path 完成当前阶段的外部交互或状态处理。
        sla_service._report_path(SimpleNamespace(object_key=None))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(FileNotFoundError, match="sla_report_path_invalid"):
        # 调用 _report_path 完成当前阶段的外部交互或状态处理。
        sla_service._report_path(SimpleNamespace(object_key="../outside.csv"))
    # 调用 SimpleNamespace 获取 missing，供后续业务分支继续处理。
    missing = SimpleNamespace(object_key="sla/missing.csv")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(FileNotFoundError, match="sla_report_missing"):
        # 调用 report_path 完成当前阶段的外部交互或状态处理。
        sla_service.report_path(missing)

    # 调用 SimpleNamespace 获取 schedule，供后续业务分支继续处理。
    schedule = SimpleNamespace(
        filter_spec={"report_type": "sla"},
        enterprise_id=7,
        frequency="daily",
        last_run_at=None,
        timezone="UTC",
        # Persisted calendar fields make retry windows independent of poller timing.
        schedule_spec={},
        next_run_at=None,
        id=41,
        schedule_code="daily-sla",
        format="json",
    )
    # 调用 write_scheduled_report 获取 scheduled_json，供后续业务分支继续处理。
    scheduled_json = await sla_service.write_scheduled_report(Database(), schedule, now)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert scheduled_json.is_file()
    # 准备 schedule.format，作为当前流程的中间状态或输出数据。
    schedule.format = "csv"
    # 调用 write_scheduled_report 获取 scheduled_csv，供后续业务分支继续处理。
    scheduled_csv = await sla_service.write_scheduled_report(Database(), schedule, now)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert scheduled_csv.is_file()

    # 准备 expired_path，作为当前流程的中间状态或输出数据。
    expired_path = tmp_path / "sla" / "expired.csv"
    # 调用 write_text 完成当前阶段的外部交互或状态处理。
    expired_path.write_text("old", encoding="utf-8")
    # 调用 SimpleNamespace 获取 expired，供后续业务分支继续处理。
    expired = SimpleNamespace(
        object_key="sla/expired.csv",
        status="succeeded",
        version=1,
    )
    # 调用 SimpleNamespace 获取 probe_job，供后续业务分支继续处理。
    probe_job = SimpleNamespace(
        id=1,
        enterprise_id=7,
        job_type="probe",
        status="queued",
        started_at=None,
        finished_at=None,
        version=1,
        error_code=None,
        error_detail=None,
    )
    # 调用 SimpleNamespace 获取 report_job，供后续业务分支继续处理。
    report_job = SimpleNamespace(
        id=2,
        enterprise_id=7,
        job_type="report",
        status="queued",
        started_at=None,
        finished_at=None,
        version=1,
        error_code=None,
        error_detail=None,
    )

    # 业务意图：为测试场景构造 方法 execute_probe 所需的输入、状态或替身。
    async def execute_probe(_db, _job):
        """为测试场景构造 方法 execute_probe 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 业务意图：为测试场景构造 方法 write_report 所需的输入、状态或替身。
    async def write_report(_db, _job):
        """为测试场景构造 方法 write_report 所需的输入、状态或替身。"""
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError("write_failed")

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_service, "_execute_probe_job", execute_probe)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_service, "_write_report_job", write_report)
    # 调用 Database 获取 job_db，供后续业务分支继续处理。
    job_db = Database(execute_results=[[expired], [probe_job, report_job]])
    # 调用 run_sla_operation_jobs_pass 获取 result，供后续业务分支继续处理。
    result = await sla_service.run_sla_operation_jobs_pass(job_db)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result == {"completed": 1, "failed": 1, "expired": 1}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert expired.status == "expired"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not expired_path.exists()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert report_job.error_code == "write_failed"


# 业务意图：验证 方法 test_sla_api_read_endpoints_and_visibility 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_sla_api_read_endpoints_and_visibility(monkeypatch: pytest.MonkeyPatch) -> None:
    """验证 方法 test_sla_api_read_endpoints_and_visibility 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 request，供后续业务分支继续处理。
    request = SimpleNamespace()
    # 调用 SimpleNamespace 获取 admin，供后续业务分支继续处理。
    admin = SimpleNamespace(id=1, role="admin", enterprise_id=None)
    # 调用 SimpleNamespace 获取 owner，供后续业务分支继续处理。
    owner = SimpleNamespace(id=2, role="enterprise_owner", enterprise_id=7)

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        sla_api,
        "response",
        lambda _request, payload, status_code=200: {"payload": payload, "status": status_code},
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        sla_api,
        "error_response",
        lambda _request, error: {"error": str(error), "status": error.status_code},
    )

    # 业务意图：为测试场景构造 方法 summary 所需的输入、状态或替身。
    async def summary(_db, **filters):
        """为测试场景构造 方法 summary 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"kind": "summary", "filters": filters}

    # 业务意图：为测试场景构造 方法 trends 所需的输入、状态或替身。
    async def trends(_db, **filters):
        """为测试场景构造 方法 trends 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"kind": "trends", "filters": filters}

    # 业务意图：为测试场景构造 方法 health 所需的输入、状态或替身。
    async def health(_db, **filters):
        """为测试场景构造 方法 health 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"kind": "health", "filters": filters}

    # 业务意图：为测试场景构造 方法 events 所需的输入、状态或替身。
    async def events(_db, **filters):
        """为测试场景构造 方法 events 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"kind": "events", "filters": filters}

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_api, "summary", summary)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_api, "trends", trends)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_api, "account_health_rows", health)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_api, "events", events)

    # 调用 sla_summary 获取 result，供后续业务分支继续处理。
    result = await sla_api.sla_summary(
        request,
        enterprise_id=7,
        provider_id=3,
        pool_id=9,
        account_id=11,
        model_id=5,
        protocol="openai",
        start_at=None,
        end_at=None,
        db=Database(),
        current_user=admin,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["payload"]["kind"] == "summary"
    # 调用 sla_trends 获取 result，供后续业务分支继续处理。
    result = await sla_api.sla_trends(
        request,
        granularity="day",
        enterprise_id=None,
        provider_id=None,
        pool_id=None,
        account_id=None,
        model_id=None,
        protocol=None,
        start_at=None,
        end_at=None,
        db=Database(),
        current_user=owner,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["payload"]["filters"]["enterprise_id"] == 7
    # 调用 sla_account_health 获取 result，供后续业务分支继续处理。
    result = await sla_api.sla_account_health(
        request,
        enterprise_id=None,
        provider_id=None,
        pool_id=None,
        account_id=None,
        page=2,
        per_page=25,
        db=Database(),
        current_user=owner,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["payload"]["filters"]["page"] == 2
    # 调用 sla_events 获取 result，供后续业务分支继续处理。
    result = await sla_api.sla_events(
        request,
        enterprise_id=None,
        page=1,
        per_page=10,
        db=Database(),
        current_user=owner,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["payload"]["filters"]["enterprise_id"] == 7

    # 调用 sla_summary 获取 denied，供后续业务分支继续处理。
    denied = await sla_api.sla_summary(
        request,
        enterprise_id=None,
        provider_id=None,
        pool_id=None,
        account_id=None,
        model_id=None,
        protocol=None,
        start_at=None,
        end_at=None,
        db=Database(),
        current_user=SimpleNamespace(role="employee", enterprise_id=7),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert denied["status"] == 403

    # 调用 SimpleNamespace 获取 visible，供后续业务分支继续处理。
    visible = SimpleNamespace(id="job-1", enterprise_id=7)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await sla_api._visible_job(Database(objects={"job-1": visible}), owner, "job-1") is visible
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ApiBoundaryError):
        # 调用 _visible_job 完成当前阶段的外部交互或状态处理。
        await sla_api._visible_job(Database(objects={}), owner, "missing")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ApiBoundaryError):
        # 调用 _visible_job 完成当前阶段的外部交互或状态处理。
        await sla_api._visible_job(
            Database(objects={"job-2": SimpleNamespace(enterprise_id=8)}),
            owner,
            "job-2",
        )


# 业务意图：验证 方法 test_sla_api_probe_and_report_workflows 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_sla_api_probe_and_report_workflows(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """验证 方法 test_sla_api_probe_and_report_workflows 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 request，供后续业务分支继续处理。
    request = SimpleNamespace()
    # 调用 SimpleNamespace 获取 user，供后续业务分支继续处理。
    user = SimpleNamespace(id=2, role="enterprise_owner", enterprise_id=7)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        sla_api,
        "response",
        lambda _request, payload, status_code=200: {"payload": payload, "status": status_code},
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        sla_api,
        "error_response",
        lambda _request, error: {"error": str(error), "status": error.status_code},
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_api, "serialize_job", lambda job: {"id": job.id, "status": job.status})

    # 记录提交后要求刷新的对象，避免 API 返回未加载的数据库默认字段。
    commit_instances: list[tuple[object, ...]] = []

    async def commit(_db: Database, *instances: object) -> None:
        """保留正式 commit(db, *instances) 契约供流程断言。"""
        # 只收集边界调用；真实字段刷新另由持久化回归覆盖。
        commit_instances.append(instances)

    # 业务意图：为测试场景构造 方法 audit 所需的输入、状态或替身。
    async def audit(*_args, **_kwargs):
        """为测试场景构造 方法 audit 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_api, "commit", commit)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_api.AuditService, "log", audit)
    # 调用 SimpleNamespace 获取 created_job，供后续业务分支继续处理。
    created_job = SimpleNamespace(id="probe-new", status="queued")

    # 业务意图：为测试场景构造 方法 create_job 所需的输入、状态或替身。
    async def create_job(_db, **_kwargs):
        """为测试场景构造 方法 create_job 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return created_job, True

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_api, "create_job", create_job)
    # 调用 create_sla_probe 获取 probe_result，供后续业务分支继续处理。
    probe_result = await sla_api.create_sla_probe(
        request,
        sla_api.SlaProbeCreate(target_type="provider_account", target_id=11),
        idempotency_key="probe-key-123",
        db=Database(scalar_results=[None, 0, 0]),
        current_user=user,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert probe_result == {"payload": {"id": "probe-new", "status": "queued"}, "status": 202}

    # 调用 SimpleNamespace 获取 existing，供后续业务分支继续处理。
    existing = SimpleNamespace(id="probe-existing", status="running")

    # 业务意图：为测试场景构造 方法 existing_job 所需的输入、状态或替身。
    async def existing_job(_db, **_kwargs):
        """为测试场景构造 方法 existing_job 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return existing, False

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_api, "create_job", existing_job)
    # 调用 create_sla_probe 获取 existing_result，供后续业务分支继续处理。
    existing_result = await sla_api.create_sla_probe(
        request,
        sla_api.SlaProbeCreate(target_type="account_pool", target_id=9),
        idempotency_key="probe-key-456",
        db=Database(scalar_results=[existing]),
        current_user=user,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert existing_result["payload"]["id"] == "probe-existing"

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError):
        # 调用 SlaReportCreate 完成当前阶段的外部交互或状态处理。
        sla_api.SlaReportCreate(
            mode="generate",
            start_at=datetime(2026, 8, 11, 12),
            end_at=datetime(2026, 8, 11, 11),
        )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError):
        # 调用 SlaReportCreate 完成当前阶段的外部交互或状态处理。
        sla_api.SlaReportCreate(mode="schedule")

    # 业务意图：为测试场景构造 方法 preview 所需的输入、状态或替身。
    async def preview(_db, filters):
        """为测试场景构造 方法 preview 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"preview": True, "filters": filters}

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_api, "report_preview", preview)
    # 调用 create_sla_report 获取 preview_result，供后续业务分支继续处理。
    preview_result = await sla_api.create_sla_report(
        request,
        sla_api.SlaReportCreate(mode="preview", period="day"),
        idempotency_key=None,
        db=Database(),
        current_user=user,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert preview_result["payload"]["preview"] is True

    # 调用 SimpleNamespace 获取 schedule，供后续业务分支继续处理。
    schedule = SimpleNamespace(
        id=8,
        schedule_code="sla-weekly",
        status="active",
        next_run_at=datetime(2026, 8, 12, 12),
        frequency="weekly",
        timezone="UTC",
    )

    # 业务意图：为测试场景构造 方法 create_schedule 所需的输入、状态或替身。
    async def create_schedule(_db, **_kwargs):
        """为测试场景构造 方法 create_schedule 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return schedule

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_api, "create_report_schedule", create_schedule)
    # 调用 Database 获取 schedule_db，供后续业务分支继续处理。
    schedule_db = Database()
    # 调用 create_sla_report 获取 schedule_result，供后续业务分支继续处理。
    schedule_result = await sla_api.create_sla_report(
        request,
        sla_api.SlaReportCreate(
            mode="schedule",
            period="week",
            schedule_frequency="weekly",
            schedule_name="Weekly SLA",
        ),
        idempotency_key=None,
        db=schedule_db,
        current_user=user,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert schedule_result["status"] == 201
    # 保证内部不变量成立，避免无效状态继续传播。
    assert schedule_db.added == [schedule]

    # 调用 SimpleNamespace 获取 report_job，供后续业务分支继续处理。
    report_job = SimpleNamespace(id="report-1", status="queued")

    # 业务意图：为测试场景构造 方法 create_report_job 所需的输入、状态或替身。
    async def create_report_job(_db, **_kwargs):
        """为测试场景构造 方法 create_report_job 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return report_job, True

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_api, "create_job", create_report_job)
    # 调用 create_sla_report 获取 generate_result，供后续业务分支继续处理。
    generate_result = await sla_api.create_sla_report(
        request,
        sla_api.SlaReportCreate(mode="generate", output_format="json"),
        idempotency_key="report-key-123",
        db=Database(),
        current_user=user,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert generate_result["status"] == 202
    # 新建报表必须提交并刷新同一作业，才能安全序列化服务端生成的时间字段。
    assert commit_instances[-1] == (report_job,)

    # 调用 SimpleNamespace 获取 ready，供后续业务分支继续处理。
    ready = SimpleNamespace(
        id="report-ready",
        job_type="report",
        status="succeeded",
        enterprise_id=7,
        file_sha256="abc",
    )

    # 业务意图：为测试场景构造 方法 visible 所需的输入、状态或替身。
    async def visible(_db, _user, _job_id):
        """为测试场景构造 方法 visible 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ready

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_api, "_visible_job", visible)
    # 调用 get_sla_report 获取 details，供后续业务分支继续处理。
    details = await sla_api.get_sla_report("report-ready", request, Database(), user)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert details["payload"]["id"] == "report-ready"
    # 调用 get_sla_probe 获取 probe_details，供后续业务分支继续处理。
    probe_details = await sla_api.get_sla_probe("report-ready", request, Database(), user)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert probe_details["status"] == 404

    # 准备 report_file，作为当前流程的中间状态或输出数据。
    report_file = tmp_path / "report.json"
    # 调用 write_text 完成当前阶段的外部交互或状态处理。
    report_file.write_text("{}", encoding="utf-8")
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_api, "report_path", lambda _job: report_file)
    # 调用 download_sla_report 获取 download，供后续业务分支继续处理。
    download = await sla_api.download_sla_report("report-ready", Database(), user)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert Path(download.path) == report_file

    # 准备 schedule.filter_spec，作为当前流程的中间状态或输出数据。
    schedule.filter_spec = {"report_type": "sla"}
    # 准备 schedule.name，作为当前流程的中间状态或输出数据。
    schedule.name = "Weekly SLA"
    # 准备 schedule.format，作为当前流程的中间状态或输出数据。
    schedule.format = "csv"
    # 准备 schedule.last_run_at，作为当前流程的中间状态或输出数据。
    schedule.last_run_at = None
    # 准备 schedule.last_error_code，作为当前流程的中间状态或输出数据。
    schedule.last_error_code = None
    # 调用 Database 获取 list_db，供后续业务分支继续处理。
    list_db = Database(execute_results=[[report_job], [schedule]], scalar_results=[1])
    # 调用 list_sla_reports 获取 listed，供后续业务分支继续处理。
    listed = await sla_api.list_sla_reports(
        request,
        enterprise_id=None,
        page=1,
        per_page=50,
        db=list_db,
        current_user=user,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert listed["payload"]["total"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert listed["payload"]["schedules"][0]["id"] == 8
