"""Run with uvicorn app.management:app; one service role per process."""

# 复用共享边界 app.core.service_role，避免在本模块复制其规则
from app.core.service_role import select_process_role


# 调用 select_process_role 完成 management 此阶段的边界操作
select_process_role("management")

# 复用共享边界 app.main，避免在本模块复制其规则
from app.main import app  # noqa: E402, F401
