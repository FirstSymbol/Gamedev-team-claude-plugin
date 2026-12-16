# Sinks, feedback patterns and live economy health

## Sink catalogue (Lehdonvirta, GDC 2014; ratings below are practitioner judgement)
Judge every sink on three axes: **adjustability** (can live ops tune it without a patch),
**acceptance** (do players feel it is fair), **distributional effect** (regressive = hits poor
players hardest, neutral, progressive = scales with wealth).
| Sink | Kind | Adjust | Accept | Distribution | Game example |
|---|---|---|---|---|---|
| Payments for items/services | currency | high | high (player chooses) | neutral | NPC shop, fast travel, respec |
| Transaction tax | currency | high | medium | progressive with volume | auction-house cut, listing fee |
| Time-based fee | currency | high | low | regressive if flat | rent, guild upkeep, storage |
| Demurrage | currency | high | low (feels like loss) | progressive | balance above cap decays |
| Using up | item | high | high | neutral | consumables, ammo, crafting inputs |
| Wearing out | item | high | low-medium | regressive for poor players | durability and repair |
| Obsolescence | item | needs content | medium | neutral | new gear tier, new set bonuses |
| Limited inventory | item | medium | low | regressive | bag slots force selling or salvage |
| Buy-back | item | high | high | neutral | NPC buys items below sell price |
| Recycling | item | high | high | neutral | salvage into parts at < 100% value |
| Item transformation | item | high | high | neutral | upgrade or fuse consumes inputs |
| Expiration | both | high | low unless announced | neutral | event currency converts at season end |
| Maintenance fee | both | high | low | regressive if flat | upkeep per owned building or ship |
| Account abandonment | both | none | n/a | n/a | dormant balances leave circulation |
| Redemption | both | medium | high | progressive | spend wealth on cosmetics, charity, external perks |
- Underused per the talk: soft obsolescence, demurrage, redemption for external benefits.
- Prefer high-acceptance sinks players choose (payments, transformation, recycling); add
  low-acceptance ones only with a visible reason and announcement.
- Flat fees are regressive: index them to wealth or level, or exempt new players.
- Never put a real-money item behind a low-acceptance sink (e.g. paid durability) - it reads
  as "pay to keep what you bought" (see monetization-models.md dark patterns).

## Outflow estimate before simulating (Lehdonvirta 2014 table method)
| Sink | Effect per unit | Driver | Expected per player-week | Outflow/week |
|---|---|---|---|---|
| AH tax | 5 coins per sale | sales | 10 | 50 |
| Mount | 1,200 coins | purchase | 1 (once) | 1,200 |
| Total | | | | 1,250 |
- Build the same table for faucets per archetype; ratio = outflow / inflow per week.
- One-off sinks (mount) vanish after purchase: plot week 1 vs week 8 separately.
- Then move the table into the Monte Carlo model (economy-design.md) for distributions.

## Price in player time (Wiserax 2024)
- Convert every price to hours of play for the target archetype: `hours = price / earn_rate`.
  Example: 1,000-coin sword at 100 coins/h = 10 h; check it against how long the sword stays
  relevant.
- Split resources into critical (speed progress: cap and gate them) and non-critical
  (cosmetics, decoration: may be generous).
- Value items with a cost curve (method: `studio:game-designer` (balancing)); then
  `price = benefit points × currency per point`.

## Power creep rule (single source for the pack; game-designer links here)
- Why it happens: items never land exactly on the curve; players adopt the above-curve ones,
  so the effective power level rises with every release (Schreiber 2010, L3).
- Each content drop: re-fit the cost curve to the best items in active use (top pick/usage
  rate from telemetry), not to the launch curve - new items on the old curve go unused.
- Set a power-creep budget per season (e.g. best-in-slot power or TTK shift <= a few % per
  season - practitioner heuristic, tune per game) and record actual vs budget each season.
- Keep the climb slow and never use it as a sales lever ("buy or leave"); make new items
  worth having for new play, not only raw power.
- When unsure, ship slightly weak - an overpowered item drains every alternative of value;
  buff later is cheaper than nerf (nerfs of paid items need compensation).

## Feedback patterns (Dormans 2012; Adams & Dormans 2012, Appendix B pattern library)
Names below match the book's library (checked 2026-11); the rest of it: Engine Building,
Escalating Complexity, Arms Race, Playing Style Reinforcement, Multiple Feedback, Trade,
Worker Placement, Slow Cycle.
| Pattern | Structure | Live symptom | Remedy |
|---|---|---|---|
| Static engine | fixed income, independent of state | linear balance growth; flat motivation | add goals that scale |
| Dynamic engine | income reinvested to raise income (positive loop) | exponential hoards, leader runaway | pair with dynamic friction or a reset (prestige) |
| Converter engine | A → B → A loop | infinite-money exploit if loop gain > 1 | product of rates around any cycle < 1 |
| Static friction | fixed drain | early players broke, late players ignore it | index to level or wealth |
| Dynamic friction | drain scales with power/production | growth stalls at a soft cap | tune the scaling exponent |
| Stopping mechanism | each repeat yields less | farming one spot stops paying | diminishing returns per action per day |
| Attrition | players destroy each other's resources | PvP loss as main sink | protect new players |
| Escalating challenge | difficulty rises with progress | spend spikes at walls | check walls vs non-payer time-to-goal |
- Converter rule: for every cycle of converters, traders and NPC buy/sell pairs, multiply the
  rates; any product ≥ 1 is a money printer. Check every new exchange or crafting recipe.
