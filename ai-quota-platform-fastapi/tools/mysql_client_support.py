"""MySQL subprocess transport shared by maintenance and release validation tools."""

# 模块说明：实现 mysql_client_support 的职责、边界和可观察行为。

# 装配 Mapping, Sequence 依赖，使 mysql_client_support 使用标准接口完成其职责
from collections.abc import Mapping, Sequence

# 装配 os 依赖，使 mysql_client_support 使用标准接口完成其职责
import os

# 装配 subprocess 依赖，使 mysql_client_support 使用标准接口完成其职责
import subprocess


# 业务意图：Pass the password through the child environment, never command arguments.
def client_environment(password: str) -> dict[str, str]:
    """Pass the password through the child environment, never command arguments."""
    # 调用 copy 获取 environment，供后续业务分支继续处理。
    environment = os.environ.copy()
    # 准备 environment['MYSQL_PWD']，作为当前流程的中间状态或输出数据。
    environment["MYSQL_PWD"] = password
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return environment


# 业务意图：Build explicit connection arguments; callers select their required output modes.
def client_arguments(
    executable: str,
    *,
    host: str,
    port: int,
    user: str,
    options: Sequence[str] = (),
) -> list[str]:
    """Build explicit connection arguments; callers select their required output modes."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return [
        executable,
        *options,
        "--default-character-set=utf8mb4",
        "--host",
        host,
        "--port",
        str(port),
        "--user",
        user,
    ]


# 业务意图：Send UTF-8 SQL on stdin; callers retain success/expected-failure policies.
def execute_sql(command: Sequence[str], sql: str, environment: Mapping[str, str]) -> subprocess.CompletedProcess[str]:
    """Send UTF-8 SQL on stdin; callers retain success/expected-failure policies."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return subprocess.run(
        list(command),
        input=sql,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        env=environment,
        shell=False,
        check=False,
    )
