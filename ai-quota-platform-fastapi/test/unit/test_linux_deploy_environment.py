"""Cover service-manager quoting, credential preservation and localized standalone entry points."""

# All values below are synthetic fixtures; tests never read the operator's environment or credentials.
from pathlib import Path

# 装配 subprocess 依赖，使 test_linux_deploy_environment 使用标准接口完成其职责
import subprocess

# 装配 pytest 依赖，使 test_linux_deploy_environment 使用标准接口完成其职责
import pytest

# 装配 deploy 依赖，使 test_linux_deploy_environment 使用标准接口完成其职责
from tools import linux_deploy as deploy


@pytest.mark.parametrize("actual_prefix", ["", "#", "# ", "; ", "  ## "])
@pytest.mark.parametrize("template_prefix", ["", "# "])
def test_parameter_presence_ignores_comment_status(actual_prefix: str, template_prefix: str) -> None:
    """Commenting a declared parameter never makes it missing or extra."""
    # 保留 actual 的实际执行结果，供 parameter_presence_ignores_comment_status 核对行为
    actual = set(deploy.parse_environment(f"{actual_prefix}KEY=local\r\n".encode(), include_commented=True))
    # 为 parameter_presence_ignores_comment_status 准备 template 场景数据
    template = set(deploy.parse_environment(f"{template_prefix}KEY=example\n".encode(), include_commented=True))
    # 核对 actual、template 满足 parameter_presence_ignores_comment_status 的预期契约
    assert actual == template == {"KEY"}


def test_parameter_inventory_ignores_prose_and_multiline_value_contents() -> None:
    """Only assignments count; arbitrary private text embedded in a value must not become a reported key."""
    # 固定 source 的完整文本契约，避免处理时改变原有语法或占位符
    source = (
        "# example: PROSE=ignored\n# 参数：MENTIONED\n\n"
        "# OPTIONAL='unfinished placeholder\nEMPTY=\nDUP=first\n# DUP=second\n"
        'JSON=\'{"name": "a=b#c"}\'\n'
        "TEXT='first\nEMBEDDED=private\n# ALSO_EMBEDDED=private\nlast'\n"
        'DOUBLE="first\nNOT_A_KEY=private\nlast"\n'
        "CONTINUED=first\\\nVALUE_ONLY=private\n"
        "# COMMENT=example\\\n# NEXT=example\nFINAL=value # INLINE=literal\n"
    )
    # 为 parameter_inventory_ignores_prose_and_multiline_value_contents 准备 names 场景数据
    names = set(deploy.parse_environment(source.encode(), include_commented=True))
    # 核对 names 满足 parameter_inventory_ignores_prose_and_multiline_value_contents 的预期契约
    assert names == {"OPTIONAL", "EMPTY", "DUP", "JSON", "TEXT", "DOUBLE", "CONTINUED", "COMMENT", "NEXT", "FINAL"}


