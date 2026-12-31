# Portable skill-inventory benchmark assertion

- **Date:** 2026-12-31
- **Branch:** `testing-ai`; predecessor candidate `25ae887342b84ab854e5b2ca147d9c2d1f896ef2`
- **Problem:** Hosted CI ran the full 678-test suite on a clean source checkout. Both push run [#24](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52927608680) and pull-request run [#25](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52927612792) failed all nine jobs because a unit test hard-coded `catalog_skill_count == 38`. The developer workspace exposed 38 skills; the clean checkout exposed the 16 AEC skill files shipped under `skills/`.
- **Correction:** The benchmark still measures the actual discovered catalog. Its unit test now requires that the discovered catalog include every repository-shipped AEC skill, while allowing optional client/external skills to vary by host. No runtime route policy or skill payload changed.
- **Focused QA:** `tests.test_skill_routing_benchmark` passed 14/14 after the membership assertion was added (AEC run `c7aea946864f4dc88cd8edb2f44a9aae`). The target regression also passed 1/1 with an empty temporary `HOME`. The corrected full suite passed 678/678 in AEC run `b089e13f8e914a2fa9ea9da928f4cd86` (164.559 seconds, exit 0); final Graphify and follow-up Hosted CI are reported in [VERIFICATION_RECORD.md](../VERIFICATION_RECORD.md) and the live [PR #3](https://github.com/fipoo/agent-ecosystem-core/pull/3).
- **Graphify:** The final AEC state, hash, and focused query are in the verification record after the affected-source refresh.
- **Rights:** `NO_NEW_COMPONENTS`; the change adds no skill body or dependency. Client/external skill files remain outside AEC.
- **Mermaid:** The runtime routing flow is unchanged. This regression is about which catalog-size invariant a portable test asserts.

```mermaid
flowchart LR
    A["AEC skill files shipped in repository"] --> C["Discover the current skill catalog"]
    C --> M["Evaluate labeled routing cases"]
    M --> V["Assert the shipped AEC skill floor and measured route outcomes"]
    E["Optional client and third-party skills"] -. "availability varies by host" .-> C
```
