"""Optional real-rule / real-HTTPS detector fixture for the unchanged pipeline driver.

Select BENCHMARK_CONTENT_MODE=local|external and an absent absolute
BENCHMARK_CONTENT_EVIDENCE path. External detection uses a private temporary TLS
server, not a paid provider. Both source snapshots load this same fixture file.
"""

# 装配 contextmanager 依赖，使 benchmark_gateway_content_fixture 使用标准接口完成其职责
from contextlib import contextmanager

# 装配 UTC, datetime, timedelta 依赖，使 benchmark_gateway_content_fixture 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 hashlib 依赖，使 benchmark_gateway_content_fixture 使用标准接口完成其职责
import hashlib

# 装配 BaseHTTPRequestHandler, ThreadingHTTPServer 依赖，使 benchmark_gateway_content_fixture 使用标准接口完成其职责
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# 装配 importlib.util 依赖，使 benchmark_gateway_content_fixture 使用标准接口完成其职责
import importlib.util

# 装配 ipaddress 依赖，使 benchmark_gateway_content_fixture 使用标准接口完成其职责
import ipaddress

# 装配 json 依赖，使 benchmark_gateway_content_fixture 使用标准接口完成其职责
import json

# 装配 math 依赖，使 benchmark_gateway_content_fixture 使用标准接口完成其职责
import math

# 装配 os 依赖，使 benchmark_gateway_content_fixture 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 benchmark_gateway_content_fixture 使用标准接口完成其职责
from pathlib import Path

# 装配 ssl 依赖，使 benchmark_gateway_content_fixture 使用标准接口完成其职责
import ssl

# 装配 tempfile 依赖，使 benchmark_gateway_content_fixture 使用标准接口完成其职责
import tempfile

# 装配 Lock, Thread 依赖，使 benchmark_gateway_content_fixture 使用标准接口完成其职责
from threading import Lock, Thread

# 装配 time 依赖，使 benchmark_gateway_content_fixture 使用标准接口完成其职责
import time


# 保存 POLICY_VERSION 的阶段状态，供 benchmark_gateway_content_fixture 后续判断与输出复用
POLICY_VERSION = 29
# 保存 RULE_COUNT 的阶段状态，供 benchmark_gateway_content_fixture 后续判断与输出复用
RULE_COUNT = 10
# 保存 EXPECTED_QUOTA_EQ_PER_REQUEST 的阶段状态，供 benchmark_gateway_content_fixture 后续判断与输出复用
EXPECTED_QUOTA_EQ_PER_REQUEST = "0.000011200000"
# 保存 _detector 的阶段状态，供 benchmark_gateway_content_fixture 后续判断与输出复用
_detector = None
# 保存 _base 的阶段状态，供 benchmark_gateway_content_fixture 后续判断与输出复用
_base = None
# 保存 _initial_request_count 的阶段状态，供 benchmark_gateway_content_fixture 后续判断与输出复用
_initial_request_count = 0


# 定义函数 configuration，接收 mode
def configuration(mode):
    # 用 mode 守住此处前置约束，不满足合法路径时立即拒绝继续
    if mode not in {"local", "external"}:
        # 终止 configuration 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("content fixture mode must be local or external")
    # 将 mode、POLICY_VERSION、RULE_COUNT、i、range 交还调用方，作为 configuration 的处理结果
    return {"mode": mode, "policy_version": POLICY_VERSION, "rule_count": RULE_COUNT,
            "regex": [rf"FORBIDDEN_{i}\b" for i in range(RULE_COUNT)],
            "mask": {"pattern": "benchmark", "replacement": "redacted"},
            "detector_delay_ms": 20 if mode == "external" else 0,
            "detector_decision": "allow"}


