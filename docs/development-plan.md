# Development Plan

> **Status: Phase 8 mobile control interface foundation implemented; live end-to-end
> validation pending.** The control plane,
> version-aware knowledge base, replaceable embedding providers, hybrid retrieval,
> query-aware ranking, cited `mcai research`, grounded `mcai ask`, a project/code layer,
> a safe build layer, a container runtime layer, a vision-analysis layer, a
> host-execution/screenshot-capture layer, and a bounded improvement-engine layer are
> implemented. Phase 3 adds
> Java/JDK and Gradle wrapper detection, Forge 1.20.1 / NeoForge 1.21.1 Java checks,
> missing-dependency reporting, an explicit Gradle task allowlist, safe-runner execution
> with timeouts and output limits, retained redacted logs/reports, structured
> compiler/Gradle diagnostics, and optional cited research for failures. Phase 4 adds
> host Java/launch-config/container-engine inspection, project snapshots outside the
> source tree, network-isolated and resource-limited container command construction,
> approval-gated detached launch, status/stop lifecycle, and conservative evidence
> reports for logs, crash reports, loaded mods, world state, and screenshots. Phase 5
> adds screenshot/reference validation, a replaceable image-capable provider interface,
> runtime screenshot provenance, scene understanding, reference comparison, structured
> observation/guess/problem reports, and `mcai vision inspect/analyze/compare/report`.
> Phase 6 adds an explicit host backend, `/proc` PID identity checks, fixed Gradle
> client/server launch, X11/`xdotool` F2 screenshot capture, validated screenshot
> retention, and `mcai runtime capture/analyze` handoff to Phase 5. Phase 7 adds
> `mcai improve plan/review/apply/run/status/history/rollback`: project understanding,
> cited planning, LLM proposal generation, path-scoped review with diffs and base hashes,
> approval-gated transactional edits with backups and rollback, a bounded
> build/correction loop, optional evaluation of existing Phase 6 screenshots through
> Phase 5, and local JSON/Markdown experiment memory. Phase 8 adds
> `mcai mobile serve`: an authenticated, loopback-first, standard-library HTTP API and
> responsive mobile dashboard with token login, server-side sessions, CSRF protection,
> `Host`/`Origin` validation, request-size and rate limits, task submission/polling,
> proposal diff review and explicit approval/rejection, build/runtime/vision views,
> a validated screenshot gallery, experiment history, and static assets served from
> package data.
>
> The parser is navigation-grade, not tree-sitter or a compiler front end. The build
> layer is a host-runner foundation, not a container sandbox; JDK/Gradle are absent here,
> so no real mod has been compiled. The container runtime remains the default, but the
> Docker daemon is unavailable, no runtime image is bundled, and no real Minecraft
> client/server or world has been launched; runtime tests use controlled fake engines.
> The host backend is tested with controlled fake wrappers and fake `xdotool`; no real
> modded client, world, or screenshot has been produced here. The default LLM provider
> is `none`, so basic answers need no model or paid key. Vision is tested only with
> mocked providers; no live image model has processed a real screenshot. The Phase 7
> loop is tested with fake LLM/build components and source fixtures; no real terrain task
> has completed end-to-end. Tree-sitter/API-catalog, a proven coder agent, containerized
> builds, a live validated fix loop, live client automation, deterministic terrain
> metrics, a full memory service, and end-to-end autonomy remain **Planned** unless the
> status table says otherwise. Update this table whenever a capability moves from
> planned to scaffolded to implemented.

## 1. Objective

Build an autonomous system that can take a natural-language request, produce a working
Forge or NeoForge mod focused on terrain generation, biomes, and vegetation, verify it
in a real Minecraft world with screenshots, and improve it through repeated
experiments while remembering what worked and what failed.

The system is operated primarily from a mobile phone.

## 2. Guiding constraints

- This repository builds the AI, not a Minecraft mod.
- No autonomous capability may be claimed before it is implemented and verified.
- Builds and Minecraft runs happen only in isolated containers.
- Expensive or destructive actions require mobile approval.
- Documentation and the status table must stay in sync with the code.

## 3. Status table

