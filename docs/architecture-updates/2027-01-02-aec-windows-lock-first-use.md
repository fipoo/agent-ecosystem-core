# Windows lock-file first-use race fix — 2027-01-02

## Before

Two threads can open a new, empty lock file at once. The Windows branch checked for an empty file and wrote a NUL byte before locking byte 0. One handle could acquire the byte-range lock between another handle's size check and write, so the write itself could fail with `PermissionError`. Hosted Windows CI surfaced this in the concurrent archive test.

## After

The Windows lock path no longer writes a marker byte. `msvcrt.locking` can lock the one-byte range starting at offset 0 even when the file is empty, so the operating system serializes the contenders without a write race. The file remains empty after use.

```mermaid
flowchart LR
  subgraph Before
    A[Two threads open an empty lock file] --> B[Both observe size zero]
    B --> C[One writes at byte zero]
    C --> D[Another handle locks byte zero]
    D --> E[Concurrent marker write can raise PermissionError]
  end
  subgraph After
    F[Two threads open an empty lock file] --> G[Both request the byte range at offset zero]
    G --> H[Windows serializes lock ownership]
    H --> I[No marker write; lock file stays empty]
  end
```

## Verification

- The focused first-use lock and concurrent archive regressions passed **2/2** (AEC run `e8e1f4bcc4304b899cc5b247904734c5`).
- The full local AEC suite passed **694/694** in **168.660 seconds** (AEC run `52b3a5183c1f496d9cd096867b464f8a`).
- Graphify refresh published the AEC root `READY/CURRENT`, coverage **127 files / 222,760 words**, with no pending sources. A focused English query for `file_lock()` and the Windows lock initialization returned `READY` / grounded `READY` at native budget without truncation after one narrowing recovery. The current graph SHA-256 is recorded in the local `STATUS.md` checkpoint.
- Hosted push run [#45](https://github.com/fipoo/agent-ecosystem-core/actions/runs/53240987661) and pull-request run [#46](https://github.com/fipoo/agent-ecosystem-core/actions/runs/53240992311) tested exact fix head `e4f2c71cd0d5151a1d7de97285a4a173ca5e692a`; all **9/9 required jobs** passed in each workflow, including Windows 2025/Python 3.14. The CI results confirm the earlier race is fixed on this head.
- The existing unrecognized `.aec-staging-test` was preserved. Graphify storage is below the 2 GiB limit; no snapshot was deleted.
