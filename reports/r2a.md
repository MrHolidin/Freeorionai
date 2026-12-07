# Play-test report r2a — `fo` CLI for FreeOrion

Tester: AI agent, no prior knowledge of the interface. Game `r2a`, empire Hegemony (species Abaddoni), 36 systems, 3 AI opponents.
Played turn 1 → turn 63 using only `fo` (one use of `fo py` as a probe, see M1). No source code was read.

## 1. How the game went

| | T1 | T20 | T40 | T63 |
|---|---|---|---|---|
| planets (populated / outposts) | 1 / 0 | 2 / 1 | 3 / 6 | 3 / 9 |
| PP / RP | 14 / 5 | 22.8 / 16 | 26 / 13 | 35.4 / 13 |
| IP stockpile (income) | 20 (+3) | 86 (+8) | 120 (-1) | 60 (-2.3) |
| ships | 4 | 4 | 4 | 7 (4 robo-hull warships) |

- Start in a dead-end pocket of 7 systems; the only exits are through a guard monster (Sentinel, 6680 HP, 125 dmg/bout) and
  through the empty system La next to Concord's capital.
- T4 colony ship settled Hocotate II (found by the derelict-scout special on T2). T9–T62: ten outposts founded with outpost
  ships/bases, one of them upgraded with `BLD_COL_ABADDONI`, a second upgrade queued.
- Policies: Propaganda T1, Planetary Infra T5, Bureaucracy T7, Centralization T10–T20, then swapped to Colonization (+Bootstrapping),
  Industrialism T42.
- Lost 4 scouts: one to the Sentinel (warned), two to enemy home planets in systems I entered unexplored (not warned),
  one sacrificed on purpose at Concord's capital for intelligence.
- Peace proposed to all three AIs on T11: all refused (reported correctly next turn).
- T40 a scout sacrifice showed Concord's home fleet (270 dmg/bout). No conquest was realistic with 13 RP / 30 PP; I built
  4 robo-hull warships for defence. T57 two of them killed a Concord scout at La. T58 the THREAT line announced a Concord stack
  (300 dmg/bout, 880 HP) heading to La; I retreated in time.
- T51 outpost at Vega γ (6 jumps out) unlocked the Regional Admin location, but the building got 0.9 PP/turn for 8 turns because
  Vega γ was a separate supply island (see B2). After `CON_ORBITAL_CON` (T58) it connected; the building is 70% done at T63.
- Final standing (public stats T63): I lead in planets (12 vs 1/1/3) and PP (35 vs 22/16/27), I am last-but-one in RP
  (13 vs 11/24/18) and roughly level in military strength. ~125 IP sat unused for 30 turns because I found no way to spend
  it (annexation blocked for an unexplained reason, no free slots).

## 2. Verdict: is the interface sufficient to play well?

**Mostly yes for the routine game, no for several strategic decisions.**
Everything needed for a normal turn (status, queues, movement, colonising, designs, policies, combat reports) works, is fast,
and the predictions I could check were almost all right (section 7). I never hit a crash or a hang in 63 turns.

It is not sufficient to play *well* because several decisions had to be made blind or from outside knowledge:
- why a native planet cannot be annexed (the error is a catch-all that names three causes, none of which applied);
- which adopted policy blocks another one, and why a policy what-if shows no effect;
- where a location-restricted building (Regional Admin) can be built — I only found it because I already knew the
  "6 jumps from the capital" rule from the real game;
- supply *connectivity*: `galaxy`/`empire` show "in my supply" for a disconnected island, and `fo build` accepts an item
  there that then receives almost no PP;
- unexplored systems inside an enemy's supply range are not flagged as dangerous by `fo move`; this cost two scouts.

## 3. BUGS (wrong / contradictory output)

### High

**B1. Annexation refused with a catch-all reason that does not match the situation.** T29 and T32.
```
$ fo annex 370          (T32, stockpile 126.4 IP, my warship parked in the system, system "in YOUR supply network")
ERROR: planet Vega α I [370] cannot be annexed now (cost would be 122.3 IP; you have 126.4 IP). Missing: it was
conquered/annexed/colonised last turn, has rebel troops, or its system is not supply-CONNECTED to one of your established planets.
```
`fo system 65` on the same turn says `Supply: in YOUR supply network`; the planet is unowned natives that were never touched.
`fo planet 370` repeats the same sentence. None of the three listed causes is verifiable, so the real blocker stays unknown.
On T29 (before I had the IP) the same sentence was shown and did not mention that IP was also short in the "Missing" part.
Result: 120+ IP unused for 30 turns.

