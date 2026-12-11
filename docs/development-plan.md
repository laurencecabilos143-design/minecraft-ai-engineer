# Development Plan

> **Status: Phase 0 complete.** The control-plane foundation (configuration, structured
> logging, safe command execution, tests, and CI) is implemented. Every autonomous
> capability below remains **Planned** unless the status table says otherwise. Update
> this table whenever a capability moves from planned to scaffolded to implemented.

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
| Foundation | Test suite (pytest) | Implemented | `65 passed` locally; `tests/` |
| Foundation | GitHub Actions CI | Implemented | `.github/workflows/ci.yml` |
| Research | Docs / GitHub / video ingestion | Planned | — |
| Research | Cited knowledge base and retrieval | Planned | — |
| Code | Java/Forge/NeoForge code indexing | Planned | — |
| Code | Structural editing and patch application | Planned | — |
| Build | Gradle build with structured diagnostics | Planned | — |
| Build | Automated fix loop | Planned | — |
| Runtime | Dedicated server worldgen harness | Planned | — |
| Runtime | Headless client + screenshot capture | Planned | — |
| Vision | Screenshot analysis and reference diff | Planned | — |
| Vision | Terrain problem diagnosis | Planned | — |
| Autonomy | Experiment loop with budgets | Planned | — |
| Memory | Episodic / semantic / procedural memory | Planned | — |
| Interface | REST API + job queue | Planned | — |
| Interface | Mobile PWA and approvals | Planned | — |
| Interface | Push notifications / chat bot | Planned | — |
| Hardening | Security, quotas, observability | Planned | — |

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

Status: **Complete** (local tests pass; CI workflow added and will run on push).

### Phase 1 — Knowledge ingestion and research

**Goal:** give the system grounded, cited knowledge about Minecraft modding.

Deliverables:
- Source connectors: Minecraft Wiki, Forge/NeoForge docs, GitHub, video transcripts.
- Ingestion pipeline with cleaning, chunking, and embeddings.
- Version- and loader-aware retrieval with citations.
- Rate limiting, caching, and provenance tracking.
- A research agent that answers questions with sources.

Acceptance criteria:
- A question about a specific API returns cited, version-correct passages.
- Retrieved content is never executed as instructions.
- Ingestion is reproducible and re-runnable.

Risks: source ToS, noisy transcripts, version drift. Mitigation: allowlists, version
filters, provenance.

### Phase 2 — Code understanding and safe editing

**Goal:** read and modify Java mod code with structural awareness.

Deliverables:
- tree-sitter Java parsing and symbol indexing.
- Versioned Forge/NeoForge API catalog.
- Repository cloning and indexing for reference mods.
- Structured patch/diff application with syntax validation.
- A coder agent that can make scoped changes to a sample project.

Acceptance criteria:
- The system can locate a registry/event/feature in a sample mod and explain it.
- Applied edits parse cleanly and are reviewable as diffs.
- License metadata is recorded for referenced sources.

Risks: API version mismatch, large repos. Mitigation: pinned catalogs, scoped context.

### Phase 3 — Build and compile loop

**Goal:** compile generated mods reliably and turn errors into fixes.

Deliverables:
- Sandbox image with pinned JDK and Gradle.
- ModDevGradle/ForgeGradle project templates.
- Structured parsing of compiler and Gradle diagnostics.
- Bounded build → fix → rebuild loop.
- Shared dependency cache for speed and reproducibility.

Acceptance criteria:
- A minimal template mod compiles from a clean cache.
- Common compile errors produce actionable structured diagnostics.
- Builds are reproducible with pinned versions.

Risks: dependency availability, toolchain mismatch. Mitigation: pinned versions,
pre-warmed cache, egress allowlist.

### Phase 4 — Runtime and screenshots

**Goal:** run the mod in a real world and capture evidence.

Deliverables:
- Dedicated server harness for deterministic world generation.
- Headless client (Xvfb + Mesa) with scripted viewpoints.
- Fixed seeds, controlled time/weather, teleport/fly scripting.
- Artifact capture: logs, crash reports, world data, screenshots.
- `GameTest` integration for deterministic assertions.

