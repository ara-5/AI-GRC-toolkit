"""Find AI SDKs in a repository's dependency files and compare them with its AI inventory record.

    python engine/ai_scan.py [repository folder] [--inventory .github/ai-inventory.yml]

Runs on its own (Python 3.11 and PyYAML only), so the GitHub Action in action.yml can use it in any repository.
The inventory file maps each AI package to where it is recorded, for example:

    anthropic: SYS-001 in the AI register
    "@ai-sdk/openai": SYS-004 in the AI register

An AI package in the code but not in that file fails the check (exit code 1), because AI use nobody recorded
cannot be governed. Packages come from knowledge/ai_packages.yaml. Only dependency files are read; code that calls
a model over plain HTTP, or AI used in browsers and SaaS tools, is not found.
"""
import argparse
import json
import os
import re
import sys
import tomllib
from pathlib import Path

import yaml

CATALOGUE = Path(__file__).resolve().parent.parent / "knowledge" / "ai_packages.yaml"
SKIP = {".git", "node_modules", ".venv", "venv", "env", "dist", "build", "site-packages", "__pycache__", ".tox", "vendor"}
PY_NAME = re.compile(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def pep503(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def match(ecosystem, name, catalogue):
    """The provider for a package, or None. A trailing * in the catalogue matches any suffix."""
    name = pep503(name) if ecosystem == "pypi" else name.lower()
    for pattern, provider in (catalogue.get(ecosystem) or {}).items():
        pattern = pep503(pattern) if ecosystem == "pypi" and not pattern.endswith("*") else pattern.lower()
        if name == pattern or (pattern.endswith("*") and name.startswith(pattern[:-1])):
            return provider
    return None


def _line(text, needle):
    for n, line in enumerate(text.splitlines(), 1):
        if needle in line:
            return n
    return 1


def dependencies(root):
    """Yield (ecosystem, package, file, line) for every dependency named in the usual manifest files."""
    root = Path(root)
    for path in sorted(root.rglob("*")):
        if not path.is_file() or SKIP & set(path.relative_to(root).parts[:-1]):
            continue
        name, rel = path.name.lower(), path.relative_to(root).as_posix()
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        found = []
        if name.endswith((".txt", ".in")) and "requirements" in name:
            for n, line in enumerate(text.splitlines(), 1):
                line = line.split("#")[0].strip()
                if line and not line.startswith("-") and (m := PY_NAME.match(line)):
                    found.append(("pypi", m.group(1), n))
        elif name in ("pyproject.toml", "pipfile"):
            try:
                data = tomllib.loads(text)
            except tomllib.TOMLDecodeError:
                continue
            specs = list((data.get("project") or {}).get("dependencies") or [])
            for group in ((data.get("project") or {}).get("optional-dependencies") or {}).values():
                specs += group
            for group in (data.get("dependency-groups") or {}).values():
                specs += [x for x in group if isinstance(x, str)]
            names = [m.group(1) for s in specs if (m := PY_NAME.match(s))]
            poetry = (data.get("tool") or {}).get("poetry") or {}
            for table in [poetry.get("dependencies"), poetry.get("dev-dependencies"), data.get("packages"), data.get("dev-packages")] + \
                         [g.get("dependencies") for g in (poetry.get("group") or {}).values()]:
                names += [k for k in (table or {}) if k.lower() != "python"]
            found += [("pypi", n, _line(text, n)) for n in names]
        elif name == "package.json":
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                continue
            for key in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
                found += [("npm", n, _line(text, f'"{n}"')) for n in (data.get(key) or {})]
        elif name == "go.mod":
            block = False
            for n, line in enumerate(text.splitlines(), 1):
                line = line.split("//")[0].strip()
                if line.startswith("require ("):
                    block = True
                elif block and line == ")":
                    block = False
                elif block and line or line.startswith("require "):
                    parts = line.removeprefix("require ").split()
                    if parts:
                        found.append(("golang", parts[0], n))
        elif name == "pom.xml":
            for m in re.finditer(r"<dependency>.*?<groupId>\s*([^<\s]+)\s*</groupId>.*?<artifactId>\s*([^<\s]+)\s*</artifactId>", text, re.S):
                found.append(("maven", f"{m.group(1)}/{m.group(2)}", text[:m.start()].count("\n") + 1))
        elif name in ("build.gradle", "build.gradle.kts"):
            for m in re.finditer(r"['\"]([\w.-]+):([\w.-]+)(?::[^'\"]*)?['\"]", text):
                found.append(("maven", f"{m.group(1)}/{m.group(2)}", text[:m.start()].count("\n") + 1))
        for ecosystem, package, line in found:
            yield ecosystem, package, rel, line


def scan(root, inventory, catalogue):
    """Return (undeclared, declared, unused): the first two are lists of dicts, the last a list of inventory names."""
    recorded = {str(k).lower(): str(v) for k, v in (inventory or {}).items()}
    seen, undeclared, declared = set(), [], []
    for ecosystem, package, file, line in dependencies(root):
        provider = match(ecosystem, package, catalogue)
        key = (ecosystem, package.lower())
        if not provider or key in seen:
            continue
        seen.add(key)
        hit = {"package": package, "ecosystem": ecosystem, "provider": provider, "file": file, "line": line}
        names = {package.lower(), pep503(package)} if ecosystem == "pypi" else {package.lower()}
        record = next((recorded[n] for n in names if n in recorded), None)
        if record and record.strip():
            declared.append({**hit, "record": record})
        else:
            undeclared.append(hit)
    used = {p.lower() for _, p in seen} | {pep503(p) for e, p in seen if e == "pypi"}
    unused = sorted(k for k in recorded if k not in used and pep503(k) not in used)
    return undeclared, declared, unused


def report(undeclared, declared, unused, inventory_name):
    lines = ["## AI inventory check", ""]
    if undeclared:
        lines += [f"**{len(undeclared)} AI {'package is' if len(undeclared) == 1 else 'packages are'} used but not recorded in `{inventory_name}`.** "
                  "Record each system in the AI inventory, then add the package to that file with where it is recorded.", "",
                  "| Package | Provider | Found in |", "|---|---|---|"]
        lines += [f"| `{u['package']}` | {u['provider']} | `{u['file']}` line {u['line']} |" for u in undeclared]
        lines.append("")
    if declared:
        lines += ["Recorded AI packages:", ""] + [f"- `{d['package']}` ({d['provider']}): {d['record']}" for d in declared] + [""]
    if unused:
        lines += [f"Recorded but no longer found in the code: {', '.join(f'`{u}`' for u in unused)}. "
                  "Remove them from the file if the system was retired.", ""]
    if not (undeclared or declared):
        lines.append("No AI packages found in the dependency files.")
    lines.append("Only dependency files are read. AI called over plain HTTP, or used in browsers and SaaS tools, is not found.")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check that every AI SDK in the code is recorded in the AI inventory.")
    parser.add_argument("path", nargs="?", default=".")
    parser.add_argument("--inventory", default=".github/ai-inventory.yml", help="file mapping each AI package to its inventory record")
    parser.add_argument("--catalogue", default=str(CATALOGUE))
    parser.add_argument("--warn-only", action="store_true", help="report, but do not fail")
    args = parser.parse_args(argv)
    root = Path(args.path)
    inv_path = Path(args.inventory) if Path(args.inventory).is_absolute() else root / args.inventory
    inventory = yaml.safe_load(inv_path.read_text(encoding="utf-8")) if inv_path.exists() else {}
    if inventory is not None and not isinstance(inventory, dict):
        sys.exit(f"{args.inventory} must map each AI package to where it is recorded, for example  anthropic: SYS-001 in the AI register")
    catalogue = yaml.safe_load(Path(args.catalogue).read_text(encoding="utf-8"))
    undeclared, declared, unused = scan(root, inventory, catalogue)
    text = report(undeclared, declared, unused, args.inventory)
    print(text)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        for u in undeclared:
            print(f"::{'warning' if args.warn_only else 'error'} file={u['file']},line={u['line']},title=AI package not in the AI inventory::"
                  f"{u['package']} ({u['provider']}) is not recorded in {args.inventory}")
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
                fh.write(text)
    return 1 if undeclared and not args.warn_only else 0


if __name__ == "__main__":
    sys.exit(main())
