"""Protect private database credentials and permission selection."""

# These tests use only temporary files; real MySQL/systemd acceptance covers the privileged execution path.
import io

# 装配 Path 依赖，使 test_linux_deploy_init 使用标准接口完成其职责
from pathlib import Path

# 装配 pytest 依赖，使 test_linux_deploy_init 使用标准接口完成其职责
import pytest

# 装配 deploy 依赖，使 test_linux_deploy_init 使用标准接口完成其职责
from tools import linux_deploy as deploy


@pytest.mark.parametrize(
    "scope,name,literal,expected",
    [
        ("*", "company_beta", False, True),
        ("`company_beta`", "company_beta", False, True),
        ("`company_beta`", "companyXbeta", False, True),
        ("`company_beta`", "companyXbeta", True, False),
        (r"`company\_beta`", "companyXbeta", False, False),
        (r"`company\_beta`", "company_beta", False, True),
        ("`bustoken_deploy_check_%`", "bustoken_deploy_check_123", False, True),
        ("`bustoken_deploy_check_%`", "bustoken_deploy_check_123", True, False),
        ("`other`", "company_beta", False, False),
    ],
)
def test_mysql_schema_grant_matching(scope: str, name: str, literal: bool, expected: bool) -> None:
    """Escaped names, wildcard scopes and partial-revoke semantics must not overstate privileges."""
    # Grant recipients do not affect schema selection; table/column grants never satisfy schema-wide DDL.
    grants = f"GRANT SELECT, ALTER ON {scope}.* TO `fixture`@`%`"
    # 核对 expected、deploy.grant_privileges、grants、name、literal 满足 mysql_schema_grant_matching 的预期契约
    assert ("ALTER" in deploy.grant_privileges(grants, name, literal_patterns=literal)) is expected
    # 核对 deploy.grant_privileges、name、literal 满足 mysql_schema_grant_matching 的预期契约
    assert not deploy.grant_privileges(
        "GRANT ALL PRIVILEGES ON `company_beta`.`one_table` TO `u`@`%`", name, literal_patterns=literal
    )


def test_partial_revoke_cannot_hide_behind_global_grant() -> None:
    """A partial revoke cannot become an implicit grant through an over-broad privilege parser."""
    # Initialization stops for manual DBA review rather than disregarding a negative permission.
    grants = "GRANT ALL PRIVILEGES ON *.* TO `u`@`%`\nREVOKE ALTER ON `company_beta`.* FROM `u`@`%`"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 partial_revoke_cannot_hide_behind_global_grant 通过
    with pytest.raises(deploy.DeploymentError, match="revokes"):
        # 调用 deploy.grant_privileges 完成 test_partial_revoke_cannot_hide_behind_global_grant 此阶段的边界操作
        deploy.grant_privileges(grants, "company_beta", literal_patterns=True)


@pytest.mark.parametrize("secret", ["line\nbreak", "return\rcarriage", "null\x00byte", "delete\x7f"])
def test_credentials_cannot_inject_client_options(secret: str) -> None:
    """Passwords with control characters fail without reflecting their values in diagnostics."""
    # A newline must not create another group, include directive, or option in a private client file.
    with pytest.raises(deploy.DeploymentError) as error:
        # 调用 deploy.mysql_client_text 完成 test_credentials_cannot_inject_client_options 此阶段的边界操作
        deploy.mysql_client_text({"user": "fixture", "password": secret})
    # 核对 secret、str、error.value 满足 credentials_cannot_inject_client_options 的预期契约
    assert secret not in str(error.value)


