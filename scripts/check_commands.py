#!/usr/bin/env python3
"""Validate explicit bashcut CLI examples against the app's generated command reference."""
import argparse
import hashlib
import json
import re
from pathlib import Path


def catalog(text):
    commands = {}
    for usage in re.findall(r"^### `(bashcut [^`]+)`", text, re.M):
        words = usage.split()
        commands[tuple(words[1:3])] = set(re.findall(r"--[a-z][a-z0-9-]*", usage))
    if not commands:
        raise ValueError("The command reference has no generated CLI headings")
    return commands


def examples(text, groups=()):
    """Fenced shell lines and inline code that start with `bashcut `, and, when the catalog's command groups are
    given, bare inline code such as `media digest --media ID` whose first word is a group and second a word: the
    skills mostly name commands without the `bashcut` prefix. Ordinary prose is never treated as a command."""
    text = text.replace("\\\n", " ")
    for block in re.findall(r"```(?:sh|bash|shell)\n(.*?)```", text, re.S):
        for line in block.splitlines():
            if line.strip().startswith("bashcut "):
                yield line.strip()
    # Inline code may wrap onto the next line of its paragraph; fenced blocks are taken out first so their
    # backticks cannot shift the pairing.
    prose = re.sub(r"```.*?```", "", text, flags=re.S)
    for inline in (" ".join(span.split()) for span in re.findall(r"`([^`]+)`", prose)):
        if inline.startswith("bashcut "):
            yield inline
        elif re.match(r"[a-z]+ [a-z][a-z-]*(\s|$)", inline) and inline.split()[0] in groups:
            yield "bashcut " + inline


def validate(text, commands):
    problems = []
    for example in examples(text, {group for group, _ in commands}):
        tokens = re.findall(r'''"(?:\\.|[^"\\])*"|'[^']*'|[^\s]+''', example)
        if len(tokens) < 3:
            if tokens[1:] != ["help"]:
                problems.append(f"Incomplete command: {example}")
            continue
        key = tuple(tokens[1:3])
        if key not in commands:
            problems.append(f"Unknown command: {' '.join(key)}")
            continue
        allowed = commands[key] | {"--format", "--help"}
        for token in tokens[3:]:
            if token.startswith(("#", ">", "|", ";", "&&")):
                break
            if token.startswith(('"', "'")):
                continue
            match = re.match(r"\[?(--[a-z][a-z0-9-]*)", token)
            if match and match[1] not in allowed:
                problems.append(f"Unknown flag {match[1]} for {' '.join(key)}")
    return problems


def check_source(reference):
    """A vendored reference has source.json beside it naming the app commit it was copied from, with the file's
    sha256: copying a new commands.md without recording its commit fails here. A reference read straight from an
    app checkout has no source.json and is not checked."""
    source = reference.with_name("source.json")
    if not source.is_file():
        return []
    recorded = json.loads(source.read_text())
    digest = hashlib.sha256(reference.read_bytes()).hexdigest()
    if recorded.get("sha256") != digest:
        return [f"{reference.name} changed but {source} was not updated: set commit to the BashCut commit it came "
                f"from and sha256 to {digest}"]
    return []


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--skills", type=Path, default=Path(__file__).resolve().parents[1] / "skills")
    args = parser.parse_args()
    commands = catalog(args.reference.read_text())
    errors = check_source(args.reference)
    count = 0
    for path in sorted(args.skills.rglob("*.md")):
        text = path.read_text()
        count += len(list(examples(text, {group for group, _ in commands})))
        errors.extend(f"{path}: {error}" for error in validate(text, commands))
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"OK: {count} explicit CLI examples checked against {len(commands)} commands")


if __name__ == "__main__":
    main()
