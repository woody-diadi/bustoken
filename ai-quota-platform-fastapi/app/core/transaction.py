"""
统一事务管理模块 - 声明式事务装饰器与上下文管理器.

提供 @transactional 装饰器，让 Service 方法声明式管理事务：
- 成功路径：自动 commit
- 异常路径：自动 rollback
- 嵌套调用：自动 join 外层事务（不重复 commit/rollback）

事务传播规则（REQUIRED）：
  - 如果当前 session 已被外层 @transactional 管理，则 join（仅执行，不提交/回滚）
  - 否则开启新事务（成功 commit，异常 rollback）

使用方式：
    # 模式1：静态方法（db 作为参数）
    class MyService:
        @staticmethod
        @transactional
        async def create(db: AsyncSession, data: dict) -> dict:
            ...

    # 模式2：实例方法（self.db）
    class MyService:
        def __init__(self, db: AsyncSession):
            self.db = db

        @transactional
        async def update(self, id: int) -> dict:
            ...

    # 模式3：自建 session 的场景
    async with async_session() as session:
        async with transactional_session(session):
            ...
"""

# 类型参数保留被装饰异步函数的参数与返回值契约。
from collections.abc import Awaitable, Callable

# 装配 ContextVar, Token 依赖，使 transaction 使用标准接口完成其职责
from contextvars import ContextVar, Token

# 装配 functools 依赖，使 transaction 使用标准接口完成其职责
import functools

# 装配 logging 依赖，使 transaction 使用标准接口完成其职责
import logging

# 装配 TracebackType 依赖，使 transaction 使用标准接口完成其职责
from types import TracebackType

# 装配 Any 依赖，使 transaction 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession


# 调用 getLogger 获取 logger，供后续业务分支继续处理。
logger = logging.getLogger(__name__)

# 追踪当前被 @transactional 管理的 session
# None 表示无活跃事务；非 None 表示外层 @transactional 正在管理该 session
_transactional_session: ContextVar[AsyncSession | None] = ContextVar("_transactional_session", default=None)


