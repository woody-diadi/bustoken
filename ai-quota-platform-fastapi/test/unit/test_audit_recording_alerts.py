"""Real loopback HTTP receiver proves DB-independent notifications and retry bounds."""

# 装配 BaseHTTPRequestHandler, ThreadingHTTPServer 依赖，使 test_audit_recording_alerts 使用标准接口完成其职责
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# 装配 json 依赖，使 test_audit_recording_alerts 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_audit_recording_alerts 使用标准接口完成其职责
from pathlib import Path

# 装配 threading 依赖，使 test_audit_recording_alerts 使用标准接口完成其职责
import threading

# 装配 pytest 依赖，使 test_audit_recording_alerts 使用标准接口完成其职责
import pytest

# 装配 adapter 依赖，使 test_audit_recording_alerts 使用标准接口完成其职责
from tools import audit_recording_alerts as adapter


# 定义函数 endpoint，接收 monkeypatch
@pytest.fixture
def endpoint(monkeypatch):
    # 为 endpoint 准备 control 场景数据
    control = {
        "recording": "unavailable",
        "gaps": 3,
        "generation": "process-one",
        "post_status": 500,
        "get_status": 503,
        "posts": [],
    }

    # 定义 Handler，集中描述该类型的数据与行为
    class Handler(BaseHTTPRequestHandler):
        # 定义函数 do_GET，接收 self
        def do_GET(self):
            # 调用 self.send_response 完成 do_GET 此阶段的边界操作
            self.send_response(control["get_status"])
            # 调用 self.end_headers 完成 do_GET 此阶段的边界操作
            self.end_headers()
            # 通过 self.wfile.write 交付 do_GET 的输出，使调用方或后续步骤取得结果
            self.wfile.write(
                json.dumps(
                    {
                        "data": {
                            "instance_id": "gateway-one",
                            "audit_recording": {
                                "recording": control["recording"],
                                "producer_instance_id": control["generation"],
                                "counts": {"gaps": control["gaps"], "unavailable": 3},
                                "last_gap": {"enterprise_id": 700, "request_id": "PRIVATE_REQUEST"},
                            },
                        }
                    }
                ).encode()
            )

        # 定义函数 do_POST，接收 self
        def do_POST(self):
            # 通过 control[索引].append 维护 do_POST 的阶段集合，使后续成员处理基于最新状态
            control["posts"].append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            # 调用 self.send_response 完成 do_POST 此阶段的边界操作
            self.send_response(control["post_status"])
            # 调用 self.end_headers 完成 do_POST 此阶段的边界操作
            self.end_headers()

        # 定义函数 log_message，接收 self
        def log_message(self, *args):
            # 此分支无需额外操作，保留合法的空语句体
            pass

    # 为 endpoint 准备 server 场景数据
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    # 保存 worker 的本次读取快照，后续校验以同一份输入为准
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    # 调用 worker.start 完成 endpoint 此阶段的边界操作
    worker.start()
    # 为 endpoint 准备 url 场景数据
    url = f"http://127.0.0.1:{server.server_port}"
    # 为 endpoint 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setenv("SYNTHETIC_AUDIT_WEBHOOK", url + "/receiver")
    # 为 endpoint 准备 config 场景数据
    config = {
        "targets": [{"name": "gateway-one", "url": url + "/health/ready"}],
        "webhook_url_env": "SYNTHETIC_AUDIT_WEBHOOK",
        "reminder_seconds": 300,
    }
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 (control, config)
        yield control, config
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 server.shutdown 的资源收尾，避免 endpoint 结束后继续占用该资源
        server.shutdown()
        # 调用 server.server_close 完成 endpoint 此阶段的边界操作
        server.server_close()
        # 调用 worker.join 完成 endpoint 此阶段的边界操作
        worker.join(timeout=2)


