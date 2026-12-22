"""Supplier weekly schedules and dated exceptions, evaluated at admission."""

# 延迟解析模型引用，让校验器返回完整日历类型而无需字符串类型名。
from __future__ import annotations

# Keep calendar arithmetic local; only resolved instants cross the persistence boundary.
from datetime import UTC, date, datetime, time, timedelta

# 装配 Decimal 依赖，使 payg_schedule 使用标准接口完成其职责
from decimal import Decimal

# 装配 pairwise 依赖，使 payg_schedule 使用标准接口完成其职责
from itertools import pairwise

# 装配 Annotated, Literal 依赖，使 payg_schedule 使用标准接口完成其职责
from typing import Annotated, Literal

# 装配 ZoneInfo, ZoneInfoNotFoundError 依赖，使 payg_schedule 使用标准接口完成其职责
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# 输入先通过结构和数值约束，再执行跨窗口的日历一致性检查。
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

# 发布时间统一成 UTC，豁免身份摘要用于识别是否修改了已经生效的配置。
from app.domains.accounting.contracts import canonical_digest, utc_datetime


# These are model usage dimensions; subscription request/credit units are intentionally absent.
Dimension = Literal[
    "input_tokens",
    "output_tokens",
    "cache_read_tokens",
    "cache_creation_tokens",
    "reasoning_tokens",
    "image",
    "audio_second",
]


def positive_factor(value: str) -> str:
    """Reject zero before DECIMAL persistence or request calculation."""
    # Fixed precision prevents a positive input silently rounding to zero in MySQL.
    if Decimal(value) <= 0:
        # 终止 positive_factor 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("multiplier must be positive")
    # 将 value 交还调用方，作为 positive_factor 的处理结果
    return value


