"""Prepare a fully hashed, offline wheelhouse for the Linux deployment.

Only pyvips (the Python adapter) is published as a source archive. Its native
library is a separate wheel. Never build a second copy against host headers.
"""

from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import venv


ROOT = Path(__file__).resolve().parents[1]


def _locked(text: str, name: str) -> str:
    """Select a complete, hash-pinned requirement including any platform selector."""
    items = [row for row in text.splitlines() if row.startswith(name + "==")]
    if len(items) != 1 or not re.search(r"\s--hash=sha256:[0-9a-f]{64}(?:\s|$)", items[0]):
        raise ValueError(f"Expected a single locked requirement for {name}")
    return items[0]


def _read_lock(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8").replace("\\\n", " ")


def _pip(*args: str, builder: Path | None = None) -> None:
    cmd = [sys.executable, "-I", "-m", "pip", "--disable-pip-version-check", "--no-input"]
    environment = os.environ.copy()
    if builder is not None:
        cmd.extend(["--python", str(builder)])
        # The bundled native module is the only supported provider of _libvips.
        environment.update(PKG_CONFIG_PATH="", PKG_CONFIG_LIBDIR=str(builder))
    subprocess.run([*cmd, *args], check=True, env=environment)


def prepare(destination: Path) -> None:
    runtime = _read_lock("requirements.txt")
    build = _read_lock("requirements-build.txt")
    adapter = _locked(runtime, "pyvips")
    pin = adapter.split()[0]
    version = pin.split("==")[1]
    destination.mkdir(mode=0o700)
    with TemporaryDirectory(dir=destination.parent) as temp:
        work = Path(temp)
        builder = work / "builder"
        venv.EnvBuilder(with_pip=False).create(builder)
        dependencies = work / "build.txt"
        dependencies.write_text(
            "\n".join(
                [
                    _locked(build, "setuptools"),
                    _locked(build, "pkgconfig"),
                    _locked(runtime, "cffi"),
                    _locked(runtime, "pycparser"),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        _pip("install", "--only-binary=:all:", "--require-hashes", "-r", str(dependencies), builder=builder)
        source = work / "adapter.txt"
        source.write_text(adapter + "\n", encoding="utf-8")
        _pip(
            "wheel",
            "--no-deps",
            "--no-cache-dir",
            "--no-binary=pyvips",
            "--no-build-isolation",
            "--require-hashes",
            "--wheel-dir",
            str(destination),
            "-r",
            str(source),
            builder=builder,
        )
        wheel = destination / f"pyvips-{version}-py3-none-any.whl"
        if not wheel.is_file() or list(destination.iterdir()) != [wheel]:
            raise ValueError("Expected exactly one pure Python pyvips wheel")
        checksum = hashlib.sha256(wheel.read_bytes()).hexdigest()
        binary_lock = work / "binary.txt"
        binary_lock.write_text(runtime.replace(adapter, ""), encoding="utf-8")
        _pip("download", "--only-binary=:all:", "--require-hashes", "--dest", str(destination), "-r", str(binary_lock))

    # Keep the reviewed lock intact. This per-run lock substitutes only the
    # digest of the wheel built from the verified source archive above.
    (destination / "requirements.txt").write_text(
        runtime.replace(adapter, f"{pin} --hash=sha256:{checksum}"), encoding="utf-8"
    )


def verify() -> None:
    """Check the installed codecs without touching the database or user data."""
    from importlib import metadata, util
    import io

    import pyvips
    import qrcode
    from qrcode.image.pure import PyPNGImage

    if util.find_spec("PIL") is not None:
        raise RuntimeError("The retired imaging package is still importable in the managed environment")
    native = ".".join(str(pyvips.version(index)) for index in range(3))
    if native != metadata.version("pyvips-binary"):
        raise RuntimeError("The loaded libvips version differs from the locked native package")
    sample = pyvips.Image.black(32, 32, bands=3).copy(interpretation="srgb")
    for codec in ("png", "jpeg", "webp"):
        options = {"Q": 88, "effort": 6} if codec == "webp" else {}
        encoded = getattr(sample, codec + "save_buffer")(**options)
        decoded = getattr(pyvips.Image, codec + "load_buffer")(encoded, fail_on="warning")
        # JPEG and WebP are lossy. Check dimensions, channels and the decoded black patch.
        if (decoded.width, decoded.height, decoded.bands) != (32, 32, 3) or decoded.max() > 2:
            raise RuntimeError(f"Failed to round-trip {codec} with the bundled codecs")
    output = io.BytesIO()
    qrcode.make("bustoken", image_factory=PyPNGImage).save(output)
    if not output.getvalue().startswith(b"\x89PNG\r\n\x1a\n"):
        raise RuntimeError("QR encoder did not produce PNG")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--destination", type=Path)
    mode.add_argument("--verify", action="store_true")
    options = parser.parse_args()
    if options.verify:
        verify()
    else:
        prepare(options.destination.resolve())
