"""Supply / shared API errors follow the request language."""

# 模块说明：实现 test_supply_error_i18n 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 json 依赖，使 test_supply_error_i18n 使用标准接口完成其职责
import json

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Request

# 装配 pytest 依赖，使 test_supply_error_i18n 使用标准接口完成其职责
import pytest

# 装配 Headers 依赖，使 test_supply_error_i18n 使用标准接口完成其职责
from starlette.datastructures import Headers

# 复用真实实现 app.core.response，避免在本模块复制其规则
from app.core.response import _current_language, error

# 复用真实实现 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import error_response

# 复用真实实现 app.domains.supply.api_support，避免在本模块复制其规则
from app.domains.supply.api_support import _error

# 复用真实实现 app.i18n，避免在本模块复制其规则
from app.i18n import get_message, resolve_error_message


# 业务意图：验证 方法 test_resolve_error_message_uses_locale_language 覆盖的业务场景、约束条件和异常边界。
def test_resolve_error_message_uses_locale_language() -> None:
    """验证 方法 test_resolve_error_message_uses_locale_language 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert resolve_error_message("provider_not_found", lang="zh-CN") == get_message("PROVIDER_NOT_FOUND", lang="zh-CN")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert resolve_error_message("provider_not_found", lang="en") == get_message("PROVIDER_NOT_FOUND", lang="en")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert resolve_error_message("provider_not_found", lang="zh-CN") != resolve_error_message(
        "provider_not_found", lang="en"
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert resolve_error_message("not a code") == "not a code"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert resolve_error_message("missing_supply_code_xyz", fallback="keep fallback") == "keep fallback"


# 业务意图：验证 方法 test_error_translates_lowercase_supply_codes 覆盖的业务场景、约束条件和异常边界。
def test_error_translates_lowercase_supply_codes() -> None:
    """验证 方法 test_error_translates_lowercase_supply_codes 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 loads 获取 zh，供后续业务分支继续处理。
    zh = json.loads(error("provider_not_found", 404, lang="zh-CN").body)
    # 调用 loads 获取 en，供后续业务分支继续处理。
    en = json.loads(error("provider_not_found", 404, lang="en").body)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert zh["message"] == get_message("PROVIDER_NOT_FOUND", lang="zh-CN")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert en["message"] == get_message("PROVIDER_NOT_FOUND", lang="en")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert zh["data"]["error_code"] == "provider_not_found"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert en["data"]["error_code"] == "provider_not_found"


# 业务意图：为测试场景构造 方法 _request 所需的输入、状态或替身。
def _request() -> Request:
    """为测试场景构造 方法 _request 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return Request(
        {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/api/v1/providers",
            "raw_path": b"/api/v1/providers",
            "query_string": b"",
            "headers": Headers({"host": "test"}).raw,
            "client": ("127.0.0.1", 123),
            "server": ("test", 80),
        }
    )


# 业务意图：验证 方法 test_supply_error_helper_follows_request_language 覆盖的业务场景、约束条件和异常边界。
def test_supply_error_helper_follows_request_language() -> None:
    """验证 方法 test_supply_error_helper_follows_request_language 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _request 获取 request，供后续业务分支继续处理。
    request = _request()
    # 调用 set 获取 token，供后续业务分支继续处理。
    token = _current_language.set("zh-CN")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 loads 获取 zh，供后续业务分支继续处理。
        zh = json.loads(_error(request, "quota_source_not_found", "quota source was not found", 404).body)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 reset 完成当前阶段的外部交互或状态处理。
        _current_language.reset(token)
    # 调用 set 获取 token，供后续业务分支继续处理。
    token = _current_language.set("en")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 loads 获取 en，供后续业务分支继续处理。
        en = json.loads(_error(request, "quota_source_not_found", "quota source was not found", 404).body)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 reset 完成当前阶段的外部交互或状态处理。
        _current_language.reset(token)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert zh["message"] == get_message("QUOTA_SOURCE_NOT_FOUND", lang="zh-CN")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert en["message"] == get_message("QUOTA_SOURCE_NOT_FOUND", lang="en")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert zh["data"]["error_code"] == "quota_source_not_found"


# 业务意图：公共额度查询的冷却和正在查询状态返回翻译文案。
@pytest.mark.parametrize("lang", ["zh-CN", "en"])
@pytest.mark.parametrize("code", ["quota_source_poll_throttled", "quota_source_poll_in_progress"])
def test_quota_source_poll_errors_use_translated_messages(lang: str, code: str) -> None:
    """公共额度查询的定时冷却和正在查询通过响应辅助函数返回翻译文案。"""
    # 调用 set 获取 token，供后续业务分支继续处理。
    token = _current_language.set(lang)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 loads 获取 payload，供后续业务分支继续处理。
        payload = json.loads(_error(_request(), code, code.replace("_", " "), 409).body)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 reset 完成当前阶段的外部交互或状态处理。
        _current_language.reset(token)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["message"] == get_message(code.upper(), lang=lang)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["message"] not in {code, code.upper(), code.replace("_", " ")}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["data"]["error_code"] == code


# 业务意图：验证 方法 test_shared_error_response_follows_request_language 覆盖的业务场景、约束条件和异常边界。
def test_shared_error_response_follows_request_language() -> None:
    """验证 方法 test_shared_error_response_follows_request_language 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _request 获取 request，供后续业务分支继续处理。
    request = _request()
    # 调用 set 获取 token，供后续业务分支继续处理。
    token = _current_language.set("zh-CN")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 loads 获取 zh，供后续业务分支继续处理。
        zh = json.loads(error_response(request, "oauth_token_exchange_failed", "OAuth token exchange failed", 400).body)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 reset 完成当前阶段的外部交互或状态处理。
        _current_language.reset(token)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert zh["message"] == get_message("OAUTH_TOKEN_EXCHANGE_FAILED", lang="zh-CN")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert zh["data"]["error_code"] == "oauth_token_exchange_failed"