# 验证 real_http_503_gap_default_observe_restart_retry_and_recovery 场景，使用独立测试输入和断言
def test_real_http_503_gap_default_observe_restart_retry_and_recovery(endpoint, tmp_path, capsys):
    # 为 real_http_503_gap_default_observe_restart_retry_and_recovery 准备 (control, config) 场景数据
    control, config = endpoint
    # 为 real_http_503_gap_default_observe_restart_retry_and_recovery 准备 directory 场景数据
    directory = tmp_path / "checkpoint"
    # 为 real_http_503_gap_default_observe_restart_retry_and_recovery 准备 first 场景数据
    first = adapter.poll(config, directory, now=1000)
    assert control["posts"] == []  # No opt-in, no external side effect.
    # 为 real_http_503_gap_default_observe_restart_retry_and_recovery 准备 identity 场景数据
    identity = first["pending"][0]["payload"]["event_id"]
    # 为 real_http_503_gap_default_observe_restart_retry_and_recovery 准备 failed 场景数据
    failed = adapter.poll(config, directory, send=True, now=1000)
    # 核对 failed 满足 real_http_503_gap_default_observe_restart_retry_and_recovery 的预期契约
    assert failed["pending"][0]["attempts"] == 1
    # 核对 failed 满足 real_http_503_gap_default_observe_restart_retry_and_recovery 的预期契约
    assert failed["pending"][0]["next_at"] == 1030
    # 核对 json.dumps、failed 满足 real_http_503_gap_default_observe_restart_retry_and_recovery 的预期契约
    assert "PRIVATE_REQUEST" not in json.dumps(failed)
    # 核对 json.dumps、control 满足 real_http_503_gap_default_observe_restart_retry_and_recovery 的预期契约
    assert "enterprise_id" not in json.dumps(control["posts"])
    # 核对 capsys.readouterr(…).err、capsys.readouterr 满足 real_http_503_gap_default_observe_restart_retry_and_recovery 的预期…
    assert "receiver_accepted" not in capsys.readouterr().err
    # Every poll reloads disk, as a fresh process does; recovery cannot discard an unaccepted critical notice.
    control["recording"] = "database"
    # 为 real_http_503_gap_default_observe_restart_retry_and_recovery 准备 recovered 场景数据
    recovered = adapter.poll(config, directory, send=True, now=1010)
    # 核对 len、control 满足 real_http_503_gap_default_observe_restart_retry_and_recovery 的预期契约
    assert len(control["posts"]) == 1
    # 核对 item、recovered 满足 real_http_503_gap_default_observe_restart_retry_and_recovery 的预期契约
    assert [item["payload"]["kind"] for item in recovered["pending"]] == ["opened", "recovered"]
    # 为 real_http_503_gap_default_observe_restart_retry_and_recovery 准备 control['post_status'] 场景数据
    control["post_status"] = 204
    # 调用 adapter.poll 完成 test_real_http_503_gap_default_observe_restart_retry_and_recovery 此阶段的边界操作
    adapter.poll(config, directory, send=True, now=1030)
    # 核对 identity、item、control 满足 real_http_503_gap_default_observe_restart_retry_and_recovery 的预期契约
    assert [item["event_id"] for item in control["posts"]] == [identity, identity]
    # 为 real_http_503_gap_default_observe_restart_retry_and_recovery 准备 final 场景数据
    final = adapter.poll(config, directory, send=True, now=1045)
    # 核对 final 满足 real_http_503_gap_default_observe_restart_retry_and_recovery 的预期契约
    assert final["pending"] == []
    # 核对 control 满足 real_http_503_gap_default_observe_restart_retry_and_recovery 的预期契约
    assert control["posts"][-1]["kind"] == "recovered"
    # 核对 control 满足 real_http_503_gap_default_observe_restart_retry_and_recovery 的预期契约
    assert control["posts"][-1]["duration_seconds"] == 10
    # 核对 capsys.readouterr(…).err、capsys.readouterr 满足 real_http_503_gap_default_observe_restart_retry_and_recovery 的预期…
    assert "receiver_accepted" in capsys.readouterr().err
    # 核对 Path(…).stat(…).st_mode、Path(…).stat、Path、directory 满足 real_http_503_gap_default_observe_restart_retry_and_rec…
    assert Path(directory / "checkpoint.json").stat().st_mode & 0o077 == 0


