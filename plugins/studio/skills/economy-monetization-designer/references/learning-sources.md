# Free learning sources (economy and monetization design)

Checked 2026-11 (URL reachable; free status as shown on the page). Licence "not stated" = free
to read, all rights reserved: cite and paraphrase, never copy blocks. Level: B beginner,
I intermediate, A advanced. Distilled notes live in the files named in "Used in".
Loot box / gambling law is summarized here only as reading; rulings → `studio:compliance-advisor`.

## Economy design and balance
| # | Source | Type / licence | Lvl | What to take | Used in |
|---|---|---|---|---|---|
| 1 | Schreiber, "Game Balance Concepts" (2010) gamebalanceconcepts.wordpress.com, L2, L3, L10 | blog course; not stated | B-I | L2 numeric relationships (linear, triangular, exponential; how chained ones combine); L3 cost-curve method; L10 economies: scarcity, sinks, trading, auctions, real-money trade. | economy-design.md, sinks-and-economy-health.md |
| 2 | Dormans, "Engineering Emergence" (PhD, UvA, 2012) eprints.illc.uva.nl/id/eprint/2118/ | thesis PDF; free download; CC BY-NC 3.0 NL per front matter (verify: record page states no licence; 18 MB PDF not rechecked 2026-11) | A | Internal-economy feedback patterns (engines, friction, escalation, attrition, stopping mechanism) for diagnosing runaway or stalled loops. | sinks-and-economy-health.md |
| 3 | Machinations docs machinations.gitbook.io/docs + "What is game economy design" (2021, upd. 2024) | tool docs + article; free to read; tool has paid plans, free plan via the Academia Program (pricing page, 2026-11) | B | Six node types, resource vs state connections, time steps; simulate before soft launch; economy is a lifetime project. | sinks-and-economy-health.md |
| 4 | Cook, "Value chains" (Lost Garden, 2021) lostgarden.com/2021/12/12/value-chains/ | essay; not stated | I | Every resource must chain to an anchor motivation; keep chains taut (sinks slightly above sources). | economy-design.md |
| 5 | Unity, "How to design a game economy that supports IAP, hybrid, and D2C transactions" (2026-08) unity.com/resources/game-economy-design-guide | vendor web guide; not stated | B | Faucet/sink/converter checklist, 30/60/90-day spreadsheet runs per player type, genre IAP/ad revenue mix, KPI list incl. days-of-currency-on-hand. | monetization-models.md, sinks-and-economy-health.md |
| 6 | Wiserax, "I designed economies for $150M games - here's my ultimate handbook" (Game Developer, 2024-11) gamedeveloper.com/production/i-designed-economies-for-150m-games-here-s-my-ultimate-handbook | article; not stated | B-I | Price everything in player time; resource flowchart vs analytics share; spreadsheet hygiene; mistake list. Revenue figures are self-reported. | sinks-and-economy-health.md |
| 7 | Castronova, "Virtual Worlds: A First-Hand Account of Market and Society on the Cyberian Frontier" (CESifo WP 618, 2001) ideas.repec.org/p/ces/ceswps/_618.html | working paper; free download | I | Measuring a virtual economy with real-economy tools (wage per hour, exchange rate, GNP per capita) from market data. | sinks-and-economy-health.md |
| 8 | CCP, EVE Online Monthly Economic Report (monthly, e.g. 2024-11) eveonline.com/news/view/monthly-economic-report-november-2024 | report + raw data zip; all rights reserved | I-A | Macro dashboard template: sinks/faucets by category, money supply, money velocity, price indices, production vs destruction, regional trade. | sinks-and-economy-health.md |

## Talks (GDC Vault "free content"; slides where public)
| # | Source | Type / licence | Lvl | What to take | Used in |
|---|---|---|---|---|---|
| 9 | Lehdonvirta, "Economic Balancing and Improved Monetization Through Clever Sink Design" (GDC 2014) gdcvault.com/play/1020085 + slides on SlideShare (vlehdonv) | video + slides; free content | I | Catalogue of currency and item sinks; rate each on adjustability, acceptance, distributional effect; tabular weekly-outflow estimate. | sinks-and-economy-health.md |
| 10 | Lehdonvirta, "Designing Virtual Markets for Fun and Profit" (GDC 2013) gdcvault.com/play/1017893 | video; free content | I-A | Item shops vs auction houses vs NPC vendors vs real-money markets: which market structure serves which goal. | sinks-and-economy-health.md |
| 11 | Yemeliantseva, "Macroeconomics of a Game Economy" (GDC 2019) gdcvault.com/play/1026465 | video; free content | I | Macro vocabulary (inflation, money supply) mapped to game systems. | background only |
| 12 | Lovell, "Where the Whales Live: The Pyramid Model of F2P Design" (GDC Next 2013) gdcvault.com/play/1019762 + "The Pyramid of Free-to-Play Game Design" (Game Developer, 2013-09) | video + article; free content / not stated | B | Core loop free forever; retention game built with the core; superfan spend layer added only after both work. | ethical-monetization.md |

