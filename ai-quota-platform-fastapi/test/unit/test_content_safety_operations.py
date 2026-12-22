"""Content-safety operations control-plane contracts."""

# 模块说明：实现 test_content_safety_operations 的职责、边界和可观察行为。

# 复用真实实现 app.domains.integrations.content_safety_api，避免在本模块复制其规则
from app.domains.integrations.content_safety_api import _clean_workspace, _diff_paths

# 复用真实实现 app.domains.platform.models.content_safety_policy，避免在本模块复制其规则
from app.domains.platform.models.content_safety_policy import ContentSafetyPolicy

# 复用真实实现 tools.http_contract，避免在本模块复制其规则
from tools.http_contract import full_schema


# 业务意图：验证 方法 test_workspace_snapshot_rejects_embedded_provider_secrets 覆盖的业务场景、约束条件和异常边界。
def test_workspace_snapshot_rejects_embedded_provider_secrets() -> None:
    """验证 方法 test_workspace_snapshot_rejects_embedded_provider_secrets 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 workspace，作为当前流程的中间状态或输出数据。
    workspace = {
        "policy": {},
        "providers": [
            {
                "provider": "cloud-safety",
                "enabled": True,
                "public_config": {
                    "endpoint": "https://safety.example.test/check",
                    "api_key": "must-not-be-persisted",
                },
            }
        ],
    }
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _clean_workspace 完成当前阶段的外部交互或状态处理。
        _clean_workspace(workspace)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert str(exc) == "content_provider_secret_forbidden"
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise AssertionError("provider secrets must not enter the draft snapshot")


# 业务意图：验证 方法 test_diff_paths_reports_policy_and_rule_changes 覆盖的业务场景、约束条件和异常边界。
def test_diff_paths_reports_policy_and_rule_changes() -> None:
    """验证 方法 test_diff_paths_reports_policy_and_rule_changes 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 active，作为当前流程的中间状态或输出数据。
    active = {"policy": {"enabled": False}, "detection_rules": []}
    # 准备 draft，作为当前流程的中间状态或输出数据。
    draft = {"policy": {"enabled": True}, "detection_rules": [{"name": "credential"}]}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _diff_paths(active, draft) == ["detection_rules", "policy.enabled"]


# 业务意图：验证 方法 test_policy_contains_versioned_workspace_and_cache_state 覆盖的业务场景、约束条件和异常边界。
def test_policy_contains_versioned_workspace_and_cache_state() -> None:
    """验证 方法 test_policy_contains_versioned_workspace_and_cache_state 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 columns，作为当前流程的中间状态或输出数据。
    columns = ContentSafetyPolicy.__table__.c
    # 遍历 ('active_version', 'cache_version', 'draft_revision', 'draft_snapshot',…，逐项执行当前集合的处理逻辑。
    for name in (
        "active_version",
        "cache_version",
        "draft_revision",
        "draft_snapshot",
        "published_snapshot",
        "version_history",
        "last_published_at",
        "last_cache_refresh_at",
        "cache_refresh_error",
    ):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert name in columns


# 业务意图：验证 方法 test_content_safety_control_plane_routes_are_registered 覆盖的业务场景、约束条件和异常边界。
def test_content_safety_control_plane_routes_are_registered() -> None:
    """验证 方法 test_content_safety_control_plane_routes_are_registered 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 set 获取 paths，供后续业务分支继续处理。
    paths = set(full_schema()["paths"])
    # 准备 expected，作为当前流程的中间状态或输出数据。
    expected = {
        "/api/v1/content-safety/workspace",
        "/api/v1/content-safety/publish",
        "/api/v1/content-safety/rollback",
        "/api/v1/content-safety/previews/text",
        "/api/v1/content-safety/previews/files",
        "/api/v1/content-safety/events",
        "/api/v1/content-safety/statistics",
        "/api/v1/content-safety/providers/{provider_id}/diagnostics",
        "/api/v1/content-safety/providers/{provider_id}/credential",
        "/api/v1/content-safety/cache-refreshes",
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert expected <= paths
