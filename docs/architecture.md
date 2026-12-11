# Architecture

> **Status: partially implemented.** The Phase 0 control-plane foundation, the
> Phase 1b/1c/1d knowledge and research foundation, the Phase 2 code-intelligence
> foundation, the Phase 3 safe-build foundation, the Phase 4 container-only runtime
> foundation, the Phase 5 vision-analysis foundation, the Phase 6 host-execution and
> screenshot-capture foundation, the Phase 7 bounded improvement-engine foundation, and
> the Phase 8 mobile control foundations are implemented in `src/mcai/`: real source
> connectors, SQLite FTS5 + hybrid vector
> retrieval, replaceable embedding providers, query-aware ranking, cited answers,
> provenance, version filters, grounded LLM answer generation, Gradle/Java project
> detection, structural Java parsing/indexing, path-confined approved edits, Java/Gradle
> compatibility checks, allowlisted Gradle execution through the safe runner, retained
> logs/reports, structured compiler diagnostics, Java/launch/container inspection,
> project snapshots outside the source tree, network-isolated container command
> construction, lifecycle management, conservative evidence reports, image validation, a
> replaceable image-capable provider, scene/reference reports, runtime screenshot
> provenance, and a bounded improvement loop with plan/review/apply/run/status/history/
> rollback plus local experiment memory. Phase 6 adds an approval-gated host backend for
> a real local Forge/NeoForge project, process identity checks, X11 screenshot capture
> through `xdotool` plus Minecraft's F2 key, validated screenshot retention, and a handoff
> from captured files to the Phase 5 vision service. Phase 7 coordinates those tools but
> does not add unrestricted autonomy: source writes and builds require `--approve`, and
> the loop stops at iteration, timeout, missing-dependency, and approval boundaries.
>
> The default vector provider is offline lexical feature hashing, not a neural semantic
> model. The default LLM provider is `none`, so `mcai ask` returns the deterministic
> extractive answer unless an OpenAI-compatible provider and environment key are
> configured. The Java parser is navigation-grade, not tree-sitter or a compiler front
> end. The build layer is a host-runner foundation, not a sandbox; JDK/Gradle are absent
> from this environment, so no real mod has been compiled here. The container runtime
> remains the default, but the Docker daemon is unavailable, no runtime image is
> bundled, and no Minecraft client/server or world has been launched here. Phase 6 host
> execution is tested with controlled fake wrappers and `xdotool`; no real modded
> Minecraft client, world, or screenshot has been produced in this environment. Vision
> tests use mocked providers; no live image model has processed a real Minecraft
> screenshot. The Phase 7 loop has only been exercised with fake LLM/build components
> and source fixtures; no real terrain task has completed end-to-end. Phase 8's mobile
> API and responsive UI are implemented and tested with local HTTP requests, fixture
> projects, and synthetic screenshots; they have not been validated on a physical
> Android device, a real LAN, a reverse proxy, or a real Minecraft runtime. The remaining
> components below — tree-sitter/API catalog, a proven coder agent, containerized builds,
> live client automation, deterministic terrain metrics, a full episodic/semantic/
> procedural memory service, push notifications, and chat integrations — remain planned.
> See [`development-plan.md`](development-plan.md) for the build order and live status.

## 1. Purpose and scope

Minecraft AI Engineer is an autonomous system that turns a natural-language request
("add a dense spruce forest biome with rolling hills and large custom trees") into a
compiled, tested, visually verified Minecraft Java mod for Forge or NeoForge.

The system must close a full loop:

**research → understand → write code → compile → run → look → diagnose → fix → remember**

This document covers the planned architecture for that loop. It does not describe a
Minecraft mod; mods are generated in sandboxes.

## 2. Design principles

1. **Grounded, not guessed.** API usage and behavior are checked against an indexed
   knowledge base and confirmed by compilation and runtime evidence.
2. **Everything is sandboxed.** Builds and Minecraft runs happen in disposable,
   resource-limited containers. The host and this repository stay clean.
3. **Evidence-driven iteration.** A change is only "better" if a build, test, or
   screenshot says so. Metrics and artifacts are recorded per run.
4. **Memory by default.** Every experiment is persisted and retrievable, including
   failures, so the system does not repeat mistakes.
5. **Approval at the boundary.** Expensive, destructive, or network-expanding actions
   pause for mobile approval.
6. **Mobile-first control.** The operator can drive and monitor the whole system from a
   phone.

## 3. System context

```mermaid
flowchart LR
    Operator["Operator (phone)"] -->|chat / approve| Interface
    subgraph System["Minecraft AI Engineer"]
        Interface["Mobile interface + API"]
        Orchestrator["Orchestrator"]
        Agents["Specialized agents"]
        Tools["Tool layer"]
        Memory["Memory + knowledge base"]
    end
    Agents --> Tools
    Orchestrator --> Agents
    Tools --> Memory
    Tools -->|build / run| Sandbox["Isolated sandboxes"]
    Tools -->|fetch docs, code, video| External["External sources"]
    Sandbox -->|logs, screenshots| Tools
```

External sources include the Minecraft Wiki, Forge/NeoForge documentation, Mojang
mappings and artifact hosts, GitHub, and video transcripts. All external content is
treated as untrusted data.

## 4. Component architecture

### 4.1 Control plane

The control plane owns task lifecycle and safety.

- **API service** — accepts requests, streams progress (SSE/WebSocket), exposes
  approve/reject endpoints.
- **Job queue** — durable, asynchronous execution so phone connections can drop.
- **Orchestrator** — builds a task graph, assigns agents, enforces budgets, handles
  retries and checkpoints, and stops at approval gates.
- **Scheduler** — serializes expensive sandbox work and enforces per-run quotas.
- **Approval service** — records pending decisions, notifies the operator, and resumes
  or aborts work based on the response.

#### 4.1.1 Implemented foundation (Phase 0)

The following control-plane utilities exist in `src/mcai/` and are covered by tests:

| Module | Responsibility |
|---|---|
| `mcai.config` | Typed settings, TOML + `MCAI_*` environment loading, validation, secret lookup/redaction. |
| `mcai.logging` | JSON/text structured logging, context binding, secret redaction. |
| `mcai.execution` | Deny-by-default command policy and a bounded, shell-free runner. |
| `mcai.cli` | `version`, `config show/check`, and `run` commands. |

The runner enforces an allowlist, a denylist that wins, timeouts with process-group
kill, bounded output, working-directory confinement, and environment filtering. It is a
guardrail, not a sandbox; container isolation remains required for real workloads.

