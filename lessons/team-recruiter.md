# Lessons: team-recruiter
| ID | Date | Sev | Tags | Rule | Evidence | Hits |
|---|---|---|---|---|---|---|
| G-201 | 2026-11-14 | S3 | roles,tools,agent-file | Keep the agent body consistent with its tools line: when a role gets Bash, state exactly what it may run (own git paths, lessons.py, named tools); never leave 'no Bash' text. | src: p:18488f2c32d61514:L-074; agent body still said 'no Bash' after Bash was added to its tools | 1 |
| G-211 | 2026-11-15 | S3 | skills,budget,training | Before promoting rules into a SKILL.md, measure char headroom vs the 7000 cap and plan equal trims in the same rewrite; key learned rules belong in SKILL.md, references are read only on demand. | 2026-11-15 pack training: SKILL.md files hit 6980-6990 chars; test tasks applied SKILL rules but skipped references | 1 |
