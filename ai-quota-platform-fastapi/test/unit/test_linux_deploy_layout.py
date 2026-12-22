"""Real static publication ACL, HTTP and path-integrity regressions."""

# 装配 BaseHTTPRequestHandler, ThreadingHTTPServer 依赖，使 test_linux_deploy_layout 使用标准接口完成其职责
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# 装配 os 依赖，使 test_linux_deploy_layout 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_linux_deploy_layout 使用标准接口完成其职责
from pathlib import Path

# 装配 pwd 依赖，使 test_linux_deploy_layout 使用标准接口完成其职责
import pwd

# 装配 struct 依赖，使 test_linux_deploy_layout 使用标准接口完成其职责
import struct

# 装配 sys 依赖，使 test_linux_deploy_layout 使用标准接口完成其职责
import sys

# 装配 TemporaryDirectory 依赖，使 test_linux_deploy_layout 使用标准接口完成其职责
from tempfile import TemporaryDirectory

# 装配 threading 依赖，使 test_linux_deploy_layout 使用标准接口完成其职责
import threading

# 装配 pytest 依赖，使 test_linux_deploy_layout 使用标准接口完成其职责
import pytest

# 装配 deploy 依赖，使 test_linux_deploy_layout 使用标准接口完成其职责
from tools import linux_deploy as deploy


def _mapped_acl_reader(owner_uid: int) -> int:
    """Use a real mapped POSIX ACL principal in native and user-namespace tests."""
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 _mapped_acl_reader 准备 rows 场景数据
        rows = Path("/proc/self/uid_map").read_text().splitlines()
    # 捕获此处列出的异常，按该分支的规则处理失败
    except FileNotFoundError:
        # 将 此分支约定的值 交还调用方，作为 _mapped_acl_reader 的处理结果
        return 65534
    # 按此处筛选与映射规则准备 ranges，限定后续处理的数据范围
    ranges = [(int(parts[0]), int(parts[2])) for row in rows if (parts := row.split())]
    # 根据 owner_uid、any、start、ranges、count 识别可提前完成的路径，避免继续执行后续步骤
    if owner_uid != 65534 and any(start <= 65534 < start + count for start, count in ranges):
        # 将 此分支约定的值 交还调用方，作为 _mapped_acl_reader 的处理结果
        return 65534
    # 逐轮处理 ranges，使 _mapped_acl_reader 按声明的范围推进
    for start, count in ranges:
        # 为 _mapped_acl_reader 准备 candidate 场景数据
        candidate = start + int(start == owner_uid)
        # 根据 candidate、start、count 识别可提前完成的路径，避免继续执行后续步骤
        if candidate < start + count:
            # 将 candidate 交还调用方，作为 _mapped_acl_reader 的处理结果
            return candidate
    # A single-UID namespace can still prove real named-entry inheritance and
    # exact ACL/layout preservation. It cannot prove access by a different UID.
    assert any(start <= owner_uid < start + count for start, count in ranges)
    # 将 owner_uid 交还调用方，作为 _mapped_acl_reader 的处理结果
    return owner_uid


@pytest.fixture
def acl_tmp_path(tmp_path: Path):
    """Use an explicitly selected ACL-capable filesystem for this fixture only."""
    # 读取 parent 的环境覆盖值，使部署或测试参数由调用环境明确选择
    parent = os.environ.get("BUSTOKEN_TEST_ACL_TMPDIR")
    # 依据 parent 区分处理路径，保证 acl_tmp_path 只执行适用分支
    if parent is None:
        # 向调用方逐项交付 tmp_path
        yield tmp_path
        # 在 acl_tmp_path 此路径结束处理，避免落入后续不适用的操作
        return
    # 为 acl_tmp_path 准备 root 场景数据
    root = Path(parent)
    # 用 root.is_absolute、root.is_dir 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not root.is_absolute() or not root.is_dir():
        # 终止 acl_tmp_path 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("BUSTOKEN_TEST_ACL_TMPDIR must be an existing absolute directory")
    # 把资源使用限定在 TemporaryDirectory(prefix='bustoken-acl-', dir=ro… 内，退出时交还上下文管理器收尾
    with TemporaryDirectory(prefix="bustoken-acl-", dir=root) as temporary:
        # 向调用方逐项交付 Path(temporary)
        yield Path(temporary)


