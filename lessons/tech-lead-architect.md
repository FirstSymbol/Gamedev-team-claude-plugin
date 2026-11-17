# Lessons: tech-lead-architect
| ID | Date | Sev | Tags | Rule | Evidence | Hits |
|---|---|---|---|---|---|---|
| G-299 | 2026-11-18 | S2 | audio,latency,nfr,adr | Set audio-path latency budgets only after accounting for the engine DSP block size and callback burst gap (latency >= gap + one block); name the DSP config in the criterion. | src: p:18488f2c32d61514:L-196; a 40 ms criterion failed at a 1024-sample DSP block (p99 50.7 ms) and passed only at 512 | 1 |
| G-300 | 2026-11-18 | S3 | coordination,core-types,merge | Land a shared core-type addition once (one branch, merged first) and point parallel branches at it; never let parallel branches each invent its own shape. | src: p:18488f2c32d61514:L-478; two branches added the same state-machine member with different APIs: a 4-file conflict | 1 |
