"""Inspect or audited-requeue one permanent gateway settlement; never release financial responsibility."""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 argparse 依赖，使 gateway_settlement 使用标准接口完成其职责
import argparse

# 装配 asyncio 依赖，使 gateway_settlement 使用标准接口完成其职责
import asyncio

# 装配 json 依赖，使 gateway_settlement 使用标准接口完成其职责
import json

# 装配 os 依赖，使 gateway_settlement 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 gateway_settlement 使用标准接口完成其职责
from pathlib import Path

# 装配 socket 依赖，使 gateway_settlement 使用标准接口完成其职责
import socket

# 装配 sys 依赖，使 gateway_settlement 使用标准接口完成其职责
import sys


# 保存 PROJECT_ROOT 的阶段状态，供 gateway_settlement 后续判断与输出复用
PROJECT_ROOT = Path(__file__).resolve().parents[1]
# 依据 sys.path、str、PROJECT_ROOT 区分处理路径，保证 gateway_settlement 只执行适用分支
if str(PROJECT_ROOT) not in sys.path:
    # 调用 sys.path.insert 完成 gateway_settlement 此阶段的边界操作
    sys.path.insert(0, str(PROJECT_ROOT))


# 定义函数 parser，封装此处处理步骤
def parser() -> argparse.ArgumentParser:
    # 经 argparse.ArgumentParser 取得 result，供 parser 后续步骤使用
    result = argparse.ArgumentParser(description=__doc__)
    # 经 result.add_subparsers 取得 commands，供 parser 后续步骤使用
    commands = result.add_subparsers(dest="command", required=True)
    # 经 commands.add_parser 取得 listing，供 parser 后续步骤使用
    listing = commands.add_parser("list", help="List permanent responsibilities for one enterprise")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    listing.add_argument("--enterprise-id", type=int, required=True)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    listing.add_argument("--limit", type=int, default=50)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    listing.add_argument("--after-attempt-id", type=int, default=0)
    # 经 commands.add_parser 取得 inspect，供 parser 后续步骤使用
    inspect = commands.add_parser("inspect", help="Read safe status and current fencing version")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    inspect.add_argument("--enterprise-id", type=int, required=True)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    inspect.add_argument("--attempt-id", type=int, required=True)
    # 经 commands.add_parser 取得 retry，供 parser 后续步骤使用
    retry = commands.add_parser(
        "retry", help="Grant one audited finite retry budget without changing money or evidence"
    )
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    retry.add_argument("--enterprise-id", type=int, required=True)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    retry.add_argument("--attempt-id", type=int, required=True)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    retry.add_argument("--expected-version", type=int, required=True)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    retry.add_argument("--actor-user-id", type=int, required=True, help="Existing active platform administrator")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    retry.add_argument(
        "--reason", required=True, help="Repair/change reference and reason; no credentials or request content"
    )
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    retry.add_argument("--apply", action="store_true", required=True, help="Explicitly apply the audited requeue")
    # 将 result 交还调用方，作为 parser 的处理结果
    return result


# 定义异步函数 run，接收 args
async def run(args: argparse.Namespace) -> object:

    # Select the resource role before importing modules that initialize database pools.
    from app.core.service_role import select_process_role

    # 调用 select_process_role 完成 run 此阶段的边界操作
    select_process_role("poller")

    # 复用共享边界 app.domains，避免在本模块复制其规则
    from app.domains import load_domain_models

    # A standalone operator process has not imported the HTTP model registry.
    load_domain_models()

    # 复用共享边界 app.core.database，避免在本模块复制其规则
    from app.core.database import async_session, engine

    # 复用共享边界 app.domains.accounting.settlement_maintenance，避免在本模块复制其规则
    from app.domains.accounting.settlement_maintenance import (
        inspect_settlement,
        list_permanent_settlements,
        retry_permanent_settlement,
    )

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 根据 args.command 识别可提前完成的路径，避免继续执行后续步骤
        if args.command == "list":
            # 将 list_permanent_settlements、async_session、args.enterpr… 交还调用方，作为 run 的处理结果
            return await list_permanent_settlements(
                async_session,
                enterprise_id=args.enterprise_id,
                limit=args.limit,
                after_attempt_id=args.after_attempt_id,
            )
        # 根据 args.command 识别可提前完成的路径，避免继续执行后续步骤
        if args.command == "inspect":
            # 将 inspect_settlement、async_session、args.enterprise_id、a… 交还调用方，作为 run 的处理结果
            return await inspect_settlement(async_session, enterprise_id=args.enterprise_id, attempt_id=args.attempt_id)
        # 将 retry_permanent_settlement、async_session、args.enterpr… 交还调用方，作为 run 的处理结果
        return await retry_permanent_settlement(
            async_session,
            enterprise_id=args.enterprise_id,
            attempt_id=args.attempt_id,
            expected_version=args.expected_version,
            actor_user_id=args.actor_user_id,
            operator=f"uid={os.geteuid()}@{socket.gethostname()}",
            reason=args.reason,
        )
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 run 结束后继续占用该资源
        await engine.dispose()


# 定义函数 main，接收 argv
def main(argv: list[str] | None = None) -> int:
    # 经 parser(…).parse_args 取得 args，供 main 后续步骤使用
    args = parser().parse_args(argv)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 经 asyncio.run 取得 result，供 main 后续步骤使用
        result = asyncio.run(run(args))
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception as error:
        # Never dump connection URLs, SQL parameters, raw usage or pricing/credential snapshots.
        print(json.dumps({"error": getattr(error, "code", None) or type(error).__name__}), file=sys.stderr)
        # 将 此分支约定的值 交还调用方，作为 main 的处理结果
        return 1
    # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    # 将 此分支约定的值 交还调用方，作为 main 的处理结果
    return 0


# 用 __name__ 守住此处前置约束，不满足合法路径时立即拒绝继续
if __name__ == "__main__":
    # 终止 gateway_settlement 此条失败路径，将异常交给调用方决定后续处理
    raise SystemExit(main())