# 业务意图：Commit an explicitly owned boundary, rollback on failure, then refresh results.
async def commit_and_refresh(db: AsyncSession, *instances: Any) -> None:
    """Commit an explicitly owned boundary, rollback on failure, then refresh results.

    This helper does not open or join transactions. Existing transactional
    decorators and contexts retain their own ownership and propagation behavior.
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 显式终止当前流程并向上层传递可识别的错误。
        raise
    # 遍历 instances，逐项执行当前集合的处理逻辑。
    for instance in instances:
        # 根据 instance is not None 选择对应业务分支。
        if instance is not None:
            # 调用 refresh 完成当前阶段的外部交互或状态处理。
            await db.refresh(instance)


# 业务意图：从方法参数中提取 AsyncSession.
def _extract_session(args: tuple, kwargs: dict) -> AsyncSession | None:
    """从方法参数中提取 AsyncSession.

    支持三种参数模式：
    1. 静态方法：db/session/async_session/async_db 作为第一个位置参数
    2. 静态方法：db/session/async_session/async_db 作为关键字参数
    3. 实例方法：self.db / self.session / self.async_session / self.async_db 属性

    Args:
        args: 位置参数元组
        kwargs: 关键字参数字典

    Returns:
        AsyncSession 实例，未找到时返回 None
    """
    # 支持的参数名列表
    SESSION_NAMES = ("db", "session", "async_session", "async_db")

    # 检查位置参数
    if args:
        # 准备 first，作为当前流程的中间状态或输出数据。
        first = args[0]
        # 模式1：第一个参数就是 AsyncSession
        if isinstance(first, AsyncSession):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return first
        # 模式3：实例方法，检查 self.db / self.session 等属性
        for attr_name in SESSION_NAMES:
            # 调用 getattr 获取 attr_val，供后续业务分支继续处理。
            attr_val = getattr(first, attr_name, None)
            # 根据 isinstance(attr_val, AsyncSession) 选择对应业务分支。
            if isinstance(attr_val, AsyncSession):
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return attr_val

    # 模式2：关键字参数
    for name in SESSION_NAMES:
        # 调用 get 获取 val，供后续业务分支继续处理。
        val = kwargs.get(name)
        # 根据 isinstance(val, AsyncSession) 选择对应业务分支。
        if isinstance(val, AsyncSession):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return val

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return None


# 业务意图：事务上下文管理器 - 管理单个 session 的事务生命周期.
class transactional_session:
    """事务上下文管理器 - 管理单个 session 的事务生命周期.

    如果该 session 已被外层 @transactional 管理，则 join（仅 yield，不提交/回滚）。
    否则开启新事务：成功 commit，异常 rollback。

    适用于 Service 内部自建 session 的场景：
        async with async_session() as session:
            async with transactional_session(session):
                session.add(obj)
                await session.flush()
                # 退出时自动 commit

    也可用于需要手动控制事务边界的场景。
    """

    # 业务意图：保存会话并初始化事务嵌套状态。
    def __init__(self, session: AsyncSession) -> None:
        """保存会话并初始化事务嵌套状态。"""
        # 准备 self._session，作为当前流程的中间状态或输出数据。
        self._session = session
        # 准备 self._token，作为当前流程的中间状态或输出数据。
        self._token: Token[AsyncSession | None] | None = None
        # 准备 self._is_outer，作为当前流程的中间状态或输出数据。
        self._is_outer = False

    # 业务意图：加入已有事务，或建立当前会话的事务上下文。
    async def __aenter__(self) -> AsyncSession:
        """加入已有事务，或建立当前会话的事务上下文。"""
        # 调用 get 获取 outer，供后续业务分支继续处理。
        outer = _transactional_session.get()
        # 根据 outer is self._session 选择对应业务分支。
        if outer is self._session:
            # 外层已有事务，join
            self._is_outer = False
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self._session

        # 开启新事务
        self._is_outer = True
        # 调用 set 获取 self._token，供后续业务分支继续处理。
        self._token = _transactional_session.set(self._session)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._session

    # 业务意图：按退出状态提交或回滚事务，并清理上下文变量。
    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc_val: BaseException | None, exc_tb: TracebackType | None
    ) -> None:
        """按退出状态提交或回滚事务，并清理上下文变量。"""
        # 根据 not self._is_outer 选择对应业务分支。
        if not self._is_outer:
            # join 模式：不做任何事务操作
            return

        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 根据 exc_type is None 选择对应业务分支。
            if exc_type is None:
                # 成功路径：commit
                await self._session.commit()
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 异常路径：rollback
                await self._session.rollback()
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception as tx_exc:
            # commit/rollback 本身失败，记录日志
            logger.exception("[事务] %s 失败", "commit" if exc_type is None else "rollback")
            # 如果是 commit 失败且没有原始异常，抛出事务异常
            if exc_type is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise RuntimeError(f"事务提交失败: {tx_exc}") from tx_exc
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 根据 self._token is not None 选择对应业务分支。
            if self._token is not None:
                # 调用 reset 完成当前阶段的外部交互或状态处理。
                _transactional_session.reset(self._token)


# 业务意图：声明式事务装饰器 - 用于 Service 方法.
def transactional[**P, R](func: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
    """声明式事务装饰器 - 用于 Service 方法.

    自动管理事务：
    - 成功：commit
    - 异常：rollback
    - 嵌套调用同一 session：join（不提交/回滚）

    方法参数中必须包含 AsyncSession（支持 db/session 参数名或 self.db 属性）。
    如果找不到 session，则直接执行方法不做事务管理（用于纯计算方法）。

    使用示例：
        @staticmethod
        @transactional
        async def create_request(db: AsyncSession, ...):
            db.add(obj)
            await db.flush()
            # 退出时自动 commit
            return {"success": True, "data": obj.to_dict()}

    Args:
        func: 被装饰的 async 函数

    Returns:
        包装后的 async 函数
    """

    # 业务意图：为带异步会话参数的函数接入可嵌套事务管理。
    @functools.wraps(func)
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        """为带异步会话参数的函数接入可嵌套事务管理。"""
        # 调用 _extract_session 获取 session，供后续业务分支继续处理。
        session = _extract_session(args, kwargs)

        # 根据 session is None 选择对应业务分支。
        if session is None:
            # 无 session 参数，直接执行（纯计算或自建 session 的方法）
            return await func(*args, **kwargs)

        # 检查是否已有外层事务
        outer = _transactional_session.get()
        # 根据 outer is session 选择对应业务分支。
        if outer is session:
            # join 外层事务
            return await func(*args, **kwargs)

        # 开启新事务
        token = _transactional_session.set(session)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 func 获取 result，供后续业务分支继续处理。
            result = await func(*args, **kwargs)
            # 调用 commit 完成当前阶段的外部交互或状态处理。
            await session.commit()
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return result
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception:
            # 调用 rollback 完成当前阶段的外部交互或状态处理。
            await session.rollback()
            # 显式终止当前流程并向上层传递可识别的错误。
            raise
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 调用 reset 完成当前阶段的外部交互或状态处理。
            _transactional_session.reset(token)

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return wrapper
