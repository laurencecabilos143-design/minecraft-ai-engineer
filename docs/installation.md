# Installation and Usage

> **Scope:** Phase 3 safe-build foundation. The control plane provides configuration,
> structured logging, safe command execution, a version-aware knowledge base with FTS5
> + hybrid vector retrieval, cited `mcai research`, grounded `mcai ask`, project/code
> inspection and safe editing, and safe Gradle build inspection/execution. `mcai project
> inspect/index` detects Gradle/Java projects, Forge/NeoForge versions, dependencies, mod
> metadata, Java symbols, and relationships. `mcai code
> explain/search/diff/apply/rollback` navigates source and applies path-confined,
> explicitly approved edits with diffs and backups. `mcai build
> inspect/setup/run/clean/report` checks Java/Gradle compatibility, runs only allowlisted
> Gradle tasks through the safe runner, retains logs/reports, and extracts diagnostics.
> The default vector provider is offline feature hashing, not a neural semantic model;
> the default LLM provider is `none`. The system does **not** generate Java, run an
> autonomous fix loop, or launch Minecraft yet. The build runner is a guardrail, not a
> container sandbox; real builds should run in an isolated container. See
> [`development-plan.md`](development-plan.md).

## Requirements

- Python **3.12+** (includes SQLite FTS5)
- `git`
- `pip`
- Network access for `mcai knowledge bootstrap`
- No paid API key is required for FTS, the offline `local-hash` embeddings, or the
  default extractive `mcai ask` path
- A remote neural embedding provider is optional; its key is read from an environment
  variable named in `[embeddings]`
- A grounded LLM provider is optional; its key is read from an environment variable
  named in `[llm]`

Java and Gradle are **not** required for installation, tests, knowledge commands, or
`mcai build inspect/setup/report`. They are required for `mcai build run` and `mcai
build clean`; the commands use the project Gradle wrapper when executable and otherwise
fall back to `gradle` on `PATH`. Docker is not used by this phase. Xvfb/Mesa are only
for the future runtime phase. Automatic YouTube fetching additionally needs the
optional `youtube-transcript-api` package.

The Phase 3 build commands execute project Gradle logic through the safe runner. They
are not a container sandbox. Run only trusted projects until container isolation is
implemented, and do not treat a successful build as proof that the mod is correct.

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
mcai knowledge search "biome modifier" --version 1.21.1 --loader neoforge --hybrid
mcai research "How do I create a custom biome?" \
  --minecraft-version 1.21.1 --loader neoforge
mcai ask "How do I create a custom biome?" \
  --minecraft-version 1.21.1 --loader neoforge
mcai ask "How do I create a custom biome?" \
  --minecraft-version 1.21.1 --loader neoforge --extractive
```

## Project and code quick start

```bash
# Inspect a selected project. Nothing outside --project is read or written.
mcai project inspect --project tests/fixtures/neoforge_1_21_1
mcai project index --project tests/fixtures/neoforge_1_21_1 --json

# Search and explain structural Java symbols.
mcai code search --project tests/fixtures/neoforge_1_21_1 biome
mcai code search --project tests/fixtures/neoforge_1_21_1 BiomeModifier --kind type
mcai code explain --project tests/fixtures/neoforge_1_21_1 --type ExampleBiomeModifier

# Attach cited knowledge-base passages and symbol checks.
mcai code explain --project tests/fixtures/neoforge_1_21_1 \
  --type ExampleBiomeModifier --research

# Review a change first. apply refuses to write without --approve.
mcai code diff --project /path/to/project \
  --file src/main/java/com/example/ExampleMod.java --content-file replacement.txt
mcai code apply --project /path/to/project \
  --file src/main/java/com/example/ExampleMod.java --content-file replacement.txt --approve

# Restore the backup created by apply.
mcai code rollback --project /path/to/project \
  --backup .mcai/backups/YYYYMMDDTHHMMSSffffffZ --approve
