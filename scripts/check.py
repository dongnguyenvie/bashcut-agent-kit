#!/usr/bin/env python3
"""Check every skill: frontmatter name matches its folder, description present and within limits,
files referenced as <skill_dir>/X exist. Exit 1 on any problem."""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = os.path.join(ROOT, "skills")
problems = []
for name in sorted(os.listdir(SKILLS)):
    path = os.path.join(SKILLS, name, "SKILL.md")
    if not os.path.isfile(path):
        continue
    text = open(path, encoding="utf-8").read()
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        problems.append(f"{name}: no frontmatter")
        continue
    meta = dict(re.findall(r"^(\w[\w-]*):\s*(.*)$", m.group(1), re.M))
    if meta.get("name") != name:
        problems.append(f"{name}: name '{meta.get('name')}' does not match the folder")
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name) or len(name) > 64:
        problems.append(f"{name}: name must be lowercase words joined by '-' (max 64)")
    # The model belongs to the Claude-only sub-agents (agents/*.md); SKILL.md front matter is shared with Codex.
    if "model" in meta:
        problems.append(f"{name}: no model in SKILL.md front matter (put it in agents/*.md)")
    desc = meta.get("description", "")
    if not desc:
        problems.append(f"{name}: no description")
    elif len(desc) > 1024:
        problems.append(f"{name}: description is {len(desc)} characters (max 1024)")
    # References in every markdown file of the skill, including another skill's file through `<skill_dir>/../`.
    for doc in sorted(f for f in os.listdir(os.path.join(SKILLS, name)) if f.endswith(".md")):
        body = text if doc == "SKILL.md" else open(os.path.join(SKILLS, name, doc), encoding="utf-8").read()
        for ref in re.findall(r"<skill_dir>/([\w./-]*[\w-])", body):
            target = os.path.normpath(os.path.join(SKILLS, name, ref))
            if ref.rstrip("/") == ".." or not target.startswith(SKILLS + os.sep):
                continue  # the skills folder itself, as in `cd <skill_dir>/..`
            if not os.path.isfile(target):
                problems.append(f"{name}/{doc}: <skill_dir>/{ref} does not exist")
    # A user-only skill (/bc:<name>) must be user-only in Claude Code and in Codex alike.
    user_only = meta.get("disable-model-invocation", "").strip() == "true"
    policy = os.path.join(SKILLS, name, "agents", "openai.yaml")
    codex_off = os.path.isfile(policy) and re.search(
        r"^\s*allow_implicit_invocation:\s*false\s*$", open(policy, encoding="utf-8").read(), re.M) is not None
    if user_only != codex_off:
        problems.append(f"{name}: disable-model-invocation: true and agents/openai.yaml "
                        "policy.allow_implicit_invocation: false go together")
    lines = text.count("\n")
    if lines > 250:
        problems.append(f"{name}: {lines} lines; move detail into REFERENCE.md")
    print(f"{name:16s} {lines:4d} lines  description {len(desc):4d} chars")
# The README's skills table lists every skill, once, and nothing else.
readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
table = re.search(r"^## Skills\n(.*?)^## ", readme, re.S | re.M)
listed = re.findall(r"^\| `([a-z0-9-]+)` \|", table.group(1), re.M) if table else []
skills = sorted(n for n in os.listdir(SKILLS) if os.path.isfile(os.path.join(SKILLS, n, "SKILL.md")))
for name in sorted(set(skills) - set(listed)):
    problems.append(f"README.md: skill {name} missing from the Skills table")
for name in sorted(set(listed) - set(skills)):
    problems.append(f"README.md: Skills table lists {name}, which is not a skill")
for name in sorted({n for n in listed if listed.count(n) > 1}):
    problems.append(f"README.md: Skills table lists {name} twice")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sync_agents  # noqa: E402
for agent in sync_agents.AGENTS:
    path = os.path.join(ROOT, "agents", f"{agent}.md")
    if not os.path.isfile(path) or open(path, encoding="utf-8").read() != sync_agents.render(agent):
        problems.append(f"agents/{agent}.md is out of date: run scripts/sync_agents.py")
print("\n".join(problems) or "OK")
sys.exit(1 if problems else 0)
