# r3a - play test of the `fo` text interface (game g3a, turns 1-81)

Tester played from `fo help` / `fo guide` only (no source, no docs, no `fo py`).
Empire: Hegemony [empire 1], species Abaddoni, 3 AI opponents.

## 1. Verdict

**Yes, with caveats.** Economy, research, colonisation, annexation, policies, designs and diplomacy can all be
played well from the tool alone: by turn 81 I had about twice the PP, planets and population of any AI empire.
The caveats are all in the military/movement predictions. `fo simulate` ignores fighters and incoming enemy
fleets, the fuel figure of `fo move` was wrong once, and auto-explore stranded two scouts.
Those cost me 5 warships and the planned capture of an enemy capital. An AI that trusts the printed
"you lose 0 of N ships" will lose fleets.

## 2. How the game went

| | value at turn 81 |
|---|---|
| Planets | 12 (9 populated, 3 outposts) in 9 systems, population 103.9, 3 species (2 native planets annexed) |
| Output | 52.9 PP, 25.3 RP, influence stockpile 84.4 IP (+6.7/turn) |
| Fleet | 14 ships: 2 warships (StrikerS, robotic hull, shield 18), 9 troop ships (54 troops), 3 scouts |
| Losses | 6 ships lost (5 warships, 1 scout), 8 destroyed (1 monster, 7 Integration ships) |
| `fo` commands | about 436 (80 end-turn, 33 production, 27 research, 22 move, 17 build-ship, ...) |

Standing from `fo stats` / `fo empires` at turn 81 (me / Concord / Joining / Integration):
PP 51.7 / 24.4 / 16 / 29.1; RP 25.3 / 11 / 24.3 / 16; planets 12 / 1 / 1 / 6; population 102 / 28 / 28 / 49.5;
ships 13 / 19 / 15 / 10; military strength 4.7M / 10.3M / 6.9M / 0.3M. Strongest economy, third in military.

Course: T1-20 Propaganda, Planetary Infrastructure, colony ship on the neighbouring system, annexed natives
(Mu Ursh, 14.5 IP), History Analyser. T20-40 outposts, saved IP and annexed a research species (141.9 IP),
RP 13 -> 19. T43-51 killed a Dyson Forest guarding a 17-pop planet (lost 2 ships). T45-71 Regional Admin,
five colony buildings, Industrialism, PP 21 -> 43. T67-79 attack on Integration's capital: the 3-ship fleet
shot the planet to 0 defence/shield and killed 4 ships, then was destroyed by a returning fleet. The troop
ships were pulled back in time and are intact. All three peace proposals (T62) were refused.
The machine was restarted at turn 81; the game resumed from autosave, unsent orders of that turn were lost
(as the guide documents). I stopped playing there.

## 3. Findings

### HIGH

**H1. `fo simulate` leaves fighters out, and its headline numbers were 2.4-3.3x too low on damage taken.**
T43 `fo simulate 130`:
```
damage that gets through shields, whole turn: you deal ~456, you take ~72
expected result: you lose 0 of 2 ships (HP left 224 of 296) ...
at this rate the enemy lasts about 2 more turn(s) after this one; you about 4
note: fighters/hangars are present and NOT modelled (they add damage from bout 2 on)
```
`fo combat 2`: "fighters launched 12, dealt 120 in 24 shots", total taken 174 (HP left 122). I would have lasted
under 2 turns, not 4. T50 `fo simulate 130`: "you take ~18 ... you lose 0.5 of 4 ships"; actual: took 60 (all
from fighters), lost 2 of 4. The note is honest, but the fighter data is known (`fo fleet 848` prints
"18 x1 +fighters 3x5") and fighters were 70-100% of the damage. Expected: model them, or print no
"you lose"/"you last" figure when they are present.

**H2. `fo simulate` cannot include an enemy fleet that is about to arrive.**
T78 status: "At Mirphak [5]: Next turn enemy ships arrive!". `fo simulate 5` then printed
```
enemy: Integration(E4) - 2 ships (0 raw dmg/bout, 256 HP) + 1 planet (0 dmg/bout, 1 defence+shield+infrastructure)
damage that gets through shields, whole turn: you deal ~489, you take ~0
expected result: you lose 0 of 2 ships
```
The arriving fleet [625] (144 dmg/bout, 376 HP) was visible and listed under "Fleets heading here" in
`fo system` two turns earlier. T79: both my Raptors destroyed (took 576). There is `--with <my fleet>` but no
`--against <fleet>`, and the estimate does not add known inbound hostiles or warn about them.