def test_parameter_diff_uses_configured_symlink_and_pinned_target(tmp_path: Path) -> None:
    """Local checkout templates and default .env paths cannot replace the reviewed target/private file."""
    # 为 parameter_diff_uses_configured_symlink_and_pinned_target 准备 repo 场景数据
    repo = tmp_path / "repo"
    # 为 parameter_diff_uses_configured_symlink_and_pinned_target 准备 template 场景数据
    template = repo / deploy.APP / ".env.example"
    # 调用 template.parent.mkdir 完成 test_parameter_diff_uses_configured_symlink_and_pinned_target 此阶段的边界操作
    template.parent.mkdir(parents=True)
    # 通过 template.write_text 交付 test_parameter_diff_uses_configured_symlink_and_pinned_target 的输出，使调用方或后续步骤取得结果
    template.write_text("# SHARED=example\n# MISSING_Z=\nMISSING_A=example\n")
    # 逐轮处理 此处限定的输入，使 test_parameter_diff_uses_configured_symlink_and_pinned_target 按声明的范围推进
    for args in (
        ["init", "-b", "main"],
        ["add", "."],
        ["-c", "user.name=Deploy test", "-c", "user.email=deploy@example.invalid", "commit", "-m", "target"],
    ):
        # 调用 subprocess.run 完成 test_parameter_diff_uses_configured_symlink_and_pinned_target 此阶段的边界操作
        subprocess.run(
            ["git", "-c", "core.hooksPath=/dev/null", "-C", str(repo), *args], check=True, capture_output=True
        )
    # 为 parameter_diff_uses_configured_symlink_and_pinned_target 准备 revision 场景数据
    revision = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"]).decode().strip()
    # 通过 template.write_text 交付 test_parameter_diff_uses_configured_symlink_and_pinned_target 的输出，使调用方或后续步骤取得结果
    template.write_text("WRONG_CHECKOUT=example\n")
    # 通过 BinOp.write_text 交付 test_parameter_diff_uses_configured_symlink_and_pinned_target 的输出，使调用方或后续步骤取得结果
    (template.parent / ".env").write_text("WRONG_ENVIRONMENT=example\n")
    # 为 parameter_diff_uses_configured_symlink_and_pinned_target 准备 private 场景数据
    private = tmp_path / "actual.env"
    # 为 parameter_diff_uses_configured_symlink_and_pinned_target 准备 original 场景数据
    original = b"SHARED=local-secret\n# EXTRA_Z=private-placeholder\nEXTRA_A=\n"
    # 通过 private.write_bytes 交付 test_parameter_diff_uses_configured_symlink_and_pinned_target 的输出，使调用方或后续步骤取得结果
    private.write_bytes(original)
    # 为 parameter_diff_uses_configured_symlink_and_pinned_target 准备 link 场景数据
    link = tmp_path / "configured.env"
    # 调用 link.symlink_to 完成 test_parameter_diff_uses_configured_symlink_and_pinned_target 此阶段的边界操作
    link.symlink_to(private)
    # 为 parameter_diff_uses_configured_symlink_and_pinned_target 准备 instance 场景数据
    instance = object.__new__(deploy.Deployment)
    # 为 parameter_diff_uses_configured_symlink_and_pinned_target 准备 (instance.repo, instance.revision) 场景数据
    instance.repo, instance.revision = repo, revision
    # 为 parameter_diff_uses_configured_symlink_and_pinned_target 准备 instance.config 场景数据
    instance.config = {"environment_file": str(link)}
    # 为 parameter_diff_uses_configured_symlink_and_pinned_target 准备 difference 场景数据
    difference = instance.environment_parameter_diff()
    # 核对 difference、revision、str、private、deploy.APP 满足 parameter_diff_uses_configured_symlink_and_pinned_target 的预期契约
    assert difference == {
        "file": str(private),
        "template": deploy.APP + "/.env.example",
        "template_commit": revision,
        "environment_sha256": deploy.digest(original),
        "missing": ["MISSING_A", "MISSING_Z"],
        "extra": ["EXTRA_A", "EXTRA_Z"],
    }
    # 核对 original、link.is_symlink、private.read_bytes 满足 parameter_diff_uses_configured_symlink_and_pinned_target 的预期契约
    assert private.read_bytes() == original and link.is_symlink()