**B2. Supply island shown as normal supply; build order accepted without warning.** T51–T59.
```
$ fo build BLD_REGIONAL_ADMIN 145 --front          (T51)
OK: queued #0 building Imperial Regional Administration [BLD_REGIONAL_ADMIN] at Vega γ I [145] - 0.93 PP/turn, 0% done, 147 turns left (cost 132 PP, min 6 turns)
```
The item is first in the queue, 31 PP are available, max rate would be 22 PP/turn. `fo galaxy` shows `me` for Vega γ,
`fo empire` lists it under "supply range covers 8 systems", `fo production options 145` offered the building.
The only clue is "147 turns left". Cause (found by hand): La [340] between Vega β and Vega γ was outside supply, so Vega γ
was a separate resource group. Nothing in `galaxy`, `empire`, `system`, `production` or the `build` reply says "not connected
to the capital's supply group". On T60, after `CON_ORBITAL_CON`, the same item jumped to `22 PP/turn, 5 turns left`.

**B3. Displayed influence income is the change just applied, not the coming one; ±1 swings attributed to a policy that is not adopted.**
Status T45 `income -1.09/turn`; stockpile 101.90 → 99.82 on T46 (-2.08). T49 `-2.14`; 93.48 → 90.35 (-3.13). T50 `-3.15`;
90.35 → 88.15 (-2.20). T57 `-2.25`; 74.83 → 71.59 (-3.24). T58 `-3.25`; 71.59 → 69.34 (-2.25). In each case the delta equals
the income printed on the *following* turn. `fo empire` prints the same number as "expected stockpile next turn".
The swing itself is explained by `fo planet 30` like this (T46; T50 shows the entry twice):
```
target influence: Propaganda Broadcasts -1.00; Imperial Palace +3.00; Bureaucracy -0.79
target influence: Propaganda Broadcasts -1.00; Propaganda Broadcasts -1.00; Imperial Palace +3.00; Bureaucracy -0.80   (T50)
```
Propaganda was de-adopted on T20 (`fo policies` T46 lists only Bureaucracy, Colonization, Industrialism, Planetary Infra).
The label is wrong, so the cause of the -1 IP stays unknown.

### Medium

**B4. `research available` lists techs that cannot be queued.** T14.
`fo research available` shows `Banforo Resequencing [TECH_COL_BANFORO] SPY 1 1 ... Unlocks an extinct species` (also KILANDOW,
MISIORLA) among "28 researchable techs". `fo research add TECH_COL_BANFORO --front` →
`NOT QUEUED: Banforo Resequencing [TECH_COL_BANFORO] (the game refused; it may not be researchable).` They stayed in the list all game.

**B5. `research add <TECH> --pos N` / `--front` misbehaves when a prerequisite is already queued.**
- T43: `fo research add PRO_EXOBOTS --pos 1` printed only `OK: Nanotech Production [PRO_NANOTECH_PROD] queued at position 0`;
  Exobots stayed at position 2. T44 repeat: `OK: Exobots [PRO_EXOBOTS] queued at position 2` (asked for 1).
- T58: `fo research add SHP_WEAPON_1_3 --front` → `queued at position 0 (… 2 turns left)`. Then
  `fo research add SHP_WEAPON_1_4 --pos 2` printed `OK: Mass Driver 3 [SHP_WEAPON_1_3] queued at position 1 (… 4 turns left)`:
  the already-queued prerequisite was moved from 0 down to 1, undoing the previous command. The reply never mentioned
  SHP_WEAPON_1_4 itself (it landed at position 3).

**B6. Batch ETA shown as the item's ETA.** For `x2 one after another` items the status line prints the time for the whole
batch as if it were the next delivery: T21 `Outpost Ship 4 turns left` → ship produced T22; T37 `Outpost Ship 4 turns left`
(`current unit 98.5% done, all finished in 4 turns`) → produced T38; T43 `RoboWar 5 turns left` → produced T44.
There is no "next unit in N turns" anywhere, so I could not plan the escort/arrival of the first ship.

**B7. `--raw` is advertised but rejected.** T41.
`fo building-type BLD_REGIONAL_ADMIN` ends with `(add --raw to see the exact scripted conditions and effects)`;
`fo building-type BLD_REGIONAL_ADMIN --raw` → `ERROR: unknown option --raw for 'building-type'. Usage: fo building-type <BUILDING>`
(same with `--raw` before the key). This was exactly the case where I needed the location condition.

**B8. `fo policy` says "available" while `fo policies` says "blocked".** T20:
`fo policies` → `Colonization [PLC_COLONIZATION] … blocked (prerequisite policy missing or excluded by an adopted policy)`;
`fo policy PLC_COLONIZATION` → `… adoption cost 10 IP (one-time) | available`, no exclusion mentioned. Same for
Centralization and Metropoles on T33. (It turned out Centralization and Colonization exclude each other — found by trial.)