# 验证 probe_failure_and_queue_capacity_remain_explicit 场景，使用独立测试输入和断言
def test_probe_failure_and_queue_capacity_remain_explicit(endpoint, tmp_path, monkeypatch, capsys):
    # 为 probe_failure_and_queue_capacity_remain_explicit 准备 (control, config) 场景数据
    control, config = endpoint
    # 为 probe_failure_and_queue_capacity_remain_explicit 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(adapter, "MAX_PENDING", 1)
    # 为 probe_failure_and_queue_capacity_remain_explicit 准备 control['get_status'] 场景数据
    control["get_status"] = 500
    # 为 probe_failure_and_queue_capacity_remain_explicit 准备 first 场景数据
    first = adapter.poll(config, tmp_path / "state", now=100)
    # 核对 first 满足 probe_failure_and_queue_capacity_remain_explicit 的预期契约
    assert first["pending"][0]["payload"]["condition"] == "probe_unavailable"
    # 为 probe_failure_and_queue_capacity_remain_explicit 准备 control['get_status'] 场景数据
    control["get_status"] = 503
    # 为 probe_failure_and_queue_capacity_remain_explicit 准备 control['recording'] 场景数据
    control["recording"] = "database"
    # 为 probe_failure_and_queue_capacity_remain_explicit 准备 control['gaps'] 场景数据
    control["gaps"] = 0
    # 为 probe_failure_and_queue_capacity_remain_explicit 准备 full 场景数据
    full = adapter.poll(config, tmp_path / "state", now=120)
    # 核对 len、full 满足 probe_failure_and_queue_capacity_remain_explicit 的预期契约
    assert len(full["pending"]) == 1 and full["overflow_count"] == 1
    # 核对 capsys.readouterr(…).err、capsys.readouterr 满足 probe_failure_and_queue_capacity_remain_explicit 的预期契约
    assert "queue_full" in capsys.readouterr().err
    # Remove nothing until receiver acceptance; recovery is discoverable on the next poll.
    control["post_status"] = 200
    # 调用 adapter.poll 完成 test_probe_failure_and_queue_capacity_remain_explicit 此阶段的边界操作
    adapter.poll(config, tmp_path / "state", send=True, now=140)
    # 为 probe_failure_and_queue_capacity_remain_explicit 准备 final 场景数据
    final = adapter.poll(config, tmp_path / "state", send=True, now=160)
    # 核对 final 满足 probe_failure_and_queue_capacity_remain_explicit 的预期契约
    assert final["pending"] == []
    # 核对 item、control 满足 probe_failure_and_queue_capacity_remain_explicit 的预期契约
    assert [item["kind"] for item in control["posts"]] == ["opened", "recovered"]


