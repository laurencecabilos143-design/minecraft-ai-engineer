# Installation and Usage

> **Scope:** Phase 8 mobile control interface foundation. The control plane
> provides configuration, structured logging, safe command execution, a version-aware
> knowledge base with FTS5 + hybrid vector retrieval, cited `mcai research`, grounded
> `mcai ask`, project/code inspection and safe editing, safe Gradle build
> inspection/execution, a container runtime layer, a vision-analysis layer, an
> approval-gated host execution/screenshot-capture layer, and a bounded improvement
> engine with local experiment memory. `mcai project inspect/index`
> detects Gradle/Java projects, Forge/NeoForge versions, dependencies, mod metadata, Java
> symbols, and relationships. `mcai code explain/search/diff/apply/rollback` navigates
> source and applies path-confined, explicitly approved edits with diffs and backups.
> `mcai build inspect/setup/run/clean/report` checks Java/Gradle compatibility, runs only
> allowlisted Gradle tasks through the safe runner, retains logs/reports, and extracts
> diagnostics. `mcai runtime inspect/prepare/launch/status/stop/capture/analyze/report`
> detects Java and launch configurations, snapshots projects outside the source tree,
> constructs network-isolated and resource-limited container commands, can run a fixed
> Gradle client/server command on a trusted host, captures the current Minecraft
> viewpoint through X11/`xdotool`, and collects evidence. `mcai vision
> inspect/analyze/compare/report` validates screenshots and reference images, locates
> runtime evidence, calls a replaceable image-capable provider when configured, separates
> observations from guesses, and writes structured reports. `mcai improve
> plan/review/apply/run/status/history/rollback` adds project understanding, cited
> planning, LLM proposal generation, path-scoped review, approval-gated transactional
> edits with rollback, a bounded build/correction loop, optional runtime screenshot
> evaluation, and local experiment records under `.mcai/improve/`. `mcai mobile serve`
> adds a loopback-first, token-authenticated HTTP API and responsive mobile dashboard
> with CSRF protection, rate/body limits, task submission/polling, proposal diff review
> and explicit approval, build/runtime/vision views, a validated screenshot gallery, and
> experiment history. The default vector
> provider is offline feature hashing, not a neural semantic model; the default LLM and
> vision providers are `none`. The improvement loop is a bounded foundation, not a
> validated autonomous engineer: it has only been tested with fake LLM/build components
> and source fixtures. No runtime image is bundled, the Docker daemon is unavailable
> here, and no real Minecraft launch, world generation, or real screenshot has been
> verified. The host backend is not a sandbox and is disabled by default. No live image
> model has processed a real screenshot. The mobile interface has been tested with local
> HTTP requests, fixture projects, and synthetic screenshots, not on a physical Android
> device or a real LAN; its task queue is in-memory, and the server does not terminate
> TLS. See [`development-plan.md`](development-plan.md).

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
- Docker or Podman and a configured runtime image are required only for the default
  `container` runtime backend; they are not needed for inspection, preparation, host
  runs, or reports
- The opt-in `host` backend requires a JDK, an executable Gradle wrapper, and an X11
  display; screenshot capture additionally requires `xdotool` on `PATH`
- A vision-capable provider is optional; `mcai vision inspect` works with no key, while
  `mcai vision analyze/compare` and `mcai runtime analyze` require a configured provider
  and environment key

Java and Gradle are **not** required for installation, tests, knowledge commands, or
`mcai build inspect/setup/report`. They are required for `mcai build run` and `mcai
build clean`; the commands use the project Gradle wrapper when executable and otherwise
fall back to `gradle` on `PATH`. The Phase 3 build commands are a guardrail, not a
container sandbox.

The default `container` runtime backend requires a Docker or Podman executable that is
allowlisted in `execution.allowed_executables`, a running daemon, and a configured
runtime image (`runtime.image_client` and/or `runtime.image_server`). The image must
provide the target JDK, the Gradle distribution/cache, and — for client launches — Xvfb
and Mesa. No runtime image is bundled with this repository. The `host` backend instead
runs on the local machine and requires a JDK, an executable project wrapper, an X11
display for clients, and `xdotool` for screenshots. It is disabled by default and is not
a sandbox. Automatic YouTube fetching additionally needs the optional
`youtube-transcript-api` package.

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
and `runServer` remain rejected by `mcai build`; Minecraft launching uses the separate
`mcai runtime` path (container by default, optional approved host execution).