#### 4.1.2 Implemented knowledge and research system (Phase 1b/1c/1d)

| Module | Responsibility |
|---|---|
| `mcai.knowledge.models` | Source/document/search records, version normalization, verification levels. |
| `mcai.knowledge.cleaning` | HTML/text extraction, article preservation, skip rules, and boilerplate-line removal. |
| `mcai.knowledge.chunking` | Deterministic overlapping chunks with word-boundary starts. |
| `mcai.knowledge.store` | SQLite schema v2, FTS5 BM25, embedding storage, hybrid ranking, and version/loader/type/verification filters. |
| `mcai.knowledge.embeddings` | Replaceable provider interface, offline `local-hash`, optional OpenAI-compatible `/embeddings`, vector serialization and cosine similarity. |
| `mcai.knowledge.connectors` | Web docs, GitHub source, YouTube transcripts, local files. |
| `mcai.knowledge.query` | Required concepts, answer signals, intent signals, and title-intent matching. |
| `mcai.knowledge.ranking` | Authority, intent, answerability, overlap, and boilerplate/code ranking features. |
| `mcai.knowledge.text` | Sentence splitting, term extraction, prose-quality scoring, and boilerplate detection. |
| `mcai.knowledge.research` | Fetch → clean → chunk → store orchestration, embedding backfill, hybrid search, and research orchestration. |
| `mcai.knowledge.answer` | Deterministic extractive answer composer with sentence scoring, citations, verification labels, conflict warnings, and insufficient-knowledge responses. |
| `mcai.knowledge.catalog` | Curated real sources with explicit versions and verification levels. |
| `mcai.llm.base` | Replaceable chat-completion provider interface and message type. |
| `mcai.llm.openai` | OpenAI-compatible `/chat/completions` provider with bounded responses and in-memory credentials. |
| `mcai.llm.factory` | Builds the configured provider from `[llm]`; keys come only from the named environment variable. |
| `mcai.llm.grounded` | Grounded generation prompt, citation/URL validation, source rendering, and extractive fallback. |
| `mcai.knowledge.cli` | `mcai knowledge init/bootstrap/add-*/search/stats/sources/embed`, `mcai research`, and `mcai ask`. |

Each source stores its URL, retrieval timestamp, content hash, exact Minecraft version,
version family, loader, and verification level. Searches include exact and same-family
versions plus `general` knowledge unless strict filters are requested. Tutorial
transcripts default to `unverified`; official docs and official loader source default
to `verified`; the Minecraft Wiki is `community`.

Schema v2 adds a `chunk_embeddings` table keyed by `(chunk_id, provider, model)`. The
default `local-hash` provider is deterministic feature hashing over word unigrams and
bigrams; it is lexical, not neural. A real neural provider can be configured through an
OpenAI-compatible endpoint. Hybrid ranking combines normalized FTS5 scores and cosine
similarity, with configurable weight, and falls back to FTS when embeddings are missing
or a provider fails.

```mermaid
flowchart LR
    Q[Question + version + loader] --> F[Safety filters]
    F --> K[FTS5 candidates]
    F --> V[Stored embedding candidates]
    K --> R[Hybrid ranking]
    V --> R
    R --> C[Extractive cited composer]
    C --> A[Answer + warnings + sources]
    C --> I[Insufficient-knowledge response]
    R --> G[Grounded LLM generator]
    G --> V2[Citation and URL validation]
    V2 --> A2[LLM answer + sources]
    V2 -->|invalid or provider failure| C
```

`mcai research` never calls a model. Every technical bullet is a retrieved passage with
a source number; the sources section includes URL, Minecraft version, loader,
verification level, and retrieval date. Verified material is preferred, community and
unverified material are capped and labeled, wrong-loader or wrong-version results are
dropped with a warning, and low passage/title coverage produces a partial-answer
warning.

`mcai ask` uses the same retrieval and safety filtering, then optionally passes numbered
passages to a chat-completion provider. The prompt requires source-only claims,
per-claim `[n]` citations, version/loader separation, conflict disclosure, and explicit
missing-information statements. Generated text is accepted only when every citation
number exists and every URL in the body belongs to a supplied source. Unknown citations,
unknown URLs, empty answers, and provider failures fall back to the extractive answer
with a visible grounding note. Retrieved code is treated as data and is never executed.
The generated answer is not a substitute for compilation or runtime verification.

#### 4.1.3 Implemented code-intelligence foundation (Phase 2)

| Module | Responsibility |
|---|---|
| `mcai.project.models` | Project, Gradle, dependency, mod-metadata, Java symbol, relationship, and explanation records. |
| `mcai.project.detection` | Gradle Groovy/Kotlin detection, Minecraft/Forge/NeoForge versions, dependencies, mod metadata, source roots, and secret-redacted build output. |
| `mcai.project.java` | Dependency-free structural Java parser: comments/literals masking, packages, imports, types, fields, methods, annotations, line numbers, and Minecraft categories. |
| `mcai.project.index` | Symbol index, local inheritance/import relationship resolution, category-aware search, and target resolution. |
| `mcai.project.editing` | Path-confined reads, unified diffs, atomic writes, `.mcai/backups` manifests, and rollback. |
| `mcai.project.explain` | Markdown/JSON explanations and optional cited research with symbol-confirmation checks. |
| `mcai.project.cli` | `mcai project inspect/index` and `mcai code explain/search/diff/apply/rollback`. |

```mermaid
flowchart LR
    P[Selected --project root] --> D[Gradle + mod metadata detection]
    D --> J[Java structural parse]
    J --> I[Symbol + relationship index]
    I --> S[code search / explain]
    I --> R[Optional cited research]
    S --> O[Markdown or JSON]
    R --> O
    O --> F[Unified diff]
    F -->|--approve| W[Atomic write + .mcai backup]
    W --> B[Rollback]
```

Every command requires an explicit project root. Reads resolve symlinks and reject paths
outside that root. `code diff` never writes. `code apply` prints the diff, refuses to
write without `--approve`, and snapshots the previous file before an atomic replacement.
`code rollback` restores the snapshot or removes a file that was newly created. Build
files shown in JSON are redacted for secret-looking assignments.

The parser is navigation-grade, not a compiler front end: it does not type-check, fully
resolve generics, or prove that an API exists. `code explain --research` uses the
existing version/loader-aware knowledge base and reports whether symbol names appear in
cited passages; that is supporting evidence, not compilation. Tree-sitter parsing, a
versioned API catalog, and autonomous code generation remain planned.

