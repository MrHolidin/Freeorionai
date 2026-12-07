# r4c - FreeOrion `fo` interface test, species SP_EGASSEM (game r4egas, turns 40-60)

## 1. Verdict

**Yes, with caveats.** All actions I needed existed, and the per-planet numbers (effect accounting, focus what-if
tables, troops per building planet) do include the species. With them I could play Egassem as intended: industry
focus, liked policies, invading natives with Great troops. The caveats: the species traits are only *named* in
`fo species`. Their size has to be looked up trait by trait in `fo pedia`, and the pedia figure ("Great Industry 200%")
does not match what the game applies. The battle estimate for a remembered enemy planet used old meter values. That
estimate led to my worst loss (6 ships). A few "wasted PP / FREE tech" messages were wrong.

## 2. The species as the tool showed it

`fo species SP_EGASSEM`: traits `BAD_HAPPINESS, BAD_INFLUENCE, BAD_POPULATION, BAD_RESEARCH, GREAT_INDUSTRY,
GREAT_OFFENSE_TROOPS, GREAT_SUPPLY, LITHIC`. Environment: good = inferno only, poor = toxic and radiated, all others
hostile; asteroids and gas giants uninhabitable. It also lists 16 likes (FOCUS_INDUSTRY, PLC_PROPAGANDA,
PLC_ALGORITHMIC_RESEARCH, PLC_MARINE_RECRUITMENT, PLC_CONFORMANCE...) and 16 dislikes (PLC_CENTRALIZATION,
PLC_BOOTSTRAPPING, PLC_LIBERTY, BLD_SHIPYARD_AST...).

| Trait | Shown as | Explained? |
|---|---|---|
| GREAT_INDUSTRY | pedia "Great Industry 200%" | **Badly.** Planet accounting shows `Egassem (Great Industry) +4.40`, which only doubles the basic focus part (0.2/pop). Robotic, Fusion and Industrialism bonuses are not multiplied. "200%" suggests the whole output doubles. |
| GREAT_OFFENSE_TROOPS | pedia "200%" | **Well in the numbers:** `production options` shows 12 troops for SD_TROOP_SHIP at an Egassem planet and 9 at the Ugmors planet. **Badly** in `design-create` (finding 7). |
| GREAT_SUPPLY | pedia "+2" | **Well:** planet accounting shows `Egassem (Great Supply) +2.00`. `fo targets` explains supply range per planet. |
| BAD_POPULATION | pedia "75%" | **Well:** accounting shows `Bad Population -3.00` against `Good Environment +12`. |
| BAD_HAPPINESS | pedia "-2.5" | **Well:** shown as a line in the stability accounting. |
| BAD_RESEARCH / BAD_INFLUENCE | pedia "75%" / "80%" | Number given. The influence malus never appeared as a line in the accounting, so I could not tell where it applies. |
| LITHIC | only via `fo pedia LITHIC_SPECIES_TEXT` (the growth-focus / lithic specials rule) | **Not explained** in `fo species`. Searching `fo pedia LITHIC` gave 19 hits. |
| "Artistic" | appears only in `SP_EGASSEM_GAMEPLAY_DESC` | **Not at all:** missing from the trait list, and its effect is not shown anywhere. |
| "opinion of your empire: 8.50 (target 0)" | in `fo species` | **Not explained** (why the target is 0, or what follows from it). |

`fo species` does not link to the trait pedia keys. I had to guess `fo pedia GREAT_INDUSTRY` etc. myself, and needed
8 commands to get the numbers for 8 traits.

Do the recommendations take the species into account?
- `fo targets` does. It rated every planet for EGASSEM, with negative estimated population for hostile ones. It found
  the one valuable target: Cygni I, a good (inferno) native world with "invade (> 19.5 troops)".
- `fo design` and `fo production options` do. Attack and troops are shown for the crew of the building planet.
- `fo focus` does. Its what-if tables are engine-computed and include likes and dislikes (Ugmors dislike influence
  focus: the stability column showed it, but the table had no "disliked" marker).

## 3. How the game went

- Turns played: 40 -> 60. Orders were given on 21 turns; I ended turn 60 and read the turn-61 status.
- About 200 `fo` commands in total (199 logged by my wrapper, plus `help` and `guide`).

| | Turn 40 | Turn 61 |
|---|---|---|
| Planets | 2 populated | 3 populated + 1 outpost |
| PP | 20.9 | 43.8 |
| RP | 11 | 12 |
| IP stockpile, income | 58.2, +6.4/turn | 58.3, +1.0/turn |
| Ships | 11 | 2 |

- Main moves:
  - t44: invaded the Ugmors native homeworld Cygni I (pop 15) with 24 Great troops.
  - Switched Technocracy for Industrialism, and adopted the liked Algorithmic Research, Bureaucracy, and Marine
    Recruitment (after building Military Command).
  - Outposts: D'Korsh II (lost to a Joining invasion on t54) and Techno II.
