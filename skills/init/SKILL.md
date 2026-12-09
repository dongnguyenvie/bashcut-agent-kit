---
name: init
description: Set up the current folder for BashCut agents (Claude Code and/or Codex) with `bashcut agent init`, without the app and without a global install. Only when the user types /bc:init. Triggers: "/bc:init", "cài kit cho thư mục này", "set up this folder for BashCut".
disable-model-invocation: true
---

# Setting up this folder for BashCut agents

Plain words: the user may not be technical. The user typed `/bc:init`, so they want the agent kit in this folder
only, not in their global Claude Code or Codex configuration. Never paste raw JSON at them, and never edit the
files `bashcut agent init` writes by hand.

## 1. Check the CLI

```sh
command -v bashcut
```

If `bashcut` is missing, do not guess paths. Print these steps and stop:
1. Install BashCut from https://github.com/dongnguyenvie/BashCut and open it once.
2. Make sure the `bashcut` command is on the PATH (BashCut's Settings shows how).
3. Type `/bc:init` again.

If the user already has a copy of the kit (a clone of this repository), the skills can still be written without
BashCut: add `--kit PATH` to the command below.

## 2. Ask once

Two choices, in one message, with the defaults named:
- **Which agents**: Claude Code, Codex, or both (default: both).
- **Reference or copy**: reference (default) links to the installed kit, so updates reach this folder; `--copy`
  puts the skills and `.mcp.json` inside the folder so it works when moved or shared.

Ask which folder only when it is not the current one.

## 3. Run it

```sh
bashcut agent init [--claude] [--codex] [--copy] [--check] [--kit PATH] [DIR]
```

Neither `--claude` nor `--codex` means both. `DIR` is created when missing. The command needs no running app, can be run again safely (it
replaces only its own marked block in `AGENTS.md` and merges into `.claude/settings.json`; the user's other
content stays), and writes `.claude/settings.json`, `AGENTS.md` (and `CLAUDE.md` when absent), `.agents/skills/`,
`.codex/config.toml`, `.bashcut/agent-kit.json`, plus `.mcp.json` and a copy of the kit in `.bashcut/agent-kit` with `--copy` (if the folder moves, run it again). Report what it says, in one
line per file it changed. If it reports that BashCut or the kit is not installed, give the step 1 instructions.
If it says the installed Codex ignores project config, show the `codex mcp add` line it prints.

To see whether the folder's kit is behind the installed one later, run `bashcut agent init --check [DIR]`: it exits 1 on drift (a newer kit, missing skill links) or when the folder was never set up, and `bashcut agent init` again refreshes it.

## 4. Explain the trust prompts

The user will see these once, and approving them is their decision. Tell them before they appear:
- **Claude Code** asks whether to trust the folder, then whether to enable the project's `bc` plugin and the
  `bashcut-mcp` server (from `.mcp.json` or the plugin). They read the prompt and approve.
- **Codex** asks to trust the project before it reads `.codex/config.toml`, and may ask again for the MCP server.
  Until then it runs without the BashCut tools.

Never approve a prompt for them and never change trust settings. Then tell them to restart Claude Code or Codex in
this folder so it loads the kit, and that BashCut must be running for the editing commands to work.