Logs and reports are stored under `.mcai/build/runs/<UTC timestamp>/` as `stdout.log`,
`stderr.log`, `report.json`, and `report.md`. They are gitignored with `.mcai/`.
Output is redacted for secret-looking assignments and configured secret values before
storage. A build is reported successful only when Gradle exits `0` and prints
`BUILD SUCCESSFUL`; a timeout or an unconfirmed zero exit is not success.

`mcai build setup` writes only `.mcai/build/environment.json`. It does not modify
`build.gradle`, `settings.gradle`, `gradle.properties`, or any other project
configuration. Do not treat the bundled Forge/NeoForge fixtures as runnable mods; they
are metadata/source samples.

## Runtime quick start

Runtime launch is approval-gated. The source project is copied into a runtime directory
outside the project. The default `container` backend never mounts the source project into
the container. Configure Docker/Podman and a runtime image first:

```toml
[execution]
allowed_executables = ["gradlew", "gradle", "docker", "xdotool"]
env_allowlist = ["PATH", "HOME", "LANG", "JAVA_HOME", "GRADLE_USER_HOME", "DISPLAY"]

[runtime]
backend = "container"           # container | host
container_engine = "auto"       # auto | docker | podman
image_client = ""               # e.g. your pinned JDK + Xvfb/Mesa image
image_server = ""               # e.g. your pinned JDK + Gradle-cache image
runtime_root = "data/runtime"   # must stay outside every source project
memory_limit = "4g"
cpu_limit = 2.0
pids_limit = 256
network = "none"                # container backend permits only none
launch_timeout_seconds = 900
shutdown_grace_seconds = 30
screenshots = true
allow_host_execution = false    # must be true before host prepare/launch
display = ""                    # e.g. ":0" or ":99" for host client capture
capture_screenshots = false     # required before host F2 capture
capture_start_delay_seconds = 15
capture_timeout_seconds = 90
capture_interval_seconds = 5
max_screenshots = 3
```

```bash
# Detect Java installations, launch configs, engine, images, and missing dependencies.
mcai runtime inspect --project /path/to/project
mcai runtime inspect --project /path/to/project --json

# Snapshot the project outside the source tree. Server preparation writes
# run/server.properties and, only with this flag, run/eula.txt in the snapshot.
mcai runtime prepare --project /path/to/project --side server \
  --world testworld --seed 12345 --accept-eula

# Launch is detached and requires --approve.
mcai runtime launch --project /path/to/project --approve
mcai runtime status --project /path/to/project
mcai runtime stop --project /path/to/project

# Collect logs, crash reports, loaded-mod evidence, world state, and screenshots.
mcai runtime report --project /path/to/project
mcai runtime report --project /path/to/project --json
```

The container backend builds the command itself: `--network none`, `--read-only`,
memory/CPU/PID limits, a wall-clock `timeout`, dropped capabilities,
`no-new-privileges`, and only the runtime directory mounted writable. The fixed
in-container commands are `./gradlew --offline --no-daemon runServer` and
`xvfb-run -a ./gradlew --offline --no-daemon runClient`. The image must contain the
Gradle distribution and dependencies because network access is disabled.

A successful detached engine response is recorded as `container_started`, **not** as a
Minecraft launch. `runtime report` marks `minecraft_started` only when logs contain
startup markers, and marks a world generated only when a non-empty `level.dat` and
world-generation log markers are present. Screenshots are collected as files;
`mcai vision` can analyze them only when a vision provider is configured. No real
container or Minecraft world has been verified in this environment because the Docker
daemon is unavailable and no runtime image is bundled.

### Host client and screenshot capture

Use the host backend only for a trusted local project. It is not a sandbox. Enable it
explicitly, provide an X11 display, allow the wrapper and `xdotool`, and approve the
launch:

```toml
[execution]
allowed_executables = ["gradlew", "xdotool"]
env_allowlist = ["PATH", "HOME", "LANG", "JAVA_HOME", "DISPLAY"]

[runtime]
backend = "host"
allow_host_execution = true
display = ":0"                  # or a virtual display such as :99
runtime_root = "data/runtime"
capture_screenshots = true      # required for launch --capture and capture
capture_start_delay_seconds = 15
capture_timeout_seconds = 90
capture_interval_seconds = 5
max_screenshots = 3
```

