"""Deployment can build the adapter without relaxing source or runtime hash checks."""

import hashlib
from pathlib import Path
from types import SimpleNamespace

import pytest

from tools import linux_deploy as deploy
from tools import prepare_runtime_wheels as wheels


def test_only_adapter_uses_source_and_both_install_stages_use_verified_wheels(tmp_path, monkeypatch):
    destination = tmp_path / "wheels"
    runtime = wheels._read_lock("requirements.txt")
    adapter = wheels._locked(runtime, "pyvips")
    calls = []

    def fake_pip(action, *args, builder=None):
        requirements = Path(args[args.index("-r") + 1]).read_text()
        assert "--require-hashes" in args
        if action == "wheel":
            assert builder and builder.is_dir()
            assert requirements.strip() == adapter
            assert {"--no-deps", "--no-build-isolation", "--no-binary=pyvips", "--no-cache-dir"} <= set(args)
            name = adapter.split()[0].replace("==", "-")
            (destination / f"{name}-py3-none-any.whl").write_bytes(b"synthetic adapter")
        else:
            assert "--only-binary=:all:" in args
            if action == "install":
                assert builder and builder.is_dir()
                assert {row.split("==")[0] for row in requirements.splitlines()} == {
                    "cffi",
                    "pycparser",
                    "setuptools",
                    "pkgconfig",
                }
            else:
                assert builder is None and requirements == runtime.replace(adapter, "")
        calls.append(action)

    monkeypatch.setattr(wheels, "_pip", fake_pip)
    wheels.prepare(destination)
    assert calls == ["install", "wheel", "download"]
    assert list(tmp_path.iterdir()) == [destination]
    install_lock = destination / "requirements.txt"
    checksum = hashlib.sha256(b"synthetic adapter").hexdigest()
    assert install_lock.read_text() == runtime.replace(adapter, f"{adapter.split()[0]} --hash=sha256:{checksum}")
    instance = SimpleNamespace(
        run={"wheelhouse": str(destination), "wheel_lock_sha256": deploy.file_digest(install_lock)}
    )
    args = deploy.Deployment.offline_install_args(instance)
    assert {"--require-virtualenv", "--no-index", "--only-binary=:all:", "--require-hashes"} <= set(args)
    assert args[-2:] == ["-r", str(install_lock)]
    install_lock.write_text("tampered")
    with pytest.raises(deploy.DeploymentError, match="runtime lock has changed"):
        deploy.Deployment.offline_install_args(instance)


@pytest.mark.parametrize("text", ["", "sample==1.0", ("sample==1.0 --hash=sha256:" + "a" * 64 + "\n") * 2])
def test_builder_rejects_missing_unhashed_or_duplicate_inputs(text):
    with pytest.raises(ValueError):
        wheels._locked(text, "sample")


def test_bundled_image_codecs_work():
    wheels.verify()