# These cases are also compared with real systemd 249/255 in isolated cloud containers.
SYSTEMD_CASES = [
    ("simple", "KEY=value\n", {"KEY": "value"}),
    ("empty", "KEY=\nEMPTY=", {"KEY": "", "EMPTY": ""}),
    ("spaces", "  KEY \t=   some value \t\n", {"KEY": "some value"}),
    ("duplicate", "KEY=old\nKEY=new\n", {"KEY": "new"}),
    ("comments", "# ignored\n ; ignored\nKEY=value\n", {"KEY": "value"}),
    ("continued_comment", "# ignore\\\nHIDDEN=value\nKEY=ok\n", {"KEY": "ok"}),
    ("single_backslash", "KEY='fixture\\secret\\n'\n", {"KEY": r"fixture\secret\n"}),
    ("single_json", 'KEY=\'["a\\"b","c\\\\d"]\'\n', {"KEY": r'["a\"b","c\\d"]'}),
    ("double_json", 'KEY="{\\"key\\":\\"value\\"}"\n', {"KEY": '{"key":"value"}'}),
    ("unquoted_json", 'KEY={"key":"value"}\n', {"KEY": '{"key":"value"}'}),
    ("double_special", 'KEY="a\\\\b\\"c\\$d\\`e"\n', {"KEY": 'a\\b"c$d`e'}),
    ("double_unknown", 'KEY="a\\q\\n\\t\\r\\u0041"\n', {"KEY": r"a\q\n\t\r\u0041"}),
    ("double_single_quote", 'KEY="a\\\'b"\n', {"KEY": "a\\'b"}),
    ("unquoted_escape", "KEY=back\\slash\n", {"KEY": "backslash"}),
    ("unquoted_spaces", "KEY=\\ value\\ \n", {"KEY": " value "}),
    ("unquoted_quote", 'KEY=\\"quoted\\"\n', {"KEY": '"quoted"'}),
    ("single_spaces", "KEY=' value '\n", {"KEY": " value "}),
    ("double_spaces", 'KEY=" value "\n', {"KEY": " value "}),
    ("single_multiline", "KEY='first\nsecond'\n", {"KEY": "first\nsecond"}),
    ("double_multiline", 'KEY="first\nsecond"\n', {"KEY": "first\nsecond"}),
    ("unquoted_continuation", "KEY=first\\\nsecond\n", {"KEY": "firstsecond"}),
    ("double_continuation", 'KEY="first\\\nsecond"\n', {"KEY": "firstsecond"}),
    ("single_continuation_literal", "KEY='first\\\nsecond'\n", {"KEY": "first\\\nsecond"}),
    ("literal_dollar", "KEY=${OTHER}-$OTHER\n", {"KEY": "${OTHER}-$OTHER"}),
    ("literal_substitution", "KEY=$(echo fixture) `echo fixture`\n", {"KEY": "$(echo fixture) `echo fixture`"}),
    ("inline_comment_literal", "KEY=value # literal;still literal\n", {"KEY": "value # literal;still literal"}),
    ("adjacent_quotes", "KEY='first' \"second\"suffix\n", {"KEY": "firstsecondsuffix"}),
    ("quoted_empty", "KEY=''\nOTHER=\"\"\n", {"KEY": "", "OTHER": ""}),
    ("crlf", "KEY=value\r\nOTHER='ok'\r\n", {"KEY": "value", "OTHER": "ok"}),
    ("quoted_crlf", "KEY='first\r\nsecond'\r\n", {"KEY": "first\r\nsecond"}),
    ("unicode", "KEY='中文\\n🙂'\n", {"KEY": "中文\\n🙂"}),
    ("unicode_line_separator", "KEY=first\u2028second\n", {"KEY": "first\u2028second"}),
    ("escaped_trailing_space", "KEY=value\\  \n", {"KEY": "value "}),
    ("escaped_eof_space", "KEY=value\\ ", {"KEY": "value "}),
    ("no_final_newline", "KEY='complete'", {"KEY": "complete"}),
]


@pytest.mark.parametrize("_name,source,expected", SYSTEMD_CASES, ids=[case[0] for case in SYSTEMD_CASES])
def test_systemd_environment_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, _name: str, source: str, expected: dict[str, str]
) -> None:
    """Credentials/JSON have exactly the value that a service receives, without rewriting the file."""
    # Preserve raw CRLF bytes so universal-newline conversion cannot hide a regression.
    path = tmp_path / "runtime.env"
    # 为 systemd_environment_values 准备 original 场景数据
    original = source.encode()
    # 通过 path.write_bytes 交付 test_systemd_environment_values 的输出，使调用方或后续步骤取得结果
    path.write_bytes(original)
    # Baseline cases use the user's systemd 249; the changed 254+ rule has its own matrix below.
    monkeypatch.setattr(deploy, "systemctl", lambda *_: b"249.11-0ubuntu3.22\n")
    # 核对 expected、deploy.read_environment、path 满足 systemd_environment_values 的预期契约
    assert deploy.read_environment(path) == expected
    # 核对 original、path.read_bytes 满足 systemd_environment_values 的预期契约
    assert path.read_bytes() == original


