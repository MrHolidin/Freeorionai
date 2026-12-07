# r4b - FreeOrion `fo` interface test, species SP_REPLICON (game r4repl, turns 40-60)

## 1. Verdict

**Yes, with caveats.** I could see every number I needed to play Replicon to its strengths. It is an industry/population
species with very bad research and very bad stability. The per-planet effect accounting (`fo planet`), the focus what-if
table (`fo focus`), try-then-undo for policies, species-aware `fo targets` and crew-aware design numbers all made
trait-driven decisions possible. The caveats:
- The traits are mostly *named*, not explained. Numbers come only from `fo pedia`, they do not always match what the
  effect accounting shows, and one trait ("Adaptive") is missing from the trait list.
- Danger warnings are inconsistent. Once a visible enemy warship flying at a staging troop ship gave no warning.
- Capturing a native planet can cut it off from the capital and drop its stability to 0. `fo invade` gave no warning
  of this beforehand.

## 2. The species as the tool showed it

`fo species SP_REPLICON`: traits `GREAT_POPULATION, ROBOTIC, VERY_BAD_HAPPINESS, VERY_BAD_RESEARCH`.
- Environments: good radiated; adequate inferno and barren; poor toxic and tundra; asteroids and gas giants uninhabitable.
- Long likes/dislikes lists. Likes FOCUS_INDUSTRY, FOCUS_INFLUENCE, PLC_PROPAGANDA, PLC_COLONIZATION, PLC_MARINE_RECRUITMENT, PLC_EXPLORATION...
- Dislikes FOCUS_RESEARCH, PLC_TECHNOCRACY, PLC_ALGORITHMIC_RESEARCH, PLC_INDUSTRIALISM, PLC_LIBERTY...

| trait | how the tool explained it | rating |
|---|---|---|
| GREAT_POPULATION | `fo pedia GREAT_POPULATION` says "150%". `fo planet` shows it as a flat "+6.00" (large planet, Good env +12). Real, but the two numbers do not agree. | partly |
| VERY_BAD_HAPPINESS | pedia "-5". `fo planet` lists "Replicon (Very Bad Stability) -5.00" on each planet. | good |
| VERY_BAD_RESEARCH | pedia "50%". Not visible in the capital's accounting because nothing is research-focused. `fo focus` showed research focus giving 0.12 RP on a 1.3-pop planet. | ok |
| ROBOTIC | No pedia entry for the trait key; a search returns 40 hits. `ROBOTIC_SPECIES_TEXT` explains the growth-focus/special rule. No numbers. | weak |
| Adaptive | **Not in `fo species` traits.** Found only in `SP_REPLICON_GAMEPLAY_DESC`; `ADAPTIVE_TEXT` says some GRO techs cost less, but not how much. | bad |
| Supply / troops / weapons | No trait tag. Effect accounting shows "Replicon (Average Supply) +1". Troop ships show 2 troops per pod (average). Weapon damage matches base refinements (average pilots). | inferred only |

Nothing explains how the traits combine with other rules. Example: PRO_FUSION_GEN needs stability 18
(`fo tech PRO_FUSION_GEN`), and with -5 from the trait colonies sat exactly at 14-18. I only found the 18 threshold
by reading each tech. Swapping the disliked Technocracy for the liked Colonization raised Sowilo I to 18 and switched
Fusion on. The tool never pointed this out.

Does the tool account for the species? Mostly yes:
- `fo targets` rates every planet per species I own (Replicon, then Sslith and Ourbools after conquests), with
  est. pop, "[cannot colonise]" and the right environment.
- `fo production options` / `fo designs` give troops and damage "with a crew of Replicon".
- `fo policies` marks LIKED/DISLIKED per species.

## 3. How the game went

- Turns played: 40 -> 60 (20 turns), plus T60 orders ended to check predictions. About **191 `fo` commands**.
- Start (T40): 4 planets (all populated, all Replicon), pop 48.1, 26.96 PP, 12 RP, IP 18.4 (+2.17/turn), 6 ships
  (1 warship).
- End (T60): **11 planets** (6 populated, 5 outposts), pop 108.7, 3 species (Replicon, Sslith, Ourbools),
  **37.86 PP, 15 RP**, IP 50.0 (+3.69/turn), 7 ships (3 warships, 1-2 troopers).
- Decisions driven by the traits:
  - Dropped Technocracy: disliked, and useless because no planet is research-focused.
  - Adopted Colonization (liked; -33% on outposts) and, later, Moderation.
  - Kept Replicon planets on industry/influence.
  - Got research from conquered research species instead of using the disliked research focus.
  - Growth techs first (GRO_SYMBIOTIC_BIO is cheap for Adaptive species).