```

`--file`, `--content-file`, and `--backup` must resolve inside `--project`; symlink
escapes are rejected. `apply` writes atomically and stores the previous file under
`.mcai/backups`. `--create` allows a new file. Use `--json` for machine-readable output.

## Build quick start

Build commands are deny-by-default like `mcai run`: the wrapper or `gradle` must be in
`execution.allowed_executables`. Add `gradlew` to the example configuration.

```toml
[execution]
allowed_executables = ["gradlew", "gradle"]
timeout_seconds = 300
max_output_bytes = 2000000
env_allowlist = ["PATH", "HOME", "LANG", "JAVA_HOME", "GRADLE_USER_HOME"]
```

```bash
# Inspect Java/JDK, Gradle wrapper, loader, dependencies, and Java compatibility.
mcai build inspect --project /path/to/project
mcai build inspect --project /path/to/project --json

# Write local metadata only; no project configuration is edited.
mcai build setup --project /path/to/project

# Run only allowlisted tasks. The project wrapper is used when executable.
mcai build run --project /path/to/project --task compileJava
mcai build run --project /path/to/project --task build --offline --stacktrace
mcai build run --project /path/to/project --task compileJava --json

# Clean requires explicit approval because it deletes build outputs.
mcai build clean --project /path/to/project --approve

