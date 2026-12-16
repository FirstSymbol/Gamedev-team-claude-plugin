# Gacha and random rewards (practitioner reference)
Legal content here is informational — every paid random mechanic goes to compliance-advisor;
market go/no-go "needs human legal review".

## Loot table structure
- Two-stage roll: rarity tier (weights) → item within tier (weights, often uniform). Publish both
  stages or the resulting per-item rate.
- Featured/rate-up: featured share f of the top tier (e.g. 50%) with a guarantee after a miss.
- Multi-pull guarantees: "10-pull ≥ 1 SR+" — changes effective rates; disclose consolidated rates.
- Duplicate handling: convert dupes to shards/currency (fixed rate) so no pull is worthless;
  or exclude owned items (changes odds dynamically — disclose rule).
- Weights live in server config with version + effective dates; rolls happen on the server with a
  CSPRNG; client only animates the result.

## Probability toolkit
| Question | Formula | p = 1% example |
|---|---|---|
| P(at least one in n pulls) | 1 - (1-p)^n | n=100 → 63.4% |
| Pulls for confidence t | n = ln(1-t) / ln(1-p) | 50%: 69, 90%: 230, 99%: 459 |
| Expected pulls (no pity) | 1/p | 100 |
| Collect all m equal items | m·H_m (H_m = Σ 1/k) | m=10 → 29.3 rolls of the tier |
| Expected cost | E[pulls] × price per pull | report mean, p90, p99 |
- Players feel the p90/p99 tail, not the mean: a 1% item leaves 1 in 10 players at 230+ pulls
  without pity. Design pity from the tail.

## Pity systems
| Type | Mechanic | Effect |
|---|---|---|
| Hard pity | guaranteed top item at pull N | caps worst case at N × price |
| Soft pity | rate ramps after pull K (e.g. +6%/pull) | most hits cluster before N; raises consolidated rate |
| 50/50 + guarantee | top item is featured with prob f; if not, next top is featured | E[tops per featured] = 2 - f (with f = 0.5 → 1.5) |
| Spark / exchange | each pull gives points; X points buy any featured item | deterministic cap; easy to explain and disclose |
| Carry-over | pity counter persists across banners | fairness; must be disclosed either way |
| Bad-luck protection (drops) | rate increases per failed kill/open | earned loot, PvE drop tables |
- Disclose base rate, consolidated rate (incl. pity), pity thresholds and carry-over rules.

## Runnable example: exact pity distribution and expected cost
```python
# Pity gacha: exact distribution of pulls-to-top-rarity + expected cost. Stdlib only.
def rate(k, base=0.006, soft=74, step=0.06, hard=90):   # P(top) on pull k since last top
    return 1.0 if k >= hard else min(1.0, base + max(0, k - soft + 1) * step)
def pulls_distribution(**kw):
    surv, dist, k = 1.0, [], 0
    while surv > 1e-12:
        k += 1; p = rate(k, **kw); dist.append(surv * p); surv *= 1 - p
    return dist                                    # dist[k-1] = P(first top on pull k)
def percentile(dist, t):
    acc = 0.0
    for i, q in enumerate(dist):
        acc += q
        if acc >= t: return i + 1
def summary(dist, price_per_pull, featured_share=0.5, guarantee=True):
    e = sum((i + 1) * q for i, q in enumerate(dist))
    # 50/50 with guarantee after a loss: expected tops per featured = 0.5*1 + 0.5*2 = 1.5
    tops = (2 - featured_share) if guarantee else 1 / featured_share
    return {"E_pulls_top": round(e, 1), "consolidated_rate": f"{1/e:.2%}",
            "p50/p90/p99": [percentile(dist, t) for t in (0.5, 0.9, 0.99)],
            "E_pulls_featured": round(e * tops, 1), "E_cost_featured": round(e * tops * price_per_pull, 2)}
if __name__ == "__main__":
    print(summary(pulls_distribution(), price_per_pull=2.0))             # soft pity 74+, hard 90
    print(summary(pulls_distribution(soft=10**9), price_per_pull=2.0))   # hard pity only
```
- Output: base 0.6% + soft pity from 74 + hard 90 → E = 62.3 pulls, consolidated 1.61%,
  p50/p90/p99 = 76/80/83, featured E = 93.4 pulls ≈ USD 187 at USD 2/pull. Hard pity only →
  E = 69.7, p50 = 90 (most players hit the cap). Shows why soft pity "feels" generous.
