"""CEL 正文复用的请求隔离、惰性分配、规则语义和释放边界；不执行性能计时。"""

# 弱引用检查正文生命周期，真实 CEL 引擎负责判断，所有输入均为合成数据。
from dataclasses import asdict

# 装配 gc 依赖，使 test_content_safety_cel_content 使用标准接口完成其职责
import gc

# 装配 hashlib 依赖，使 test_content_safety_cel_content 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 test_content_safety_cel_content 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_content_safety_cel_content 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_content_safety_cel_content 使用标准接口完成其职责
from typing import Any

# 装配 weakref 依赖，使 test_content_safety_cel_content 使用标准接口完成其职责
import weakref

# 装配 InterpretedRunner, celtypes 依赖，使 test_content_safety_cel_content 使用标准接口完成其职责
from celpy import InterpretedRunner, celtypes

# 装配 Context 依赖，使 test_content_safety_cel_content 使用标准接口完成其职责
from celpy.evaluation import Context

# 装配 pytest 依赖，使 test_content_safety_cel_content 使用标准接口完成其职责
import pytest

# 复用合成策略和规则构造器，不读取开发数据库或调用外部检测服务。
from app.domains.integrations import content_safety as safety

# 复用真实实现 test.unit.test_be08_content_safety_workflows，避免在本模块复制其规则
from test.unit.test_be08_content_safety_workflows import policy

# 复用真实实现 test.unit.test_be08_content_safety_workflows，避免在本模块复制其规则
from test.unit.test_be08_content_safety_workflows import rule as masking_rule

# 复用真实实现 test.unit.test_content_safety_cel_cache，避免在本模块复制其规则
from test.unit.test_content_safety_cel_cache import rule, without_timings


async def evaluate(rules: list[SimpleNamespace], **changes: Any) -> safety.ContentSafetyEvaluation:
    """通过真实输入审核入口评估，所有配置均显式提供。"""
    # 测试可调整正文、规则及策略，未指定的检测器不接触数据库或网络。
    arguments: dict[str, Any] = {
        "enterprise_id": 7,
        "protocol": "openai_chat",
        "model": "synthetic",
        "stage": "input",
        "value": "合成秘密🙂",
        "policy": policy(regex_enabled=False, cel_enabled=True, max_content_chars=1_000_000),
        "masking_rules": [],
        "detection_rules": [],
        "cel_rules": rules,
        "provider_configs": [],
    }
    # 通过 arguments.update 维护 evaluate 的阶段集合，使后续成员处理基于最新状态
    arguments.update(changes)
    # 将 safety.evaluate_content、arguments 交还调用方，作为 evaluate 的处理结果
    return await safety.evaluate_content(None, **arguments)


@pytest.fixture
def evaluations(monkeypatch: pytest.MonkeyPatch) -> list[tuple[InterpretedRunner, Context]]:
    """保留求值时的执行器和上下文，验证只复用正文而不复用请求状态。"""
    # 不替换判断结果；保留对象只用于身份断言，生命周期另用弱引用测试。
    calls: list[tuple[InterpretedRunner, Context]] = []
    # 为 evaluations 准备 original 场景数据
    original = InterpretedRunner.evaluate

    def observed(runner: InterpretedRunner, context: Context) -> celtypes.Value:
        """记录真实求值入口，包括后来抛错的规则。"""
        # 上下文仍由原引擎处理，不改写字典或其中不可变正文。
        calls.append((runner, context))
        # 将 original、runner、context 交还调用方，作为 observed 的处理结果
        return original(runner, context)

    # 为 evaluations 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(InterpretedRunner, "evaluate", observed)
    # 将 calls 交还调用方，作为 evaluations 的处理结果
    return calls


async def test_large_content_is_shared_but_evaluations_stay_independent(
    evaluations: list[tuple[InterpretedRunner, Context]],
) -> None:
    """256 KiB 正文只构造一份 CEL 值，十条规则全部独立执行。"""
    # 十条未命中规则确保走完循环，避免把提前阻断误认为重复构造已消除。
    value = "a" * (262144 - 2)
    # 保留 result 的实际执行结果，供 large_content_is_shared_but_evaluations_stay_independent 核对行为
    result = await evaluate([rule('content.contains("missing")', rule_id=i) for i in range(10)], value=value)
    # 核对 result.action、len、evaluations 满足 large_content_is_shared_but_evaluations_stay_independent 的预期契约
    assert result.action == "allow" and len(evaluations) == 10
    # 按此处筛选与映射规则准备 contents，限定后续处理的数据范围
    contents = [context["content"] for _, context in evaluations]
    # 核对 all、content、contents 满足 large_content_is_shared_but_evaluations_stay_independent 的预期契约
    assert all(content is contents[0] for content in contents)
    # 核对 len、str、contents 满足 large_content_is_shared_but_evaluations_stay_independent 的预期契约
    assert len(str(contents[0])) == 262144
    # 核对 len、id、runner、evaluations、_ 满足 large_content_is_shared_but_evaluations_stay_independent 的预期契约
    assert len({id(runner) for runner, _ in evaluations}) == 10
    # 核对 len、id、context、evaluations、_ 满足 large_content_is_shared_but_evaluations_stay_independent 的预期契约
    assert len({id(context) for _, context in evaluations}) == 10