**B9. Enemy capital shown as an unowned, colonisable planet.** T41, after two combats against it:
`fo planet 80` → `Planet Stronghold Kalas I [80] … owner: nobody … no population (outpost or empty planet) … stealth 65536 …
unowned: can be claimed with an outpost ship (any planet type)…` while `fo combat 5` lists it on side Concord(E2) with
`defence+shield+infrastructure 103/103` and `fo empires` gives Kalas as Concord's capital. `fo system 75` is better
("probably theirs"), `fo planet` should not suggest outposting it.

### Low

**B10.** Sitrep text `the Hegemony [empire 1] fleet Recon Fleet 773 [773] was forced to halt by a ERROR blockade.` (T8, monster blockade).

**B11.** Undoing a de-adopt prints a cost that is not charged: T13 `fo undo 1` →
`OK: Centralization [PLC_CENTRALIZATION] will be adopted for a one-time cost of 15 IP. Influence stockpile 32.27 IP, expected next turn: 39.72 IP`.
The forecast is right (nothing was charged), the "cost of 15 IP" sentence is wrong.

**B12.** "X has been unlocked and can now be adopted" arrives one turn late: Technocracy was adoptable in `fo policies` on T8,
event on T9; Industrialism adopted on T42, "unlocked" event on T43.

**B13.** Guide says new warships appear with stance obstructive; they are aggressive (T55:
`Fleet Guard1 [1659] already has stance aggressive; nothing changed.` on a fleet whose stance I never set).

**B14.** `fo orders` lists some orders twice: T60 `[5] split ships [1654] into new fleet 1998` / `[6] split ships [1654] into
new fleet 1998`, and `[2] enqueue 2 x ship design 2003 …` / `[3] … (follow-up order)`.

**B15.** `fo production options` on T31 listed Hocotate I [380] under Abandon Outpost although its colony building had just
completed; `fo planet 380` on the same turn showed "no population (outpost or empty planet)" with the building present.
It became a colony on T32. Harmless but confusing for one turn.

No crashes, hangs or exit-status-3 errors in 63 turns.

## 4. MISSING INFORMATION

### High
- **M1. Real annexation condition.** See B1. `fo help annex` lists requirements, all of which held. `fo pedia annex` returns
  only a tooltip template. Via `fo py` I could see `canAnnex`/`annexationCost` exist on the module but not the condition.
- **M2. Supply groups / connectivity.** No command tells whether two of my supplied systems are connected, or which systems
  form the capital's resource group. `fo galaxy` supply column should distinguish "me (capital group)" from "me (isolated)".
  Also missing: projected supply range per system (who wins a contested system, what range I would need to cover La).
- **M3. Location rules of buildings.** `fo building-type BLD_REGIONAL_ADMIN` says only "cannot be enqueued at any of your
  planets right now (location requirements not met or already built)". The actual rule (distance from the palace) is not
  stated anywhere; `--raw` does not work (B7).
- **M4. Policy exclusions and prerequisites.** "blocked (prerequisite policy missing or excluded by an adopted policy)" never
  names the policy. `fo policy X` has no "excludes / requires" line.