- Validate the live implementation: sample ≥ 10^6 server rolls in a test environment and run a
  chi-square goodness-of-fit per tier against configured weights (qa-engineer).

## Expected cost rules of thumb
- Publish the expected cost to obtain a specific featured item internally for every banner;
  compare with the JOGA (Japan) guideline: estimated amount for any rare item ≤ JPY 50,000, or
  ≤ 100x the price of one pull — otherwise display the estimate on the gacha page.
- Report p99 cost; if p99 > a sane monthly cap for your audience, add pity/spark.
- Paid-currency gacha priced in premium currency: also show real-money equivalent per pull
  (EU CPC 2025 principles; see monetization-models.md).

## Rules → design consequences (law and status by market: `studio:compliance-advisor` (loot-box law))
Which markets require, ban or are drafting what is owned by compliance-advisor; age ratings by
`studio:release-platform-manager` (age-ratings). Build so each market can be switched by config.
| Rule family (examples) | Design consequence |
|---|---|
| Odds before purchase (Apple 3.1.1; Google Play payments policy; KR and CN statutes) | per-item or tier + item odds incl. pity, one tap from the buy button, localized; KR also in ads/site |
| Enforcement relies on records (KR punitive damages, CN) | server log of every paid roll (design rules below) |
| No paid random items for minors (BR ECA Digital; FTC/HoYoverse under-16 consent; EU DFA proposal Art. 15(3), see ethical-monetization.md) | config flag per market: paid random rewards off for minors and unknown age; earned or direct-purchase path to the same content; loot-box-free variant possible |
| Gambling classification risk (e.g. BE) | disable paid random rewards per country without breaking progression; no cash-out or trading of results |
| Complete-a-set gacha ban (JP kompu gacha) | never reward completing a set of gacha-only items |
| Cost transparency (JOGA; EU CPC 2025; DFA proposal Art. 14) | expected cost per featured item; real-money price per pull |
| Opt-out for all players (DFA proposal Art. 15(2)) | a settings toggle that disables paid random rewards |
| PEGI 16 for paid random items; PEGI re-rates existing digital titles (from 2026-10) | adding paid random items to a live game moves it to a 16+ audience: check pillars and target age first; detail `studio:release-platform-manager` (age-ratings) (as of 2026-12; verify: pegi.info news) |

## Design rules (safe defaults)
- Show odds in-flow at the point of purchase (one tap max), in the player's language, per item
  or per tier + per item within tier; include pity rules. Studies found most Chinese titles used
  less prominent formats (Xiao 2024) — prominence matters to regulators.
- Offer a direct-purchase path for featured content where markets require/encourage it.
- Age-gate paid random rewards (16+/18+ per market); disable for declared minors where required.
- Never alter odds per player silently (no "dynamic odds" based on spend); any segmentation of
  rates must be disclosed and legally reviewed.
- Neutral reveal animations; no near-miss teasing; allow skip.
- Log every paid roll server-side: player, banner/version, pity counter, RNG draw, result, price
  — retain for audits and disputes (Korea/China enforcement relies on records).
- Changing rates mid-banner = disclosed patch note + compensation policy.

## Sources
- Apple App Review Guidelines 3.1.1 https://developer.apple.com/app-store/review/guidelines/
- Google Play Payments policy https://support.google.com/googleplay/android-developer/answer/9858738
- JOGA declaration 2024 (paid gacha guideline, JPY 50,000 / 100x) https://japanonlinegame.org/wp-content/uploads/2024/06/JOGA_declaration_2024.pdf
- Leon Y. Xiao et al., "Gaming the system: suboptimal compliance with loot box probability disclosure regulations in China" (Behavioural Public Policy, 2024) https://durham-repository.worktribe.com/output/1238986/gaming-the-system-suboptimal-compliance-with-loot-box-probability-disclosure-regulations-in-china
- FTC business blog, HoYoverse settlement (2025-01) https://ftc.gov/business-guidance/blog/2025/01/level-tips-businesses-ftcs-settlement-genshin-impact-developer-hoyoverse
- PEGI, "PEGI updates age ratings of existing games with paid random items" (2026-10-06) https://pegi.info/news/pegi-updates-age-ratings-existing-games-paid-random-items
- European Commission, Digital Fairness Act proposal COM(2026) 1100 (2026-11-11), Art. 14-16 https://commission.europa.eu/document/download/0575d59f-554f-4a9e-b54b-e6b717175809_en?filename=Proposal+for+a+Digital+Fairness+Act_0.pdf