```bash
mcai runtime inspect --project /path/to/project --backend host
mcai runtime prepare --project /path/to/project --side client --backend host
mcai runtime launch --project /path/to/project --approve --capture
mcai runtime status --project /path/to/project
mcai runtime capture --project /path/to/project --count 1
mcai runtime analyze --project /path/to/project
mcai runtime stop --project /path/to/project
```

The host command is fixed: `./gradlew --offline --no-daemon runClient` (or `runServer`)
inside the runtime snapshot. Capture sends F2 through `xdotool`, waits for a new image,
validates its PNG/JPEG header, records SHA-256 and dimensions, and copies it under the
runtime directory. It captures the current viewpoint only; it does not load a world,
move the player, or prove that the mod changed terrain. `runtime analyze` requires a
configured vision provider. This environment has no JDK, Gradle, X11, `xdotool`, or
runnable mod project, so host launch and capture are tested only with controlled fake
tools.

## Vision quick start

Image inspection is key-free and never calls a model:

```bash
mcai vision inspect --image screenshot.png
mcai vision inspect --image screenshot.png --json
mcai vision inspect --runtime-dir data/runtime/runs/<run-id>
mcai vision inspect --project /path/to/project --run <run-id>
```

Analysis and comparison require an image-capable provider. Configure an
OpenAI-compatible endpoint and export the named key:

```toml
[vision]
provider = "openai"
model = "gpt-4o-mini"
base_url = "https://api.openai.com/v1"
api_key_env = "MCAI_VISION_API_KEY"
timeout_seconds = 90
max_images = 4
max_image_bytes = 12000000
max_image_pixels = 20000000
report_root = "data/vision"
```

```bash
export MCAI_VISION_API_KEY="..."   # never put the key in the TOML file
mcai vision analyze --image screenshot.png --json
mcai vision analyze --runtime-dir data/runtime/runs/<run-id>
mcai vision compare --reference vanilla.png --generated modded.png
mcai vision report
```

`vision inspect` always reports `analysis_status: not_analyzed`. `vision analyze` and
`vision compare` write `report.json` and `report.md` only after the provider returns
parseable output. If the provider is `none`, the key is missing, the provider fails, or
the response is malformed, the command exits with an error and does not create an
analysis report. Reports separate observations from guesses and label
`estimated_similarity` as a model estimate with `measured: false`; exact-byte equality is
a separate file check, not a pixel metric.

`bootstrap` fetches the curated catalog (34 source specs, expanded to 52 stored sources
at the time of writing), stores 52 documents / 677 chunks with URLs and retrieval dates,
and then builds local embeddings (677 `local-hash` vectors at the time of writing). Use
`--no-embed` to skip embedding generation. The database is local and gitignored
(`data/knowledge.db`); the committed provenance manifest is
`knowledge/seed_manifest.json`. See
[`../knowledge/README.md`](../knowledge/README.md) for source types, version rules,
verification levels, embedding providers, and all commands.

## Improvement quick start

The improvement engine operates on an existing Gradle/Forge/NeoForge project. It never
creates a mod and never writes outside the selected `--project`.

```bash
# Understand the project and write a cited plan under .mcai/improve/plans/.
mcai improve plan --project /path/to/project \
  --goal "Make the example forest denser with larger trees"

# Ask the configured LLM for a proposal, validate it, and save a review.
mcai improve review --project /path/to/project \
  --plan plan-20261211T000000000000Z --generate

# Apply only with explicit approval. A failed multi-file write rolls back.
mcai improve apply --project /path/to/project \
  --proposal proposal-20261211T000000000000Z --approve

# Bounded loop: plan -> propose -> edit -> build -> correct -> evaluate -> remember.
mcai improve run --project /path/to/project \
  --goal "Make the example forest denser" --approve --max-iterations 2

# Inspect saved state, or restore every backup from an experiment.
mcai improve status --project /path/to/project
mcai improve history --project /path/to/project
mcai improve rollback --project /path/to/project \
  --run experiment-20261211T000000000000Z --approve
```

