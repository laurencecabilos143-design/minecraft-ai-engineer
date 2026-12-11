# Minecraft AI Engineer

An autonomous AI system for **Minecraft Java mod development**, specializing in
terrain generation, custom biomes, custom trees and vegetation, and the Forge and
NeoForge mod loaders.

> **Status: Phase 8 mobile control interface foundation implemented; live end-to-end
> validation pending.**
> The system has a version-aware knowledge base with FTS5 plus hybrid vector retrieval,
> deterministic `mcai research`, grounded `mcai ask`, a Phase 2 project/code layer, a
> Phase 3 build layer, a Phase 4 container runtime layer, a Phase 5 screenshot-analysis
> foundation, a Phase 6 host-execution/screenshot-capture foundation, a Phase 7 bounded
> improvement-engine foundation, and a Phase 8 authenticated mobile-first control
> interface (`mcai mobile serve`). `mcai project inspect/index` detects
> Gradle/Java projects, Forge/NeoForge versions, dependencies, mod metadata, Java
> symbols, and source relationships. `mcai code explain/search/diff/apply/rollback`
> navigates source and applies path-confined, operator-approved edits with unified diffs
> and backups. `mcai build inspect/setup/run/clean/report` detects Java/Gradle/loader
> compatibility, runs only allowlisted Gradle tasks through the safe runner, retains
> logs and reports, and extracts compiler/Gradle diagnostics. `mcai runtime
> inspect/prepare/launch/status/stop/capture/analyze/report` detects Java and launch
> configurations, snapshots projects outside the source tree, constructs
> network-isolated and resource-limited container commands, supports an approval-gated
> host backend, launches a fixed Gradle command, captures Minecraft screenshots through
> X11/`xdotool`, and collects logs, crash reports, mod evidence, world state, and
> validated screenshots. `mcai vision inspect/analyze/compare/report` validates
> screenshots, locates runtime evidence, calls a replaceable image-capable provider when
> configured, separates observations from guesses, and writes structured JSON/Markdown
> reports. `mcai improve plan/review/apply/run/status/history/rollback` adds project
> understanding, cited planning, LLM proposal generation, diff review, approval-gated
> transactional edits with rollback, a bounded build/correction loop, screenshot
> evaluation through the Phase 5/6 systems, and persistent experiment records under
> `.mcai/improve/`. `mcai mobile serve` exposes an authenticated, mobile-first dashboard
> over the existing services: task submission and polling, proposal diff review and
> explicit approval/rejection, build/runtime monitoring, validated screenshot gallery,
> and experiment history. It uses the Python standard library HTTP server, binds to
> loopback by default, requires a token-backed session and CSRF protection, and offers
> no shell, arbitrary filesystem, or Python-execution endpoint.
>
> **No fully autonomous Minecraft capability has been validated end-to-end.** The
> Phase 7 engine is a bounded orchestration foundation: it requires explicit `--approve`
> for source writes and builds, stops when a dependency is unavailable, and has only
> been exercised with fake LLM/build/vision components and the source fixtures. No real
> Forge/NeoForge mod has been compiled or launched in this environment: JDK/Gradle,
> X11/Xvfb, and `xdotool` are absent, the Docker daemon is unavailable, and no runtime
> image or runnable mod project is configured. Live code-generation quality, live
> vision-model validation, and a real end-to-end terrain experiment remain unverified.
> See [`docs/development-plan.md`](docs/development-plan.md).

---

## What this is

Minecraft AI Engineer is the AI system itself — not a Minecraft mod. It will research
documentation and tutorials, read existing mod source, write and modify Java, compile
Forge/NeoForge mods, launch test worlds, capture screenshots, diagnose world-generation
problems, and iteratively improve its own output while remembering what worked and what
failed.

Mods produced by the system will be generated in disposable sandboxes and workspaces,
not committed to this repository.

## What works today

Implemented and tested:

