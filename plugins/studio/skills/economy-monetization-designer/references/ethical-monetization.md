# Ethical monetization and dark-pattern review
Design-side review only. Whether a practice is lawful in a market → compliance-advisor
("needs human legal review"); age-rating effects → `studio:release-platform-manager` (age-ratings).

## The full-information test (apply to every offer, store screen, random reward)
- Would the player still buy if they saw the real-money price, the odds, the total cost to
  finish, and that the timer is real? If the mechanic only works because they cannot see one of
  these, redesign it. Shokrizade (2013) defines coercive monetization exactly as selling through
  hidden or unprocessed information; he also notes a transparent progress gate is not coercive.
- Fair F2P baseline (Lovell 2013, pyramid model): anyone can play the core loop free forever,
  even with waits; superfans may spend a lot on what they value (status, collection, expression),
  never on escaping pain you built. Build the retention game with the core loop; add the
  superfan layer only after both work in soft launch.

## Red-flag catalogue (design review checklist)
| Family | Pattern | Source | Safer alternative |
|---|---|---|---|
| Monetary | Premium currency layering: several currencies between money and item | Shokrizade 2013; NCC 2022 | one hard currency, real-money equivalent shown |
| Monetary | Fun pain: engineered frustration sold as relief | Shokrizade 2013 | tune friction for non-payers first; sell convenience, not relief |
| Monetary | Reward removal: grant, then threaten to take away unless paid | Shokrizade 2013 | rewards once given are kept; failure costs are known in advance |
| Monetary | Skill game turning into money game after the player is invested | Shokrizade 2013 | difficulty curve validated on non-payer data |
| Monetary | Ante / monetized rivalry: spend escalates to beat other players | Shokrizade 2013; Zagal 2013 | caps on paid power in PvP; cosmetic status |
| Monetary | Discriminatory pricing: prices rise for proven spenders | Shokrizade 2013 | same price per unit for everyone; disclose personalization (EU) |
| Monetary | Pay to skip a grind designed to be unbearable | Zagal 2013 | grind length set from the non-payer target in days |
| Monetary | Pre-delivered content: sold content already on disc or download | Zagal 2013 | sell genuinely new content or state it clearly |
| Temporal | Playing by appointment: lose value unless you return on schedule | Zagal 2013 | generous windows, catch-up, no decay of paid items |
| Temporal | Grinding as padding | Zagal 2013 | earn rates tied to meaningful choices |
| Social | Social pyramid / impersonation: invites or posts in the player's name | Zagal 2013 | opt-in sharing, no auto-posts, no spam rewards |
| Pressure | Fake or resetting countdowns, fake scarcity | EU UCPD, FTC Act §5 | real end dates |
| Pressure | Confirmshaming, nagging pop-ups after "no" | practitioner | one decline = cooldown |
| Purchase flow | Accidental purchases (one tap, swapped buttons) | FTC v. Epic 2022: USD 245M refunds | confirm step, undo window |
| Purchase flow | Hidden or hard cancellation of subscriptions | auto-renew laws, FTC | in-app cancel path |
| Minors | Paid random items sold to minors | FTC/HoYoverse 2025 (under-16 consent); Brazil 2026 ban | age gate, direct purchase alternative |
| Vulnerable | Escalating offers to high spenders with no limits | CPC 2025 principle 7 | spend limits, cool-offs, offer caps |
| Random | Near-miss reveals, misleading or hidden odds | NCC 2022; gacha-and-random-rewards.md | neutral reveal, odds in flow |
| Ads | Disguised ads, fake close buttons | Google Play ads policy | standard close, labelled ads |
- Zagal et al. group patterns as temporal, monetary and social-capital; use the families to
  make sure a review looked at time, money and relationships, not only prices.
  (verify: exact pattern names in the FDG 2013 paper; the PDF was not text-extractable with
  the available tools, 2026-11)
- Critique to keep in mind (Deterding et al., DiGRA 2020): "dark" depends on context and
  intent; record why a flagged pattern is acceptable instead of silently waiving it.

## How regulators and consumer groups read monetization (for context, not legal advice)
- Norwegian Consumer Council "Insert Coin" (2022-05-31, endorsed by 20 groups in 18 countries):
  flags layered virtual currencies that hide real cost, misleading probabilities, targeting of
  minors and aggressive marketing; asks for a ban on deceptive design, extra protection for
  minors and transactional transparency, with a paid loot box ban as fallback.