- Invasions:
  - Slipher II (Sslith natives): 10 vs 6 troops on T47, success.
  - Helos I (Ourbools natives, pop 20): E2 had brought its troops to 0. I killed 2 E2 warships there (combat T54
    and T55, no losses) and landed 10 troops on T56. Success.
- Losses: one scout, at Idril γ on T59.
- Outposts: Sceptrum II, Sowilo II, Sowilo Asteroids, Hagalaz I, Helos II.
- Standing at T60 (`fo stats`): first in PP (37.4 vs 23-26), population (107 vs 29-39) and planets (11 vs 2-3).
  Second in military strength (0.98M vs E3 1.44M). Lowest IP income. All three AIs refused peace.
  - At T60 a 3-ship pincer on the E2 Atlas at Idril γ was under way (simulated 100% win).
  - Xoanon β I (E2, 9.4 troops) was the next invasion target; there was no time left to reach it.

## 4. Findings (by severity)

**HIGH**

1. **T47 - no arrival warning for a visible enemy warship heading to my troop ship.**
   - Command: `fo end-turn --brief` -> "Events this turn (4)" with no threat line, and "Needs attention" only listed a
     stationary fleet.
   - I found the danger only by hand: `fo fleets --foreign` showed `[2078] Concord(E2) warship 72 dmg 296 HP ...
     Idril α -> Idril γ (ETA 1 turn)`, and Troop Fleet 2200 (10 troops) was parked at Idril γ.
   - `fo simulate 450`: "you lose 1 of 1 ships ... chance all your ships die this turn: 100%".
   - The same kind of warning did fire on T46 for a scout at Helos ("Next turn enemy ships arrive ... ARMED"). From
     T59 on, "THREAT: ... heading to Idril γ" lines appeared too.
   - Expected: the same warning at T47. Without the manual check I would have lost the troop ship.
2. **T56-57 - an invasion that leaves the planet disconnected is not flagged.**
   - `fo invade 2289 125` and `fo planet 125` before the landing said nothing about supply.
   - After capture: "SUPPLY SPLIT: ... Helos" and "STABILITY: planet Helos I has stability 0 and its TARGET is only 0".
     The cause in `fo planet 125`: "Ourbools (Not Connected to Empire Capital) -10.00", plus -1 influence.
   - I had to switch the new planet to protection focus, losing its research.
   - On the same turn `fo targets` still showed Helos II with `supply yes`, although Helos was a separate supply group.
   - Expected: the invade reply or `fo planet` warns "after capture this planet will not be supply-connected (-10
     stability)". `targets` should say `yes(isolated)`.

**MEDIUM**

3. **T40 - traits are named but not quantified or combined.** See section 2.
   - `fo species` gives only tags. `fo pedia GREAT_POPULATION` = "150%" while `fo planet` shows "+6.00".
   - "Adaptive" is missing from the trait list.
   - No hint that VERY_BAD_HAPPINESS (-5) puts colonies around the stability thresholds of key techs (Fusion 18,
     Adaptive Automation 10).
   - Expected: `fo species` should print each trait with its effect in numbers, plus "notes for this species"
     (e.g. "research focus disliked and x0.5").
4. **T40 - an adopted policy that is disliked and does nothing is not flagged.**
   - Technocracy (only boosts research-focused planets; I had none) cost -2 stability on every planet.
   - Status flagged only "free slots: social x1". `fo policies` did show "DISLIKED by REPLICON", but nothing said
     "no beneficiaries".
5. **T40-T53 - auto-explore wastes turns and gives a misleading reason.**
   - Scout 560: "waits at Xoanon β for fuel (7.5; ...): no unexplored system or supplied system is within its fuel
     range", with 7.5/8 fuel. The real blocker was armed E2 ships and E2 supply. It never moved again.
   - Scout 1053: "low on fuel (6 of 8) and returns to Lister to refuel" (also at 5/8 and 4/8). It explored about 3
     systems in 13 turns, then "AUTO-EXPLORE ENDED ... behind armed hostiles at Coatlicue".
   - Meanwhile `fo galaxy --unexplored` still listed Targ ζ, Tschai and other unexplored systems.
6. **T58->59 - scout lost at Idril γ without warning.**
   - An E2 Atlas came in from Idril α. It had been seen there on T55, but on T58 nothing warned me. It may simply not
     have been visible.
7. **T60 - `fo stats` PLANETS_INVADED = 0 for me after two successful invasions** (T48 and T57). It might count
   only planets taken from empires, but the stat name suggests otherwise.
