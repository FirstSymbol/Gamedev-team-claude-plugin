# Global studio lessons (git-synced)

Curated global lessons of the studio team, one table per role. The live store is
`~/.claude/studio/lessons/`; this folder is its backup in git.

- New machine / teammate: `python plugins/studio/skills/team-protocol/scripts/lessons.py import lessons`
- Back up after work: `python plugins/studio/skills/team-protocol/scripts/lessons.py export lessons`
- `/studio:retro` in this repo imports, curates and exports (`--replace`) automatically.
- The harvest index (`~/.claude/studio/lessons/_harvested.md`: source-project rows already
  processed by a retro) is local and not kept in git; copy it by hand with
  `export/import --with-index` if needed.
