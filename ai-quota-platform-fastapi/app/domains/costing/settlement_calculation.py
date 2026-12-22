"""Exact control-total allocation for confirmed provider bills."""

# 模块说明：实现 settlement_calculation 的职责、边界和可观察行为。

# 装配 Sequence 依赖，使 settlement_calculation 使用标准接口完成其职责
from collections.abc import Sequence

# 装配 ROUND_FLOOR, Decimal, localcontext 依赖，使 settlement_calculation 使用标准接口完成其职责
from decimal import ROUND_FLOOR, Decimal, localcontext

# 复用共享边界 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import CostingError, decimal_value, round_money


# 业务意图：按最大余数法分配控制总额；稳定顺序破同分，避免末行承接负尾差。
def allocate_control_total(total: Decimal, weights: Sequence[Decimal], *, scale: int) -> tuple[Decimal, ...]:
    """按最大余数法分配控制总额；稳定顺序破同分，避免末行承接负尾差。"""
    # 先把控制总额量化到账本精度，后续分摊必须逐单位守住这一总额。
    target = round_money(total, scale)
    # 拒绝空、NaN 或无穷权重，避免金额分配产生不可审计的结果。
    if not weights or any(not value.is_finite() for value in weights):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("reconciliation_allocation_invalid")
    # 总权重用于计算每行应得份额，负权重会破坏金额守恒因此单独拒绝。
    weight_total = sum(weights, Decimal(0))
    # 根据 weight_total < 0 选择对应业务分支。
    if weight_total < 0:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("reconciliation_allocation_invalid")
    # 全部权重为零时按等权处理；混有非零权重则说明输入自相矛盾。
    if weight_total == 0:
        # 只有所有权重都为零才允许退化为等权分配。
        if any(weights):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_allocation_invalid")
        # 调用 tuple 获取 weights，供后续业务分支继续处理。
        weights = tuple(Decimal(1) for _ in weights)
        # 重算等权总数，保证后续比例计算仍然与行数一致。
        weight_total = Decimal(len(weights))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with localcontext() as context:
        # 提高中间计算精度，避免小数舍入在最大余数排序前丢失信息。
        context.prec = 64
        # quantum 表示账本最小货币单位，所有最终结果都必须落在该网格上。
        quantum = Decimal(1).scaleb(-scale)
        # 把控制总额换算为最小单位，后续只分配整数单位以保证可复核。
        units = target / quantum
        # 先保留每行精确份额，再通过地板值和余数完成确定性分摊。
        raw = tuple(units * weight / weight_total for weight in weights)
        # 地板值保证不会超分，剩余单位稍后按最大余数补回。
        floor = [value.to_integral_value(rounding=ROUND_FLOOR) for value in raw]
        # 计算尚未分配的最小单位数，确保补回后恰好等于控制总额。
        remainder = int(units - sum(floor))
        # 按余数从大到小补单位，同余数按原始顺序破平局以保持结果稳定。
        for index in sorted(range(len(raw)), key=lambda item: (-(raw[item] - floor[item]), item))[:remainder]:
            # 准备 floor[index]，作为当前流程的中间状态或输出数据。
            floor[index] += 1
        # 换回金额精度，形成可直接写入结算明细的分摊结果。
        allocated = tuple(value * quantum for value in floor)
    # 最终控制总额必须严格守恒；任何偏差都应阻断结算而非静默修正。
    if sum(allocated) != target:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("reconciliation_allocation_invalid")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return allocated


# 业务意图：将本位币分摊金额换回原币，保留账本支持的十二位小数。
def settlement_from_base(amount: Decimal, rate: Decimal) -> Decimal:
    """将本位币分摊金额换回原币，保留账本支持的十二位小数。"""
    # 货币换算使用独立高精度上下文，避免全局 Decimal 设置影响其他请求。
    with localcontext() as context:
        # 保留足够中间精度，再按账本约定的十二位小数落盘。
        context.prec = 64
        # 通过正数汇率校验换回原币，拒绝零汇率或非法数值污染结算。
        return round_money(amount / decimal_value(rate, "fx_rate", positive=True), 12)


# 业务意图：按已分摊本位币占比推进原币游标，原币控制总额直接来自合同快照。
def settlement_progress(allocated_base: Decimal, base_total: Decimal, native_total: Decimal) -> Decimal:
    """按已分摊本位币占比推进原币游标，原币控制总额直接来自合同快照。"""
    # 根据 base_total == 0 选择对应业务分支。
    if base_total == 0:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return Decimal(0)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with localcontext() as context:
        # 使用高精度计算比例，再在账本支持的十二位小数处统一舍入。
        context.prec = 64
        # 按本位币已分摊比例推进原币游标，避免逐行换算造成累计误差。
        return round_money(native_total * allocated_base / base_total, 12)
