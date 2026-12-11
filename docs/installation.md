# Installation and Usage

> **Scope:** Phase 1 retrieval foundation. The control plane provides configuration,
> structured logging, safe command execution, and a version-aware knowledge/research
> system. It does **not** write, build, or run Minecraft mods yet, and there is no LLM
> research agent. Those capabilities remain planned; see
> [`development-plan.md`](development-plan.md).

## Requirements

- Python **3.12+** (includes SQLite FTS5)
- `git`
- `pip`
- Network access for `mcai knowledge bootstrap`

Java, Gradle, Docker, and Xvfb/Mesa are **not** required for Phases 0–1. They will be
needed for the build and runtime phases. Automatic YouTube fetching additionally needs
the optional `youtube-transcript-api` package.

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

## Knowledge base quick start

```bash
mcai knowledge init
mcai knowledge bootstrap
mcai knowledge stats
mcai knowledge search "biome modifier" --version 1.21.1 --loader neoforge
```

`bootstrap` fetches the curated real-source catalog (23 sources at the time of writing)
and stores 41 documents / 589 chunks with URLs and retrieval dates. The database is
local (`data/knowledge.db`, gitignored); the committed provenance manifest is
`knowledge/seed_manifest.json`. See [`../knowledge/README.md`](../knowledge/README.md)
for source types, version rules, verification levels, and all commands.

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

[knowledge]
database_path = "data/knowledge.db"
cache_dir = "data/cache"
user_agent = "MinecraftAIEngineer/0.1 (+research)"
request_timeout_seconds = 30
request_delay_seconds = 1.0
cache_ttl_seconds = 86400
max_download_bytes = 5000000
max_github_files = 25
chunk_size = 1200
chunk_overlap = 200
allowed_domains = [
  "minecraft.wiki", "docs.neoforged.net", "neoforged.net",
  "docs.minecraftforge.net", "minecraftforge.net",
  "docs.oracle.com", "docs.gradle.org",
  "github.com", "api.github.com", "raw.githubusercontent.com",
  "youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be",
  "minecraft.net", "www.minecraft.net",
]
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
| `MCAI_KNOWLEDGE_DB` | Knowledge database path. |
| `MCAI_KNOWLEDGE_CACHE_DIR` | HTTP response cache directory. |
| `MCAI_KNOWLEDGE_USER_AGENT` | User-Agent for research requests. |
| `MCAI_KNOWLEDGE_TIMEOUT` | Research request timeout in seconds. |
| `MCAI_KNOWLEDGE_DELAY` | Minimum delay between requests to one host. |
| `MCAI_KNOWLEDGE_CACHE_TTL` | HTTP cache lifetime in seconds. |
| `MCAI_KNOWLEDGE_MAX_DOWNLOAD` | Maximum bytes per downloaded document. |
| `MCAI_KNOWLEDGE_MAX_GITHUB_FILES` | Maximum GitHub files per source. |
| `MCAI_KNOWLEDGE_CHUNK_SIZE` | Knowledge chunk size in characters. |
| `MCAI_KNOWLEDGE_CHUNK_OVERLAP` | Knowledge chunk overlap in characters. |
| `MCAI_KNOWLEDGE_ALLOWED_DOMAINS` | Comma-separated research host allowlist. |

### Secrets

Never put API keys, tokens, or passwords in the config file. Read secrets from the
environment at the point of use. The command runner passes only variables named in
`env_allowlist` to child processes, and structured logs redact keys that look like
secrets (`token`, `secret`, `password`, `api_key`, `authorization`, and similar).

The GitHub connector reads `GITHUB_TOKEN` from the environment for higher API rate
limits. The token is used only in request headers; it is never stored in the knowledge
database, logs, or manifest.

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

## Knowledge and research

The knowledge base stores real sources in SQLite FTS5 with citations. It supports:

- **Source types:** official docs, Minecraft Wiki, GitHub source, YouTube transcripts,
  Java docs, Gradle docs, and local files.
- **Version separation:** exact versions, version families, and `general` knowledge.
- **Verification levels:** `verified` (official docs/source), `community` (wiki), and
  `unverified` (tutorials).
- **Provenance:** every source stores its URL and retrieval date.
- **Safe fetching:** domain allowlist, bounded downloads, rate limits, and caching.

To enable automatic YouTube transcript fetching (optional):

```bash
python -m pip install -e ".[knowledge]"
```

YouTube often blocks automated requests. If that happens, download or copy the
transcript and use `mcai knowledge add-youtube ... --transcript-file transcript.txt`.
The connector never invents a transcript.

## CLI reference

| Command | Purpose |
|---|---|
| `mcai version` | Print the installed version. |
| `mcai config show` | Print the resolved settings as JSON. |
| `mcai config check` | Validate settings and report the config source. |
| `mcai run [--cwd DIR] [--timeout SECONDS] [--json] -- CMD [ARGS...]` | Run a command under the policy. |
| `mcai knowledge init` | Create or verify the knowledge database. |
| `mcai knowledge bootstrap [--refresh] [--only FILTER] [--json]` | Fetch the curated real-source catalog. |
| `mcai knowledge add-web URL ...` | Fetch and index a documentation page. |
| `mcai knowledge add-github REPO ...` | Index source files from a GitHub repository. |
| `mcai knowledge add-youtube URL ...` | Index a YouTube transcript. |
| `mcai knowledge add-file PATH ...` | Index a local Markdown/text/HTML file. |
| `mcai knowledge search QUERY ...` | Search with citations, version/loader filters, and `--json`. |
| `mcai knowledge stats [--json]` | Show knowledge base counts. |
| `mcai knowledge sources [--json]` | List indexed sources and provenance. |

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
├── execution/        # Policy enforcement and the bounded runner
└── knowledge/        # Research connectors, FTS5 store, catalog, CLI
knowledge/            # Seed manifest and transcript excerpts
data/                 # Local knowledge DB/cache (gitignored)
tests/                # pytest suite
config/               # Example configuration
.github/workflows/    # CI (tests on Python 3.12 and 3.13)
```

## Development

```bash
python -m pytest -q          # run the test suite
python -m compileall -q src  # syntax check
```

The test suite uses real subprocesses rather than mocks for the execution layer. The
knowledge tests use a local HTTP server and an injected GitHub transport, so they do
not require internet access or a GitHub token.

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
- **`host ... is not in knowledge.allowed_domains`** — add the host to
  `knowledge.allowed_domains` or `MCAI_KNOWLEDGE_ALLOWED_DOMAINS`.
- **YouTube transcript fetch fails** — YouTube blocked the request; supply
  `--transcript-file` instead.
- **`no catalog sources matched`** — check the `--only` filter passed to
  `mcai knowledge bootstrap`.
- **Knowledge database locked** — close other `mcai knowledge` processes; SQLite uses
  WAL mode for concurrent reads.
