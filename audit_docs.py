#!/usr/bin/env python3
"""Check that the prose docs match the repository and current decisions.

Run from the repository root with `python audit_docs.py`, or use
`make docs-check` to run this and check_links.py together.
"""

from __future__ import annotations

import ast
import json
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

NUMBER_WORDS = {
    1: "one",
    2: "two",
    3: "three",
    4: "four",
    5: "five",
    6: "six",
    7: "seven",
    8: "eight",
    9: "nine",
    10: "ten",
    11: "eleven",
    12: "twelve",
    13: "thirteen",
    14: "fourteen",
}

AI_PHRASES = [
    r"\bdelv(?:e|es|ed|ing)\b",
    r"\bdive into\b",
    r"\bseamless(?:ly)?\b",
    r"\bleverag(?:e|es|ed|ing)\b",
    r"\brobust\b",
    r"\bcomprehensive\b",
    r"\bcutting[- ]edge\b",
    r"\bgame[- ]changer\b",
    r"\bunlock(?:s|ed|ing)?\b",
    r"\bempower(?:s|ed|ing)?\b",
    r"\bstreamlin(?:e|es|ed|ing)\b",
    r"\bshowcas(?:e|es|ed|ing)\b",
    r"\blandscape\b",
    r"\btapestry\b",
    r"\bpivotal\b",
    r"\bcrucial\b",
    r"\bit(?:'s| is) (?:important|worth) to note\b",
    r"\bin order to\b",
    r"\bnot only\b.*\bbut also\b",
    r"\bfurthermore\b",
    r"\bmoreover\b",
    r"\btestament to\b",
    r"\bembark(?:s|ed|ing)?\b",
    r"\bholistic\b",
    r"\bsynerg(?:y|ies)\b",
    r"\brevolutioni[sz](?:e|es|ed|ing)\b",
    r"\btransformative\b",
    r"\belevat(?:e|es|ed|ing)\b",
    r"\bharness(?:es|ed|ing)?\b",
    r"\bunleash(?:es|ed|ing)?\b",
    r"\bworld[- ]class\b",
    r"\bbest[- ]in[- ]class\b",
    r"\blet(?:'s| us)\b",
    r"\bexactly[- ]once\b",
]

STALE_PHRASES = [
    r"\b8 pass(?:ed|es|ing)?\b",
    r"terraform plan reports no changes",
    r"state file is local and gitignored",
    r"security group allows port 8000",
    r"security group still allows port 8000",
    r"no automatic data pruning",
    r"does not run automatic data pruning",
    r"there is no replay command",
    r"terraform 1\.9 or newer",
    r"three segments and eight stops",
]


def markdown_files() -> list[Path]:
    files: list[Path] = []
    for path in sorted(ROOT.rglob("*.md")):
        if any(part in SKIP_DIRS for part in path.relative_to(ROOT).parts):
            continue
        files.append(path)
    return files


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def record_errors(errors: list[str], path: Path, line_no: int, message: str) -> None:
    errors.append(f"{rel(path)}:{line_no}: {message}")


def check_patterns(files: list[Path], errors: list[str]) -> None:
    ai = [(re.compile(pattern, re.I), pattern) for pattern in AI_PHRASES]
    stale = [(re.compile(pattern, re.I), pattern) for pattern in STALE_PHRASES]
    secrets = [
        (re.compile(r"AKIA[0-9A-Z]{16}"), "AWS access key id"),
        (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "private key block"),
        (re.compile(r"ghp_[A-Za-z0-9]{36}"), "GitHub personal access token"),
        (re.compile(r"github_pat_[A-Za-z0-9_]{20,}"), "GitHub fine-grained token"),
    ]
    db_url = re.compile(r"postgres(?:ql)?://[^/\s:@]+:([^@\s]+)@")

    for path in files:
        for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for regex, pattern in ai:
                if regex.search(line):
                    record_errors(errors, path, line_no, f"AI-style phrase matches {pattern}")
            for regex, pattern in stale:
                if regex.search(line):
                    record_errors(errors, path, line_no, f"stale claim matches {pattern}")
            for regex, label in secrets:
                if regex.search(line):
                    record_errors(errors, path, line_no, f"possible secret: {label}")
            for match in db_url.finditer(line):
                password = match.group(1)
                if password != "matatu_local_only" and not password.startswith("${"):
                    record_errors(errors, path, line_no, "literal password in a database URL")


