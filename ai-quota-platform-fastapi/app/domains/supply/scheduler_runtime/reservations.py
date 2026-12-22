"""Attempt reservations fenced by latest-window safety policies."""

# 模块说明：实现 reservations 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Decimal 依赖，使 reservations 使用标准接口完成其职责
from decimal import Decimal

# 复用共享边界 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.contracts import (
    ClaimBackendUnavailableError,
    ClaimHandle,
    ConfirmWindowsCommand,
    ReleaseWindowsCommand,
    ReservationBundle,
    ReserveWindowsCommand,
    WindowBucket,
    WindowClaimAccelerator,
    WindowPolicy,
    WindowPolicyFenceError,
    WindowReservation,
    WindowReservationConflictError,
    WindowReservationNotFoundError,
    WindowReservationRepository,
    WindowType,
)


# 业务意图：按配置时间、版本和 ID 排序，保留每类窗口最后一条策略。
def _latest_policies(history: tuple[WindowPolicy, ...]) -> dict[WindowType, WindowPolicy]:
    """按配置时间、版本和 ID 排序，保留每类窗口最后一条策略。"""

    # 准备 latest，作为当前流程的中间状态或输出数据。
    latest: dict[WindowType, WindowPolicy] = {}
    # 排序后覆盖同类窗口，最终留下配置时间和版本都更晚的策略。
    for policy in sorted(history, key=lambda item: (item.configured_at, item.version, item.id)):
        # 准备 latest[policy.window_type]，作为当前流程的中间状态或输出数据。
        latest[policy.window_type] = policy
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return latest