# Show the latest retained report; attach cited documentation if a DB exists.
mcai build report --project /path/to/project
mcai build report --project /path/to/project --research --db data/knowledge.db
```

Allowed tasks are `help`, `tasks`, `projects`, `properties`, `dependencies`,
`buildEnvironment`, `compileJava`, `compileTestJava`, `compileKotlin`,
`compileTestKotlin`, `processResources`, `processTestResources`, `classes`,
`testClasses`, `test`, `check`, `assemble`, `jar`, `build`, and `clean`. `runClient`
and `runServer` are intentionally rejected because Minecraft launching is not part of
this phase.

Logs and reports are stored under `.mcai/build/runs/<UTC timestamp>/` as `stdout.log`,
`stderr.log`, `report.json`, and `report.md`. They are gitignored with `.mcai/`.
Output is redacted for secret-looking assignments and configured secret values before
storage. A build is reported successful only when Gradle exits `0` and prints
`BUILD SUCCESSFUL`; a timeout or an unconfirmed zero exit is not success.

`mcai build setup` writes only `.mcai/build/environment.json`. It does not modify
`build.gradle`, `settings.gradle`, `gradle.properties`, or any other project
configuration. Do not treat the bundled Forge/NeoForge fixtures as runnable mods; they
are metadata/source samples.

`bootstrap` fetches the curated catalog (34 source specs, expanded to 52 stored sources
at the time of writing), stores 52 documents / 677 chunks with URLs and retrieval dates,
and then builds local embeddings (677 `local-hash` vectors at the time of writing). Use
`--no-embed` to skip embedding generation. The database is local and gitignored
(`data/knowledge.db`); the committed provenance manifest is
`knowledge/seed_manifest.json`. See
[`../knowledge/README.md`](../knowledge/README.md) for source types, version rules,
verification levels, embedding providers, and all commands.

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
allowed_executables = ["java", "gradle", "gradlew", "git"]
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

[embeddings]
provider = "local-hash"       # none | local-hash | openai
model = "local-hash-v1"
dimensions = 512
# Required only for provider = "openai", e.g. https://api.openai.com/v1
base_url = ""
# The key is read from this environment variable; never put the key in this file.
api_key_env = "MCAI_EMBEDDINGS_API_KEY"
timeout_seconds = 30
batch_size = 32
hybrid_weight = 0.5
candidate_limit = 60

[llm]
provider = "none"             # none | openai
model = "gpt-4o-mini"
base_url = "https://api.openai.com/v1"
# The key is read from this environment variable; never put the key in this file.
api_key_env = "MCAI_LLM_API_KEY"
timeout_seconds = 60
max_tokens = 1200
temperature = 0.2
max_sources = 8
max_source_chars = 4000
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
| `MCAI_EMBEDDINGS_PROVIDER` | `none`, `local-hash`, or `openai`. |
| `MCAI_EMBEDDINGS_MODEL` | Embedding model name. |
| `MCAI_EMBEDDINGS_DIMENSIONS` | Vector dimensions (8–4096). |
| `MCAI_EMBEDDINGS_BASE_URL` | OpenAI-compatible base URL; required for `openai`. |
| `MCAI_EMBEDDINGS_API_KEY_ENV` | Environment variable that holds the provider key. |
| `MCAI_EMBEDDINGS_TIMEOUT` | Embedding request timeout in seconds. |
| `MCAI_EMBEDDINGS_BATCH_SIZE` | Chunks per embedding request. |
| `MCAI_EMBEDDINGS_HYBRID_WEIGHT` | Vector weight in hybrid ranking (0–1). |
| `MCAI_EMBEDDINGS_CANDIDATE_LIMIT` | Maximum vector candidates considered. |
| `MCAI_LLM_PROVIDER` | `none` or `openai`. |
| `MCAI_LLM_MODEL` | Chat-completion model name. |
| `MCAI_LLM_BASE_URL` | OpenAI-compatible base URL. |
| `MCAI_LLM_API_KEY_ENV` | Environment variable that holds the LLM key. |
| `MCAI_LLM_TIMEOUT` | LLM request timeout in seconds. |
| `MCAI_LLM_MAX_TOKENS` | Maximum generated tokens. |
| `MCAI_LLM_TEMPERATURE` | Sampling temperature (0–2). |
| `MCAI_LLM_MAX_SOURCES` | Maximum numbered sources in the prompt. |
| `MCAI_LLM_MAX_SOURCE_CHARS` | Maximum characters per source excerpt. |

### Secrets

Never put API keys, tokens, or passwords in the config file. Read secrets from the
environment at the point of use. The command runner passes only variables named in
`env_allowlist` to child processes, and structured logs redact keys that look like
secrets (`token`, `secret`, `password`, `api_key`, `authorization`, and similar).

The embedding provider reads its key from the environment variable named by
`embeddings.api_key_env` (default `MCAI_EMBEDDINGS_API_KEY`). The key is held only in
memory and is never stored, logged, or printed. The offline `local-hash` provider needs
no key.

The grounded LLM provider reads its key from the environment variable named by
`llm.api_key_env` (default `MCAI_LLM_API_KEY`). It is held only in memory, never placed
in a request log or `repr`, and never written to the database. If the key is missing or
the provider fails, `mcai ask` falls back to the deterministic extractive answer.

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

The knowledge base stores real sources in SQLite with FTS5 and optional vector
embeddings. It supports:

- **Source types:** official docs, Minecraft Wiki, GitHub source, YouTube transcripts,
  Java docs, Gradle docs, and local files.
- **Version separation:** exact versions, version families, and `general` knowledge.
- **Verification levels:** `verified` (official docs/source), `community` (wiki), and
  `unverified` (tutorials).
- **Provenance:** every source stores its URL and retrieval date.
- **Safe fetching:** domain allowlist, bounded downloads, rate limits, and caching.
- **Hybrid retrieval:** FTS5 plus cosine similarity over stored embeddings, with
  configurable `hybrid_weight`; if embeddings are absent or fail, FTS is used.
- **Cited research:** `mcai research` returns an extractive answer with source numbers,
  URLs, versions, loaders, verification levels, conflict warnings, and an explicit
  insufficient-knowledge response.

### Embeddings

The default provider is `local-hash`: deterministic feature hashing over word unigrams
and bigrams. It is offline, fast, and key-free, but it is **lexical, not a neural
semantic model**. To use real neural embeddings, configure any OpenAI-compatible
`/embeddings` endpoint:

```toml
[embeddings]
provider = "openai"
model = "your-embedding-model"
dimensions = 1536
base_url = "https://api.openai.com/v1"
api_key_env = "MCAI_EMBEDDINGS_API_KEY"
```

Then export the key and build vectors:

```bash
export MCAI_EMBEDDINGS_API_KEY=...   # do not put the key in a file
mcai knowledge embed
mcai knowledge stats --json
```

Changing the provider, model, or dimensions requires `mcai knowledge embed --refresh`
so stored vectors match the active provider. `mcai knowledge embed` is idempotent for
unchanged chunks and can be limited with `--limit` for a first batch.

### Research command

```bash
mcai research "How do I create a custom biome?" \
  --minecraft-version 1.21.1 --loader neoforge
