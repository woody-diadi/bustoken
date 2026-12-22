"""
============================================
通用 Pydantic 模型定义模块
============================================

本模块定义项目中通用的 API 响应和分页数据结构，包括：
    - ApiResponse: 统一的 API 响应包装模型
    - PaginatedResponse: 分页查询的响应模型
    - PaginationParams: 分页查询的请求参数模型

所有 API 接口的返回值统一使用 ApiResponse 包装，确保前端可以
基于统一的 code/message/data 结构进行数据处理。

使用方式：
    from app.core.schemas import ApiResponse, PaginatedResponse, PaginationParams
    return ApiResponse(data=result)
    return PaginatedResponse(data=items, total=100, page=1, per_page=20)
"""

# 模块说明：实现 schemas 的职责、边界和可观察行为。

# 装配 TypeVar 依赖，使 schemas 使用标准接口完成其职责
from typing import TypeVar

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel, Field


# 调用 TypeVar 获取 T，供后续业务分支继续处理。
T = TypeVar("T")


# 业务意图：通用 API 响应模型。
class ApiResponse[T](BaseModel):
    """
    通用 API 响应模型。

    统一所有 API 接口的响应格式，包含状态码、消息和业务数据三个字段。
    使用泛型（Generic[T]）确保 data 字段的类型可以根据实际业务场景自动推断。

    字段说明：
        - code: 业务状态码，默认为 200（成功），非 200 表示业务异常
        - message: 响应消息，默认为 '操作成功'，失败时描述错误原因
        - data: 响应数据体，类型为泛型 T，可为 None，存放实际业务数据

    响应示例：
        {"code": 200, "message": "操作成功", "data": {"id": 1, "name": "张三"}}
        {"code": 400, "message": "参数错误", "data": null}

    校验规则：
        - code 默认 200，通常 2xx 表示成功，4xx/5xx 表示错误
        - message 默认提示成功信息，错误时由异常处理器自动填充
    """

    # 准备 code，作为当前流程的中间状态或输出数据。
    code: int = 200
    # 调用 Field 获取 message，供后续业务分支继续处理。
    message: str = Field("操作成功", max_length=500)
    # 准备 data，作为当前流程的中间状态或输出数据。
    data: T | None = None


# 业务意图：分页查询响应模型。
class PaginatedResponse[T](BaseModel):
    """
    分页查询响应模型。

    用于列表查询接口的分页结果返回，包含分页元数据和当前页数据列表。
    使用泛型确保 data 列表中的元素类型可推断。

    字段说明：
        - code: 业务状态码，默认 200
        - message: 响应消息，默认 '操作成功'
        - data: 当前页的数据项列表，类型为 list[T]
        - total: 符合查询条件的总记录数
        - page: 当前页码（从 1 开始）
        - per_page: 每页记录数

    响应示例：
        {
            "code": 200,
            "message": "操作成功",
            "data": [{"id": 1}, {"id": 2}],
            "total": 50,
            "page": 1,
            "per_page": 20
        }
    """

    # 准备 code，作为当前流程的中间状态或输出数据。
    code: int = 200
    # 调用 Field 获取 message，供后续业务分支继续处理。
    message: str = Field("操作成功", max_length=500)
    # 准备 data，作为当前流程的中间状态或输出数据。
    data: list[T]
    # 准备 total，作为当前流程的中间状态或输出数据。
    total: int
    # 准备 page，作为当前流程的中间状态或输出数据。
    page: int
    # 准备 per_page，作为当前流程的中间状态或输出数据。
    per_page: int


# 业务意图：分页查询参数模型。
class PaginationParams(BaseModel):
    """
    分页查询参数模型。

    用于接收前端列表查询请求中的分页参数，支持自定义页码和每页数量。

    字段说明：
        - page: 请求的页码，默认 1，从 1 开始计数
        - per_page: 每页显示的记录数，默认 20

    校验规则：
        - page 应 >= 1（默认 1）
        - per_page 通常在 1~100 之间（默认 20）
        - 具体的上下限限制由业务层或查询参数校验中间件处理
    """

    # 准备 page，作为当前流程的中间状态或输出数据。
    page: int = 1
    # 准备 per_page，作为当前流程的中间状态或输出数据。
    per_page: int = 20
