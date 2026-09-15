# Antigravity CLI IPC Task Adapter

Use this reference when `start-relayed-task` is invoked on an Antigravity CLI (`agy`) host or Gemini model harness. It defines how to initialize, dispatch, monitor, and interact with a separate top-level Antigravity agent session via Antigravity's native streaming IPC protocol.

---

## 1. Host Detection Preflight

Before resolving the task creator, detect whether you are running on an Antigravity CLI host:

1. **Host Indicators (harness, not binaries):**
   - `ANTIGRAVITY_CONVERSATION_ID` is set in the environment. Only the running Antigravity harness sets it (verified from a live `agy` session on 2026-09-15, alongside `ANTIGRAVITY_AGENT` and `ANTIGRAVITY_TRAJECTORY_ID`).
   - `CLAUDECODE` is not set and no `codex_app__*` tools are present; those hosts are checked first and take precedence.
   - An `agy` binary in `PATH`, `~/.local/bin/agy`, or `~/.gemini/antigravity-cli` is **not** a host indicator; it is installed on hosts that run other harnesses.
2. **Action:**
   - If Antigravity host indicators are met, use this IPC adapter to satisfy the semantic capability *“create a separate top-level task”*.
   - Never substitute a subagent (`invoke_subagent`), a conversation fork, or continuation in the launcher's thread.

---

## 2. Top-Level Adapter Contract Mapping

| Relay Concept | Codex App Mapping | Antigravity CLI IPC Mapping |
| :--- | :--- | :--- |
| **Task Identifier** | `threadId` | `init.conversation_id` (UUID generated on launch) |
| **Workspace Directory** | `projectId` | Active working directory (`cwd`) or `--add-dir` |
| **Repository Kind** | `isGitRepository` | Git repository detected in `cwd` |
| **Title / Scope** | `create_thread.title` | Preamble header in thin prompt (`Ticket <id> -- <title>`) |
| **Thin Prompt Dispatch** | `create_thread.prompt` | NDJSON `{"event":"user","message":{"content":...}}` on `stdin` |
| **Autonomous Permissions** | Pre-authorized sandbox | `--dangerously-skip-permissions` (`permission_mode: always-proceed`) |
| **Target Model** | `create_thread.model` | `--model <model_slug>` CLI flag |
| **Reasoning Effort** | `create_thread.thinking` | `--effort <low\|medium\|high>` CLI flag |
| **Multi-Turn Turns** | `add_message` | Subsequent NDJSON frames on open `stdin` stream |
| **Session Persistence** | Remote thread database | `~/.gemini/antigravity-cli/brain/<conversation_id>/` |

---

## 3. Verified IPC Protocol (`stream-json`)

Antigravity CLI v1.1.15+ provides a dedicated bi-directional streaming IPC mode:
`--input-format stream-json --output-format stream-json`.

Unlike single-shot print mode (`agy -p` / `--print`), which runs one turn and terminates (`os.Exit(0)`), `stream-json` keeps the process alive on `stdin`, maintains full episodic context, and runs one turn per incoming NDJSON line.

### A. Process Invocation
```bash
agy --input-format stream-json \
    --output-format stream-json \
    --dangerously-skip-permissions \
    --print-timeout 60m \
    [--model <model_slug>] \
    [--effort <low|medium|high>]
```
*Note: Always pass `--print-timeout 60m` (or longer) for autonomous tasks; the default `5m0s` timeout will forcibly truncate long multi-step turns. Models such as `claude-*` do not support the `--effort` flag; omit `--effort` when dispatching to Claude models.*

> [!CAUTION]
> **ANTI-FABRICATION RULE — DO NOT COPY DOCUMENTATION IDENTIFIERS:**
> NEVER copy example UUIDs or fabricate a Task ID from this documentation.
> The Task ID must be captured dynamically from the live `init` event emitted by `agy` on `stdout`.
> Emitting an example UUID (such as from docs) without a running process is a critical failure.

### B. Handshake (`agy` -> stdout)
Immediately upon launch, `agy` writes an initialization object to `stdout`:
```json
{
  "event": "init",
  "conversation_id": "<dynamically_generated_uuid>",
  "init": {
    "cwd": "/path/to/workspace",
    "tools": ["run_command", "view_file", "replace_file_content", ...],
    "permission_mode": "always-proceed"
  }
}
```
**Capture `conversation_id` dynamically** from this event. It serves as the official Task Identifier for the relay receipt. Verify that `~/.gemini/antigravity-cli/brain/<conversation_id>` exists before reporting.

### C. Inbound Message Frame (stdin -> `agy`)
Every turn sent to `agy` must be a newline-delimited JSON object conforming strictly to:
```json
{"event": "user", "message": {"content": "<thin_prompt>"}}\n
```
*Do not send raw strings or omit the `message` object, or `agy` will return a decode error.*

### D. Outbound Event Stream (`agy` -> stdout)
As the spawned agent runs, it emits real-time NDJSON events on `stdout`:
1. `step_update`: Real-time lifecycle updates for user input, agent response text deltas, and tool executions:
   - `{"event": "step_update", "step_update": {"step_type": "user_input", "state": "DONE"}}`
   - `{"event": "step_update", "step_update": {"step_type": "agent_response", "text_delta": "..."}}`
   - `{"event": "step_update", "step_update": {"step_type": "tool", "tool_name": "...", "state": "ACTIVE"}}`
   - `{"event": "step_update", "step_update": {"step_type": "tool", "state": "DONE"}}`