# 倍率保持数据库可精确保存的十进制文本，时段端点只接受分钟精度的当地时间。
Factor = Annotated[str, Field(pattern=r"^(?:0|[1-9]\d{0,11})(?:\.\d{1,12})?$"), AfterValidator(positive_factor)]
# 保存 Clock 的阶段状态，供 payg_schedule 后续判断与输出复用
Clock = Annotated[str, Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")]


class ScheduleInput(BaseModel):
    """Unknown fields fail instead of accepting an obsolete scalar schedule."""

    # 旧标量峰谷字段等未知输入必须报错，不能被静默忽略后形成错误定价。
    model_config = ConfigDict(extra="forbid")


class TimeWindow(ScheduleInput):
    """A complete set of dimension factors for one half-open local interval."""

    # 全天通过显式标志表达；每个时段携带完整维度倍率，不与其他时段叠乘。
    label: str = Field(min_length=1, max_length=64)
    # 保存 start 的阶段状态，供 payg_schedule 后续判断与输出复用
    start: Clock = "00:00"
    # 保存 end 的阶段状态，供 payg_schedule 后续判断与输出复用
    end: Clock = "00:00"
    # 保存 all_day 的阶段状态，供 payg_schedule 后续判断与输出复用
    all_day: bool = False
    # 固定 multipliers 的字段类型边界，供构造与后续校验保持一致
    multipliers: dict[Dimension, Factor]

    # 定义函数 validate_window，接收 self
    @model_validator(mode="after")
    def validate_window(self) -> TimeWindow:
        # Equal endpoints represent a day only when the operator explicitly selected all-day.
        if (self.all_day and (self.start != "00:00" or self.end != "00:00")) or (
            not self.all_day and self.start == self.end
        ):
            # 终止 validate_window 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("invalid time window")
        # Decimal arithmetic must never admit zero, infinity or underflowed factors.
        if not self.multipliers or any(Decimal(value) <= 0 for value in self.multipliers.values()):
            # 终止 validate_window 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("multipliers must be positive")
        # 将 self 交还调用方，作为 validate_window 的处理结果
        return self


class WeeklyWindow(TimeWindow):
    """ISO weekdays refer to the day on which a possibly overnight window starts."""

    # ISO 星期 1 至 7 对应起始日，严格整数避免布尔值被误认为星期一。
    weekdays: list[Annotated[int, Field(strict=True, ge=1, le=7)]] = Field(min_length=1, max_length=7)

    # 定义函数 unique_weekdays，接收 self
    @model_validator(mode="after")
    def unique_weekdays(self) -> WeeklyWindow:
        # Duplicate days usually indicate an accidental copy in the editor or JSON.
        if len(set(self.weekdays)) != len(self.weekdays):
            # 终止 unique_weekdays 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("duplicate weekdays")
        # 将 self 交还调用方，作为 unique_weekdays 的处理结果
        return self


class DateWindow(TimeWindow):
    """Explicit local calendar date; no implicit public-holiday service is consulted."""

    # 日期按供应商时区解释，是否处于未来由服务端发布时钟另行判断。
    date: date


def local_instant(day: date, clock: str, zone: ZoneInfo) -> datetime:
    """Reject ambiguous/nonexistent dated boundaries instead of silently shifting them."""
    # Round-trip both folds; weekly schedules instead match wall time across both folds.
    wall = datetime.combine(day, time.fromisoformat(clock))
    # 按此处筛选与映射规则准备 candidates，限定后续处理的数据范围
    candidates = {
        aware.astimezone(UTC)
        for fold in (0, 1)
        if (aware := wall.replace(tzinfo=zone, fold=fold)).astimezone(UTC).astimezone(zone).replace(tzinfo=None) == wall
    }
    # 零个候选是夏令时跳空，两个候选是重复时间，均要求操作者明确调整端点。
    if len(candidates) != 1:
        # 终止 local_instant 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("dated boundary is ambiguous or nonexistent in its timezone")
    # 将 candidates.pop 交还调用方，作为 local_instant 的处理结果
    return candidates.pop()


def dated_interval(window: DateWindow, zone: ZoneInfo) -> tuple[datetime, datetime]:
    """A full day ends at next local midnight, including 23/25-hour DST days."""
    # End <= start is an explicit overnight interval; equal non-all-day endpoints were rejected.
    end_day = window.date + timedelta(days=int(window.all_day or window.end < window.start))
    # 将 local_instant、window.date、window.start、zone、end_day 交还调用方，作为 dated_interval 的处理结果
    return local_instant(window.date, window.start, zone), local_instant(end_day, window.end, zone)


def weekly_segments(window: WeeklyWindow) -> list[tuple[int, int]]:
    """Split a cyclic ISO week at its boundary to detect all overnight overlaps."""
    # Minute resolution matches the public editor and avoids inclusive endpoint ambiguities.
    start = time.fromisoformat(window.start)
    # 经 time.fromisoformat 取得 end，供 weekly_segments 后续步骤使用
    end = time.fromisoformat(window.end)
    # 保存 offset 的阶段状态，供 weekly_segments 后续判断与输出复用
    offset = start.hour * 60 + start.minute
    # 一天为 1,440 个墙钟分钟；跨夜按次日端点计算，不在此处转换真实 UTC 时长。
    length = 1440 if window.all_day else (end.hour * 60 + end.minute - offset) % 1440
    # 为 weekly_segments 固定 segments 的成员与顺序，后续处理以此集合为边界
    segments = []
    # 将每个起始星期映射到一周分钟轴，跨周日的窗口拆到下一周开头。
    for day in window.weekdays:
        # 保存 begin 的阶段状态，供 weekly_segments 后续判断与输出复用
        begin = (day - 1) * 1440 + offset
        # 保存 finish 的阶段状态，供 weekly_segments 后续判断与输出复用
        finish = begin + length
        # 通过 segments.append 维护 weekly_segments 的阶段集合，使后续成员处理基于最新状态
        segments.append((begin, min(finish, 10080)))
        # 一周 10,080 分钟；拆段后才能发现周日跨夜与周一凌晨之间的重叠。
        if finish > 10080:
            # 通过 segments.append 维护 weekly_segments 的阶段集合，使后续成员处理基于最新状态
            segments.append((0, finish - 10080))
    # 将 segments 交还调用方，作为 weekly_segments 的处理结果
    return segments


class ModelSchedule(ScheduleInput):
    """Optional model override, with a complete fallback for uncovered periods."""

    # 空模型 ID 表示同档位全部模型；默认倍率覆盖未命中任何窗口的时间。
    collection_id: Annotated[int, Field(strict=True, gt=0)] | None = None
    # 保存 service_tier 的阶段状态，供 payg_schedule 后续判断与输出复用
    service_tier: Literal["default", "batch", "priority", "flex", "ultrafast"] = "default"
    # 固定 default_multipliers 的字段类型边界，供构造与后续校验保持一致
    default_multipliers: dict[Dimension, Factor]
    # 限制单模型窗口数量，约束发布重叠检查及每次准入匹配的成本。
    weekly: list[WeeklyWindow] = Field(default_factory=list, max_length=128)
    # 经 Field 取得 exceptions，供 payg_schedule 后续步骤使用
    exceptions: list[DateWindow] = Field(default_factory=list, max_length=366)

    # 定义函数 validate_dimensions_and_week，接收 self
    @model_validator(mode="after")
    def validate_dimensions_and_week(self) -> ModelSchedule:
        # Every period replaces the full factor vector, never compounds it with another period.
        keys = set(self.default_multipliers)
        # 用 keys、any、value、Decimal、self.default_multipliers.values 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not keys or any(Decimal(value) <= 0 for value in self.default_multipliers.values()):
            # 终止 validate_dimensions_and_week 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("default multipliers must be positive")
        # 窗口不能遗漏维度，也不能新增默认集合外的维度，避免部分沿用产生歧义。
        if any(set(window.multipliers) != keys for window in [*self.weekly, *self.exceptions]):
            # 终止 validate_dimensions_and_week 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("every period must supply the same dimensions as its default")
        # 半开区间允许首尾相接；有真实交集则拒绝，不能依靠配置顺序决定峰谷。
        segments = [segment for window in self.weekly for segment in weekly_segments(window)]
        # 调用 segments.sort 完成 validate_dimensions_and_week 此阶段的边界操作
        segments.sort()
        # 用 any、left、right、pairwise、segments 守住此处前置约束，不满足合法路径时立即拒绝继续
        if any(left[1] > right[0] for left, right in pairwise(segments)):
            # 终止 validate_dimensions_and_week 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("weekly windows overlap")
        # 将 self 交还调用方，作为 validate_dimensions_and_week 的处理结果
        return self


class PaygSchedule(ScheduleInput):
    """One supplier version owns the timezone and all model dimension schedules."""

    # 时区由供应商统一持有；模型数量上限避免不受限的日历快照和匹配开销。
    timezone: str = Field(default="UTC", max_length=64)
    # 经 Field 取得 models，供 payg_schedule 后续步骤使用
    models: list[ModelSchedule] = Field(default_factory=list, max_length=500)

    # 定义函数 validate_dates，接收 self
    @model_validator(mode="after")
    def validate_dates(self) -> PaygSchedule:
        # Validate IANA identity and same-priority overlaps before a draft can be saved.
        try:
            # 经 ZoneInfo 取得 zone，供 validate_dates 后续步骤使用
            zone = ZoneInfo(self.timezone)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except (ZoneInfoNotFoundError, ValueError) as exc:
            # 终止 validate_dates 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("unknown IANA timezone") from exc
        # 同一模型/档位只允许一个日历，通配模型与指定模型通过优先级协调。
        keys = [(model.collection_id, model.service_tier) for model in self.models]
        # 用 len、keys、set 守住此处前置约束，不满足合法路径时立即拒绝继续
        if len(keys) != len(set(keys)):
            # 终止 validate_dates 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("duplicate model schedule")
        # 全天豁免与临时时段可以重叠；同一优先级的两个豁免有交集则拒绝。
        for model in self.models:
            # 按此处筛选与映射规则准备 intervals，限定后续处理的数据范围
            intervals = [(item.all_day, dated_interval(item, zone)) for item in model.exceptions]
            # Sorted adjacent intervals suffice to find any overlap within a
            # priority, including nested windows; equality stays non-overlapping.
            for priority in (False, True):
                # 经 sorted 取得 ordered，供 validate_dates 后续步骤使用
                ordered = sorted(interval for whole, interval in intervals if whole == priority)
                # 用 any、left、right、pairwise、ordered 守住此处前置约束，不满足合法路径时立即拒绝继续
                if any(left[1] > right[0] for left, right in pairwise(ordered)):
                    # 终止 validate_dates 此条失败路径，将异常交给调用方决定后续处理
                    raise ValueError("dated windows overlap at the same priority")
        # 将 self 交还调用方，作为 validate_dates 的处理结果
        return self

    def validate_publication(self, at: datetime, previous: PaygSchedule | None = None) -> None:
        """Only unchanged existing exceptions may have begun before this publication."""
        # Compare full identities so moving a date, timezone or factor cannot bypass the future guard.
        at = utc_datetime(at, "published_at")
        # 旧版本豁免以内容摘要为身份，只有原样保留的历史项可以早于本次发布时间。
        old = {}
        # 依据 previous 区分处理路径，保证 validate_publication 只执行适用分支
        if previous is not None:
            # 逐轮处理 previous.models，使 validate_publication 按声明的范围推进
            for model in previous.models:
                # 逐轮处理 model.exceptions，使 validate_publication 按声明的范围推进
                for window in model.exceptions:
                    # 为 validate_publication 固定 key 的成员与顺序，后续处理以此集合为边界
                    key = (
                        previous.timezone,
                        model.collection_id,
                        model.service_tier,
                        canonical_digest(window.model_dump(mode="json")),
                    )
                    # 经 dated_interval 取得 old[key]，供 validate_publication 后续步骤使用
                    old[key] = dated_interval(window, ZoneInfo(previous.timezone))
        # 收集新版本身份，同时逐项阻止新增或改写为已经开始的日期豁免。
        current = set()
        # 逐轮处理 self.models，使 validate_publication 按声明的范围推进
        for model in self.models:
            # 逐轮处理 model.exceptions，使 validate_publication 按声明的范围推进
            for window in model.exceptions:
                # 为 validate_publication 固定 key 的成员与顺序，后续处理以此集合为边界
                key = (
                    self.timezone,
                    model.collection_id,
                    model.service_tier,
                    canonical_digest(window.model_dump(mode="json")),
                )
                # 通过 current.add 维护 validate_publication 的阶段集合，使后续成员处理基于最新状态
                current.add(key)
                # 经 dated_interval 取得 (begin, _)，供 validate_publication 后续步骤使用
                begin, _ = dated_interval(window, ZoneInfo(self.timezone))
                # 等于发布时间也不算未来，防止回填当前瞬间的价格影响准入边界。
                if key not in old and begin <= at:
                    # 终止 validate_publication 此条失败路径，将异常交给调用方决定后续处理
                    raise ValueError("new exceptions must begin strictly after server publication time")
        # An ongoing exception cannot be silently cancelled by removing it from a new draft.
        if any(begin <= at < end and key not in current for key, (begin, end) in old.items()):
            # 终止 validate_publication 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("an active exception cannot be changed or removed")

    def resolve(self, model_id: int, tier: str, at: datetime) -> dict:
        """Dated time > dated day > weekly > default; specificity breaks priority ties."""
        # A supplier with no schedule has neutral factors; this is the explicit disabled state.
        at = utc_datetime(at, "admitted_at")
        # 经 ZoneInfo 取得 zone，供 resolve 后续步骤使用
        zone = ZoneInfo(self.timezone)
        # 经 at.astimezone 取得 local，供 resolve 后续步骤使用
        local = at.astimezone(zone)
        # 周历按当地墙钟分钟匹配，因此夏令时重复小时沿用同一周历倍率。
        minute = (local.isoweekday() - 1) * 1440 + local.hour * 60 + local.minute
        # 为 resolve 固定 matches 的成员与顺序，后续处理以此集合为边界
        matches = []
        # 只比较当前模型/档位及其通配日历，其他模型不参与本次价格选择。
        for model in self.models:
            # 依据 model.service_tier、tier、model.collection_id、model_id 区分处理路径，保证 resolve 只执行适用分支
            if model.service_tier != tier or model.collection_id not in (None, model_id):
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 同优先级时指定模型胜过通配模型，默认项以最低优先级兜底。
            specific = int(model.collection_id is not None)
            # 通过 matches.append 维护 resolve 的阶段集合，使后续成员处理基于最新状态
            matches.append((0, specific, "default", model.default_multipliers))
            # 周历高于默认倍率，区间结束瞬间交回后续窗口或默认配置。
            for window in model.weekly:
                # 依据 any、begin、minute、end、weekly_segments 区分处理路径，保证 resolve 只执行适用分支
                if any(begin <= minute < end for begin, end in weekly_segments(window)):
                    # 通过 matches.append 维护 resolve 的阶段集合，使后续成员处理基于最新状态
                    matches.append((1, specific, window.label, window.multipliers))
            # 日期豁免按真实 UTC 端点匹配；临时时段高于全天豁免。
            for exception in model.exceptions:
                # 经 dated_interval 取得 (begin, end)，供 resolve 后续步骤使用
                begin, end = dated_interval(exception, zone)
                # 依据 begin、at、end 区分处理路径，保证 resolve 只执行适用分支
                if begin <= at < end:
                    # 通过 matches.append 维护 resolve 的阶段集合，使后续成员处理基于最新状态
                    matches.append((2 if exception.all_day else 3, specific, exception.label, exception.multipliers))
        # 空倍率集合明确表示未启用峰谷，由计费公式对各维度取中性倍率 1。
        if not matches:
            # 将 self.timezone 交还调用方，作为 resolve 的处理结果
            return {"timezone": self.timezone, "label": "disabled", "multipliers": {}}
        # Overlap validation guarantees a single winner at each priority and specificity.
        _, _, label, factors = max(matches, key=lambda item: item[:2])
        # 将 self.timezone、label、dict、factors 交还调用方，作为 resolve 的处理结果
        return {"timezone": self.timezone, "label": label, "multipliers": dict(factors)}