Proposal generation needs `[llm].provider = "openai"` (or another configured
OpenAI-compatible provider) and its environment key. A real build needs JDK/Gradle and a
runnable project. Screenshot evaluation is optional and reads an existing Phase 6 runtime
run with `--runtime-run`; it does not launch Minecraft. If a dependency is missing, the
run is saved as `blocked` instead of claiming success.

```toml
[improve]
max_iterations = 3
timeout_seconds = 1800
max_changed_files = 8
max_change_bytes = 500000
max_context_chars = 30000
max_affected_files = 20
allow_build_file_changes = false
research_limit = 5
history_limit = 10
experiment_root = ".mcai/improve"
```

## Mobile control quick start

The mobile server wraps the existing project, build, runtime, vision, and improvement
services. It does not create a second copy of their logic. It is intended for a trusted
mod project and a trusted local network.

```bash
# Generate a random token once, export it, then start the server.
export MCAI_MOBILE_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
mcai mobile serve --project /path/to/trusted-mod-project

# It prints the URL and binds 127.0.0.1:8765 by default.
# Open http://127.0.0.1:8765/ and enter the token.
```

For an Android phone connected by USB:

```bash
adb reverse tcp:8765 tcp:8765
# Open http://127.0.0.1:8765/ in the phone browser and enter the token.
```

For LAN access, use a specific address and exact origin, and understand that the server
does not terminate TLS:

```bash
mcai mobile serve --project /path/to/project \
  --allow-lan --host 192.168.1.10 --port 8765
```

```toml
[mobile]
host = "192.168.1.10"
allow_lan = true
allowed_origins = ["http://192.168.1.10:8765"]
```

Prefer a trusted HTTPS reverse proxy for any non-loopback use. Set
`mobile.secure_cookie = true` only when the browser reaches the server over HTTPS.

The dashboard provides:

- Project/loader/version/repository cards and latest run/build/runtime status.
- Task submission for inspect, improve, and explicitly approved build tasks; task
  status is polled and shows queued/running/awaiting_approval/completed/failed/blocked.
- Proposal diffs with approve/reject. Approval applies only a reviewed proposal through
  the Phase 7 path and records a decision under `.mcai/mobile/`.
- Build diagnostics/log tails, runtime evidence, Phase 5 vision reports, a gallery of
  validated runtime screenshots, and experiment history.

API outline (all JSON; state-changing calls need the session cookie and
`X-CSRF-Token`):

| Method and path | Purpose |
|---|---|
| `GET /api/health` | Liveness; no authentication. |
| `POST /api/auth/login` | Exchange the access token for a session and CSRF token. |
| `GET /api/auth/session` | Current session metadata and CSRF token. |
| `POST /api/auth/logout` | Invalidate the session. |
| `GET /api/dashboard` | Project, build, runtime, vision, and recent experiment summary. |
| `GET /api/project` | Project metadata and repository status. |
| `POST /api/tasks` | Submit `inspect`, `improve`, or approved `build`. |
| `GET /api/tasks` | Recent task records. |
| `GET /api/tasks/{id}` | One task record and result/error. |
| `GET /api/proposals` | Proposal IDs and summaries. |
| `GET /api/proposals/{id}` | Proposal detail, diff, and review state. |
| `POST /api/proposals/{id}/approve` | Explicitly approve and apply a reviewed proposal. |
| `POST /api/proposals/{id}/reject` | Record a rejection. |
| `GET /api/build` | Latest build status and environment. |
| `GET /api/build/reports` | Recent build reports. |
| `GET /api/build/reports/{run_id}` | Build report, diagnostics, and redacted log tails. |
| `GET /api/runtime` | Latest runtime evidence summary. |
| `GET /api/runtime/runs` | Recent runtime runs. |
| `GET /api/runtime/runs/{run_id}` | One runtime run, collected evidence, and vision report. |
| `GET /api/screenshots` | Validated runtime screenshots. |
| `GET /api/screenshots/{run_id}:{index}` | Screenshot metadata and vision report. |
| `GET /api/screenshots/{run_id}:{index}/image` | Screenshot bytes. |
| `GET /api/experiments` | Phase 7 experiment history. |
| `GET /api/experiments/{id}` | One experiment record. |

The task queue is in-memory and single-worker. Restarting the server loses all task
records; proposal decisions are persisted. There is no shell, arbitrary file, or
Python-execution endpoint. Push notifications and a chat bot are not part of Phase 8.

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