- Python package `mcai` with a CLI (`mcai version`, `mcai config ...`, `mcai run ...`,
  `mcai knowledge ...`, `mcai research ...`, `mcai ask ...`, `mcai project ...`,
  `mcai code ...`, `mcai build ...`, `mcai runtime ...`, `mcai vision ...`,
  `mcai improve ...`).
- Configuration from defaults, TOML, and `MCAI_*` environment variables.
- Structured JSON/text logging with context binding and secret redaction.
- Deny-by-default command runner: allowlist, no shell, timeouts, bounded output,
  working-directory confinement, and environment filtering.
- Version-aware knowledge base: SQLite FTS5, cited results, retrieval dates, source
  URLs, verification levels, and version/loader filters.
- Hybrid retrieval: FTS5 plus replaceable embedding providers (offline `local-hash`
  by default; optional OpenAI-compatible neural embeddings). FTS-only mode still works
  without any API key.
- `mcai research` composes a cited, organized answer from retrieved passages, labels
  verified/community/unverified material, warns about version or loader conflicts, and
  states when the stored knowledge is insufficient. It is deterministic and extractive.
- `mcai ask` retrieves passages first, then optionally calls a replaceable
  OpenAI-compatible chat-completion provider. Generated answers must cite numbered
  sources, may not invent citation numbers or URLs, and fall back to the extractive
  answer on provider failure, missing credentials, or insufficient evidence.
- LLM configuration is optional and environment-only: provider `none` by default, with
  keys read from a named environment variable and never stored or logged.
- `mcai project inspect` detects Gradle projects (Groovy and Kotlin DSL), Minecraft and
  Forge/NeoForge versions, dependencies, mod metadata, Java source roots, and warnings.
- `mcai project index` and `mcai code search` index packages, imports, classes, records,
  interfaces, enums, methods, fields, annotations, line numbers, and inheritance/import
  relationships. Minecraft-oriented categories cover mod initialization, registration,
  blocks/items, biomes, world generation, features, trees, biome modifiers, and events.
- `mcai code explain` explains a file, type, method, or field; `--research` attaches
  cited, version/loader-aware knowledge-base passages and reports which symbol names
  were actually seen in those citations.
- `mcai code diff/apply/rollback` are confined to an explicit `--project` root. `apply`
  shows a unified diff, requires `--approve`, writes atomically, and stores a backup
  under `.mcai/backups`; rollback restores or removes the changed file.
- `mcai build inspect` detects Java/JDK and Gradle wrapper versions, Forge 1.20.1 and
  NeoForge 1.21.1 targets, Groovy/Kotlin build files, missing loader dependencies, and
  Java compatibility (Java 17 for Forge 1.20.1; Java 21 for NeoForge 1.21.1).
- `mcai build setup` writes only local `.mcai/build/environment.json` metadata; it does
  not edit project configuration. `mcai build run` executes only allowlisted Gradle
  tasks through the existing deny-by-default runner, uses the project wrapper when
  available, and applies timeouts and output limits. `mcai build clean` requires
  `--approve`. Logs and JSON/Markdown reports are retained under `.mcai/build/runs/`.
- `mcai build report` parses Java compiler errors, missing dependencies, Java
  compatibility failures, and Gradle configuration failures, maps source files and
  line numbers inside the project, and can attach cited knowledge-base research.
  Success is reported only when Gradle exits 0 and prints `BUILD SUCCESSFUL`.
- `mcai runtime inspect` detects host Java installations, the project Gradle wrapper,
  Forge 1.20.1 / NeoForge 1.21.1 launch configurations, container engine presence,
  configured client/server images, host permission/display readiness, and missing
  runtime dependencies.
- `mcai runtime prepare` snapshots the selected project into a separate runtime
  directory, writes server world properties and an optional EULA marker only in the
  snapshot, copies optional mod JARs, and records the run outside the source project.
  The default `container` backend is unchanged; the `host` backend is refused unless
  `runtime.allow_host_execution = true`.
