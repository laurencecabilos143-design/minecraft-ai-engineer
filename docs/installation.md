# Installation and Usage

> **Scope:** Phase 0 foundation. The control plane currently provides configuration
> management, structured logging, and a safe command runner. It does **not** research,
> write, build, or run Minecraft mods yet. Those capabilities remain planned; see
> [`development-plan.md`](development-plan.md).

## Requirements

- Python **3.12+**
- `git`
- `pip`

Java, Gradle, Docker, and Xvfb/Mesa are **not** required for Phase 0. They will be
needed for the build and runtime phases.

## Install

```bash
git clone https://github.com/laurencecabilos143-design/minecraft-ai-engineer.git
cd minecraft-ai-engineer

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

The editable install provides the `mcai` command. If your shell cannot find it, use
`python -m mcai` instead.

## Verify

```bash
mcai version
python -m pytest -q
```

Expected: the version is printed and all tests pass.

## Quick start

```bash
# Show the resolved configuration as JSON.
mcai config show

# Validate configuration and report which file (or defaults) is in use.
mcai config check

# Deny-by-default: this is rejected until python is allowlisted.
mcai run -- python -c "print('hello')"
```

The last command exits with code `2` and prints:

```text
error: no executables are allowed; configure execution.allowed_executables
```

That is intentional. Commands only run after they pass the execution policy.

## Configuration

Settings are resolved in this order, with later sources winning:

1. Built-in defaults.
2. A TOML file.
3. `MCAI_*` environment variables.

The config file is chosen in this order:

1. `--config PATH` (must exist).
2. `MCAI_CONFIG` (must exist).
3. `config/mcai.toml` if it exists.
4. Built-in defaults.

Copy [`config/mcai.example.toml`](../config/mcai.example.toml) to
`config/mcai.toml` to get started. Local `config/mcai.toml` is gitignored.

```toml
environment = "development"
log_level = "INFO"
log_format = "json"        # "json" or "text"

[execution]
allowed_executables = ["java", "gradle", "git"]
denied_executables = ["bash", "sh", "sudo", "rm", "dd", "mkfs", "shutdown", "reboot"]
timeout_seconds = 120
max_output_bytes = 1000000
env_allowlist = ["PATH", "HOME", "LANG", "JAVA_HOME", "GRADLE_USER_HOME"]
# workspace_root = "/absolute/path/to/workspaces"
```

### Environment overrides

| Variable | Effect |
|---|---|
| `MCAI_CONFIG` | Path to the TOML config file. |
| `MCAI_ENVIRONMENT` | `development`, `test`, or `production`. |
| `MCAI_LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, or `CRITICAL`. |
| `MCAI_LOG_FORMAT` | `json` or `text`. |
| `MCAI_WORKSPACE_ROOT` | Root directory that command working directories must stay inside. |
| `MCAI_EXEC_ALLOWED` | Comma-separated executable allowlist. |
| `MCAI_EXEC_DENIED` | Comma-separated executable denylist. |
| `MCAI_EXEC_TIMEOUT` | Default command timeout in seconds. |
| `MCAI_EXEC_MAX_OUTPUT` | Maximum captured bytes per output stream. |
| `MCAI_EXEC_ENV_ALLOWLIST` | Comma-separated environment variables passed to children. |

### Secrets

Never put API keys, tokens, or passwords in the config file. Read secrets from the
environment at the point of use. The command runner passes only variables named in
`env_allowlist` to child processes, and structured logs redact keys that look like
secrets (`token`, `secret`, `password`, `api_key`, `authorization`, and similar).

## Safe command execution

`SafeCommandRunner` (used by `mcai run`) enforces:

- **Deny-by-default allowlist.** With no allowlist entries, every command is rejected.
- **Denylist wins.** Shells and destructive system tools are rejected even if allowlisted.
- **No shell.** Commands are `argv` lists executed with `shell=False`.
- **Timeouts.** The whole process group is killed on timeout.
- **Bounded output.** Each stream is capped at `max_output_bytes` and marked truncated.
- **Working-directory confinement.** If `workspace_root` is set, commands cannot run outside it.
- **Environment filtering.** Only allowlisted variables reach the child.
- **Minimal audit logs.** Logs record the executable, argument count, duration, exit code,
  and output sizes. Argument contents are not logged to avoid leaking secrets.

The runner is a guardrail, **not a sandbox**. Real build and Minecraft workloads still
need container isolation, resource quotas, and network egress controls as described in
[`architecture.md`](architecture.md).

## CLI reference

| Command | Purpose |
|---|---|
| `mcai version` | Print the installed version. |
| `mcai config show` | Print the resolved settings as JSON. |
| `mcai config check` | Validate settings and report the config source. |
| `mcai run [--cwd DIR] [--timeout SECONDS] [--json] -- CMD [ARGS...]` | Run a command under the policy. |

Exit codes:

- `0` — command succeeded.
- `2` — configuration or policy error.
- `124` — command timed out.
- other — the child's exit code (signals map to `128 + signal`).

## Project layout

```text
src/mcai/
├── cli.py            # Command-line entry point
├── config/           # Settings, TOML/env loading, validation, secrets
├── logging/          # JSON/text structured logging, context, redaction
└── execution/        # Policy enforcement and the bounded runner
tests/                # pytest suite
config/               # Example configuration
.github/workflows/    # CI (tests on Python 3.12 and 3.13)
```

## Development

```bash
python -m pytest -q          # run the test suite
python -m compileall -q src  # syntax check
```

The test suite uses real subprocesses rather than mocks for the execution layer.

## Troubleshooting

- **`mcai: command not found`** — use `python -m mcai`, or activate the virtualenv.
- **`error: no executables are allowed`** — add the executable to
  `execution.allowed_executables`.
- **`error: working directory is outside the workspace root`** — run with `--cwd`
  inside the configured `workspace_root`.
- **`error: environment variable is not allowed by policy`** — add the variable to
  `execution.env_allowlist`.
- **A command was killed** — it exceeded `timeout_seconds`; the result reports
  `timed_out: true`.
