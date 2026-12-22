"""Bounded benchmark-only timing collectors; no application imports or raw sample retention."""

# 装配 bisect_left 依赖，使 benchmark_gateway_metrics 使用标准接口完成其职责
from bisect import bisect_left

# 装配 math 依赖，使 benchmark_gateway_metrics 使用标准接口完成其职责
import math


# Zero is exact; positive quantiles are upper bucket bounds, with <=10% relative bucket width.
BOUNDS_MS = (0.0, *(0.001 * 1.1**index for index in range(232)))


# 定义函数 summarize_buckets，接收 buckets, bounds
def summarize_buckets(buckets, bounds):
    # 经 sum 取得 count，供 summarize_buckets 后续步骤使用
    count = sum(buckets)
    # 为 summarize_buckets 固定 result 的成员与顺序，后续处理以此集合为边界
    result = {"count": count, "overflow_count": buckets[-1]}
    # 逐轮处理 此处限定的输入，使 summarize_buckets 按声明的范围推进
    for label, fraction in (("p50", 0.5), ("p95", 0.95), ("p99", 0.99)):
        # 为 summarize_buckets 固定 (rank, seen) 的成员与顺序，后续处理以此集合为边界
        rank, seen = math.ceil(count * fraction), 0
        # 保存 result[label] 的阶段状态，供 summarize_buckets 后续判断与输出复用
        result[label] = None
        # 依据 count 区分处理路径，保证 summarize_buckets 只执行适用分支
        if not count:
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 逐轮处理 enumerate、buckets，使 summarize_buckets 按声明的范围推进
        for index, value in enumerate(buckets):
            # 推进 seen 的累计状态，让后续判定包含本轮处理结果
            seen += value
            # 依据 seen、rank 区分处理路径，保证 summarize_buckets 只执行适用分支
            if seen >= rank:
                # 保存 result[label] 的阶段状态，供 summarize_buckets 后续判断与输出复用
                result[label] = bounds[index] if index < len(bounds) else None
                # 结束当前循环，继续执行循环后的步骤
                break
    # 将 result 交还调用方，作为 summarize_buckets 的处理结果
    return result


class Histogram:
    """234 integer counters irrespective of request duration or frame count."""

    # 定义函数 __init__，接收 self
    def __init__(self):
        # 保存 self.buckets 的阶段状态，供 __init__ 后续判断与输出复用
        self.buckets = [0] * (len(BOUNDS_MS) + 1)

    # 定义函数 add，接收 self, milliseconds, count
    def add(self, milliseconds, count=1):
        # 用 milliseconds、int、count、math.isfinite、type 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not math.isfinite(milliseconds) or milliseconds < 0 or type(count) is not int or count < 0:
            # 终止 add 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("invalid timing observation")
        # 推进 self.buckets[bisect_left(BOUNDS_MS, milliseconds)] 的累计状态，让后续判定包含本轮处理结果
        self.buckets[bisect_left(BOUNDS_MS, milliseconds)] += count

    # 定义函数 merge，接收 self, other
    def merge(self, other):
        # 逐轮处理 enumerate、other.buckets，使 merge 按声明的范围推进
        for index, count in enumerate(other.buckets):
            # 推进 self.buckets[index] 的累计状态，让后续判定包含本轮处理结果
            self.buckets[index] += count

    # 定义函数 summary，接收 self
    def summary(self):
        # 将 summarize_buckets、self.buckets、BOUNDS_MS 交还调用方，作为 summary 的处理结果
        return summarize_buckets(self.buckets, BOUNDS_MS)

    # 定义函数 delta，接收 self, before
    def delta(self, before):
        # 将 summarize_buckets、BOUNDS_MS、a、b、zip 交还调用方，作为 delta 的处理结果
        return summarize_buckets([a - b for a, b in zip(self.buckets, before, strict=True)], BOUNDS_MS)


