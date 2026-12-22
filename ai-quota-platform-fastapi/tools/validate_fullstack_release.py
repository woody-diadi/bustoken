"""Validate current API, navigation and source-distribution contracts."""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = ROOT.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.freeze_openapi import DEFAULT_CONTRACT  # noqa: E402
from tools.freeze_openapi import verify as verify_openapi  # noqa: E402
from tools.quota_eq_be00_inventory import classify_route, collect_baseline_routes  # noqa: E402
from tools.validate_quota_eq_cutover import validate as validate_cutover  # noqa: E402


NAVIGATION_PATH = ROOT / "frontend/src/router/navigation.js"
EXPECTED_ROUTE_DECISIONS = Counter({"retain": 79, "replace": 58, "delete": 8})
EXPECTED_ROLES = {
    "admin", "enterprise_owner", "operations_admin", "finance_admin",
    "department_admin", "project_manager", "employee",
}
FORBIDDEN_ARTIFACT_PREFIXES = (
    "ai-quota-platform-fastapi/frontend/dist/", "ai-quota-platform-fastapi/test/coverage/",
    "ai-quota-platform-fastapi/test/report/", "ai-quota-platform-fastapi/runtime/",
    "ai-quota-platform-fastapi/uploads/", "archived-file/", "private-tools/",
)


def _git(*args: str) -> str:
    return subprocess.check_output(
        ["git", *args], cwd=REPOSITORY_ROOT, encoding="utf-8", errors="replace",
    ).strip()


def validate(*, require_clean: bool = False) -> list[str]:
    """Check live contracts; pre-publication delivery attestations stay private."""
    failures: list[str] = []
    navigation = NAVIGATION_PATH.read_text(encoding="utf-8")
    paths = set(re.findall(r"\{ path: '([^']+)'", navigation))
    for path in ("/quota-eq-catalogs", "/cost-management", "/sla-operations", "/licensing"):
        if path not in paths:
            failures.append(f"required navigation is missing: {path}")
    for role in sorted(EXPECTED_ROLES):
        if f"'{role}'" not in navigation:
            failures.append(f"built-in role is absent from navigation policy: {role}")

    baseline_routes = collect_baseline_routes()
    decisions = Counter(classify_route(row["method"], row["path"]).action for row in baseline_routes)
    if len(baseline_routes) != 145 or decisions != EXPECTED_ROUTE_DECISIONS:
        failures.append(f"baseline API contract drifted: routes={len(baseline_routes)}, decisions={dict(decisions)}")
    failures.extend(validate_cutover())
    try:
        verify_openapi(DEFAULT_CONTRACT)
    except SystemExit as error:
        failures.append(str(error))
    contract = json.loads(DEFAULT_CONTRACT.read_text(encoding="utf-8"))
    if len(contract.get("paths", {})) < 147:
        failures.append(f"OpenAPI path count unexpectedly decreased: {len(contract.get('paths', {}))}")

    # --deleted omits files being removed in the current index/worktree.
    tracked = set(_git("ls-files", "-z").split("\0")) - set(_git("ls-files", "--deleted", "-z").split("\0"))
    for path in sorted(tracked):
        if path.startswith(FORBIDDEN_ARTIFACT_PREFIXES):
            failures.append(f"release candidate contains private/runtime artifact: {path}")
    if require_clean:
        status = _git("status", "--porcelain", "--untracked-files=no")
        if status:
            failures.append(f"tracked worktree is not clean:\n{status}")
        for path in _git("ls-files", "--others", "--exclude-standard", "-z").split("\0"):
            if path.startswith(FORBIDDEN_ARTIFACT_PREFIXES):
                failures.append(f"untracked private/runtime artifact remains: {path}")
    return failures


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-clean", action="store_true")
    args = parser.parse_args()
    failures = validate(require_clean=args.require_clean)
    if failures:
        raise SystemExit("Current full-stack validation failed:\n- " + "\n- ".join(failures))
    print("Current API, navigation and source-distribution contracts passed")


if __name__ == "__main__":
    main()