[vision]
provider = "none"              # none | openai
model = "gpt-4o-mini"
base_url = "https://api.openai.com/v1"
# The key is read from this environment variable; never put the key in this file.
api_key_env = "MCAI_VISION_API_KEY"
timeout_seconds = 90
max_tokens = 1600
temperature = 0.1
max_images = 4
max_image_bytes = 12000000
max_image_pixels = 20000000
min_image_dimension = 16
max_prompt_chars = 4000
report_root = "data/vision"

[runtime]
container_engine = "auto"      # auto | docker | podman
image_client = ""              # required for client launch
image_server = ""              # required for server launch
runtime_root = "data/runtime"  # must stay outside source projects
memory_limit = "4g"
cpu_limit = 2.0
pids_limit = 256
network = "none"               # Phase 4 permits only none
launch_timeout_seconds = 900
shutdown_grace_seconds = 30
screenshots = true

[mobile]
host = "127.0.0.1"             # loopback only unless allow_lan = true
port = 8765
allow_lan = false
allowed_origins = []           # exact origins, e.g. ["http://192.168.1.10:8765"]
auth_token_env = "MCAI_MOBILE_TOKEN"
session_ttl_seconds = 3600
secure_cookie = false          # true only behind HTTPS
request_body_limit = 65536
rate_limit_per_minute = 120
login_rate_limit_per_minute = 10
max_queued_tasks = 20
task_history_limit = 50
task_timeout_seconds = 1800.0  # build task timeout; improve uses its own loop timeout
project_root = "."             # trusted mod project served by the API
state_root = ".mcai/mobile"    # must stay inside project_root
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
| `MCAI_VISION_PROVIDER` | `none` or `openai`. |
| `MCAI_VISION_MODEL` | Image-capable model name. |
| `MCAI_VISION_BASE_URL` | OpenAI-compatible base URL. |
| `MCAI_VISION_API_KEY_ENV` | Environment variable that holds the vision key. |
| `MCAI_VISION_TIMEOUT` | Vision request timeout in seconds. |
| `MCAI_VISION_MAX_TOKENS` | Maximum generated tokens. |
| `MCAI_VISION_TEMPERATURE` | Sampling temperature (0–2). |
| `MCAI_VISION_MAX_IMAGES` | Maximum images per request. |
| `MCAI_VISION_MAX_IMAGE_BYTES` | Maximum bytes per image. |
| `MCAI_VISION_MAX_IMAGE_PIXELS` | Maximum width × height pixels per image. |
| `MCAI_VISION_MIN_IMAGE_DIMENSION` | Minimum width and height per image. |
| `MCAI_VISION_MAX_PROMPT_CHARS` | Maximum additional operator prompt length. |
| `MCAI_VISION_REPORT_ROOT` | Report output root (default `data/vision`). |
| `MCAI_IMPROVE_MAX_ITERATIONS` | Maximum build/correction cycles per improvement run (1–20). |
| `MCAI_IMPROVE_TIMEOUT` | Overall improvement run timeout in seconds. |
| `MCAI_IMPROVE_MAX_CHANGED_FILES` | Maximum files in one proposal. |
| `MCAI_IMPROVE_MAX_CHANGE_BYTES` | Maximum total proposal bytes. |
| `MCAI_IMPROVE_MAX_CONTEXT_CHARS` | Maximum source context sent to the LLM. |
| `MCAI_IMPROVE_MAX_AFFECTED_FILES` | Maximum affected files listed in a plan. |
| `MCAI_IMPROVE_ALLOW_BUILD_FILES` | Allow proposals to change Gradle build files. |
| `MCAI_IMPROVE_RESEARCH_LIMIT` | Maximum cited research passages per plan/failure. |
| `MCAI_IMPROVE_HISTORY_LIMIT` | Maximum prior experiments retrieved for a plan. |
| `MCAI_IMPROVE_EXPERIMENT_ROOT` | Experiment/plan/proposal root inside the project. |
| `MCAI_MOBILE_HOST` | Bind address; loopback unless LAN mode is enabled. |
| `MCAI_MOBILE_PORT` | Mobile HTTP port (default `8765`). |
| `MCAI_MOBILE_ALLOW_LAN` | `true`/`false`; required for a non-loopback bind. |
| `MCAI_MOBILE_ALLOWED_ORIGINS` | Comma-separated exact browser origins. |
| `MCAI_MOBILE_AUTH_TOKEN_ENV` | Environment variable that holds the login token. |
| `MCAI_MOBILE_SESSION_TTL` | Session lifetime in seconds. |
| `MCAI_MOBILE_SECURE_COOKIE` | `true`/`false`; marks the cookie Secure behind HTTPS. |
| `MCAI_MOBILE_BODY_LIMIT` | Maximum request body bytes. |
| `MCAI_MOBILE_RATE_LIMIT` | Requests per minute per client. |
| `MCAI_MOBILE_LOGIN_RATE_LIMIT` | Login attempts per minute per client. |
| `MCAI_MOBILE_MAX_QUEUED_TASKS` | Maximum queued tasks. |
| `MCAI_MOBILE_TASK_HISTORY_LIMIT` | Retained in-memory task records. |
| `MCAI_MOBILE_TASK_TIMEOUT` | Build-task timeout in seconds; improve uses its own loop timeout. |
| `MCAI_MOBILE_PROJECT_ROOT` | Trusted project served by the mobile API. |
| `MCAI_MOBILE_STATE_ROOT` | Proposal decision state; must stay inside the project. |
| `MCAI_RUNTIME_ENGINE` | `auto`, `docker`, or `podman`. |
| `MCAI_RUNTIME_IMAGE_CLIENT` | Client runtime container image. |
| `MCAI_RUNTIME_IMAGE_SERVER` | Server runtime container image. |
| `MCAI_RUNTIME_ROOT` | Runtime artifact root; must stay outside source projects. |
| `MCAI_RUNTIME_MEMORY` | Container memory limit, for example `4g`. |
| `MCAI_RUNTIME_CPUS` | Container CPU limit. |
| `MCAI_RUNTIME_PIDS` | Container PID limit. |
| `MCAI_RUNTIME_NETWORK` | Runtime network mode; Phase 4 permits only `none`. |
| `MCAI_RUNTIME_LAUNCH_TIMEOUT` | In-container Minecraft wall-clock timeout in seconds. |
| `MCAI_RUNTIME_SHUTDOWN_GRACE` | Graceful container stop timeout in seconds. |
| `MCAI_RUNTIME_SCREENSHOTS` | `true`/`false`; collect screenshot files in runtime reports. |
| `MCAI_RUNTIME_BACKEND` | `container` (default) or `host`. |
| `MCAI_RUNTIME_ALLOW_HOST` | `true`/`false`; required before host prepare/launch. |
| `MCAI_RUNTIME_DISPLAY` | X11 display for host client launch/capture, for example `:0`. |
| `MCAI_RUNTIME_CAPTURE` | `true`/`false`; required before F2 capture (`launch --capture` or `capture`). |
| `MCAI_RUNTIME_CAPTURE_START_DELAY` | Seconds to wait before capture. |
| `MCAI_RUNTIME_CAPTURE_TIMEOUT` | Maximum seconds to wait for a screenshot. |
| `MCAI_RUNTIME_CAPTURE_INTERVAL` | Poll interval while waiting for a screenshot. |
| `MCAI_RUNTIME_MAX_SCREENSHOTS` | Maximum screenshots per capture request. |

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