#### 4.1.4 Implemented safe-build foundation (Phase 3)

| Module | Responsibility |
|---|---|
| `mcai.build.models` | Build environment, Java/Gradle tool info, diagnostics, reports, and JSON/Markdown serialization. |
| `mcai.build.environment` | Java/JDK and Gradle wrapper detection, Forge 1.20.1 / NeoForge 1.21.1 Java requirements, missing loader dependencies, and compatibility warnings. |
| `mcai.build.tasks` | Explicit Gradle task allowlist, destructive-task approval rule, and safe argument construction. |
| `mcai.build.diagnostics` | Java/Kotlin compiler and Gradle failure parsing, project-relative source locations, source excerpts, and correction suggestions. |
| `mcai.build.redaction` | Secret-like assignment masking and configured secret-value redaction before logs/reports are stored. |
| `mcai.build.service` | Project-confined execution through `SafeCommandRunner`, wrapper preference, timeout/output limits, `.mcai/build/runs/` retention, and latest-report loading. |
| `mcai.build.research` | Optional cited knowledge-base lookup for build diagnostics. |
| `mcai.build.cli` | `mcai build inspect/setup/run/clean/report`. |

```mermaid
flowchart LR
    P[Selected --project root] --> E[Detect Java + Gradle + loader]
    E -->|errors| X[Refuse build with explanation]
    E --> T[Allowlisted task set]
    T --> R[SafeCommandRunner]
    R --> L[Redacted stdout/stderr logs]
    R --> D[Structured diagnostics]
    L --> J[report.json + report.md]
    D --> J
    J --> O[build report / optional cited research]
    T -->|clean| A[--approve required]
```

`mcai build run` constructs the Gradle command itself: the project wrapper when
executable, otherwise `gradle` from `PATH`, plus `--no-daemon` and only optional
`--offline`/`--stacktrace` flags. Task names must be in the allowlist; `runClient` and
`runServer` are intentionally excluded because Minecraft launching is a later phase.
The command is executed by the existing deny-by-default runner with the selected project
as its working directory. It is a guardrail, not a container sandbox.

A build is reported as successful only when Gradle exits `0`, does not time out, and
prints `BUILD SUCCESSFUL`. Output is redacted before analysis and storage. Reports are
retained under `.mcai/build/runs/<UTC timestamp>/` with `stdout.log`, `stderr.log`,
`report.json`, and `report.md`. `mcai build setup` writes only
`.mcai/build/environment.json`; it does not edit project configuration. `mcai build
clean` requires `--approve`.

#### 4.1.5 Implemented isolated-runtime foundation (Phase 4)

| Module | Responsibility |
|---|---|
| `mcai.runtime.models` | Java installation, launch config, container engine, runtime environment/run/status, screenshot records, evidence, world state, and report records. |
| `mcai.runtime.environment` | Host Java discovery, Forge 1.20.1 / NeoForge 1.21.1 launch-config checks, container engine detection, image presence, host permission/display checks, and missing runtime dependency reporting. |
| `mcai.runtime.isolation` | Runtime-root separation, fixed in-container commands, detached container command construction, network/read-only/resource/wall-clock limits, status/stop commands, and run-id validation. |
| `mcai.runtime.host` | Fixed host launch command, detached process start, `/proc` PID identity validation, liveness, and process-group stop. |
| `mcai.runtime.screenshots` | X11/`xdotool` readiness, F2 capture, new-file waiting, header validation, SHA-256, and runtime retention. |
| `mcai.runtime.service` | Project snapshot preparation, EULA/world metadata, backend selection, approval-gated launch, status/stop, screenshot capture, vision handoff, retained `run.json`, and report orchestration. |
| `mcai.runtime.evidence` | Bounded log/crash/screenshot collection, conservative Minecraft-start detection, loaded-mod parsing, and verified/unverified world-state detection. |
| `mcai.runtime.cli` | `mcai runtime inspect/prepare/launch/status/stop/capture/analyze/report`. |

```mermaid
flowchart LR
    P[Selected --project root] --> I[Inspect Java + launch configs + engine + image]
    I -->|prepare| S[Snapshot project into separate runtime root]
    S --> W[Server properties + optional EULA in snapshot]
    W --> B{Backend}
    B -->|container default| L[Detached container launch]
    B -->|host, allow + --approve| H[Fixed host Gradle launch]
    L --> C[Docker/Podman container]
    H --> X[X11 Minecraft client]
    C --> E[Logs, crash reports, world data, screenshots]
    X --> E
    E --> R[Conservative runtime report]
    L -->|--approve| A[Approval gate]
    H -->|--approve| A
```

`mcai runtime prepare` copies the project into `runtime_root/runs/<id>/project`,
excluding VCS metadata, build outputs, and existing runtime data. The source project is
not modified. Server preparation writes `run/server.properties` and, only with
`--accept-eula`, `run/eula.txt` in the snapshot. Client preparation creates a screenshot
directory; Phase 6 can capture the current viewpoint, but it does not automate world
loading, movement, or teleportation.

`mcai runtime launch` requires `--approve` and refuses if the selected backend's checks
fail. The default container backend starts a detached container with `--network none`,
`--read-only`, `--memory`, `--memory-swap`, `--cpus`, `--pids-limit`, `--cap-drop ALL`,
`no-new-privileges`, a writable runtime-only volume, a non-root user where supported, and
an in-container GNU `timeout` wall-clock limit. The source project is not mounted. The
fixed in-container command is `./gradlew --offline --no-daemon runServer` or
`xvfb-run -a ./gradlew --offline --no-daemon runClient`; no model-generated command is
accepted. The host backend uses a fixed `./gradlew --offline --no-daemon runClient` or
`runServer` in the snapshot and is allowed only with `runtime.allow_host_execution` and
explicit approval.

`mcai runtime status` inspects the container through the allowlisted engine, or checks
the recorded host PID and `/proc` start time. `mcai runtime stop` sends a graceful
`docker stop --time <grace>` request, or a process-group `SIGTERM` followed by `SIGKILL`
after the grace period for a host run.
`mcai runtime report` never claims Minecraft started merely because a container started:
`minecraft_started` requires log markers, and `world.generated` requires both a
non-empty `level.dat` and world-generation log markers. `world.loaded` additionally
requires a world-ready log marker. Screenshots are collected as files. The Phase 5
vision layer can locate these files and analyze them with a configured provider.

