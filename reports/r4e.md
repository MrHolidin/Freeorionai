# r4e - FreeOrion `fo` interface test, species SP_EAXAW (game r4eaxa, turns 40-60)

## 1. Verdict

**Yes, with caveats.** Economy, research, production, designs, fleet movement and combat estimates were good enough to play,
and the design and combat numbers already include the species' Great Pilots bonus. The species' *special* rules are badly
covered, though. `fo species` hides the XENOPHOBIC trait. Its stability rule never appears in any planet breakdown, so I
could not tell whether conquering the nearby natives would hurt me. Several order commands (`colonize`, `move`) let me
make choices that lose assets without a warning, even when the tool already had the information.

## 2. The species as the tool showed it

`fo species SP_EAXAW` shows: `traits: GREAT_WEAPONS, ORGANIC`. Good: terran. Adequate: desert, ocean. Poor: swamp,
tundra. Hostile: toxic, inferno, radiated, barren. Uninhabitable: asteroids, gas giant. It also lists 13 likes (incl.
FOCUS_INDUSTRY, PLC_CONFEDERATION, PLC_CONTINUOUS_SCANNING, PLC_TERRAFORMING) and 15 dislikes (incl. BLD_REGIONAL_ADMIN,
BLD_LIGHTHOUSE, PLC_DIVERSITY, PLC_MODERATION), and "opinion of your empire: 6.29 (target 0)". The description is cut off with "...".

| trait / rule | how the tool covered it | rating |
|---|---|---|
| GREAT_WEAPONS | `fo pedia GREAT_WEAPONS`: "Great Pilots: weapon damge increased by two levels" (no number). The number (+6 per level per Mass Driver) is only in `fo pedia SR_WEAPON_1_1`. But `fo designs`/`fo design`/`fo production options` show the real damage (48/shot = 18 base + 12 pilots + 18 refinements), and that matched the built ship and the combat log. | numbers right, explanation poor |
| ORGANIC | `fo pedia ORGANIC_SPECIES_TEXT`: target pop can be raised by growth focus / organic growth specials. No numbers. | named, no numbers |
| XENOPHOBIC | **Not in the `traits` line.** I found it only by reading `fo pedia SP_EAXAW_GAMEPLAY_DESC` ("Evil amazonian xenophobic aggressive worms") and then `fo pedia XENOPHOBIC`. That page gives a good numeric table (-0.5 at 4 jumps ... -2.5 in the same system, per alien planet). But no `fo planet` stability breakdown ever showed such a term, although 2 alien-populated planets were 2 jumps from Dosis α I. | hidden; effect not visible |
| Environments / target pop | `fo targets` shows the estimated pop for EAXAW, and it went from -3 to 0 on poor planets after GRO_SYMBIOTIC_BIO. Correct and species-aware. | good |
| Likes/dislikes | Listed. `fo policies` marks LIKED/DISLIKED per policy, and `fo planet` shows "Likes focus +2". What *opinion* does, and why it says "target 0" while it rose from 6.29 to 7.13, is never explained. Disliking BLD_REGIONAL_ADMIN (a key expansion building) is listed but not flagged as important. | partial |
| Troops / supply | `fo planet` showed "Eaxaw (Average Supply) +1"; troop pods = 2 each (no troop modifier shown). The `design-create` reply says "x species troop modifier", but no command states the modifier for EAXAW (I assumed 1.0 because a 5-pod design showed 10 troops). | adequate |

## 3. How the game went

- Played turns 40 -> 60 (20 turn ends). About **172 `fo` commands** (169 logged through my wrapper, plus help/guide).
- Start (t40): 3 planets (2 populated, 1 outpost being converted), 20.5 PP, 12 RP, 21.9 IP (+6.4), 5 ships, 0 warships, military strength 0 (last).
- End (t60): 4 planets (3 populated, 1 outpost), 27.2 PP, 20.7 RP, 122.9 IP (+7.1), population 37.4 -> 51, 9 ships
  (2 Poseidon warships + 1 more 2 turns from done, 2 RoboTroopers of 10 troops each). Military-strength stat 1.34M, the highest of
  the 4 empires (Concord 1.18M, Joining 0.90M, Integration 0.32M). PP is about equal to the others (28 / 24.9 / 25); RP is the highest (others 13-14.4).
- Decisions: Dosis α I switched to research. Centralization adopted (capital boost). Technocracy swapped for Industrialism after
  researching PRO_INDUSTRY_CENTER_I. Research queue reordered (GRO_GENETIC_ENG, GRO_SYMBIOTIC_BIO, PRO_ADAPTIVE_AUTOMATION, LRN_FORCE_FIELD). Outpost at
  Alrai δ I. New troop design `RoboTrooper` (robotic hull, 5 troop pods). Warships built for the Great-Pilots bonus. No
  colony target exists anywhere near for this species, so the inherited colony ship stayed idle all 20 turns.