| Area | Capability | Status | Evidence |
|---|---|---|---|
| Foundation | Project docs and conventions | Implemented | `AGENTS.md`, `README.md`, `docs/` |
| Foundation | Repository scaffolding (`src/`, tests, CI) | Implemented | `pyproject.toml`, `src/mcai/`, `tests/`, `.github/workflows/ci.yml` |
| Foundation | Configuration management | Implemented | `src/mcai/config/`, `tests/test_config.py` |
| Foundation | Structured logging | Implemented | `src/mcai/logging/`, `tests/test_logging.py` |
| Foundation | Safe command execution | Implemented | `src/mcai/execution/`, `tests/test_execution.py` |
| Foundation | CLI and installation docs | Implemented | `src/mcai/cli.py`, `docs/installation.md` |
| Foundation | Test suite (pytest) | Implemented | `461 passed` locally; `tests/` |
| Foundation | GitHub Actions CI | Implemented | `.github/workflows/ci.yml` |
| Research | Web docs, GitHub source, YouTube transcript, local-file connectors | Implemented | `src/mcai/knowledge/connectors/`, `tests/test_knowledge_connectors.py` |
| Research | Version-aware SQLite FTS5 store with cited search | Implemented | `src/mcai/knowledge/store.py`, `tests/test_knowledge_store.py` |
| Research | Provenance, retrieval dates, verification levels | Implemented | `knowledge/seed_manifest.json`, `knowledge/README.md` |
| Research | Real seed corpus | Implemented | 52 sources → 52 documents → 677 chunks, retrieved 2026-12-11 |
| Research | Replaceable embedding providers and hybrid retrieval | Implemented | `src/mcai/knowledge/embeddings.py`, `src/mcai/knowledge/store.py`; offline `local-hash` tested, OpenAI-compatible interface tested with a fake transport |
| Research | Cited research command (`mcai research`) | Implemented | `src/mcai/knowledge/answer.py`, `src/mcai/knowledge/cli.py`, `tests/test_knowledge_answer.py`, `tests/test_knowledge_cli.py` |
| Research | Version/loader conflict handling and insufficient-knowledge responses | Implemented | `src/mcai/knowledge/answer.py`, `tests/test_knowledge_answer.py` |
| Research | Query-aware authority, intent, answerability, and boilerplate/code ranking | Implemented | `src/mcai/knowledge/query.py`, `ranking.py`, `text.py`, `tests/test_knowledge_quality.py` |
| Research | Replaceable LLM provider interface and OpenAI-compatible provider | Implemented | `src/mcai/llm/base.py`, `openai.py`, `factory.py`, `tests/test_llm.py` |
| Research | Grounded LLM answers with citation/URL validation and extractive fallback | Implemented | `src/mcai/llm/grounded.py`, `src/mcai/knowledge/research.py`, `tests/test_llm.py`, `tests/test_knowledge_cli.py` |
| Research | Neural semantic provider quality validation | Planned | Interface exists; no live neural provider exercised |
| Research | Live LLM quality validation against a hosted model | Planned | Fake transport covers protocol and grounding rules; no live provider exercised |
| Code | Text-level Java source retrieval from official loaders | Implemented | 20 GitHub source files in the seed corpus |
| Code | Gradle/Java project detection, versions, dependencies, mod metadata | Implemented | `src/mcai/project/detection.py`, `tests/test_project_detection.py` |
| Code | Structural Java parsing and symbol/relationship indexing | Implemented | `src/mcai/project/java.py`, `index.py`, `tests/test_project_java.py`, `tests/test_project_index.py` |
| Code | Code search/explain with optional cited research | Implemented | `src/mcai/project/explain.py`, `cli.py`, `tests/test_project_cli.py` |
| Code | Path-confined diffs, approved writes, backups, rollback | Implemented | `src/mcai/project/editing.py`, `tests/test_project_editing.py` |
| Code | Tree-sitter parsing and versioned Forge/NeoForge API catalog | Planned | — |
| Code | Autonomous coder agent and post-edit syntax validation | Planned | — |
| Build | Java/JDK and Gradle wrapper detection, Java compatibility, missing dependencies | Implemented | `src/mcai/build/environment.py`, `tests/test_build_environment.py` |
| Build | Explicit Gradle task allowlist and safe-runner execution | Implemented | `src/mcai/build/tasks.py`, `service.py`, `tests/test_build_service.py` |
| Build | Retained redacted logs/reports and latest-report loading | Implemented | `src/mcai/build/service.py`, `models.py`, `tests/test_build_service.py` |
| Build | Structured Java/Gradle diagnostics with source locations | Implemented | `src/mcai/build/diagnostics.py`, `tests/test_build_diagnostics.py` |
| Build | Cited research for build diagnostics | Implemented | `src/mcai/build/research.py`, `tests/test_build_cli.py` |
| Build | `mcai build inspect/setup/run/clean/report` | Implemented | `src/mcai/build/cli.py`, `tests/test_build_cli.py` |
| Build | Containerized build image and egress-controlled execution | Planned | — |
| Build | Real Forge/NeoForge template compilation in CI | Planned | No JDK/Gradle installed here; fixtures are samples |
| Build | Automated build → fix → rebuild loop | Planned | — |
| Runtime | Java installations, launch configs, container engine/image, and dependency inspection | Implemented | `src/mcai/runtime/environment.py`, `tests/test_runtime_environment.py` |
| Runtime | Separate project snapshot, world metadata, run records | Implemented | `src/mcai/runtime/service.py`, `tests/test_runtime_service.py` |
| Runtime | Container-only launch command with network/read-only/resource/time limits | Implemented | `src/mcai/runtime/isolation.py`, `tests/test_runtime_isolation.py` |
| Runtime | Approval-gated launch, status, graceful stop, and runtime reports | Implemented | `src/mcai/runtime/service.py`, `cli.py`, `tests/test_runtime_service.py`, `tests/test_runtime_cli.py` |
| Runtime | Evidence parsing: logs, crashes, mods, world state, screenshots | Implemented | `src/mcai/runtime/evidence.py`, `tests/test_runtime_evidence.py` |
| Runtime | Approval-gated host backend, PID identity checks, process-group stop | Implemented | `src/mcai/runtime/host.py`, `tests/test_runtime_host.py` |
| Runtime | X11/F2 screenshot capture, validation, retention, and vision handoff | Implemented | `src/mcai/runtime/screenshots.py`, `service.py`, `tests/test_runtime_host.py` |
| Runtime | Actual Docker/Podman launch, runtime image, and Minecraft world execution | Planned / unverified | Docker daemon unavailable; no runtime image bundled; fake-engine tests only |
| Runtime | Dedicated server worldgen harness with real fixed-seed verification | Planned | — |
| Runtime | Headless client + scripted viewpoints and movement | Planned | Host client captures the current viewpoint only |
| Runtime | Real modded Minecraft client launch and screenshot in this environment | Planned / unverified | Java, Gradle, X11/Xvfb, and xdotool absent; no runnable mod |
| Vision | PNG/JPEG image validation, limits, hashes, and safe metadata | Implemented | `src/mcai/vision/images.py`, `tests/test_vision_images.py` |
| Vision | Replaceable image-capable provider and environment-only credentials | Implemented | `src/mcai/vision/provider.py`, `openai.py`, `factory.py`, `tests/test_vision_provider.py` |
| Vision | Scene observations, guesses, problems, confidence, and suggestions | Implemented | `src/mcai/vision/scene.py`, `service.py`, `tests/test_vision_scene.py` |
| Vision | Reference comparison with qualitative similarity labeling | Implemented | `src/mcai/vision/service.py`, `report.py`, `tests/test_vision_service.py` |
| Vision | Runtime screenshot discovery and provenance | Implemented | `src/mcai/vision/runtime.py`, `tests/test_vision_runtime.py` |
| Vision | Structured JSON/Markdown reports and `mcai vision ...` | Implemented | `src/mcai/vision/report.py`, `cli.py`, `tests/test_vision_cli.py` |
| Vision | Live vision-model validation on real Minecraft screenshots | Planned / unverified | Mocked providers and synthetic images only |
| Vision | Deterministic pixel/terrain metrics | Planned | Screenshot capture is implemented in the runtime layer |
| Vision | Terrain problem diagnosis | Planned | Provider can propose problems; no deterministic classifier or validated defect test |
| Improve | Project understanding and cited improvement plan | Implemented | `src/mcai/improve/planner.py`, `tests/test_improve_planner.py` |
| Improve | LLM proposal generation with path/size validation | Implemented (fake LLM tested) | `src/mcai/improve/proposal.py`, `tests/test_improve_proposal.py` |
| Improve | Review with unified diffs and base hashes | Implemented | `src/mcai/improve/proposal.py`, `tests/test_improve_proposal.py` |
| Improve | Approval-gated transactional apply with backups and rollback | Implemented | `src/mcai/improve/proposal.py`, `loop.py`, `tests/test_improve_proposal.py` |
| Improve | Bounded plan → edit → build → diagnose → correct loop | Implemented (fake build/LLM tested) | `src/mcai/improve/loop.py`, `tests/test_improve_loop.py` |
| Improve | Runtime screenshot evaluation handoff | Implemented (fake vision tested) | `src/mcai/improve/evaluation.py`, `tests/test_improve_loop.py` |
| Improve | Experiment memory and history/status/rollback CLI | Implemented | `src/mcai/improve/repository.py`, `cli.py`, `tests/test_improve_cli.py` |
| Improve | Real end-to-end terrain experiment on a Forge/NeoForge mod | Planned / unverified | No JDK/Gradle/runtime image; fake components only |
| Autonomy | Experiment loop with budgets | In progress (bounded CLI foundation) | `mcai improve run`; no live end-to-end run |
| Memory | Episodic experiment records | Implemented (local JSON/Markdown) | `src/mcai/improve/repository.py`, `tests/test_improve_loop.py` |
| Memory | Semantic / procedural memory with outcome-weighted retrieval | Planned | — |
| Interface | Authenticated REST API + bounded task queue | Implemented (in-memory single worker) | `src/mcai/mobile/`, `tests/test_mobile.py` |
| Interface | Responsive mobile dashboard and proposal approvals | Implemented (fixture/local HTTP tested) | `src/mcai/mobile/static/`, `routes.py`, `tests/test_mobile.py` |
| Interface | Push notifications / chat bot | Planned | — |
| Interface | Durable job queue and restart recovery | Planned | Current task records are in-memory |
| Hardening | Loopback default, token auth, CSRF, origin/host checks, body/rate limits, redaction | Implemented foundation; physical-device, LAN, and TLS validation pending | `src/mcai/mobile/auth.py`, `security.py`, `tests/test_mobile.py` |
| Hardening | TLS termination, physical-device/LAN validation, observability | Planned / unverified | Server does not terminate TLS; tests use local HTTP and synthetic images |