@pytest.mark.parametrize(
    "manager,legacy", [("249.11-0ubuntu3.22", True), ("253", True), ("254", False), ("255.4-1ubuntu8", False)]
)
def test_comment_continuation_uses_running_manager(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, manager: str, legacy: bool
) -> None:
    """Identical bytes must match the running service manager on both Ubuntu releases."""
    # The installed binary version can differ after package upgrades; query the running manager.
    path = tmp_path / "runtime.env"
    # 通过 path.write_text 交付 test_comment_continuation_uses_running_manager 的输出，使调用方或后续步骤取得结果
    path.write_text("# ignored\\\nKEY=following\n")

    def systemctl(*args: str) -> bytes:
        """Expose only the public manager version for this fixture."""
        # 核对 args 满足 systemctl 的预期契约
        assert args == ("show", "--property=Version", "--value")
        # 将 manager.encode 交还调用方，作为 systemctl 的处理结果
        return manager.encode()

    # 为 comment_continuation_uses_running_manager 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "systemctl", systemctl)
    # 核对 deploy.read_environment、path、legacy 满足 comment_continuation_uses_running_manager 的预期契约
    assert deploy.read_environment(path) == ({} if legacy else {"KEY": "following"})


def test_unknown_comment_semantics_fail_without_guessing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An unknown manager cannot silently include or drop a following credential."""
    # Only ambiguous comment continuation requires the version probe.
    path = tmp_path / "runtime.env"
    # 通过 path.write_text 交付 test_unknown_comment_semantics_fail_without_guessing 的输出，使调用方或后续步骤取得结果
    path.write_text("# ignored\\\nKEY=fixture-secret\n")
    # 为 unknown_comment_semantics_fail_without_guessing 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "systemctl", lambda *_: b"unknown")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 unknown_comment_semantics_fail_without_guessing 通过
    with pytest.raises(deploy.DeploymentError, match="comment-continuation semantics"):
        # 调用 deploy.read_environment 完成 test_unknown_comment_semantics_fail_without_guessing 此阶段的边界操作
        deploy.read_environment(path)


@pytest.mark.parametrize(
    "source",
    [
        b"export KEY=fixture\n",
        b"BAD-KEY=fixture\n",
        b"KEY='fixture",
        b'KEY="fixture',
        b"KEY=fixture\\",
        b'KEY="fixture\\',
        b"missing-equals\n",
        b"KEY=fixture\x00\n",
        b"KEY=\xff\n",
        b"\xef\xbb\xbfKEY=fixture\n",
    ],
)
def test_malformed_environment_never_leaks_values(tmp_path: Path, source: bytes) -> None:
    """Incomplete or invalid assignments fail safely instead of guessing a credential's value."""
    # Errors may identify a line and syntax class, never the original private value.
    path = tmp_path / "runtime.env"
    # 通过 path.write_bytes 交付 test_malformed_environment_never_leaks_values 的输出，使调用方或后续步骤取得结果
    path.write_bytes(source)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 malformed_environment_never_leaks_values 通过
    with pytest.raises(deploy.DeploymentError) as error:
        # 调用 deploy.read_environment 完成 test_malformed_environment_never_leaks_values 此阶段的边界操作
        deploy.read_environment(path)
    # 核对 str、error.value 满足 malformed_environment_never_leaks_values 的预期契约
    assert "fixture" not in str(error.value)
    # 核对 source、path.read_bytes 满足 malformed_environment_never_leaks_values 的预期契约
    assert path.read_bytes() == source


def test_environment_loading_never_executes_or_expands(tmp_path: Path) -> None:
    """Shell-looking input remains literal even when it could create a marker or reference a secret."""
    # An actual absent marker proves that the loader did not source or eval the file.
    marker = tmp_path / "must-not-exist"
    # 为 environment_loading_never_executes_or_expands 准备 value 场景数据
    value = f"$(touch {marker}) ${{HOME}} `touch {marker}`"
    # 为 environment_loading_never_executes_or_expands 准备 path 场景数据
    path = tmp_path / "runtime.env"
    # 通过 path.write_text 交付 test_environment_loading_never_executes_or_expands 的输出，使调用方或后续步骤取得结果
    path.write_text("KEY=" + value + "\n")
    # 核对 value、deploy.read_environment、path 满足 environment_loading_never_executes_or_expands 的预期契约
    assert deploy.read_environment(path)["KEY"] == value
    # 核对 marker.exists 满足 environment_loading_never_executes_or_expands 的预期契约
    assert not marker.exists()