The vision provider reads its key from the environment variable named by
`vision.api_key_env` (default `MCAI_VISION_API_KEY`). It is held only in memory and is
never written to reports or logs. Missing credentials make `mcai vision analyze/compare`
fail without creating a report; `mcai vision inspect` remains key-free.

The GitHub connector reads `GITHUB_TOKEN` from the environment for higher API rate
limits. The token is used only in request headers; it is never stored in the knowledge
database, logs, or manifest.

The mobile server reads its login token from the environment variable named by
`mobile.auth_token_env` (default `MCAI_MOBILE_TOKEN`). It must be at least 16 characters;
the server refuses to start otherwise. The token is compared in constant time, never
returned by the API, and never written to the page or logs. Use a random value, for
example `python -c 'import secrets; print(secrets.token_urlsafe(32))'`. The browser
receives only an opaque session cookie and a CSRF token; neither is the access token.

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
| `mcai runtime inspect --project DIR [--backend container\|host] [--json]` | Detect Java installations, client/server launch configs, container engine, images, host permission/display readiness, and missing runtime dependencies. |
| `mcai runtime prepare --project DIR [--side client\|server] [--backend container\|host] [--world NAME] [--seed SEED] [--accept-eula] [--mod-jar PATH ...] [--json]` | Snapshot the project into a separate runtime root, write world/EULA metadata only in the snapshot, and optionally copy mod JARs. |
| `mcai runtime launch --project DIR [--run ID] --approve [--timeout S] [--capture] [--json]` | Launch the prepared run in a detached container or an approved host process; optionally capture after a delay. |
| `mcai runtime status --project DIR [--run ID] [--json]` | Query container state or the recorded host PID; does not claim Minecraft startup. |
| `mcai runtime stop --project DIR [--run ID] [--timeout S] [--json]` | Gracefully stop the container or host process group. |
| `mcai runtime capture --project DIR [--run ID] [--count N] [--timeout S] [--interval S] [--json]` | Send F2 through `xdotool`, validate new screenshots, and retain them under the runtime root. |
| `mcai runtime analyze --project DIR [--run ID] [--prompt TEXT] [--output PATH] [--json]` | Pass validated runtime screenshots to the configured vision provider. |
| `mcai runtime report --project DIR [--run ID] [--json]` | Collect logs, crash reports, loaded-mod evidence, conservative world state, screenshots, capture status, and vision report path. |
| `mcai vision inspect (--image PATH ... \| --runtime-dir DIR \| --project DIR [--run ID]) [--json]` | Validate screenshots/reference images and show provider readiness without calling a model. |
| `mcai vision analyze (--image PATH ... \| --runtime-dir DIR \| --project DIR [--run ID]) [--prompt TEXT] [--output PATH] [--json]` | Analyze validated images with a configured vision provider and write a structured report. |
| `mcai vision compare --reference PATH --generated PATH [--prompt TEXT] [--output PATH] [--json]` | Compare reference and generated-world images; similarity is a model estimate, not a pixel metric. |
| `mcai vision report [--path PATH] [--json]` | Show the latest saved vision report or a selected report file. |
| `mcai improve plan --project DIR --goal TEXT [--no-research] [--json]` | Inspect the project, retrieve cited research and similar experiments, and save an improvement plan. |
| `mcai improve review --project DIR --plan ID (--proposal ID_OR_FILE \| --generate) [--json]` | Generate/validate a proposal against a plan, compute diffs/base hashes, and save the review without writing source. |
| `mcai improve apply --project DIR --proposal ID --approve [--json]` | Revalidate scope/base hashes and apply a reviewed proposal transactionally with backups and rollback. |
| `mcai improve run --project DIR --goal TEXT [--approve] [--max-iterations N] [--runtime-run ID] [--json]` | Run the bounded plan/edit/build/correct/evaluate/memory loop; stops at approval or a missing dependency. |
| `mcai improve status --project DIR [--json]` | Show the latest improvement run. |
| `mcai improve history --project DIR [--limit N] [--json]` | List recorded experiments. |
| `mcai improve rollback --project DIR --run EXPERIMENT_ID --approve [--json]` | Restore every backup recorded by an experiment. |
| `mcai mobile serve --project DIR [--host ADDR] [--port PORT] [--allow-lan]` | Start the authenticated mobile HTTP API and responsive dashboard; loopback by default. |