**H3. `fo move` fuel figure was wrong; the fleet ended at 0 fuel inside enemy territory.**
T74 `fo move 1388 5`: "3 jumps, 209.1 uu, ETA 4 turns (speed 60), fuel needed 1 of 2". T76 `fo fleets`:
"Battle Fleet 1388 ... 0/2 ... in transit Seren [220] -> Mirphak [5]". `fo galaxy --near 185` at T76 showed
Doow-tsae as supply "E4"; `fo path 105 5` at T67 had marked only Seren and Mirphak as outside my supply.
Nothing warned that the route crossed a system whose supply was contested or had changed hands. With 0 fuel
the fleet could not withdraw when H2 happened. Expected: correct fuel, or "fuel 1-2, Doow-tsae is contested".

**H4. Auto-explore stranded two scouts at 0 fuel; the guide says it "minds its fuel (returns to supply to refuel)".**
T17: "fleet Scout Fleet [425] waits at Crypto [115] for fuel (0; +0.1 per turn outside supply): no unexplored
system or supplied system is within its fuel range". It could move one jump again at T27.
T32 `fo explore 435 --bold`: "waits at Fixas [170] for fuel (0; ...)". It sat there until T52.
A third scout did turn back at fuel 2 (T20), so the logic exists but spends the last fuel point on dead ends.

**H5. Stale and cloaked monster: orders accepted without warning, estimate printed as "100%".**
The Dyson Forest at Alshat δ was seen once (T5, via a derelict-scout special): 88/112 HP, stealth 25; my
detection strength was 10 until T43.
- T22 and T27 `fo simulate 130 --with ...`: "enemy: monster - 1 ship (18 raw dmg/bout, 88 HP) ... chance the
  enemy is wiped out this turn: 100%". The age note was there ("remembered from turn 5"). At T43, once
  visible, it had 1000/1024 HP. Nothing says that this monster type grows.
- T29: my fleet arrived and saw nothing. `fo system 130` said correctly "you are there now and do not see it:
  it left, died or is cloaked", but did not use what the tool knew: remembered stealth 25 vs my strength 10.
- T35 `fo colonize 1538 140`: "OK: ship Jyeshta [1533] will establish an outpost on Alshat δ II [140] next
  turn." T36: "failed to establish a colony or outpost ... because there are neutral armed ships in system."
  `fo targets` still listed "monster 18 dmg" for that planet, so the data for a warning was at hand.
- `fo fleet 848` (T5) said "Repair pending ... +24 HP"; between T44 and T49 it went 544 -> 824 (56/turn).
  The sim's "enemy lasts about 2 more turns" does not include regeneration.
Cost: an outpost ship idle T29-T36, an 8-turn redirect, and the wrong fleet size sent.

### MEDIUM

**M1. Attack numbers in `fo production options` / `fo design-create` ignore the species of the building planet.**
T17 `fo production options 110` (Mu Ursh planet, GREAT_WEAPONS): "SD_LARGE_MARK_1 ... attack 36". The ship built
there (T22 `fo fleet 1388`): "30 x1, 30 x1", damage/bout 60. T70 `fo design-create StrikerS ...`: "damage/bout
108"; built at Baal-Samem (T78): "48 x1, 48 x1, 48 x1" = 144. The guide says these numbers are "what a ship
built today really gets - researched refinements and your species' skills included". A 67% / 33% error on the
figure that decides where to build. `fo species` gives the trait name only, no number.

**M2. Wrong reason for "annexation not possible".**
T29 and T30 `fo planet 60` (natives, my scout in the system, system outside my supply):
"annexation currently NOT possible. Missing: the planet was conquered last turn (wait a turn)."
The planet was never conquered; the real blocker (not in my supply network) was not named. T23 gave the same
text plus "you cannot see the planet now". I only knew what to do from `fo help annex`.

**M3. `fo targets` recommends colony ships of a species that cannot colonise.**
T52/T81: "Pirene β I [20] ... colony ship of SP_GISGUFGTHRIM (pop 6)", "Russell II ... (pop 15)".
`fo species SP_GISGUFGTHRIM`: "can colonize: no"; `fo production options 250` offers no BLD_COL_GISGUFGTHRIM.