- **M5. Danger of unexplored systems.** `fo galaxy` showed system 75 as inside E2 supply, but `fo move 445 75` printed no
  warning (T10 → scout killed T11 at Kalas; same pattern T54 → scout killed T55 at Albans [0], Joining's capital).
  Re-checked on T63: `fo move 1090 260` (unexplored, supply column `E4`) warns about Trax on the route but says nothing
  about the destination. A capital planet with defence is the most
  likely content of an unexplored system deep in enemy supply. The T40 warning for Kalas listed only one remembered ship
  (12 dmg) and not the planet that had already shot my first scout for 30.

### Medium
- **M6. Why a what-if shows nothing.** T13: de-adopt Centralization + adopt Metropoles left all capital targets unchanged.
  The policy text has a "not more than 1/4 of populated planets" clause; the interface does not say "0 planets qualify".
- **M7. Slot economics of PLC_SYSTEM_INFRA** (80 IP, "grants 1 slot" but needs a free economic slot itself): net effect not
  derivable from the text; too expensive to try.
- **M8. Outpost supply range before settling.** `fo targets` has no "supply range if outposted" column. I picked a medium
  planet at Vega β and at Vega γ; both give range 0, which is why La stayed uncovered (B2). Planet-size modifiers are only
  visible after owning the planet.
- **M9. Enemy planet troops/defence unknown even after combat.** The combat report gives one merged number
  ("defence+shield+infrastructure 103/103"); troops never. An invasion cannot be planned without sacrificing ships or
  researching detection, and nothing says which of the two is needed (the planet's stealth is shown as 65536).
- **M10. Meaning of `MILITARY_STRENGTH_STAT`.** It is the only military comparison available; no formula given. I reverse
  engineered roughly (damage × HP × 9) to estimate the enemy fleet.
- **M11. Tech effects that depend on species skill.** `LRN_NASCENT_AI` says "+1 research on all planets"; with BAD_RESEARCH
  the capital got +1 but research per planet is otherwise opaque until after the fact.

### Low
- M12. `fo research available` has no column for "what it really gives me" (it is a one-word summary); every candidate needs
  a separate `fo tech`.
- M13. `fo targets` keeps listing a planet for which a colonise order is already issued this turn.
- M14. Odd accounting labels: `target industry: … Cultural Archives +12.50` on T23 (was +10.00 on T1) with no explanation.

## 5. MISSING or AWKWARD ACTIONS

### High
- **A1. No route control for `fo move`.** T50: `fo move 1758 120` chose the geometrically shortest route straight through
  the Sentinel and Integration's home system (it did print two warnings). The safe route had to be flown in stages
  (`move … 140`, then nine turns later `move … 120`). Needed: `--via <system>` or `--avoid-danger`, and queued waypoints.

### Medium
- **A2. No way to delete or rename a design.** A mistaken design (my `RoboOutpost`) stays in `fo designs` forever.
- **A3. Annex/invade of low-visibility natives.** Wezen γ IV is "not visible now because its stealth 45 exceeds your
  detection strength 10". The text is good, but `fo targets` still rates it "invade (> 15.8 troops)" as a best use.
- **A4. Multi-unit items cannot be split.** To replace the second unit of a `x2` batch with a newer design I had to remove
  the whole item (T60) and lose its progress; `fo production quantity` exists but there is no "finish current unit only".
- **A5. Diplomacy is one-shot.** Proposals expire each turn and AIs only answer with canned chat; there is no way to see an
  AI's attitude or what would make peace acceptable.

### Low
- A6. `fo hold` must be released (`--off`) before moving, otherwise the fleet stays flagged; `fo move` could clear it.
- A7. No "repeat/until" helper for uneventful turns; I once ended two turns in one call and wasted 7 PP because the first
  status carried a PRODUCTION warning I did not read (T47). `end-turn` could refuse (or need `--force`) when PP/RP would be wasted.
- A8. `fo research add` of several techs with `| head -1` style post-processing is needed because each prints a long line; a
  `--quiet` flag would help.

## 6. NOISE / efficiency

### Medium
- **N1. `fo planet`** prints ~20 long lines; the "what contributes" block is the valuable part but influence, stability and
  supply are buried in one line each of up to 400 characters. I used `grep`/`sed` on almost every call.
- **N2. `fo policies`** rows are >200 characters wide (status text is long and repeated on every row).
- **N3. Every `fo move` prints the same explanatory tail** (route line is useful; warnings are useful; the "Compare before
  going in… undo with…" lines repeat on each warning).
- **N4. Status "STATIONARY FLEETS" / "OUTPOST SHIP waiting"** fire for a fleet on the very turn it arrives or is built,
  which is the normal moment to give it orders; they are only noise once per ship but there are many ships.

### Low
- N5. `fo rules` dumps ~80 raw rule keys; only 3–4 matter to a player.
- N6. `fo species` description paragraph (lore) is long and cut mid-sentence with "…"; likes/dislikes are what matters.
- N7. `fo research` "notes / unlocks" column repeats "no RP left this turn (items above use it all)" on every row.
- N8. `fo production remove` leaves a "REMOVED" row and a "WASTED" warning until other items are added; fine, but the
  subsequent `build` reply does not confirm the waste is gone (one has to call `fo production` again).

## 7. What worked well

- Predictions that I verified and that were right: every fleet ETA (15+ moves, e.g. T41 "ETA 9 turns" → arrived T50);
  fuel use (T42 "fuel needed 2 of 8" → 6.1 left on arrival); research ETAs (T14 "5 turns" → T19, T22 "8 turns" → T30);
  single-item production ETAs (T10 "6 turns" → T16, T26 "5 turns" → T31, T48 "7 turns" → T55); policy adoption stockpile
  forecasts (T5, T7, T20, T42); focus-change forecast (T32 "-0.69/turn" → -0.70).
- Try-before-commit really works for policies and focus (`fo focus <planet>` table, adopt → look → `fo undo`).
- Warnings that saved or would have saved ships: monster on route (T7, T50), `THREAT: armed Concord fleet … heading to La`
  (T58), "estimated max population … is -3 - the colony would die out" on a hostile-planet colony building (T31).
- Error messages for wrong ids, wrong system, missing shipyard, missing slot, invalid focus are specific and say what to do.
- `fo targets`, `fo combat <id>`, `fo fleet <enemy>` (per-ship weapons) and `fo design-create` feedback (cost, HP, damage
  with current upgrades) are the right level of detail.
- `fo guide` is accurate enough to start playing immediately; `end-turn --brief` keeps routine turns to one short screen.
