# Play-test report r2b: mid-game war through the `fo` CLI

Tester took over empire Hegemony [empire 1] in game `r2b` at turn 70 and played to turn 105 (35 turns), using only `fo` commands
(plus `grep`/`cut` on their output). `fo py` was never used (my sandbox's permission layer refused it, so every finding below was
obtained with the normal commands). No source or files under `/home/user/foai` were read.

## 1. How the game went

| | turn 70 (inherited) | turn 105 |
|---|---|---|
| planets / population | 5 / 38.2 | 8 / 63 |
| industry / research | 28.7 PP / 16.8 RP | 35.6 PP / 17.4 RP |
| warships | 1 (HY Atlas) | 11 (2 Atlas, 1 Lancer, 8 LancerS) + 28 troops afloat |
| `MILITARY_STRENGTH_STAT` | 186,624 (3rd of 4) | 38,941,560 (1st) |
| `SHIPS_DESTROYED` stat | 4 | 48 |
| own ships lost | - | 2 scouts, no warship |

- Economy: swapped two useless policies (Capital Markets, Algorithmic Research) for Bureaucracy and Colonization, later Marine
  Recruitment for Flanking, added Continuous Scanning in the military slot that opened; removed a disliked building from the queue;
  rebuilt the 113-item research queue around Force Field -> Laser 2-4 -> Orbital Construction -> Neutron Scanner; one planet to
  influence focus when income went negative. Honest result: PP only +24%, almost all of it from the annexed planet; there was no
  cheap economic lever in this position.
- Designs: `Lancer` (static multicellular hull, laser, 2x zortrium, 2 tanks), then `LancerS` with Defense Grid once Force Field
  arrived (the decisive design: enemy 30-damage shots did 12), `HopliteS` (robotic, not built). Troops: premade 10-troop design.