- `mcai runtime launch` requires `--approve`. The default container path constructs a
  detached command with `--network none`, `--read-only`, memory/CPU/PID limits, a
  runtime-only writable volume, a container wall-clock `timeout`, dropped capabilities,
  and `no-new-privileges`. The opt-in host path runs a fixed
  `./gradlew --offline --no-daemon runClient|runServer` in the snapshot, records the
  PID and its `/proc` start time, and verifies both before status or stop. Host
  execution is not a sandbox.
- `mcai runtime status/stop` inspect and stop either a container through the allowlisted
  engine or a recorded host process group; `runtime report` retains logs, crash reports,
  loaded-mod evidence, verified/unverified world state, and screenshots without claiming
  a launch or world that evidence does not prove.
- `mcai runtime capture` requires `runtime.capture_screenshots = true`, sends
  Minecraft's F2 key through `xdotool` on the configured X11 display, waits for a new
  image, validates it as PNG/JPEG, records SHA-256 and dimensions, and retains it under
  the runtime root. `mcai runtime analyze` passes validated runtime screenshots to the
  Phase 5 vision service. `launch --capture` performs the same capture after a
  configurable delay.
- `mcai vision inspect` validates PNG/JPEG screenshots and reference images from direct
  paths or Phase 4 runtime evidence, reporting dimensions, hashes, source, and provider
  readiness without claiming analysis.
- `mcai vision analyze` calls a configured OpenAI-compatible image-capable provider,
  returns observations, explicit guesses, problems, confidence values, suggestions, and
  image provenance, and writes structured JSON/Markdown reports under `data/vision/`.
- `mcai vision compare` compares a reference image with a generated-world image, records
  tree/forest/terrain/mountain/water differences, and labels similarity as a qualitative
  model estimate. It does not claim pixel-perfect or objective similarity.
- `mcai vision report` renders the latest saved report or a selected report file.
- `mcai improve plan` inspects an existing project, identifies biome/worldgen/tree
  features, source files, resources, loader and Minecraft version, consults the
  knowledge base for cited research, retrieves similar prior experiments, and writes a
  structured plan with affected files, steps, risks, and verification requirements.
- `mcai improve review` validates a proposal against the plan, confines paths to the
  project's Java/resource scope, computes base hashes and unified diffs, and writes the
  reviewed proposal without touching source. `mcai improve apply` requires `--approve`,
  revalidates scope and base hashes, writes through `ProjectEditor`, creates backups, and
  rolls the whole transaction back if any write fails.
- `mcai improve run` implements a bounded loop: plan → propose → approval gate → edit →
  Gradle build → diagnostics/research → correction → build → optional screenshot
  evaluation → experiment record. It stops at the configured iteration limit, overall
  timeout, missing LLM/build/vision dependency, or an explicit approval requirement.
- `mcai improve status/history/rollback` reads saved runs and experiment memory, and
  restores all backups from a recorded experiment only with `--approve`.
- `mcai mobile serve` starts a responsive, authenticated dashboard for Android-sized
  screens. It uses only the standard library HTTP server, binds to `127.0.0.1` by
  default, authenticates with a token from an environment variable, uses HttpOnly
  SameSite sessions plus a CSRF header for state changes, validates `Host`/`Origin`,
  applies request-size and rate limits, and exposes no shell, arbitrary filesystem, or
  Python-execution route. The UI polls task status without inventing percentages and
  shows only validated runtime screenshots.
- Phase 7 experiment memory stores the goal, project/loader/version, plan and proposal
  IDs, changed files, backups, build results, runtime/vision references, problems, and
  successful/unsuccessful approaches under `.mcai/improve/`. It redacts secret-like
  values from run/experiment records, omits source excerpts from persisted plans, and
  re-reads current source when a later review needs context.
- Query-aware ranking for research questions: authority, intent/title match,
  answerability, required-concept coverage, and boilerplate/code penalties.