**M4. Ship speed and stealth change in some regions without any explanation; ETAs slip.**
T24 `fo ship 853` (scout): "speed 55" (design 75). T27 `fo move 1388 130`: "ETA 2 turns (speed 40)" for 60-speed
ships. T30 `fo fleet 1478`: "speed 40 ... stealth 25" (design 60 / 5). T51 `fo fleets`: scouts at "38".
Status showed "Colony Fleet 1478 -> Stidda, ETA 4 turns" on both T29 and T30. `fo system 215` shows nothing
(no field, nebula or storm). T36: `fo path 130 115 --speed 60` said 6 turns, `fo move` said 9, it took 8.
Expected: a line naming the cause, and `fo path` using the same speed as `fo move`.

**M5. Some content has no effect numbers, so the decision is blind.**
T11 `fo tech LRN_ALGO_ELEGANCE`: summary "Improves Research" plus flavour text only (other techs do give
numbers, e.g. PRO_FUSION_GEN "0.05 per Population"). T45 `fo building-type BLD_REGIONAL_ADMIN` and
`fo pedia`: only "Acts like an Imperial Palace ... for purposes of distance-dependent planet stability";
`--raw` prints the FOCS location condition, not effects. I paid 108-120 PP for it and still cannot say what
else it gave (slots, supply, influence).

**M6. Species opinion and annex cost are not projected; "try before you commit" does not cover them.**
T29 I adopted PLC_TECHNOCRACY (liked by the natives) to lower the annex price. `fo species` stayed "opinion of
your empire: 0 (target 0)" that turn and the next, cost 158.1 -> 163.8. By T35 the cost was 131.2 at higher
population. Nothing shows the cost after an adoption or its trend (pop x 1.1^stability rises every turn), so
I could not decide whether to switch the capital to influence. I held ~100 idle IP for 15 turns.

**M7. One colony takes 7-8 commands over ~15 turns, and nothing can be chained.**
`build-ship` -> (wait) `move` -> `stance passive` -> (wait) `colonize` -> (wait) `build BLD_COL_x` -> (wait)
`focus`. No "move then colonise" order, new outpost ships are always `defensive` (the guide tells you to set
them passive every time), and new colonies always start with industry focus.

**M8. A queued item cannot be moved to another planet; removing it loses the progress.**
T41: to build the Raptor at the planet with better pilots I had to `fo production remove 0`
("Progress already made is lost", 9%). Same at T28 when swapping a design at 0%.

### LOW

- L1. T8 and T40 event text: "Baal-Samem I [110] has been annexed by ERROR."
- L2. Premade designs have two names: `fo production options` / `build-ship` say SD_LARGE_MARK_1, SD_MARK_1;
  queue summary, events and `production move` say "Cruiser Ms", "Frigate Ms".
- L3. THREAT line repeated T72-T81 with new fleet ids every turn ("[565],[2273],[2278].." then
  "[565],[2353],[2358].."), and "2 armed fleets (6 ships)" became "6 armed fleets (6 ships)". Cannot tell
  whether it is the same force.
- L4. T48 `fo research add A B C D LRN_XENOARCHAEOLOGY`: "ERROR: unknown tech" / exit 1, yet the four valid
  techs were queued. The guide says an ERROR leaves the state unchanged.
- L5. No attention line for negative influence income (T48 "-1.56/turn", T58, T61: "Needs attention (0)").
- L6. T1 `fo explore 425,435` with one known unexplored system: second scout "NOT started ... AUTO-EXPLORE
  ENDED"; needed a manual move and a second `explore` two turns later.
- L7. `fo empires` PP/RP columns lag `fo status` by one turn (T10: 16.2 vs 17.31), not labelled.
- L8. T42 `fo simulate 130`: "No known hostile ships ... nothing to simulate" while `fo system 130` listed the
  remembered monster; at T27 the same command did use the remembered fleet.
- L9. `fo policy PLC_INDUSTRIALISM`: "boost to Target Industry of 25%". The what-if view right after adopting
  showed capital target 24.4 -> 26.5 and Baal-Samem 7.2 -> 8.6 (9-19%). The what-if was right, the text misleads.
- L10. Width/noise: `fo targets` rows exceed 300 characters with 3 species; `fo species` prints 14 foci and
  ~40 like/dislike keys per species on single lines. I piped most listings through `cut`.

## 4. Verified predictions