def test_private_client_values_are_quoted_and_existing_file_is_preserved(tmp_path: Path) -> None:
    """INI comments, quotes and backslashes stay data; an existing credential file is never truncated."""
    # Only fixture credentials are written, and permission checks inspect metadata rather than leaking contents.
    source = deploy.mysql_client_text({"user": "fixture", "password": 'space #;"\\ value'})
    # 核对 source 满足 private_client_values_are_quoted_and_existing_file_is_preserved 的预期契约
    assert 'password="space #;\\"\\\\ value"\n' in source
    # Keep mysql-only timeout options away from mysqldump's shared client group on Ubuntu MySQL 8.0.
    assert "connect-timeout" not in source.split("[mysql]", 1)[0]
    # 核对 source.endswith 满足 private_client_values_are_quoted_and_existing_file_is_preserved 的预期契约
    assert source.endswith("[mysql]\nconnect-timeout=10\n")
    # 为 private_client_values_are_quoted_and_existing_file_is_preserved 准备 path 场景数据
    path = tmp_path / "private.cnf"
    # 调用 deploy.private_text 完成 test_private_client_values_are_quoted_and_existing_file_is_preserved 此阶段的边界操作
    deploy.private_text(path, source)
    # 核对 path.stat(…).st_mode、path.stat 满足 private_client_values_are_quoted_and_existing_file_is_preserved 的预期契约
    assert path.stat().st_mode & 0o777 == 0o600
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 private_client_values_are_quoted_and_existing_file_is_preserved 通过
    with pytest.raises(FileExistsError):
        # 调用 deploy.private_text 完成 test_private_client_values_are_quoted_and_existing_file_is_preserved 此阶段的边界操作
        deploy.private_text(path, "replacement")
    # 核对 source、path.read_text 满足 private_client_values_are_quoted_and_existing_file_is_preserved 的预期契约
    assert path.read_text() == source
    # 为 private_client_values_are_quoted_and_existing_file_is_preserved 准备 link 场景数据
    link = tmp_path / "link.cnf"
    # 调用 link.symlink_to 完成 test_private_client_values_are_quoted_and_existing_file_is_preserved 此阶段的边界操作
    link.symlink_to(path)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 private_client_values_are_quoted_and_existing_file_is_preserved 通过
    with pytest.raises(FileExistsError):
        # 调用 deploy.private_text 完成 test_private_client_values_are_quoted_and_existing_file_is_preserved 此阶段的边界操作
        deploy.private_text(link, "replacement")
    # 核对 source、path.read_text 满足 private_client_values_are_quoted_and_existing_file_is_preserved 的预期契约
    assert path.read_text() == source


def test_permission_check_includes_only_active_roles(monkeypatch: pytest.MonkeyPatch) -> None:
    """Credentials granted permissions through active roles work without prompting for another account."""
    # 为 permission_check_includes_only_active_roles 准备 database 场景数据
    database = deploy.Database({"database": "company_beta", "mysql_defaults_file": "/not-used"})
    # 为 permission_check_includes_only_active_roles 准备 seen 场景数据
    seen: list[str] = []

    def sql(source: str) -> str:
        """Return a synthetic active role and record exactly which grants were requested."""
        # No SQL transport executes; this tests the role-aware permission request itself.
        seen.append(source)
        # 根据 source 识别可提前完成的路径，避免继续执行后续步骤
        if source == "SELECT CURRENT_ROLE()":
            # 将 此分支约定的值 交还调用方，作为 sql 的处理结果
            return "`deployment`@`%`"
        # 根据 source 识别可提前完成的路径，避免继续执行后续步骤
        if source == "SELECT @@partial_revokes":
            # 将 此分支约定的值 交还调用方，作为 sql 的处理结果
            return "0"
        # 将 此分支约定的值 交还调用方，作为 sql 的处理结果
        return "GRANT ALL PRIVILEGES ON *.* TO `fixture`@`%`"

    # 为 permission_check_includes_only_active_roles 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(database, "sql", sql)
    # 为 permission_check_includes_only_active_roles 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(database, "exists", lambda: False)
    # 调用 deploy.check_database_permissions 完成 test_permission_check_includes_only_active_roles 此阶段的边界操作
    deploy.check_database_permissions(database)
    # 核对 seen 满足 permission_check_includes_only_active_roles 的预期契约
    assert "SHOW GRANTS FOR CURRENT_USER USING `deployment`@`%`" in seen


def test_eof_cancels_instead_of_accepting_prompt_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """A closed terminal cannot silently approve a default action."""
    # 为 eof_cancels_instead_of_accepting_prompt_default 准备 terminal 场景数据
    terminal = io.StringIO("")
    # 为 eof_cancels_instead_of_accepting_prompt_default 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(terminal, "isatty", lambda: True)
    # 为 eof_cancels_instead_of_accepting_prompt_default 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy.sys, "stdin", terminal)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 eof_cancels_instead_of_accepting_prompt_default 通过
    with pytest.raises(deploy.DeploymentError, match="cancelled"):
        # 调用 deploy.prompt 完成 test_eof_cancels_instead_of_accepting_prompt_default 此阶段的边界操作
        deploy.prompt("continue", "1")