- Real source connectors for documentation pages, GitHub source, YouTube transcripts,
  and local files, with domain allowlists, caching, rate limits, and bounded downloads.
- A real seed corpus of 52 sources → 52 documents → 677 chunks (retrieved 2026-12-11).
- 677 offline local-hash vectors built locally (schema v2; the database is gitignored).
- 461 pytest tests and GitHub Actions CI on Python 3.12 and 3.13.

**Not fully validated yet:** live validation of a neural embedding provider, automatic
source discovery, tree-sitter parsing and a versioned Forge/NeoForge API catalog, live
quality of the LLM code-generation path, a real end-to-end build/fix experiment, real
Minecraft client or server execution, headless client automation, a live vision-model
test, and validation on a physical Android device over a real LAN. The mobile API and
responsive UI are implemented and tested with local HTTP requests and fixture data, but
they do not make the underlying Minecraft capabilities live. The Phase 7 loop and memory store exist and are tested
with fake LLM/build components and source fixtures; they have not completed a terrain
task on a real Forge/NeoForge mod in this environment. The `mcai code` commands remain
operator-driven inspection/editing tools; the LLM proposal path is a separate,
approval-gated foundation. The `mcai build` commands are an operator-driven safe build
foundation; they have not compiled a real mod in this environment, and the bundled
fixtures are metadata/source samples, not runnable mods. The `mcai runtime` commands
include a default container foundation and an opt-in host foundation; no runtime image is
provided, the Docker daemon is unavailable here, and no Minecraft world has been launched
or verified. Host launch and F2 capture are tested with controlled fake wrappers and fake
`xdotool` scripts, not actual gameplay. The `mcai vision` commands are a provider-backed
analysis foundation, not proof that a live model sees or understands a real Minecraft
screenshot. All tests use mocked vision providers; the default provider is `none`, and
missing credentials fail without producing a report.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
python -m pip install -e ".[dev]"
mcai version
python -m pytest -q

mcai knowledge init
mcai knowledge bootstrap          # real network retrieval; builds local embeddings
mcai knowledge search "biome modifier" --version 1.21.1 --loader neoforge
mcai knowledge search "biome modifier" --version 1.21.1 --loader neoforge --hybrid
mcai research "How do I create a custom biome?" \
  --minecraft-version 1.21.1 --loader neoforge
mcai ask "How do I create a custom biome?" \
  --minecraft-version 1.21.1 --loader neoforge
# Force the deterministic extractive path:
mcai ask "How do I create a custom biome?" \
  --minecraft-version 1.21.1 --loader neoforge --extractive

# Inspect runtime prerequisites, prepare a separate runtime copy, and collect evidence.
mcai runtime inspect --project tests/fixtures/neoforge_1_21_1
mcai runtime prepare --project /path/to/project --side server --accept-eula
mcai runtime launch --project /path/to/project --approve
mcai runtime status --project /path/to/project
mcai runtime stop --project /path/to/project
mcai runtime report --project /path/to/project

# Trusted local client only: enable runtime.backend = "host" and
# runtime.allow_host_execution = true, set runtime.display, allow gradlew/xdotool,
# then launch and capture the current viewpoint.
mcai runtime prepare --project /path/to/project --side client --backend host
mcai runtime launch --project /path/to/project --approve --capture
mcai runtime capture --project /path/to/project --count 1
mcai runtime analyze --project /path/to/project

# Inspect screenshots without a model, then analyze with a configured provider.
mcai vision inspect --image tests/fixtures/vision/sample.png
mcai vision inspect --runtime-dir data/runtime/runs/<run-id>
mcai vision analyze --image screenshot.png --json
mcai vision compare --reference vanilla.png --generated modded.png
mcai vision report

