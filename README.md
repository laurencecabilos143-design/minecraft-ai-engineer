# Minecraft AI Engineer

An autonomous AI system for **Minecraft Java mod development**, specializing in
terrain generation, custom biomes, custom trees and vegetation, and the Forge and
NeoForge mod loaders.

> **Status: Phase 1 knowledge foundation complete.**
> The system now has a version-aware research knowledge base with real source
> connectors (docs, GitHub, YouTube transcripts, local files), cited FTS5 search, and
> provenance. **No autonomous Minecraft capability is implemented yet** — the research
> agent, code generation, building, world launching, vision, and memory remain planned.
> See the status table in [`docs/development-plan.md`](docs/development-plan.md).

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
  `mcai knowledge ...`).
- Configuration from defaults, TOML, and `MCAI_*` environment variables.
- Structured JSON/text logging with context binding and secret redaction.
- Deny-by-default command runner: allowlist, no shell, timeouts, bounded output,
  working-directory confinement, and environment filtering.
- Version-aware knowledge base: SQLite FTS5, cited results, retrieval dates, source
  URLs, verification levels, and version/loader filters.
- Real source connectors for documentation pages, GitHub source, YouTube transcripts,
  and local files, with domain allowlists, caching, rate limits, and bounded downloads.
- A real seed corpus of 23 sources → 41 documents → 589 chunks (retrieved 2026-12-11).
- 148 pytest tests and GitHub Actions CI on Python 3.12 and 3.13.

**Not implemented yet:** an LLM research agent that writes synthesized answers,
semantic/vector retrieval, automatic source discovery, Java code understanding and
editing, Gradle builds, Minecraft world launching, screenshots and vision analysis,
autonomous iteration, memory, and the mobile interface.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
python -m pip install -e ".[dev]"
mcai version
python -m pytest -q

mcai knowledge init
mcai knowledge bootstrap          # real network retrieval
mcai knowledge search "biome modifier" --version 1.21.1 --loader neoforge
```

See [`docs/installation.md`](docs/installation.md) for configuration, the safe execution
model, and the CLI reference.

## Knowledge base

The Phase 1 system stores real documentation, official source code, and tutorial
transcripts in a version-aware SQLite FTS5 database. Every result includes its URL and
retrieval date, and tutorial claims are marked unverified. See
[`knowledge/README.md`](knowledge/README.md) for sources, provenance, and commands.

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
  searchable, cited knowledge base.
- **Code intelligence** — indexes Java/Forge/NeoForge APIs and existing mods; applies
  patches with structural awareness.
- **Build and runtime tools** — compile with Gradle and launch headless Minecraft
  (Xvfb + software rendering) inside containers.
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
│   └── knowledge/            # Version-aware research and FTS5 storage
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
| 1b | Semantic retrieval and research agent | Planned |
| 2 | Code understanding and safe editing | Planned |
| 3 | Build and compile loop (Forge/NeoForge) | Planned |
| 4 | Headless Minecraft runtime and screenshots | Planned |
| 5 | Vision analysis and terrain diagnosis | Planned |
| 6 | Autonomous experiment loop and memory | Planned |
| 7 | Mobile control surface and hardening | Planned |

Detailed deliverables, acceptance criteria, and risks are in
[`docs/development-plan.md`](docs/development-plan.md).

## Design principles

- **Verify, don't assume.** Every claim about generated code is backed by a build, a
  test world, or a screenshot.
- **Isolate everything.** Builds and Minecraft runs happen in disposable containers
  with strict resource and network limits.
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
