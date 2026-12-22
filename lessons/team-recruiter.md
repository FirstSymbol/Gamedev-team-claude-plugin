# Lessons: team-recruiter
| ID | Date | Sev | Tags | Rule | Evidence | Hits | Harm |
|---|---|---|---|---|---|---|---|
| G-201 | 2026-11-14 | S3 | roles,tools,agent-file | Keep the agent body consistent with its tools line: when a role gets Bash, state exactly what it may run (own git paths, lessons.py, named tools); never leave 'no Bash' text. | src: p:18488f2c32d61514:L-074; agent body still said 'no Bash' after Bash was added to its tools | 1 | 0 |
| G-460 | 2026-12-17 | S3 | skills,budget,training | Before promoting rules into a role agent body, measure char headroom vs the 10,000 cap and plan equal trims in the same rewrite; key learned rules belong in the body, references are read only on demand. | supersedes G-211 (SKILL.md 7000 cap, 2026-11-15 pack training: test tasks applied playbook rules but skipped references); 2026-12-16 role playbooks moved into agent bodies | 1 | 0 |