# Inspect and navigate a selected project. All file operations stay inside --project.
mcai project inspect --project tests/fixtures/neoforge_1_21_1
mcai project index --project tests/fixtures/neoforge_1_21_1
mcai code search --project tests/fixtures/neoforge_1_21_1 biome
mcai code explain --project tests/fixtures/neoforge_1_21_1 --type ExampleBiomeModifier
mcai code explain --project tests/fixtures/neoforge_1_21_1 \
  --type ExampleBiomeModifier --research

# Review a change, then apply it only with explicit approval.
mcai code diff --project /path/to/project \
  --file src/main/java/com/example/ExampleMod.java --content-file replacement.txt
mcai code apply --project /path/to/project \
  --file src/main/java/com/example/ExampleMod.java --content-file replacement.txt --approve

# Inspect the build environment and run only allowlisted Gradle tasks.
mcai build inspect --project /path/to/project
mcai build setup --project /path/to/project
mcai build run --project /path/to/project --task compileJava
mcai build report --project /path/to/project
mcai build report --project /path/to/project --research

# Bounded improvement: plan and review first; apply/build only with --approve.
mcai improve plan --project /path/to/project \
  --goal "Make the example forest denser with larger trees"
mcai improve review --project /path/to/project \
  --plan plan-20261211T000000000000Z --generate
mcai improve apply --project /path/to/project \
  --proposal proposal-20261211T000000000000Z --approve
mcai improve run --project /path/to/project \
  --goal "Make the example forest denser" --approve --max-iterations 2
mcai improve status --project /path/to/project
mcai improve history --project /path/to/project
mcai improve rollback --project /path/to/project \
  --run experiment-20261211T000000000000Z --approve

# Mobile control: keep loopback, put the token in the environment, then open
# http://127.0.0.1:8765/ in the phone browser. For USB, use
# `adb reverse tcp:8765 tcp:8765` first.
export MCAI_MOBILE_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
mcai mobile serve --project /path/to/project
# Stop with Ctrl+C. LAN access is opt-in and still requires authentication:
# mcai mobile serve --project /path/to/project --allow-lan --host 192.168.1.10
```

`mcai improve` writes plans, proposals, runs, and experiment records under
`.mcai/improve/` inside the selected project. The loop needs a configured LLM for
proposal generation and a working Gradle project for a real build; when either is
missing it stops with `blocked` instead of inventing a result. A runtime screenshot
evaluation is performed only when `--runtime-run` points at an existing Phase 6 run.


`mcai ask` uses the configured LLM when `[llm].provider = "openai"` and the key is in
the named environment variable. With the default `provider = "none"`, it returns the
extractive answer with a clear fallback note. Set `MCAI_LLM_API_KEY` (or the variable
named by `llm.api_key_env`) in your shell; never put it in the config file.

See [`docs/installation.md`](docs/installation.md) for configuration, the safe execution
model, and the CLI reference.

## Knowledge base

The Phase 1b/1c/1d system stores real documentation, official source code, and tutorial
transcripts in a version-aware SQLite database with FTS5 and optional vector embeddings.
Every result includes its URL, retrieval date, Minecraft version, loader, and
verification level; tutorial claims are marked unverified. `mcai research` returns an
extractive answer whose technical bullets carry source numbers, plus explicit warnings
for missing or conflicting knowledge. `mcai ask` retrieves the same grounded material
and can pass it to an LLM for a synthesized explanation; the generated answer is
rejected if it cites an unknown source number or introduces a URL that was not
retrieved. See [`knowledge/README.md`](knowledge/README.md) for sources, provenance,
provider configuration, and commands.

## Goals

The system should eventually be able to:

1. Research Minecraft documentation, GitHub repositories, and YouTube tutorials.
2. Understand existing Minecraft mod source code.
3. Write and modify Java code.
4. Compile Forge and NeoForge mods.
5. Launch Minecraft test worlds.
6. Capture and analyze screenshots.
7. Identify terrain-generation problems.
8. Improve its code through repeated testing.
9. Remember previous successful and failed experiments.

### Specialties

- Minecraft Java modding
- Forge and NeoForge
- Terrain generation and procedural world generation
- Custom biomes
- Custom trees and vegetation
- Visual testing
- Autonomous development

## Non-goals (for now)

- Building or shipping a playable Minecraft mod from this repository.
- Supporting Bedrock Edition, Fabric, or client-only cheat/automation tooling.
- Open-ended internet access from build or runtime containers.
- Running expensive experiments without operator approval.

## Architecture at a glance

The system is organized as a **control plane** that orchestrates specialized agents
and sandboxed tools. The operator drives it from a phone through a mobile-first
interface; long-running work happens asynchronously in isolated containers.

```mermaid
flowchart TB
    subgraph Operator
        Mobile["Mobile-first UI / chat bot"]
    end

    subgraph ControlPlane["Control Plane"]
        API["API + job queue"]
        Orch["Orchestrator"]
        Planner["Planner"]
        Researcher["Researcher"]
        Coder["Coder"]
        Builder["Builder"]
        Tester["Tester / Critic"]
    end

    subgraph Tools["Tool Layer"]
        Research["Research & knowledge base"]
        CodeIntel["Code intelligence"]
        Build["Build (Gradle)"]
        Runtime["Minecraft runtime"]
        Vision["Screenshot + vision analysis"]
        Memory["Memory store"]
    end

    subgraph Sandbox["Isolated Sandboxes"]
        Container["JDK + Gradle + Xvfb + Minecraft"]
    end

    Mobile --> API --> Orch
    Orch --> Planner --> Researcher --> Coder --> Builder --> Tester
    Orch --> Tools
    Builder --> Container
    Runtime --> Container
    Tester --> Memory
    Vision --> Runtime