8. **T48 - false arrival event.**
   - Event: "At Idril γ: Next turn enemy ships arrive: Concord(E2) fleet [2049] ... troops(14)".
   - The fleet flew through Idril γ to Helos without stopping, so my aggressive warship arriving there that turn never
     met it.
   - Expected: say "passing through", or give its final destination.

**LOW**

9. **T40 - `fo research move PRO_ADAPTIVE_AUTOMATION 4` refused wrongly.** Reply: "No change: ... is already at
   position 5". It did not move to 4 (T45: the same with PRO_ORBITAL_GEN).
10. **T57 - `fo targets` keeps listing planets my own outpost ships are already flying to**, with no "pending" mark
    (Helos II, Hagalaz I).
11. **T40 - stale "max" troops in `fo targets`.** Helos I: "invade (> 11.9 troops, max 12.1) [seen t11]". The real
    value at T42 was 14 (max 14). It was marked as old, but "max" reads like a hard bound.
12. **T60 - move-warning estimate counts an unarmed scout as an enemy ship.**
    - "enemy loses 2.2 of 3 ships ... chance that every enemy ship is destroyed this turn: 17%", against 75% from
      `fo simulate` one turn earlier without the scout.
    - The kill chance becomes hard to read.
13. **Policy descriptions without numbers.** `fo policy PLC_MODERATION` has prose only; I saw "+3.60 influence" only
    by adopting and reading `fo planet 325`. Try-then-undo makes up for it.
14. **Research ETAs of 30-100 turns at 12-15 RP.** They are correct, but status never says that research is the
    bottleneck for this species, or where else RP could come from.

## 5. Verified predictions

| turn | prediction (command) | what happened |
|---|---|---|
| 40 | stockpile next turn 5.39 IP after adopt + focus change (`fo focus` / `fo empire`) | 5.53. Correct within 0.14 |
| 40 | GRO_GENETIC_ENG "3 turns left" | researched at start of T43. Correct |
| 40 | GRO_SYMBIOTIC_BIO "7 turns left" | researched T47. Correct |
| 40 | Heavy Troopers "2 turns left" | produced T42. Correct |
| 40 | scout 550 ETA 4 turns through Nebula (speed -20 included) | arrived T44. Correct |
| 42 | troop fleet 2159 to Slipher "ETA 5 turns" | arrived T47. Correct |
| 47 | invade: 10 troops vs 6 defenders, shield 0 | "INVASION SUCCEEDED ... garrison is now 4". Correct |
| 45 | PRO_NANOTECH_PROD "7 turns left" | done T51, 1 turn early (RP rose 12 -> 14). Roughly correct |
| 52 | outpost ship to Helos II "ETA 5 turns", auto-settle on arrival | arrived T57, outpost established T58. Correct |
| 52 | `fo simulate 120 --against 2078,1837` (marked UNRELIABLE): enemy loses 2.0 of 2, my HP left 195/672 | enemy lost 1 (other ship left at 8 HP), my HP 312/672; the 8-HP ship died in bout 1 on T55. Direction right, details off (old data, which it warned about) |
| 57 | repair pending "+32 HP -> 376/672" (`fo fleet 2100`) | 376/672 on T58. Correct |
| 58 | adopting Moderation: "expected next turn: 47.35 IP" | 47.35. Correct |
| 48 | "Next turn enemy ships arrive at Idril γ" (troop fleet 2049) | flew through to Helos. Wrong |
| 56 | CON_ORBITAL_CON "5 turns left" | researched T61. Correct |
| 60 | troopers "next unit in 1 turn" | produced T61. Correct |
| 45 | Fusion needs stability 18 (`fo tech`); Sowilo I at 18 shows "Fusion Generation +0.84" | confirmed in `fo planet 485`. Correct |

## 6. What worked well

- `fo planet` effect accounting: every +/- for population, industry, influence, stability and troops, labelled with
  its source. This is how I saw what each trait and policy really does.
- `fo focus <planet>`: what-if table with the empire delta and the transition cost. Try-then-undo for policies, with
  exact next-turn stockpile numbers.
- `fo targets` rates planets per owned species, with range+, threats, and "NOT POSSIBLE NOW: stealth" explanations.
- `fo invade` / `fo planet` invasion text: troops, shield and regen rules. The "INVADE: ... would take it this turn"
  attention line is very useful.
- `fo simulate`: honest about stale data, includes inbound fleets, troops surviving, and planets.
- `fo colonize` from anywhere with auto-settle on arrival; `fo merge`, `fo hold`, `fo mute` cut the noise.
- Status "Needs attention" is short and actionable most of the time. ETAs and build times were reliable.
