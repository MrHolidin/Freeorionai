# r4a: FreeOrion `fo` interface test with SP_SLY (game r4sly, turns 40-60)

## 1. Verdict
**Yes, with caveats.** I could run a Sly empire through `fo` alone, and its economy grew: PP 17 -> 32, planets 3 -> 9.
The general tooling is very good: focus what-ifs, try-then-undo, movement and production ETAs, attention lines.
The weak spot is species awareness. Trait effects are shown inside the numbers, but they are rarely *explained* or
*connected to decisions*. Three Sly-specific things went wrong or stayed unknown:
- likes/dislikes on specials do not show up in `fo targets`;
- the GREAT_STOCKPILE mechanic, which is the species' answer to VERY_BAD_SUPPLY, is invisible;
- a false detection hint cost me 5 turns of research.

## 2. The species as the tool showed it
`fo species SP_SLY` gives trait *names* only: BAD_OFFENSE_TROOPS, BAD_RESEARCH, BAD_WEAPONS, GASEOUS, GOOD_DETECTION,
GOOD_INFLUENCE, GREAT_STEALTH, GREAT_STOCKPILE, NO_TERRAFORM, VERY_BAD_SUPPLY. It also lists the environments
(only gas giants Good; everything else Hostile; asteroids uninhabitable) and long likes/dislike lists.
The numbers need one `fo pedia <TRAIT>` per trait: troops 50%, research 75%, "weapon damage reduced by one level",
supply -1, influence 125%, planet stealth +40, detection range +25, stockpile +0.2/pop, refuel 0.2/turn on gas giants.
NO_TERRAFORM has no pedia entry. The description in `fo species` is cut off with "..." exactly at the special rule
(Sly ships refuel and repair at Sly planets). `fo pedia SP_SLY` shows the rule in full.

| trait | explained? | effect visible in numbers? |
|---|---|---|
| Gas-giant only (GASEOUS env) | well (environment lists, targets est.pop) | yes, targets rate GGs good(16), others hostile |
| VERY_BAD_SUPPLY | number via pedia; planet supply breakdown shows "Sly (Very Bad Supply) -1" | yes, but targets' `range+` text still says "species supply skill usually +1" |
| BAD_RESEARCH | well (planet breakdown "Sly (Bad Research) -1.40") | yes |
| GOOD_INFLUENCE | number via pedia only | yes (influence focus +3.1 on a 14-pop planet) |
| BAD_WEAPONS / BAD_OFFENSE_TROOPS | names only in designs; numbers via pedia | yes, built into design numbers (Mass Driver 30 instead of 36, 3 troops for 3 pods) but never labelled as species malus |
| GREAT_STEALTH | number via pedia; planet shows stealth 45 | never compared with the enemy detection strength (30); real effect unknown |
| GREAT_STOCKPILE | pedia number only | **not visible anywhere** (no stockpile meter or limit; "PP stockpile 0" all game) |
| GOOD_DETECTION | pedia number | planet detection 75 shown |
| Likes/dislikes | `fo policies` marks LIKED/DISLIKED by SLY (good) | specials liked/disliked are not flagged in `fo targets`/`fo system` |

## 3. How the game went
- Turns played: 40 -> 60 (20 end-turns). About 160 `fo` commands (wrapper log), roughly 8 per turn; many turns needed just 1-2.
- Start (t40): 3 planets (all populated, one isolated at Keid α), 17.3 PP, 25.3 RP, IP 16.5 (+0.17/turn), pop 44.2, 7 ships.
- End (t60): 9 planets (4 populated, 5 outposts) in 6 systems, 11 supplied systems, supply split repaired, 32.2 PP,
  14 RP, IP 57 (+5.45/turn), pop 56.7, 6 ships. Queue: BLD_COL_SLY on Horst II, 2 outpost bases, 1 outpost ship, 1 warship.
- Decisions made to fit the species:
  - capital switched from research to industry: BAD_RESEARCH, and industry focus is liked;
  - 2nd planet switched to influence focus (GOOD_INFLUENCE, liked) to fund expansion;
  - Algorithmic Research swapped for Colonization, then Technocracy -> Bootstrapping -> Industrialism;
  - research led with CON_ORBITAL_CON (supply);
  - expansion = gas giants plus small-planet outposts as supply bridges (Keid β I reconnected the isolated Keid α);
  - safe dead-end pocket Akrab α/Horst taken.
- Battles: one. A scout was shot down at Clamor (I ignored a correct warning). No war fighting: every neighbour is
  far away, and the Sly troop malus made invasions (3 troops per 31 PP ship) unattractive within 20 turns.
