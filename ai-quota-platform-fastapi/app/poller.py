"""独立后台服务入口：使用 ``python -m app.poller`` 启动 Poller。"""

# 模块说明：实现 poller 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 poller 使用标准接口完成其职责
import asyncio

# 装配 UTC, datetime 依赖，使 poller 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 json 依赖，使 poller 使用标准接口完成其职责
import json

# 装配 logging 依赖，使 poller 使用标准接口完成其职责
import logging

# 装配 signal 依赖，使 poller 使用标准接口完成其职责
import signal

# 装配 sys 依赖，使 poller 使用标准接口完成其职责
import sys

# 装配 FrameType 依赖，使 poller 使用标准接口完成其职责
from types import FrameType

# 复用共享边界 app.core.logging_config，避免在本模块复制其规则
from app.core.logging_config import configure_logging

# Reuse the API dependency baseline without importing the API or its database role.
from app.dependencies import check_startup_dependencies


# 业务意图：在导入数据库前选择 Poller 进程角色，并注册全部 ORM 模型。
def prepare_process(role: str = "poller") -> None:
    """在导入数据库前选择 Poller 进程角色，并注册全部 ORM 模型。"""

    # 复用共享边界 app.core.service_role，避免在本模块复制其规则
    from app.core.service_role import select_process_role

    # 调用 select_process_role 完成 prepare_process 此阶段的边界操作
    select_process_role(role)

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy.orm import configure_mappers

    # 复用共享边界 app.domains，避免在本模块复制其规则
    from app.domains import load_domain_models

    # 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
    load_domain_models()
    # 模型全部加载后配置 mapper，确保后续 get_jobs/数据库访问不依赖隐式注册顺序。
    configure_mappers()