- Battles: t48 a scout was shot down at Metaluna (warned). **t52 Alrai δ: my 1 Poseidon destroyed 2 Concord warships** (it was left with 72/288 HP,
  then repaired at the drydock). t59 a Concord cruiser attacked my outpost and left. Peace proposals to E3/E4 were refused (t57).
- Unfinished: the 2-ship fleet reaches Concord's Metaluna (pop-7 colony, 13 troops, plus pop-15 natives) on t61, with troops one turn behind.
  My mistake: I parked 120 IP unused, because slots were full and annexation was not possible.

## 4. Findings (by severity)

**HIGH**

1. **XENOPHOBIC trait hidden, and its effect never shown** (t40). `fo species SP_EAXAW` -> `traits: GREAT_WEAPONS, ORGANIC`. Found only through
   `fo pedia SP_EAXAW_GAMEPLAY_DESC` -> `fo pedia XENOPHOBIC` (-1.5 stability at 2 jumps per alien planet, CON_CONC_CAMP). Then `fo planet 330`
   (t40 and t60) showed `target stability: Good Environment +2; Large Planet -1; Likes focus +2; Good Capital Supply Connection +4; Imperial Palace +5`,
   with no xenophobic term, although Metaluna I (Derthrean natives) and Metaluna II (Replicon) are 2 jumps away. So I could not judge whether invading
   or annexing those pop-15 natives would cost stability on my planets and theirs, which was *the* strategic decision for this species.
   Expected: the trait in the traits line, plus a "Xenophobic: -x" line in the stability breakdown (or a statement that it is not active).
2. **`fo colonize` sends a colony ship to a planet where it would die out, with no warning** (t45). `fo colonize 1877 215` -> `OK: ... will establish a
   colony of SP_EAXAW on Aegir II [215]`. `fo targets` shows that planet as `poor (-3)`. Expected a warning such as "target population -3: the colony
   will die out" (the guide itself says a negative value means the colony dies). It would have wasted a 155-PP ship. I undid it.
3. **`fo move` does not warn about hostiles *heading to* the destination** (t58). Status said `THREAT: armed Concord(E2) fleet [615] ... heading to
   Alrai δ [310]`. In the same turn `fo move 2163 310` (an unarmed troop ship) answered only `OK ... ETA 2 turns`, with no warning. On t59
   `fo simulate 310 --with 2163` gave `chance all your ships die this turn: 100%`, and the ship could no longer turn back mid-lane. It survived only
   because the cruiser left. Expected: the inbound-threat check that status already does, repeated in `fo move`.
4. **The combat estimate ignored that my fleet was blind inside an Ion Storm** (t51). `fo simulate 310 --against 1829` -> `you take ~36 ... enemy loses 1 of
   1`. Real result (`fo combat 35`): I took 255 (ship 288 -> 72 HP) from an unseen extra `CD Atlas Mk. 1`. `fo fleet 2085` afterwards said
   `INSIDE A FIELD: Ion Storm ... detection -40` and `detection range 0`. Status had said "enemy ships arrive: not visible". Neither simulate nor that
   warning said "your detection here is 0, expect unseen ships". I nearly lost my only warship.

**MEDIUM**

5. **`fo targets` lists no enemy colonies as targets.** The guide says "`fo targets` and `fo planet` say when". Metaluna II (Concord, pop 7, troops 13.4,
   shield 8, my best target) never appeared in `fo targets` (only the natives next to it). I found it through `fo system 285`.
6. **Annex cost jumped with no explanation**: Metaluna I `annex 139.4 IP` (t48, `fo planet 510`) -> `annex 167.2 IP` (t50, `fo targets`), with pop and
   stability unchanged (probably Centralization or opinion). Metaluna II showed `cost 506.8 IP` because of an opinion factor, with no breakdown.
7. **"not yet unlocked" policies do not say what unlocks them** (t48). `fo policy PLC_INDUSTRIALISM` -> `not yet unlocked`. I had to grep
   `fo research available` to find PRO_INDUSTRY_CENTER_I. Same for PLC_CAPITAL_MARKETS (liked by EAXAW): no unlock path given at all.
8. **Policy try-before-you-commit misses supply effects** (t48). `fo adopt PLC_CENTRALIZATION` showed the IP and PP changes. Two turns later Aegir and Lalaith had
   dropped out of supply (`fo targets` supply `no`). The policy text mentions -1 supply, but the what-if did not show which systems would be lost.
9. **Species opinion is unexplained and contradictory**: `opinion of your empire: 6.29 (target 0)` on t40 and `7.13 (target 0)` on t60. It rose while
   the target stayed 0, and no command says what opinion affects (the annex text says only "a better opinion lowers the cost").