def test_new_frontend_files_follow_named_acl_without_changing_original_roots(acl_tmp_path: Path) -> None:
    """Manual deployments can grant the static reader access without a default ACL."""
    # 为 new_frontend_files_follow_named_acl_without_changing_original_roots 准备 (source, destination) 场景数据
    source, destination = acl_tmp_path / "build", acl_tmp_path / "live"
    # 调用 BinOp.mkdir 完成 test_new_frontend_files_follow_named_acl_without_changing_original_roots 此阶段的边界操作
    (source / "assets").mkdir(parents=True)
    # 通过 BinOp.write_text 交付 test_new_frontend_files_follow_named_acl_without_changing_original_roots 的输出，使调用方或后续步骤取得结果
    (source / "assets" / "new.js").write_text("new bundle")
    # 通过 BinOp.write_text 交付 test_new_frontend_files_follow_named_acl_without_changing_original_roots 的输出，使调用方或后续步骤取得结果
    (source / "index.html").write_text("new index")
    # 调用 destination.mkdir 完成 test_new_frontend_files_follow_named_acl_without_changing_original_roots 此阶段的边界操作
    destination.mkdir()
    # 为 new_frontend_files_follow_named_acl_without_changing_original_roots 准备 index 场景数据
    index = destination / "index.html"
    # 通过 index.write_text 交付 test_new_frontend_files_follow_named_acl_without_changing_original_roots 的输出，使调用方或后续步骤取得结果
    index.write_text("old index")

    # 为 new_frontend_files_follow_named_acl_without_changing_original_roots 准备 reader_uid 场景数据
    reader_uid = _mapped_acl_reader(destination.stat().st_uid)

    # 定义函数 acl，接收 owner, reader
    def acl(owner: int, reader: int) -> bytes:
        # 为 acl 准备 rows 场景数据
        rows = [
            (1, owner, 0xFFFFFFFF),
            (2, reader, reader_uid),
            (4, 0, 0xFFFFFFFF),
            (16, reader, 0xFFFFFFFF),
            (32, 0, 0xFFFFFFFF),
        ]
        # 将 struct.pack、Constant.join、row、rows 交还调用方，作为 acl 的处理结果
        return struct.pack("<I", 2) + b"".join(struct.pack("<HHI", *row) for row in rows)

    # 调用 os.setxattr 完成 test_new_frontend_files_follow_named_acl_without_changing_original_roots 此阶段的边界操作
    os.setxattr(destination, "system.posix_acl_access", acl(7, 5))
    # 调用 os.setxattr 完成 test_new_frontend_files_follow_named_acl_without_changing_original_roots 此阶段的边界操作
    os.setxattr(index, "system.posix_acl_access", acl(6, 4))
    # 为 new_frontend_files_follow_named_acl_without_changing_original_roots 准备 before 场景数据
    before = deploy.path_layout(destination)
    # 为 new_frontend_files_follow_named_acl_without_changing_original_roots 准备 index_inode 场景数据
    index_inode = index.stat().st_ino
    # 调用 deploy.publish_frontend 完成 test_new_frontend_files_follow_named_acl_without_changing_original_roots 此阶段的边界操作
    deploy.publish_frontend(source, destination)
    # 调用 deploy.verify_layout 完成 test_new_frontend_files_follow_named_acl_without_changing_original_roots 此阶段的边界操作
    deploy.verify_layout(before)
    # 核对 index.stat(…).st_ino、index_inode、index.stat 满足 new_frontend_files_follow_named_acl_without_changing_original_r…
    assert index.stat().st_ino == index_inode
    # 核对 os.getxattr、acl、destination 满足 new_frontend_files_follow_named_acl_without_changing_original_roots 的预期契约
    assert os.getxattr(destination / "assets", "system.posix_acl_access") == acl(7, 5)
    # 核对 os.getxattr、acl、destination 满足 new_frontend_files_follow_named_acl_without_changing_original_roots 的预期契约
    assert os.getxattr(destination / "assets/new.js", "system.posix_acl_access") == acl(6, 4)
    # 核对 os.getxattr、index、acl 满足 new_frontend_files_follow_named_acl_without_changing_original_roots 的预期契约
    assert os.getxattr(index, "system.posix_acl_access") == acl(6, 4)