# 业务意图：校验运行环境，再按模式输出状态/检查结果或持续运行到收到系统停止信号。
async def async_main(
    *,
    check: bool = False,
    status: bool = False,
    enabled_jobs: str | None = None,
    health: bool = False,
    startup_at: datetime | None = None,
    role: str = "poller",
) -> int:
    """校验运行环境，再按模式输出状态/检查结果或持续运行到收到系统停止信号。"""

    # Runtime/check modes report dependency drift once; repeated read-only probes stay lightweight.
    if not health and not status:
        # 调用 check_startup_dependencies 完成 async_main 此阶段的边界操作
        check_startup_dependencies(logging.getLogger(__name__))
    # 角色和模型必须在任何数据库/业务模块导入前准备完成。
    prepare_process(role)

    # 复用共享边界 app.background.registry，避免在本模块复制其规则
    from app.background.registry import get_jobs

    # 复用共享边界 app.background.runtime，避免在本模块复制其规则
    from app.background.runtime import Poller

    # 复用共享边界 app.bootstrap，避免在本模块复制其规则
    from app.bootstrap import validate_application_schema

    # 复用共享边界 app.core.config，避免在本模块复制其规则
    from app.core.config import settings

    # 复用共享边界 app.core.database，避免在本模块复制其规则
    from app.core.database import engine, licensing_engine

    # Poller 释放自己的主池和授权池，不创建或访问 API 审计池。
    from app.core.database_cleanup import dispose_database_engines

    # 复用共享边界 app.core.scheduled_logging，避免在本模块复制其规则
    from app.core.scheduled_logging import configure_scheduled_task_logging

    # 复用共享边界 app.utils.redis_client，避免在本模块复制其规则
    from app.utils.redis_client import close_redis

    # 准备 previous_handlers，作为当前流程的中间状态或输出数据。
    previous_handlers = {}
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 仅在命令行显式传入 --jobs 时复制配置，避免修改全局 settings；None 保持默认配置对象。
        config = (
            settings.model_copy(
                update={
                    "AUDIT_CONSUMER_ENABLED_JOBS" if role == "audit-consumer" else "POLLER_ENABLED_JOBS": enabled_jobs
                }
            )
            if enabled_jobs is not None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else settings
        )
        # 调用 validate_production_config 完成当前阶段的外部交互或状态处理。
        config.validate_production_config()
        # 调用 validate_poller_config 完成当前阶段的外部交互或状态处理。
        config.validate_poller_config()
        # 注册表只构造 runner，不执行 pass；校验后再检查数据库 schema。
        jobs = get_jobs(config, role=role)
        # 健康模式只读取已有任务表；避免每次探针执行全量启动 schema 校验。
        if health:

            # 复用共享边界 app.background.health，避免在本模块复制其规则
            from app.background.health import read_poller_health

            # 异步调用完成后保留 result，供 async_main 后续步骤使用
            result = await read_poller_health(jobs, config=config, startup_at=startup_at)
            # 通过 print 交付 async_main 的输出，使调用方或后续步骤取得结果
            print(json.dumps(result, ensure_ascii=False, indent=2))
            # 将 result 交还调用方，作为 async_main 的处理结果
            return 0 if result["healthy"] else 1
        # 启动与既有诊断模式保留原 schema 校验。
        await validate_application_schema()
        # status 是只读诊断模式：读取共享进度后直接结束，不配置日志或创建 Poller task。
        if status:

            # 复用共享边界 app.background.status，避免在本模块复制其规则
            from app.background.status import read_job_status

            # 调用 print 完成当前阶段的外部交互或状态处理。
            print(
                json.dumps(
                    await read_job_status(jobs, overdue_grace_seconds=config.POLLER_RETRY_SECONDS),
                    ensure_ascii=False,
                    indent=2,
                )
            )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return 0
        # check 只验证启动所需配置、任务注册和 schema，不运行任何业务任务。
        if check:
            # 调用 info 完成当前阶段的外部交互或状态处理。
            logging.getLogger(__name__).info(
                "Poller check passed; %s jobs registered, %s enabled", len(jobs), sum(job.enabled for job in jobs)
            )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return 0
        # 正式运行前配置独立调度日志，并让 Poller 负责创建各 job 的 task。
        configure_scheduled_task_logging(
            debug=settings.DEBUG,
            log_directory=settings.SCHEDULED_TASK_LOG_DIRECTORY,
            log_filename=settings.SCHEDULED_TASK_LOG_FILENAME,
            max_bytes=settings.SCHEDULED_TASK_LOG_MAX_BYTES,
            backup_count=settings.SCHEDULED_TASK_LOG_BACKUP_COUNT,
            output=settings.SCHEDULED_TASK_LOG_OUTPUT,
        )
        # 调用 Poller 获取 poller，供后续业务分支继续处理。
        poller = Poller(jobs, config=config)
        # 调用 get_running_loop 获取 loop，供后续业务分支继续处理。
        loop = asyncio.get_running_loop()

        # 业务意图：把操作系统停止信号转交给事件循环中的 Poller。
        def stop_handler(_signum: int, _frame: FrameType | None) -> None:
            """把操作系统停止信号转交给事件循环中的 Poller。"""

            # 信号处理器只向事件循环线程安全地设置停止事件，不在信号上下文执行异步清理。
            loop.call_soon_threadsafe(poller.stop)

        # 两类终止信号都复用同一个优雅停止路径，并保存原 handler 供 finally 恢复。
        for signum in (signal.SIGINT, signal.SIGTERM):
            # 调用 signal 获取 previous_handlers[signum]，供后续业务分支继续处理。
            previous_handlers[signum] = signal.signal(signum, stop_handler)

        # 调用 run 完成当前阶段的外部交互或状态处理。
        # 采样与 API 复用公共实现；只有真正运行 Poller 才查询积压，不影响只读 CLI。
        from app.background.resources import read_background_resources

        # 复用共享边界 app.core.resources，避免在本模块复制其规则
        from app.core.resources import monitor_resources

        # 复用共享边界 app.utils.vault_client，避免在本模块复制其规则
        from app.utils.vault_client import vault_http_lifespan

        # Drain all owned jobs before closing Vault connections; diagnostic modes create no pool.
        async with (
            vault_http_lifespan(),
            monitor_resources(
                role,
                config,
                engine,
                extra=lambda: read_background_resources(jobs, config),
                licensing_engine=licensing_engine,
            ),
        ):
            # 等待 poller.run 完成 async_main 此阶段的边界操作
            await poller.run()
        # 将 此分支约定的值 交还调用方，作为 async_main 的处理结果
        return 0
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # CLI 模式结束或启动/运行异常时恢复进程原有信号处理器。
        for signum, handler in previous_handlers.items():
            # 调用 signal 完成当前阶段的外部交互或状态处理。
            signal.signal(signum, handler)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 先关闭 Redis 客户端；其失败不能阻止数据库连接池释放。
            await close_redis()
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 无论 Redis 是否关闭成功，都释放 Poller 专用数据库引擎。
            await dispose_database_engines(engine, licensing=licensing_engine)