class Detector:
    """Bounded counters, content hashes and TLS server owned by this fixture only."""

    # 定义函数 __init__，接收 self, directory, decision, delay_ms, status
    def __init__(self, directory, *, decision="allow", delay_ms=20, status=200):
        # 用 decision、status、delay_ms 守住此处前置约束，不满足合法路径时立即拒绝继续
        if decision not in {"allow", "block"} or not 0 <= delay_ms <= 1000 or status not in {200, 503}:
            # 终止 __init__ 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("unsupported controlled detector scenario")
        # 为 __init__ 固定 (self.decision, self.delay_ms, self.status) 的成员与顺序，后续处理以此集合为边界
        self.decision, self.delay_ms, self.status = decision, delay_ms, status
        # 经 Lock 取得 self.lock，供 __init__ 后续步骤使用
        self.lock = Lock()
        # 为 __init__ 固定 self.counts 的成员与顺序，后续处理以此集合为边界
        self.counts = {"requests": 0, "body_bytes": 0, "unmasked_requests": 0,
                       "content_hash_counts": {}, "response_status": status}

        # 依赖 cryptography 的正式接口处理加密材料与真实性校验
        from cryptography import x509

        # 依赖 cryptography 的正式接口处理加密材料与真实性校验
        from cryptography.hazmat.primitives import hashes, serialization

        # 依赖 cryptography 的正式接口处理加密材料与真实性校验
        from cryptography.hazmat.primitives.asymmetric import ec

        # 依赖 cryptography 的正式接口处理加密材料与真实性校验
        from cryptography.x509.oid import NameOID

        # 经 ec.generate_private_key 取得 key，供 __init__ 后续步骤使用
        key = ec.generate_private_key(ec.SECP256R1())
        # 经 x509.Name 取得 name，供 __init__ 后续步骤使用
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "controlled-local-detector")])
        # 经 x509.CertificateBuilder(…).subject_name(…).issuer_name(…).public_key(…).se… 取得 cert，供 __init__ 后续步骤使用
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
                .serial_number(x509.random_serial_number())
                .not_valid_before(datetime.now(UTC) - timedelta(minutes=1))
                .not_valid_after(datetime.now(UTC) + timedelta(hours=2))
                .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),
                               critical=False).sign(key, hashes.SHA256()))
        # 保存 self.certificate 的阶段状态，供 __init__ 后续判断与输出复用
        self.certificate = Path(directory) / "detector.crt"
        # 保存 private_key 的阶段状态，供 __init__ 后续判断与输出复用
        private_key = Path(directory) / "detector.key"
        # 通过 self.certificate.write_bytes 交付 __init__ 的输出，使调用方或后续步骤取得结果
        self.certificate.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        # 通过 private_key.write_bytes 交付 __init__ 的输出，使调用方或后续步骤取得结果
        private_key.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                  serialization.NoEncryption()))
        # 调用 private_key.chmod 完成 __init__ 此阶段的边界操作
        private_key.chmod(0o600)
        # 保存 owner 的阶段状态，供 __init__ 后续判断与输出复用
        owner = self

        # 定义 Handler，集中描述该类型的数据与行为
        class Handler(BaseHTTPRequestHandler):
            # 保存 protocol_version 的阶段状态，供 __init__ 后续判断与输出复用
            protocol_version = "HTTP/1.1"

            # 定义函数 do_POST，接收 self
            def do_POST(self):
                # 经 int 取得 length，供 do_POST 后续步骤使用
                length = int(self.headers.get("Content-Length", "0"))
                # 依据 self.path、length 区分处理路径，保证 do_POST 只执行适用分支
                if self.path != "/detect" or not 0 < length <= 2 * 1024 * 1024:
                    # 调用 self.send_error 完成 do_POST 此阶段的边界操作
                    self.send_error(400)
                    # 在 do_POST 此路径结束处理，避免落入后续不适用的操作
                    return
                # 保存 raw 的本次读取快照，后续校验以同一份输入为准
                raw = self.rfile.read(length)
                # 恢复 body 的结构化输入，后续逻辑只处理解析后的数据形状
                body = json.loads(raw)
                # 保存 content 的阶段状态，供 do_POST 后续判断与输出复用
                content = body["content"]
                # 经 hashlib.sha256(…).hexdigest 取得 digest，供 do_POST 后续步骤使用
                digest = hashlib.sha256(content.encode()).hexdigest()
                # 在 owner.lock 的协调范围内处理共享状态，避免未受控的并发交错
                with owner.lock:
                    # 保存 counts 的阶段状态，供 do_POST 后续判断与输出复用
                    counts = owner.counts
                    # 推进 counts['requests'] 的累计状态，让后续判定包含本轮处理结果
                    counts["requests"] += 1
                    # 推进 counts['body_bytes'] 的累计状态，让后续判定包含本轮处理结果
                    counts["body_bytes"] += len(raw)
                    # 推进 counts['unmasked_requests'] 的累计状态，让后续判定包含本轮处理结果
                    counts["unmasked_requests"] += int("benchmark" in content)
                    # 保存 hashes 的阶段状态，供 do_POST 后续判断与输出复用
                    hashes = counts["content_hash_counts"]
                    # 依据 digest、hashes、len 区分处理路径，保证 do_POST 只执行适用分支
                    if digest not in hashes and len(hashes) >= 256:
                        # 调用 self.send_error 完成 do_POST 此阶段的边界操作
                        self.send_error(429)
                        # 在 do_POST 此路径结束处理，避免落入后续不适用的操作
                        return
                    # 保存 hashes[digest] 的阶段状态，供 do_POST 后续判断与输出复用
                    hashes[digest] = hashes.get(digest, 0) + 1
                # 调用 time.sleep 完成 do_POST 此阶段的边界操作
                time.sleep(owner.delay_ms / 1000)
                # 经 json.dumps(…).encode 取得 response，供 do_POST 后续步骤使用
                response = json.dumps({"decision": owner.decision, "reason": "controlled TLS detector"}).encode()
                # 调用 self.send_response 完成 do_POST 此阶段的边界操作
                self.send_response(owner.status)
                # 调用 self.send_header 完成 do_POST 此阶段的边界操作
                self.send_header("Content-Type", "application/json")
                # 调用 self.send_header 完成 do_POST 此阶段的边界操作
                self.send_header("Content-Length", str(len(response)))
                # 调用 self.end_headers 完成 do_POST 此阶段的边界操作
                self.end_headers()
                # 通过 self.wfile.write 交付 do_POST 的输出，使调用方或后续步骤取得结果
                self.wfile.write(response)

            # 定义函数 log_message，接收 self
            def log_message(self, *_):
                # 此分支无需额外操作，保留合法的空语句体
                pass

        # 经 ThreadingHTTPServer 取得 self.server，供 __init__ 后续步骤使用
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        # 保存 self.server.daemon_threads 的阶段状态，供 __init__ 后续判断与输出复用
        self.server.daemon_threads = True
        # 经 ssl.SSLContext 取得 context，供 __init__ 后续步骤使用
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        # 调用 context.load_cert_chain 完成 __init__ 此阶段的边界操作
        context.load_cert_chain(self.certificate, private_key)
        # 经 context.wrap_socket 取得 self.server.socket，供 __init__ 后续步骤使用
        self.server.socket = context.wrap_socket(self.server.socket, server_side=True)
        # 保存 self.endpoint 的阶段状态，供 __init__ 后续判断与输出复用
        self.endpoint = f"https://127.0.0.1:{self.server.server_port}/detect"
        # 保存 self.thread 的本次读取快照，后续校验以同一份输入为准
        self.thread = Thread(target=self.server.serve_forever, daemon=True)

    # 定义函数 __enter__，接收 self
    def __enter__(self):
        # 调用 self.thread.start 完成 __enter__ 此阶段的边界操作
        self.thread.start()
        # 将 self 交还调用方，作为 __enter__ 的处理结果
        return self

    # 定义函数 __exit__，接收 self
    def __exit__(self, *_):
        # 完成 self.server.shutdown 的资源收尾，避免 __exit__ 结束后继续占用该资源
        self.server.shutdown()
        # 调用 self.server.server_close 完成 __exit__ 此阶段的边界操作
        self.server.server_close()
        # 调用 self.thread.join 完成 __exit__ 此阶段的边界操作
        self.thread.join(timeout=5)
        # 用 self.thread.is_alive 守住此处前置约束，不满足合法路径时立即拒绝继续
        if self.thread.is_alive():
            # 终止 __exit__ 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("controlled detector failed to stop")


