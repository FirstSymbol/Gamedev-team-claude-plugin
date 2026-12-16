# Age ratings (checked 2026-12)
Single home for rating criteria (PEGI/ESRB/USK/IARC/Apple/Google); other roles link here. Answer from the
actual build and keep answers consistent across systems. Legal effect per country (and loot box law) →
compliance-advisor; casino math → studio:domain-igaming.

## Which system where
| Channel | System | Cost/process |
|---|---|---|
| IARC storefronts (globalratings.com, 2026-11): Google Play, Microsoft, Nintendo, Sony PlayStation, Epic Games, Meta Horizon, One Store, Pico, Luna, YouTube Playables, Facebook Gaming, Fortnite | IARC questionnaire → ratings for participating authorities (ESRB, PEGI, USK, ClassInd, ACB, GRAC, Taiwan DGSC, Saudi GAMR, Indonesia IGRS) + generic age elsewhere | free, minutes; ratings can be audited/changed post-launch |
| Apple App Store | Apple's own questionnaire (App Store Connect → App Information) → 4+, 9+, 13+, 16+, 18+; regional overlays (Australia, Brazil, Korea) | free; new questionnaire mandatory since 2026-01-31 |
| Physical/boxed console & PC retail | full certificates: ESRB (long form), PEGI, USK, CERO, ACB, etc. | fees, weeks; schedule it (verify: fee schedule and lead time on each board's site at booking) |
| Digital console (PS/Xbox/Switch) | Sony PlayStation, Microsoft, Nintendo are IARC storefronts; CERO (Japan) is not an IARC participant → Japan needs a CERO rating; confirm per platform holder's submission docs | |
| Steam | Content Survey (mature content, AI disclosure) drives Valve's own rating; ratings mandatory in Germany since 2024-11-15 (real USK rating or Valve rating; unrated titles hidden in DE) and required for Indonesia (IGRS or Valve); IARC ratings from other stores must not be entered as USK/IGRS | free |

## Rating scales
| Board | Region | Labels |
|---|---|---|
| ESRB | US/Canada | E, E10+, T, M (17+), AO (18+); descriptors incl. **Simulated Gambling**, **Real Gambling** (AO); interactive elements: In-Game Purchases, **In-Game Purchases (Includes Random Items)** (since 2020), Users Interact, Shares Location, Unrestricted Internet |
| PEGI | Europe (most countries), UK | 3, 7, 12, 16, 18; descriptors: violence, bad language, fear/horror, gambling, sex, drugs, discrimination, in-game purchases, paid random items |
| USK | Germany | 0, 6, 12, 16, 18; since 2023 also weighs online risks (purchases, loot boxes, chat) with additional notices |
| CERO | Japan | A (all), B (12+), C (15+), D (17+), Z (18+, legally restricted) |
| ACB / Classification Board | Australia | G, PG, M, MA15+, R18+, RC (refused) |
| ClassInd | Brazil | L, 10, 12, 14, 16, 18 (Apple shows AL, A6-A18 pictograms) |
| GRAC | Korea | All, 12, 15, 18 (self-rating via IARC/platforms for mobile) |
| Apple | global | 4+, 9+, 13+, 16+, 18+ (12+/17+ removed in 2025) |

## Simulated gambling (social casino, slots, poker without cash-out)
| System | Outcome |
|---|---|
| Apple | infrequent simulated gambling → 13+; frequent → 18+; real gambling → 18+; Australia: any simulated gambling → R18+ regional rating |
| PEGI | simulated casino-style games of chance → PEGI 18 (since 2020); games that prominently reference gambling → PEGI 12; social casino → PEGI 18 under the June 2026 criteria |
| Australia (Classification Board, from 2024-09-22) | simulated gambling → mandatory minimum R18+ (legally adults only); not retroactive for earlier classifications |
| ESRB | "Simulated Gambling" descriptor; rating set by overall content (social casino often T - verify: per-title result of your IARC/ESRB submission vs comparable titles on esrb.org); "Real Gambling" → AO |
| IARC/Google Play | questionnaire asks simulated gambling explicitly; results per region (expect 18 in PEGI/ACB regions) |
| Real-money gambling | outside game ratings: licenses per jurisdiction, store-specific approval (Google RMG program, Apple 5.3.4) |
Practical: a social casino title should plan for 18+ in EU/AU/Apple-frequent, age-gate at 18 in-app where
required, keep marketing assets consistent with 18+ (compliance-advisor confirms per market).

## PEGI 2026 interactive-risk criteria (single home; others link here)
New submissions from June 2026 (as of 2026-12; verify: pegi.info/what-do-the-labels-mean):
| Feature | Minimum PEGI |
|---|---|
| Paid random items (loot boxes, card packs, gacha, prize wheels; bought with money or paid currency) | 16 by default; 18 for social casino |
| Simulated gambling (casino-style games of chance) | 18; games that prominently reference gambling → 12 |
| Time- or quantity-limited purchase offers | 12; 7 if built-in parental controls have spending off by default |
| Play-by-appointment: rewards for returning (dailies, login streaks) | 7 (new descriptor); 12 if players lose rewards/status/progress for not returning |
| NFT / blockchain / crypto purchases | 18 |
| Entirely unrestricted communication (no block/report tools) | 18 |
**Live titles are re-rated too.** Since 2026-10-06 PEGI moves digital-only titles rated PEGI 3, 7 or 12
that sell paid random items to **PEGI 16** with the "Paid random items" descriptor, on every PEGI
storefront (Classic and IARC), rolling out over months. Publishers must update product listings and
future marketing materials. Other live titles are re-rated only when an update changes content.
Actions: check the live PEGI rating per storefront; update store metadata, trailers/key art rating
badges and in-game legal screens; tell marketing-manager and liveops-manager; log a risk.

## Loot boxes / paid random items in other systems
| System | Label / effect |
|---|---|
| ESRB | Interactive Element "In-Game Purchases (Includes Random Items)" - does not change the age rating |
| PEGI | see the PEGI 2026 section above (16, social casino 18; live titles re-rated) |
| Australia (from 2024-09-22) | in-game purchases linked to chance (paid loot boxes) → minimum M |
| Apple | loot boxes → 9+ globally; Australia 16+; Brazil A18; Korea All; odds disclosure mandatory (3.1.1) |
| Google Play | odds disclosure before purchase (Payments policy) |
| Country law | market bans/disclosure duties (BE, BR, KR, CN, JP, ES, EU DFA proposal) → `studio:compliance-advisor` (loot-boxes-and-monetization-law) |
Design impact: the PEGI 2026 rules make F2P mechanics (gacha, streak penalties, FOMO timers, open chat) rating
inputs. Share this section with economy-monetization-designer and liveops-manager before features lock.

## Apple descriptors added 2026-11 (answer by 2027-01-12)
| Descriptor | Global | Brazil | Korea |
|---|---|---|---|
| Shared Location (sharing real-world location with a person/group) | 4+ (no change) | A16 | All |
| Dating and Relationships (real people or a romantic/sexual virtual companion) | 18+ | A18 | 19+ |
Asked on every update submission from 2026-11-16; all apps by 2027-01-12. A lower Brazil rating (e.g.
parent-child location sharing) needs an official MJSP rating (verify: developer.apple.com/news/?id=yxkh08us).

## Questionnaire workflow
1. Inventory content from the build + live-ops roadmap (events add content later): violence, language,
   sexual content, drugs, gambling frequency, purchases (random? time-limited?), return rewards/penalties,
   chat/UGC (block + report?), location sharing, dating/romantic companions, NFTs, unrestricted web, ads.
   Apple: answer the Shared Location and Dating and Relationships descriptors (due 2027-01-12).
2. Answer once in a master sheet `.team/specs/release/ratings-<platform>.md` with rationale per answer.
3. Submit IARC (via the storefront's console), Apple questionnaire, Steam Content Survey from that sheet.
4. Re-run when content changes (new chat feature, gacha, casino mini-game) - ratings can be revised and
   storefronts may remove mis-rated apps.
5. Store results (certificate IDs, rating per region) for marketing assets and in-game legal screens.
6. Live titles: re-check the current rating on each storefront every release (PEGI re-rates live
   titles; IARC audits); a changed rating updates metadata, marketing badges and legal screens.

## Sources
- App Store Connect Help, Age ratings reference https://developer.apple.com/help/app-store-connect/reference/age-ratings
- PEGI, What do the labels mean (checked 2026-12-16) https://pegi.info/what-do-the-labels-mean
- PEGI, Expands age rating criteria with interactive risk categories https://pegi.info/news/pegi-expands-age-rating-criteria-interactive-risk-categories
- PEGI, Updates age ratings of existing games with paid random items (2026-10-06) https://pegi.info/news/pegi-updates-age-ratings-existing-games-paid-random-items
- Apple Developer News, New age rating descriptors (due 2027-01-12) https://developer.apple.com/news/?id=yxkh08us
- Osborne Clarke, Games with loot boxes get 16+ age rating in Europe (2026) https://www.osborneclarke.com/insights/games-loot-boxes-get-16-plus-age-rating-europe-under-pegi-overhaul
- ESRB, In-Game Purchases (Includes Random Items) https://www.esrb.org/ratings-guide/in-game-purchases
- ESRB Ratings guide https://www.esrb.org/ratings-guide/
- IARC participants https://globalratings.com/participants/ ; storefronts https://globalratings.com/storefronts/
- Steamworks, Age ratings mandatory in Germany https://partner.steamgames.com/doc/gettingstarted/contentsurvey/germany ; Indonesia https://partner.steamgames.com/doc/gettingstarted/contentsurvey/indonesia
- Australian Classification, New mandatory minimum classifications for gambling-like content https://classification.gov.au/about-us/media-and-news/news/new-mandatory-minimum-classifications-for-gambling-games-content
- CERO rating system https://www.cero.gr.jp/en/publics/index/17/
- USK https://usk.de/en/