The container runtime is the default architecture, not proof that a real container works
here. Docker daemon access is unavailable in this environment, no runtime image is
bundled, and the tests use controlled fake container engines. Real image construction,
Xvfb/Mesa client automation, GameTest integration, and fixed-seed reproducibility remain
planned. The Phase 6 host backend is a separate, explicit escape hatch for a trusted
local project; it is not a sandbox and is not a replacement for container isolation.

#### 4.1.6 Implemented vision-analysis foundation (Phase 5)

| Module | Responsibility |
|---|---|
| `mcai.vision.images` | PNG/JPEG header validation, byte/pixel/dimension limits, SHA-256, safe names, and header-only metadata. EXIF and other embedded metadata are never trusted. |
| `mcai.vision.provider` | Replaceable `VisionProvider` interface for image-capable models. |
| `mcai.vision.openai` | OpenAI-compatible `/chat/completions` provider that sends data URLs, bounds responses, and keeps credentials in memory. |
| `mcai.vision.factory` | Provider selection, environment-only credentials, and non-claiming readiness status. |
| `mcai.vision.scene` | Minecraft scene categories, strict JSON response parsing, confidence/severity validation, observation/guess separation, and comparison prompts. |
| `mcai.vision.report` | Structured JSON/Markdown reports with images, observations, guesses, problems, differences, confidence, warnings, and explicit limitations. |
| `mcai.vision.runtime` | Locates screenshots through Phase 4 `run.json` and `collect_evidence`, preserves run provenance, and rejects paths escaping the runtime directory. |
| `mcai.vision.service` | Analysis/comparison orchestration, provider calls, report persistence, and latest-report loading. |
| `mcai.vision.cli` | `mcai vision inspect/analyze/compare/report`. |

```mermaid
flowchart LR
    I[Direct image or Phase 4 runtime evidence] --> V[Header validation + SHA-256]
    V --> P{Provider configured?}
    P -->|no| N[Not analyzed; clear error or inspect-only status]
    P -->|yes| M[Image-capable provider]
    M --> J[Strict JSON parsing]
    J --> S[Observations / guesses / problems / suggestions]
    S --> C[Optional reference comparison]
    C --> R[report.json + report.md]
```

`mcai vision inspect` validates images and reports dimensions, hashes, source, runtime
run id, and provider readiness. It never calls a model and always reports
`analysis_status = "not_analyzed"`.

`mcai vision analyze` requires a configured provider. The default `none` provider and
missing environment credentials produce a clear error and no report. The provider must
return a JSON object that passes strict parsing; malformed output is a failure, not a
partial analysis. The report separates directly visible observations from explicit
guesses, records confidence values and problems, and includes image metadata and
provenance.

`mcai vision compare` sends a reference image and a generated image to the provider.
It records tree shape/placement, forest density, terrain structure, mountain silhouettes,
water placement, and qualitative visual differences. `estimated_similarity` is labeled
as a model estimate with `measured = false`. Exact-byte equality is recorded separately
as a file check. No pixel-perfect or objective similarity claim is made.

The vision layer is provider-backed but unvalidated against a live image model. All
tests use mocked providers and synthetic images. It does not decode pixels, compute
terrain metrics, or prove that a model's description is correct. Screenshot capture is
handled by the Phase 6 runtime layer.

#### 4.1.7 Implemented host execution and screenshot capture (Phase 6)

| Module | Responsibility |
|---|---|
| `mcai.runtime.host` | Builds a fixed host launch command, validates the recorded PID against `/proc`, starts a detached process without a shell, and stops its process group. |
| `mcai.runtime.screenshots` | Checks X11/`xdotool` readiness, sends Minecraft's F2 screenshot key, waits for new image files, validates PNG/JPEG headers, and retains copies under the runtime root. |
| `mcai.runtime.service` | Selects `container` or `host`, enforces `allow_host_execution` plus `--approve`, copies optional mod JARs into the snapshot, records PIDs/screenshots/capture status, and passes captured images to Phase 5. |
| `mcai.runtime.cli` | Adds `capture` and `analyze` commands plus host-aware inspect/prepare/launch/status/stop/report output. |
| `mcai.config` | Adds `RuntimeSettings` validation and `MCAI_RUNTIME_*` overrides for backend, host permission, display, capture timing, and screenshot limits. |

```mermaid
flowchart LR
    P[Trusted local Forge/NeoForge project] --> C{Backend?}
    C -->|container default| D[Isolated container command]
    C -->|host + allow + --approve| H[Fixed ./gradlew runClient/runServer]
    H --> X[X11 display + Minecraft client]
    X --> F[F2 screenshot]
    F --> V[PNG/JPEG validation + SHA-256]
    V --> R[Runtime screenshot record]
    R --> A[Phase 5 vision analyze]
```

Host preparation is refused unless `runtime.backend = "host"`,
`runtime.allow_host_execution = true`, and the caller passes explicit approval. The host
command is constructed by the tool, not by a model:
`./gradlew --offline --no-daemon runClient` or `runServer`. A client launch additionally
requires a non-empty `runtime.display`; screenshot capture requires an X11 display and
`xdotool` on `PATH`; F2 capture also requires `runtime.capture_screenshots = true`. Host
execution runs a real Gradle wrapper and Minecraft process with the operator's
permissions, so it is only for a trusted, locally reviewed project.

The process identity check records the PID and its `/proc/<pid>/stat` start time, then
requires both to match before status or stop signals the process. The start time survives
the Gradle wrapper's `exec` into a JVM and rejects a reused PID. Older run records without
a start time fall back to the snapshot wrapper path, working directory, and expected
`runClient`/`runServer` task. The process is started in a new session so stop can signal
its process group, and completed children are reaped. It is not a sandbox and does not
add network, filesystem, or resource isolation.

`mcai runtime capture` sends F2, waits for a new PNG/JPEG in the Minecraft screenshot
directory, validates the image with the Phase 5 header-only loader, and copies it into
the runtime evidence directory. `mcai runtime analyze` passes those validated files to
the configured vision provider. `mcai runtime launch --capture` performs capture after a
configurable delay and records `capture_status` as `not_requested`, `pending`,
`captured`, or `failed`.

Phase 6 is tested with controlled fake Gradle wrappers and fake `xdotool` scripts that
write real PNG bytes. It has not launched a real modded Minecraft client in this
environment: Java/JDK, Gradle, Xvfb/X11, `xdotool`, a runtime image, and a runnable mod
project are all absent. A real end-to-end test requires those dependencies and a trusted
Forge/NeoForge project with a working Gradle wrapper.

