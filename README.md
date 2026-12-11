# Minecraft AI Engineer

An autonomous AI system for **Minecraft Java mod development**, specializing in
terrain generation, custom biomes, custom trees and vegetation, and the Forge and
NeoForge mod loaders.

> **Status: Phase 3 safe-build foundation complete.**
> The system has a version-aware knowledge base with FTS5 plus hybrid vector retrieval,
> deterministic `mcai research`, grounded `mcai ask`, a Phase 2 project/code layer, and
> a Phase 3 build layer. `mcai project inspect/index` detects Gradle/Java projects,
> Forge/NeoForge versions, dependencies, mod metadata, Java symbols, and source
> relationships. `mcai code explain/search/diff/apply/rollback` navigates source and
> applies path-confined, operator-approved edits with unified diffs and backups.
> `mcai build inspect/setup/run/clean/report` detects Java/Gradle/loader compatibility,
> runs only allowlisted Gradle tasks through the safe runner, retains logs and reports,
> and extracts compiler/Gradle diagnostics. **No autonomous Minecraft capability is
> implemented yet** — code generation, the automated fix loop, world launching, vision,
> and memory remain planned. The build layer has not yet compiled a real Forge/NeoForge
> mod in this environment because JDK/Gradle are not installed here. See
> [`docs/development-plan.md`](docs/development-plan.md).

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
  `mcai code ...`, `mcai build ...`).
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
- Query-aware ranking for research questions: authority, intent/title match,
  answerability, required-concept coverage, and boilerplate/code penalties.
- Real source connectors for documentation pages, GitHub source, YouTube transcripts,
  and local files, with domain allowlists, caching, rate limits, and bounded downloads.
- A real seed corpus of 52 sources → 52 documents → 677 chunks (retrieved 2026-12-11).
- 677 offline local-hash vectors built locally (schema v2; the database is gitignored).
- 301 pytest tests and GitHub Actions CI on Python 3.12 and 3.13.

**Not implemented yet:** live validation of a neural embedding provider, automatic
source discovery, tree-sitter parsing and a versioned Forge/NeoForge API catalog, an
autonomous code-generation agent, an automated build/fix loop, Minecraft world
launching, screenshots and vision analysis, autonomous iteration, memory, and the
mobile interface. The `mcai code` commands are operator-driven inspection/editing
tools; they do not generate Java. The `mcai build` commands are an operator-driven
safe build foundation; they have not compiled a real mod in this environment, and the
bundled fixtures are metadata/source samples, not runnable mods.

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
```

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
    Vision --> Container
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
  and the automated fix loop remain planned; the runtime still launches headless
  Minecraft (Xvfb + software rendering) inside containers later.
- **Vision analysis** — captures screenshots and compares rendered terrain against
  expectations and reference images.
- **Memory** — records every experiment (config, diff, logs, screenshots, outcome) so
  successes and failures inform future attempts.
- **Mobile interface** — concise status, approve/reject actions, and push notifications.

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
│   └── build/                # Java/Gradle checks, allowlisted tasks, logs, diagnostics, build CLI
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
| 4 | Headless Minecraft runtime and screenshots | Planned |
| 5 | Vision analysis and terrain diagnosis | Planned |
| 6 | Autonomous experiment loop and memory | Planned |
| 7 | Mobile control surface and hardening | Planned |

Detailed deliverables, acceptance criteria, and risks are in
[`docs/development-plan.md`](docs/development-plan.md).

## Design principles

- **Verify, don't assume.** Every claim about generated code is backed by a build, a
  test world, or a screenshot.
- **Isolate everything.** Production builds and Minecraft runs are designed for
  disposable containers with strict resource and network limits. The Phase 3 build
  runner is a guardrail for trusted projects, not a sandbox, until container images exist.
- **Remember everything useful.** Experiments are recorded so the system does not
  repeat known failures.
- **Human in the loop where it matters.** Expensive or destructive actions require
  mobile approval.
- **Mobile-first.** The operator should be able to start, monitor, and approve work
  from a phone.

## Mobile control

The primary operator uses a mobile phone. The planned interface is a responsive web
app (installable as a PWA) plus an optional chat-bot integration. It provides:

- Start/cancel jobs and watch progress.
- Approve or reject expensive, destructive, or long-running steps.
- Review diffs, build logs, and screenshots in a compact view.
- Receive push notifications on completion, failure, or required decisions.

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