@pytest.mark.parametrize("status", [200, 403])
def test_frontend_http_acceptance_uses_local_host_and_rejects_403(tmp_path, status: int) -> None:
    """Readable files alone do not prove that the existing web server serves the homepage."""
    # 为 frontend_http_acceptance_uses_local_host_and_rejects_403 准备 instance 场景数据
    instance = object.__new__(deploy.Deployment)
    # 为 frontend_http_acceptance_uses_local_host_and_rejects_403 准备 root 场景数据
    root = tmp_path / "static"
    # 调用 root.mkdir 完成 test_frontend_http_acceptance_uses_local_host_and_rejects_403 此阶段的边界操作
    root.mkdir()
    # 通过 BinOp.write_text 交付 test_frontend_http_acceptance_uses_local_host_and_rejects_403 的输出，使调用方或后续步骤取得结果
    (root / "index.html").write_text("fixture")
    # 为 frontend_http_acceptance_uses_local_host_and_rejects_403 准备 instance.user 场景数据
    instance.user = pwd.getpwuid(os.getuid()).pw_name
    # 为 frontend_http_acceptance_uses_local_host_and_rejects_403 准备 environment 场景数据
    environment = tmp_path / "runtime.env"
    # 通过 environment.write_text 交付 test_frontend_http_acceptance_uses_local_host_and_rejects_403 的输出，使调用方或后续步骤取得结果
    environment.write_text("")
    # 调用 environment.chmod 完成 test_frontend_http_acceptance_uses_local_host_and_rejects_403 此阶段的边界操作
    environment.chmod(0o600)
    # 为 frontend_http_acceptance_uses_local_host_and_rejects_403 准备 instance.config 场景数据
    instance.config = {
        "frontend_dist": str(root),
        "python": sys.executable,
        "frontend_user": instance.user,
        "environment_file": str(environment),
    }
    # 为 test_frontend_http_acceptance_uses_local_host_and_rejects_403 绑定 instance.state 回调，使后续调用复用同一处理规则
    instance.state = lambda: {}
    # 为 frontend_http_acceptance_uses_local_host_and_rejects_403 准备 instance.run_dir 场景数据
    instance.run_dir = None
    # 为 frontend_http_acceptance_uses_local_host_and_rejects_403 准备 instance.log 场景数据
    instance.log = None
    # 为 frontend_http_acceptance_uses_local_host_and_rejects_403 准备 hosts 场景数据
    hosts = []

    # 定义 Handler，集中描述该类型的数据与行为
    class Handler(BaseHTTPRequestHandler):
        # 定义函数 do_GET，接收 self
        def do_GET(self) -> None:
            # 通过 hosts.append 维护 do_GET 的阶段集合，使后续成员处理基于最新状态
            hosts.append(self.headers["Host"])
            # 调用 self.send_response 完成 do_GET 此阶段的边界操作
            self.send_response(status)
            # 调用 self.end_headers 完成 do_GET 此阶段的边界操作
            self.end_headers()

        # 定义函数 log_message，接收 self
        def log_message(self, *_args) -> None:
            # 此分支无需额外操作，保留合法的空语句体
            pass

    # 为 frontend_http_acceptance_uses_local_host_and_rejects_403 准备 server 场景数据
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    # 保存 thread 的本次读取快照，后续校验以同一份输入为准
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    # 调用 thread.start 完成 test_frontend_http_acceptance_uses_local_host_and_rejects_403 此阶段的边界操作
    thread.start()
    # 为 frontend_http_acceptance_uses_local_host_and_rejects_403 准备 host 场景数据
    host = f"layout-test.example.invalid:{server.server_port}"
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 依据 status 区分处理路径，保证 test_frontend_http_acceptance_uses_local_host_and_rejects_403 只执行适用分支
        if status == 403:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 frontend_http_acceptance_uses_local_host_and_rejects_403 通过
            with pytest.raises(deploy.DeploymentError, match="Frontend HTTP probe returned 403"):
                # 调用 instance.verify_frontend 完成 test_frontend_http_acceptance_uses_local_host_and_rejects_403 此阶段的边界操作
                instance.verify_frontend(url=f"http://{host}/")
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 调用 instance.verify_frontend 完成 test_frontend_http_acceptance_uses_local_host_and_rejects_403 此阶段的边界操作
            instance.verify_frontend(url=f"http://{host}/")
        # 核对 hosts、host 满足 frontend_http_acceptance_uses_local_host_and_rejects_403 的预期契约
        assert hosts == [host]
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 server.shutdown 的资源收尾，避免 test_frontend_http_acceptance_uses_local_host_and_rejects_403 结束后继续占用该资源
        server.shutdown()
        # 调用 server.server_close 完成 test_frontend_http_acceptance_uses_local_host_and_rejects_403 此阶段的边界操作
        server.server_close()
        # 调用 thread.join 完成 test_frontend_http_acceptance_uses_local_host_and_rejects_403 此阶段的边界操作
        thread.join()