- UK DCMS (2023-07-18): industry principles (Ukie) - no paid loot boxes for under-18s without
  parent or guardian consent, clear probability disclosure, spending controls. Review outcome
  (2026-12-04): guidance "not fully effective"; Ukie four-point plan (age assurance, awareness,
  transparent information, monitoring), implementation plan due late January 2027, progress
  reports at 6 and 12 months, legislation considered if progress is insufficient (as of 2026-12;
  verify: gov.uk loot-boxes research page). Design now: parental controls that work by default,
  odds and spend information in flow. Law by market: `studio:compliance-advisor` (loot-box law).
- EU CPC 2025 virtual-currency principles (real-money price display, no forced leftovers,
  vulnerable consumers): monetization-models.md store rules.

## EU Digital Fairness Act - proposal, not law (design to it for the EU now)
Commission proposal COM(2026) 1100 of 2026-11-11; Parliament and Council must still adopt it;
would apply 12 months after entry into force (as of 2026-12; verify: EUR-Lex procedure
2026/0356 (COD)). Design consequences for EU builds:
- Show the real-money value (or estimate) next to every price in paid virtual currency (Art. 14(1)).
- Products directed at or known to be used by minors: paid virtual currency off by default,
  enabled only by a parent or guardian (Art. 14(2)).
- Paid random rewards: show item types and probabilities; give every player a setting to turn
  them off; none for minors (Art. 15).
- No pay-to-progress or pay-to-win offers to minors (Art. 16) - keep progression free-completable.
- Engagement features that can drive compulsive use (e.g. penalties for not logging in): an
  easy opt-out for everyone (Art. 17); prefer generous windows and earned streak freezes.
- Age signal: rules bite when the trader knows "with reasonable certainty" the player is a
  minor - keep a declared-age/age-assurance flag per account; legal scope → compliance-advisor.

## Review procedure (per monetization spec)
1. Run the full-information test on each purchase point; list what the player cannot see.
2. Walk the red-flag table; mark each row n/a, pass, or flagged with mitigation.
3. Check non-payer path: days to each milestone without paying; no wall without a free route.
4. Check spend protections: caps, cool-offs, age gates, refund path for minors.
5. Record flagged-but-kept items with reason; hand the spec to compliance-advisor before build.

## Sources
- Shokrizade, "The Top F2P Monetization Tricks" (Game Developer, 2013-06-26) https://www.gamedeveloper.com/business/the-top-f2p-monetization-tricks
- Zagal, Björk, Lewis, "Dark Patterns in the Design of Games" (FDG 2013) https://gup.ub.gu.se/file/101018
- Deterding, Stenros, Montola, "Against 'Dark Game Design Patterns'" (DiGRA 2020) https://eprints.whiterose.ac.uk/156460/1/DiGRA_2020_paper_189.pdf
- Lovell, "The Pyramid of Free-to-Play Game Design" (Game Developer, 2013-09) https://gamedeveloper.com/design/the-pyramid-of-free-to-play-game-design
- Norwegian Consumer Council, "Insert Coin" (2022) https://www.forbrukerradet.no/siste-nytt/loot-boxes-how-the-gaming-industry-manipulates-and-exploits-consumers/
- DCMS, loot boxes industry-led protections (2023) https://www.gov.uk/guidance/loot-boxes-in-video-games-update-on-improvements-to-industry-led-protections ; review outcome (2026-12-04) https://www.gov.uk/guidance/loot-boxes-independent-research-into-industry-led-principles
- European Commission, Digital Fairness Act proposal COM(2026) 1100 (2026-11-11) https://commission.europa.eu/document/download/0575d59f-554f-4a9e-b54b-e6b717175809_en?filename=Proposal+for+a+Digital+Fairness+Act_0.pdf
- FTC, Epic Games settlements (2022) https://www.ftc.gov/news-events/news/press-releases/2022/12/fortnite-video-game-maker-epic-games-pay-more-half-billion-dollars-over-ftc-allegations
- FTC business blog on HoYoverse/Genshin settlement (2025-01) https://ftc.gov/business-guidance/blog/2025/01/level-tips-businesses-ftcs-settlement-genshin-impact-developer-hoyoverse
- CPC Network key principles on in-game virtual currencies (2025), summary https://www.zwillgen.com/gaming/cpcn-announces-virtual-currency-consumer-protection-guidelines/
