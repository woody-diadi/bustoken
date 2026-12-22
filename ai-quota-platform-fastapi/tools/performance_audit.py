"""Read-only reconciliation of synthetic load results against durable MySQL facts."""

# Persisted identifiers are hashed before leaving MySQL; no bodies or keys enter the evidence.
from __future__ import annotations

# 装配 argparse 依赖，使 performance_audit 使用标准接口完成其职责
import argparse

# 装配 Decimal 依赖，使 performance_audit 使用标准接口完成其职责
from decimal import Decimal

# 装配 json 依赖，使 performance_audit 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 performance_audit 使用标准接口完成其职责
from pathlib import Path

# 装配 time 依赖，使 performance_audit 使用标准接口完成其职责
import time

# 装配 Any 依赖，使 performance_audit 使用标准接口完成其职责
from typing import Any

# 装配 pymysql 依赖，使 performance_audit 使用标准接口完成其职责
import pymysql

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 tools.performance_load，避免在本模块复制其规则
from tools.performance_load import percentile


def inspect(enterprise_id: int) -> dict[str, Any]:
    """Collect one bounded, consistent, read-only snapshot of the owned fixture."""
    # Normal application credentials constrain this helper to the configured database.
    connection = pymysql.connect(
        host=settings.MYSQL_HOST,
        port=settings.MYSQL_PORT,
        user=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        database=settings.MYSQL_DB,
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        read_timeout=30,
    )
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 connection.cursor() 内，退出时交还上下文管理器收尾
        with connection.cursor() as cursor:
            # 调用 cursor.execute 完成 inspect 此阶段的边界操作
            cursor.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
            # Every success must have exactly one canonical usage, settlement and reservation, all for this tenant.
            cursor.execute(
                """
                SELECT SHA2(a.trace_id,256) trace_hash,SHA2(a.request_id,256) request_hash,
                    a.status audit_status,a.finished_at IS NOT NULL audit_finished,g.status gateway_status,
                    g.accumulated_quota_eq,g.received_at,g.accounted_at,
                    u.n usage_count,u.input_tokens,u.output_tokens,u.exact_count,u.amount usage_amount,
                    t.n settlement_count,t.amount settlement_amount,r.n reservation_count,r.remaining,
                    TIMESTAMPDIFF(MICROSECOND,g.received_at,g.accounted_at)/1000000 settlement_seconds
                FROM request_audit_entries a
                LEFT JOIN gateway_requests g ON g.enterprise_id=a.enterprise_id AND g.request_id=a.request_id
                LEFT JOIN (SELECT enterprise_id,request_id,COUNT(*) n,SUM(input_tokens) input_tokens,
                    SUM(output_tokens) output_tokens,SUM(usage_quality='exact') exact_count,SUM(quota_eq_amount) amount
                    FROM usage_records WHERE enterprise_id=%s AND accounting_kind='usage'
                    GROUP BY enterprise_id,request_id) u ON u.enterprise_id=g.enterprise_id AND u.request_id=g.request_id
                LEFT JOIN (SELECT enterprise_id,request_id,COUNT(*) n,SUM(quota_eq_amount) amount
                    FROM quota_transactions WHERE enterprise_id=%s AND transaction_type='usage_settlement'
                    GROUP BY enterprise_id,request_id) t ON t.enterprise_id=g.enterprise_id AND t.request_id=g.request_id
                LEFT JOIN (SELECT enterprise_id,request_id,COUNT(*) n,SUM(remaining_reserved_quota_eq) remaining
                    FROM quota_reservations WHERE enterprise_id=%s GROUP BY enterprise_id,request_id) r
                    ON r.enterprise_id=g.enterprise_id AND r.request_id=g.request_id
                WHERE a.enterprise_id=%s
            """,
                (enterprise_id,) * 4,
            )
            # 按查询约定提取 facts，让后续逻辑区分空结果和实际记录
            facts = cursor.fetchall()
            # Pending liabilities and queue counts are checked independently of HTTP status and EOF.
            counts: dict[str, int] = {}
            # 为 inspect 固定 queries 的成员与顺序，后续处理以此集合为边界
            queries = {
                "quota_remaining": "SELECT COUNT(*) n FROM quota_reservations WHERE enterprise_id=%s AND remaining_reserved_quota_eq<>0",
                "provider_cap_remaining": "SELECT COUNT(*) n FROM provider_usage_cap_reservations WHERE enterprise_id=%s AND status='reserved'",
                "leases_remaining": "SELECT COUNT(*) n FROM account_leases WHERE enterprise_id=%s AND released_at IS NULL",
                "gateway_unfinished": "SELECT COUNT(*) n FROM gateway_requests WHERE enterprise_id=%s AND status IN ('waiting_quota_cycle','admitted','reserved','upstream_running','accounting_pending','unknown_usage')",
                "audit_pending": "SELECT COUNT(*) n FROM request_audit_events WHERE enterprise_id=%s AND projected_at IS NULL",
                "outbox_pending": "SELECT COUNT(*) n FROM outbox_events WHERE enterprise_id=%s AND published_at IS NULL",
                # Unknown usage may legitimately retain liability; compare the projection to its facts, not to zero.
                "balance_mismatch": """SELECT COUNT(*) n FROM quota_balance_projections p
                    LEFT JOIN (SELECT quota_account_id,SUM(IF(direction='credit',quota_eq_amount,0)) credited,
                        SUM(IF(direction='debit',quota_eq_amount,0)) debited FROM quota_ledger_entries
                        WHERE enterprise_id=%s GROUP BY quota_account_id) l ON l.quota_account_id=p.quota_account_id
                    LEFT JOIN (SELECT quota_account_id,SUM(remaining_reserved_quota_eq) remaining
                        FROM quota_reservations WHERE enterprise_id=%s GROUP BY quota_account_id) r
                        ON r.quota_account_id=p.quota_account_id
                    WHERE p.enterprise_id=%s AND (p.reserved_quota_eq<>COALESCE(r.remaining,0)
                        OR p.credited_quota_eq<>COALESCE(l.credited,0)
                        OR p.debited_quota_eq<>COALESCE(l.debited,0)
                        OR p.available_quota_eq<>p.credited_quota_eq-p.debited_quota_eq-p.reserved_quota_eq)""",
            }
            # 逐轮处理 queries.items，使 inspect 按声明的范围推进
            for name, query in queries.items():
                # 调用 cursor.execute 完成 inspect 此阶段的边界操作
                cursor.execute(query, (enterprise_id,) * query.count("%s"))
                # 经 int 取得 counts[name]，供 inspect 后续步骤使用
                counts[name] = int(cursor.fetchone()["n"])
            # 将 facts、counts 交还调用方，作为 inspect 的处理结果
            return {"facts": facts, "counts": counts}
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # A failed query rolls back the read snapshot; this helper never commits business changes.
        connection.rollback()
        # 完成 connection.close 的资源收尾，避免 inspect 结束后继续占用该资源
        connection.close()