# 业务意图：解析 CLI 参数并启动异步 Poller；只读诊断均不执行业务 pass。
def main(*, role: str = "poller") -> int:
    """解析 CLI 参数并启动异步 Poller；只读诊断均不执行业务 pass。"""

    # argparse 的互斥组保证同一调用只选择一种只读诊断模式。
    import argparse

    # 复用共享边界 app.core.service_role，避免在本模块复制其规则
    from app.core.service_role import select_process_role

    # 调用 ArgumentParser 获取 parser，供后续业务分支继续处理。
    parser = argparse.ArgumentParser(description=__doc__)
    # 调用 add_mutually_exclusive_group 获取 mode，供后续业务分支继续处理。
    mode = parser.add_mutually_exclusive_group()
    # 调用 add_argument 完成当前阶段的外部交互或状态处理。
    mode.add_argument("--check", action="store_true", help="validate startup without running jobs")
    # 调用 add_argument 完成当前阶段的外部交互或状态处理。
    mode.add_argument(
        "--status", action="store_true", help="read shared task state and recent counts without running jobs"
    )
    # 健康模式与其他诊断互斥；固定启动时间只能用于健康检查。
    mode.add_argument(
        "--health", action="store_true", help="check shared job health; exit 0 healthy/degraded/disabled, 1 unhealthy"
    )
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--startup-at", help="fixed deployment startup time in ISO 8601 with timezone; health only")
    # 调用 add_argument 完成当前阶段的外部交互或状态处理。
    parser.add_argument(
        "--jobs", help="comma-separated enabled job names, or * for all (disabled-job exclusions still apply)"
    )
    # 调用 parse_args 获取 args，供后续业务分支继续处理。
    args = parser.parse_args()
    # 可选宽限时间只解析一次，要求明确时区，禁止探针运行时自行取当前时间。
    startup_at = None
    # 依据 args.startup_at 区分处理路径，保证 main 只执行适用分支
    if args.startup_at:
        # 依据 args.health 区分处理路径，保证 main 只执行适用分支
        if not args.health:
            # 记录 main 此路径的可观察结果，供问题定位与运行追踪使用
            parser.error("--startup-at requires --health")
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 经 datetime.fromisoformat 取得 instant，供 main 后续步骤使用
            instant = datetime.fromisoformat(args.startup_at)
            # 用 instant.tzinfo 守住此处前置约束，不满足合法路径时立即拒绝继续
            if instant.tzinfo is None:
                # 终止 main 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("timezone required")
            # 经 instant.astimezone(…).replace 取得 startup_at，供 main 后续步骤使用
            startup_at = instant.astimezone(UTC).replace(tzinfo=None)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except ValueError:
            # 记录 main 此路径的可观察结果，供问题定位与运行追踪使用
            parser.error("--startup-at requires an ISO 8601 timestamp with timezone")
    # 诊断 JSON 独占 stdout，配置与运行日志进入 stderr。
    configure_logging(stream=sys.stderr if args.status or args.health else sys.stdout)
    # 健康诊断保持 JSON stdout；启动失败也必须给出非零退出码和脱敏原因。
    try:
        # 调用 select_process_role 完成 main 此阶段的边界操作
        select_process_role(role)
        # 为 main 固定 options 的成员与顺序，后续处理以此集合为边界
        options = {"check": args.check, "status": args.status, "enabled_jobs": args.jobs}
        # 依据 role 区分处理路径，保证 main 只执行适用分支
        if role != "poller":
            # 保存 options['role'] 的阶段状态，供 main 后续判断与输出复用
            options["role"] = role
        # 根据 args.health 识别可提前完成的路径，避免继续执行后续步骤
        if args.health:
            # 将 asyncio.run、async_main、options、startup_at 交还调用方，作为 main 的处理结果
            return asyncio.run(async_main(**options, health=True, startup_at=startup_at))
        # 将 asyncio.run、async_main、options 交还调用方，作为 main 的处理结果
        return asyncio.run(async_main(**options))
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception:
        # 用 args.health 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not args.health:
            # 终止 main 此条失败路径，将异常交给调用方决定后续处理
            raise
        # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
        print(json.dumps({"status": "unhealthy", "healthy": False, "reason": "check_failed"}))
        # 将 此分支约定的值 交还调用方，作为 main 的处理结果
        return 1


# 根据 __name__ == '__main__' 选择对应业务分支。
if __name__ == "__main__":
    # 仅当文件作为模块入口直接执行时启动 CLI；被测试/导入时不产生后台副作用。
    raise SystemExit(main())