- Battles (all deliberate except the first): Keeta t70-76 (siege of a hidden Joining outpost; 3 unarmed ships killed), Caroli t78
  (3 kills), Ajax delta t84-85 (4 ships vs 3 Joining warships: 2 killed, third fled, then 3 troopers), **Ajax epsilon t92-94**
  (6 ships vs Concord's 5-warship main fleet + 2 armed planets: all 5 destroyed plus a comsat and a reinforcing warship, no loss), Caroli t97
  (6 troopers), Ajax epsilon t98 (4 Joining warships destroyed), Ajax delta t100, Asvins t102-103 (Joining home system: 8 ships).
- Captures: **Ajax epsilon II** (Concord colony, pop 16) annexed for 48.5 IP on t94->95 after its guard fleet was destroyed and
  supply flipped; **Asvins I** (Joining colony in their home system) invaded with 12 troops vs 9.6 on t104->105;
  outpost Ajax delta I founded t76 and upgraded to a colony t99.
- Defence: troop fleet pulled out of Caroli twice one turn before enemy stacks arrived (thanks to the THREAT lines); Vulcan
  drydock built as forward repair base.
- Diplomacy: 5 peace proposals (t70 to all three, t89 to Joining and Integration), all refused; refusals were reported clearly.
- Fleet handling used: merge, split (--name), all stances, hold, multi-fleet move, fuel check via `fo move`/`fo path`.

## 2. Verdict

**Yes, the interface is sufficient to wage war competently - but only if the player distrusts several displays.**
Movement ETAs, research/production ETAs, IP forecasts, part values, the annex forecast and the combat reports were accurate, and
the THREAT / move warnings arrived in time to act. I won every battle I chose and took two planets.
Against that, four outputs were wrong in ways that directly drive war decisions: ship HP is shown higher than it is (B1), the
invade command predicted FAIL for an invasion that succeeded and the guide's "shield must show 0" rule can never be met during a
siege (B2), enemy planets I cannot currently see are presented as unowned colonisation targets even after they shot at me (B3),
and `fo system` once left the enemy main fleet out of its fleet table (B4). There is also no combat forecast that accounts for
shields, so the raw "your fleet vs theirs" numbers made one-sided fights look even and every engagement had to be worked out by hand (M1).

## 3. BUGS (wrong / contradictory output)

### High

**B1. Ship HP in `fo fleet` / `fo fleets` / `fo system` is not the real HP: it already contains repairs that have not happened.**
- Drydock: t90 `fo fleet 3738` (Lancer "Prudence", arrived at the Canonis drydock that turn with 94/304) printed
  `Prudence [3289] Lancer ... 304/304`. I sent it back out the same turn. t93 `fo move 3738 220` printed
  `your fleet: 66 dmg/bout, 94 HP`, and t94 `fo combat 52` printed `Prudence [3289] ship Lancer HP 34/304 after combat ... took 60
  in 2 hits`. The ship had never been repaired; I had sent a 94-HP ship into a fleet battle believing it was full.
  Same pattern t97: events said `performed partial repairs on the Corvus / Rodin / Prudence` while `fo fleets` showed
  `Wounded 752/752` and `Repair 304/304`; t98 `fo fleet 3299` then showed `Prudence 274/304`.
- Robotic hulls: the fleet view is always 16 above the combat report. t71 `fo combat 24`: `Corvus HP 316/376 after combat`,
  `fo fleet 2553`: `332/376`. t72 `fo combat 25`: `306/376 ... took 10`, fleet `322/376` (so the ship entered combat at 316, not
  332). t93 `fo combat 50`: `Corvus 50/376, Rodin 36/376`, `fo fleet 3299`: `66/376, 52/376`. Enemy too: t103 `fo combat 62`
  `[4425] JG Hades HP 34/376`, `fo system 355` `50/376`. At 36 real HP the difference decides whether two hits kill.
- The guide states "Meter values shown ... are the values that count for this turn's processing". For structure that is false.

**B2. `fo invade` predicted failure for an invasion that succeeded; the guide's shield rule cannot be satisfied.**
- t104 `fo invade 2141,2632,2887 365` -> `total ordered ...: 12 troops in 3 ship(s); defending troops: 9.6, shield: 8.`
  `WARNING: the planet's shield is up - the invasion will FAIL.`
  t105 status: `INVASION SUCCEEDED: Asvins I [365] captured with 12 troops sent (defenders shown before: 9.6)`.
- Cause is the same projection as B1: a besieged planet never displays 0. t93 `fo combat 50`: `Ajax ε II [425] planet
  defence+shield+infrastructure 0/143 after combat`; same turn `fo planet 425`: `defence 6/30 | shield 8/88`.
  The guide says to invade "in a turn when the shield is 0 (shown by `fo planet <id>`)". A player who follows the guide or the
  warning never invades. The warning should check "own armed aggressive ships in the system reduced it to 0 in the last combat".

**B3. Enemy planets that are not currently visible are shown as unowned, with advice to colonise them, even after combat proved
who owns them.**
- t71 `fo combat 24` lists under `Side: Joining(E3)`: `Keeta I [320] planet ... dealt 120 in 4 shots`. Same turn:
  `fo planet 320` -> `owner: nobody ... defence 0/0 | shield 0/0 | troops 0/0 ... unowned: can be claimed with an outpost ship`;
  `fo system 310` -> owner `-`, `0/0/0`, `last seen turn 8`; `fo galaxy` -> Keeta owners empty, supply `me`.
- Before that, at t70, `fo targets` offered `Keeta I [320] ... outpost ship` one jump from my capital and
  `fo move 2553 310` gave no warning; the planet then did 60 damage to the arriving ship.
- Same for `Ajax ε III [230]` (t74 `fo combat 27` lists it under Concord, `fo system 220` shows `-`) and for the Joining capital
  `Royal Asvins II [360]` (t103: shot me for 158; `fo planet 360`: `owner: nobody ... stealth 65536 ... unowned: can be claimed`).
- The `--full` combat log prints these planets as `Keeta I [320] (-)` although the summary files them under an empire.
- Expected: remember "hostile, owner E3, fired on you turn N" from the combat report and show it in planet/system/galaxy/targets
  and in `fo move` warnings.

**B4. `fo system` omitted a visible 5-warship enemy fleet from "Fleets here".**
- t91 `fo system 220` -> `Fleets here (visible this turn):` only `(unnamed) [3309] Concord(E2) 1 unarmed/scout`.
  The `Threats to your ships here:` line of the same output said `Concord(E2) fleet unnamed [1550] (5 ships, 300 dmg/bout,
  1480 HP, aggressive)`; `fo fleets --foreign --stale` showed `[1550] Concord(E2) 5 warship 300 1480/1480 ... at Ajax ε [220]`
  without a LAST SEEN mark; `fo galaxy --near 220` showed `E2 x6 dmg 300 hp 1492`. The table is the part one reads first.
  (At t84 and t93 the same command listed the fleets correctly; at t91 the five single-ship fleets had just merged into 1550.)

### Medium

**B5. `fo invade` on a planet that is not visible gives an error without a reason.** t75 `fo invade 3219 320` ->
`ERROR: invade order rejected: ship Deneb [3214]: rejected`. t96 `fo invade 2146 230` -> the same phrase seven times.
It never says that the target is not visible, or what would make it visible. (Other cases are explained well: t105
`fo invade 2146 400` listed "not in system", "planet is yours", "shield is 88; it must be 0".)

**B6. `fo research add <tech> --pos N` re-queues prerequisites that are already queued and silently moves them.**
t70: `fo research add LRN_FORCE_FIELD --front` (position 0), then `fo research add SHP_DEFLECTOR_SHIELD --pos 5` answered
`OK: Force-Field Harmonics [LRN_FORCE_FIELD] queued at position 4` - the tech I had just put first was pushed to #3/#4 and
Laser 2 was first again. Each `add` also printed positions that the next `add` invalidated. `fo orders` afterwards held 16
enqueue lines for 6 intended changes. I had to redo the ordering with `--front` in reverse order.

**B7. `fo focus <planet>` what-if hides the transition cost.** The t70 table for `fo focus 435` promised `IP +3.46` for an
influence focus. When I switched the sister planet at t95 (`fo focus 445 FOCUS_INFLUENCE`) the reply showed
`influence income -3.10/turn` (it was -1.10), and `fo focus 425 FOCUS_PROTECTION` at t96 took it from -3.09 to -6.09.
Bureaucracy's "-3 influence on focus change" (found only in `fo policy PLC_BUREAUCRACY`) is not in the what-if table.

**B8. Annexed planet imported a foreign production item that can never be built.** t95 `fo production`:
`#4 building Nearly-Universal Translator [BLD_TRANSLATOR] at Ajax ε II [425] - 0 PP/turn, 53.4% done, no progress (not funded)
(cost 320 PP, min 10 turns)`; `fo building-type BLD_TRANSLATOR`: `NOT yet available (needs a tech)`. No event announced it, it
stayed "not funded" after `fo production move 4 2`, with no reason given. I removed it at t100.

### Low

- **B9.** Same moment, different damage: t98 `fo move 3299 220` -> `your fleet: 432 dmg/bout`, `fo fleet 3299` ->
  `damage/bout 396` and `66 x1` per ship (Flanking bonus counted in one, not the other).
- **B10.** Design fuel wrong for the static multicellular hull: `fo design 3107` -> `fuel 3`; the built ship (`fo fleet 3299`,
  t76) has `4/4`. `fo parts` lists `FU_BASIC_TANK` capacity `0.50`; on this hull each tank gave 1.0.
- **B11.** Threat lines use maximum, not current, planet values: t93 `fo system 220` table `6/8/25.5` vs
  `Threats ...: planet Ajax ε II [425] (defence 30, shield 88)`; same in `fo move` warnings.
- **B12.** "ships do not repair in the field" (guide and footer of every combat report) is untrue for robotic hulls:
  t86 -> t87 at Ajax delta, no drydock, `Corvus 272 -> 288`, `Rodin 302 -> 318`.
- **B13.** `fo orders` duplicates: t104 three identical lines `ships [2141, 2632, 2887] invade planet Asvins I [365] with 12
  troops`; each `build-ship` with a quantity adds a second `(follow-up order)` line that reads like a second batch.
- **B14.** Research ETAs printed on the turn the queue is edited were 1-2 turns pessimistic (t70 table: Laser 2 "7 turns",
  Laser 3 "11", Laser 4 "18"; actual t76, t80, t86). From t71 on they were exact.
- **B15.** `end-turn --brief` shows the ETA of a whole "x2" batch without saying so: t76 `HY Heavy Troopers Mk. 2 5 turns left`,
  first unit delivered t77.
- **B16.** Stockpile after annexing: forecast 125.51 + 1.56 - 48.5 = 78.57, actual 75.75 (new colony upkeep applied at once,
  not mentioned in the `fo annex` reply).

## 4. MISSING INFORMATION

### High
- **M1. No combat forecast that includes shields.** `fo move` prints raw totals only. t91: `Concord(E2) fleet [1550] (5 ships,
  300 dmg/bout, 1480 HP) ... planet Ajax ε II (defence 30, shield 88)` vs `your fleet: 408 dmg/bout, 1834 HP` - reads as a
  coin flip against a fleet plus two armed planets; result (`fo combat 50`, `52`): all 5 destroyed in two turns, no loss.
  t98: `Joining(E3) fleet [615] (4 ships, 210 dmg/bout, 1170 HP)` vs `your fleet: 432 dmg/bout, 1194 HP`; result
  (`fo combat 59`): all 4 destroyed in one turn, I took 259. Reason both times: their 30-damage shots did 12 against my 18-point
  grids, while two of their ships had grids that cut my 72 to 54. I did this arithmetic by hand from `fo fleet` of both sides
  before every battle; the unshielded Atlases, which the totals treat like the rest, dropped to 50 and 36 HP in one turn.
  Wanted: shield-adjusted damage per bout each way and an expected outcome (or `fo simulate <fleets> <system>`), with the
  planets that will join in.
- **M2. Stealth is opaque.** For an unseen planet `fo planet` says "none with enough detection RANGE reaches it, or its real
  stealth is higher than the remembered 5 (your detection strength: 40)". With a scout (range 110) parked in the system it still
  cannot say which. I never learned the stealth of the Joining/Concord gas-giant planets, so I could not tell whether
  `SPY_DETECT_3` (330 RP, 19 turns of all my research) would reveal them. Nothing states that an unseen planet cannot be invaded.
- **M3. Unseen enemy planets in combat reports give one lumped number** (`defence+shield+infrastructure 35/143`), no troops, no
  shot damage. Enough to see that the siege works, not enough to plan a landing.
- **M4. Supply contest is not explained where it matters.** Ajax epsilon became `in YOUR supply network` on t94, the turn after
  the last Concord warship died, and that alone made the 48.5-IP annexation legal. `fo system` shows "your supply range value
  here" only sometimes and never the rival's value or "blocked by armed ships of X". The rule was only in `fo pedia supply`.
  `fo annex`'s hint ("extend supply range there (outpost nearby, supply techs)") pointed away from the real fix (kill the fleet).
- **M5. Annexing enemy colonies is not surfaced.** The guide presents annexation as a natives feature. That a disconnected,
  unstable enemy colony of 16 pop cost 48 IP (versus ~25 troops plus a siege) I found only by running `fo annex 425` on a whim
  at t86. `fo planet` of an enemy planet shows no annex cost; `fo targets` does not list such planets.

### Medium
- **M6. "no progress (not funded)" has no reason.** t93-t96 `BLD_COL_ABADDONI` at blockaded Ajax delta I sat unfunded ahead of a
  funded ship while 8-12 PP were reported wasted; cause (location cut off from the capital's supply group) had to be guessed.
- **M7. `fo targets` ranks stale data as a recommendation.** t70: `Ajax ε II [425] ... invade (> 12.4 troops) ... [seen t44]`.
  In reality (t74) it was a Concord colony with 24.8 troops, two armed planets and four warships; my scout died finding out.
  The age is printed, but a 26-turn-old "natives" entry inside an enemy supply range should be flagged as unreliable.
- **M8. `MILITARY_STRENGTH_STAT` is unexplained** (mine went 186,624 -> 38,941,560). It cannot be related to dmg/HP of fleets.
- **M9. `fo building-type` gives neither cost nor the unmet requirement** when the building cannot be enqueued now
  (t70 `BLD_COL_EXOBOT`, `BLD_MILITARY_COMMAND`). t99 `fo build BLD_SHIPYARD_BASE 425` listed valid planets but not why the
  Phinnert planet is invalid.
- **M10. Hull traits missing from `fo hulls`:** robotic self-repair, organic growth, fuel-tank efficiency. `fo pedia
  SH_DEFENSE_GRID` has no number (the 18 is only in `fo parts`).
- **M11. Events lack quantities/identity:** "Next turn enemy ships arrive!" (t70: one unarmed scout; t94: a warship) does not
  say who or how strong; "X was damaged" does not say by how much.
- **M12. Who is at war with whom among the others** is not shown (`fo empires`, `fo diplomacy`). Concord and Joining shot each
  other at Keeta and Ajax delta; that shaped my whole plan and I learned it only from combat reports.

### Low
- Policy prices move without notice (Flanking 14 IP at t71, 23 IP at t95).
- A captured planet silently got `FOCUS_PROTECTION` ("last changed 1 turns ago"); the annexed one kept its focus.
- Concord's capital stayed "unknown" for 35 turns; nothing suggests where to look (their supply range is shown in `fo galaxy`).

## 5. MISSING or AWKWARD ACTIONS

### Medium
- **A1. No rendezvous help for mixed speeds.** Atlas (75) needs 2 turns for the 88-89 uu lanes that LancerS (100) and troopers
  (90) cover in 1. Every joint arrival (t79, t91, t93, t99) was planned by hand with `fo path --speed`; a
  `fo move a,b,c <system> --together` (or printing the common arrival turn) would remove the most error-prone routine of the war.
- **A2. No "follow one turn behind" for troop ships.** The guide says troopers arriving with the first attack get shot, so each
  invasion needs a manual one-turn delay and a safe waiting system; twice the waiting system (Caroli) became unsafe.
- **A3. No research reorder/move command**; `add --pos` has the side effects of B6.
- **A4. No hint in "Needs attention" that troop ships sit in a system with an invadable planet** (t104 they were listed only as
  "STATIONARY FLEETS without orders"), and none that an enemy planet has become annexable.

### Low
- A5. No way to delete or hide designs: `fo designs` has 40 entries and `fo production options <planet>` prints 36 each time,
  mostly obsolete premades.
- A6. Every new troop ship needs `fo stance <id> passive` plus a merge; new warships appear aggressive, troopers defensive.
- A7. `fo hold` has to be repeated after each move or merge; a sieging fleet re-appears in "STATIONARY FLEETS" every turn.
- A8. `fo production options <planet>` does not show the drydock until the shipyard exists, with no "requires
  BLD_SHIPYARD_BASE first" hint.
- A9. Diplomacy: only propose/refuse; nothing indicates what would make an AI accept, so the action is a blind retry.

## 6. NOISE / efficiency

- **N1 (medium).** `fo research` prints the entire 113-item queue (about 25 KB) on every call. Default should be the first 10
  plus a count; I always piped through `head`.
- **N2 (medium).** "Needs attention" prints one THREAT line per single-ship enemy fleet in the same system (t95: 6 lines, t96:
  5 lines). Aggregate per system and empire with total dmg/HP.
- **N3 (medium).** Battle turns flood the event list with one "was damaged" line per ship (t93: 20 events) above the one
  COMBAT summary line that carries the information.
- **N4.** `fo fleets --foreign` lists every scout and comsat as its own row (20+ rows); an `--armed` filter is missing.
- **N5.** `fo combat <id> --full` prints each shot twice (a sentence and a "bout N:" line): 132 lines for one battle. Ship names
  appear as `?` in the second form.
- **N6.** `fo planet <enemy planet>` prints "adopted policies this species LIKES/DISLIKES" computed from my policies next to an
  effect list computed from the owner's; easy to misread.
- **N7.** `fo help fleets` does not list `--stale`, which the guide and the table footer tell you to use.
- Routine cost was fine: a quiet turn is one `fo end-turn --brief`; a turn with a battle is 3-4 commands.

## 7. What worked well

- Predictions that held every time I checked: fleet ETAs (10 checked, including mid-lane re-routing), production completion,
  research ETAs from the turn after an edit (Force Field t74, Laser 2/3/4 t76/t80/t86, Orbital Construction t91), IP forecasts
  on `fo adopt` (102.44 and 90.26 exact), Force Field "+80 planet shield", laser refit values (42/54/66 one turn after the
  tech), Defense Grid 18 (30-damage hits became 12 in every report), annex cost and result.
- `fo combat <id>`: per-ship dealt/taken/hits made every result explainable (shield effect, which ship soaked fire, planets as
  shooters). It is the reason B1 and B3 could be detected at all.
- THREAT lines and `fo move` hostile warnings: the t79 warning ("4 ships, dmg/bout 240, HP 1264 heading to Caroli") came one
  turn ahead and saved two ships; the t92 one saved the 40-troop fleet.
- `fo annex` / `fo planet` stating exactly which requirement is missing and the current price.
- `design-create` errors (slot type, "did you mean"), `fo focus` what-if table, try-then-`undo`, `fo path` fuel line,
  "cannot reverse mid-lane" explanation, remembered-fleet marking ("LAST SEEN turn N").
