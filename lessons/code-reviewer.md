# Lessons: code-reviewer
| ID | Date | Sev | Tags | Rule | Evidence | Hits |
|---|---|---|---|---|---|---|
| G-081 | 2026-11-11 | S2 | cleanup,shared-dirs | Never bulk-delete in shared scratch/temp dirs; delete only files you created, by exact path recorded when you created them. | a branch review wiped top-level files in a session scratchpad used by other agents | 1 |
| G-301 | 2026-11-18 | S2 | testing,windows,dotnet,mutation | Judge test runs from summary counts (failed N, total vs expected), never the exit code alone; a launcher can return 0 and a host crash shows as a low total. | src: p:18488f2c32d61514:L-166; a mutation pass reported 9 false survivors from exit codes; a crash showed as a low total | 1 |
| G-302 | 2026-11-18 | S2 | review,compile,uncompiled | When reviewing uncompiled C#, list every member access on new or changed types and grep each against its declaring type; reading for logic alone misses missing-member errors. | src: p:18488f2c32d61514:L-640; two review passes approved a call to a member that lived on the wrapped model; the later build failed | 1 |
