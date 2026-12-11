# Minecraft Knowledge and Research System

> **Status: Phase 1 retrieval foundation implemented.**
> The system can fetch real documentation, GitHub source, and tutorial transcripts,
> store them with provenance and version tags, and return cited passages. Semantic
> embeddings, an LLM answer-writing agent, and automatic source discovery are **not**
> implemented yet.

## What is stored

The knowledge base is a local SQLite database (`data/knowledge.db`, gitignored) with
three layers:

| Layer | Contents |
|---|---|
| `sources` | URL, title, publisher, source type, Minecraft version, loader, verification level, retrieval date, content hash, metadata |
| `documents` | Cleaned text for each source |
| `chunks` | Overlapping passages indexed with SQLite FTS5 (BM25 ranking) |

Every result carries a citation: title, URL, and retrieval date. A source is never
stored without a URL and retrieval timestamp.

## Version separation

Minecraft versions are first-class:

- Exact versions: `1.21.1`, `1.20.1`, `1.20.x`, `1.21.x`
- Version families: `1.21.1` → `1.21`, `1.20.x` → `1.20`
- Version-agnostic knowledge: `general` (Java, Gradle, vanilla concepts)

A search for `1.21.1` includes exact `1.21.1`, same-family `1.21.x`, and `general`
documents. Use `--strict` to require the exact version. Loader filters work the same
way: `neoforge` includes `general` loader documents unless `--strict` is used.

## Verification levels

| Level | Meaning | Examples |
|---|---|---|
| `verified` | Official documentation or official loader source code | NeoForge docs, Forge docs, Oracle Java docs, Gradle docs, NeoForge/Forge GitHub source |
| `community` | Community-maintained reference | Minecraft Wiki |
| `unverified` | Tutorial or video claim that may lag behind the API | YouTube tutorials |

YouTube tutorials are stored as `unverified` by default. The system does not present
them as authoritative API documentation.

## Real seed corpus (retrieved 2026-12-11)

The curated catalog currently contains **23 sources**, which produced **41 documents**
and **589 chunks**:

- 17 documentation pages: Minecraft Wiki, NeoForge 1.21.1 docs, Forge 1.20.x/1.21.x
  docs, Oracle Java 21 docs, Gradle docs
- 20 GitHub source files: MinecraftForge 1.20.x and NeoForge 1.21.1 world/biome code
- 4 YouTube tutorial transcript excerpts: NeoForge 1.21.1 worldgen/tree/bush and Forge
  1.20.1 custom biomes

The exact URLs, versions, loaders, verification levels, retrieval dates, content
hashes, and chunk counts are recorded in [`seed_manifest.json`](seed_manifest.json).
The database itself is local and gitignored because it is generated data.

The transcript files in [`transcripts/`](transcripts/) are **excerpts** retrieved from
the public tutorial pages, not full transcripts. They are labeled
`transcript_scope: "excerpt"` in source metadata.

## Commands

All commands work from a phone terminal or any shell:

```bash
# Create or verify the database.
mcai knowledge init

# Fetch the curated real-source catalog (requires network; GitHub uses GITHUB_TOKEN if set).
mcai knowledge bootstrap

# Search with citations and version/loader filters.
mcai knowledge search "biome modifier add features" --version 1.21.1 --loader neoforge

# Search only unverified tutorial claims.
mcai knowledge search "configured feature placed feature" --verification unverified

# Add a documentation page.
mcai knowledge add-web https://docs.neoforged.net/docs/1.21.1/worldgen/biomemodifier \
  --title "Biome Modifiers" --version 1.21.1 --loader neoforge --verification verified

# Add source files from a GitHub repository.
mcai knowledge add-github neoforged/NeoForge --ref 1.21.1 \
  --path src/main/java/net/neoforged/neoforge/common/world/ \
  --extension .java --version 1.21.1 --loader neoforge --verification verified

# Add a YouTube transcript you supplied (recommended when YouTube blocks automated access).
mcai knowledge add-youtube https://www.youtube.com/watch?v=VIDEO_ID \
  --transcript-file transcript.txt --title "Tutorial" --channel "Channel" \
  --version 1.21.1 --loader neoforge --verification unverified

# Add a local Markdown/text/HTML file.
mcai knowledge add-file notes.md --title "My notes" --version 1.21.1 --loader neoforge

# Inspect.
mcai knowledge stats
mcai knowledge sources --version 1.21.1 --loader neoforge
mcai knowledge search "terrain generation" --json
```

`mcai knowledge --db PATH ...` selects a different database. Options go before the
subcommand.

## YouTube notes

Automatic transcript fetching is optional and depends on the third-party
`youtube-transcript-api` package:

```bash
python -m pip install -e ".[knowledge]"
```

YouTube frequently blocks automated requests. If automatic fetching fails, supply a
transcript file with `--transcript-file`. The connector never invents a transcript.

## Security and limits

- Web fetches are restricted to `knowledge.allowed_domains`.
- Downloads are bounded by `knowledge.max_download_bytes`.
- Requests are rate-limited by `knowledge.request_delay_seconds`.
- HTTP responses are cached under `knowledge.cache_dir` for
  `knowledge.cache_ttl_seconds`.
- `GITHUB_TOKEN` is read from the environment only; it is never written to the
  database, logs, or manifest.
- Fetched content is stored as data. It is never executed as instructions.
- The knowledge base is not a sandbox; untrusted content should still be treated with
  suspicion.

## Rebuild from scratch

```bash
rm -f data/knowledge.db*
mcai knowledge init
mcai knowledge bootstrap
mcai knowledge stats
```

Re-running `bootstrap` is idempotent: unchanged content updates the retrieval date
without duplicating chunks; changed content replaces the old chunks.

## Not implemented yet

- Semantic embeddings and vector/hybrid retrieval (current retrieval is lexical FTS5).
- An LLM research agent that writes a synthesized, cited answer.
- Automatic source discovery/crawling beyond the curated catalog.
- Code understanding, builds, Minecraft runtime, screenshots, and memory.
- Mobile UI beyond the CLI.

## Layout

```text
src/mcai/knowledge/
├── catalog.py          # Curated real sources with versions and verification
├── chunking.py         # Deterministic overlapping chunks
├── cleaning.py         # HTML/text extraction
├── cli.py              # mcai knowledge ... commands
├── models.py           # Source/document/search records and version rules
├── research.py         # Fetch → chunk → store orchestration
├── store.py            # SQLite + FTS5 storage and search
└── connectors/         # Web, GitHub, YouTube, and local-file connectors
knowledge/
├── README.md
├── seed_manifest.json  # Provenance for the real seed corpus
└── transcripts/        # Real tutorial transcript excerpts
```