@pytest.mark.parametrize("protocol", ["openai_chat", "openai_responses", "anthropic_messages"])
async def test_masked_content_and_request_identity_remain_fresh(
    protocol: str, evaluations: list[tuple[InterpretedRunner, Context]]
) -> None:
    """各协议使用脱敏后的全文，后续请求不能继承前一请求的正文或模型。"""
    # 三协议均支持 messages 或 input 文本；原文哈希仍绑定改写前的输入。
    field = "input" if protocol == "openai_responses" else "messages"
    # 为 masked_content_and_request_identity_remain_fresh 准备 value 场景数据
    value = {field: [{"role": "user", "content": "秘密🙂"}]}
    # 为 masked_content_and_request_identity_remain_fresh 准备 detectors 场景数据
    detectors = [rule('content.contains("秘密")', rule_id=1), rule('content.contains("安全")', rule_id=2, action="log")]
    # 为 masked_content_and_request_identity_remain_fresh 准备 first 场景数据
    first = await evaluate(
        detectors, protocol=protocol, value=value, masking_rules=[masking_rule(1, "秘密", "mask", replacement="安全")]
    )
    # 为 masked_content_and_request_identity_remain_fresh 准备 second 场景数据
    second = await evaluate(detectors, enterprise_id=8, protocol=protocol, model="other", value=value)
    # 核对 first.matched_paths、second.matched_paths 满足 masked_content_and_request_identity_remain_fresh 的预期契约
    assert first.matched_paths == ["mask:1", "cel:2"] and second.matched_paths == ["cel:1"]
    # 核对 first.content_hash、hashlib.sha256(…).hexdigest、hashlib.sha256、js… 满足 masked_content_and_request_identity_remai…
    assert (
        first.content_hash
        == hashlib.sha256(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    )
    # 核对 evaluations 满足 masked_content_and_request_identity_remain_fresh 的预期契约
    assert evaluations[0][1]["content"] is evaluations[1][1]["content"]
    # 核对 evaluations 满足 masked_content_and_request_identity_remain_fresh 的预期契约
    assert evaluations[0][1]["content"] is not evaluations[2][1]["content"]
    # 核对 str、evaluations 满足 masked_content_and_request_identity_remain_fresh 的预期契约
    assert "秘密" not in str(evaluations[0][1]["content"])
    # 核对 evaluations 满足 masked_content_and_request_identity_remain_fresh 的预期契约
    assert evaluations[2][1]["model"] == "other"


@pytest.mark.parametrize("failure_mode", ["allow", "block"])
@pytest.mark.parametrize("expression", ["[", "missing_variable == 1", 'content.matches("[")'])
async def test_failures_and_short_circuit_match_fresh_content_values(
    failure_mode: str, expression: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """复用与逐规则复制的判断及全部非耗时证据一致。"""
    # 前置异常按原策略处理；最终 blocker 后的非法规则必须保持未执行。
    detectors = [
        rule(expression, rule_id=1),
        rule("true", rule_id=2, action="log"),
        rule("true", rule_id=3),
        rule("[", rule_id=4),
    ]
    # 为 failures_and_short_circuit_match_fresh_content_values 准备 active 场景数据
    active = policy(regex_enabled=False, cel_enabled=True, llm_failure_mode=failure_mode)
    # 为 failures_and_short_circuit_match_fresh_content_values 准备 reused 场景数据
    reused = await evaluate(detectors, policy=active)
    # 为 failures_and_short_circuit_match_fresh_content_values 准备 original 场景数据
    original = InterpretedRunner.evaluate

    def with_fresh_content(runner: InterpretedRunner, context: Context) -> celtypes.Value:
        """恢复旧实现的每条规则独立正文对象，仍使用真实引擎。"""
        # 只替换正文对象身份，其他上下文和错误传播保持原调用。
        return original(runner, {**context, "content": celtypes.StringType(str(context["content"]))})

    # 为 failures_and_short_circuit_match_fresh_content_values 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(InterpretedRunner, "evaluate", with_fresh_content)
    # 为 failures_and_short_circuit_match_fresh_content_values 准备 fresh 场景数据
    fresh = await evaluate(detectors, policy=active)
    # 核对 without_timings、asdict、reused、fresh 满足 failures_and_short_circuit_match_fresh_content_values 的预期契约
    assert without_timings(asdict(reused)) == without_timings(asdict(fresh))
    # 核对 reused.matched_paths 满足 failures_and_short_circuit_match_fresh_content_values 的预期契约
    assert "cel:4:error" not in reused.matched_paths


async def test_skipped_and_uncompiled_rules_do_not_construct_content(monkeypatch: pytest.MonkeyPatch) -> None:
    """空规则、停用、作用域不符、编译失败和超限不提前构造正文。"""
    # 精确监视合成正文的转换，不干扰 CEL 解析器对表达式字面量的构造。
    value = "唯一正文🙂"
    # 生成 serialized 的传输或持久化表示，保持边界上的数据形状明确
    serialized = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    # 为 skipped_and_uncompiled_rules_do_not_construct_content 准备 original 场景数据
    original = celtypes.StringType.__new__
    # 为 skipped_and_uncompiled_rules_do_not_construct_content 准备 constructions 场景数据
    constructions: list[str] = []

    def observed(cls: type[celtypes.StringType], source: Any, *args: Any, **kwargs: Any) -> celtypes.StringType:
        """只记录正文转换，保留字符串类型及原构造行为。"""
        # 字面量与 model/protocol 不是本测试的正文，不能混入计数。
        if source == serialized:
            # 通过 constructions.append 维护 observed 的阶段集合，使后续成员处理基于最新状态
            constructions.append(source)
        # 将 original、cls、source、args、kwargs 交还调用方，作为 observed 的处理结果
        return original(cls, source, *args, **kwargs)

    # 为 skipped_and_uncompiled_rules_do_not_construct_content 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(celtypes.StringType, "__new__", staticmethod(observed))
    # 保留 (disabled, output_only) 的实际执行结果，供 skipped_and_uncompiled_rules_do_not_construct_content 核对行为
    disabled, output_only = rule("true"), rule("true")
    # 保留 (disabled.enabled, output_only.scope) 的实际执行结果，供 skipped_and_uncompiled_rules_do_not_construct_content 核对行为
    disabled.enabled, output_only.scope = False, "output"
    # 逐轮处理 disabled、output_only、rule，使 test_skipped_and_uncompiled_rules_do_not_construct_content 按声明的范围推进
    for detectors in ([], [disabled, output_only], [rule("[")]):
        # 等待 evaluate 完成 test_skipped_and_uncompiled_rules_do_not_construct_content 此阶段的边界操作
        await evaluate(detectors, value=value)
    # 等待 evaluate 完成 test_skipped_and_uncompiled_rules_do_not_construct_content 此阶段的边界操作
    await evaluate(
        [rule("true")], value=value, policy=policy(regex_enabled=False, cel_enabled=True, max_content_chars=1)
    )
    # 核对 constructions 满足 skipped_and_uncompiled_rules_do_not_construct_content 的预期契约
    assert constructions == []
    # 编译错误被允许跳过后，只有成功进入求值的规则触发第一次转换。
    await evaluate([rule("["), rule("false", rule_id=4), rule("false", rule_id=5)], value=value)
    # 核对 constructions、serialized 满足 skipped_and_uncompiled_rules_do_not_construct_content 的预期契约
    assert constructions == [serialized]


@pytest.mark.parametrize("expression", ["false", "missing_variable == 1"])
async def test_content_is_released_before_provider_wait(expression: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """成功和允许继续的 CEL 异常均不让局部引用延续到云检测。"""
    # 弱引用不人为延长正文寿命；收集引擎内部环后检查是否还有请求局部引用。
    references: list[weakref.ReferenceType[celtypes.StringType]] = []
    # 在检测回调外断言，避免业务失败策略捕获 AssertionError 后掩盖测试失败。
    released: list[bool] = []
    # 为 content_is_released_before_provider_wait 准备 original 场景数据
    original = InterpretedRunner.evaluate

    def observed(runner: InterpretedRunner, context: Context) -> celtypes.Value:
        """记录正文弱引用，求值仍交给原引擎。"""
        # 参数类型由生产字典保证，断言同时防止误传普通 str 绕过 CEL 语义。
        content = context["content"]
        # 核对 isinstance、content、celtypes.StringType 满足 observed 的预期契约
        assert isinstance(content, celtypes.StringType)
        # 通过 references.append 维护 observed 的阶段集合，使后续成员处理基于最新状态
        references.append(weakref.ref(content))
        # 将 original、runner、context 交还调用方，作为 observed 的处理结果
        return original(runner, context)

    async def provider(*args: Any, **kwargs: Any) -> list[Any]:
        """代替网络调用，在其入口验证正文对象已无持有者。"""
        # 不断言真实 GC 时机，只确认后续等待前本次审核已释放强引用。
        gc.collect()
        # 通过 released.append 维护 provider 的阶段集合，使后续成员处理基于最新状态
        released.append(bool(references) and all(reference() is None for reference in references))
        # 将 此分支约定的值 交还调用方，作为 provider 的处理结果
        return []

    # 为 content_is_released_before_provider_wait 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(InterpretedRunner, "evaluate", observed)
    # 为 content_is_released_before_provider_wait 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(safety, "_provider_decisions", provider)
    # 保留 result 的实际执行结果，供 content_is_released_before_provider_wait 核对行为
    result = await evaluate([rule(expression), rule("false", rule_id=4)])
    # 核对 result.action、len、references 满足 content_is_released_before_provider_wait 的预期契约
    assert result.action == "allow" and len(references) == 2
    # 核对 released、result.error_code 满足 content_is_released_before_provider_wait 的预期契约
    assert released == [True] and result.error_code is None
