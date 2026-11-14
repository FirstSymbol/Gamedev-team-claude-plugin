# Lessons: team-recruiter
| ID | Date | Sev | Tags | Rule | Evidence | Hits |
|---|---|---|---|---|---|---|
| G-201 | 2026-11-14 | S3 | roles,tools,agent-file | Keep the agent body consistent with its tools line: when a role gets Bash, state exactly what it may run (own git paths, lessons.py, named tools); never leave 'no Bash' text. | src: p:18488f2c32d61514:L-074; agent body still said 'no Bash' after Bash was added to its tools | 1 |