def test_application_commands_receive_same_values_as_services(tmp_path: Path) -> None:
    """Bootstrap and health checks must receive the parsed service environment, including escaped passwords."""
    # Bypass unrelated deployment initialization to verify the environment used by app subprocesses.
    path = tmp_path / "runtime.env"
    # 通过 path.write_text 交付 test_application_commands_receive_same_values_as_services 的输出，使调用方或后续步骤取得结果
    path.write_text('MYSQL_PASSWORD="fixture\\\\pass\\$word"\nJSON=\'{"key":"a\\\\b"}\'\n')
    # 为 application_commands_receive_same_values_as_services 准备 instance 场景数据
    instance = object.__new__(deploy.Deployment)
    # 为 application_commands_receive_same_values_as_services 准备 instance.config 场景数据
    instance.config = {"environment_file": str(path)}
    # 为 application_commands_receive_same_values_as_services 准备 child 场景数据
    child = subprocess.run(
        ["/usr/bin/env", "-0"], env=instance.application_env(), capture_output=True, check=True
    ).stdout.split(b"\0")
    # 核对 child 满足 application_commands_receive_same_values_as_services 的预期契约
    assert b"MYSQL_PASSWORD=fixture\\pass$word" in child
    # 核对 child 满足 application_commands_receive_same_values_as_services 的预期契约
    assert b'JSON={"key":"a\\\\b"}' in child


@pytest.mark.parametrize("language,marker", [("zh", "正常升级"), ("en", "normal upgrade")])
@pytest.mark.parametrize("arguments", [["--help"], ["init", "--help"], ["--lang", "LANG", "--help"]])
def test_standalone_help_is_localized_offline(tmp_path: Path, language: str, marker: str, arguments: list[str]) -> None:
    """The copied entry supports both languages without a repository, runner or network access."""
    # Invoke outside Git; each supported flag position must stay in the offline help path.
    entry = Path(__file__).resolve().parents[3] / "deploy.sh"
    # 按此处筛选与映射规则准备 flags，限定后续处理的数据范围
    flags = [language if value == "LANG" else value for value in arguments]
    # 依据 flags 区分处理路径，保证 test_standalone_help_is_localized_offline 只执行适用分支
    if "--lang" not in flags:
        # 推进 flags 的累计状态，让后续判定包含本轮处理结果
        flags += ["--lang", language]
    # 保留 result 的实际执行结果，供 standalone_help_is_localized_offline 核对行为
    result = subprocess.run(["bash", str(entry), *flags], cwd=tmp_path, capture_output=True, text=True, check=True)
    # 核对 marker、result.stdout 满足 standalone_help_is_localized_offline 的预期契约
    assert marker in result.stdout
    # 核对 result.stdout 满足 standalone_help_is_localized_offline 的预期契约
    assert "--lang zh|en" in result.stdout
    # 依据 language 区分处理路径，保证 test_standalone_help_is_localized_offline 只执行适用分支
    if language == "en":
        # 核对 result.stdout.isascii 满足 standalone_help_is_localized_offline 的预期契约
        assert result.stdout.isascii()


def test_invalid_language_stops_before_git(tmp_path: Path) -> None:
    """A misspelled language cannot silently select another interaction language or start fetching."""
    # An absent repository makes accidental Git access distinguishable from argument rejection.
    entry = Path(__file__).resolve().parents[3] / "deploy.sh"
    # 保留 result 的实际执行结果，供 invalid_language_stops_before_git 核对行为
    result = subprocess.run(
        ["bash", str(entry), "init", "--repo", str(tmp_path), "--fetch", "--lang", "fr"],
        capture_output=True,
        text=True,
        check=False,
    )
    # 核对 result.returncode、result.stderr 满足 invalid_language_stops_before_git 的预期契约
    assert result.returncode == 2 and "invalid choice" in result.stderr
    # 核对 result.stderr 满足 invalid_language_stops_before_git 的预期契约
    assert "Git read/fetch failed" not in result.stderr
