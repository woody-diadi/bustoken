"""Create a private .env for a new development checkout without replacing existing keys."""

from __future__ import annotations

import argparse
import base64
import json
import os
from pathlib import Path
import secrets


ROOT = Path(__file__).resolve().parents[1]
SIGNING_KEYS = ("SECRET_KEY", "JWT_SECRET_KEY", "JWT_REFRESH_SECRET_KEY")


def render_environment(template: str) -> str:
    """Create one stable set for all five processes. Do not read the caller's environment."""
    replacements = {name: secrets.token_urlsafe(64) for name in SIGNING_KEYS}
    replacements.update(MYSQL_USER="bustoken_dev", MYSQL_DB="bustoken_dev")
    pepper = base64.b64encode(secrets.token_bytes(32)).decode("ascii")
    managed = {*replacements, "ACCESS_KEY_ACTIVE_PEPPER_ID", "ACCESS_KEY_PEPPERS_JSON"}
    lines = []
    seen = set()
    for line in template.splitlines():
        name, separator, _ = line.partition("=")
        key = name.strip()
        if separator and key in managed:
            if key in seen or key not in replacements:
                raise ValueError(f"unexpected or duplicate template setting {key}")
            seen.add(key)
            line = f"{key}={replacements[key]}"
        lines.append(line)
    if seen != replacements.keys():
        raise ValueError("development template is missing required settings")
    lines.extend((
        "",
        "# Generated once for this local environment. Retain these values across restarts.",
        "ACCESS_KEY_ACTIVE_PEPPER_ID=local",
        "ACCESS_KEY_PEPPERS_JSON='" + json.dumps({"local": pepper}) + "'",
    ))
    return "\n".join(lines) + "\n"


def initialize(root: Path) -> None:
    contents = render_environment((root / ".env.example").read_text(encoding="utf-8"))
    # Exclusive creation also rejects existing symlinks. The file is private from the first write.
    fd = os.open(root / ".env", os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(contents)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    try:
        initialize(ROOT)
    except FileExistsError:
        print("Existing .env left unchanged. Review your private settings before starting.")
        return 1
    except (OSError, ValueError):
        print("Could not initialize .env. Check template settings and directory permissions.")
        return 1
    print("Created private .env. Configure dedicated development MySQL and Redis before starting.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
