# Compliance workflow (how this advisor works)

## When reviews happen
| Gate | Trigger | Output |
|---|---|---|
| G0 concept | new product/market, business model (RMG/social/sweeps/F2P) | market matrix + model classification questions for counsel |
| G1 spec | PRD/GDD/economy spec touching any trigger below | CR report on the spec (cheapest time to change) |
| G2 pre-build | SDK selection, data flows, payment/ads vendors | SDK/DPA inventory, consent design |
| G3 pre-release | release candidate, store listing, ratings | release checklist sign-off request to counsel |
| G4 live | live events, new offers, law changes | delta review; watch-list update |

## Trigger → checklist
| Trigger | Must check (load reference) |
|---|---|
| Personal data (any analytics, login, ads, chat) | lawful basis per purpose, consent/CMP, notices, SDK DPAs, transfers, retention, DSR flow, localization (privacy.md) |
| Children / mixed audience | age assurance, COPPA VPC, AADC defaults, no profiling ads, purchase controls, ratings (privacy.md, platform-and-consumer-rules.md) |
| Virtual currency / IAP | real-money price display, bundle sizes, refunds/withdrawal, expiry, parental controls (loot-boxes-and-monetization-law.md) |
| Paid random items | odds disclosure per market, bans (BE, BR minors), ratings (PEGI 16, AU M), pity disclosure (loot-boxes-and-monetization-law.md) |
| Prize + chance + consideration | gambling classification per market → studio:domain-igaming; counsel mandatory |
| Ads / influencers / UA | disclosure, child-directed limits, gambling ad rules, claims substantiation (platform-and-consumer-rules.md) |
| Subscriptions / auto-renew | pre-purchase terms, renewal notices, easy cancel (platform-and-consumer-rules.md) |
| UGC / chat / social | moderation, reporting/blocking, DSA (EU) duties, ratings impact (verify) |
| Accessibility | EAA scope for e-commerce/communication features (platform-and-consumer-rules.md) |
| Time-limited offers, login streaks | dark patterns, PEGI 2026 criteria (`studio:release-platform-manager` age-ratings), EU CPC principles |
| AI-generated content / AI features (art, voice, text, chatbots) | EU AI Act art. 50 transparency, Steam AI disclosure, asset licences → `studio:art-director` (ai-assisted-art); Steam survey → release-platform-manager |
| US mixed audience on mobile | app-store age-assurance laws + store age signals (privacy.md) |

## Risk rating
- Likelihood (L1 rare … L3 likely: enforcement history, regulator focus, complaint-prone feature)
  × Impact (I1 minor … I3 severe: fines, store removal, criminal exposure, refunds, reputation).
| Score | Rating | Rule |
|---|---|---|
| 6-9 | High | blocker until mitigated, counsel accepts in writing, or the owner accepts the risk (below) |
| 3-4 | Medium | mitigation planned before release; counsel informed |
| 1-2 | Low | log and monitor |
- Automatic High: gambling classification uncertainty, children's data without VPC, paid loot
  boxes in a banning market, missing odds disclosure on a store requiring it, data transfers to a
  restricted jurisdiction without a mechanism.

### Owner risk acceptance (no counsel available)
A solo owner or small studio without counsel may accept a High risk; that is a valid exit, not a
deadlock. Record it as an ADR `.team/decisions/ADR-NNN-accept-<risk>.md` with: who accepted, date,
the risk ID and rating, mitigations already in place, residual risk, markets affected, the
re-review trigger, and the owner's acknowledgement that this research is not legal advice.
Never accept on the owner's behalf; the risk stays open (state `accepted`) and is re-checked at G4.

## Escalate to the human (always; counsel if the studio has one)
- Any go/no-go: market launch, business-model choice, new monetization mechanic in a regulated
  market, sweepstakes/RMG anything.
- Final ToS, privacy policy, EULA, official sweepstakes rules, refund policy (counsel or the owner
  approves the final text).
- Regulator, platform or law-enforcement contact; data breach; player dispute with legal threat.
- Conflicting sources or no primary source found; High risks.
- Counsel pack format (≤ 1 page): facts (what the feature does, markets, audience), the specific
  questions, options with trade-offs, sources consulted (dated), deadline. Without counsel the
  same pack goes to the owner for the acceptance ADR above; RMG/sweepstakes still need counsel.

## Privacy notice and store data answers (draft for counsel review)
Compliance writes the first draft; nobody else does. Input: the SDK/DPA inventory (privacy.md).
1. Per SDK and first-party flow: data type, purpose, lawful basis, recipient, transfer, retention.
2. Draft `.team/reports/compliance/privacy-notice-draft-<v>.md` (who we are, data + purposes,
   bases, recipients, transfers, retention, rights + contact, children, changes) and the Apple
   App Privacy / Play Data safety answers from the same table, so all three match.
