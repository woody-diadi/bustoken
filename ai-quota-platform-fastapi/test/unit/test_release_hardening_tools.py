"""Release checks must reject false passes, stale SQL and secret-bearing artifacts."""

# 装配 BytesIO 依赖，使 test_release_hardening_tools 使用标准接口完成其职责
from io import BytesIO

# 装配 json 依赖，使 test_release_hardening_tools 使用标准接口完成其职责
import json
import os

# 装配 Path 依赖，使 test_release_hardening_tools 使用标准接口完成其职责
from pathlib import Path

# 装配 Any 依赖，使 test_release_hardening_tools 使用标准接口完成其职责
from typing import Any

# 装配 URLError 依赖，使 test_release_hardening_tools 使用标准接口完成其职责
from urllib.error import URLError

# 装配 zipfile 依赖，使 test_release_hardening_tools 使用标准接口完成其职责
import zipfile

# 装配 pytest 依赖，使 test_release_hardening_tools 使用标准接口完成其职责
import pytest

# 装配 audit_dependencies, audit_source, release_check, render_schema 依赖，使 test_release_hardening_tools 使用标准接口完成其职责
from tools import audit_dependencies, audit_source, release_check, render_schema


def test_scanner_reports_only_redacted_metadata_and_scans_xlsx_members() -> None:
    """A secret inside a ZIP member is found without disclosure in the report."""
    # 拼接合成测试值，避免源码本身伪装成真实凭据。
    secret = b"ghp_" + b"A7b8C9" * 8
    # 为 scanner_reports_only_redacted_metadata_and_scans_xlsx_members 准备 stream 场景数据
    stream = BytesIO()
    # 把资源使用限定在 zipfile.ZipFile(stream, 'w') 内，退出时交还上下文管理器收尾
    with zipfile.ZipFile(stream, "w") as archive:
        # 调用 archive.writestr 完成 test_scanner_reports_only_redacted_metadata_and_scans_xlsx_members 此阶段的边界操作
        archive.writestr("xl/sharedStrings.xml", b"<value>" + secret + b"</value>")
    # 为 scanner_reports_only_redacted_metadata_and_scans_xlsx_members 准备 (hits, gaps) 场景数据
    hits, gaps = audit_source.inspect_bytes("fixture.xlsx", stream.getvalue())
    # 核对 any、hit[索引].endswith、hit、hits 满足 scanner_reports_only_redacted_metadata_and_scans_xlsx_members 的预期契约
    assert any(hit["path"].endswith("!xl/sharedStrings.xml") for hit in hits)
    # 核对 gaps 满足 scanner_reports_only_redacted_metadata_and_scans_xlsx_members 的预期契约
    assert not gaps
    # 核对 secret.decode、json.dumps、hits 满足 scanner_reports_only_redacted_metadata_and_scans_xlsx_members 的预期契约
    assert secret.decode() not in json.dumps(hits)
    # 核对 all、hit、hits、set 满足 scanner_reports_only_redacted_metadata_and_scans_xlsx_members 的预期契约
    assert all(set(hit) == {"path", "rule", "line", "fingerprint"} for hit in hits)


def test_archive_expansion_and_large_inputs_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    """A scanner cannot silently skip oversized material and report success."""
    # 压缩大小小于限制、展开大于限制时也必须登记未审查项。
    stream = BytesIO()
    # 把资源使用限定在 zipfile.ZipFile(stream, 'w', compression=zipfile.… 内，退出时交还上下文管理器收尾
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        # 调用 archive.writestr 完成 test_archive_expansion_and_large_inputs_fail_closed 此阶段的边界操作
        archive.writestr("large.txt", "x" * 100_000)
    # 为 archive_expansion_and_large_inputs_fail_closed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit_source, "MAX_BYTES", 1024)
    # 核对 audit_source.inspect_bytes、stream.getvalue 满足 archive_expansion_and_large_inputs_fail_closed 的预期契约
    assert audit_source.inspect_bytes("large.zip", stream.getvalue())[1] == ["archive-limit:large.zip"]
    # 核对 audit_source.inspect_bytes 满足 archive_expansion_and_large_inputs_fail_closed 的预期契约
    assert audit_source.inspect_bytes("large.bin", b"x" * 1025)[1] == ["oversize:large.bin"]