- Standing (t59 statistics): we lead PP (30.9 vs 21.6 / 22.9 / 18.1) and planet count (6 vs 3 each). RP is low
  (14 vs 13 / 13 / 28.6). Military is 2nd (0.58M vs Joining 1.19M). At war with all three; no peace attempts.

## 4. Findings (by severity)

**HIGH**

H1. t50-55, `fo targets` and `fo guide colonisation` (false hint about detection).
- What the tool said: Akrab β I (stealth 45, FRACTAL_GEODES, which Sly LIKE) was shown as "NOT POSSIBLE NOW: stealth 45 >
  your detection strength 10 (later: outpost ship)". The guide's example says exactly: "asteroids in volcanic ash,
  stealth 45 against detection strength 10 ... research `SPY_DETECT_2`".
- What I did: moved SPY_DETECT_2 to the front (90 RP, about 5 turns at 13 RP).
- What happened: `fo tech SPY_DETECT_2` shows "increases the imperial Detection Strength to 30". After the tech, targets
  still said "stealth 45 > your detection strength", so the planet stays out of reach until SPY_DETECT_3.
- Expected: the hint should name the tech that actually reaches the needed strength.

H2. t44/t50, `fo targets` (species likes/dislikes on specials ignored).
- Caph α II is rated "good (16) colony ship or outpost+BLD_COL_SLY" with RESONANT_MOON_SPECIAL. That special is on the Sly
  DISLIKE list, and there is no warning.
- The planets with liked specials are not flagged as "liked" either: Keid α I SUCCULENT_BARNACLES, Akrab β I
  FRACTAL_GEODES. The only way to catch this is to cross-read `fo species` by hand.
- `fo policies` does show likes/dislikes, so the same is expected for specials and buildings in targets, system and
  production options. (BLD_GAS_GIANT_GEN is disliked, yet targets says "gas giant: generator later" for every GG.)

H3. t48-57, status "! PRODUCTION: 2 of 28.64 PP are unspent and will be wasted. Queue more items" (stockpile and isolated group).
- The 2 PP were made in the isolated Keid α group. Queueing more at the capital, which the warning suggests and which I
  did, cannot use them. Only `fo --json empire` (supply_groups: `{"systems":[25],"pp":2.0}`) revealed this.
- Per the pedia, surplus PP should go into the imperial stockpile, which Sly are GREAT at. Yet `fo empire` showed
  "PP stockpile (imperial projects) 0" every turn. No planet shows a stockpile-distribution meter, and nothing tells
  how to make the stockpile work (PRO_GENERIC_SUPPLIES? PROJECT_BT_STOCKPILE?).
- Result: the species' key workaround for VERY_BAD_SUPPLY could not be used or even judged, and about 20 PP were lost.
  I fixed it late by queueing a shipyard and an outpost base at Keid α.

**MEDIUM**

M1. t40-50, inherited colony ship vs colony building.
- The queue had SD_COLONY_SHIP at 163 PP. `fo targets` says "colony ship or outpost+BLD_COL_SLY" but gives no price
  for the building.
- The price appears only once the outpost is owned. At t60, `fo production options 200` showed "BLD_COL_SLY 41.3 PP",
  so outpost (48) + building (41) = 89 PP against 116-163 for the ship. An estimated price in targets would have
  changed the t40 decision.

M2. t40-45, `fo research` ETAs assume constant RP.
- CON_ORBITAL_CON was "4 turns left" right after my focus change, but it arrived 1 turn late.
- The focus tool itself says research falls about 1 per turn, yet the queue ETA ignores this.

M3. GREAT_STEALTH never put into context.
- Events report "Concord Detection Strength has upgraded to 30.0", and `fo planet` shows my stealth 45.
- No command says "your planets are invisible to empires 2/3/4", although that is decisive for defence planning.

M4. `fo design` / `fo parts`: the species weapon and troop malus is applied but never labelled.
- "damage/bout 60 (base value without upgrades: 36)" for 2 Mass Drivers. The real chain (18 base, +18 refinements,
  -6 bad pilots, = 30 each) has to be reverse-engineered.
- The troop number 3 for 3 pods (2 each x 50%) is likewise unexplained.

M5. Supply mechanics for a very-bad-supply species (t50-56).
- `range+` text: "a populated colony adds its species' supply skill (usually +1)". For Sly the skill is -1, so a Sly GG
  colony projects 0. The text is not adapted.
- At t56 status warned "SUPPLY SPLIT: 4 of your systems (Horst, Akrab β, Akrab α ...) cut off" right after a new outpost,
  although the two groups were adjacent. It fixed itself the next turn as the range grew 0 -> 1 -> 2. The tool did not
  say it would resolve, and the rule "adjacent supplied systems are not connected" is only implicit in the guide.