# 验证 flapping_dedup_persists_and_counter_gap_is_not_hidden_by_healthy_state 场景，使用独立测试输入和断言
def test_flapping_dedup_persists_and_counter_gap_is_not_hidden_by_healthy_state(endpoint, tmp_path):
    # 为 flapping_dedup_persists_and_counter_gap_is_not_hidden_by_healthy_state 准备 (control, config) 场景数据
    control, config = endpoint
    # 为 flapping_dedup_persists_and_counter_gap_is_not_hidden_by_healthy_state 准备 control['recording'] 场景数据
    control["recording"] = "database"
    # 为 flapping_dedup_persists_and_counter_gap_is_not_hidden_by_healthy_state 准备 directory 场景数据
    directory = tmp_path / "state"
    # 为 flapping_dedup_persists_and_counter_gap_is_not_hidden_by_healthy_state 准备 first 场景数据
    first = adapter.poll(config, directory, now=100)
    # 核对 first 满足 flapping_dedup_persists_and_counter_gap_is_not_hidden_by_healthy_state 的预期契约
    assert first["pending"][0]["payload"]["condition"] == "gap_detected"
    # 调用 adapter.poll 完成 test_flapping_dedup_persists_and_counter_gap_is_not_hidden_by_healthy_state 此阶段的边界操作
    adapter.poll(config, directory, now=101)
    # 逐轮处理 range，使 test_flapping_dedup_persists_and_counter_gap_is_not_hidden_by_healthy_state 按声明的范围推进
    for instant in range(102, 112):
        # 为 flapping_dedup_persists_and_counter_gap_is_not_hidden_by_healthy_state 准备 control['recording'] 场景数据
        control["recording"] = "unavailable" if instant % 2 == 0 else "database"
        # 为 flapping_dedup_persists_and_counter_gap_is_not_hidden_by_healthy_state 准备 state 场景数据
        state = adapter.poll(config, directory, now=instant)
    assert len(state["pending"]) == 3  # gap, recovery, first critical escalation; no per-transition flood.
    # A rate-limited final recovery must still be emitted when cooldown ends.
    final = adapter.poll(config, directory, now=162)
    # 核对 len、final 满足 flapping_dedup_persists_and_counter_gap_is_not_hidden_by_healthy_state 的预期契约
    assert len(final["pending"]) == 4 and final["pending"][-1]["payload"]["kind"] == "recovered"


# 验证 private_config_and_transport_are_explicit 场景，使用独立测试输入和断言
def test_private_config_and_transport_are_explicit(tmp_path):
    # 为 private_config_and_transport_are_explicit 准备 config 场景数据
    config = tmp_path / "config.json"
    # 通过 config.write_text 交付 test_private_config_and_transport_are_explicit 的输出，使调用方或后续步骤取得结果
    config.write_text(json.dumps({"targets": [{"name": "gateway", "url": "https://gateway.invalid/health/ready"}]}))
    # 调用 config.chmod 完成 test_private_config_and_transport_are_explicit 此阶段的边界操作
    config.chmod(0o600)
    # 核对 adapter.read_config、config 满足 private_config_and_transport_are_explicit 的预期契约
    assert adapter.read_config(config)["targets"][0]["name"] == "gateway"
    # 调用 config.chmod 完成 test_private_config_and_transport_are_explicit 此阶段的边界操作
    config.chmod(0o644)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 private_config_and_transport_are_explicit 通过
    with pytest.raises(ValueError, match="private_path"):
        # 调用 adapter.read_config 完成 test_private_config_and_transport_are_explicit 此阶段的边界操作
        adapter.read_config(config)
    # 逐轮处理 此处限定的输入，使 test_private_config_and_transport_are_explicit 按声明的范围推进
    for url in ("http://external.invalid", "https://user:secret@example.invalid", "file:///tmp/test"):
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 private_config_and_transport_are_explicit 通过
        with pytest.raises(ValueError):
            # 调用 adapter.validate_url 完成 test_private_config_and_transport_are_explicit 此阶段的边界操作
            adapter.validate_url(url)