def histogram_delta(after, before):
    """Convert the application's existing finite, noncumulative second buckets to ms."""
    # 保存 bounds 的阶段状态，供 histogram_delta 后续判断与输出复用
    bounds = after["bucket_upper_seconds"]
    # 为 histogram_delta 固定 result 的成员与顺序，后续处理以此集合为边界
    result = {}
    # 逐轮处理 after[索引].items、after，使 histogram_delta 按声明的范围推进
    for name, value in after["histograms"].items():
        # 经 before[索引].get 取得 previous，供 histogram_delta 后续步骤使用
        previous = before["histograms"].get(name, {})
        # 经 previous.get 取得 prior，供 histogram_delta 后续步骤使用
        prior = previous.get("buckets", [0] * len(value["buckets"]))
        # 经 summarize_buckets 取得 result[name]，供 histogram_delta 后续步骤使用
        result[name] = summarize_buckets(
            [a - b for a, b in zip(value["buckets"], prior, strict=True)],
            [bound * 1000 for bound in bounds if bound is not None],
        )
    # 将 result 交还调用方，作为 histogram_delta 的处理结果
    return result


class ClientTiming:
    """Timestamps complete content frames at decoded-read receipt, not upstream production."""

    # 定义函数 __init__，接收 self
    def __init__(self):
        # 经 Histogram 取得 self.read_gaps，供 __init__ 后续步骤使用
        self.read_gaps = Histogram()
        # 经 Histogram 取得 self.content_gaps，供 __init__ 后续步骤使用
        self.content_gaps = Histogram()
        # 保存 self.previous_read 的阶段状态，供 __init__ 后续判断与输出复用
        self.previous_read = None
        # 保存 self.previous_content 的阶段状态，供 __init__ 后续判断与输出复用
        self.previous_content = None
        # 保存 self.coalesced_content_gaps 的阶段状态，供 __init__ 后续判断与输出复用
        self.coalesced_content_gaps = 0

    # 定义函数 read，接收 self, now, content_frames
    def read(self, now, content_frames=0):
        # 依据 self.previous_read 区分处理路径，保证 read 只执行适用分支
        if self.previous_read is not None:
            # 通过 self.read_gaps.add 维护 read 的阶段集合，使后续成员处理基于最新状态
            self.read_gaps.add(max(0, now - self.previous_read) * 1000)
        # 保存 self.previous_read 的阶段状态，供 read 后续判断与输出复用
        self.previous_read = now
        # 依据 content_frames 区分处理路径，保证 read 只执行适用分支
        if content_frames:
            # 依据 self.previous_content 区分处理路径，保证 read 只执行适用分支
            if self.previous_content is not None:
                # 通过 self.content_gaps.add 维护 read 的阶段集合，使后续成员处理基于最新状态
                self.content_gaps.add(max(0, now - self.previous_content) * 1000)
            # 通过 self.content_gaps.add 维护 read 的阶段集合，使后续成员处理基于最新状态
            self.content_gaps.add(0, content_frames - 1)
            # 推进 self.coalesced_content_gaps 的累计状态，让后续判定包含本轮处理结果
            self.coalesced_content_gaps += content_frames - 1
            # 保存 self.previous_content 的阶段状态，供 read 后续判断与输出复用
            self.previous_content = now

    # 定义函数 finish，接收 self, eof
    def finish(self, eof):
        # 将 self.coalesced_content_gaps、self.read_gaps.summary、se… 交还调用方，作为 finish 的处理结果
        return {
            "client_read_gap_ms": self.read_gaps.summary(),
            "content_frame_gap_ms": self.content_gaps.summary(),
            "coalesced_content_gap_count": self.coalesced_content_gaps,
            "last_content_to_http_eof_ms": None
            if self.previous_content is None else max(0, eof - self.previous_content) * 1000,
        }


