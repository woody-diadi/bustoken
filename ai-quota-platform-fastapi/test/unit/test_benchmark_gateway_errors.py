"""Error-probe acceptance rejects lost liability and false HTTP200 success."""

# 装配 deepcopy 依赖，使 test_benchmark_gateway_errors 使用标准接口完成其职责
from copy import deepcopy

# 复用真实实现 tools.benchmark_gateway_errors，避免在本模块复制其规则
from tools.benchmark_gateway_errors import USAGE, frame, parse_body, verify


# 定义函数 unknown_case，封装此处处理步骤
def unknown_case():
    # 为 unknown_case 准备 raw 场景数据
    raw = frame({"choices": [{"delta": {"content": "partial"}}]})
    # 为 unknown_case 准备 row 场景数据
    row = {"scenario": "client_cancel", "key": "error-probe-one", "status": 200, "received_hex": raw.hex()}
    # 为 unknown_case 准备 snapshot 场景数据
    snapshot = {
        "requests": [{"request_id": "one", "client_idempotency_key": row["key"], "status": "unknown_usage"}],
        "attempts": [{"request_id": "one", "may_have_consumed": True, "raw_usage_snapshot": None}],
        "audits": [{"request_id": "one", "finished_at": "2026-10-23", "status": "disconnected"}],
        "leases": [{"request_id": "one", "released_at": "2026-10-23"}],
        "usage": [], "ledger": [], "outbox": [],
        "quota": [{"request_id": "one", "remaining_reserved_quota_eq": "0.01"}],
        "supply": [{"request_id": "one", "status": "reserved"}],
        "upstream": {row["key"]: [{}]}, "sent": {row["key"]: {"sent_hex": raw.hex()}},
    }
    # 将 row、snapshot 交还调用方，作为 unknown_case 的处理结果
    return row, snapshot


# 验证 unknown_error_is_valid_only_with_preserved_financial_responsibility 场景，使用独立测试输入和断言
def test_unknown_error_is_valid_only_with_preserved_financial_responsibility():
    # 为 unknown_error_is_valid_only_with_preserved_financial_responsibility 准备 (row, snapshot) 场景数据
    row, snapshot = unknown_case()
    # 核对 verify、row、snapshot 满足 unknown_error_is_valid_only_with_preserved_financial_responsibility 的预期契约
    assert verify(row, snapshot) == []
    # 逐轮处理 此处限定的输入，使 test_unknown_error_is_valid_only_with_preserved_financial_responsibility 按声明的范围推进
    for name in ("quota", "supply"):
        # 为 unknown_error_is_valid_only_with_preserved_financial_responsibility 准备 lost 场景数据
        lost = deepcopy(snapshot)
        # 为 unknown_error_is_valid_only_with_preserved_financial_responsibility 准备 lost[name] 场景数据
        lost[name] = []
        # 核对 verify、row、lost 满足 unknown_error_is_valid_only_with_preserved_financial_responsibility 的预期契约
        assert verify(row, lost)
    # 为 unknown_error_is_valid_only_with_preserved_financial_responsibility 准备 invented 场景数据
    invented = deepcopy(snapshot)
    # 为 unknown_error_is_valid_only_with_preserved_financial_responsibility 准备 invented['usage'] 场景数据
    invented["usage"] = [{"request_id": "one", "input_tokens": 0, "output_tokens": 0}]
    # 核对 verify、row、invented 满足 unknown_error_is_valid_only_with_preserved_financial_responsibility 的预期契约
    assert "no invented usage or financial debit" in verify(row, invented)
    # 为 unknown_error_is_valid_only_with_preserved_financial_responsibility 准备 complete 场景数据
    complete = deepcopy(snapshot)
    # 为 unknown_error_is_valid_only_with_preserved_financial_responsibility 准备 complete['audits'][0]['status'] 场景数据
    complete["audits"][0]["status"] = "completed"
    # 核对 verify、row、complete 满足 unknown_error_is_valid_only_with_preserved_financial_responsibility 的预期契约
    assert "actual client disconnect audit" in verify(row, complete)


# 验证 unsent_error_is_never_accepted_as_client_evidence 场景，使用独立测试输入和断言
def test_unsent_error_is_never_accepted_as_client_evidence():
    # 为 unsent_error_is_never_accepted_as_client_evidence 准备 (row, snapshot) 场景数据
    row, snapshot = unknown_case()
    # 推进 row['received_hex'] 的累计状态，让后续判定包含本轮处理结果
    row["received_hex"] += frame({"error": {"code": "generated_but_not_sent"}}).hex()
    # 核对 verify、row、snapshot 满足 unsent_error_is_never_accepted_as_client_evidence 的预期契约
    assert "received bytes must be an actual successfully sent prefix" in verify(row, snapshot)


