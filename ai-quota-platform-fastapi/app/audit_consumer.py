"""Independent audit worker; shares leased task execution with the business Poller."""

# 复用共享边界 app.core.service_role，避免在本模块复制其规则
from app.core.service_role import select_process_role


# 调用 select_process_role 完成 audit_consumer 此阶段的边界操作
select_process_role("audit-consumer")

# 复用共享边界 app.poller，避免在本模块复制其规则
from app.poller import main  # noqa: E402


# 用 __name__ 守住此处前置约束，不满足合法路径时立即拒绝继续
if __name__ == "__main__":
    # 终止 audit_consumer 此条失败路径，将异常交给调用方决定后续处理
    raise SystemExit(main(role="audit-consumer"))
