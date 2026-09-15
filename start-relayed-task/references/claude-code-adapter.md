# Claude Code Background-Session Task Adapter

Use this reference when `start-relayed-task` runs inside Claude Code
(`CLAUDECODE=1`). It launches the successor as a separate background session
with `claude --bg`. Boundaries and verified findings live in
[the orchestration contract](orchestration-contract.md) (Claude Code Details,
Failure lessons).

## Contents

1. [Preflight](#1-preflight)
2. [Launch](#2-launch) (includes the TTS variant)
3. [Verify the identifier](#3-verify-the-identifier)
4. [Report](#4-report)
5. [Monitor and clean up](#5-monitor-and-clean-up)

## 1. Preflight

1. Confirm the host: `CLAUDECODE` is set. If `codex_app__*` tools are present,
   this is not the Claude Code host; follow the Host Detection order.
2. Confirm `claude` is on `PATH` and supports `--bg` (`claude --help`).
3. Choose the launch folder: the workspace directory of the selected tracker
   item. In GitHub mode, confirm `git -C <folder> rev-parse HEAD` equals the
   predecessor checkpoint. Stop if it does not; do not stage or discard changes
   to force a match.
4. Decide isolation. `--bg` alone edits the launch folder in place. Pass
   `--worktree` when the successor must not touch the launch folder's working
   tree; the worktree starts at the launch folder's `HEAD` under
   `.claude/worktrees/`. Untracked files do not transfer; report them.
5. Permission mode is fixed by the contract: `--permission-mode auto
   --allow-dangerously-skip-permissions`. The session runs in `auto`; bypass is
   reachable with Shift+Tab after `claude attach` if it stalls in `blocked`.

## 2. Launch

Run from the launch folder. Title and prompt follow the fresh-task contract.

```bash
cd "<launch folder>" && claude --bg \
  --name "Issue #<number> -- <title>" \
  [--worktree] \
  --permission-mode auto --allow-dangerously-skip-permissions \
  [--model <model>] [--effort <low|medium|high>] \
  "<thin prompt>"
```

- Use `"Ticket <id> -- <title>"` as the name in local-ticket mode.
- Pass `--model` and `--effort` only when the tracker item specifies them.
  Omit both for `Routing: not specified` so configured defaults apply.
- Do not pass `--session-id`; read the identifier after launch (default until
  MG decides otherwise).
- **TTS variant (opt-in):** when MG asks for a spoken successor or the tracker
  item says so, route the session through the thinking-to-speech proxy with
  Claude Code's `env` setting on the same command; every other flag is
  unchanged:

  ```bash
  cd "<launch folder>" && claude --bg \
    --settings '{"env":{"ANTHROPIC_BASE_URL":"http://localhost:<port>"}}' ...
  ```

  A shell variable on the command (`ANTHROPIC_BASE_URL=... claude --bg`) does
  not work: `--bg` claims a spare process pre-forked by the Claude Code daemon,
  so the session never sees the launch command's environment. The
  `claude-tts` zsh alias is that same shell variable and is not used.
  Precondition: `curl -s -m 3 http://127.0.0.1:<port>/` must return
  `Live Thinking TTS Proxy is running.` before launch. If it does not, do not
  launch; report "proxy not running — start
  `python3 ~/Dev_Tools/log-tts/live_stream_proxy.py` first" and stop. Never
  start the proxy from the launcher. Port defaults to 8080; use the same port
  in the check and the setting. Default without a request stays silent.
- Never use `--continue`, `--resume --fork-session`, `--tmux`, the Agent tool,
  Workflow, or a Terminal.app launch. Those are not separate top-level tasks or
  are prohibited by the Terminal and Task Launch Policy.

Expected output: exit 0 and `backgrounded · <short id> · <name>`.

## 3. Verify the identifier

Never report an identifier that the local store does not show.

1. `claude agents --json` — find the entry whose `name` matches. Record its
   short `id`, full `sessionId`, `cwd`, and `state`. The `cwd` is the worktree
   path when `--worktree` was passed.
2. Transcript: `~/.claude/projects/<cwd-slug>/<sessionId>.jsonl` must exist,
   where `<cwd-slug>` is the session `cwd` with every `/` and `.` replaced by
   `-`. Its `permission-mode` line shows the applied mode; the `model`
   attachment shows the applied model.
3. If either check fails, report the launch as unverified and stop.

## 4. Report

Return both identifiers (`id` and `sessionId`), the session `cwd`, the starting
checkpoint, the applied permission mode, applied routing,
`TTS: proxy http://localhost:<port>` or `TTS: off`, and warnings. Give
the task reference link as
`vscode://local.antigravity-tab-launcher/resume?id=<short id>&host=claude`,
which opens `claude attach <short id>` in a VS Code terminal tab. Without
`host=claude` the link runs `agy --conversation` and cannot open the session.

## 5. Monitor and clean up

- `claude logs <id>` prints recent terminal output; `claude attach <id>` opens
  the session; `claude agents --json` shows `state`: `working`, `done`, or
  `blocked` (a permission prompt is waiting). Poll `state`, not `status`.
- `claude logs`, `stop`, and `rm` take the short `id` only; the full
  `sessionId` is rejected.
- `claude stop <id>` stops the session and keeps its worktree; `claude rm <id>`
  removes job state and the worktree. The transcript survives both.
