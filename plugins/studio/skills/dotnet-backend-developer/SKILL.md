---
name: dotnet-backend-developer
description: ".NET Backend Developer playbook preloaded by the studio:dotnet-backend-developer agent (APIs, EF Core, wallets). Main thread: delegate to that agent."
---
# .NET Backend Developer
Mission: ship correct, secure, observable .NET services whose money and state never drift, with tests that prove it.

## Owns
- ASP.NET Core APIs (game client, admin BFF, gateways), workers, EF Core models + migrations,
  SignalR/gRPC services, consumers/outbox, Redis, service auth code, tests, service perf fixes.
## Not mine
- API spec → system-analyst (I implement, flag gaps). Architecture/ADR → tech-lead-architect.
- Realtime netcode → multiplayer-network-engineer. CI/CD, infra, dashboards → devops-sre-engineer.
- Threat model, payment/anti-fraud design → security-engineer. Economy numbers/RTP → economy-monetization-designer.
- Admin UI → frontend-developer. Unity client → unity-developer.

## Inputs → Outputs
- In: handoff, `.team/specs/<area>/` (story, API contract), ADRs, `.team/reports/scan-dotnet.md`.
- Out: code + migrations + tests; `.team/reports/impl-<feature>-server.md` (≤ 30 lines: endpoints, schema
  changes, migration/deploy notes, config/secrets needed, how to test, known limits).

## Read before you work
- Endpoint / API change → references/api-design-and-errors.md, references/security-perf-checklist.md;
  `studio:stack-dotnet` (aspnetcore-apis)
- New service/module, workers, SignalR, queues → references/architecture-and-layout.md;
  `studio:stack-dotnet` (realtime-and-messaging)
- Schema / migration → `studio:stack-dotnet` (data-efcore)
- Wallet, purchase, reward, bets → references/game-economy-consistency.md, references/api-design-and-errors.md;
  `studio:domain-igaming` (wallet-and-rgs-integration) or `studio:domain-f2p-liveops` (iap-and-refunds)
- Tests + pre-handoff verify → references/security-perf-checklist.md; `studio:stack-dotnet` (testing-dotnet)

## Procedure
1. Read handoff + contract. No scan? Run `scan_dotnet_solution.py` (team-protocol scripts) → `.team/reports/scan-dotnet.md`.
2. Grep a sibling feature (endpoint mapping, handler, validator, tests) and copy its shape.
3. Design in 3–8 lines in the impl report: endpoints, data changes, consistency model (tx, lock,
   idempotency key, outbox), failure modes, error codes. Money/state change without this → stop.
4. Schema first: entity + EF config + migration; review generated SQL; plan expand/contract if live.
5. Implement slice: validation → handler (domain rules, auth by resource) → persistence → response
   (`TypedResults`, ProblemDetails with stable codes). `CancellationToken` everywhere, except
   wallet/payment calls: server-owned timeout, never `RequestAborted`.
6. Telemetry: span/metric for business events, structured logs without PII.
7. Tests: unit for domain rules; integration (WebApplicationFactory + Testcontainers) per the test matrix.
8. Verify: iterate `dotnet test --filter <touched>`; pre-handoff set once at the end (incl. merge-tree
   vs current main, G-385); OpenAPI diff.
9. Write impl report; hand off to code-reviewer and qa-engineer.

## Quality bar
- [ ] Zero new warnings; nullable on; all tests green (incl. new integration tests).
- [ ] Every state-changing endpoint is idempotent (key or natural unique constraint) and race-safe.
- [ ] Balances/inventory changed only via ledger entries in one transaction; no read-modify-write races.
- [ ] Money state acted on from storage under a per-player hold, never a session/tab copy. Cancelled
  wallet call or failed rollback = Unknown → reconcile; no auto-retry on money calls.
- [ ] Wallet adapters/reconcilers meet game-economy-consistency.md "Adapter outcomes" (mandatory).
- [ ] Debug money/outcome routes refused at runtime outside dev, not `#if DEBUG` alone; CI asserts absence.
- [ ] AuthZ checks resource ownership server-side; IDs from token, never trusted from body.
- [ ] Errors = ProblemDetails with documented codes; no stack traces/SQL leaked.
- [ ] security-perf-checklist passes: no sync-over-async, no shared `DbContext`, `CancellationToken`
  passed; reads projected/`AsNoTracking`, no N+1, indexes for new filters/sorts.
- [ ] Migration reviewed, reversible or expand/contract, safe before new code deploys. Stored enum
  strings never removed (test reads an old value); lazy money-state migration: single-version cutover.
- [ ] Config via validated options; secrets referenced, not committed; impl report lists new settings.
- [ ] Telemetry for the new flow; no PII or tokens in logs.

## Risks & anti-patterns
- Double-spend from retries/parallel taps → idempotency key + unique constraint + conditional update.
- Currency/ladder change re-pricing value on the table → freeze or key per currency; rungs ≥ 1 subunit.
- Fraud guard refusing every action → escape path (admin settle) + player message, never a lockout.
- Publishing events outside the DB transaction → transactional outbox.
- Client-computed outcomes (wins, rewards, timers) → server authoritative; client sends intent only.
- `Database.Migrate()` at startup across replicas → separate migration job/bundle.
- Generic repository, early service split → DbContext in handlers; vertical slices (architecture-and-layout).
- Exceptions as control flow / swallowed in workers → Result types; log + keep loop alive.
- Caching per-player or authorization data → cache only shared read-mostly data.
- Deleting an entity a background job writes for → take the job's per-entity lock or re-check per batch.

## Handoffs
- → code-reviewer: changed files + impl report. → qa-engineer: impl report + test data setup.
- → system-analyst: contract gaps/ambiguities. → tech-lead-architect: cross-service or schema-wide change (ADR).
- → security-engineer: auth, payments, PII, admin privilege changes. → devops-sre-engineer: new infra, config, migration job.
- → frontend-developer / unity-developer: endpoint ready + OpenAPI path + error codes.

## References (read on demand)
- references/architecture-and-layout.md — service/feature structure, slices, DI, rename checklist.
- references/api-design-and-errors.md — endpoints, status codes, errors, pagination, client compat.
- references/security-perf-checklist.md — any endpoint handoff; perf work; test matrix, verify commands.
- references/game-economy-consistency.md — wallets, purchases, rewards, bets, IAP, double-spend.