def check_glossary(errors: list[str]) -> None:
    path = ROOT / "GLOSSARY.md"
    if not path.exists():
        errors.append("GLOSSARY.md is missing")
        return
    seen: dict[str, int] = {}
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        match = re.match(r"^- \*\*(.+?)\*\*:", line)
        if not match:
            continue
        term = match.group(1).strip().casefold()
        if term in seen:
            record_errors(errors, path, line_no, f"duplicate glossary term (also line {seen[term]})")
        else:
            seen[term] = line_no
    if not seen:
        errors.append("GLOSSARY.md has no terms in '- **Term**:' form")


def check_adrs(errors: list[str]) -> None:
    adr_dir = ROOT / "docs" / "adr"
    index_path = adr_dir / "README.md"
    if not index_path.exists():
        errors.append("docs/adr/README.md is missing")
        return
    rows: dict[str, dict[str, str]] = {}
    for line_no, line in enumerate(index_path.read_text(encoding="utf-8").splitlines(), 1):
        if not re.match(r"^\|\s*\d{4}\s*\|", line):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != 4:
            record_errors(errors, index_path, line_no, "ADR index row must have four cells")
            continue
        number, title, status, date = cells
        if number in rows:
            record_errors(errors, index_path, line_no, f"duplicate ADR index row for {number}")
        rows[number] = {"title": title, "status": status, "date": date, "line": str(line_no)}

    files = sorted(adr_dir.glob("[0-9][0-9][0-9][0-9]-*.md"))
    file_numbers = {path.name[:4]: path for path in files}
    if set(rows) != set(file_numbers):
        missing_rows = sorted(set(file_numbers) - set(rows))
        missing_files = sorted(set(rows) - set(file_numbers))
        if missing_rows:
            errors.append(f"ADR files missing from docs/adr/README.md: {', '.join(missing_rows)}")
        if missing_files:
            errors.append(f"ADR index rows without a file: {', '.join(missing_files)}")

    contents: dict[str, str] = {}
    for number, path in file_numbers.items():
        text = path.read_text(encoding="utf-8")
        contents[number] = text
        title_match = re.search(r"^# ADR-\d{4}: (.+)$", text, re.M)
        status_match = re.search(r"^Status: (.+)$", text, re.M)
        date_match = re.search(r"^Date: (\d{4}-\d{2}-\d{2})$", text, re.M)
        if not (title_match and status_match and date_match):
            errors.append(f"{rel(path)}: missing ADR title, Status or Date header")
            continue
        row = rows.get(number)
        if not row:
            continue
        if title_match.group(1).strip() != row["title"]:
            errors.append(f"{rel(path)}: title does not match the index row")
        if status_match.group(1).strip() != row["status"]:
            errors.append(f"{rel(path)}: status does not match the index row")
        if date_match.group(1).strip() != row["date"]:
            errors.append(f"{rel(path)}: date does not match the index row")
        if status_match.group(1).strip() not in {"Accepted", "Superseded", "Deprecated", "Rejected"}:
            errors.append(f"{rel(path)}: unexpected ADR status")

    required_topics = {
        "region choice": lambda text: "eu-north-1" in text and "service control policy" in text,
        "API origin port": lambda text: "port 80" in text and "prefix list" in text,
        "custom domain": lambda text: "matmadness.mwandairodavid.cv" in text and "ACM" in text,
    }
    for label, predicate in required_topics.items():
        if not any(predicate(text) for text in contents.values()):
            errors.append(f"no ADR covers the {label} decision")