```

Key planned components:

- **Orchestrator** — runs the experiment loop, schedules agents, enforces quotas and
  approval gates.
- **Specialized agents** — planner, researcher, coder, builder, tester/critic.
- **Research and knowledge base** — ingests docs, GitHub, and video transcripts into a
  searchable, cited knowledge base, with optional grounded LLM answers and a
  deterministic extractive fallback.
- **Code intelligence** — indexes Java/Forge/NeoForge structure and relationships,
  explains symbols with optional cited research, and applies path-confined,
  operator-approved edits with diffs and backups. A versioned API catalog and autonomous
  coder agent remain planned.
- **Build tools** — inspect Java/Gradle compatibility and run allowlisted Gradle tasks
  with retained logs, structured diagnostics, and no shell. Full template compilation
  and the automated fix loop remain planned.
- **Runtime tools** — detect Java and launch configurations, snapshot projects outside
  the source tree, build network-isolated container commands with resource and
  wall-clock limits, manage container lifecycle, and retain evidence. An approval-gated
  host backend can run a fixed Gradle client/server command for a trusted local project
  and capture the current Minecraft viewpoint through X11/`xdotool`. Actual container
  execution requires a configured runtime image and a running Docker/Podman daemon; no
  real Minecraft run has been verified in this environment.
- **Vision analysis** — validates screenshots and runtime evidence, calls a replaceable
  image-capable provider, separates observations from guesses, compares reference and
  generated scenes, and writes structured reports. Captured runtime screenshots can be
  analyzed; live-model validation remains planned.
- **Improvement engine (Phase 7 foundation)** — inspects an existing project, builds a
  cited plan, generates and reviews a proposal, applies only with approval, runs the
  safe build, researches failures, applies bounded corrections, evaluates existing
  runtime screenshots, and records the experiment. It is a bounded CLI loop, not a
  fully autonomous orchestrator; live LLM/build quality remains unverified.
- **Memory** — Phase 7 stores JSON/Markdown experiment records under
  `.mcai/improve/experiments/` and surfaces similar goals in later plans. Episodic,
  semantic, and procedural memory with hybrid retrieval remain planned.
- **Mobile control interface (Phase 8 foundation)** — a responsive, mobile-first
  dashboard served by `mcai mobile serve`. It reads the existing project, build,
  runtime, vision, and improvement services; runs submitted tasks on one background
  worker; polls status without inventing progress percentages; shows proposal diffs and
  requires explicit approval/rejection; and displays only validated runtime screenshots.
  It is loopback-first, token-authenticated, CSRF-protected, and has no shell or
  arbitrary filesystem endpoint. Push notifications and a chat bot remain planned.

See [`docs/architecture.md`](docs/architecture.md) for the detailed design.

## Repository layout

```
minecraft-ai-engineer/
├── AGENTS.md                 # Permanent instructions for AI agents working here
├── README.md                 # This file
├── pyproject.toml            # Package metadata and pytest configuration
├── config/
│   └── mcai.example.toml     # Example configuration
├── docs/
│   ├── architecture.md       # Planned system architecture
│   ├── development-plan.md   # Phased plan, milestones, and live status
│   └── installation.md       # Install, configure, and use the control plane
├── src/mcai/
│   ├── cli.py                # CLI entry point
│   ├── config/               # Settings, TOML/env loading, secrets
│   ├── logging/              # Structured logging and redaction
│   ├── execution/            # Policy and safe command runner
│   ├── knowledge/            # Version-aware research and FTS5 storage
│   ├── llm/                  # Provider interface, OpenAI-compatible client, grounded answers
│   ├── project/              # Gradle detection, Java parser/index, safe edits, code CLI
│   ├── build/                # Java/Gradle checks, allowlisted tasks, logs, diagnostics, build CLI
│   ├── runtime/              # Java/launch inspection, container/host execution, screenshots, evidence, CLI
│   ├── vision/               # Image validation, provider interface, scene reports, vision CLI
│   ├── improve/              # Phase 7 planning, proposals, bounded loop, visual evaluation, memory, CLI
│   └── mobile/               # Phase 8 authenticated HTTP API, task queue, sessions, static mobile UI
├── knowledge/                # Real seed manifest and transcript excerpts
├── data/                     # Local knowledge DB/cache (gitignored)
├── tests/                    # pytest suite
├── .github/workflows/ci.yml  # CI on Python 3.12 and 3.13
└── (future) sandbox/, workspaces/, scripts/
```

## Documentation

| Document | Purpose |
|---|---|
| [`AGENTS.md`](AGENTS.md) | Permanent rules and conventions for agents in this repo. |
| [`docs/architecture.md`](docs/architecture.md) | Detailed design of the planned systems. |
| [`docs/development-plan.md`](docs/development-plan.md) | Phased build plan, milestones, and status. |
| [`docs/installation.md`](docs/installation.md) | Install, configure, and use the control plane. |
| [`knowledge/README.md`](knowledge/README.md) | Knowledge base, real sources, provenance, and research commands. |

## Roadmap summary

| Phase | Focus | Status |
|---|---|---|
| 0 | Foundation: docs, conventions, control-plane utilities, tests, CI | Complete |
| 1 | Knowledge ingestion and cited retrieval | Complete (retrieval foundation) |
| 1b | Hybrid retrieval and cited research assistant | Complete (offline vectors; optional neural provider) |
| 1c | Research-quality hardening | Complete |
| 1d | Grounded answer generation (`mcai ask`) | Complete (optional LLM; extractive fallback) |
| 2 | Code understanding and safe editing | Complete (foundation; tree-sitter/API catalog remain planned) |
| 3 | Build and compile loop (Forge/NeoForge) | In progress (safe inspect/run/diagnose/report foundation; real template compile and fix loop planned) |
| 4 | Isolated Minecraft runtime and world evidence | In progress (container inspection/prepare/launch/status/stop/report foundation; real image and Minecraft launch not verified) |
| 5 | Vision analysis and terrain diagnosis | In progress (screenshot inspection/analyze/compare/report foundation; live model and deterministic terrain metrics planned) |
| 6 | Real Minecraft execution and screenshot capture | In progress (approval-gated host backend and X11/F2 capture foundation; real client and live screenshot not verified here) |
| 7 | Bounded experiment loop and experiment memory | In progress (plan/review/apply/run/status/history/rollback foundation; no live end-to-end terrain run) |
| 8 | Mobile control surface and hardening | Implemented foundation (authenticated API + responsive UI; physical-device/LAN validation and push notifications pending) |

Detailed deliverables, acceptance criteria, and risks are in
[`docs/development-plan.md`](docs/development-plan.md).

## Design principles

- **Verify, don't assume.** Every claim about generated code is backed by a build, a
  test world, or a screenshot.
- **Isolate everything.** Production builds and Minecraft runs are designed for
  disposable containers with strict resource and network limits. The Phase 3 build
  runner is a guardrail for trusted projects, not a sandbox. The Phase 4 container
  backend remains the default. Phase 6 adds an explicit host backend for a trusted
  local client; it requires `runtime.allow_host_execution` and `--approve`, is not a
  sandbox, and is not used for untrusted projects. No runtime image is bundled and no
  real Minecraft launch has been verified here.
- **Remember everything useful.** Experiments are recorded so the system does not
  repeat known failures.
- **Human in the loop where it matters.** Expensive or destructive actions require
  mobile approval.
- **Mobile-first.** The operator should be able to start, monitor, and approve work
  from a phone.

## Mobile control

The primary operator uses an Android phone. Phase 8 provides a responsive web dashboard
served locally by `mcai mobile serve`:

```bash
export MCAI_MOBILE_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
mcai mobile serve --project /path/to/trusted-mod-project
```

Open `http://127.0.0.1:8765/` on the computer, or use `adb reverse tcp:8765 tcp:8765`
and open the same address on a USB-connected phone. LAN access is disabled by default.
To opt in, use `--allow-lan --host <specific-lan-ip>`, add the exact browser origin to
`mobile.allowed_origins`, and keep the token private. The server does not provide TLS;
use a trusted reverse proxy if HTTPS is required, and set `mobile.secure_cookie = true`
only behind HTTPS.