def reconcile(result: dict[str, Any], snapshot: dict[str, Any]) -> dict[str, Any]:
    """Match every measured arrival and verify amounts without certifying an incomplete cohort."""
    # Duplicate trace identities cannot silently overwrite an earlier audit entry.
    facts: dict[str, list[dict[str, Any]]] = {}
    # 逐轮处理 snapshot，使 reconcile 按声明的范围推进
    for fact in snapshot["facts"]:
        # 通过 facts.setdefault(…).append 维护 reconcile 的阶段集合，使后续成员处理基于最新状态
        facts.setdefault(fact["trace_hash"], []).append(fact)
    # 为 reconcile 固定 (billing, audited) 的成员与顺序，后续处理以此集合为边界
    billing, audited = True, True
    # 为 reconcile 固定 latencies 的成员与顺序，后续处理以此集合为边界
    latencies: list[float] = []
    # 逐轮处理 result，使 reconcile 按声明的范围推进
    for row in result["rows"]:
        # 依据 row 区分处理路径，保证 reconcile 只执行适用分支
        if row["disposition"] != "sent":
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 经 facts.get 取得 matches，供 reconcile 后续步骤使用
        matches = facts.get(row["trace_hash"], [])
        # 依据 len、matches 区分处理路径，保证 reconcile 只执行适用分支
        if len(matches) != 1:
            # 保存 billing, audited 的阶段状态，供 reconcile 后续判断与输出复用
            billing = audited = False
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 保存 fact 的阶段状态，供 reconcile 后续判断与输出复用
        fact = matches[0]
        # 保存 audited 的阶段状态，供 reconcile 后续判断与输出复用
        audited = audited and bool(fact["audit_finished"])
        # 依据 row 区分处理路径，保证 reconcile 只执行适用分支
        if row["strict_success"]:
            # This fixture has 16+8 exact tokens at one quota unit per million tokens.
            valid = (
                fact["audit_status"] == "completed"
                and fact["gateway_status"] == "accounted"
                and fact["usage_count"] == fact["settlement_count"] == fact["reservation_count"] == 1
                and fact["exact_count"] == 1
                and fact["input_tokens"] == 16
                and fact["output_tokens"] == 8
                and fact["usage_amount"]
                == fact["settlement_amount"]
                == fact["accumulated_quota_eq"]
                == Decimal("0.000024")
                and fact["remaining"] == 0
                and fact["settlement_seconds"] is not None
            )
            # 保存 billing 的阶段状态，供 reconcile 后续判断与输出复用
            billing = billing and valid
            # 依据 fact 区分处理路径，保证 reconcile 只执行适用分支
            if fact["settlement_seconds"] is not None:
                # 经 float 取得 row['settlement_seconds']，供 reconcile 后续步骤使用
                row["settlement_seconds"] = float(fact["settlement_seconds"])
                # 通过 latencies.append 维护 reconcile 的阶段集合，使后续成员处理基于最新状态
                latencies.append(row["settlement_seconds"])
    # 保存 counts 的阶段状态，供 reconcile 后续判断与输出复用
    counts = snapshot["counts"]
    # Client transport failures are still visible in SLOs, even if their server responsibilities were released.
    return {
        "billing_verified": billing and counts["balance_mismatch"] == 0,
        "terminal_audit_verified": audited,
        "liability_cleared": all(
            counts[name] == 0
            for name in ("quota_remaining", "provider_cap_remaining", "leases_remaining", "gateway_unfinished")
        ),
        "queue_drained": counts["audit_pending"] == counts["outbox_pending"] == 0,
        "settlement_p95_seconds": percentile(latencies, 0.95),
        "settlement_p99_seconds": percentile(latencies, 0.99),
        "reconciliation_counts": counts,
    }


