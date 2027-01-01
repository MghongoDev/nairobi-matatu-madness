#!/usr/bin/env python3
"""Check that relative Markdown links point at files and headings that exist."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKIP_DIRS = {
    ".git",
    ".venv",
    ".scratch",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    "dist",
    "build",
}
LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")


def markdown_files() -> list[Path]:
    files: list[Path] = []
    for path in sorted(ROOT.rglob("*.md")):
        if any(part in SKIP_DIRS for part in path.relative_to(ROOT).parts):
            continue
        files.append(path)
    return files


def strip_code(text: str) -> str:
    text = re.sub(r"```.*?```", lambda match: "\n" * match.group(0).count("\n"), text, flags=re.S)
    return re.sub(r"`[^`\n]*`", "", text)


def heading_slugs(path: Path) -> set[str]:
    slugs: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("#"):
            continue
        heading = line.lstrip("#").strip().casefold()
        slug = re.sub(r"[^\w\s-]", "", heading)
        slug = re.sub(r"\s+", "-", slug).strip("-")
        if slug:
            slugs.add(slug)
    return slugs


def main() -> int:
    errors: list[str] = []
    checked = 0
    slug_cache: dict[Path, set[str]] = {}
    for path in markdown_files():
        text = strip_code(path.read_text(encoding="utf-8"))
        for match in LINK.finditer(text):
            target = match.group(1).strip("<>")
            if target.startswith("#") or SCHEME.match(target):
                continue
            base, _, fragment = target.partition("#")
            if not base:
                continue
            resolved = (path.parent / base).resolve()
            checked += 1
            try:
                resolved.relative_to(ROOT)
            except ValueError:
                errors.append(f"{path.relative_to(ROOT)}: link escapes the repository: {target}")
                continue
            if not resolved.exists():
                errors.append(f"{path.relative_to(ROOT)}: missing link target: {target}")
                continue
            if fragment and resolved.is_file() and resolved.suffix == ".md":
                if resolved not in slug_cache:
                    slug_cache[resolved] = heading_slugs(resolved)
                if fragment.casefold() not in slug_cache[resolved]:
                    errors.append(f"{path.relative_to(ROOT)}: missing heading #{fragment} in {target}")
    if errors:
        for error in errors:
            print(error)
        print(f"check_links.py: {len(errors)} problem(s)", file=sys.stderr)
        return 1
    print(f"check_links.py: {checked} relative links passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