def test_layout_guard_detects_permission_or_link_drift(tmp_path: Path) -> None:
    """Permissions are part of the original deployment contract, not a post-upgrade workaround."""
    # 为 layout_guard_detects_permission_or_link_drift 准备 physical 场景数据
    physical = tmp_path / "physical"
    # 调用 physical.mkdir 完成 test_layout_guard_detects_permission_or_link_drift 此阶段的边界操作
    physical.mkdir(mode=0o750)
    # 为 layout_guard_detects_permission_or_link_drift 准备 link 场景数据
    link = tmp_path / "configured"
    # 调用 link.symlink_to 完成 test_layout_guard_detects_permission_or_link_drift 此阶段的边界操作
    link.symlink_to(physical.name, target_is_directory=True)
    # 为 layout_guard_detects_permission_or_link_drift 准备 layout 场景数据
    layout = deploy.path_layout(link)
    # 调用 physical.chmod 完成 test_layout_guard_detects_permission_or_link_drift 此阶段的边界操作
    physical.chmod(0o755)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 layout_guard_detects_permission_or_link_drift 通过
    with pytest.raises(deploy.DeploymentError, match="permissions"):
        # 调用 deploy.verify_layout 完成 test_layout_guard_detects_permission_or_link_drift 此阶段的边界操作
        deploy.verify_layout(layout)


# 验证 frontend_rejects_secret_removal_or_overwrite_before_any_file_write 场景，使用独立测试输入和断言
@pytest.mark.parametrize("name", ["private.key", "nested/client.pem", ".env.production", "nested/credentials"])
@pytest.mark.parametrize("incoming_collision", [False, True])
def test_frontend_rejects_secret_removal_or_overwrite_before_any_file_write(tmp_path, name, incoming_collision):
    # 为 frontend_rejects_secret_removal_or_overwrite_before_any_file_write 准备 (source, live) 场景数据
    source, live = tmp_path / "build", tmp_path / "live"
    # 调用 source.mkdir 完成 test_frontend_rejects_secret_removal_or_overwrite_before_any_file_write 此阶段的边界操作
    source.mkdir()
    # 调用 live.mkdir 完成 test_frontend_rejects_secret_removal_or_overwrite_before_any_file_write 此阶段的边界操作
    live.mkdir()
    # 通过 BinOp.write_text 交付 test_frontend_rejects_secret_removal_or_overwrite_before_any_file_write 的输出，使调用方或后续步骤取得结果
    (source / "index.html").write_text("new")
    # 通过 BinOp.write_text 交付 test_frontend_rejects_secret_removal_or_overwrite_before_any_file_write 的输出，使调用方或后续步骤取得结果
    (live / "index.html").write_text("old")
    # 为 frontend_rejects_secret_removal_or_overwrite_before_any_file_write 准备 secret 场景数据
    secret = live / name
    # 调用 secret.parent.mkdir 完成 test_frontend_rejects_secret_removal_or_overwrite_before_any_file_write 此阶段的边界操作
    secret.parent.mkdir(parents=True, exist_ok=True)
    # 通过 secret.write_bytes 交付 test_frontend_rejects_secret_removal_or_overwrite_before_any_file_write 的输出，使调用方或后续步骤取得结果
    secret.write_bytes(b"synthetic-private-material")
    # 调用 secret.chmod 完成 test_frontend_rejects_secret_removal_or_overwrite_before_any_file_write 此阶段的边界操作
    secret.chmod(0o600)
    # 为 frontend_rejects_secret_removal_or_overwrite_before_any_file_write 准备 before 场景数据
    before = secret.stat()
    # 依据 incoming_collision 区分处理路径，保证 test_frontend_rejects_secret_removal_or_overwrite_before_any_file_write 只执行适用分支
    if incoming_collision:
        # 为 frontend_rejects_secret_removal_or_overwrite_before_any_file_write 准备 collision 场景数据
        collision = source / name
        # 调用 collision.parent.mkdir 完成 test_frontend_rejects_secret_removal_or_overwrite_before_any_file_write 此阶段的边界操作
        collision.parent.mkdir(parents=True, exist_ok=True)
        # 通过 collision.write_text 交付 test_frontend_rejects_secret_removal_or_overwrite_before_any_file_write 的输出，使调用方或后…
        collision.write_text("overwriting-build-output")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 frontend_rejects_secret_removal_or_overwrite_before_any_file_write 通过
    with pytest.raises(deploy.DeploymentError, match="Private/certificate"):
        # 调用 deploy.publish_frontend 完成 test_frontend_rejects_secret_removal_or_overwrite_before_any_file_write 此阶段的边界操作
        deploy.publish_frontend(source, live)
    # 核对 secret.read_bytes 满足 frontend_rejects_secret_removal_or_overwrite_before_any_file_write 的预期契约
    assert secret.read_bytes() == b"synthetic-private-material"
    # 核对 secret.stat(…).st_ino、before.st_ino、secret.stat(…).st_mode、befor… 满足 frontend_rejects_secret_removal_or_overwr…
    assert secret.stat().st_ino == before.st_ino and secret.stat().st_mode == before.st_mode
    # 核对 BinOp.read_text、live 满足 frontend_rejects_secret_removal_or_overwrite_before_any_file_write 的预期契约
    assert (live / "index.html").read_text() == "old"


