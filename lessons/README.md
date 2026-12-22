# Global studio lessons (git-synced)

Curated global lessons of the studio team, one table per role. The live store is
`~/.claude/studio/lessons/`; this folder is its backup in git.

- New machine / teammate: `python plugins/studio/skills/team-protocol/scripts/lessons.py import lessons`
- Back up after work: `python plugins/studio/skills/team-protocol/scripts/lessons.py export lessons`
- `/studio:retro` in this repo imports, curates and exports (`--replace`) automatically.
- Columns: `ID | Date | Sev | Tags | Rule | Evidence | Hits | Harm`. `Hits` counts recurrences
  of the mistake; `Harm` counts votes that the rule itself was wrong or harmful
  (`lessons.py harm . --id <ID> --role <role> --reason "<why>"`, reason goes to Evidence).
  Old 7-column files still parse (Harm 0). `lessons.py prune .` lists deletion candidates
  (Harm ≥ Hits, stale S3 rows with Hits 1, project copies of global rows); the coach deletes
  them row by row with `delete`. Never edit or regenerate these files wholesale.
- The harvest index (`~/.claude/studio/lessons/_harvested.md`: source-project rows already
  processed by a retro) is local and not kept in git; copy it by hand with
  `export/import --with-index` if needed.
