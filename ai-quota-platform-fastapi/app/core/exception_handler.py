"""
异常处理注册模块 - 注册 BusinessError 全局异常处理器.

提供 register_business_error_handler 函数，在 FastAPI 应用实例上注册
BusinessError 异常处理器，将业务校验异常自动转换为统一格式的错误响应。
"""

# 模块说明：实现 exception_handler 的职责、边界和可观察行为。

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 复用共享边界 app.core.exceptions，避免在本模块复制其规则
from app.core.exceptions import BusinessError, business_error_handler


# 业务意图：在 FastAPI 应用实例上注册 BusinessError 异常处理器.
def register_business_error_handler(app: FastAPI) -> None:
    """在 FastAPI 应用实例上注册 BusinessError 异常处理器.

    Args:
        app: FastAPI 应用实例
    """
    # 调用 add_exception_handler 完成当前阶段的外部交互或状态处理。
    app.add_exception_handler(BusinessError, business_error_handler)