# 验证 gap_between_probes_stays_critical_while_spool_has_recovered 场景，使用独立测试输入和断言
def test_gap_between_probes_stays_critical_while_spool_has_recovered(endpoint, tmp_path):
    # 为 gap_between_probes_stays_critical_while_spool_has_recovered 准备 (control, config) 场景数据
    control, config = endpoint
    # 为 gap_between_probes_stays_critical_while_spool_has_recovered 准备 control['gaps'] 场景数据
    control["gaps"] = 0
    # 为 gap_between_probes_stays_critical_while_spool_has_recovered 准备 directory 场景数据
    directory = tmp_path / "state"
    # 调用 adapter.poll 完成 test_gap_between_probes_stays_critical_while_spool_has_recovered 此阶段的边界操作
    adapter.poll(config, directory, now=100)
    # 为 gap_between_probes_stays_critical_while_spool_has_recovered 准备 control['recording'] 场景数据
    control["recording"] = "spool"
    # 为 gap_between_probes_stays_critical_while_spool_has_recovered 准备 control['gaps'] 场景数据
    control["gaps"] = 1
    # 为 gap_between_probes_stays_critical_while_spool_has_recovered 准备 state 场景数据
    state = adapter.poll(config, directory, now=115)
    # 为 gap_between_probes_stays_critical_while_spool_has_recovered 准备 notification 场景数据
    notification = state["pending"][-1]["payload"]
    # 核对 notification 满足 gap_between_probes_stays_critical_while_spool_has_recovered 的预期契约
    assert notification["condition"] == "gap_detected" and notification["severity"] == "critical"
    # 核对 notification 满足 gap_between_probes_stays_critical_while_spool_has_recovered 的预期契约
    assert notification["recording"] == "spool" and notification["started_at"] == 100
    # The first observation of a restarted producer must not baseline away its existing gaps.
    first = adapter.poll(config, tmp_path / "fresh-instance", now=120)
    # 核对 first 满足 gap_between_probes_stays_critical_while_spool_has_recovered 的预期契约
    assert first["pending"][0]["payload"]["severity"] == "critical"


# 验证 new_gap_during_cooldown_survives_until_it_can_be_notified 场景，使用独立测试输入和断言
def test_new_gap_during_cooldown_survives_until_it_can_be_notified(endpoint, tmp_path):
    # 为 new_gap_during_cooldown_survives_until_it_can_be_notified 准备 (control, config) 场景数据
    control, config = endpoint
    # 通过 control.update 维护 test_new_gap_during_cooldown_survives_until_it_can_be_notified 的阶段集合，使后续成员处理基于最新状态
    control.update(recording="database", gaps=1)
    # 为 new_gap_during_cooldown_survives_until_it_can_be_notified 准备 directory 场景数据
    directory = tmp_path / "state"
    # 调用 adapter.poll 完成 test_new_gap_during_cooldown_survives_until_it_can_be_notified 此阶段的边界操作
    adapter.poll(config, directory, now=100)
    # 调用 adapter.poll 完成 test_new_gap_during_cooldown_survives_until_it_can_be_notified 此阶段的边界操作
    adapter.poll(config, directory, now=110)
    # 为 new_gap_during_cooldown_survives_until_it_can_be_notified 准备 control['gaps'] 场景数据
    control["gaps"] = 2
    # 为 new_gap_during_cooldown_survives_until_it_can_be_notified 准备 limited 场景数据
    limited = adapter.poll(config, directory, now=120)
    # 核对 limited 满足 new_gap_during_cooldown_survives_until_it_can_be_notified 的预期契约
    assert limited["targets"]["gateway-one"]["gap_pending"]
    # 核对 limited 满足 new_gap_during_cooldown_survives_until_it_can_be_notified 的预期契约
    assert limited["targets"]["gateway-one"]["gap_watermark"] == 1
    # 为 new_gap_during_cooldown_survives_until_it_can_be_notified 准备 final 场景数据
    final = adapter.poll(config, directory, now=180)
    # 按此处筛选与映射规则准备 critical，限定后续处理的数据范围
    critical = [item["payload"] for item in final["pending"] if item["payload"]["severity"] == "critical"]
    # 核对 item、critical 满足 new_gap_during_cooldown_survives_until_it_can_be_notified 的预期契约
    assert [item["counts"]["gaps"] for item in critical] == [1, 2]