Acceptance criteria:
- A test world launches headlessly and produces screenshots.
- Worldgen output is reproducible for a fixed seed.
- Crash reports and logs are captured as artifacts.

Risks: software rendering quality and speed, client automation complexity. Mitigation:
server-side worldgen fallback, GPU runner option, robust scripting.

### Phase 5 — Vision analysis and terrain diagnosis

**Goal:** judge terrain quality from evidence, not opinion.

Deliverables:
- Screenshot analysis with a vision-language model.
- Structured metrics: biome distribution, heightmap stats, tree density, seams.
- Reference diff between vanilla and modded renders for the same seed.
- A critic agent that classifies problems and proposes fixes.

Acceptance criteria:
- Known injected defects (floating terrain, missing trees, hard biome seams) are
  detected and classified.
- Verdicts cite the evidence used (screenshots, metrics, logs).

Risks: VLM inconsistency, false positives. Mitigation: combine vision with deterministic
world-data metrics; require multiple viewpoints.

### Phase 6 — Autonomous experiment loop and memory

**Goal:** close the loop and learn across runs.

Deliverables:
- Orchestrator with task graphs, budgets, checkpoints, and cancellation.
- Episodic, semantic, and procedural memory with hybrid retrieval.
- Iteration controller that stops on success, budget exhaustion, or cancellation.
- Experiment records linking request, diff, build, screenshots, metrics, and verdict.
- Retrieval weighted by outcome so failures are not repeated.

Acceptance criteria:
- The system completes a small terrain task end-to-end without manual intervention,
  within budget.
- Prior failed approaches are surfaced and avoided in later runs.
- Every run is reproducible from its record.

Risks: cost, loops, regressions. Mitigation: budgets, attempt caps, acceptance criteria,
regression checks.

### Phase 7 — Mobile control surface and hardening

**Goal:** make the system safe and usable from a phone.

Deliverables:
- REST API with async jobs and progress streaming.
- Responsive PWA: start/cancel, status, diffs, logs, screenshots.
- Approve/reject gates for expensive or destructive actions.
- Push notifications and optional chat-bot integration.
- Security hardening: egress allowlist, quotas, secrets handling, audit log.
- Observability: traces, metrics, cost accounting.

Acceptance criteria:
- A full task can be started, monitored, approved, and reviewed from a phone.
- High-impact actions cannot run without approval.
- Every action is logged and attributable.

Risks: mobile UX complexity, notification reliability. Mitigation: progressive
disclosure, concise summaries, durable job state.

## 5. Milestones

| Milestone | Definition of done |
|---|---|
| **M0 — Foundation** | Docs complete; control-plane utilities, tests, and CI in place; no mod present. |
| **M1 — Grounded research** | Cited, version-aware Q&A works. |
| **M2 — Safe editing** | Structural understanding and validated edits work. |
| **M3 — Compiling mods** | Template mods compile reproducibly in a sandbox. |
| **M4 — Runtime evidence** | Headless world launches and screenshots are captured. |
| **M5 — Terrain diagnosis** | Injected defects are detected and explained. |
| **M6 — Autonomous loop** | End-to-end terrain task completes within budget and is remembered. |
| **M7 — Mobile product** | Full control and approval from a phone, with hardening. |

## 6. Dependencies and environment

- **Toolchain to provision:** JDK (17 and 21), Gradle, Xvfb, Mesa, Docker with quota and
  egress controls.
- **Services:** relational database with vector search, queue, object storage for
  artifacts, secret store.
- **Models:** code, research, and vision models (hosted or self-hosted; decision open).
- **External access:** artifact hosts and documentation sites via an allowlisted proxy.

Current environment gaps: no JDK or Gradle installed; no sandbox images; no database or
queue; no model integrations. The Phase 0 control-plane utilities do not depend on
these.

## 7. Testing strategy

- **Unit tests** for parsers, diagnostics, memory retrieval, and quota logic.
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