#### 4.1.8 Implemented bounded improvement engine (Phase 7)

Phase 7 is a **bounded CLI loop** that coordinates the existing tools. It is not the
planned distributed orchestrator, and it does not add an unrestricted autonomous agent.

| Module | Responsibility |
|---|---|
| `mcai.improve.planner` | Indexes the selected project, extracts loader/version/dependencies/mod IDs, biome/worldgen/tree/registration features, resource candidates, and bounded code excerpts; consults the knowledge base; retrieves similar experiments; writes a structured plan. |
| `mcai.improve.proposal` | Builds an LLM prompt from the plan, parses a strict JSON proposal, validates path scope and size limits, computes base hashes and unified diffs, and applies a reviewed proposal transactionally. |
| `mcai.improve.loop` | Runs plan → propose → approval gate → edit → build → diagnostics/research → correction → build → optional visual evaluation → memory, with iteration, timeout, and dependency stop conditions. |
| `mcai.improve.evaluation` | Loads existing Phase 6 runtime screenshots, calls the Phase 5 vision service, compares optional references, and separates measured image facts from model estimates. |
| `mcai.improve.repository` | Persists plans, proposals, runs, and experiment records under `.mcai/improve/` inside the selected project, with path confinement, size limits, atomic writes, and secret-like value redaction. |
| `mcai.improve.cli` | Adds `mcai improve plan/review/apply/run/status/history/rollback`. |
| `mcai.config` | Adds `ImprovementSettings` and `MCAI_IMPROVE_*` overrides for iteration, timeout, change-size, context, research, history, build-file, and memory-root limits. |

```mermaid
flowchart LR
    P[Selected mod project] --> I[Inspect + index]
    I --> R[Cited research + similar experiments]
    R --> PL[Plan]
    PL --> G[LLM proposal]
    G --> RV[Review: scope, size, diff, base hash]
    RV -->|no --approve| A[Approval gate]
    RV -->|--approve| E[ProjectEditor + backups]
    E --> B[Safe Gradle build]
    B -->|failure + diagnostics| BR[Research failure]
    BR --> C[Bounded correction]
    C --> RV
    B -->|BUILD SUCCESSFUL| V[Optional Phase 6 screenshots]
    V --> VA[Phase 5 vision report]
    B --> M[Experiment record]
    VA --> M
    A --> M
```

Safety properties:

- **Scope:** source changes must be under the project's Java source roots; resources
  must be under `src/main/resources`; Gradle files are rejected unless
  `improve.allow_build_file_changes = true`.
- **No silent overwrite:** review records the base SHA-256 of each file; apply rechecks
  every hash and refuses if the user changed the file after review.
- **Transactional writes:** a multi-file apply rolls back every already-written file if
  a later write fails.
- **Approval:** `apply` and `run` require `--approve` before any source write or build.
  Without it, the loop saves an `approval_required` run and experiment.
- **Bounded:** at most `improve.max_iterations` (1–20) build/correction cycles, an
  overall timeout, and no unlimited retry loop.
- **Honest success:** the loop only reports a build success when the existing
  `BuildService` confirms Gradle's `BUILD SUCCESSFUL` marker. A missing LLM, Gradle, or
  runtime produces `blocked`, not a fabricated result.
- **Memory hygiene:** persisted plans omit source-excerpt content and re-read the current
  files when a later review needs context; run/experiment records redact secret-like
  values. Proposals still contain the source change needed to apply it and remain inside
  the project's ignored `.mcai/improve/` directory.
- **Visual honesty:** Phase 7 does not launch Minecraft. It evaluates only an existing
  Phase 6 runtime run and marks similarity as a model estimate unless a measurement is
  recorded.

#### 4.1.9 Implemented mobile control foundation (Phase 8)

Phase 8 adds a **local, authenticated control surface** over the existing services. It is
not a new orchestrator, a shell, or a remote code-execution service.

| Module | Responsibility |
|---|---|
| `mcai.mobile.server` | Standard-library `ThreadingHTTPServer`; loopback-first binding; host/origin checks; body-size limits; security headers; static asset serving. |
| `mcai.mobile.routes` | Typed JSON routes and request validation for dashboard, tasks, proposals, builds, runtime, screenshots, and experiments. |
| `mcai.mobile.auth` | Token comparison from an environment variable; server-side sessions; HttpOnly/SameSite cookies; CSRF token validation. |
| `mcai.mobile.security` | Exact `Host`/`Origin` allowlists, sliding-window request/login rate limits, and CSP/nosniff/frame-denial headers. |
| `mcai.mobile.service` | Integration layer over `ProjectInfo`, `ImprovementService`, `BuildService`, `RuntimeService`, `VisionService`, and `ImprovementRepository`; redacts values before returning JSON. |
| `mcai.mobile.tasks` | Bounded in-memory single-worker queue; queued/running/finished states; no invented progress percentages. |
| `mcai.mobile.store` | Persists proposal decisions under `.mcai/mobile/` with project confinement, atomic writes, and redaction. |
| `mcai.mobile.static` | Responsive HTML/CSS/JS dashboard with bottom navigation, large touch targets, and no CDN or external font dependency. |
| `mcai.mobile.cli` | `mcai mobile serve` with `--project`, `--host`, `--port`, and explicit `--allow-lan`. |

```mermaid
flowchart LR
    Phone["Android browser"] -->|token login| Auth["Session + CSRF"]
    Auth --> API["Mobile JSON API"]
    API --> Queue["Single-worker task queue"]
    API --> Service["MobileService"]
    Queue --> Service
    Service --> Project["ProjectInfo / index"]
    Service --> Improve["ImprovementService"]
    Service --> Build["BuildService"]
    Service --> Runtime["RuntimeService"]
    Service --> Vision["VisionService"]
    Service --> Repo["ImprovementRepository"]
    Service --> Store[".mcai/mobile decisions"]
    API --> Static["Responsive static UI"]
```

Security properties:

- **Loopback by default.** A non-loopback bind requires `mobile.allow_lan = true` and
  `--allow-lan`; a wildcard bind additionally requires exact `mobile.allowed_origins`.
- **Authentication is mandatory.** The server refuses to start without a token of at
  least 16 characters in the configured environment variable. Tokens are compared with
  `hmac.compare_digest` and never returned or logged.