# 验证 publication_rechecks_explicit_extensionless_material_before_overwrite 场景，使用独立测试输入和断言
@pytest.mark.parametrize("reference", ["SECRET_FILE", "REQUESTS_CA_BUNDLE"])
@pytest.mark.parametrize("linked", [False, True])
def test_publication_rechecks_explicit_extensionless_material_before_overwrite(tmp_path, reference, linked):
    # 为 publication_rechecks_explicit_extensionless_material_before_overwrite 准备 repo 场景数据
    repo = tmp_path / "repo"
    # 为 publication_rechecks_explicit_extensionless_material_before_overwrite 准备 app 场景数据
    app = repo / deploy.APP
    # 为 publication_rechecks_explicit_extensionless_material_before_overwrite 准备 live 场景数据
    live = app / "frontend/dist"
    # 调用 live.mkdir 完成 test_publication_rechecks_explicit_extensionless_material_before_overwrite 此阶段的边界操作
    live.mkdir(parents=True)
    # 为 publication_rechecks_explicit_extensionless_material_before_overwrite 准备 secret 场景数据
    secret = live / "opaque"
    # 通过 secret.write_bytes 交付 test_publication_rechecks_explicit_extensionless_material_before_overwrite 的输出，使调用方或后续步骤…
    secret.write_bytes(b"synthetic-extensionless-material")
    # 通过 BinOp.write_text 交付 test_publication_rechecks_explicit_extensionless_material_before_overwrite 的输出，使调用方或后续步骤取得…
    (live / "index.html").write_text("old")
    # 为 publication_rechecks_explicit_extensionless_material_before_overwrite 准备 selected 场景数据
    selected = app / "selected-material"
    # 依据 linked 区分处理路径，保证 test_publication_rechecks_explicit_extensionless_material_before_overwrite 只执行适用分支
    if linked:
        # 调用 selected.symlink_to 完成 test_publication_rechecks_explicit_extensionless_material_before_overwrite 此阶段的边界操作
        selected.symlink_to(secret)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 为 publication_rechecks_explicit_extensionless_material_before_overwrite 准备 selected 场景数据
        selected = secret
    # 为 publication_rechecks_explicit_extensionless_material_before_overwrite 准备 environment 场景数据
    environment = app / ".env"
    # 通过 environment.write_text 交付 test_publication_rechecks_explicit_extensionless_material_before_overwrite 的输出，使调用方或…
    environment.write_text(reference + "=" + str(selected) + "\n")
    # 为 publication_rechecks_explicit_extensionless_material_before_overwrite 准备 source 场景数据
    source = tmp_path / "build"
    # 调用 source.mkdir 完成 test_publication_rechecks_explicit_extensionless_material_before_overwrite 此阶段的边界操作
    source.mkdir()
    # 通过 BinOp.write_text 交付 test_publication_rechecks_explicit_extensionless_material_before_overwrite 的输出，使调用方或后续步骤取得…
    (source / "opaque").write_text("incoming overwrite")
    # 通过 BinOp.write_text 交付 test_publication_rechecks_explicit_extensionless_material_before_overwrite 的输出，使调用方或后续步骤取得…
    (source / "index.html").write_text("new")
    # 为 publication_rechecks_explicit_extensionless_material_before_overwrite 准备 config 场景数据
    config = {
        "environment_file": str(environment),
        "mysql_defaults_file": str(tmp_path / "mysql.cnf"),
        "venv": str(app / "venv"),
        "frontend_dist": str(live),
    }
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 publication_rechecks_explicit_extensionless_material_before_overwrite 通过
    with pytest.raises(deploy.DeploymentError, match="overlaps"):
        # 调用 deploy.publication_boundaries 完成 test_publication_rechecks_explicit_extensionless_material_before_overwrit…
        deploy.publication_boundaries(config, repo)
    # 为 publication_rechecks_explicit_extensionless_material_before_overwrite 准备 instance 场景数据
    instance = object.__new__(deploy.Deployment)
    # 为 publication_rechecks_explicit_extensionless_material_before_overwrite 准备 (instance.config, instance.repo, insta…
    instance.config, instance.repo, instance.config_path = config, repo, None
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 publication_rechecks_explicit_extensionless_material_before_overwrite 通过
    with pytest.raises(deploy.DeploymentError, match="overlaps"):
        # 调用 instance.publish_artifact 完成 test_publication_rechecks_explicit_extensionless_material_before_overwrite 此阶…
        instance.publish_artifact("frontend_dist", str(source))
    # 核对 secret.read_bytes 满足 publication_rechecks_explicit_extensionless_material_before_overwrite 的预期契约
    assert secret.read_bytes() == b"synthetic-extensionless-material"
    # 核对 BinOp.read_text、live 满足 publication_rechecks_explicit_extensionless_material_before_overwrite 的预期契约
    assert (live / "index.html").read_text() == "old"
    # 依据 linked 区分处理路径，保证 test_publication_rechecks_explicit_extensionless_material_before_overwrite 只执行适用分支
    if linked:
        # 核对 selected.is_symlink 满足 publication_rechecks_explicit_extensionless_material_before_overwrite 的预期契约
        assert selected.is_symlink()