| Turn | Prediction (command) | What happened | OK |
|---|---|---|---|
| 1 | scout ETA 2 turns (`move`) | arrived T3 | yes |
| 1 | "expected next turn: 16 IP" (`adopt`) | 16 at T2 | yes |
| 1 | scout 2 turns, outpost ship 7, outpost base 11 (`production`) | T3, T8, T12 | yes |
| 1 | GRO_PLANET_ECOL 2 turns, PRO_ROBOTIC_PROD 9 (`research add`) | T3, T10 | yes |
| 10/15/52/73 | next-turn IP 10.82 / 19.83 / 22.90 / 47.57 (`adopt`) | exact each time | yes |
| 13 | History Analyser "6 turns left" | produced T19 | yes |
| 17 | SD_LARGE_MARK_1 attack 36 at Baal-Samem (`production options`) | 60 | no (M1) |
| 22 | fleets ETA 4 and 5 turns to Betelgeuse | T26 and T27 | yes |
| 22/27 | monster 88 HP, "wiped out this turn: 100%" (`simulate`) | invisible at T29; 1000 HP at T43 | no (H5) |
| 25 | outpost ship ETA 8 turns to Stidda | arrived T34 (9) | no (M4) |
| 28/36/45/45 | Lancer 4 turns, drydock 5, BLD_COL 6, Regional Admin 9 | T32, T41, T51, T54 | yes |
| 36 | outpost ship to Crypto: `path` 6 turns, `move` 9 turns | arrived T44 (8) | no (M4) |
| 39 | annex for 141.9 IP | annexed T40, stockpile 143.9 -> 8.2 | yes |
| 43 | "you deal ~456, you take ~72", enemy left 544 (`simulate`) | dealt 456, enemy 544; took 174 | half (H1) |
| 44 | Lancer ETA 5 turns to Alshat δ | arrived T50 (6) | no (M4) |
| 47 | focus what-if: Baal-Samem industry target 4.95; Pirene β III influence +0.98 | 5.0 and +1.47 at T55 | yes |
| 49 | "you deal ~785, you take ~72" (`simulate`) | dealt 792; took 174 | half (H1) |
| 50 | "you take ~18 ... lose 0.5 of 4 ships" (`simulate`) | took 60, lost 2 | no (H1) |
| 46/58 | outpost ships ETA 8 and 6 turns | T54, T64 | yes |
| 57 | "Repair pending ... +101 HP -> 208/208" (`fleet`) | repaired T58 | yes |
| 67 | 9 troop ships "7 turns left" | T75 (8; I queued two items ahead later) | about |
| 70 | StrikerS: shields 18, damage/bout 108 (`design-create`) | shield 18; damage 144 | half (M1) |
| 74 | "ETA 4 turns ... fuel needed 1 of 2" (`move`) | arrived T78; fuel 0/2 at T76 | half (H3) |
| 77 | Mirphak, data from T66: "you take ~135, lose 0.0 of 3" (`simulate`, age noted) | took 496, lost 1 | no (stale) |
| 78 | "you take ~0, lose 0 of 2" (`simulate`) | lost 2 of 2 | no (H2) |

Production/research completion times, influence projections, focus what-ifs and repair forecasts were right
every time (apart from my own queue changes). Damage dealt by my ships was exact. Every miss is in damage
taken, losses, ETA inside the slow regions, fuel, or species-dependent ship stats.

## 5. What worked well

- `fo guide` plus `fo help` are enough to start; the opening list of techs and policies is sound.
- `fo status` "Needs attention": idle colony ships, wasted PP/RP, "ANNEX ... can be annexed NOW for 14.5 IP",
  queue running dry, threats next to my territory. The ANNEX line found both of my best acquisitions.
- Influence projections after `adopt` / `focus` were exact to two decimals; `fo focus <planet>` what-if table
  (including "change of EMPIRE targets") made every focus decision easy.
- `fo planet` effect accounting ("what contributes to the main meters") explains stability, troops, supply.
- `fo policies` marks LIKED/DISLIKED per owned species and says why a policy is blocked.
- Fog-of-war labelling is consistent: "ALL VALUES BELOW ARE OLD: last detailed sighting on turn 16",
  "LAST SEEN turn 5 ... it left, died or is cloaked", notes about remembered data in `simulate`.
- `fo combat <id>` per-ship table (dealt/took/shots, fighters separately) made the losses understandable.
- Error messages name the fix: wrong slot type in `design-create` lists the slot order; unknown tech suggests
  the right key; `fo move` in transit explains "cannot reverse mid-lane"; `fo undo` says what it did.
- `fo move` warns about armed hostiles at the destination and prints an estimate; mixed-ETA warning for
  several fleets; `fo explore` explains why it stopped ("inside the supply range of empires you are at war with").
- `fo targets` with per-species environment and estimated population (apart from M3).
- `end-turn --brief`, `hold`, `mute`, `notes` keep the routine turn at one or two commands.