- NPC vendors: NPC buy price sets a floor (faucet), NPC sell price sets a ceiling (sink);
  keep the spread. Infinite NPC supply at a fixed price below player value kills player trade.

## Player markets (Lehdonvirta 2013; Schreiber 2010, L10)
| Market | Good for | Watch |
|---|---|---|
| NPC vendor | price anchors, guaranteed sinks | ceilings/floors freeze player prices |
| Auction house | price discovery, tax sink | bots, sniping; format shapes behaviour |
| Direct trade | social play, gifting | fraud, RMT laundering (security-engineer) |
| Real-money market | monetizing trade (regulated risk) | gambling/consumer law → compliance-advisor |
- Few players per market → volatile prices; merge shards/regions or add NPC liquidity.
- Real-money trading: decide early - ban, tolerate, or formalize; it changes support load,
  balance and legal status (Schreiber L10).

## Live health dashboard (indicators in the EVE Online Monthly Economic Report)
| Indicator | Definition (standard econ) | Read |
|---|---|---|
| Money supply M | sum of balances of active accounts (dormant tracked apart) | trend vs active users |
| Faucets / sinks by category | created and destroyed per source and sink, per period | top 3 each; net flow |
| Money velocity V | transaction value in period / M | falling V + rising M = hoarding |
| Price index | basket of key goods vs base period | player-market inflation |
| Production vs destruction | value made vs value destroyed (items) | item inflation if gap grows |
| Days of currency on hand | balance / average daily spend (Unity 2026) | > target = sinks not biting |
| Concentration | top 1% share or Gini of balances | whales, bots, exploits |
- Rough identity M·V ≈ P·T: if M rises while transactions T stay flat, prices P in player
  markets rise. Confirm with the price index; never infer from M alone.
- Segment by archetype and day-since-install (economy-design.md); review monthly, alert daily.
- Hourly "wage" check (Castronova 2001: EverQuest ~USD 3.42/h from RMT prices): value of an
  hour's loot at RMT rates; a high value predicts bots and farmers - tighten trade or caps.

## Beginner mistakes (checklist for every review)
- [ ] Faucets added per feature with no owner of the total; sum all faucets per archetype-day.
- [ ] Optional, unattractive sinks: currency piles up (Wiserax 2024: fixed by adding upgrades
      and events). Sinks must be things players want.
- [ ] Rare items drop too often; set drop rate from target supply per week, not from feel.
- [ ] Balancing on averages; report p50/p90/p99 per archetype.
- [ ] "Set and forget": no dashboard or tuning knobs after launch (Machinations 2021).
- [ ] Top rewards reachable only by paying → pay-to-win reputation (Machinations 2021).
- [ ] Goals set without the non-payer path in days.
- [ ] Converter loop with gain ≥ 1 or NPC spread inverted (buy > sell).
- [ ] Inflation fixed by devaluing purchased currency instead of new sinks for new content.
- [ ] Offers priced by a model without floor rules (Wiserax 2024 reports a 30% revenue drop
      from under-priced hard-to-get items; self-reported).

## Sources
- Lehdonvirta, "Economic Balancing and Improved Monetization Through Clever Sink Design", GDC 2014 https://www.gdcvault.com/play/1020085/contactUs ; slides https://www.slideshare.net/vlehdonv/economic-balancing-and-improved-monetization-through-clever-sink-design-gdc-2014-f2p-summit
- Lehdonvirta, "Designing Virtual Markets for Fun and Profit", GDC 2013 https://gdcvault.com/play/1017893/Designing-Virtual-Markets-for-Fun
- Dormans, "Engineering Emergence" (2012) https://eprints.illc.uva.nl/id/eprint/2118/ ; Adams & Dormans, "Game Mechanics: Advanced Game Design" (New Riders, 2012), pattern list https://designersnotebook.com/Books/Game_Mechanics/game_mechanics.htm
- Schreiber, "Game Balance Concepts" L3 (2010) https://gamebalanceconcepts.wordpress.com/2010/07/21/level-3-transitive-mechanics-and-cost-curves/ ; L10 https://gamebalanceconcepts.wordpress.com/2010/09/08/level-10-final-boss/
- CCP, EVE Online Monthly Economic Report (2024-11) https://www.eveonline.com/news/view/monthly-economic-report-november-2024
- Unity, game economy design guide (2026-08) https://unity.com/resources/game-economy-design-guide
- Wiserax, economy handbook (Game Developer, 2024-11) https://gamedeveloper.com/production/i-designed-economies-for-150m-games-here-s-my-ultimate-handbook
- Castronova, CESifo WP 618 (2001) https://ideas.repec.org/p/ces/ceswps/_618.html
- Machinations, "What is game economy design" (2021, upd. 2024) https://machinations.io/articles/what-is-game-economy-design