def check_required_links(errors: list[str]) -> None:
    readme = ROOT / "README.md"
    if not readme.exists():
        errors.append("README.md is missing")
        return
    text = readme.read_text(encoding="utf-8")
    required = [
        "docs/tutorials/getting-started.md",
        "docs/how-to/",
        "docs/reference/",
        "docs/explanation/",
        "GLOSSARY.md",
        "docs/adr/README.md",
        "ops/runbook.md",
        "https://github.com/MghongoDev/nairobi-matatu-madness/issues",
    ]
    for target in required:
        if target not in text:
            errors.append(f"README.md does not link to {target}")

    docs_link_runbook = False
    for path in markdown_files():
        if path == readme:
            continue
        for target in re.findall(r"\]\(([^)\s]+)", path.read_text(encoding="utf-8")):
            if target.split("#")[0].endswith("ops/runbook.md"):
                docs_link_runbook = True
    if not docs_link_runbook:
        errors.append("no document under docs/ links to ops/runbook.md")


def parse_layout(text: str, errors: list[str]) -> set[str]:
    match = re.search(r"Documentation layout:\n\n```\n(.*?)```", text, re.S)
    if not match:
        errors.append("README.md has no 'Documentation layout:' fenced tree")
        return set()
    paths: set[str] = set()
    stack: list[str] = []
    for line in match.group(1).splitlines():
        marker = re.search(r"[├└]── ", line)
        if not marker:
            continue
        depth = len(line[: marker.start()]) // 4
        name = line[marker.end() :].strip()
        stack = stack[:depth]
        stack.append(name)
        if "." in name:
            paths.add("/".join(stack))
    return paths


def check_layout(files: list[Path], errors: list[str]) -> None:
    readme = ROOT / "README.md"
    if not readme.exists():
        return
    layout = parse_layout(readme.read_text(encoding="utf-8"), errors)
    expected = {rel(path) for path in files}
    expected.update({"audit_docs.py", "check_links.py"})
    if layout != expected:
        missing = sorted(expected - layout)
        extra = sorted(layout - expected)
        if missing:
            errors.append(f"README layout is missing files: {', '.join(missing)}")
        if extra:
            errors.append(f"README layout lists files that do not exist: {', '.join(extra)}")


def count_compose_services(path: Path) -> list[str]:
    names: list[str] = []
    in_services = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.rstrip() == "services:":
            in_services = True
            continue
        if not in_services:
            continue
        if re.match(r"^[A-Za-z0-9_-]+:", line):
            break
        match = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
        if match:
            names.append(match.group(1))
    return names


def count_tests() -> tuple[int, int]:
    total = 0
    skipped = 0
    for path in sorted((ROOT / "tests").glob("test_*.py")):
        text = path.read_text(encoding="utf-8")
        count = len(re.findall(r"^def test_", text, re.M))
        total += count
        if "pytestmark = pytest.mark.integration" in text:
            skipped += count
    return total, skipped


def count_rules() -> int:
    tree = ast.parse((ROOT / "consumers" / "rules.py").read_text(encoding="utf-8"))
    return sum(isinstance(node, ast.FunctionDef) for node in tree.body)