# 验证 error_stream_preserves_known_usage_but_is_not_successful_content 场景，使用独立测试输入和断言
def test_error_stream_preserves_known_usage_but_is_not_successful_content():
    # 为 error_stream_preserves_known_usage_but_is_not_successful_content 准备 raw 场景数据
    raw = frame({"choices": [{"delta": {"content": "partial"}}], "usage": USAGE})
    # 推进 raw 的累计状态，让后续判定包含本轮处理结果
    raw += frame({"error": {"code": "controlled_stream_failure"}}) + b"data: [DONE]\n\n"
    # 为 error_stream_preserves_known_usage_but_is_not_successful_content 准备 parsed 场景数据
    parsed = parse_body(raw)
    # 核对 parsed、USAGE 满足 error_stream_preserves_known_usage_but_is_not_successful_content 的预期契约
    assert parsed == {"errors": ["controlled_stream_failure"], "usage": [USAGE], "content": ["partial"]}
    # 为 error_stream_preserves_known_usage_but_is_not_successful_content 准备 (row, snapshot) 场景数据
    row, snapshot = unknown_case()
    # 通过 row.update 维护 test_error_stream_preserves_known_usage_but_is_not_successful_content 的阶段集合，使后续成员处理基于最新状态
    row.update(scenario="sse_error", received_hex=raw.hex())
    # 为 error_stream_preserves_known_usage_but_is_not_successful_content 准备 snapshot['sent'][row['key']]['sent_hex'] 场景…
    snapshot["sent"][row["key"]]["sent_hex"] = raw.hex()
    # 核对 verify、row、snapshot 满足 error_stream_preserves_known_usage_but_is_not_successful_content 的预期契约
    assert "known error-stream usage must be accounted" in verify(row, snapshot)
    # 核对 verify、row、snapshot 满足 error_stream_preserves_known_usage_but_is_not_successful_content 的预期契约
    assert "exact original usage once" in verify(row, snapshot)


# 验证 original_http503_cannot_be_replaced_by_dispatch409_or_duplicate_outbox 场景，使用独立测试输入和断言
def test_original_http503_cannot_be_replaced_by_dispatch409_or_duplicate_outbox():
    # 为 original_http503_cannot_be_replaced_by_dispatch409_or_duplicate_outbox 准备 (row, snapshot) 场景数据
    row, snapshot = unknown_case()
    # 为 original_http503_cannot_be_replaced_by_dispatch409_or_duplicate_outbox 准备 raw 场景数据
    raw = b'{"error":{"code":"controlled_unavailable"}}'
    # 通过 row.update 维护 test_original_http503_cannot_be_replaced_by_dispatch409_or_duplicate_outbox 的阶段集合，使后续成员处理基于最新状态
    row.update(scenario="http503", status=503, received_hex=raw.hex())
    # 为 original_http503_cannot_be_replaced_by_dispatch409_or_duplicate_outbox 准备 snapshot['sent'][row['key']]['sent_he…
    snapshot["sent"][row["key"]]["sent_hex"] = raw.hex()
    # 为 original_http503_cannot_be_replaced_by_dispatch409_or_duplicate_outbox 准备 snapshot['upstream'][row['key']][0]['…
    snapshot["upstream"][row["key"]][0]["sent_hex"] = raw.hex()
    # 通过 snapshot[索引][索引].update 维护 test_original_http503_cannot_be_replaced_by_dispatch409_or_duplicate_outbox 的阶段集合，使…
    snapshot["audits"][0].update(status="failed", upstream_response={"body": raw.decode()}, client_response={"body": raw.decode()})
    # 核对 verify、row、snapshot 满足 original_http503_cannot_be_replaced_by_dispatch409_or_duplicate_outbox 的预期契约
    assert verify(row, snapshot) == []
    # 为 original_http503_cannot_be_replaced_by_dispatch409_or_duplicate_outbox 准备 replaced 场景数据
    replaced = deepcopy(row)
    # 通过 replaced.update 维护 test_original_http503_cannot_be_replaced_by_dispatch409_or_duplicate_outbox 的阶段集合，使后续成员处理基于…
    replaced.update(status=409, received_hex=b'{"error":{"code":"gateway_request_not_dispatchable"}}'.hex())
    # 核对 verify、replaced、snapshot 满足 original_http503_cannot_be_replaced_by_dispatch409_or_duplicate_outbox 的预期契约
    assert "original HTTP503 preserved" in verify(replaced, snapshot)
    # 为 original_http503_cannot_be_replaced_by_dispatch409_or_duplicate_outbox 准备 snapshot['outbox'] 场景数据
    snapshot["outbox"] = [{"request_id": "one"}]
    # 核对 verify、row、snapshot 满足 original_http503_cannot_be_replaced_by_dispatch409_or_duplicate_outbox 的预期契约
    assert "unknown usage has no invented accounting outbox" in verify(row, snapshot)