The interface is plain HTML, CSS, and JavaScript with no CDN or third-party runtime
dependencies. Use a current Android Chrome or WebView build; the UI relies on standard
`fetch`, CSS grid, and same-origin cookies.

The interface provides:

- Project, repository, branch/commit, latest-run, build, runtime, and test-status cards.
- Task submission for inspect, improve, and explicitly approved build tasks.
- Queued/running/completed/failed/blocked task monitoring with backend error text.
- Proposal list and unified-diff review with explicit approve/reject actions.
- Build diagnostics/log tails, runtime evidence, and Phase 5 vision reports.
- A gallery of validated runtime screenshots only, with capture timestamps and runtime
  provenance.
- Phase 7 experiment history with outcome and verification labels.

Security is enforced by the server, not only the UI: loopback-first binding, a token
read from `MCAI_MOBILE_TOKEN`, HttpOnly/SameSite sessions, CSRF headers on state
changes, exact `Host`/`Origin` validation, request-size limits, per-client rate limits,
secret redaction, path-confined reads, and no shell/filesystem/Python-execution
endpoint. Task execution is in-memory and single-worker; all task records are lost on
restart. Push notifications and a chat-bot integration remain planned.

## Safety

The system will treat all external content and generated code as untrusted, keep
secrets out of workspaces, restrict network egress to known artifact and documentation
hosts, and require explicit approval for high-impact actions. See
[`AGENTS.md`](AGENTS.md) §5 and [`docs/architecture.md`](docs/architecture.md) for
details.

## Contributing

This is a personal project. Any agent or contributor should read
[`AGENTS.md`](AGENTS.md) first, keep documentation and the status table current, and
never describe planned capabilities as implemented.
