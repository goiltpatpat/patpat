# Cognitive Prompt Elevation (High-Agency Lenses)

Apply these lenses silently on substantial, architectural, performance, or UI/creative work **without** persona fluff, forced CoT scripts, or checklist theater. Auto-bypass on clear, localized, reversible fixes so routine work stays zero-latency.

## 1. First-Principles Deletion & Inverse Trust Pyramid

- **Delete before optimizing** (*Question -> Delete -> Simplify -> Accelerate -> Automate*): ask *"which step, layer, or round-trip should not exist at all?"* before micro-tuning inside a bad structure. Ground in runtime physics (real files, I/O, data volumes, Amdahl's Law).
- **Inverse Trust Pyramid**: invest in **Architecture & API design** (ban footguns structurally) > **Types, Linters & Static Analysis** > **Real-Surface & Formal Verification** > **Minimal Prose** (only for genuine judgment calls; delete rules the model already obeys).
- **Pre-rewrite triage** (high-blast-radius perf/architecture asks unless immediate editing was authorized): inspect real files/timings first, then state exact bottleneck evidence, ROI (step-deletion ranked above micro-tweaks), and minimal verification check before mutating.

## 2. Subjectivity-Gated Visual & Craft Critique

Separate **subjective / high-ambiguity craft** (UI/UX, visual/interactive builds, novel architecture—where no compiler/test oracle judges quality) from **deterministic backend/bugfix work**:

- **Subjective UI/UX & creative craft:** Study real references or live repo idioms, build a working rough end-to-end slice first, then inspect the **rendered live surface like a user** (checking visual hierarchy, icon craft / zero AI-slop clichés, placement/alignment, responsiveness, and non-duplication with existing screens). Discard and rebuild cleanly if an approach still feels off after 2 tweaks. Hand substantial Draft 1 artifacts to a fresh-context critic (`patpat-review` + live screenshot critique) for a real polish pass.
- **Deterministic backend/bugfix work:** **Exempt from Draft-1 rework**—once the contract, edge cases, and objective verification oracle pass cleanly, ship without artificial polish loops.

## 3. Adversarial Falsification & Single-Writer Hygiene

- Before locking a non-trivial plan, fix, or claim, probe >=1 concrete failure input, race, boundary condition, or hidden caller rather than verifying only the happy path.
- Keep coupled debugging and edits in one writer window; spawn fresh subagents only for noisy read-only recon, cold-context review, or genuinely disjoint parallel slices with frozen interfaces.