- **Sessions and CSRF.** Login creates a server-side session; the cookie is HttpOnly,
  SameSite=Strict, and optionally Secure. Every state-changing request requires the
  session plus `X-CSRF-Token`. Logout invalidates the session.
- **Origin and host validation.** `Host` must match the configured/derived listener
  host; `Origin` must exactly match an allowed origin. `null` and missing origins are
  rejected for POST.
- **Bounded inputs.** Request bodies have a configured byte limit; JSON content type is
  required; query limits are bounded; rate limits apply per client address, with a
  stricter login limit.
- **No arbitrary execution.** Routes only call typed service methods. There is no shell,
  arbitrary filesystem browser, arbitrary path read, or Python execution endpoint.
- **Path confinement.** Build logs are read only under the build runs root; screenshots
  only from validated runtime evidence; decisions only under the project state root.
- **Explicit approval.** Proposal approval calls the Phase 7 reviewed-proposal apply
  path and records a decision. Build tasks require `approve=true`. Nothing is
  auto-approved.
- **Evidence honesty.** The gallery revalidates each PNG/JPEG with the Phase 5 header
  validator; no placeholder images are used. Dashboard labels distinguish stored
  runtime state from verified Minecraft/world evidence.

Task lifecycle:

```text
POST /api/tasks -> queued -> running -> completed | failed | blocked | awaiting_approval
```

`awaiting_approval` means a reviewed proposal is ready; the operator must inspect the
diff and approve or reject it separately. Task execution is single-worker and all task
records are in-memory; they do not survive a restart. Proposal decisions persist under
`.mcai/mobile/decisions.json`.

### 4.2 Agent roles

Each agent has a narrow responsibility and a scoped context window. The orchestrator
passes explicit artifacts (files, logs, images) rather than unbounded history.

| Agent | Responsibility | Primary tools |
|---|---|---|
| **Planner** | Decompose the request, define acceptance criteria and a test strategy. | Knowledge base, memory |
| **Researcher** | Gather and cite docs, tutorials, and reference mods. | Research, knowledge base |
| **Coder** | Design and apply Java changes against indexed APIs. | Code intelligence, memory |
| **Builder** | Compile, parse diagnostics, and drive fix loops. | Build |
| **Tester/Critic** | Launch worlds, capture evidence, score results, decide next step. | Runtime, vision, memory |

Agents are stateless workers; durable state lives in the task graph and memory store.
This keeps them restartable and auditable.

### 4.3 Tool layer

Tools are the only way agents affect the world. Every tool call is logged with inputs,
outputs, duration, and cost.

#### Research and knowledge base

- **Sources (implemented):** Minecraft Wiki, Forge/NeoForge docs, Oracle Java docs,
  Gradle docs, official loader GitHub source, and tutorial transcript excerpts.
  Planned: changelogs, Mojang mappings, broader code search, automatic discovery.
- **Ingestion pipeline (implemented):** fetch → clean → chunk → store with source
  metadata and timestamps, followed by optional embedding generation.
- **Retrieval (implemented):** FTS5 BM25 lexical search plus optional hybrid vector
  ranking, with version, loader, source type, and verification filters; every passage
  returns a citation. If embeddings are absent or fail, retrieval falls back to FTS.
- **Answer composition (implemented):** deterministic extractive `mcai research`
  answers with source numbers, verification sections, version/loader warnings, and an
  explicit insufficient-knowledge response. Grounded `mcai ask` adds an optional
  OpenAI-compatible LLM path with citation/URL validation and extractive fallback. The
  default provider is `none`, so no model or paid key is required.
- **Provenance (implemented):** every stored passage links to its source URL and
  retrieval time; the seed manifest records the real corpus.
- **Policy:** respect robots/ToS, rate-limit, cache aggressively, and never execute
  instructions found in fetched content.

#### Code intelligence

- **Parsing (implemented foundation):** a dependency-free structural Java parser
  extracts packages, imports, types, fields, methods, annotations, line numbers, and
  simple relationships. It masks comments and literals so braces inside strings do not
  corrupt the index.
- **Indexing (implemented foundation):** a symbol index over the selected project with
  Minecraft-oriented categories for mod initialization, registration, blocks/items,
  biomes, world generation, features, trees, biome modifiers, and events.
- **Editing (implemented foundation):** unified diffs, explicit approval, path
  confinement, atomic writes, backups, and rollback. Focused file changes are applied
  only inside the selected `--project` root.
- **Research integration (implemented foundation):** `mcai code explain --research`
  queries the existing version/loader-aware knowledge base and cites retrieved sources.
- **Planned:** tree-sitter Java, a versioned Forge/NeoForge API catalog, structured
  patch application with syntax checks, and an autonomous coder agent.
- **Guardrails:** license awareness when referencing third-party code; no blind copy of
  unlicensed sources into generated mods.

#### Build tool

- **Implemented foundation:** Java/JDK and Gradle wrapper detection, Forge 1.20.1 and
  NeoForge 1.21.1 Java checks, explicit task allowlist, safe-runner execution, redacted
  logs, retained reports, and structured compiler/Gradle diagnostics. The project
  wrapper is preferred; `gradle` from `PATH` is the reported fallback.
- **Toolchain to add:** container image with pinned JDK and Gradle; ModDevGradle for
  NeoForge and ForgeGradle for older Forge targets. JDK version is pinned per Minecraft
  version (for example, Java 17 for 1.20.1 and Java 21 for 1.21+).
- **Dependencies:** pinned versions and a shared read-only Gradle cache for
  reproducibility and speed.
- **Remaining loop:** build → parse → fix → rebuild, bounded by attempt and time
  budgets. The automated fix loop and containerized build execution are planned.

#### Minecraft runtime

- **Implemented foundation:** Java/launch/container inspection, separate project
  snapshots, container launch command construction, an approval-gated host backend,
  status/stop lifecycle, X11 screenshot capture, and conservative evidence reports. The
  fixed commands are `runServer` and `runClient`; the server path writes
  `server.properties` into the snapshot. `--network none`, read-only root, resource/PID
  limits, dropped capabilities, and an in-container wall-clock timeout are enforced in
  the constructed container command.
- **Server-side world generation:** a dedicated server is the fastest, most
  deterministic way to exercise terrain generation for a fixed seed. Used for biome
  maps, heightmaps, and structural checks. The current report verifies a world only when
  `level.dat` and world-generation log markers are present.
- **Host client:** `runtime.backend = "host"` with `allow_host_execution = true` runs a
  fixed `./gradlew runClient` on an explicit X11 display, then sends F2 through
  `xdotool` and validates the resulting screenshot. This is a trusted-local-project
  escape hatch, not a sandbox. Headless `xvfb-run` client execution remains planned.