## 4. Phases

Each phase lists deliverables, acceptance criteria, and the evidence required to mark it
complete. Phases are sequential in dependency, but some can overlap once foundations
exist.

### Phase 0 — Foundation (complete)

**Goal:** establish scope, conventions, documentation, and a tested control-plane
foundation.

Deliverables:
- `AGENTS.md` with permanent project rules.
- `README.md` with goals and architecture summary.
- `docs/architecture.md` describing planned systems.
- `docs/development-plan.md` (this file).
- `docs/installation.md` with install, configuration, and usage instructions.
- `.gitignore` for generated artifacts and local configuration.
- Python package `src/mcai/` with modular configuration, logging, and execution layers.
- CLI (`mcai version`, `mcai config show|check`, `mcai run`).
- Example configuration at `config/mcai.example.toml`.
- pytest suite covering configuration, logging, execution safety, and the CLI.
- GitHub Actions CI running tests on Python 3.12 and 3.13.

Acceptance criteria:
- Docs are internally consistent and link to each other.
- No capability is described as implemented when it is not.
- Repository still contains no Minecraft mod.
- `python -m pytest -q` passes (65 tests locally).
- CI installs the package and runs the suite on Python 3.12 and 3.13.
- Commands are denied by default; allowlist, timeout, output, cwd, and environment
  controls are covered by tests.
- No secrets are stored in configuration or emitted in logs.

Status: **Complete** (387 local tests pass; GitHub Actions CI is green on Python 3.12
and 3.13).

### Phase 1/1b — Knowledge ingestion, hybrid retrieval, and cited research (complete)

**Goal:** give the system grounded, cited knowledge about Minecraft modding and answer
development questions without inventing APIs or citations.

Implemented:
- Source connectors: Minecraft Wiki, Forge/NeoForge docs, Oracle Java docs, Gradle docs,
  official loader GitHub source, YouTube transcript files, and local files.
- Ingestion pipeline: fetch → clean → chunk → store with provenance.
- Version- and loader-aware FTS5 retrieval with citations.
- SQLite schema v2 with a `chunk_embeddings` table and replaceable embedding providers.
- Offline `local-hash` vectors (default, no key) and an optional OpenAI-compatible
  `/embeddings` provider for real neural embeddings.
- Hybrid FTS + vector ranking with configurable weight and FTS fallback.
- `mcai research` extractive answers with source numbers, URLs, versions, loaders,
  verification levels, conflict warnings, and insufficient-knowledge responses.
- Domain allowlists, bounded downloads, rate limiting, caching, and provenance.
- Curated real-source catalog and seed manifest.
- `mcai knowledge` CLI plus `mcai research`.

Remaining:
- Validate a live neural embedding provider; the default `local-hash` provider is
  lexical feature hashing, not a neural semantic model.
- Automatic source discovery beyond the curated catalog.
- A vector index; current vector ranking is brute-force over filtered embeddings.
- LLM-written answer synthesis is covered separately by Phase 1d.