```

Options: `--limit`, `--strict` (exact version only), `--verified-only`, `--fts-only`,
`--json`, and `--db`. The command requires a Minecraft version and loader so it cannot
silently mix Forge and NeoForge instructions. If the stored knowledge is insufficient,
it says so instead of inventing an answer.

### Grounded `mcai ask`

`mcai ask` uses the same retrieval and version/loader filters as `mcai research`, then
optionally sends numbered passages to an OpenAI-compatible chat-completion provider.
The default is extractive:

```bash
mcai ask "How do I create a custom biome?" \
  --minecraft-version 1.21.1 --loader neoforge --extractive
```


To enable grounded LLM generation:

```toml
[llm]
provider = "openai"
model = "your-model"
base_url = "https://api.openai.com/v1"
api_key_env = "MCAI_LLM_API_KEY"
```

```bash
export MCAI_LLM_API_KEY=...   # do not put the key in a file
mcai ask "How do I create a custom biome?" \
  --minecraft-version 1.21.1 --loader neoforge
```

The generated answer is accepted only when every `[n]` citation refers to a supplied
source and every URL in the answer body matches a retrieved source. Unknown citations,
unknown URLs, uncited answers, empty retrieval, missing keys, and provider failures
fall back to the extractive answer with a visible grounding note. Generated Java
examples are illustrative and are not compiled or executed. Retrieved code is treated
as data and is never executed.

Options: `--limit`, `--strict`, `--verified-only`, `--fts-only`, `--extractive`,
`--json`, and `--db`.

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
| `mcai knowledge bootstrap [--refresh] [--only FILTER] [--no-embed] [--json]` | Fetch the curated real-source catalog and build embeddings. |
| `mcai knowledge add-web URL ...` | Fetch and index a documentation page. |
| `mcai knowledge add-github REPO ...` | Index source files from a GitHub repository. |
| `mcai knowledge add-youtube URL ...` | Index a YouTube transcript. |
| `mcai knowledge add-file PATH ...` | Index a local Markdown/text/HTML file. |
| `mcai knowledge search QUERY ... [--hybrid]` | Search with citations, version/loader filters, optional hybrid ranking, and `--json`. |
| `mcai knowledge stats [--json]` | Show knowledge base counts. |
| `mcai knowledge sources [--json]` | List indexed sources and provenance. |
| `mcai knowledge embed [--refresh] [--limit N] [--json]` | Build or refresh embeddings for stored chunks. |
| `mcai research QUESTION --minecraft-version V --loader L ...` | Answer with cited, version/loader-safe passages. |
| `mcai ask QUESTION --minecraft-version V --loader L ...` | Grounded LLM answer or extractive fallback, with citation/URL validation. |
| `mcai project inspect --project DIR [--json]` | Detect Gradle/Java structure, Minecraft/Forge/NeoForge versions, dependencies, and mod metadata. |
| `mcai project index --project DIR [--json]` | Build and print the Java symbol/relationship index. |
| `mcai code search --project DIR QUERY [--kind K] [--category C] [--json]` | Search types, methods, fields, imports, and files; aliases like `biome` and `tree` are accepted. |
| `mcai code explain --project DIR (--file F \| --type T \| --symbol S) [--research] [--json]` | Explain a file/type/symbol, optionally with cited research and symbol checks. |
| `mcai code diff --project DIR --file F (--content TEXT \| --content-file F) [--create] [--json]` | Preview a unified diff without writing. |
| `mcai code apply --project DIR --file F (...) --approve [--json]` | Apply an approved change atomically and create a backup. |
| `mcai code rollback --project DIR --backup DIR --approve [--json]` | Restore or remove the file recorded in a backup. |
| `mcai build inspect --project DIR [--json]` | Detect Java/JDK, Gradle wrapper, loader, dependencies, and Java compatibility. |
| `mcai build setup --project DIR [--json]` | Write local `.mcai/build/environment.json` metadata without editing project config. |
| `mcai build run --project DIR [--task TASK ...] [--timeout S] [--offline] [--stacktrace] [--approve] [--json]` | Run allowlisted Gradle tasks through the safe runner; `clean` requires `--approve`. |
| `mcai build clean --project DIR --approve [--timeout S] [--offline] [--stacktrace] [--json]` | Run the allowlisted `clean` task with explicit approval. |
| `mcai build report --project DIR [--run ID] [--research] [--db PATH] [--json]` | Show the latest retained build report; optionally attach cited documentation. |

Exit codes:

- `0` — command succeeded (for `build`, Gradle exited 0 and printed `BUILD SUCCESSFUL`).
- `1` — `mcai build` completed but was not confirmed successful, or a retained report
  describes a failed build.
- `2` — configuration, policy, project, or approval error.
- `124` — `mcai run` child timed out.
- other — the child's exit code (signals map to `128 + signal`).

## Project layout

```text
src/mcai/
├── cli.py            # Command-line entry point
├── config/           # Settings, TOML/env loading, validation, secrets
├── logging/          # JSON/text structured logging, context, redaction
├── execution/        # Policy enforcement and the bounded runner
├── knowledge/        # Connectors, FTS5 + hybrid store, embeddings, answer composer, catalog, CLI
├── llm/              # Provider interface, OpenAI-compatible client, grounded generation
├── project/          # Gradle detection, Java parser/index, safe edits, code CLI
└── build/            # Java/Gradle checks, allowlisted tasks, logs, diagnostics, build CLI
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
  inside the configured root, or set `execution.workspace_root`.