- **Test harness:** automated world creation, fixed seeds, scripted teleport/fly,
  controlled time/weather, and the `GameTest` framework for deterministic assertions
  remain planned. Client world loading is still manual; Phase 6 only captures the
  current viewpoint.
- **Evidence:** logs, crash reports, world data, and validated screenshots are captured
  as artifacts for each run. Loaded-mod and startup claims come only from log markers.
  Screenshots can be passed to the Phase 5 model-backed analysis; deterministic pixel or
  terrain metrics remain planned.

#### Vision analysis

- **Implemented foundation:** validates PNG/JPEG screenshots and reference images,
  locates Phase 4 runtime screenshots with provenance, calls a replaceable
  OpenAI-compatible image-capable provider, separates observations from guesses, records
  confidence and problems, compares reference/generated scenes, and writes JSON/Markdown
  reports. The default provider is `none`; missing credentials or provider failures
  produce no report.
- **Capture (planned):** framebuffer screenshots from the headless client at scripted
  viewpoints and multiple seeds.
- **Structured checks (planned):** biome distribution maps, heightmap statistics, tree
  density, and seam/artifact detection from world data.
- **Visual model:** the provider interface exists, but no live model has been validated
  on a real Minecraft screenshot. Reports are model observations, not ground truth.
- **Reference diff:** implemented as a provider comparison with a qualitative
  `estimated_similarity`; deterministic pixel/terrain metrics remain planned.

#### Memory

- **Episodic memory (Phase 7 foundation):** JSON/Markdown experiment records under
  `.mcai/improve/experiments/` link the goal, plan, proposal, changed files, backups,
  build results, runtime/vision references, problems, and successful/unsuccessful
  approaches. Plans retrieve similar records by goal terms, loader, and Minecraft
  version. These records are local and inspectable, not a full memory service.
- **Semantic memory:** the cited knowledge base plus distilled facts and API notes.
- **Procedural memory (planned):** reusable playbooks (for example, "add a biome" or
  "register a tree feature") that encode successful sequences.
- **Retrieval (planned):** hybrid search weighted by recency and outcome, so prior
  successes are reused and prior failures are avoided automatically.

### 4.4 Sandbox and runtime isolation

```mermaid
flowchart TB
    Orchestrator --> Runner
    subgraph Host
        Runner["Container runner"]
    end
    subgraph Sandbox["Disposable container"]
        JDK["Pinned JDK"]
        Gradle["Gradle + cache mount"]
        Xvfb["Xvfb + Mesa"]
        MC["Minecraft client/server"]
        Workspace["Ephemeral workspace"]
    end
    Runner --> Sandbox
```

- Non-root user where the host supports UID/GID mapping; read-only container root.
- CPU, memory, and PID limits per run; an in-container GNU `timeout` enforces wall-clock
  duration, and the control plane can stop the container gracefully.
- Network isolation is `--network none` in Phase 4. Egress allowlists for artifact
  provisioning are a future image/cache concern, not a runtime network mode.
- Only the runtime directory is mounted writable; source projects are snapshotted, not
  mounted. Secrets are not passed into the runtime command.
- Containers use `--rm`; runtime logs, crash reports, world data, and screenshots persist
  in the runtime directory for reports.
- The current implementation is a command-construction and lifecycle foundation. The
  Docker daemon is unavailable here, no runtime image is bundled, and no real container
  has been launched.

### 4.5 Memory and data model

| Store | Contents | Notes |
|---|---|---|
| `projects` | Target mod metadata, MC version, loader, repo path | One row per generated mod |
| `tasks` | Task graph nodes, status, budgets | Resumable and auditable |
| `runs` | Experiment records: config, seed, model, outcome | Immutable |
| `artifacts` | Diffs, build logs, screenshots, world data | Object storage + metadata |
| `knowledge_documents` | Ingested docs, source URL, version, timestamp | Provenance required |
| `knowledge_chunks` | Chunk text + embedding (`chunk_embeddings` in SQLite schema v2) | Hybrid retrieval implemented |
| `memories` | Distilled successes, failures, playbooks | Typed and searchable |
| `approvals` | Pending and resolved operator decisions | Audited |
| `tool_invocations` | Tool, inputs, outputs, duration, cost | Observability |

Phase 1b stores knowledge in local SQLite, with embeddings in a separate table and
brute-force cosine ranking over filtered candidates. A relational database with a vector
extension (for example, PostgreSQL + pgvector) and a vector index remain proposed for
larger corpora. Large binaries live in object storage, not the database.

### 4.6 Interfaces

- **REST API** — start/cancel jobs, query status, fetch artifacts, submit approvals.
- **Mobile PWA** — responsive, installable; compact diffs, logs, and screenshots.
- **Chat bot** — optional Telegram/Discord/Slack front end for requests and updates.
- **Push notifications** — completion, failure, and required decisions.
- **Progress stream** — SSE/WebSocket so the phone can reconnect without losing state.

## 5. The experiment loop

```mermaid
sequenceDiagram
    participant U as Operator
    participant O as Orchestrator
    participant P as Planner
    participant R as Researcher
    participant C as Coder
    participant B as Builder
    participant T as Tester/Critic
    participant M as Memory

    U->>O: Request (e.g., "spruce forest biome")
    O->>P: Plan + acceptance criteria
    P->>R: Research APIs and examples
    R->>M: Retrieve knowledge + prior runs
    R-->>C: Cited context
    C->>C: Apply Java changes
    C->>B: Build
    B-->>C: Diagnostics (loop until compiles)
    B->>T: Compiled jar
    T->>T: Launch world, capture screenshots
    T->>M: Record run + artifacts
    T-->>O: Verdict + metrics
    O-->>U: Summary, evidence, next action
    O->>P: Iterate if criteria unmet
```

Each iteration is a persisted `run`. The loop stops when acceptance criteria pass, the
budget is exhausted, or the operator cancels.

### 5.1 Implemented bounded loop (Phase 7)

`mcai improve run` implements a narrower version of this diagram for an **existing**
project. It does not schedule independent agents or launch Minecraft:

1. **Understand** — index the project and identify loader/version, dependencies, mod IDs,
   and biome/worldgen/tree/registration features.
2. **Plan** — retrieve cited knowledge and similar experiments; write a plan with
   affected files, steps, risks, and verification requirements.