2. `result`: Marks the boundary/completion of the current turn:
   ```json
   {
     "event": "result",
     "result": {
       "conversation_id": "<dynamically_generated_uuid>",
       "status": "SUCCESS",
       "response": "<final markdown response text>",
       "duration_seconds": 12.4,
       "usage": {"input_tokens": 18200, "output_tokens": 420, "total_tokens": 18620}
     }
   }
   ```

---

## 4. Multi-Turn Steering & Lifecycle

1. **Staying Alive Across Turns:**
   The `agy` process does **not** exit when `result` is emitted. It remains waiting on `stdin`.
2. **Follow-Up Messaging:**
   If the orchestrator needs to provide follow-up feedback (e.g. requesting test suite output, clarifying requirements, or conducting acceptance review), write another NDJSON frame to `stdin`:
   ```json
   {"event": "user", "message": {"content": "Now run pytest tests/acceptance and report results."}}\n
   ```
   Read the stream until the next `result` event.
3. **Clean Termination:**
   When the session or handoff turn is complete (after receiving the `result` event), close `stdin` (EOF). `agy` cleanly terminates with returncode `0`, leaving all transcripts and artifacts persisted under `~/.gemini/antigravity-cli/brain/<conversation_id>/`.

> [!WARNING]
> **PREVENT PREMATURE EOF (PROCESS LIFECYCLE RULE):**
> Closing `stdin` or terminating the parent driver script BEFORE the `result` event arrives causes `agy` to receive EOF and terminate immediately, aborting the turn before any code is written or verified. The driver MUST keep `stdin` open and stream `proc.stdout` until `result` is received.

---

## 5. Execution Options: Python Driver vs. Shell Pipeline

When executing from `start-relayed-task`, you can run the adapter in one of two ways:

### Option 1: Inline Python Driver (Recommended for Multi-Turn Control)
Run a lightweight python script via `run_command` that manages `subprocess.Popen`, dispatches the thin prompt, captures the `conversation_id`, and monitors turns:

```python
import subprocess
import json
import sys

cmd = [
    "agy",
    "--input-format", "stream-json",
    "--output-format", "stream-json",
    "--dangerously-skip-permissions",
    "--print-timeout", "60m"
]
if selected_model:
    cmd.extend(["--model", selected_model])
    # Note: claude-* models reject the --effort flag with exit code 1.
    if selected_effort and not selected_model.startswith("claude-"):
        cmd.extend(["--effort", selected_effort])

proc = subprocess.Popen(
    cmd,
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    text=True,
    bufsize=1
)

# 1. Resilient handshake: find init event and capture conversation_id
task_id = None
for line in proc.stdout:
    line = line.strip()
    if not line:
        continue
    try:
        data = json.loads(line)
        if data.get("event") == "init":
            task_id = data.get("conversation_id")
            break
    except json.JSONDecodeError:
        continue

if not task_id:
    proc.terminate()
    err = proc.stderr.read() if proc.stderr else "Unknown startup error"
    raise RuntimeError(f"Failed to initialize Antigravity CLI session: {err}")

# 2. Dispatch thin prompt as strict NDJSON frame
msg = json.dumps({"event": "user", "message": {"content": thin_prompt}}) + "\n"
proc.stdin.write(msg)
proc.stdin.flush()

# 3. Stream step_updates until result event
turn_result = None
for line in proc.stdout:
    line = line.strip()
    if not line:
        continue
    try:
        evt = json.loads(line)
        if evt.get("event") == "step_update":
            # Optional: monitor or log step_update deltas in real time
            pass
        elif evt.get("event") == "result":
            turn_result = evt.get("result", {})
            break
    except json.JSONDecodeError:
        continue

# 4. Finalize or send subsequent turns
proc.stdin.close()
proc.wait(timeout=30)
```

### Option 2: Background Task Relay with Detached IPC
If delegating execution to run in the background, launch the python driver as a managed background task (`manage_task`), capturing the task ID from stdout and verifying the starting checkpoint.

---

## 6. Thin Prompt Construction

When composing the initial prompt dispatched via NDJSON, enforce the standard thin prompt contract:

```markdown
# Ticket <id> -- <live ticket title>

- Tracker Authority: <absolute_path_or_url>
- Predecessor State: <relay_path_or_local_checkpoint>
- Starting Checkpoint: <git_head_sha_or_local_checkpoint>
- Applied Routing: <model_and_effort>

## Directives
1. Read the live tracker item as your sole objective and acceptance authority.
2. Read the predecessor state before editing.
3. Revalidate mutable facts and verify your starting checkpoint before making changes.
4. Implement and verify only the selected tracker item.
5. Do NOT select or launch a successor task.
```

---

## 7. Returning the Standard Relay Receipt

Regardless of whether Codex App or Antigravity CLI is the host, return only the standard relay receipt:

```text
Task ID: [<conversation_id>](vscode://local.antigravity-tab-launcher/resume?id=<conversation_id>)
Selected Tracker Item: <ticket_path_or_issue_url>
Starting Checkpoint: <git_head_sha_or_local_checkpoint>
Applied Routing: <model_and_effort_or_Routing: not specified>
Material Warnings:
- <any warnings carried from successor resolution, routing, or worktree state>
```