class CompletionTiming:
    """Bounded lifecycle-entry to post-commit-return upper bounds keyed by synthetic request IDs."""

    # 定义函数 __init__，接收 self, limit
    def __init__(self, limit):
        # 用 int、type、limit 守住此处前置约束，不满足合法路径时立即拒绝继续
        if type(limit) is not int or not 1 <= limit <= 20000:
            # 终止 __init__ 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("invalid completion observation bound")
        # 保存 self.limit 的阶段状态，供 __init__ 后续判断与输出复用
        self.limit = limit
        # 为 __init__ 固定 self.entries 的成员与顺序，后续处理以此集合为边界
        self.entries = {}
        # 保存 self.dropped 的阶段状态，供 __init__ 后续判断与输出复用
        self.dropped = 0

    # 定义函数 begin，接收 self, request_id, client_key, now
    def begin(self, request_id, client_key, now):
        # 根据 request_id、self.entries 识别可提前完成的路径，避免继续执行后续步骤
        if request_id in self.entries:
            # 在 begin 此路径结束处理，避免落入后续不适用的操作
            return
        # 依据 self.limit、len、self.entries 区分处理路径，保证 begin 只执行适用分支
        if len(self.entries) >= self.limit:
            # 推进 self.dropped 的累计状态，让后续判定包含本轮处理结果
            self.dropped += 1
            # 在 begin 此路径结束处理，避免落入后续不适用的操作
            return
        # 为 begin 固定 self.entries[request_id] 的成员与顺序，后续处理以此集合为边界
        self.entries[request_id] = {"client_key": client_key, "started": now, "upper_bound_ms": None}

    # 定义函数 complete，接收 self, request_id, now
    def complete(self, request_id, now):
        # 经 self.entries.get 取得 entry，供 complete 后续步骤使用
        entry = self.entries.get(request_id)
        # 依据 entry 区分处理路径，保证 complete 只执行适用分支
        if entry is not None and entry["upper_bound_ms"] is None:
            # 保存 entry['upper_bound_ms'] 的阶段状态，供 complete 后续判断与输出复用
            entry["upper_bound_ms"] = max(0, now - entry["started"]) * 1000

    # 定义函数 snapshot，接收 self, prefix
    def snapshot(self, prefix):
        # 按此处筛选与映射规则准备 rows，限定后续处理的数据范围
        rows = [
            {"client_key": entry["client_key"], "upper_bound_ms": entry["upper_bound_ms"]}
            for entry in self.entries.values() if entry["client_key"].startswith(prefix)
        ]
        # 经 Histogram 取得 summary，供 snapshot 后续步骤使用
        summary = Histogram()
        # 逐轮处理 rows，使 snapshot 按声明的范围推进
        for row in rows:
            # 依据 row 区分处理路径，保证 snapshot 只执行适用分支
            if row["upper_bound_ms"] is not None:
                # 通过 summary.add 维护 snapshot 的阶段集合，使后续成员处理基于最新状态
                summary.add(row["upper_bound_ms"])
        # 将 rows、self.dropped、summary.summary、sum、row 交还调用方，作为 snapshot 的处理结果
        return {"rows": rows, "histogram_ms": summary.summary(), "dropped": self.dropped,
                "pending": sum(row["upper_bound_ms"] is None for row in rows)}


# 为 benchmark_gateway_metrics 固定 OBSERVATION_METADATA 的成员与顺序，后续处理以此集合为边界
OBSERVATION_METADATA = {
    "timing_clock": "time.perf_counter monotonic; client timestamps taken at decoded read receipt",
    "histogram": "fixed noncumulative buckets; zero exact; positive upper bounds from 0.001ms in 10% steps",
    "bucket_count": len(BOUNDS_MS) + 1,
    "upper_bound_ms": BOUNDS_MS[-1],
    "overflow": "counted explicitly; quantile is null when its rank falls in overflow",
    "client_semantics": "coalesced content frames in one read share timestamp and have zero inter-frame gaps; "
    "read gaps and last-content-to-EOF include intentional client pacing; EOF excludes context-manager cleanup",
    "completion_semantics": "persist_attempt_evidence entry before terminal transaction through successful "
    "settle_supply return after accounted commit: conservative upper bound, not exact commit timestamps",
    "service_sample_interval_ms": 50,
    "sql_lock_semantics": "locking SQL execution duration includes network/server work and waiting; "
    "pure database lock wait duration is unavailable and is not inferred from SQL time",
}