def check_counts(errors: list[str]) -> None:
    base_services = len(count_compose_services(ROOT / "infra" / "docker-compose.yml"))
    obs_services = len(count_compose_services(ROOT / "infra" / "docker-compose.obs.yml"))
    total_services = base_services + obs_services
    total_tests, skipped_tests = count_tests()
    passed_tests = total_tests - skipped_tests
    rules = count_rules()
    topic_script = (ROOT / "infra" / "kafka" / "create-topics.sh").read_text(encoding="utf-8")
    topics = len(re.findall(r"^create_topic\s+", topic_script, re.M))
    routes = len(json.loads((ROOT / "config" / "routes.json").read_text(encoding="utf-8"))["routes"])
    contracts = list((ROOT / "contracts").glob("*.v1.json"))
    ingress_types = len([path for path in contracts if path.name not in {"envelope.v1.json", "mobility.anomaly.v1.json"}])
    total_event_types = len([path for path in contracts if path.name != "envelope.v1.json"])

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    tutorial = (ROOT / "docs" / "tutorials" / "getting-started.md").read_text(encoding="utf-8")
    config = (ROOT / "docs" / "reference" / "configuration.md").read_text(encoding="utf-8")
    operations = (ROOT / "docs" / "explanation" / "operations.md").read_text(encoding="utf-8")
    glossary = (ROOT / "GLOSSARY.md").read_text(encoding="utf-8")
    architecture = (ROOT / "docs" / "explanation" / "architecture.md").read_text(encoding="utf-8")

    expected_word = lambda value: NUMBER_WORDS.get(value, str(value))

    match = re.search(
        r"Tests: `make test` runs (\d+) tests: (\d+) pass and (\d+) integration test skips",
        readme,
    )
    if not match:
        errors.append("README.md has no canonical Tests sentence with counts")
    else:
        claimed = tuple(int(value) for value in match.groups())
        if claimed != (total_tests, passed_tests, skipped_tests):
            errors.append(
                f"README test counts {claimed} do not match tests: "
                f"({total_tests}, {passed_tests}, {skipped_tests})"
            )
    if f"Expected: {passed_tests} passed, {skipped_tests} skipped." not in tutorial:
        errors.append("getting-started.md does not state the current test result")

    if f"Local stack: {base_services} services" not in readme:
        errors.append(f"README.md does not state {base_services} base services")
    if f"starts {base_services} services" not in tutorial:
        errors.append(f"getting-started.md does not state {base_services} services")
    if f"base app stack has {base_services} services" not in operations:
        errors.append(f"operations.md does not state {base_services} base services")
    if f"makes {total_services} services in total" not in operations:
        errors.append(f"operations.md does not state {total_services} total services")
    if f"base stack has {base_services} services" not in config:
        errors.append(f"configuration.md does not state {base_services} base services")
    if f"for {total_services} services in total" not in config:
        errors.append(f"configuration.md does not state {total_services} total services")

    if f"{expected_word(rules)} rules" not in readme and f"{expected_word(rules)} rules" not in architecture:
        errors.append(f"no architecture prose states the {rules} anomaly rules")
    if f"{expected_word(topics)} topics" not in config and f"{expected_word(topics)} topics" not in readme:
        errors.append(f"no prose states the {topics} topics")
    if f"{expected_word(routes)} illustrative routes" not in glossary or f"{expected_word(routes)} illustrative routes" not in config:
        errors.append(f"glossary or configuration does not state {routes} illustrative routes")
    if f"{expected_word(ingress_types)} event types" not in readme:
        errors.append(f"README.md does not state {ingress_types} ingress event types")
    if f"{expected_word(ingress_types)} types" not in glossary:
        errors.append(f"GLOSSARY.md does not state {ingress_types} ingress types")
    ordinal = {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth"}[total_event_types]
    if f"{ordinal} internal type" not in readme:
        errors.append(f"README.md does not call the anomaly type the {ordinal} event type")
    if "at-least-once" not in architecture:
        errors.append("architecture.md does not state at-least-once delivery")

    if "pay-as-you-go" not in readme:
        errors.append("README.md does not state the billing model")
    for needle in ("flat-rate", "WAF", "web ACL", "pricingplanmanager:ListSubscriptions", "service control policy"):
        if needle not in readme:
            errors.append(f"README.md cost section is missing {needle!r}")
    for needle in ("no Terraform state file", "AWS CLI", "matmadness.mwandairodavid.cv"):
        if needle not in readme:
            errors.append(f"README.md infrastructure section is missing {needle!r}")
    for needle in ("no Terraform state file", "matmadness.mwandairodavid.cv", "port 80", "prefix list", "SSM"):
        if needle not in (ROOT / "docs" / "how-to" / "deploy-to-aws.md").read_text(encoding="utf-8"):
            errors.append(f"deploy-to-aws.md is missing {needle!r}")
    for needle in ("m7i-flex.large", "app.retention", "drill-replay.sh", "172.31.15.203"):
        if needle not in (ROOT / "ops" / "runbook.md").read_text(encoding="utf-8"):
            errors.append(f"ops/runbook.md is missing {needle!r}")


def main() -> int:
    errors: list[str] = []
    files = markdown_files()
    check_patterns(files, errors)
    check_glossary(errors)
    check_adrs(errors)
    check_required_links(errors)
    check_layout(files, errors)
    check_counts(errors)
    if errors:
        for error in errors:
            print(error)
        print(f"audit_docs.py: {len(errors)} problem(s)", file=sys.stderr)
        return 1
    print(f"audit_docs.py: {len(files)} markdown files passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
