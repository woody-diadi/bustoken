"""Reconciliation must reject absent audits, duplicate facts and residual liabilities."""

# Synthetic rows exercise evidence validation without connecting to a database.
from decimal import Decimal

# 装配 pytest 依赖，使 test_performance_audit 使用标准接口完成其职责
import pytest

# 复用真实实现 tools.performance_audit，避免在本模块复制其规则
from tools.performance_audit import reconcile


@pytest.mark.parametrize(
    "defect", [None, "duplicate", "usage_count", "remaining", "audit_finished", "balance_mismatch"]
)
def test_reconciliation_requires_consistent_durable_facts(defect: str | None) -> None:
    """Each independent correctness condition must be necessary for full verification."""
    # The fixture's expected price is nonzero, so a missing debit cannot masquerade as success.
    amount = Decimal("0.000024")
    # 为 reconciliation_requires_consistent_durable_facts 准备 fact 场景数据
    fact = {
        "trace_hash": "digest",
        "audit_status": "completed",
        "gateway_status": "accounted",
        "audit_finished": True,
        "usage_count": 1,
        "settlement_count": 1,
        "reservation_count": 1,
        "exact_count": 1,
        "input_tokens": 16,
        "output_tokens": 8,
        "usage_amount": amount,
        "settlement_amount": amount,
        "accumulated_quota_eq": amount,
        "remaining": 0,
        "settlement_seconds": Decimal("12.5"),
    }
    # 为 reconciliation_requires_consistent_durable_facts 准备 counts 场景数据
    counts = dict.fromkeys(
        (
            "quota_remaining",
            "provider_cap_remaining",
            "leases_remaining",
            "gateway_unfinished",
            "audit_pending",
            "outbox_pending",
            "balance_mismatch",
        ),
        0,
    )
    # 为 reconciliation_requires_consistent_durable_facts 准备 snapshot 场景数据
    snapshot = {"facts": [fact], "counts": counts}
    # 保留 result 的实际执行结果，供 reconciliation_requires_consistent_durable_facts 核对行为
    result = {"rows": [{"disposition": "sent", "trace_hash": "digest", "strict_success": True}]}
    # Mutate one condition at a time to ensure unrelated passing facts cannot hide it.
    if defect == "duplicate":
        # 通过 snapshot[索引].append 维护 test_reconciliation_requires_consistent_durable_facts 的阶段集合，使后续成员处理基于最新状态
        snapshot["facts"].append(dict(fact))
    # 依据 defect 区分处理路径，保证 test_reconciliation_requires_consistent_durable_facts 只执行适用分支
    elif defect == "balance_mismatch":
        # 为 reconciliation_requires_consistent_durable_facts 准备 counts[defect] 场景数据
        counts[defect] = 1
    # 依据 defect 区分处理路径，保证 test_reconciliation_requires_consistent_durable_facts 只执行适用分支
    elif defect:
        # 为 reconciliation_requires_consistent_durable_facts 准备 fact[defect] 场景数据
        fact[defect] = 2 if defect != "audit_finished" else False
    # 为 reconciliation_requires_consistent_durable_facts 准备 checked 场景数据
    checked = reconcile(result, snapshot)
    # 按查询约定提取 valid，让后续逻辑区分空结果和实际记录
    valid = all(
        checked[name] for name in ("billing_verified", "terminal_audit_verified", "liability_cleared", "queue_drained")
    )
    # 核对 valid、defect 满足 reconciliation_requires_consistent_durable_facts 的预期契约
    assert valid is (defect is None)
