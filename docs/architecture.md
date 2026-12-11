# Architecture

> **Status: partially implemented.** The Phase 0 control-plane foundation, the
> Phase 1b/1c/1d knowledge and research foundation, the Phase 2 code-intelligence
> foundation, and the Phase 3 safe-build foundation are implemented in `src/mcai/`:
> real source connectors, SQLite FTS5 + hybrid vector retrieval, replaceable embedding
> providers, query-aware ranking, cited answers, provenance, version filters, grounded
> LLM answer generation, Gradle/Java project detection, structural Java parsing/indexing,
> path-confined approved edits, Java/Gradle compatibility checks, allowlisted Gradle
> execution through the safe runner, retained logs/reports, and structured compiler
> diagnostics. The default vector provider is offline lexical feature hashing, not a
> neural semantic model. The default LLM provider is `none`, so `mcai ask` returns the
> deterministic extractive answer unless an OpenAI-compatible provider and environment
> key are configured. The Java parser is navigation-grade, not tree-sitter or a compiler
> front end. The build layer is a host-runner foundation, not a sandbox; JDK/Gradle are
> absent from this environment, so no real mod has been compiled here. The remaining
> components below — tree-sitter/API catalog, coder agent, containerized builds and the
> automated fix loop, runtime, vision, memory, and interfaces — remain planned. See
> [`development-plan.md`](development-plan.md) for the build order and live status.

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

- **Server-side world generation:** a dedicated server is the fastest, most
  deterministic way to exercise terrain generation for a fixed seed. Used for biome
  maps, heightmaps, and structural checks.
- **Headless client:** the client runs under Xvfb with Mesa software rendering
  (llvmpipe) to produce screenshots without a GPU. A GPU-backed runner is an optional
  acceleration path.
- **Test harness:** automated world creation, fixed seeds, scripted teleport/fly,
  controlled time/weather, and the `GameTest` framework for deterministic assertions.
- **Evidence:** logs, crash reports, world data, and screenshots are captured as
  artifacts for each run.

#### Vision analysis

- **Capture:** framebuffer screenshots from the headless client at scripted viewpoints
  and multiple seeds.
- **Structured checks:** biome distribution maps, heightmap statistics, tree density,
  and seam/artifact detection from world data.
- **Visual model:** a vision-language model describes the scene and flags anomalies
  (floating terrain, abrupt biome edges, missing vegetation, broken textures).
- **Reference diff:** compare the same seed rendered by vanilla versus the mod to
  isolate the effect of the change.

#### Memory

- **Episodic memory:** immutable records of each experiment (request, diff, build logs,
  screenshots, metrics, verdict).
- **Semantic memory:** the cited knowledge base plus distilled facts and API notes.
- **Procedural memory:** reusable playbooks (for example, "add a biome" or "register a
  tree feature") that encode successful sequences.
- **Retrieval:** hybrid search weighted by recency and outcome, so prior successes are
  reused and prior failures are avoided.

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

- Non-root user, ephemeral workspace, read-only toolchain layers where possible.
- CPU, memory, disk, and wall-clock quotas per run; runaway processes are killed.
- Network egress restricted to allowlisted artifact and documentation hosts.
- Secrets injected as environment variables or a secret store, never written into the
  workspace.
- Containers are discarded after each experiment; only declared artifacts persist.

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
| Containers | Docker with quotas and egress rules | Isolation and reproducibility |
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
not add container isolation; that remains required for real untrusted builds. Container
isolation and egress proxy
enforcement remain planned.

## 8. Observability

- Structured logs with run and task correlation IDs.
- Distributed traces across orchestrator, tools, and sandboxes.
- Metrics: build success rate, iteration count, time and cost per run, artifact sizes.
- A per-run timeline shown in the mobile UI: plan, research, edits, builds, screenshots,
  verdict.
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