- **`error: executable is not in the allowlist: .../gradlew`** — add `gradlew` (and
  `gradle` for fallback) to `execution.allowed_executables`.
- **`error: Java N is too old...`** — set `JAVA_HOME` to the required JDK: Java 17 for
  Forge 1.20.1, Java 21 for NeoForge 1.21.1.
- **`error: no Gradle wrapper or gradle executable was found`** — add the project
  wrapper or install Gradle, and allowlist it.
- **`Build timed out`** — increase `--timeout` or the execution timeout, or run a
  narrower task such as `compileJava`.
- **`unconfirmed` build status** — Gradle exited 0 without `BUILD SUCCESSFUL`; inspect
  the retained logs and report instead of treating it as a pass.
- **`error: environment variable is not allowed by policy`** — add the variable to
  `execution.env_allowlist`.
- **A command was killed** — it exceeded `timeout_seconds`; the result reports
  `timed_out: true`.
- **`host ... is not in knowledge.allowed_domains`** — add the host to
  `knowledge.allowed_domains` or `MCAI_KNOWLEDGE_ALLOWED_DOMAINS`.
- **`mcai ask` says no LLM provider is configured** — set `[llm].provider = "openai"`,
  or use `--extractive` to make that choice explicit.
- **`mcai ask` says the API key is not set** — export the variable named by
  `llm.api_key_env` (default `MCAI_LLM_API_KEY`); never put the key in the config file.
- **`mcai ask` falls back with a grounding error** — the model cited an unknown source
  number, added a URL that was not retrieved, or returned no citations. The extractive
  answer is shown instead; retry or use `mcai research`.
- **YouTube transcript fetch fails** — YouTube blocked the request; supply
  `--transcript-file` instead.
- **`no catalog sources matched`** — check the `--only` filter passed to
  `mcai knowledge bootstrap`.
- **Knowledge database locked** — close other `mcai knowledge` processes; SQLite uses
  WAL mode for concurrent reads.
