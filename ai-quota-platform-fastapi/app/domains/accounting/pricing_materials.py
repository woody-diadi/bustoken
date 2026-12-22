"""Admission-local read reuse; never a cross-request or persistent pricing cache."""

# 装配 Awaitable, Callable, Hashable 依赖，使 pricing_materials 使用标准接口完成其职责
from collections.abc import Awaitable, Callable, Hashable

# 装配 datetime 依赖，使 pricing_materials 使用标准接口完成其职责
from datetime import datetime

# 装配 Any 依赖，使 pricing_materials 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession


class RequestPricingMaterials:
    """Reuse current reads only inside one admission transaction and tenant/time scope.

    Callers must hold the publication gate. The persistent per-candidate envelopes
    remain complete: retries and recovery never depend on this transient object.
    """

    # 定义函数 __init__，接收 self, session, enterprise_id, at
    def __init__(self, session: AsyncSession, enterprise_id: int, at: datetime):
        # 保存 self.session 的阶段状态，供 __init__ 后续判断与输出复用
        self.session = session
        # 保存 self.enterprise_id 的阶段状态，供 __init__ 后续判断与输出复用
        self.enterprise_id = enterprise_id
        # 保存 self.at 的阶段状态，供 __init__ 后续判断与输出复用
        self.at = at
        # 经 session.sync_session.get_transaction 取得 transaction，供 __init__ 后续步骤使用
        transaction = session.sync_session.get_transaction()
        # 用 transaction 守住此处前置约束，不满足合法路径时立即拒绝继续
        if transaction is None:
            # 终止 __init__ 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("pricing materials require an admission transaction")
        # 保存 self._transaction 的阶段状态，供 __init__ 后续判断与输出复用
        self._transaction = transaction
        # 为 __init__ 固定 self._values 的成员与顺序，后续处理以此集合为边界
        self._values: dict[Hashable, Any] = {}

    # 定义函数 check，接收 self, session, enterprise_id, at
    def check(self, session: AsyncSession, enterprise_id: int, at: datetime) -> None:
        # 用 session、self.session、enterprise_id、self.enterprise_id、at 守住此处前置约束，不满足合法路径时立即拒绝继续
        if (session is not self.session or enterprise_id != self.enterprise_id or at != self.at
                or session.sync_session.get_transaction() is not self._transaction
                or not self._transaction.is_active):
            # 终止 check 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("pricing materials cannot cross admission boundaries")

    # 定义异步函数 read，接收 self, key, loader
    async def read(self, key: Hashable, loader: Callable[[], Awaitable[Any]]) -> Any:
        # 调用 self.check 完成 read 此阶段的边界操作
        self.check(self.session, self.enterprise_id, self.at)
        # 依据 key、self._values 区分处理路径，保证 read 只执行适用分支
        if key not in self._values:
            # 异步调用完成后保留 self._values[key]，供 read 后续步骤使用
            self._values[key] = await loader()
        # 将 self._values、key 交还调用方，作为 read 的处理结果
        return self._values[key]