Exit codes:

- `0` — command succeeded (for `build`, Gradle exited 0 and printed `BUILD SUCCESSFUL`;
  for `runtime`, the container/host request, capture, analysis, or lifecycle operation
  completed).
- `1` — `mcai build` completed but was not confirmed successful, or a retained report
  describes a failed build.
- `2` — configuration, policy, project, approval, or runtime preparation/launch error.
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
├── build/            # Java/Gradle checks, allowlisted tasks, logs, diagnostics, build CLI
├── runtime/          # Java/launch inspection, container/host execution, screenshots, evidence, CLI
├── vision/           # Image validation, provider interface, scene reports, vision CLI
├── improve/          # Planning, proposals, bounded loop, visual evaluation, memory, CLI
└── mobile/           # Phase 8 HTTP API, auth/sessions, task queue, service integration, static UI, CLI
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
not require internet access or a GitHub token. Runtime tests use controlled fake
Docker/Podman executables and controlled fake Gradle wrappers/`xdotool` scripts to
exercise the real safe-runner, service, host-process, and screenshot code paths; no real
Minecraft container or client is launched. Vision tests use synthetic PNG/JPEG fixtures
and mocked providers; no live image model or real Minecraft screenshot is processed.
Improvement tests use fixture projects plus fake LLM/build/vision components to exercise
planning, path/scope/hash validation, transactional apply, rollback, and loop stop
conditions; no live model or real Gradle build is exercised. Mobile tests start the real
HTTP server on an ephemeral loopback port and exercise token login, session expiry,
CSRF, host/origin checks, body/rate limits, task submission/polling, proposal approval,
build report redaction, screenshot confinement, and experiment history with fixture data.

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
- **`runtime launch` says no container image is configured** — set
  `runtime.image_client` and/or `runtime.image_server` to a pinned image that contains
  the target JDK, Gradle distribution/cache, and Xvfb/Mesa for client runs.
