"""The one-time destructive entry is separate and pinned to an explicit Git object."""

# 装配 json 依赖，使 test_reset_beta_entry 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_reset_beta_entry 使用标准接口完成其职责
from pathlib import Path

# 复用真实实现 test.unit.test_deploy_entry，避免在本模块复制其规则
from test.unit.test_deploy_entry import git, run

# 复用真实实现 test.unit.test_deploy_entry，避免在本模块复制其规则
from test.unit.test_deploy_entry import site as site_fixture


# 为 reset_beta_entry 准备 site 场景数据
site = site_fixture


# 验证 separate_reset_entry_loads_pinned_tool_and_explicit_scope 场景，使用独立测试输入和断言
def test_separate_reset_entry_loads_pinned_tool_and_explicit_scope(site, tmp_path):
    # 为 separate_reset_entry_loads_pinned_tool_and_explicit_scope 准备 repo 场景数据
    repo = site["repo"]
    # 调用 git 完成 test_separate_reset_entry_loads_pinned_tool_and_explicit_scope 此阶段的边界操作
    git(repo, "switch", "-c", "reset-fixture", site["target"])
    # 为 separate_reset_entry_loads_pinned_tool_and_explicit_scope 准备 tools 场景数据
    tools = repo / "ai-quota-platform-fastapi/tools"
    # 通过 BinOp.write_text 交付 test_separate_reset_entry_loads_pinned_tool_and_explicit_scope 的输出，使调用方或后续步骤取得结果
    (tools / "reset_beta.py").write_text(
        "import json,sys\nprint(json.dumps({'tool':'separate-reset','args':sys.argv[1:]}))\n"
    )
    # 通过 BinOp.write_text 交付 test_separate_reset_entry_loads_pinned_tool_and_explicit_scope 的输出，使调用方或后续步骤取得结果
    (tools / "beta_reset_cleanup.py").write_text("# isolated cleanup fixture\n")
    # 调用 git 完成 test_separate_reset_entry_loads_pinned_tool_and_explicit_scope 此阶段的边界操作
    git(repo, "add", ".")
    # 调用 git 完成 test_separate_reset_entry_loads_pinned_tool_and_explicit_scope 此阶段的边界操作
    git(repo, "commit", "-m", "separate reset tool")
    # 为 separate_reset_entry_loads_pinned_tool_and_explicit_scope 准备 target 场景数据
    target = git(repo, "rev-parse", "HEAD")
    # 调用 git 完成 test_separate_reset_entry_loads_pinned_tool_and_explicit_scope 此阶段的边界操作
    git(repo, "switch", "--detach", site["before"])
    # 为 separate_reset_entry_loads_pinned_tool_and_explicit_scope 准备 source 场景数据
    source = Path(__file__).resolve().parents[3] / "reset-beta.sh"
    # 为 separate_reset_entry_loads_pinned_tool_and_explicit_scope 准备 site['entry'] 场景数据
    site["entry"] = tmp_path / "reset-beta.sh"
    # 通过 site[索引].write_bytes 交付 test_separate_reset_entry_loads_pinned_tool_and_explicit_scope 的输出，使调用方或后续步骤取得结果
    site["entry"].write_bytes(source.read_bytes())
    # 保存 original 的本次读取快照，后续校验以同一份输入为准
    original = site["profile"].read_bytes()
    # 保留 result 的实际执行结果，供 separate_reset_entry_loads_pinned_tool_and_explicit_scope 核对行为
    result = run(
        site,
        "apply",
        "--config",
        str(site["profile"]),
        "--ref",
        target,
        "--reset-database",
        "beta_app",
        "--reset-redis-db",
        "7",
    )
    # 核对 result.returncode 满足 separate_reset_entry_loads_pinned_tool_and_explicit_scope 的预期契约
    assert result.returncode == 0, result.stderr
    # 恢复 payload 的结构化输入，后续逻辑只处理解析后的数据形状
    payload = json.loads(result.stdout)
    # 核对 payload 满足 separate_reset_entry_loads_pinned_tool_and_explicit_scope 的预期契约
    assert payload["tool"] == "separate-reset"
    # 为 separate_reset_entry_loads_pinned_tool_and_explicit_scope 准备 args 场景数据
    args = payload["args"]
    # 核对 args、args.index 满足 separate_reset_entry_loads_pinned_tool_and_explicit_scope 的预期契约
    assert args[args.index("--reset-database") + 1] == "beta_app"
    # 核对 args、args.index 满足 separate_reset_entry_loads_pinned_tool_and_explicit_scope 的预期契约
    assert args[args.index("--reset-redis-db") + 1] == "7"
    # 核对 target、args、args.index 满足 separate_reset_entry_loads_pinned_tool_and_explicit_scope 的预期契约
    assert args[args.index("--runner-ref") + 1] == target
    # 核对 original、site[索引].read_bytes、site 满足 separate_reset_entry_loads_pinned_tool_and_explicit_scope 的预期契约
    assert site["profile"].read_bytes() == original
    # 核对 git、repo、site 满足 separate_reset_entry_loads_pinned_tool_and_explicit_scope 的预期契约
    assert git(repo, "rev-parse", "HEAD") == site["before"]
    # 核对 git、repo 满足 separate_reset_entry_loads_pinned_tool_and_explicit_scope 的预期契约
    assert git(repo, "status", "--porcelain") == ""
