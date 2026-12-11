# Minecraft Knowledge and Research System

> **Status: Phase 1d grounded answer generation implemented.**
> The system can fetch real documentation, GitHub source, and tutorial transcripts,
> store them with provenance and version tags, return cited passages, combine FTS5 with
> optional vector ranking, answer development questions with an extractive cited
> report, and optionally synthesize a grounded answer through an OpenAI-compatible LLM.
> The default `local-hash` vector provider is lexical feature hashing, not a neural
> semantic model. The default LLM provider is `none`; live model quality validation and
> automatic source discovery are **not** implemented yet.

## What is stored

The knowledge base is a local SQLite database (`data/knowledge.db`, gitignored) with
schema v2:

| Layer | Contents |
|---|---|
| `sources` | URL, title, publisher, source type, Minecraft version, loader, verification level, retrieval date, content hash, metadata |
| `documents` | Cleaned text for each source |
| `chunks` | Overlapping passages indexed with SQLite FTS5 (BM25 ranking) |
| `chunk_embeddings` | One vector per chunk, keyed by provider and model; used for hybrid ranking |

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
`mcai research` requires both a version and a loader, applies the same filters to FTS
and vector candidates, and drops/report sources that conflict with the request.

## Verification levels

| Level | Meaning | Examples |
|---|---|---|
| `verified` | Official documentation or official loader source code | NeoForge docs, Forge docs, Oracle Java docs, Gradle docs, NeoForge/Forge GitHub source |
| `community` | Community-maintained reference | Minecraft Wiki |
| `unverified` | Tutorial or video claim that may lag behind the API | YouTube tutorials |

YouTube tutorials are stored as `unverified` by default. The system does not present
them as authoritative API documentation.

## Real seed corpus (retrieved 2026-12-11)

The current seed corpus contains **52 stored sources**, which produced **52 documents**
and **677 chunks**:

- 22 documentation pages: 6 Minecraft Wiki pages, 10 Forge/NeoForge docs pages,
  3 Oracle Java docs pages, and 3 Gradle docs pages
- 26 GitHub source files: MinecraftForge 1.20.x and NeoForge 1.21.1 world/biome code
- 4 YouTube tutorial transcript excerpts: NeoForge 1.21.1 worldgen/tree/bush and Forge
  1.20.1 custom biomes

The local database also contains **677 `local-hash` vectors** (512 dimensions) for the
677 chunks. The exact URLs, versions, loaders, verification levels, retrieval dates,
content hashes, and chunk counts are recorded in
[`seed_manifest.json`](seed_manifest.json). The database and vectors are local and
gitignored because they are generated data.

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

# Build or refresh local embeddings (idempotent; no key required for local-hash).
mcai knowledge embed

# Search with citations and version/loader filters.
mcai knowledge search "biome modifier add features" --version 1.21.1 --loader neoforge

# Hybrid FTS + vector search.
mcai knowledge search "biome modifier add features" --version 1.21.1 --loader neoforge --hybrid

# Cited research answer (requires version and loader).
mcai research "How do I create a custom biome?" \
  --minecraft-version 1.21.1 --loader neoforge

# Grounded LLM answer, or extractive fallback when no provider/key is configured.
mcai ask "How do I create a custom biome?" \
  --minecraft-version 1.21.1 --loader neoforge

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
subcommand. `mcai research` takes `--db PATH` on the research command itself.

## Hybrid retrieval and embeddings

The store keeps FTS5 as the lexical baseline. Hybrid ranking combines normalized FTS5
scores with cosine similarity over stored vectors:

- `embeddings.provider = "local-hash"` (default): offline feature hashing over word
  unigrams and bigrams. Deterministic, fast, and key-free, but **lexical, not neural
  semantic**.
- `embeddings.provider = "openai"`: any OpenAI-compatible `/embeddings` endpoint,
  including a local server. The key is read from the environment variable named by
  `embeddings.api_key_env`; it is never stored or logged.
- `embeddings.provider = "none"`: FTS only.

Hybrid ranking is used by `mcai research` when vectors exist and by
`mcai knowledge search --hybrid`. If vectors are missing or the provider fails, search
falls back to FTS. Changing provider, model, or dimensions requires
`mcai knowledge embed --refresh`.

## Cited research answers

`mcai research` is deterministic and extractive: every technical bullet comes from a
retrieved passage and carries a source number. The sources section includes URL,
Minecraft version, loader, verification level, and retrieval date. Verified material is
preferred; community and unverified material are capped and labeled. Wrong-loader or
wrong-version sources are excluded with a warning. Low passage coverage or a weak
source-title match produces a partial-answer warning. If the stored knowledge is
insufficient, the command says so instead of inventing APIs or citations. It does not
call an LLM and does not execute retrieved content.

`mcai ask` retrieves the same passages and optionally sends them to an
OpenAI-compatible chat-completion provider. The prompt supplies numbered sources with
URL, version, loader, verification level, source type, and retrieval date, and requires
source-only claims, `[n]` citations, version/loader separation, conflict disclosure, and
missing-information statements. Generated text is accepted only when every citation
number exists and every URL in the body belongs to a supplied source. Unknown
citations, unknown URLs, uncited output, missing keys, and provider failures fall back
to the extractive answer. Generated Java examples are illustrative and are not compiled
or executed.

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
- Embedding-provider and LLM keys are read from the configured environment variable
  only; they are never stored, logged, or printed. The offline `local-hash` provider and
  the default `llm.provider = "none"` need no key.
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
without duplicating chunks; changed content replaces the old chunks. `bootstrap` builds
local embeddings after ingestion by default; use `--no-embed` to skip that step.

## Not implemented yet

- Neural semantic embedding quality in the default provider; `local-hash` is lexical
  feature hashing. A live OpenAI-compatible provider has not been quality-tested.
- Live quality validation of a hosted or local LLM. The provider protocol and grounding
  rules are tested with a fake transport; no live model is required or exercised.
- A formal Java symbol/API validator. Grounding validates citation numbers and URLs;
  API names rely on prompt rules.
- Automatic source discovery/crawling beyond the curated catalog.
- A vector index; vector ranking is brute-force over filtered stored embeddings.
- Code understanding, builds, Minecraft runtime, screenshots, and memory.
- Mobile UI beyond the CLI.

## Layout

```text
src/mcai/knowledge/
├── answer.py           # Extractive cited answer composer and warnings
├── catalog.py          # Curated real sources with versions and verification
├── chunking.py         # Deterministic overlapping chunks
├── cleaning.py         # HTML/text extraction
├── cli.py              # mcai knowledge ..., mcai research, and mcai ask
├── embeddings.py       # Replaceable embedding providers and vector helpers
├── models.py           # Source/document/search records and version rules
├── research.py         # Fetch → chunk → store, embeddings, hybrid search, research
├── store.py            # SQLite schema v2, FTS5 + embedding storage and hybrid search
└── connectors/         # Web, GitHub, YouTube, and local-file connectors

src/mcai/llm/
├── base.py             # LLMProvider interface and ChatMessage
├── openai.py           # OpenAI-compatible /chat/completions provider
├── factory.py          # Environment-only provider construction
└── grounded.py         # Grounded prompt, validation, and extractive fallback

knowledge/
├── README.md
├── seed_manifest.json  # Provenance for the real seed corpus
└── transcripts/        # Real tutorial transcript excerpts
```
