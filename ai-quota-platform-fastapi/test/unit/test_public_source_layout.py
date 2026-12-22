"""Protect the first public initialization baseline and private archive boundary."""

import json
from pathlib import Path

import pytest

from tools import release_support as release
from tools.check_release_version import check, plan


def test_public_release_contains_only_current_initialization_sql():
    root = release.ROOT
    assert not (release.REPOSITORY / "archived-file").exists()
    assert {p.relative_to(root).as_posix() for p in (root / "docs/sql").rglob("*.sql")} == {
        "docs/sql/full/initial_schema.sql", "docs/sql/seed/seed_data_full.sql",
    }
    registry = json.loads((root / "release-migrations.json").read_text())
    assert registry["minimum_supported_version"] == "1.12.10"
    assert registry["migrations"] == []
    manifest = check(root)
    assert plan("1.12.10", "1.12.10", manifest) == []
    with pytest.raises(ValueError, match="supported migration interval"):
        plan("1.12.9", "1.12.10", manifest)


def test_reviewed_examples_belong_to_the_public_source_tree() -> None:
    entries = json.loads((release.ROOT / "security/secret-allowlist.json").read_text(encoding="utf-8"))
    for entry in entries:
        assert entry["paths"] and entry["reason"].strip()
        for relative in entry["paths"]:
            path = Path(relative)
            assert not path.is_absolute() and ".." not in path.parts
            assert not release.private_path(relative)
            assert (release.REPOSITORY / path).is_file()


def test_archives_never_enter_a_public_snapshot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    public = "ai-quota-platform-fastapi/docs/sql/full/initial_schema.sql"
    private = ["archived-file/README.md", "archived-file/old/schema.sql",
               "archived-file/2026-10-13-v1.12.1/manifest.json",
               "private-tools/licensing_issuer.py"]
    paths = [tmp_path / name for name in [public, *private]]
    for path in paths:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("synthetic source\n")
    monkeypatch.setattr(release, "REPOSITORY", tmp_path)
    monkeypatch.setattr(release, "source_paths", lambda: paths)
    monkeypatch.setattr(release, "git", lambda *args: b"a" * 40 if args[0] == "rev-parse" else b"")
    before = release.source_snapshot()
    assert set(before["files"]) == {public}
    assert all(release.private_path(name) for name in private)
    paths[0].write_text("changed initialization SQL\n")
    assert release.source_snapshot()["source_sha256"] != before["source_sha256"]
    monkeypatch.setattr(Path, "is_symlink", lambda self: self == paths[0])
    with pytest.raises(ValueError, match="unsafe path"):
        release.source_snapshot()