def main() -> None:
    """Wait at most three minutes for durable queues, then append explicit verification flags."""
    # The caller supplies the fixture identity; this tool cannot infer or clean other tenants.
    parser = argparse.ArgumentParser(description=__doc__)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--enterprise-id", type=int, required=True)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--result", type=Path, required=True)
    # 经 parser.parse_args 取得 args，供 main 后续步骤使用
    args = parser.parse_args()
    # 恢复 result 的结构化输入，后续逻辑只处理解析后的数据形状
    result = json.loads(args.result.read_text())
    # 为 started 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
    started = time.monotonic()
    # 逐轮处理 此处限定的输入，使 main 按声明的范围推进
    while True:
        # 经 reconcile 取得 checked，供 main 后续步骤使用
        checked = reconcile(result, inspect(args.enterprise_id))
        # 依据 all、started、checked、name、time.monotonic 区分处理路径，保证 main 只执行适用分支
        if (
            all(
                checked[name]
                for name in ("billing_verified", "terminal_audit_verified", "liability_cleared", "queue_drained")
            )
            or time.monotonic() - started >= 180
        ):
            # 结束当前循环，继续执行循环后的步骤
            break
        # 调用 time.sleep 完成 main 此阶段的边界操作
        time.sleep(2)
    # The result retains failed checks and elapsed drain time instead of repairing the database to pass.
    result.update(checked, durable_drain_seconds=time.monotonic() - started)
    # 通过 args.result.write_text 交付 main 的输出，使调用方或后续步骤取得结果
    args.result.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
    print(json.dumps(checked))
    # 终止 main 此条失败路径，将异常交给调用方决定后续处理
    raise SystemExit(
        not all(
            checked[name]
            for name in ("billing_verified", "terminal_audit_verified", "liability_cleared", "queue_drained")
        )
    )


# Read-only database access is explicit, never an import-time effect.
if __name__ == "__main__":
    # 调用 main 完成 performance_audit 此阶段的边界操作
    main()