- **`runtime launch` says the container engine is unavailable** — install Docker or
  Podman, allowlist it in `execution.allowed_executables`, and make sure its daemon is
  running.
- **`runtime launch` says the EULA is not accepted** — re-run `mcai runtime prepare`
  with `--side server --accept-eula`; this writes `eula.txt` only in the runtime copy.
- **`runtime report` shows `minecraft_started: false`** — the container may have
  started, but no Minecraft startup log marker was found. Do not treat the container
  start as proof that the game launched.
- **`runtime report` shows `world.generated: false`** — a non-empty `level.dat` and
  world-generation log markers were not both present. Check the logs and world path
  before claiming world generation.
- **`runtime_root must be separate`** — move `runtime.root` outside the source project;
  runtime files are intentionally isolated from project source.
- **`mcai vision analyze` says no provider is configured** — set `[vision].provider` to
  `openai`, or keep `none` and use `mcai vision inspect` for key-free validation.
- **`mcai vision` says the API key is not set** — export the variable named by
  `vision.api_key_env` (default `MCAI_VISION_API_KEY`); never put the key in the file.
- **`vision provider returned HTTP ...` / `invalid JSON` / `empty content`** — no report
  is written. Check the endpoint, model, key, and structured-output support, then retry.
- **`image ... unsupported` / `bytes` / `pixels` / `minimum dimension`** — use a PNG or
  JPEG within `vision.max_image_bytes`, `vision.max_image_pixels`, and
  `vision.min_image_dimension`.
- **`runtime run has no screenshot evidence`** — run `mcai runtime report` after a run
  produced screenshots, or pass `--image` directly.
- **`estimated_similarity` is missing or `measured: false`** — this is expected. The
  value is a model estimate, not a deterministic pixel metric; exact-byte equality is
  reported separately.
- **`mcai mobile serve` says the token is missing or too short** — export a random value
  of at least 16 characters in `MCAI_MOBILE_TOKEN` (or the variable named by
  `mobile.auth_token_env`). Do not put it in the config file.
- **`mobile.host must be loopback unless mobile.allow_lan is true`** — use
  `--allow-lan`/`mobile.allow_lan = true` intentionally, or keep `127.0.0.1`.
- **`mobile.allowed_origins is required when binding a wildcard LAN address`** — add the
  exact browser origin(s), for example `http://192.168.1.10:8765`.
- **Login returns `403`** — the browser `Origin` must exactly match an allowed origin,
  and `Host` must match the listener. Open the URL printed by the server; do not use an
  unlisted hostname or port.
- **State-changing request returns `csrf_failed`** — send the `X-CSRF-Token` value from
  `/api/auth/session` (or the login response) with the session cookie.
- **The phone cannot reach the server** — use `adb reverse tcp:8765 tcp:8765` for USB,
  or opt into LAN mode with a specific address and origin. The server does not provide
  TLS; prefer a trusted reverse proxy for LAN use.
- **Tasks disappear after restart** — expected: the Phase 8 task queue is in-memory.
  Proposal decisions under `.mcai/mobile/` persist.
- **Screenshot gallery is empty** — the server only lists validated runtime evidence.
  Run a real capture or point the runtime root at an existing Phase 6 run with valid
  PNG/JPEG screenshots.