Acceptance criteria:
- A question about a specific API returns cited, version-correct passages.
  **Verified:** real 1.21.1 NeoForge and 1.20.1 Forge queries return version-correct
  official docs/source with URLs and retrieval dates.
- Forge and NeoForge instructions are never silently mixed. **Implemented and tested:**
  loader filters apply to FTS and vector candidates; the composer drops conflicting
  sources and reports the exclusion.
- Answers cite important technical claims. **Implemented and tested:** every key-finding
  bullet carries a source number, and every cited source lists URL, version, loader,
  verification level, and retrieval date.
- The system says when knowledge is insufficient. **Implemented and tested:** empty,
  filtered, or partial results produce an explicit insufficient-knowledge answer or a
  partial-coverage warning.
- Retrieved content is never executed as instructions. **Implemented:** content is
  stored as data; connectors and the answer composer never evaluate or execute it.
- Ingestion is reproducible and re-runnable. **Implemented:** the catalog and idempotent
  bootstrap re-run cleanly; unchanged content updates retrieval dates without
  duplicating chunks; local embeddings are idempotent and refreshable.
- Basic functionality needs no paid API. **Implemented:** FTS and offline embeddings
  work with no key; remote embeddings are optional.

Evidence:
- 387 tests pass locally (`python -m pytest -q`).
- Real corpus: 52 stored sources → 52 documents → 677 chunks; 677 `local-hash` vectors
  in the local schema-v2 database.
- Real research checks: 1.21.1 NeoForge and 1.20.1 Forge queries returned loader-correct
  cited sources; `--verified-only` and `--strict` behaved as specified.

Status: **Phase 1b complete. Neural provider validation, automatic discovery, and a
vector index remain planned; grounded LLM synthesis was added in Phase 1d.**

Risks: source ToS, noisy transcripts, version drift, lexical-vs-semantic mismatch.
Mitigation: allowlists, version filters, provenance, verification labels, and an
explicit local-hash limitation note.

### Phase 1c — Research-quality hardening (complete)

**Goal:** make research answers useful for real Forge/NeoForge terrain work before
adding an LLM. The motivating failure was a Forge 1.20.1 custom-biome query returning
tag documentation and unrelated registry/code fragments instead of biome schema and
registration guidance.

Implemented:
- Cleaner extraction for official docs: skip navigation/sidebar/TOC/breadcrumb
  boilerplate while preserving article bodies nested in sidebar wrapper elements.
- Loader-aware retrieval: vanilla baseline sources are included with loader-specific
  sources; strict mode still restricts to the requested loader.
- Query analysis: required concepts, answer signals, intent signals, and title-intent
  matching for biomes, trees, features, registration, and biome modifiers.
- Ranking features: term/concept/phrase overlap, answerability, title overlap, intent,
  source authority, and boilerplate/code penalties.
- Answer selection: sentence-level overlap/concept/phrase/signal/quality/intent scoring,
  weak-sentence rejection, table/list/hex-color filtering, and relevant code-snippet
  admission only when concept and answer signals are high.
- More wiki coverage for biome, world generation, tree, biome definition, configured
  feature, and placed feature.

Verified:
- Forge 1.20.1 custom-biome research now ranks the Minecraft Wiki biome definition
  first and surfaces the `data/<namespace>/worldgen/biome` path and biome JSON fields;
  tag documentation no longer dominates the key findings.
- NeoForge 1.21.1 custom-biome research surfaces biome modifiers and the wiki biome
  schema; the answer states that NeoForge's official docs cover modifiers rather than
  vanilla biome creation.
- Tree/feature queries surface placed/configured feature docs and relevant registration
  code rather than unrelated navigation lists.

Remaining:
- Official Forge/NeoForge docs do not contain a dedicated "create a custom biome"
  tutorial; answers must combine registry/datagen docs with the wiki JSON schema and
  clearly label that gap.
- The deterministic answer composer remains extractive; grounded LLM synthesis was
  added in Phase 1d. A real neural embedding provider remains planned.

Acceptance criteria:
- The custom-biome query returns biome-specific, cited material. **Verified locally**
  against the rebuilt corpus.
- Boilerplate and table noise do not appear in key findings. **Implemented and tested**
  with cleaning, prose-quality, and answer-quality tests.
- Relevant official code snippets remain available for technical questions.
  **Implemented and tested.**
- No new autonomous capability is claimed. **Verified:** the repository still contains
  no Minecraft mod and no build/runtime/vision loop.

Status: **Phase 1c complete. Live neural embeddings, automatic source discovery, and
all autonomous Minecraft capabilities remain planned; grounded LLM synthesis was added
in Phase 1d.**

### Phase 1d — Grounded answer generation (complete)

**Goal:** turn the cited research pipeline into a research assistant that can combine
retrieved passages into an original technical explanation without inventing APIs or
citations.

Implemented:
- Replaceable `LLMProvider` interface and `ChatMessage` type in `mcai.llm`.
- OpenAI-compatible `/chat/completions` provider with bounded response size, timeouts,
  in-memory credentials, and no key in `repr` or logs.
- Factory that reads the key only from the environment variable named by
  `llm.api_key_env`; provider `none` is the default and needs no key.
- `mcai ask` command with `--minecraft-version`, `--loader`, `--strict`,
  `--verified-only`, `--fts-only`, `--extractive`, `--json`, and `--db`.
- Retrieval-first grounded generation: numbered passages are supplied to the model with
  URL, Minecraft version, loader, verification level, source type, and retrieval date.
- Grounding validation: every `[n]` citation must reference a supplied source, every URL
  in the generated body must match a supplied source, and uncited answers are rejected.
- Extractive fallback for no provider, missing credentials, provider failure, empty
  retrieval, insufficient evidence, invalid citations, and unknown URLs.
- Prompt rules for source-only claims, version/loader separation, conflict disclosure,
  step-by-step procedures, and illustrative Java examples only when supported.
- Generated code is labeled as uncompiled/unexecuted; retrieved code is never executed.
- Configuration, environment overrides, example config, and documentation for `[llm]`.