# 验证 restart_preserves_old_generation_gap_still_waiting_for_cooldown 场景，使用独立测试输入和断言
def test_restart_preserves_old_generation_gap_still_waiting_for_cooldown(endpoint, tmp_path):
    # 为 restart_preserves_old_generation_gap_still_waiting_for_cooldown 准备 (control, config) 场景数据
    control, config = endpoint
    # 通过 control.update 维护 test_restart_preserves_old_generation_gap_still_waiting_for_cooldown 的阶段集合，使后续成员处理基于最新状态
    control.update(recording="database", gaps=1)
    # 为 restart_preserves_old_generation_gap_still_waiting_for_cooldown 准备 directory 场景数据
    directory = tmp_path / "state"
    # 调用 adapter.poll 完成 test_restart_preserves_old_generation_gap_still_waiting_for_cooldown 此阶段的边界操作
    adapter.poll(config, directory, now=100)
    # 调用 adapter.poll 完成 test_restart_preserves_old_generation_gap_still_waiting_for_cooldown 此阶段的边界操作
    adapter.poll(config, directory, now=110)
    # 为 restart_preserves_old_generation_gap_still_waiting_for_cooldown 准备 control['gaps'] 场景数据
    control["gaps"] = 2
    # 调用 adapter.poll 完成 test_restart_preserves_old_generation_gap_still_waiting_for_cooldown 此阶段的边界操作
    adapter.poll(config, directory, now=120)
    # 通过 control.update 维护 test_restart_preserves_old_generation_gap_still_waiting_for_cooldown 的阶段集合，使后续成员处理基于最新状态
    control.update(generation="process-two", gaps=3)
    # 为 restart_preserves_old_generation_gap_still_waiting_for_cooldown 准备 final 场景数据
    final = adapter.poll(config, directory, now=130)
    # 按此处筛选与映射规则准备 losses，限定后续处理的数据范围
    losses = [item["payload"] for item in final["pending"] if item["payload"]["severity"] == "critical"]
    # 核对 item、losses 满足 restart_preserves_old_generation_gap_still_waiting_for_cooldown 的预期契约
    assert [(item["producer_instance_id"], item["counts"]["gaps"]) for item in losses] == [
        ("process-one", 1),
        ("process-one", 2),
        ("process-two", 3),
    ]


# 验证 fixed_service_instance_counter_restart_cannot_hide_new_gaps 场景，使用独立测试输入和断言
@pytest.mark.parametrize("new_generation", [True, False])
def test_fixed_service_instance_counter_restart_cannot_hide_new_gaps(endpoint, tmp_path, new_generation):
    # 为 fixed_service_instance_counter_restart_cannot_hide_new_gaps 准备 (control, config) 场景数据
    control, config = endpoint
    # 通过 control.update 维护 test_fixed_service_instance_counter_restart_cannot_hide_new_gaps 的阶段集合，使后续成员处理基于最新状态
    control.update(recording="database", gaps=10)
    # 为 fixed_service_instance_counter_restart_cannot_hide_new_gaps 准备 directory 场景数据
    directory = tmp_path / "state"
    # 调用 adapter.poll 完成 test_fixed_service_instance_counter_restart_cannot_hide_new_gaps 此阶段的边界操作
    adapter.poll(config, directory, now=100)
    # 为 fixed_service_instance_counter_restart_cannot_hide_new_gaps 准备 control['gaps'] 场景数据
    control["gaps"] = 3
    # 依据 new_generation 区分处理路径，保证 test_fixed_service_instance_counter_restart_cannot_hide_new_gaps 只执行适用分支
    if new_generation:
        # 为 fixed_service_instance_counter_restart_cannot_hide_new_gaps 准备 control['generation'] 场景数据
        control["generation"] = "process-two"
    # 为 fixed_service_instance_counter_restart_cannot_hide_new_gaps 准备 final 场景数据
    final = adapter.poll(config, directory, now=200)
    # 核对 final 满足 fixed_service_instance_counter_restart_cannot_hide_new_gaps 的预期契约
    assert final["pending"][-1]["payload"]["severity"] == "critical"
    # 核对 final 满足 fixed_service_instance_counter_restart_cannot_hide_new_gaps 的预期契约
    assert final["pending"][-1]["payload"]["counts"]["gaps"] == 3
