"""Minimal affected-test selector for telegram-alert-bus."""

from __future__ import annotations

import argparse
import json
import subprocess

MODULE_TO_TESTS: dict[str, tuple[str, ...]] = {
    "src/telegram_alert_bus/cli.py": ("tests/test_cli.py", "tests/test_compact_links.py"),
    "src/telegram_alert_bus/config.py": ("tests/test_config.py",),
    "src/telegram_alert_bus/formatter.py": (
        "tests/test_formatter.py",
        "tests/test_service.py",
        "tests/test_compact_links.py",
    ),
    "src/telegram_alert_bus/models.py": ("tests/test_models.py", "tests/test_compact_links.py"),
    "src/telegram_alert_bus/secrets.py": ("tests/test_secrets.py", "tests/test_cli.py"),
    "src/telegram_alert_bus/service.py": ("tests/test_service.py", "tests/test_compact_links.py"),
    "src/telegram_alert_bus/telegram.py": ("tests/test_telegram.py",),
    "scripts/select_affected_tests.py": ("tests/test_compact_links.py",),
}


def _is_docs_only(norm_path: str) -> bool:
    return norm_path.startswith("docs/") or norm_path.endswith(".md")


def select_tests(changed_files: list[str]) -> list[str]:
    """Return sorted unique test paths affected by changed_files, or [] for docs-only."""
    if not changed_files:
        return ["tests"]
    selected: set[str] = set()
    has_non_docs = False
    for path in changed_files:
        norm = path.replace("\\", "/").lstrip("./")
        if _is_docs_only(norm):
            continue
        has_non_docs = True
        if norm.startswith("tests/") and norm.endswith(".py"):
            selected.add(norm)
        elif norm in MODULE_TO_TESTS:
            selected.update(MODULE_TO_TESTS[norm])
        elif norm.startswith("src/"):
            return ["tests"]
    if not has_non_docs:
        return []
    return sorted(selected) if selected else ["tests"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Select minimal affected pytest targets.")
    parser.add_argument("--base", default="main", help="Git base ref for diff")
    parser.add_argument("--files", nargs="*", help="Explicit changed file paths")
    args = parser.parse_args(argv)

    if args.files is not None:
        changed = list(args.files)
    else:
        proc = subprocess.run(
            ["git", "diff", "--name-only", f"{args.base}...HEAD"],
            capture_output=True,
            text=True,
            check=False,
        )
        changed = [line.strip() for line in proc.stdout.splitlines() if line.strip()]

    targets = select_tests(changed)
    print(json.dumps({"changed": changed, "targets": targets}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