Verified:
- Fake-transport tests cover successful generation, citation metadata, unknown
  citations, unknown URLs, uncited output, provider HTTP failure, missing credentials,
  unsupported questions, disabled generation, version warnings, and code warnings.
- CLI tests cover the no-provider fallback, forced extractive mode, missing-key
  fallback, configured-provider success, and required version/loader flags.
- All existing tests continue to pass; no real API key or live model is required.

Remaining:
- Validate output quality and grounding against a live hosted or local model.
- Add a formal Java symbol/API validator; current grounding validates citations and URLs
  and relies on prompt rules for API names.
- Add source-conflict detection beyond warnings and model instructions.
- Java examples are illustrative; no compiler or runtime loop exists yet.

Acceptance criteria:
- Answers are generated only after retrieval. **Implemented and tested.**
- Important claims carry source numbers and source metadata. **Implemented and tested.**
- Unsupported questions do not produce fabricated answers. **Implemented and tested.**
- Forge/NeoForge and version boundaries remain visible. **Implemented and tested.**
- Missing credentials and provider failures degrade to the extractive answer.
  **Implemented and tested.**
- Basic search works without an LLM or paid API. **Implemented:** default provider is
  `none`; FTS and offline embeddings remain key-free.

Status: **Phase 1d complete. Live model quality validation, formal API-symbol
validation, the remaining Phase 2 work (tree-sitter/API catalog/coder agent), builds,
runtime, live vision-model validation, memory, and autonomy remain planned.**

### Phase 2 — Code understanding and safe editing

**Goal:** read and modify Java mod code with structural awareness.

Status: **In progress — foundation implemented.** The repository now detects
Gradle/Java projects, reads Forge/NeoForge versions and dependencies, parses Java
structure, indexes symbols/relationships, explains/search targets, and applies
path-confined edits with unified diffs, explicit approval, backups, and rollback. The
parser is dependency-free and navigation-grade, not tree-sitter or a compiler front end.
No autonomous coder agent, API catalog, or compile validation exists yet.

Implemented foundation:
- Gradle Groovy/Kotlin project detection, source roots, dependencies, and mod metadata.
- Minecraft, Forge, and NeoForge version detection with warnings for missing values.
- Structural Java parsing for packages, imports, types, fields, methods, annotations,
  line numbers, comments/literals masking, and simple inheritance/import relationships.
- Symbol index with Minecraft categories (mod init, registration, blocks/items, biomes,
  worldgen, features, trees, biome modifiers, events) and category-aware search.
- `mcai project inspect/index` and `mcai code explain/search/diff/apply/rollback`.
- `mcai code explain --research` with cited, version/loader-aware knowledge and
  symbol-confirmation checks.
- Safe editing: project-root confinement, symlink escape rejection, unified diffs,
  atomic writes, `.mcai/backups` manifests, and rollback.
- Fixtures for Forge 1.20.1 and NeoForge 1.21.1, including mod metadata and worldgen
  classes. The fixtures are metadata/source samples, not runnable mods.
- Tests cover parsing, versions, dependencies, indexing, search, diffs, approval,
  backups, rollback, path confinement, CLI JSON, and cited research.

Remaining:
- Tree-sitter Java parsing and richer type/generic resolution.
- Versioned Forge/NeoForge API catalog and reference-mod cloning/indexing.
- Structured patch application with syntax validation.
- A coder agent that can make scoped changes to a sample project.
- License metadata for referenced sources.

Acceptance criteria:
- Locate a registry/event/feature in a sample mod and explain it. **Implemented for
  structural symbols and categories; API-semantic validation remains.**
- Applied edits parse cleanly and are reviewable as diffs. **Partially implemented:**
  diffs, approval, backups, and rollback are implemented; post-edit syntax validation
  and a compiler are not.
- License metadata is recorded for referenced sources. **Not implemented.**

Risks: API version mismatch, large repos. Mitigation: pinned catalogs, scoped context.

### Phase 3 — Build and compile loop (foundation complete)

**Goal:** compile generated mods reliably and turn errors into fixes.

Implemented foundation:
- Java/JDK and Gradle wrapper detection without running Gradle for inspection.
- Forge 1.20.1 (Java 17) and NeoForge 1.21.1 (Java 21) compatibility checks.
- Groovy/Kotlin build-file detection through the project layer.
- Missing loader/Minecraft dependency reporting plus local Gradle-cache warnings.
- Explicit Gradle task allowlist; `runClient`/`runServer` are excluded because
  Minecraft launching belongs to Phase 4.
- Safe-runner execution with project confinement, timeout, output limits, and
  environment filtering; the project wrapper is preferred.
- `mcai build inspect/setup/run/clean/report`; `clean` requires `--approve` and
  `setup` writes only `.mcai/build/environment.json`.
- Redacted stdout/stderr logs, `report.json`, and `report.md` under
  `.mcai/build/runs/`.
- Structured Java compiler, missing-dependency, Java-compatibility, and Gradle
  configuration diagnostics with project-relative file/line locations and suggestions.
- Optional `mcai build report --research` citations from the existing knowledge base.
- Success is reported only when Gradle exits `0` and prints `BUILD SUCCESSFUL`.

Verified:
- 387 tests pass locally, including Java compatibility, task restrictions, timeouts,
  output limits, failed/successful builds, path confinement, secret redaction, reports,
  and CLI behavior.
- Tests use controlled fake Gradle wrappers; they do not claim a real mod compiled.
- The Forge/NeoForge fixtures remain metadata/source samples, not runnable mods.

Remaining:
- Container image with pinned JDK/Gradle and egress control.
- Real ForgeGradle/ModDevGradle template compilation from a clean cache.
- Automated build → fix → rebuild loop with attempt/time budgets.
- Containerized diagnostics and artifact retention.

Acceptance criteria:
- A minimal template mod compiles from a clean cache. **Not yet verified here.**
- Common compile errors produce actionable structured diagnostics. **Implemented and
  tested against controlled compiler output; real compiler validation remains.**