@contextmanager
def detector_environment(detector):
    """Use existing runtime settings and verified TLS; never bypass URL validation."""

    # 复用共享边界 app.core.config，避免在本模块复制其规则
    from app.core.config import settings

    # 为 detector_environment 固定 saved 的成员与顺序，后续处理以此集合为边界
    saved = (settings.CONTENT_SAFETY_ALLOWED_HOSTS, settings.CONTENT_SAFETY_ALLOW_PRIVATE_HOSTS)
    # 读取 old_ca 的环境覆盖值，使部署或测试参数由调用环境明确选择
    old_ca = os.environ.get("SSL_CERT_FILE")
    # 读取 old_no_proxy 的环境覆盖值，使部署或测试参数由调用环境明确选择
    old_no_proxy = os.environ.get("NO_PROXY")
    # 保存 settings.CONTENT_SAFETY_ALLOWED_HOSTS 的阶段状态，供 detector_environment 后续判断与输出复用
    settings.CONTENT_SAFETY_ALLOWED_HOSTS = "127.0.0.1"
    # 保存 settings.CONTENT_SAFETY_ALLOW_PRIVATE_HOSTS 的阶段状态，供 detector_environment 后续判断与输出复用
    settings.CONTENT_SAFETY_ALLOW_PRIVATE_HOSTS = True
    # 经 str 取得 os.environ['SSL_CERT_FILE']，供 detector_environment 后续步骤使用
    os.environ["SSL_CERT_FILE"] = str(detector.certificate)
    # 保存 os.environ['NO_PROXY'] 的阶段状态，供 detector_environment 后续判断与输出复用
    os.environ["NO_PROXY"] = "127.0.0.1,localhost"
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 空值
        yield
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 保存 (settings.CONTENT_SAFETY_ALLOWED_HOSTS, settings.CONTE… 的阶段状态，供 detector_environment 后续判断与输出复用
        settings.CONTENT_SAFETY_ALLOWED_HOSTS, settings.CONTENT_SAFETY_ALLOW_PRIVATE_HOSTS = saved
        # 逐轮处理 old_ca、old_no_proxy，使 detector_environment 按声明的范围推进
        for name, value in (("SSL_CERT_FILE", old_ca), ("NO_PROXY", old_no_proxy)):
            # 依据 value 区分处理路径，保证 detector_environment 只执行适用分支
            if value is None:
                # 通过 os.environ.pop 维护 detector_environment 的阶段集合，使后续成员处理基于最新状态
                os.environ.pop(name, None)
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 保存 os.environ[name] 的阶段状态，供 detector_environment 后续判断与输出复用
                os.environ[name] = value


# 定义函数 base_fixture，封装此处处理步骤
def base_fixture():
    # 明确修改模块级状态 _base
    global _base
    # 根据 _base 识别可提前完成的路径，避免继续执行后续步骤
    if _base is not None:
        # 将 _base 交还调用方，作为 base_fixture 的处理结果
        return _base
    # Resolve the sibling by absolute path, not the selected source tree's tools package.
    spec = importlib.util.spec_from_file_location("shared_pipeline_fixture", Path(__file__).with_name("benchmark_gateway_fixture.py"))
    # 用 spec、spec.loader 守住此处前置约束，不满足合法路径时立即拒绝继续
    if spec is None or spec.loader is None:
        # 终止 base_fixture 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("shared benchmark fixture is not importable")
    # 经 importlib.util.module_from_spec 取得 module，供 base_fixture 后续步骤使用
    module = importlib.util.module_from_spec(spec)
    # 调用 spec.loader.exec_module 完成 base_fixture 此阶段的边界操作
    spec.loader.exec_module(module)
    # 保存 _base 的阶段状态，供 base_fixture 后续判断与输出复用
    _base = module
    # 将 module 交还调用方，作为 base_fixture 的处理结果
    return module


# 定义异步函数 setup_content，接收 sessions, mode, endpoint, enterprise_id
async def setup_content(sessions, *, mode, endpoint=None, enterprise_id=1):

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy import select

    # 复用共享边界 app.domains.configuration.models，避免在本模块复制其规则
    from app.domains.configuration.models import ContentSafetyProviderConfig

    # 复用共享边界 app.domains.platform.models.content_detection_rule，避免在本模块复制其规则
    from app.domains.platform.models.content_detection_rule import ContentDetectionRule

    # 复用共享边界 app.domains.platform.models.content_safety_policy，避免在本模块复制其规则
    from app.domains.platform.models.content_safety_policy import ContentSafetyPolicy

    # 复用共享边界 app.domains.platform.models.masking_rule，避免在本模块复制其规则
    from app.domains.platform.models.masking_rule import MaskingRule

    # 经 configuration 取得 spec，供 setup_content 后续步骤使用
    spec = configuration(mode)
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as db:
        # 用 db.scalar、select(…).where、ContentSafetyPolicy.enterprise_id、ente… 守住此处前置约束，不满足合法路径时立即拒绝继续
        if await db.scalar(select(ContentSafetyPolicy.id).where(ContentSafetyPolicy.enterprise_id == enterprise_id)):
            # 终止 setup_content 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("content fixture refuses an existing tenant policy")
        # 通过 db.add 维护 setup_content 的阶段集合，使后续成员处理基于最新状态
        db.add(ContentSafetyPolicy(enterprise_id=enterprise_id, enabled=True, active_version=POLICY_VERSION,
                                  input_validation_enabled=True, output_validation_enabled=True,
                                  regex_enabled=True, cel_enabled=False, cloud_enabled=mode == "external",
                                  local_llm_enabled=False, cloud_failure_mode="block"))
        # 通过 db.add 维护 setup_content 的阶段集合，使后续成员处理基于最新状态
        db.add(MaskingRule(enterprise_id=enterprise_id, name="controlled mask", rule_type="keyword",
                           pattern="benchmark", replacement="redacted", mask_mode="full", is_active=True))
        # 逐轮处理 enumerate、spec，使 setup_content 按声明的范围推进
        for i, pattern in enumerate(spec["regex"]):
            # 通过 db.add 维护 setup_content 的阶段集合，使后续成员处理基于最新状态
            db.add(ContentDetectionRule(enterprise_id=enterprise_id, name=f"controlled regex {i}",
                                        rule_type="regex", pattern=pattern, scope="input", action="block", enabled=True))
        # 依据 mode 区分处理路径，保证 setup_content 只执行适用分支
        if mode == "external":
            # 用 endpoint、endpoint.startswith 守住此处前置约束，不满足合法路径时立即拒绝继续
            if not endpoint or not endpoint.startswith("https://127.0.0.1:"):
                # 终止 setup_content 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("controlled detector must use its owned TLS loopback endpoint")
            # 通过 db.add 维护 setup_content 的阶段集合，使后续成员处理基于最新状态
            db.add(ContentSafetyProviderConfig(enterprise_id=enterprise_id, provider="controlled-tls", enabled=True,
                                               public_config={"endpoint": endpoint, "timeout_ms": 5000, "tier": "cloud"}))


# 定义函数 collect_evidence，接收 schema, mode, detector
def collect_evidence(schema, mode, detector):

    # 装配 pymysql 依赖，使 collect_evidence 使用标准接口完成其职责
    import pymysql

    # 复用共享边界 app.core.config，避免在本模块复制其规则
    from app.core.config import settings

    # 把资源使用限定在 pymysql.connect(host=settings.MYSQL_HOST, port=se…, db.cursor() 内，退出时交还上下文管理器收尾
    with pymysql.connect(host=settings.MYSQL_HOST, port=settings.MYSQL_PORT, user=settings.MYSQL_USER,
                         password=settings.MYSQL_PASSWORD, database=schema, cursorclass=pymysql.cursors.DictCursor) as db, db.cursor() as cursor:
        # 调用 cursor.execute 完成 collect_evidence 此阶段的边界操作
        cursor.execute("SELECT COUNT(*) count FROM gateway_requests")
        # 保存 requests 的阶段状态，供 collect_evidence 后续判断与输出复用
        requests = cursor.fetchone()["count"] - _initial_request_count
        # 调用 cursor.execute 完成 collect_evidence 此阶段的边界操作
        cursor.execute("SELECT stage,action,error_code,latency_ms,metadata_json,provider_response_json FROM content_validation_events")
        # 按查询约定提取 events，让后续逻辑区分空结果和实际记录
        events = cursor.fetchall()
    # 按此处筛选与映射规则准备 inputs，限定后续处理的数据范围
    inputs = [event for event in events if event["stage"] == "input"]
    # 按此处筛选与映射规则准备 outputs，限定后续处理的数据范围
    outputs = [event for event in events if event["stage"] == "output"]
    # 定义函数 valid，接收 event
    def valid(event):
        # 保存 metadata 的阶段状态，供 valid 后续判断与输出复用
        metadata = json.loads(event["metadata_json"]) if isinstance(event["metadata_json"], str) else event["metadata_json"]
        # 保存 coverage 的阶段状态，供 valid 后续判断与输出复用
        coverage = metadata["coverage"]
        # 按此处筛选与映射规则准备 sources，限定后续处理的数据范围
        sources = {item["source"]: item for item in coverage["detectors"]}
        # 将 POLICY_VERSION、RULE_COUNT、event、coverage、mode 交还调用方，作为 valid 的处理结果
        return (event["action"] == "mask" and event["error_code"] is None
                and coverage["policy_version"] == POLICY_VERSION
                and sources["regex"]["rules_checked"] == RULE_COUNT
                and sources["mask"]["replacements"] > 0
                and (mode != "external" or sources["cloud"]["status"] == "passed"))
    # 经 configuration 取得 specification，供 collect_evidence 后续步骤使用
    specification = configuration(mode)
    # 保存 detector_counts 的阶段状态，供 collect_evidence 后续判断与输出复用
    detector_counts = dict(detector.counts) if detector else {"requests": 0}
    # 经 sorted 取得 latencies，供 collect_evidence 后续步骤使用
    latencies = sorted(event["latency_ms"] for event in inputs if event["latency_ms"] is not None)
    # 为 collect_evidence 固定 output_reasons 的成员与顺序，后续处理以此集合为边界
    output_reasons = []
    # 逐轮处理 outputs，使 collect_evidence 按声明的范围推进
    for event in outputs:
        # 保存 metadata 的阶段状态，供 collect_evidence 后续判断与输出复用
        metadata = json.loads(event["metadata_json"]) if isinstance(event["metadata_json"], str) else event["metadata_json"]
        # 通过 output_reasons.append 维护 collect_evidence 的阶段集合，使后续成员处理基于最新状态
        output_reasons.append(metadata["coverage"].get("reason"))
    # 将 specification、requests、detector_counts、hashlib.sha256… 交还调用方，作为 collect_evidence 的处理结果
    return {"configuration": specification,
            "configuration_sha256": hashlib.sha256(json.dumps(specification, sort_keys=True).encode()).hexdigest(),
            "requests_including_warmup": requests, "input_events": len(inputs), "output_events": len(outputs),
            "valid_input_events": sum(valid(event) for event in inputs), "detector": detector_counts,
            "validation_latency_ms_including_warmup": {name: latencies[max(0, math.ceil(len(latencies) * fraction) - 1)]
                                      if latencies else None for name, fraction in (("p50", .5), ("p95", .95), ("p99", .99))},
            "output_deferred_events": output_reasons.count("output_validation_deferred"),
            "valid": (requests > 0 and len(inputs) == len(outputs) == requests and all(valid(e) for e in inputs)
                      and output_reasons.count("output_validation_deferred") == requests
                      and (mode != "external" or (detector_counts["requests"] == requests
                           and detector_counts["unmasked_requests"] == 0))),
            "boundary": "real SQL policy/rules, production content transport and ephemeral verified TLS; synthetic detector server thread CPU/RSS included in gateway process"}


# 定义函数 initialize_schema，接收 schema
@contextmanager
def initialize_schema(schema):
    # 明确修改模块级状态 _detector
    global _detector
    # 读取 mode 的环境覆盖值，使部署或测试参数由调用环境明确选择
    mode = os.environ.get("BENCHMARK_CONTENT_MODE", "local")
    # 调用 configuration 完成 initialize_schema 此阶段的边界操作
    configuration(mode)
    # 经 Path 取得 evidence，供 initialize_schema 后续步骤使用
    evidence = Path(os.environ["BENCHMARK_CONTENT_EVIDENCE"])
    # 用 evidence.exists、evidence.is_absolute 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not evidence.is_absolute() or evidence.exists():
        # 终止 initialize_schema 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("content evidence must be an absent absolute path")
    # 把资源使用限定在 base_fixture().initialize_schema(schema), tempfile.TemporaryDirectory(prefix='controlled-de… 内，退出时交还上下文管…
    with base_fixture().initialize_schema(schema), tempfile.TemporaryDirectory(prefix="controlled-detector-") as directory:
        # 定义函数 resources，封装此处处理步骤
        @contextmanager
        def resources():
            # 明确修改模块级状态 _detector
            global _detector
            # 依据 mode 区分处理路径，保证 resources 只执行适用分支
            if mode == "external":
                # 把资源使用限定在 Detector(directory), detector_environment(detector) 内，退出时交还上下文管理器收尾
                with Detector(directory) as detector, detector_environment(detector):
                    # 保存 _detector 的阶段状态，供 resources 后续判断与输出复用
                    _detector = detector
                    # 向调用方逐项交付 空值
                    yield
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 向调用方逐项交付 空值
                yield
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 把资源使用限定在 resources() 内，退出时交还上下文管理器收尾
            with resources():
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 向调用方逐项交付 schema
                    yield schema
                # 无论前面成功或失败，均执行此处的最终收尾
                finally:
                    # 经 collect_evidence 取得 report，供 initialize_schema 后续步骤使用
                    report = collect_evidence(schema, mode, _detector)
                    # 把资源使用限定在 evidence.open('x') 内，退出时交还上下文管理器收尾
                    with evidence.open("x") as handle:
                        # 通过 json.dump 交付 initialize_schema 的输出，使调用方或后续步骤取得结果
                        json.dump(report, handle, indent=2)
                    # 调用 evidence.chmod 完成 initialize_schema 此阶段的边界操作
                    evidence.chmod(0o600)
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 保存 _detector 的阶段状态，供 initialize_schema 后续判断与输出复用
            _detector = None


# 定义异步函数 setup，接收 sessions, size, upstream_url, keys
async def setup(sessions, size, upstream_url, *, keys=1):
    # 明确修改模块级状态 _initial_request_count
    global _initial_request_count

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy import text

    # 异步调用完成后保留 raw_keys，供 setup 后续步骤使用
    raw_keys = await base_fixture().setup(sessions, size, upstream_url, keys=keys)
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as db:
        # 经 int 取得 _initial_request_count，供 setup 后续步骤使用
        _initial_request_count = int(await db.scalar(text("SELECT COUNT(*) FROM gateway_requests")))
    # 等待 setup_content 完成 setup 此阶段的边界操作
    await setup_content(sessions, mode=os.environ.get("BENCHMARK_CONTENT_MODE", "local"),
                        endpoint=_detector.endpoint if _detector else None)
    # 将 raw_keys 交还调用方，作为 setup 的处理结果
    return raw_keys