# 业务意图：按窗口类型和值班记录 ID 稳定排序预留集合。
def _sorted(items: tuple[WindowReservation, ...]) -> tuple[WindowReservation, ...]:
    """按窗口类型和值班记录 ID 稳定排序预留集合。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return tuple(sorted(items, key=lambda item: (item.window_type.value, item.id)))


# 业务意图：协调窗口预留的创建、确认、释放及可选竞争提示。
class WindowReservationService:
    """协调窗口预留的创建、确认、释放及可选竞争提示。"""

    # 业务意图：保存权威仓储和可选的竞争提示后端。
    def __init__(
        self,
        repository: WindowReservationRepository,
        *,
        claim_accelerator: WindowClaimAccelerator | None = None,
    ) -> None:
        """保存权威仓储和可选的竞争提示后端。"""

        # 准备 self._repository，作为当前流程的中间状态或输出数据。
        self._repository = repository
        # 准备 self._claim_accelerator，作为当前流程的中间状态或输出数据。
        self._claim_accelerator = claim_accelerator

    # 业务意图：在策略行锁和调用方事务内幂等创建适用窗口预留。
    async def reserve(self, command: ReserveWindowsCommand) -> ReservationBundle:
        """在策略行锁和调用方事务内幂等创建适用窗口预留。"""

        # 调用 _acquire_claim 获取 (handle, degraded)，供后续业务分支继续处理。
        handle, degraded = await self._acquire_claim(command)
        # 无论后续成功、冲突、取消还是数据库异常，都尝试释放竞争提示。
        try:
            # 临界区边界：reservation_guard + lock_policy_history(FOR UPDATE) +
            # insert_reservation 全部在同一调用方事务内原子生效。
            # claim accelerator 只是“是否有人正在抢同一账户”的优化提示，
            # 数据库行锁与版本围栏才是权威；后端不可用则降级（degraded=True）。
            async with self._repository.reservation_guard():
                # 调用 lock_policy_history 获取 history，供后续业务分支继续处理。
                history = await self._repository.lock_policy_history(
                    scope_key=command.scope_key,
                    account_id=command.account_id,
                )
                # 调用 list_attempt_reservations 获取 existing，供后续业务分支继续处理。
                existing = await self._repository.list_attempt_reservations(
                    scope_key=command.scope_key,
                    request_id=command.request_id,
                    attempt_no=command.attempt_no,
                    for_update=True,
                )
                # 已有记录表示同一 request_id/attempt_no 的幂等重放，不再次写入容量。
                if existing:
                    # 幂等重放：同一 (request_id, attempt_no) 已预留过则直接复用，
                    # 仅校验预估金额一致，避免重复扣减容量。
                    expected = command.estimated_quota_eq
                    # 重放必须使用相同的窗口估算，否则返回冲突而不是复用旧责任。
                    if {item.window_type: item.estimated_quota_eq for item in existing} != dict(expected):
                        # 显式终止当前流程并向上层传递可识别的错误。
                        raise WindowReservationConflictError("idempotent reservation estimate changed")
                    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                    return ReservationBundle(_sorted(existing), True, degraded)
                # 调用 _latest_policies 获取 latest，供后续业务分支继续处理。
                latest = _latest_policies(history)
                # 准备 created，作为当前流程的中间状态或输出数据。
                created: list[WindowReservation] = []
                # 每个请求窗口独立判断策略、版本和预留模式，只为可预留窗口写入记录。
                for window_type, estimated in command.estimated_quota_eq.items():
                    # 调用 get 获取 policy，供后续业务分支继续处理。
                    policy = latest.get(window_type)
                    # 没有策略或策略被禁用时跳过该窗口，不伪造预留记录。
                    if policy is None or not policy.enabled:
                        # 根据当前条件调整循环控制流。
                        continue
                    # 调用 get 获取 expected_version，供后续业务分支继续处理。
                    expected_version = command.expected_policy_versions.get(window_type)
                    # 调用方若带了策略版本，必须与锁定到的最新版本一致。
                    if expected_version is not None and expected_version != policy.version:
                        # 显式终止当前流程并向上层传递可识别的错误。
                        raise WindowPolicyFenceError(f"{window_type.value} policy changed")
                    # 原生余额只由余额路径负责，不重复创建窗口预留。
                    if policy.reserve_mode == "native_balance_only":
                        # 根据当前条件调整循环控制流。
                        continue
                    # 调用 WindowBucket 获取 bucket，供后续业务分支继续处理。
                    bucket = WindowBucket(command.now, command.expires_at)
                    # 调用 append 完成当前阶段的外部交互或状态处理。
                    created.append(
                        await self._repository.insert_reservation(
                            policy=policy,
                            bucket=bucket,
                            command=command,
                            estimated_quota_eq=estimated,
                            expires_at=command.expires_at,
                        )
                    )
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return ReservationBundle(_sorted(tuple(created)), False, degraded)
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 竞争提示只是优化，释放失败不应覆盖主流程异常；数据库状态仍由事务负责。
            await self._release_claim(handle)

    # 业务意图：按版本围栏确认窗口用量，并把释放/过期后的迟到结算标记为 late_settled。
    async def confirm(self, command: ConfirmWindowsCommand) -> ReservationBundle:
        """按版本围栏确认窗口用量，并把释放/过期后的迟到结算标记为 late_settled。"""

        # 结算跳转：reserved -> settled（正常）或 released/expired -> late_settled
        # （晚到的结算）。每行带版本围栏 CAS——并发释放/过期先推进了版本，本
        # 请求会被 fence 拒绝；overrun = 确认值 - 预估值（下限 0）。
        async with self._repository.reservation_guard():
            # 调用 _locked 获取 reservations，供后续业务分支继续处理。
            reservations = await self._locked(command.scope_key, command.request_id, command.attempt_no)
            # 准备 by_window，作为当前流程的中间状态或输出数据。
            by_window = {item.window_type: item for item in reservations}
            # 结算窗口集合必须和已有预留完全一致，防止遗漏或新增未预留窗口。
            if set(by_window) != set(command.confirmed_quota_eq):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise WindowReservationConflictError("confirmation does not match reservation bundle")
            # 全部已结算时只接受相同金额的幂等重放，不再次推进版本或重复记账。
            if all(item.status in {"settled", "late_settled"} for item in reservations):
                # 根据 any((item.confirmed_quota_eq != command.confirmed_quota_eq[item.window_type] for… 选择对应业务分支。
                if any(
                    item.confirmed_quota_eq != command.confirmed_quota_eq[item.window_type] for item in reservations
                ):
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise WindowReservationConflictError("settlement replay changed amount")
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return ReservationBundle(_sorted(reservations), True)
            # 准备 updated，作为当前流程的中间状态或输出数据。
            updated: list[WindowReservation] = []
            # 逐个窗口校验读到的 fence 和状态，再提交对应的结算事实。
            for item in reservations:
                # 准备 expected，作为当前流程的中间状态或输出数据。
                expected = command.reservation_fences[item.window_type]
                # 版本变化表示释放/过期回收等竞争者已先推进该记录。
                if item.version != expected:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise WindowReservationConflictError("reservation fence is stale")
                # 准备 confirmed，作为当前流程的中间状态或输出数据。
                confirmed = command.confirmed_quota_eq[item.window_type]
                # 准备 late，作为当前流程的中间状态或输出数据。
                late = item.status in {"released", "expired"}
                # 只有 reserved 或释放后的两种状态允许补结算；其他终态拒绝覆盖。
                if item.status not in {"reserved", "released", "expired"}:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise WindowReservationConflictError("reservation cannot settle")
                # 调用 append 完成当前阶段的外部交互或状态处理。
                updated.append(
                    await self._repository.transition_reservation(
                        reservation=item,
                        expected_version=expected,
                        status="late_settled" if late else "settled",
                        confirmed_quota_eq=confirmed,
                        settlement_quality=command.settlement_quality,
                        overrun_quota_eq=max(Decimal("0"), confirmed - item.estimated_quota_eq),
                        at=command.now,
                    )
                )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return ReservationBundle(_sorted(tuple(updated)), False)

    # 业务意图：按版本围栏释放未结算预留，已过期记录转为 expired。
    async def release(self, command: ReleaseWindowsCommand) -> ReservationBundle:
        """按版本围栏释放未结算预留，已过期记录转为 expired。"""

        # 释放跳转：reserved -> released（未过期）或 reserved -> expired（已过期）；
        # 已释放/已过期的行幂等跳过（replayed=True）。settled 的行不可释放——
        # 确认过的用量必须留账，只能走对账修正。
        async with self._repository.reservation_guard():
            # 调用 _locked 获取 reservations，供后续业务分支继续处理。
            reservations = await self._locked(command.scope_key, command.request_id, command.attempt_no)
            # 准备 updated，作为当前流程的中间状态或输出数据。
            updated: list[WindowReservation] = []
            # 准备 replayed，作为当前流程的中间状态或输出数据。
            replayed = True
            # 逐项处理窗口；已释放/已过期项直接保留，其他项必须仍为 reserved。
            for item in reservations:
                # 已经完成释放的项是幂等重放，不再修改版本。
                if item.status in {"released", "expired"}:
                    # 调用 append 完成当前阶段的外部交互或状态处理。
                    updated.append(item)
                    # 根据当前条件调整循环控制流。
                    continue
                # settled/late_settled 等结算状态不能被释放，否则会抹掉已确认用量。
                if item.status != "reserved":
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise WindowReservationConflictError("settled reservation cannot release")
                # 准备 replayed，作为当前流程的中间状态或输出数据。
                replayed = False
                # 准备 expected，作为当前流程的中间状态或输出数据。
                expected = command.reservation_fences[item.window_type]
                # 当前时间达到预留期限时使用 expired，否则使用主动释放状态。
                updated.append(
                    await self._repository.transition_reservation(
                        reservation=item,
                        expected_version=expected,
                        status="expired" if item.expires_at <= command.now else "released",
                        confirmed_quota_eq=Decimal("0"),
                        settlement_quality=None,
                        overrun_quota_eq=Decimal("0"),
                        at=command.now,
                    )
                )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return ReservationBundle(_sorted(tuple(updated)), replayed)

    # 业务意图：以行锁读取一个尝试的预留；空结果转换为领域未找到错误。
    async def _locked(self, scope_key: str, request_id: str, attempt_no: int) -> tuple[WindowReservation, ...]:
        """以行锁读取一个尝试的预留；空结果转换为领域未找到错误。"""

        # 调用 list_attempt_reservations 获取 items，供后续业务分支继续处理。
        items = await self._repository.list_attempt_reservations(
            scope_key=scope_key,
            request_id=request_id,
            attempt_no=attempt_no,
            for_update=True,
        )
        # 后续确认/释放依赖已有版本；没有记录时不能构造新的状态转换。
        if not items:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise WindowReservationNotFoundError()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return items

    # 业务意图：取得可选竞争提示，并把后端不可用转换为降级标记。
    async def _acquire_claim(self, command: ReserveWindowsCommand) -> tuple[ClaimHandle | None, bool]:
        """取得可选竞争提示，并把后端不可用转换为降级标记。"""

        # 未配置提示后端时不阻止数据库预留，返回未降级状态表示没有发生后端错误。
        if self._claim_accelerator is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None, False
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 acquire 获取 handle，供后续业务分支继续处理。
            handle = await self._claim_accelerator.acquire(
                scope_key=command.scope_key,
                account_id=command.account_id,
                request_id=command.request_id,
                attempt_no=command.attempt_no,
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except ClaimBackendUnavailableError:
            # 提示后端不是权威数据源；不可用时继续数据库路径并记录 degraded。
            return None, True
        # handle 为空表示后端拒绝本次提示，仍由数据库路径决定实际结果。
        return handle, handle is None

    # 业务意图：尽力释放已取得的竞争提示，不覆盖主业务结果。
    async def _release_claim(self, handle: ClaimHandle | None) -> None:
        """尽力释放已取得的竞争提示，不覆盖主业务结果。"""

        # 没有配置后端或本次没有 claim 时没有可清理的外部状态。
        if self._claim_accelerator is None or handle is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 release 完成当前阶段的外部交互或状态处理。
            await self._claim_accelerator.release(handle)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except ClaimBackendUnavailableError:
            # 提示释放失败不影响数据库事务；这里不把它升级为预留失败。
            return


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["WindowReservationService"]