## Monetization ethics and regulation summaries
| # | Source | Type / licence | Lvl | What to take | Used in |
|---|---|---|---|---|---|
| 13 | Shokrizade, "The Top F2P Monetization Tricks" (Game Developer, 2013-06) gamedeveloper.com/business/the-top-f2p-monetization-tricks | article; not stated | B | Named coercive techniques (fun pain, reward removal, layered currencies, ante games, discriminatory pricing) as a red-flag list. | ethical-monetization.md |
| 14 | Zagal, Björk, Lewis, "Dark Patterns in the Design of Games" (FDG 2013) gup.ub.gu.se/file/101018 | paper PDF; not stated | B | Temporal, monetary and social-capital dark-pattern families as a review checklist; read with the DiGRA 2020 critique. | ethical-monetization.md |
| 15 | Norwegian Consumer Council, "Insert Coin" (2022-05-31) forbrukerradet.no (loot boxes news page; PDF on storage02.forbrukerradet.no) | report; free | B | How regulators see premium currencies, odds opacity, minors and pressure selling; endorsed by 20 groups in 18 countries. | ethical-monetization.md |
| 16 | DCMS, "Loot boxes in video games: update on improvements to industry-led protections" (2023-07-18) gov.uk | government guidance; Open Government Licence v3.0 | B | UK industry principles: under-18 purchase controls, probability disclosure, spending controls; 12-month adoption review. | ethical-monetization.md; law → compliance-advisor |

## Casino and slot math
| # | Source | Type / licence | Lvl | What to take | Used in |
|---|---|---|---|---|---|
| 17 | GLI standards page gaminglabs.com/gli-standards: GLI-11 v3.0 Gaming Devices (2016), GLI-19 v4.0 Interactive Gaming Systems (2026-11) | standards PDFs; free download; no document-specific terms on the standards page (2026-11) | A | Lab requirements for RTP calculation, RNG, game rules; read the edition your lab certifies against. | casino-math.md |
| 18 | Harrigan & Dixon, "PAR Sheets, probabilities, and slot machine play" (J. Gambling Issues 23, 2009) cdspress.ca PDF | peer-reviewed paper; free to read; licence not stated (DOI 10.4309/jgi.2009.23.5) | I | Real PAR sheets: virtual-reel weighting, near-miss creation, how small wins carry most of the RTP. | casino-math.md |
| 19 | Bluejay, "How slot machines work" (easy.vegas, upd. 2025-03) easy.vegas/games/slots/how-they-work | article; not stated, ad-supported | B | Worked virtual-reel RTP with per-symbol contribution to payback; blanks next to the jackpot as near-miss weighting. | casino-math.md |
| 20 | Wizard of Odds house-edge tables wizardofodds.com/gambling/house-edge/ | reference tables; not stated | B-I | Table-game edges by rule set; sanity checks for your own combinatorics. | casino-math.md |

## Market trend feeds (free, vendor)
| # | Source | Type / licence | Lvl | What to take | Used in |
|---|---|---|---|---|---|
| 21 | GameRefinery Analyst Bulletins (monthly, e.g. 2025-12) gamerefinery.com | market notes; free to read | I | Which offer, event and currency layers top-grossing mobile games ship; trend input, never a benchmark. | monetization-models.md |
| 22 | Deconstructor of Fun blog + podcast deconstructoroffun.com | teardowns + podcast; free to read; licence not stated (verify: free/paid status varies per post, not checkable site-wide) | I | Teardowns of live economies and offers; treat numbers as analysis, not primary data. | monetization-models.md |

## Video: what to take (prefer slides or text)
- #9: slide 19 (sink catalogue) and the outflow table; skip the intro. #12: the pyramid slide;
  the 2013 article covers the same. #10, #11: watch only if designing a player market or MMO.
- Podcasts (#22): note claims, then find the written source before citing.

## How to use
- New designer path: 1 (L2, L3, L10) → 4 → 3 → 9 → 12 → 13 → 14.
- Before a live economy review: 8 (one recent report) + 9 + sinks-and-economy-health.md.
- Before any slot math: 17 (current edition) + 18 + casino-math.md; legal status always via
  compliance-advisor. Cite by source + year; never paste text.

## Sources
- https://gamebalanceconcepts.wordpress.com/2010/07/21/level-3-transitive-mechanics-and-cost-curves/
- https://eprints.illc.uva.nl/id/eprint/2118/
- https://unity.com/resources/game-economy-design-guide
- https://www.eveonline.com/news/view/monthly-economic-report-november-2024
- https://www.gdcvault.com/play/1020085/contactUs
- https://www.gamedeveloper.com/business/the-top-f2p-monetization-tricks
- https://www.forbrukerradet.no/siste-nytt/loot-boxes-how-the-gaming-industry-manipulates-and-exploits-consumers/
- https://www.gov.uk/guidance/loot-boxes-in-video-games-update-on-improvements-to-industry-led-protections
- https://www.gaminglabs.com/gli-standards
- https://easy.vegas/games/slots/how-they-work