def test_review_exception_is_bound_to_path_and_content(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Reviewed test data cannot exempt a different file or a changed value."""
    # 没有全目录忽略：同样模式换位置或换内容都必须重新复核。
    path = tmp_path / "allow.json"
    # 通过 path.write_text 交付 test_review_exception_is_bound_to_path_and_content 的输出，使调用方或后续步骤取得结果
    path.write_text(json.dumps([{"fingerprint": "a", "reason": "synthetic", "paths": ["test/example.py"]}]))
    # 为 review_exception_is_bound_to_path_and_content 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit_source, "ALLOWLIST", path)
    # 为 review_exception_is_bound_to_path_and_content 准备 allowed 场景数据
    allowed = audit_source.load_allowlist()
    # 核对 allowed.get 满足 review_exception_is_bound_to_path_and_content 的预期契约
    assert allowed.get(("a", "test/example.py")) == "synthetic"
    # 核对 allowed 满足 review_exception_is_bound_to_path_and_content 的预期契约
    assert ("a", "app/config.py") not in allowed
    # 核对 allowed 满足 review_exception_is_bound_to_path_and_content 的预期契约
    assert ("b", "test/example.py") not in allowed


@pytest.mark.parametrize("path", ["uploads/private.xlsx", "license.key", ".env", "secrets/private.pem"])
def test_runtime_material_is_blocked(path: str) -> None:
    """Runtime artifacts cannot become public merely because they contain no known secret pattern."""
    # 文件性质检查独立于凭据正则匹配。
    assert audit_source.material_path(path)


def test_export_rejects_findings_and_does_not_create_partial_archive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No artifact is created when source review is incomplete."""
    # 发布制品创建必须在安全检查之后。
    monkeypatch.setattr(audit_source, "scan", lambda **kwargs: {"current_passed": False})
    # 为 export_rejects_findings_and_does_not_create_partial_archive 准备 archive 场景数据
    archive = tmp_path / "source.zip"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 export_rejects_findings_and_does_not_create_partial_archive 通过
    with pytest.raises(ValueError, match="unreviewed"):
        # 调用 audit_source.export_source 完成 test_export_rejects_findings_and_does_not_create_partial_archive 此阶段的边界操作
        audit_source.export_source(archive)
    # 核对 archive.exists 满足 export_rejects_findings_and_does_not_create_partial_archive 的预期契约
    assert not archive.exists()


@pytest.mark.parametrize(
    ("data", "exit_code", "valid"),
    [({}, 0, False), ({"metadata": {}, "vulnerabilities": {}}, 0, False),
     ({"metadata": {"vulnerabilities": {"total": 0}}, "vulnerabilities": {}}, 0, True),
     ({"metadata": {"vulnerabilities": {"total": 0}}, "vulnerabilities": {}}, 1, False),
     ({"metadata": {"vulnerabilities": {"total": 1}}, "vulnerabilities": {}}, 1, False),
     ({"metadata": {"vulnerabilities": {"total": 1}}, "vulnerabilities": {"package": {}}}, 1, True)],
)
def test_npm_response_requires_complete_consistent_evidence(data: dict[str, Any], exit_code: int, valid: bool) -> None:
    """An empty npm error response is not a clean security audit."""
    # 曾出现的镜像空响应必须明确失败，避免回归成“未发现漏洞”。
    assert audit_dependencies.valid_npm_audit(data, exit_code) is valid


def test_pypi_failure_is_not_clean_and_retries_are_bounded(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unavailable vulnerability metadata remains a failed query after bounded retries."""
    # 为 pypi_failure_is_not_clean_and_retries_are_bounded 准备 calls 场景数据
    calls = []

    # 定义函数 unavailable，封装此处处理步骤
    def unavailable(*args: Any, **kwargs: Any) -> None:
        # 模拟真实连接失败，不提供伪造的空漏洞列表。
        calls.append(1)
        # 终止 unavailable 此条失败路径，将异常交给调用方决定后续处理
        raise URLError("unavailable")

    # 为 pypi_failure_is_not_clean_and_retries_are_bounded 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit_dependencies, "urlopen", unavailable)
    # 为 pypi_failure_is_not_clean_and_retries_are_bounded 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit_dependencies.time, "sleep", lambda _delay: None)
    # 保留 result 的实际执行结果，供 pypi_failure_is_not_clean_and_retries_are_bounded 核对行为
    result = audit_dependencies.pypi_release(("synthetic-package", "1.0"))
    # 核对 result 满足 pypi_failure_is_not_clean_and_retries_are_bounded 的预期契约
    assert result["status"] == "error"
    # 核对 result 满足 pypi_failure_is_not_clean_and_retries_are_bounded 的预期契约
    assert "vulnerabilities" not in result
    # 核对 len、calls 满足 pypi_failure_is_not_clean_and_retries_are_bounded 的预期契约
    assert len(calls) == 3


def test_build_dependencies_are_inventoried_without_becoming_runtime_requirements() -> None:
    """The candidate compiler and packaging tools must participate in dependency review."""
    # 按此处筛选与映射规则准备 build，限定后续处理的数据范围
    build = [item for item in audit_dependencies.components()
             if {"name": "bustoken:lock", "value": "requirements-build.txt"} in item["properties"]]
    # 核对 item、build 满足 build_dependencies_are_inventoried_without_becoming_runtime_requirements 的预期契约
    assert {item["name"] for item in build} == {"Cython", "setuptools", "pkgconfig"}
    # 核对 all、item、build 满足 build_dependencies_are_inventoried_without_becoming_runtime_requirements 的预期契约
    assert all(item["scope"] == "optional" and item["hashes"] for item in build)


@pytest.mark.parametrize(
    ("body", "valid"),
    [("", False), ("<testcase classname='test.synthetic' name='ok'/>", True),
     ("<testcase classname='test.synthetic' name='bad'><failure/></testcase>", False),
     ("<testcase classname='test.synthetic' name='missing'><skipped message='unavailable'/></testcase>", False)],
)
def test_junit_missing_failed_or_unexpected_skip_cannot_pass(tmp_path: Path, body: str, valid: bool) -> None:
    """Release gates inspect outcomes instead of counting a zero process exit as sufficient."""
    # 空报告、失败与非环境约定的跳过都不得进入完整通过状态。
    report = tmp_path / "report.xml"
    # 通过 report.write_text 交付 test_junit_missing_failed_or_unexpected_skip_cannot_pass 的输出，使调用方或后续步骤取得结果
    report.write_text("<testsuites><testsuite>" + body + "</testsuite></testsuites>")
    # 核对 valid、release_check.test_outcome、report 满足 junit_missing_failed_or_unexpected_skip_cannot_pass 的预期契约
    assert release_check.test_outcome(report)["valid"] is valid


def test_schema_check_is_read_only_and_rejects_stale_sql(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Checking stale generated SQL cannot overwrite the evidence of drift."""
    # 使用最小输出替身隔离 ORM，只验证 CLI 检查分支的读写边界。
    target = tmp_path / "schema.sql"
    # 通过 target.write_text 交付 test_schema_check_is_read_only_and_rejects_stale_sql 的输出，使调用方或后续步骤取得结果
    target.write_text("old\n", encoding="utf-8")
    # 为 schema_check_is_read_only_and_rejects_stale_sql 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(render_schema, "OUTPUT", target)
    # 为 schema_check_is_read_only_and_rejects_stale_sql 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(render_schema, "target_metadata", lambda: object())
    # 为 schema_check_is_read_only_and_rejects_stale_sql 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(render_schema, "render", lambda _metadata: "new\n")
    # 核对 render_schema.main 满足 schema_check_is_read_only_and_rejects_stale_sql 的预期契约
    assert render_schema.main(["--check"]) == 1
    # 核对 target.read_text 满足 schema_check_is_read_only_and_rejects_stale_sql 的预期契约
    assert target.read_text() == "old\n"
    # 通过 target.write_text 交付 test_schema_check_is_read_only_and_rejects_stale_sql 的输出，使调用方或后续步骤取得结果
    target.write_text("new\n")
    # 核对 render_schema.main 满足 schema_check_is_read_only_and_rejects_stale_sql 的预期契约
    assert render_schema.main(["--check"]) == 0

def test_export_rechecks_the_actual_bytes_after_preflight(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A file changed after preflight cannot leak into an apparently approved archive."""

    # 复用真实实现 tools.release_support，避免在本模块复制其规则
    from tools.release_support import digest

    # 模拟预检后替换成秘密内容，即使快照摘要随后记录了它，也要在打包时拒绝。
    target = tmp_path / "source.py"
    # 为 export_rechecks_the_actual_bytes_after_preflight 准备 secret 场景数据
    secret = b"ghp_" + b"A7b8C9" * 8
    # 通过 target.write_bytes 交付 test_export_rechecks_the_actual_bytes_after_preflight 的输出，使调用方或后续步骤取得结果
    target.write_bytes(secret)
    # 为 export_rechecks_the_actual_bytes_after_preflight 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit_source, "REPOSITORY", tmp_path)
    # 为 export_rechecks_the_actual_bytes_after_preflight 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit_source, "scan", lambda **kwargs: {"current_passed": True})
    # 为 export_rechecks_the_actual_bytes_after_preflight 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit_source, "source_paths", lambda: [target])
    # 为 export_rechecks_the_actual_bytes_after_preflight 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit_source, "source_snapshot", lambda: {"files": {"source.py": digest(secret)}})
    # 为 export_rechecks_the_actual_bytes_after_preflight 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit_source, "load_allowlist", lambda: {})
    # 为 export_rechecks_the_actual_bytes_after_preflight 准备 archive 场景数据
    archive = tmp_path / "source.zip"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 export_rechecks_the_actual_bytes_after_preflight 通过
    with pytest.raises(ValueError, match="unreviewed material"):
        # 调用 audit_source.export_source 完成 test_export_rechecks_the_actual_bytes_after_preflight 此阶段的边界操作
        audit_source.export_source(archive)
    # 核对 archive.exists 满足 export_rechecks_the_actual_bytes_after_preflight 的预期契约
    assert not archive.exists()


def test_node_drift_check_covers_transitive_and_required_missing_packages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Installed builders must match audited locks, including transitive versions."""
    # 一项版本漂移、一项必需缺失、一项未安装平台可选包，只有前两项阻断。
    monkeypatch.setattr(audit_dependencies, "ROOT", tmp_path)
    # 逐轮处理 enumerate、audit_dependencies.NODE_LOCKS，使 test_node_drift_check_covers_transitive_and_required_missing_packa…
    for index, lock in enumerate(audit_dependencies.NODE_LOCKS):
        # 为 node_drift_check_covers_transitive_and_required_missing_packages 准备 path 场景数据
        path = tmp_path / lock
        # 调用 path.parent.mkdir 完成 test_node_drift_check_covers_transitive_and_required_missing_packages 此阶段的边界操作
        path.parent.mkdir(parents=True, exist_ok=True)
        # 为 node_drift_check_covers_transitive_and_required_missing_packages 准备 entry 场景数据
        entry = {"version": "1.0", "optional": index == 2}
        # 通过 path.write_text 交付 test_node_drift_check_covers_transitive_and_required_missing_packages 的输出，使调用方或后续步骤取得结果
        path.write_text(json.dumps({"packages": {"": {}, "node_modules/synthetic": entry}}))
        # 依据 index 区分处理路径，保证 test_node_drift_check_covers_transitive_and_required_missing_packages 只执行适用分支
        if index == 0:
            # 为 node_drift_check_covers_transitive_and_required_missing_packages 准备 package 场景数据
            package = path.parent / "node_modules/synthetic/package.json"
            # 调用 package.parent.mkdir 完成 test_node_drift_check_covers_transitive_and_required_missing_packages 此阶段的边界操作
            package.parent.mkdir(parents=True)
            # 通过 package.write_text 交付 test_node_drift_check_covers_transitive_and_required_missing_packages 的输出，使调用方或后…
            package.write_text(json.dumps({"version": "0.9"}))
    # 为 node_drift_check_covers_transitive_and_required_missing_packages 准备 issues 场景数据
    issues = audit_dependencies.installed_node_issues()
    # 核对 len、issues 满足 node_drift_check_covers_transitive_and_required_missing_packages 的预期契约
    assert len(issues) == 2
    # 核对 issue、issues 满足 node_drift_check_covers_transitive_and_required_missing_packages 的预期契约
    assert {issue["installed"] for issue in issues} == {"0.9", "missing"}


def test_export_keeps_initialization_sql_and_readmes_without_private_material(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Public initialization SQL and executable scripts survive export; all archives stay private."""
    # 公共文件沿用本次迁移的精确名称；相邻新文档、旧快照和运行材料不能借目录迁移被公开。
    public_name = "ai-quota-platform-fastapi/docs/sql/full/initial_schema.sql"
    # 为 export_preserves_relocated_documents_without_exposing_other_archives 准备 names 场景数据
    names = [
        "archived-file/README.md",
        "deploy.sh",
        "README.md",
        "README.zh-CN.md",
        public_name,
        "archived-file/2026-09-22/root/unreviewed-report.md",
        "archived-file/2026-09-11/root/old-source.md",
        "archived-file/local-runtime/private-report.md",
        "archived-file/2026-09-22/root/.env",
        "private-tools/licensing_issuer.py",
        "ai-quota-platform-fastapi/tools/licensing_issuer.py",
        ".sync/source-manifest.json",
        "private/issuer.pkcs8",
        "customer.license.json",
    ]
    # 为 export_preserves_relocated_documents_without_exposing_other_archives 准备 paths 场景数据
    paths = []
    # 逐轮处理 names，使 test_export_keeps_initialization_sql_and_readmes_without_private_material 按声明的范围推进
    for name in names:
        # 为 export_preserves_relocated_documents_without_exposing_other_archives 准备 path 场景数据
        path = tmp_path / name
        # 调用 path.parent.mkdir 完成 test_export_keeps_initialization_sql_and_readmes_without_private_material 此阶段的边界操作
        path.parent.mkdir(parents=True, exist_ok=True)
        # 通过 path.write_text 交付 test_export_keeps_initialization_sql_and_readmes_without_private_material 的输出，使调用方或后续步骤…
        path.write_text("synthetic document\n", encoding="utf-8")
        # 通过 paths.append 维护 test_export_keeps_initialization_sql_and_readmes_without_private_material 的阶段集合，使后续成员处理基于最…
        paths.append(path)

    (tmp_path / "deploy.sh").chmod(0o755)

    # 只替换仓库边界和扫描前置条件，实际导出仍执行公共的路径过滤及逐文件字节检查。
    monkeypatch.setattr(audit_source, "REPOSITORY", tmp_path)
    # 为 export_preserves_relocated_documents_without_exposing_other_archives 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit_source, "scan", lambda **kwargs: {"current_passed": True})
    # 为 export_preserves_relocated_documents_without_exposing_other_archives 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit_source, "source_paths", lambda: paths)
    # 为 export_preserves_relocated_documents_without_exposing_other_archives 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit_source, "source_snapshot", lambda: {
        "files": {path.relative_to(tmp_path).as_posix(): audit_source.digest(path.read_bytes()) for path in paths},
        "source_sha256": audit_source.digest(b"synthetic snapshot"),
    })
    # 为 export_preserves_relocated_documents_without_exposing_other_archives 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit_source, "load_allowlist", lambda: {})
    # 保留 output 的实际执行结果，供 export_preserves_relocated_documents_without_exposing_other_archives 核对行为
    output = tmp_path / "source.zip"
    # 调用 audit_source.export_source 完成 test_export_keeps_initialization_sql_and_readmes_without_private_material 此阶段的边界…
    audit_source.export_source(output)

    # 发行包只能包含原有已审核文档和清单，不能将整个日期目录或旧归档树放开。
    with zipfile.ZipFile(output) as archive:
        # 核对 set、public_name、archive.namelist 满足 export_preserves_relocated_documents_without_exposing_other_archives 的…
        assert set(archive.namelist()) == {"deploy.sh", "README.md", "README.zh-CN.md", public_name, "SOURCE_MANIFEST.json"}
        if os.name != "nt":
            assert (archive.getinfo("deploy.sh").external_attr >> 16) & 0o777 == 0o755
        # 核对 archive.read、public_name、BinOp.read_bytes、tmp_path 满足 export_preserves_relocated_documents_without_exposin…
        assert archive.read(public_name) == (tmp_path / public_name).read_bytes()