- Builds are reproducible with pinned versions. **Planned:** wrapper detection exists;
  the pinned container/cache is not implemented.

Status: **Phase 3 foundation complete. Real compilation, container isolation, and the
automated fix loop remain planned.** The build runner is a guardrail, not a sandbox.

Risks: dependency availability, toolchain mismatch, arbitrary Gradle build logic.
Mitigation: pinned container/cache, task allowlist, explicit approval for destructive
tasks, redaction, conservative success confirmation.

### Phase 4 — Runtime and screenshots (foundation complete)

**Goal:** run the mod in a real world and capture evidence.

Implemented foundation:
- Host Java installation detection and Forge 1.20.1 / NeoForge 1.21.1 launch-config
  detection (`runClient`, `runServer`, display requirement, world support).
- Container engine and configured client/server image inspection.
- Missing runtime dependency reporting: Java/JDK, project wrapper, container engine,
  runtime image, and supported target.
- `mcai runtime prepare` copies the project into a runtime root outside the source
  project, creates server properties and optional EULA metadata in the snapshot, and
  stores `run.json`.
- `mcai runtime launch` requires `--approve` and constructs a detached Docker/Podman
  command with `--network none`, `--read-only`, memory/CPU/PID limits, a wall-clock
  `timeout`, `--cap-drop ALL`, `no-new-privileges`, and only the runtime directory
  mounted writable. The source project is never mounted or executed on the host.
- `mcai runtime status/stop` inspect and gracefully stop the container through the
  allowlisted engine.
- `mcai runtime report` collects logs, crash reports, loaded-mod log evidence,
  conservative world state, and screenshot files. It does not claim Minecraft started
  without log markers or a world generated without `level.dat` plus world log markers.
- Tests cover startup failures, launch timeout, shutdown, resource/isolation arguments,
  runtime-root separation, evidence collection, crash reports, version compatibility,
  and CLI JSON.

Remaining:
- A pinned runtime image with JDK, Gradle cache, Xvfb, Mesa, and a controlled entrypoint.
- Real Docker/Podman execution and daemon health verification in CI or a runner.
- Scripted client world loading, viewpoints, teleport/fly, time/weather control.
- Dedicated server fixed-seed worldgen assertions and `GameTest` integration.
- Deterministic pixel/terrain analysis (Phase 5 vision reports can analyze collected
  screenshots when a provider is configured; Phase 6 adds F2 capture).
- Egress provisioning before `--network none` execution.

Acceptance criteria:
- A test world launches headlessly and produces screenshots. **Not verified here:** no
  Docker daemon or runtime image; tests use controlled fake engines.
- Worldgen output is reproducible for a fixed seed. **Not verified:** no real world.
- Crash reports and logs are captured as artifacts. **Implemented and tested with
  synthetic runtime directories; real artifact capture awaits a real launch.**

Status: **Phase 4 foundation complete. Actual container execution, Minecraft launch,
world generation, and screenshots remain unverified.** Phase 6 adds a separate host
launch/capture path, also unverified against a real client.

Risks: software rendering quality and speed, client automation complexity, image supply
chain, daemon availability, and false evidence claims. Mitigation: container-first
commands, fixed resource/network limits, conservative evidence rules, and fake-tool
tests until a real image is available.

### Phase 5 — Vision analysis and terrain diagnosis (foundation complete)

**Goal:** judge terrain quality from evidence, not opinion.

Implemented foundation:
- `mcai vision inspect` validates PNG/JPEG screenshots and reference images, enforces
  byte/pixel/dimension limits, computes SHA-256, and reports header-only metadata.
- A replaceable `VisionProvider` interface and an OpenAI-compatible image-capable
  provider. Credentials come only from the environment variable named in `[vision]`.
- `mcai vision analyze` sends validated images to a configured provider and parses a
  strict JSON response into observations, guesses, problems, confidence values, and
  suggestions.
- `mcai vision compare` compares reference and generated-world images across tree shape
  and placement, forest density, terrain structure, mountain silhouettes, water
  placement, and qualitative visual differences.
- Structured JSON/Markdown reports include image references, hashes, dimensions, source,
  runtime run id, provider/model, prompt version, warnings, and explicit limitations.
- Phase 4 runtime screenshots are discovered through `run.json` and `collect_evidence`;
  paths escaping the runtime directory are rejected.
- Inspect-only runs report `not_analyzed`; missing credentials, unsupported providers,
  provider failures, and malformed output produce no analysis report.

Remaining:
- Live image-model validation on real Minecraft screenshots and multiple seeds.
- Scripted viewpoints and movement (Phase 6 captures the current viewpoint only).
- Deterministic biome/heightmap/tree-density/seam metrics.
- Known-defect detection tests (floating terrain, missing trees, hard biome seams).
- A critic agent that combines visual evidence, metrics, and logs.

Acceptance criteria:
- Known injected defects are detected and classified. **Not verified:** only mocked
  provider responses and synthetic images are tested.
- Verdicts cite the evidence used. **Implemented for the report schema:** image hashes,
  dimensions, provenance, provider/model, and prompt version are recorded. **Not
  verified:** whether a live model's verdict is correct.
- No pixel-perfect or objective similarity claim is made without a measurement.
  **Implemented:** `estimated_similarity` is labeled as a model estimate and
  `measured=false`; exact-byte equality is recorded separately as a file check.

Risks: VLM inconsistency, false positives. Mitigation: combine vision with deterministic
world-data metrics; require multiple viewpoints; keep observations and guesses separate.

### Phase 6 — Real Minecraft execution and screenshot capture (foundation complete)

**Goal:** move from constructed runtime commands and synthetic images to a real modded
Minecraft client process and real screenshots, without weakening the default isolation
boundary.

Implemented foundation:
- `runtime.backend` selects `container` (default) or `host`. Host preparation and launch
  require `runtime.allow_host_execution = true` and explicit `--approve`.
- The host command is fixed by the tool: `./gradlew --offline --no-daemon runClient` or
  `runServer` inside the runtime snapshot. A client launch requires `runtime.display`.