# 验证 public_dependency_certificate_in_venv_is_not_private_material 场景，使用独立测试输入和断言
def test_public_dependency_certificate_in_venv_is_not_private_material(tmp_path):
    # 为 public_dependency_certificate_in_venv_is_not_private_material 准备 app 场景数据
    app = tmp_path / "repo" / deploy.APP
    # 为 public_dependency_certificate_in_venv_is_not_private_material 准备 environment 场景数据
    environment = app / ".env"
    # 为 public_dependency_certificate_in_venv_is_not_private_material 准备 certificate 场景数据
    certificate = app / "venv/lib/site-packages/certifi/cacert.pem"
    # 调用 certificate.parent.mkdir 完成 test_public_dependency_certificate_in_venv_is_not_private_material 此阶段的边界操作
    certificate.parent.mkdir(parents=True)
    # 通过 certificate.write_text 交付 test_public_dependency_certificate_in_venv_is_not_private_material 的输出，使调用方或后续步骤取得结果
    certificate.write_text("public dependency trust bundle fixture")
    # 通过 environment.write_text 交付 test_public_dependency_certificate_in_venv_is_not_private_material 的输出，使调用方或后续步骤取得结果
    environment.write_text("")
    # 为 public_dependency_certificate_in_venv_is_not_private_material 准备 config 场景数据
    config = {
        "environment_file": str(environment),
        "mysql_defaults_file": str(tmp_path / "mysql.cnf"),
        "venv": str(app / "venv"),
        "frontend_dist": str(app / "frontend/dist"),
    }
    # 调用 deploy.publication_boundaries 完成 test_public_dependency_certificate_in_venv_is_not_private_material 此阶段的边界操作
    deploy.publication_boundaries(config, app.parent)
    # 核对 certificate.exists 满足 public_dependency_certificate_in_venv_is_not_private_material 的预期契约
    assert certificate.exists()
