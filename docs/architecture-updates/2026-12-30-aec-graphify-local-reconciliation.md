# AEC offline Graphify check and local reconciliation

## Outcome

AEC now distinguishes the read-only `aec graph status` check from the explicit `aec graph sync` repair. Sync processes only roots in the authoritative registry, sequentially, and stages all Graphify output in external user data. A source project can stay read-only.

When native Graphify code refresh succeeds but a changed document has no exact-current semantic cache, AEC can generate a bounded deterministic cache entry from visible structure in supported UTF-8 Markdown, MDX, QMD, RST, TXT, HTML, and HTM files. It records literal titles and headings with source locations and only adds containment edges that follow document heading structure. A refresh removes old links from each replaced document and drops exact duplicate refreshed edges. Graphify's cache validation, source manifest, detector coverage, and atomic publish still decide whether a shard can become current. The refresh path disables model-based community naming.

The fallback caps each document at 4 MiB, a refresh at 64 documents, and output at 256 nodes per document. It skips script/style/template text and redacts credential-like values in extracted labels. Unsupported, unreadable, unsafe, or heading-free documents remain blocked with a source-specific reason. This keeps `CURRENT` evidence tied to a verifiable extraction rather than a forced timestamp.

## Flow

```mermaid
flowchart TD
    A[User or coordinator runs aec graph sync] --> B[Read authoritative root registry]
    B --> C[Refresh registered roots sequentially]
    C --> D[Stage Graphify native code update in external storage]
    D --> E{Exact current semantic cache available?}
    E -->|yes| F[Reuse Graphify cache entries]
    E -->|no| G[Parse bounded visible document structure locally]
    G --> H[Save and recheck exact-source Graphify cache]
    H --> F
    F --> I[Merge and deduplicate refreshed links]
    I --> I2[Stamp Graphify semantic manifest]
    I2 --> J[Run local coverage detection]
    J --> K[Cluster with model labels disabled]
    K --> L{Hashes, pending state, and coverage complete?}
    L -->|yes| M[Publish shard atomically and retain verified rollback]
    L -->|no| N[Keep active shard and report a bounded blocker]
    O[aec graph status] -. read-only .-> B
```

`aec graph status` reports readiness without mutating a shard. `aec graph sync` is the explicit repair path. The parent index records membership only; semantic links between different project shards still need their own verified provenance. No provider, model, skill payload, project source file, Git commit, or remote branch is changed by this flow.

## Root cause found

Graphify's native `update` intentionally refreshes code and leaves changed document semantics to a separate extraction step. AEC previously accepted only exact-current semantic cache hits, so a document cache miss prevented publishing an otherwise successful code refresh. The local fallback closed that gap. Graphify serialization also drops internal edge-origin tags; AEC's old source-location heuristic could mistake an old document edge for an AST edge and keep a duplicate. Refresh now replaces all old links from the changed semantic document and deduplicates exact new edges. The first live run caught a missing `save_semantic_cache` import in the new subprocess branch; the import was corrected and the real `interview_helper` refresh published with no pending indexed or semantic sources.

## Verification

The focused Graphify registry tests passed 107/107 and the full local AEC suite passed 581/581. The all-root status, focused query evidence, final Graphify hashes, storage, and exact pending counts are recorded in [VERIFICATION_RECORD.md](../VERIFICATION_RECORD.md). Hosted CI has not run for this uncommitted update.

## Git and rights boundary

Work remains on `testing-ai`. No commit, push, merge, or license change was performed. The deterministic parser is AEC-authored code and does not bundle or copy the external Graphify skill or its source.