10. **Wrong label in effect accounting**: `fo planet 110` -> `target industry: ... Industrialism +2.43; Cultural Archives +13.14`. Cultural
    Archives giving +13 industry (more than half the capital's output) is implausible and probably a mislabelled general per-population term.
    It misleads anyone who wants to know what drives industry.
11. **Out-of-supply scouts get stuck**: auto-explore left scouts "waiting for fuel (4.x; +0.1 per turn) ... no unexplored system or supplied system is
    within its fuel range" for 6+ turns (535 at Hawking, 545 at Winter), even with 4-5 fuel. No suggestion was given on how to bring them home.

**LOW**

12. GREAT_WEAPONS pedia text has a typo ("damge") and no number; `fo design` shows `damage/bout 144 (base value without upgrades: 54)` without separating
    the species bonus (36) from the tech bonus (54).
13. A `fo hold` is silently cleared by a `colonize` + `undo`, so the colony ship came back into "Needs attention" (t46).
14. "AUTO-EXPLORE ENDED: the 7 remaining unexplored system(s) ... (lists 4)": the count and the list do not match.
15. Spurious event on t55, "Industrialism has been unlocked and can now be adopted", one turn after I had adopted it.
16. Base-hull Comsats (speed 0) are nagged as "STATIONARY FLEETS without orders" until you hold them by hand.
17. Field self-repair of robotic hulls is not predicted: `fo fleet` in the field showed no pending repair, yet HP rose 72 -> 88. The drydock repair *was* shown correctly.
18. `fo species` cuts the description with "..." even in `--json`.

## 5. Verified predictions

| turn | prediction (command) | what happened |
|---|---|---|
| 40 | `fo empire`: expected IP stockpile next turn 28.30 | 28.30 ✔ |
| 40 | `fo colonize 1485 320`: outpost ship ETA 4 turns | arrived t44, outpost t45 ✔ |
| 40 | `fo explore`: scout 545 -> [145] ETA 3, 843 -> Sadr ETA 3, 535 -> Sooriyan ETA 5 | t43, t43, t45 ✔ |
| 40 | research: PRO_NANOTECH_PROD 5 turns, GRO_SYMBIOTIC_BIO 12 turns | t44 and t50: early because RP grew 13 -> 19 (ETA assumes constant RP) ~ |
| 43 | `fo move 843 285`: ETA 5 turns + warning about the planet's defence | arrived t48 and was shot down, as warned ✔ |
| 45 | production: Poseidon "2 turns left"; design 144 dmg / 288 HP | built t47, `fo fleet` 144 / 288; combat log 48 per shot ✔ |
| 47 | `fo move 2085 310`: ETA 3 | arrived t50 ✔ |
| 48 | `fo adopt PLC_CENTRALIZATION`: stockpile next turn 61.87; target industry 21.8 | 61.87 ✔; PP 21.75 the next turn ✔ |
| 48 | research: PRO_INDUSTRY_CENTER_I 6 turns | researched t54 ✔ |
| 50 | production: Poseidon #2 6 turns | built t56 ✔ |
| 51 | `fo simulate 310 --against 1829`: take ~36, enemy loses 1 | took 255, enemy lost 2 (hidden ship in Ion Storm) ✗ |
| 52 | `fo move 2085 95`: ETA 3; t55 `fo fleet`: drydock repair +168 -> 288 | arrived t55; 288/288 on t56 ✔ |
| 54 | `fo adopt PLC_INDUSTRIALISM`: stockpile next turn 88.31; Industrialism +2.43 industry | 88.31 ✔; capital industry rose as shown ✔ |
| 56 | production: RoboTrooper 2 turns | built t58 ✔ |
| 59 | `fo simulate 310 --with 2163`: trooper dies (100%) | the enemy cruiser left, so no combat (the estimate is reasonable, but it cannot model enemy movement) ~ |

12 correct, 3 approximately right, 1 clearly wrong (the hidden ship). ETAs and IP forecasts were exact every time.

## 6. What worked well

- `fo status` / `end-turn --brief`: compact, and the "Needs attention" lines are actionable (THREAT, idle fleets, free policy slots).
- `fo focus <planet>` what-if table (incl. transition cost) and `fo adopt` showing the IP/PP effect right away, with undo.
- Design and production numbers include species skill and refinements, and they matched reality. `design-create` was easy.
- `fo planet` effect accounting (apart from the mislabel in finding 10) and the invasion/annex requirement text for each planet.
- `fo simulate` is very useful when the data is fresh, and it marks itself UNRELIABLE when the data is stale.
- `fo move` / `fo path` give exact ETAs and fuel, with border-supply caveats. `fo explore` handled scouting with no micromanagement.
- `fo combat <id>` gives clear per-ship damage. `fo research move`, `fo production move/quantity` behaved predictably.