- The host process starts in a new session; the recorded PID and `/proc` start time are
  checked before status or stop, so the check survives the wrapper's `exec` into a JVM
  and rejects PID reuse. Stop sends process-group `SIGTERM`, then `SIGKILL` after the
  grace period, and reaps completed children.
- `mcai runtime capture` requires a running host client, a non-empty X11 display,
  `runtime.capture_screenshots = true`, and `xdotool`. It sends F2, waits for a new
  PNG/JPEG, validates it with the Phase 5 header-only loader, records
  SHA-256/dimensions/size, and retains a copy under the runtime root.
- `mcai runtime analyze` passes validated runtime screenshots to the Phase 5 vision
  service. `mcai runtime launch --capture` captures after a configurable delay.
- Optional mod JARs can be copied into the snapshot's `run/mods/` before launch.
- `mcai runtime inspect/prepare/launch/status/stop/report` are backend-aware and report
  host PID/capture/vision fields without claiming a Minecraft launch or world that the
  evidence does not prove.

Acceptance criteria:
- A real trusted Forge/NeoForge project with a working Gradle wrapper, JDK, X11 display,
  and `xdotool` can launch a client, capture a screenshot, and pass it to vision.
  **Not verified:** this environment has no Java/JDK, Gradle, X11/Xvfb, or `xdotool`, and
  no runnable mod project.
- The tool refuses host execution without both the config flag and `--approve`.
  **Implemented and tested.**
- PID identity and process-group stop are safe against PID reuse. **Implemented with
  controlled fake wrappers; not exercised against a real Minecraft process.**
- Screenshots are real image files with recorded provenance, not synthetic claims.
  **Implemented and tested with fake `xdotool` writing real PNG bytes.**

Risks: host execution is not a sandbox; X11/Minecraft automation is timing-sensitive;
a client may not reach a world without manual interaction. Mitigation: default to
containers, require explicit host approval, keep capture opt-in, verify process identity,
and preserve the conservative evidence rules.

### Phase 7 — Bounded experiment loop and experiment memory (foundation complete)

**Goal:** close the loop and learn across runs, without weakening the existing approval
and isolation boundaries.

Implemented foundation:
- `mcai improve plan` builds a project understanding (loader, Minecraft version, source
  roots, dependencies, mod IDs, biome/worldgen/tree/registration features, resource
  candidates, bounded code excerpts), consults the cited knowledge base, retrieves
  similar experiments, and writes JSON/Markdown plans under `.mcai/improve/plans/`.
  Persisted plans omit source-excerpt content.
- `mcai improve review` validates an LLM proposal against the plan, confines paths to
  Java source roots and `src/main/resources`, rejects Gradle files unless explicitly
  allowed, enforces file-count/byte/context limits, computes base SHA-256 hashes and
  unified diffs, and saves the reviewed proposal without touching source.
- `mcai improve apply` requires `--approve`, revalidates scope and every base hash,
  writes through `ProjectEditor`, creates backups, and rolls the whole transaction back
  if any write fails.
- `mcai improve run` performs a bounded loop: plan → propose → approval gate → edit →
  Gradle build → diagnostics/research → correction → build → optional evaluation of an
  existing Phase 6 runtime screenshot run → experiment record. It stops on success, the
  iteration limit (`1..20`), the overall timeout, a missing LLM/build/vision dependency,
  or an approval requirement.
- `mcai improve status/history/rollback` reads saved runs and experiment records.
  Rollback requires `--approve` and restores every recorded backup.
- Experiment records link the goal, project/loader/version, plan and proposal IDs,
  changed files, backups, build result, runtime/vision references, problems, and
  successful/unsuccessful approaches. Secret-like values are redacted.
- `ImprovementSettings` adds `MCAI_IMPROVE_*` overrides for iteration, timeout, change
  size, context, research, history, build-file, and memory-root limits.

Planned beyond this foundation:
- A real orchestrator with task graphs, checkpoints, cancellation, and multi-plan search.
- A live validated code-generation path and real compiler-driven correction.
- Semantic/procedural memory with outcome-weighted retrieval.
- Real end-to-end terrain experiments on a runnable Forge/NeoForge project.

Acceptance criteria:
- `mcai improve` commands validate scope, require approval for writes/builds, and
  produce inspectable plans, proposals, runs, and experiments. **Implemented and tested
  with fixtures and fake LLM/build/vision components.**
- A failed multi-file apply leaves no partial source change. **Implemented and tested.**
- A stale reviewed proposal cannot overwrite a file changed after review. **Implemented
  and tested.**
- The loop stops at the configured iteration/timeout/dependency boundary rather than
  running forever. **Implemented and tested.**
- A small terrain task completes end-to-end on a real mod, within budget, and its prior
  failures are surfaced in later runs. **Not verified:** no JDK/Gradle, runtime image,
  runnable mod project, or live LLM is available here.

Risks: cost, loops, regressions, unvalidated LLM output. Mitigation: bounded iterations,
overall timeout, explicit approval, path/size/base-hash validation, transactional
rollback, and honest `blocked`/`failed` outcomes instead of fabricated success.

### Phase 8 — Mobile control surface and hardening (foundation implemented; hardening pending)

**Goal:** make the existing system usable and safe from an Android phone without
duplicating business logic or weakening approval boundaries.

Implemented foundation:
- `mcai mobile serve --project ...` starts a standard-library `ThreadingHTTPServer`.
  Loopback is the default; `--allow-lan` plus a specific `--host` is required for LAN,
  and a wildcard bind additionally requires exact `mobile.allowed_origins`.
- Token login reads only the configured environment variable. Login creates a
  server-side session with an HttpOnly/SameSite=Strict cookie; state-changing requests
  require `X-CSRF-Token`; logout invalidates the session.
- `Host` and `Origin` are validated exactly; request bodies are size-limited; JSON
  content type is required; per-client request and login rate limits apply.
- Typed routes expose dashboard, tasks, proposals, builds, runtime evidence, validated
  screenshots, and experiment history. There is no shell, arbitrary filesystem, or
  Python-execution endpoint.