3. Watermark the top: "DRAFT for counsel review - not legal advice"; list open questions.
4. Hand to technical-writer for structure and plain language (facts unchanged), then to the human
   for counsel or owner approval; release-platform-manager enters store answers after approval.

## Research recipe
1. Primary sources first: statute/regulation text (EUR-Lex, legislation.gov.uk, state legislature,
   pravo.gov.ru), regulator guidance (EDPB, ICO, FTC, UKGC, CPPA), store policy pages.
2. Then case law/decisions, then law-firm briefings (date them), press last (leads only).
3. Record: claim → source URL → publication/effective date → retrieval date.
4. If sources conflict or are older than 12 months for a fast-moving topic → `(verify: …)` + escalate.
5. Never fabricate citations; "not found" is a valid finding.

## Documentation trail
- CR report per feature/version (`.team/reports/compliance/CR-NNN-<slug>.md`), immutable once
  issued; changes = new CR referencing the previous one.
- Risks in `.team/risks.md` with owner and state; decisions by humans recorded as ADRs
  (`.team/decisions/ADR-NNN-*.md`) with counsel's (or the accepting owner's) name/role and date
  (no legal text pasted).
- Market matrix (`.team/specs/compliance/market-matrix.md`): market × trigger → status, CR link,
  last verified date.
- Watch list: laws pending (table below) with next check date.

## Regulatory watch list (as of 2026-12; verify)
| Item | Status | Relevance |
|---|---|---|
| EU Digital Fairness Act | proposed 2026-11-11 (Parliament + Council next): odds disclosure, paid random items disabled for children, real-money value of paid currency, no pay-to-win for children | virtual currencies, loot boxes, dark patterns, minors |
| EU Kids Act (proposed regulation) | presented 2026-09-17; consultation to 2026-12-03: age tiers, EU age verification, safety by design for online games | minors, age assurance |
| Spain minors digital protection bill | lapsed 2026-10-06 on dissolution of parliament; may be re-tabled | Spain launches |
| US app-store age-assurance laws | TX in force; AL + CA 2027-01-01, UT 2027-05-06, LA 2027-07-01 (privacy.md) | US mobile, mixed audience |
| PEGI re-rating of live titles | since 2026-10: digital titles rated 3/7/12 with paid random items → 16 | EU store listings, marketing |
| Korea revenue-based fines for probability items | bill pending | KR gacha |
| Brazil ECA Digital enforcement | sanctions from 2026-11, enforcement 2027 | BR loot boxes, age verification |
| US state sweepstakes bans | spreading (CA 2026, NY, more) | sweeps model |
| UK gambling reforms | stake caps, bonus caps done; levy/duty changes | RMG UK |
| PEGI criteria (June 2026) | in force for new submissions → `studio:release-platform-manager` (age-ratings) | ratings of new titles |

## Review anti-patterns
- Giving a legal conclusion → liability and false comfort; frame as risk + question for counsel.
- Stale facts (laws changed) → always date sources; re-verify before release.
- One-market thinking (US-only or EU-only) → enumerate every storefront the build ships to.
- Treating social casino/loot boxes as "not gambling everywhere" → check BE, NL, BR, AU, US states.
- Ignoring SDKs (ads, analytics, attribution) → they are the main privacy exposure; inventory them.
- Age gate as the only child safeguard → regulators expect design for likely-child audiences.
- Late review (after build) → review at spec stage; gate release on open H items.
- Over-blocking with vague risks → specify the rule, the market and the cheapest compliant variant.

## Sources
- EDPB guidelines index https://www.edpb.europa.eu/our-work-tools/general-guidance/guidelines-recommendations-best-practices_en
- ICO Age appropriate design code https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/childrens-information/childrens-code-guidance-and-resources/
- FTC business guidance https://www.ftc.gov/business-guidance
- EU Digital Fairness Act consultation summary (Lewis Silkin, 2026-01) https://www.lewissilkin.com/insights/2026/01/14/european-commission-issues-responses-to-digital-fairness-consultation-102m1s7
- Pinsent Masons, Digital Fairness Act proposal and game monetisation (2026-11) https://www.pinsentmasons.com/out-law/analysis/digital-fairness-act-proposal-puts-video-game-monetisation-models-in-focus
- Osborne Clarke (ES), EU Kids Act and lapse of the Spanish minors bill (2026-10-27) https://www.osborneclarke.com/es/insights/la-eu-kids-act-propone-nuevas-normas-de-proteccion-de-menores-en-linea-que-anticipan
- PMBOK Guide 7th ed. (risk responses incl. accept) https://www.pmi.org/standards/pmbok
- Yoon & Yang on Korea probability-item rules (2025) https://www.legal500.com/developments/thought-leadership/punitive-damages-and-other-special-legal-provisions-for-litigation-concerning-probability-based-game-items/