M6. `fo species SP_SLY` needs about 10 extra `fo pedia` calls for the numbers.
- NO_TERRAFORM: "ERROR: nothing found".
- The description is cut with "..." exactly at the Sly fuel/repair rule.

**LOW**

L1. t40: `fo fleets` showed Recon Fleet 833 stance "defensive", but `fo stance 833 passive` answered "already has stance passive".

L2. t40: "INFLUENCE: income is negative (-2.83) ... lasts about 5 more turns". This was driven by the one-time Bureaucracy
focus-change cost. Income was positive again 2 turns later.

L3. t60: `fo production options 200` (an outpost, no species) says "with a crew of Sly [SP_SLY] - the species of Horst II".

L4. `fo planet 300` effect labels look wrong:
- "supply range: ... Galactic Exploration (Gas Giant) -1.00": this is the GG size modifier;
- "target industry: Cultural Archives +14.00" under research focus.

L5. t46: adopting PLC_COLONIZATION predicted "expected next turn: 5.46 IP", but it was 6.46.

L6. Production indices shift when an item completes. At t57 I used an index from the previous turn and edited the
wrong item. The tool echoed the change, so there was no damage. `status --brief` shows no indices.

L7. Two one-way auto-explore scouts produced the line "waits ... for fuel (+0.1 per turn)" every turn for 10+ turns.
This is noise, and they cannot be `hold`-silenced while on explore.

L8. t50: after the Orbital Incubator finished, a cheaper and faster SD_ORG_OUTPOST_SHIP (48 PP vs 61, speed 90) became
available. It was mentioned only in one line of `fo targets`; nothing suggested replacing queued SD_OUTPOST_SHIPs.

## 5. Verified predictions
| turn | prediction | result |
|---|---|---|
| 40 | Orbital Incubator "1 turn left" | produced t41: correct |
| 40 | scout 833 -> Akrab α "ETA 4 turns" (nebula counted) | arrived t44: correct |
| 40 | scout 1332 -> Caph α "ETA 4 turns" | arrived t44: correct |
| 40 | auto-explore scouts -> Venice/Cyteen "ETA 6" | arrived t46: correct |
| 40 | CON_ORBITAL_CON "4 turns left" | researched t45: 1 turn late (RP decline ignored) |
| 42 | colony ship "6 turns left" | produced t48: correct |
| 46 | move to Clamor: "WARNING: armed hostiles (2 ships, 144 dmg/bout)" | scout destroyed by exactly 144 dmg: correct |
| 46 | Colonization adoption: "expected next turn 5.46 IP" | 6.46: off by 1 |
| 48 | colony ship ETA 2, settles on arrival | arrived t50, colonised t51: correct |
| 48 | GRO_GENETIC_ENG and PRO_ADAPTIVE_AUTOMATION "3 turns" | both t51: correct |
| 50 | SPY_DETECT_2 "5 turns" | t55: correct (but see H1 about its usefulness) |
| 50 | outpost 1985 -> Akrab α "ETA 5" | arrived t55, outpost t56: correct |
| 50 | outpost ship #0 "3 turns left" | produced t53: correct |
| 50 | org outposts "next unit in 6 turns" | first produced t55: 1 turn early |
| 52 | Keid α shipyard (isolated, 2 PP/turn) "5 turns left" | produced t57: correct |
| 53 | outpost 2098 -> Horst "ETA 6" | arrived t59, outpost t60: correct |
| 54 | Bootstrapping: "expected next turn: 34.06 IP" | 34.06: correct |
| 55 | outpost 2158 -> Keid β "ETA 2" | arrived t57, and it reconnected Keid α as planned: correct |
| 55 | PRO_INDUSTRY_CENTER_I "5 turns left" | t60: correct |
| 50/55 | targets: stealth-45 planet "later: outpost ship" after SPY_DETECT_2 | false: still invisible at strength 30 (H1) |

## 6. What worked well
- `fo focus <planet>` what-if table: per-focus targets, empire deltas, transition cost and the Bureaucracy IP cost. It made the Sly focus plan easy.
- Try-then-undo, and immediate consequences printed with every order (IP next turn, PP split, ETAs).
- `fo colonize <fleet> <planet>` from anywhere, with automatic settling on arrival. Movement ETAs include nebula slow-down and were exact.
- `fo policies` column "your species LIKED/DISLIKED", and `fo policy` showing exact effects.
- The `[ISOLATED SUPPLY GROUP: only the 2 PP made in that group...]` tag on queue items, and SUPPLY SPLIT warnings with the systems named.
- `fo planet` effect accounting shows species modifiers (Bad Research, Very Bad Supply) on the meters.
- Hostile warnings on `fo move`, and auto-explore refusing unsafe targets with reasons.
- Concise `end-turn --brief`. Most routine turns needed only 1-3 commands.