- Task submission covers inspect, improve, and explicitly approved build tasks. A
  bounded single worker runs tasks off the HTTP request thread; the UI polls
  queued/running/completed/failed/blocked states and does not invent percentages.
- Proposal review shows unified diffs and requires explicit approve/reject. Approval
  calls the Phase 7 reviewed-proposal apply path and records a decision under
  `.mcai/mobile/`.
- The responsive static UI uses large touch targets, bottom navigation, safe-area
  padding, no CDN, and no external font or script dependency.
- Screenshot thumbnails and full images come only from validated runtime evidence; the
  Phase 5 header validator is reapplied. Build logs are read only under the build runs
  root and are redacted.

Planned beyond this foundation:
- A durable job queue with restart recovery, cancellation, and progress streaming.
- Push notifications and a chat-bot integration.
- TLS termination or a documented reverse-proxy deployment with `secure_cookie`.
- Physical Android/LAN validation, reverse-proxy hardening, audit-log persistence,
  metrics/tracing, and cost accounting.
- The underlying live build/runtime/vision capabilities still need real end-to-end
  validation; the mobile interface cannot make them live by itself.

Acceptance criteria:
- A task can be started, monitored, and reviewed through the mobile API/UI.
  **Implemented and tested with local HTTP requests and fixture projects.**
- High-impact actions cannot run without authentication, CSRF, and explicit approval.
  **Implemented and tested.**
- The server cannot be used as a shell or arbitrary file browser. **Implemented by
  route design; no such endpoint exists.**
- A full task is started, monitored, approved, and reviewed from a physical phone over a
  real LAN. **Not verified:** no physical-device/LAN test in this environment.
- Every action is durably logged and attributable. **Partial:** proposal decisions are
  persisted; task history is in-memory; no durable audit log yet.

Risks: mobile UX complexity, notification reliability, accidental LAN exposure, and
in-memory task loss. Mitigation: loopback default, mandatory auth/CSRF, explicit LAN
opt-in, exact origin checks, bounded queues, concise status, and documented restart
limitations.

## 5. Milestones

| Milestone | Definition of done |
|---|---|
| **M0 — Foundation** | Docs complete; control-plane utilities, tests, and CI in place; no mod present. |
| **M1 — Grounded research** | Cited, version-aware retrieval and grounded `mcai ask` answers work with an optional LLM and extractive fallback. |
| **M2 — Safe editing** | Structural understanding and validated edits work. |
| **M3 — Compiling mods** | Template mods compile reproducibly in a sandbox. **In progress:** safe build foundation; containerized compile not yet verified. |
| **M4 — Runtime evidence** | Headless world launches and screenshots are captured. |
| **M5 — Terrain diagnosis** | Injected defects are detected and explained. |
| **M6 — Autonomous loop** | End-to-end terrain task completes within budget and is remembered. **In progress:** bounded plan/edit/build/evaluate/memory foundation exists; no real end-to-end run. |
| **M7 — Mobile product** | Full control and approval from a phone, with hardening. **In progress:** authenticated API, responsive UI, task polling, diff review, approvals, and screenshot gallery exist; physical-device/LAN validation, durable jobs, push notifications, and TLS deployment remain. |

## 6. Dependencies and environment

- **Toolchain to provision:** JDK (17 and 21), Gradle, Xvfb, Mesa, Docker with quota and
  egress controls.
- **Services:** relational database with vector search, queue, object storage for
  artifacts, secret store.
- **Models:** code, research, and vision models (hosted or self-hosted; decision open).
- **Knowledge store:** SQLite FTS5 (Python standard library); optional
  `youtube-transcript-api` for automatic YouTube fetching.
- **External access:** artifact hosts and documentation sites via an allowlisted proxy.

Current environment gaps: no JDK or Gradle installed; no sandbox images; no
PostgreSQL/durable queue; no live model integration (only fake transports); no physical
Android device or real LAN test; no TLS terminator. The Phase 3 build commands and
Phase 7 loop are tested with controlled fake wrappers and have not compiled a real mod
here. A local SQLite knowledge database exists and is gitignored; the curated catalog and
provenance manifest are committed. The Phase 0, Phase 1, Phase 2, Phase 7, and Phase 8
mobile/planning/memory utilities do not depend on the missing services, except that the
mobile task queue is in-memory by design.

## 7. Testing strategy

- **Unit tests** for parsers, diagnostics, build environment checks, task restrictions,
  build reports, improvement planning/proposals/loop boundaries, memory retrieval,
  mobile auth/CSRF/rate limits, route validation, and quota logic.
- **Mobile integration tests** that start the real HTTP server on an ephemeral loopback
  port, log in, submit tasks, poll status, review proposals, fetch build/runtime data,
  and retrieve validated screenshots from fixture runtime evidence.
- **Integration tests** that build a template mod in a container.
- **Runtime tests** that generate a fixed-seed world and assert on world data.
- **Visual regression tests** comparing screenshots against baselines.
- **End-to-end tests** that run a small terrain task through the full loop.

Tests must exercise real code paths. Avoid mocks except where a real dependency cannot
run in CI, and justify them when used.

## 8. Definition of done (per capability)

A capability is **implemented** only when:

1. Code exists in the repository.
2. It runs in the sandbox or CI.
3. Tests cover its main paths and edge cases.
4. Documentation and the status table are updated.
5. The claim is backed by evidence (build output, test result, screenshot, or run record).

## 9. Risks and open questions

- **Target versions:** NeoForge on 1.21.x, Forge on 1.20.1, or both? Affects toolchains
  and API catalogs.
- **Rendering:** is a GPU available, or is software rendering enough for screenshots?
- **Models:** self-hosted versus hosted APIs for code, research, and vision.
- **Cost:** what per-task and per-day budgets are acceptable?
- **Autonomy:** which actions require approval versus running unattended?
- **Storage:** local volumes versus object storage for artifacts and knowledge bases.

Resolve these as phases progress and record decisions in [`../AGENTS.md`](../AGENTS.md) §9.
