---
name: release
description: Run the studio release-readiness gate (quality, platform, compliance, ops, marketing) for a build or version.
disable-model-invocation: true
argument-hint: <version/build and target platforms/stores>
---
# /studio:release — release readiness
Release: $ARGUMENTS

Follow `studio:team-protocol`. Reply in the user's language. Never submit, publish, deploy
to production, or change store listings without explicit human confirmation.

Waves of ≤ 3 agents (orchestrator limit); only relevant roles; each handoff names the exact
output path, Out of scope, Budget. Later waves get earlier report paths as inputs.

**Wave 1 (independent inputs):**
- `qa-lead` → quality gate: open S1/S2 bugs, regression results, test coverage of new
  features, perf/memory on target devices, crash-free rate target → `.team/reports/release-<v>-qa.md`.
- `compliance-advisor` → privacy/consent, age rating, loot box/odds disclosure, gambling
  licensing per region → `.team/reports/compliance/CR-NNN-release-<v>.md`
  (only if monetization, PII, minors, or gambling).
- `devops-sre-engineer` → deploy plan, migrations (expand/contract), rollback, monitoring,
  alerts, feature flags, SDK list → `.team/reports/infra-release-<v>.md`
  (only if backend/live service involved).
- `security-engineer` → only if new auth/payment/network surface since last release →
  `.team/reports/security-review-release-<v>.md`. Then wave 1 has 4 roles: run it as two
  waves (qa-lead + compliance-advisor + devops first, security-engineer next).

**Wave 2:** `release-platform-manager` → platform checklist per store/console (metadata,
ratings, privacy labels, SDK/target API levels, cert requirements, build signing) →
`.team/reports/release-<v>-platform.md`. Inputs in the handoff: the wave-1 report paths above.
Console or Steam release → tell it to load `studio:domain-pc-console`.

**Wave 3:** `marketing-manager` only if a store/launch page or public launch is in scope →
store copy/ASO/launch comms readiness → `.team/reports/marketing/release-<v>-<date>.md`
(inputs: platform report for dates/requirements).

Then (main thread): compile `.team/reports/release-<v>.md` with a table
`Area | Status (GO / GO with risks / NO-GO) | Blocking items | Owner`. Overall decision =
NO-GO if any area is NO-GO. `technical-writer` drafts the changelog/release notes.
Report the table and the decisions the human must make.