- Battles:
  - t43 Aberdeen: killed a Concord colony ship.
  - t46/t47 Pelorum (Concord capital): planet shot down, a Concord Helios and my 3 old warships all destroyed.
  - t54 D'Korsh: my Warbot died against 2 Joining cruisers; I killed 1.
  - t59 Pelorum: second attempt. A new Concord warship I could not see, plus the regrown planet defence 60, destroyed
    4 troop ships (48 troops) and 2 corvettes.
  - t60 Cygni: my Warbot died; I killed 1 Joining cruiser.
  - 2 scouts lost (t45, t58).
- Standing at the end (stats, turn 60):
  - My PP (42.8) is the highest; Integration has 26.3, Concord 22, Joining 14.5.
  - My RP (12) is the lowest or near it.
  - My military is 0 vs Integration's 980k.
  - Overall: economically ahead, militarily the weakest, at war with all three.

## 4. Findings (by severity)

**HIGH**

1. **The battle estimate uses remembered planet meters instead of the regrown values (t54/t56).**
   - Command: `fo move 2384 240`
   - Output: `WARNING: ... planet Imperial Pelorum I (defence 0 now - max 60, shield 0 now - max 8, last seen turn 46)` and
     `estimate if you fight there: UNRELIABLE ... you lose 0 of 2 ships (HP left 80 of 80)`.
   - The tool knew the planet had been unattacked for 10 turns. `fo planet 465` even said "unless attacked ... change at
     the end of the turn to: defence 6, shield 8".
   - Result: defence was back to 60, and an unseen new warship was there. I lost all 6 ships.
   - "UNRELIABLE / lower bound" is printed, but the planet part is below the lower bound the tool itself can compute.
     Expected: model at least the regrowth (or max defence and shield), and say "scout first" more strongly.
2. **Auto-explore flew a scout into enemy supply and lost it (t45).**
   - Command: `fo explore 520,1163`
   - Status: `Recon Fleet 1163 was forced to halt by a Integration blockade` at Cor γ [300], then destroyed.
   - `fo galaxy` had shown [300] as E4 supply. The guide says auto-explore "avoids known armed hostiles and enemy
     supply range".
3. **Species trait magnitudes are missing or misleading** (see section 2).
   - `fo species` prints only trait keys. The pedia says GREAT_INDUSTRY = 200%, but the game adds +100% of the
     basic focus output only, about +20% of my capital's total.
   - This matters for choices like research focus vs industry focus, or whether Fusion/Industrial Center are worth it.
     I had to reverse-engineer it from `fo planet 475`.

**MEDIUM**

4. **False "wasted PP, queue more items" advice (t56).**
   - Command: `fo production`
   - Output: `6.80 WASTED - queue more items`, while the Warbot got only 20.86 of its possible 51 PP/turn.
   - The real cause: Cygni had dropped out of supply completely. That turn there was no "SUPPLY SPLIT" line, and
     `fo empire` listed no split groups. The next turn the split warning came back.
5. **Inconsistent production allocation (t52).**
   - Command: `fo production`
   - Output: `21.90 allocated` with Warbot `32.42 PP/turn` (more than the total), plus "2.80 WASTED". Meanwhile the
     Inupiaq shipyard silently dropped to 0 PP: "2 turns left" became "3 turns left" after the supply groups merged.
   - Nothing told me an item had started starving. I found it by chance.
6. **"FREE" tech that was not free (t46).**
   - Event: `Industrial Centers [PRO_INDUSTRY_CENTER_I] has been researched - FREE: you did not pay the research for
     it (granted by your species...)`.
   - I had paid 76.8% over 4 turns. It finished exactly as `fo research` had predicted.
   - Misleading: it made me wonder whether Egassem gets industry techs for free.
7. **`design-create` troop text double-counts the species (t41).**
   - Output: `design Trooper created ... troop capacity 20 (base; x species troop modifier of the planet that builds it)`.
   - The 20 already includes the Egassem x2: 5 pods x 2 base x 2. `production options` shows 20 for Egassem and 15
     for Ugmors planets.
   - Taken literally I would expect 40, and could send too few troop ships.
8. **Policy upkeep is not shown in `fo policies` / `fo policy`.**
   - Everything says "adoption cost ... (one-time)". Bureaucracy, however, also puts −0.94 IP/turn on every planet
     (`Bureaucracy -0.94` in accounting) and costs 3 IP on each focus change.
   - The `adopt` reply did show income falling from +6.43 to +1.56, but did not say why. Over the game this was the
     main reason my income stayed around +1.
9. **A "not yet unlocked" policy does not say what unlocks it.**
   - Command: `fo policy PLC_INDUSTRIALISM`
   - It took a grep of `fo research available` to find PRO_INDUSTRY_CENTER_I. The same holds for Capital Markets and
     Feudalism, both liked by Egassem.