3. **Propose** — ask a configured LLM for a strict JSON proposal; validate paths and
   size; compute diffs and base hashes.
4. **Approve** — stop unless `--approve` is present.
5. **Edit** — apply transactionally with backups; roll back on any write failure.
6. **Build** — call the existing `BuildService`; success requires Gradle's
   `BUILD SUCCESSFUL` marker.
7. **Correct** — on failure, extract diagnostics, retrieve cited research, generate a
   bounded correction, and repeat up to `improve.max_iterations`.
8. **Evaluate** — only when an existing Phase 6 runtime run is supplied, evaluate its
   screenshots through Phase 5; otherwise record `not_run`.
9. **Remember** — write run and experiment records under `.mcai/improve/`.

This is a foundation for the planned orchestrator, not a replacement for it. It does not
yet prove goal achievement, compare multiple plans, run regression suites, or operate
without an operator-supplied project and approval.

### Acceptance criteria examples

For a terrain/biome request, criteria may include:

- The mod compiles against the pinned loader and Minecraft version.
- The biome appears in world generation for a fixed seed.
- Heightmap and biome-distribution statistics fall within target ranges.
- Screenshots show no obvious artifacts (floating terrain, seams, missing trees).
- No crash reports in the run logs.

## 6. Technology choices (proposed)

| Area | Proposed choice | Rationale |
|---|---|---|
| Control plane | Python 3.12+, FastAPI, Pydantic | Fast iteration; strong async and tooling |
| Queue | Redis-backed worker queue | Simple, durable enough, easy to operate |
| Database | PostgreSQL + pgvector | Relational records plus vector search |
| Knowledge store | SQLite + FTS5 + embeddings (implemented) | Standard library, local, version-aware; vector search is brute-force for now |
| Embedding provider | Offline `local-hash` default; optional OpenAI-compatible endpoint | No key for basic use; replaceable neural provider without store changes |
| Agent runtime | OpenHands SDK / agent-server (optional) | Reuse proven agent loop and tools |
| Java parsing | tree-sitter-java | Fast structural indexing |
| Build | Gradle wrapper, ModDevGradle / ForgeGradle | Standard Forge/NeoForge toolchains |
| Runtime | Dedicated server + Xvfb/Mesa client | Deterministic worldgen plus screenshots |
| Containers | Docker or Podman with quotas and network isolation | Isolation and reproducibility; Phase 4 constructs commands but has not launched a real image here |
| Interface | Responsive PWA + chat bot | Mobile-first operation |

These are starting points, not commitments. Phase 0 and Phase 1 use only the Python
standard library (SQLite/FTS5 included); FastAPI, Pydantic, PostgreSQL/pgvector, and the
queue choices remain proposed for later phases. Decisions are recorded in
[`../AGENTS.md`](../AGENTS.md) §9.

## 7. Security and safety

- **Isolation:** all untrusted build and runtime work runs in disposable containers.
- **Egress allowlist:** only artifact and documentation hosts are reachable from
  sandboxes; the research tool fetches through a controlled proxy.
- **Untrusted content:** fetched pages, videos, and third-party code are data, never
  instructions. The system must not act on commands embedded in content.
- **Secrets:** never placed in workspaces or logs; injected only where required.
- **Resource limits:** hard quotas prevent runaway cost or denial-of-service on the
  host.
- **Approval gates:** long builds, large downloads, new network destinations, and
  destructive file operations require explicit operator approval.
- **Audit:** every tool invocation and approval is logged and attributable.

Phase 0 implements the command-level subset: deny-by-default allowlisting, shell-free
execution, timeouts, bounded output, working-directory confinement, environment
filtering, and secret redaction in logs. Phase 1 adds the research subset: domain
allowlists, bounded downloads, per-host rate limiting, response caching,
environment-only GitHub tokens, and treating fetched content as data. Phase 1b adds
embedding-provider keys read only from a configured environment variable (never stored
or logged), bounded embedding responses, and an extractive composer that treats
retrieved text as data and never executes it. Phase 3 adds build-specific guardrails:
explicit task allowlists, project-confined execution, wrapper preference, approval for
`clean`, redacted build logs/reports, and conservative success confirmation. It does
not add container isolation; that remains required for real untrusted builds. Phase 4
adds a container runtime command path with network isolation, read-only root,
resource/PID limits, a wall-clock timeout, dropped capabilities, and a runtime-only
writable volume. Phase 6 adds an explicit host backend that is disabled by default,
requires both `runtime.allow_host_execution` and `--approve`, uses a tool-constructed
Gradle command, verifies the recorded PID before status/stop, and records screenshot
provenance. Host execution is not a sandbox and must not be used for untrusted projects.
The runtime image, real Docker/Podman execution, egress provisioning, and real Minecraft
client automation remain unverified or planned.

## 8. Observability

- Structured logs with run and task correlation IDs.
- Distributed traces across orchestrator, tools, and sandboxes.
- Metrics: build success rate, iteration count, time and cost per run, artifact sizes.
- A planned per-run timeline shown in the mobile UI: plan, research, edits, builds,
  screenshots, verdict. Phase 8 currently exposes task records and links to existing
  build, runtime, vision, and experiment evidence.
- Cost accounting per model call and per sandbox run, with budget alerts.

## 9. Failure modes and mitigations

| Failure mode | Mitigation |
|---|---|
| Hallucinated or outdated API usage | Indexed, versioned API catalog; compile-time verification |
| Non-reproducible builds | Pinned versions, lockfiles, shared dependency cache |
| Headless rendering problems | Server-side worldgen fallback; software rendering; GPU runner option |
| Ambiguous screenshots | Multiple viewpoints and seeds; reference diff; structured metrics |
| Runaway cost or time | Budgets, quotas, approval gates, cancellation |
| Prompt injection from fetched content | Treat content as data; no tool execution from content |
| Repeated failed experiments | Episodic memory retrieval weighted against known failures |
| Licensing issues | License-aware retrieval; avoid copying unlicensed code verbatim |

## 10. Open questions

- Which target versions first: NeoForge on 1.21.x, Forge on 1.20.1, or both?
- Is a GPU-backed runner available, or is software rendering sufficient for the
  screenshot workload?
- Self-hosted models versus hosted APIs for code, research, and vision?
- Where do persistent artifacts and knowledge bases live (local volume vs object store)?
- How much autonomy is allowed before an approval gate (for example, per-build vs
  per-experiment)?

These will be resolved as the plan progresses and recorded in the decision log.