**LOW**

10. `fo simulate 380` with only my planet present: "You have no ships at D'Korsh; name the attackers". I could not
    estimate whether an outpost would hold against an incoming cruiser.
11. Focus what-if for the isolated Cygni showed "change of EMPIRE targets: PP +4.93", but those PP could not reach
    the capital group. The table also had no "disliked focus" marker.
12. `fo guide species` (an unknown topic) dumps the whole 30 KB guide instead of an error and a topic list.
13. Naming noise:
    - Warships with one internal troop pod are named "Troop Fleet NNNN" and get the role "warship+troops(4)".
    - The same design is called SD_SMALL_MARK_1 in `production options` and "Corvette M" in status (SD_MARK_1 is
      "Frigate Ms").
    - The `split --name` reply does not echo the name.
14. `fo production move` prints the whole queue twice.

**(a) Information I lacked:**
- Concrete trait effects, and whether Great Industry multiplies tech bonuses (found only through accounting).
- What unlocks Industrialism.
- Ongoing policy upkeep.
- Whether the enemy capital had built new ships. Expected without a scout, but the estimate should have reflected it.

**(b) Missing or refused actions:** none were really missing. Simulating my own planet without ships was refused
(finding 10).

## 5. Verified predictions

| Turn | Prediction | What happened |
|---|---|---|
| 40 | Adopt Algo Research + Bureaucracy: stockpile next turn 34.76 | 34.76 on t41 ✓ |
| 40 | SHP_ZORTRIUM_PLATE 1 turn left | researched t41 ✓ |
| 40 | GRO_GENETIC_ENG 4 turns | researched t44 ✓ |
| 40 | Troop fleet 1710 to Cygni, ETA 4 | arrived t44 ✓ |
| 40 | Fleet 540 to Aberdeen, ETA 2; 1827/1943 ETA 4 | t42 / t44 ✓ |
| 40 | Troop fleet 1990, 6 jumps through a nebula, ETA 6 | arrived t46 ✓ |
| 40 | 2 troop ships: next unit in 2 turns, all in 4 | produced t42 and t44 ✓ |
| 40 | Outpost ship to D'Korsh, ETA 3, settles on arrival | arrived t43, outpost t44 ✓ |
| 44 | Invade Cygni I: 24 troops vs 19.5, shield 0 | captured, garrison 4.5 (as reported) ✓ |
| 44 | PRO_INDUSTRY_CENTER_I 2 turns | researched t46 ✓ (but labelled "FREE", false) |
| 46 | Simulate Pelorum: I lose 1.9 of 2, enemy 0.9 of 1 (90%/91%) | t47: both my ships and the Helios destroyed ✓ |
| 46 | Warbot: next unit in 5 turns | produced t51 ✓ |
| 47 | PRO_FUSION_GEN 2 turns | researched t49 ✓ |
| 51 | Inupiaq shipyard 2 turns left | 0 PP the next turn, shown as 3 turns; done t53 after I moved it to the front ✗ (partly) |
| 53 | Simulate D'Korsh with the inbound cruiser: 100% my ship dies | t54: Warbot destroyed, 1 enemy killed ✓ |
| 54 | 2 corvettes in parallel: 2 turns | produced t56 ✓ |
| 56 | Move estimate for Pelorum: "lose 0 of 2" (UNRELIABLE) | t59: lost all 6 ships, planet took 0 damage ✗ |
| 58 | Simulate Cygni vs 2 Joining ships: I lose 100%, enemy loses 0.6 | t60: Warbot destroyed, 1 cruiser killed ✓ |
| 60 | Adopt Marine Recruitment: stockpile 58.29 | 58.29 on t61 ✓ |

ETAs (including the nebula slow-down), research and production ETAs, influence forecasts, invasion arithmetic and
battle estimates against *visible* enemies were all exact. Both failures involve remembered data or queue
re-prioritisation.

## 6. What worked well

- **Planet effect accounting** (`fo planet`): every contribution to population, industry, stability, troops and supply
  is listed by source. It was the only reliable way to learn what the species traits really do.
- **`fo focus <planet>` what-if tables**, including the transition cost and the Bureaucracy note. "Try then undo" with
  live numbers after `adopt` and `focus` worked too.
- **`fo targets`** rated planets for my species and pointed at the good inferno native world and its troop count.
  `planet` then explained the invasion and annex rules in one place.
- **Status "Needs attention"** caught everything: INVADE ready, idle fleets, wasted PP, threats with a `simulate` hint,
  stability, supply split.
- **`fo simulate`** with visible enemies was accurate. `--against` and the inclusion of inbound fleets were very useful.
- **`fo colonize` from anywhere** (fly and settle by itself) and the `ISOLATED SUPPLY GROUP` tag on queue items.
- **Per-planet troop and attack numbers** in `production options`: 12 troops on an Egassem planet vs 9 on Ugmors for
  the same design.
