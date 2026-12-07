# r1a play-test log (THE OPENING)

## Running log
- T1 `fo policy PLC_CENTRALIZATION`: description full of unresolved placeholders, e.g. "Increases Target Research by  [PLC_CENTRALIZATION_TARGET_RESEARCH_PERPOP] per Population ... up to a maximum at  [PLC_CENTRALIZATION_MAX_STABILITY] stability". No actual numbers -> cannot evaluate the policy.
- T1 `fo research available`: lists TECH_COL_BANFORO / KILANDOW / MISIORLA (1 RP, "Unlocks an extinct species") as researchable; `fo tech TECH_COL_BANFORO` says "unlocks items: none". Unclear whether researching them does anything.
- T1 `fo orders`: entries "[13] Production", "[18] Set Fleet Aggress" carry no detail (which item / which fleet / which stance). 2 build commands produced 3 "Production" orders. Hard to pick the right one for `undo`.
- T1 `fo targets` -> "0 candidate planets" on turn 1 while holding a colony ship; fine (home system has only 1 planet) but the "COLONY SHIP waiting ... See fo targets" hint leads nowhere. `fo galaxy` knows only 3 systems (home + 2 neighbours) of 40.
- T1 `fo research add A B C ...` (multi) works and auto-adds prereqs (PRO_NANOTECH_PROD for PRO_EXOBOTS) - good. "turns left" per item is cumulative ETA - good.
- T1 guide recommends PLC_CENTRALIZATION early, but policy text says "cost of colonization ship parts is increased by 33%" - guide's opening doesn't warn.
- T2 status event "Subterranean Habitation [GRO_SUBTER_HAB] has been researched" one turn after queuing it (cost 24 RP, I have 5 RP/turn, prereq GRO_PLANET_ECOL not yet done). `fo tech GRO_SUBTER_HAB` then said "status: complete ... progress 0% ... prerequisites: Planetary Ecology [GRO_PLANET_ECOL] (MISSING)". Probably granted by the Derelict special my scout found the same turn, but nothing says why. Unexplained free tech; "progress 0%" on a complete tech is inconsistent.
- T2 status repeats turn-1 chat messages on later turns ("> chat from AI_2 (turn 1)") - noise (stopped by T3).
- T4-7 production item "SD_OUTPOST_SHIP x2 ... 99.6% done, 5 turns left": percent is for the first unit only, turns-left for the whole batch; not labelled. Would be clearer as "unit 1 of 2: 99.6%, next unit ETA 1 turn, batch ETA 5 turns".
- T5 `fo galaxy` footer "17 systems listed (of 18 known)" - no hint what the hidden one is or how to list it (`--all` on T1 gave the same list). T8: "21 of 22", with `--jumps 12`.
- T6 guide says PLC_PLANETARY_INFRA gives "+1 economic and +1 social slot"; policy text says "Grants 2 additional economic Policy Slots" and `fo policies` shows ECONOMIC 3, SOCIAL 1. Guide is wrong (I planned PROPAGANDA + ALGORITHMIC_RESEARCH around the promised social slot).
- T7 `fo policy PLC_BUREAUCRACY`, PLC_TECHNOCRACY, PLC_ALGORITHMIC_RESEARCH, PLC_BOOTSTRAPPING: all have blank placeholders ("stability by  [PLC_BUREAUCRACY_STABILITY_FLAT]", "boost ... of  [PLC_TECHNOCRACY_TARGET_RESEARCH_PERCENT]%"). Only way to learn Bureaucracy's numbers was to adopt and then read `fo planet` accounting (+5 stability, +2 liked, -0.85 IP on colony). Good: `fo adopt` printed projected income (+6.43 -> +4.73) and `fo planet` immediately showed projected targets.
- T7 policy list costs differ between calls/turns (Bureaucracy 13 in list on T6, 14 on T7; Bootstrapping 5 -> 7) - game rule (scales with planets) but not explained anywhere.
- T8 I checked `fo fleets --all --system 236` (monster Herd 588: 57 dmg/bout, aggressive, speed 0) and moved a passive scout in anyway (my error, batched command) -> scout destroyed. `fo move` gave no warning that the destination holds an aggressive armed monster even though the interface knew. A warning line in `move` output would have saved the ship. `fo galaxy` shows it only as "foreign x1" (does not distinguish monster vs empire, armed vs unarmed).
- T9 `fo combats` -> "No combats involving or seen by you on turn 9" although T9 status says "At Stivan β [236]: there was Combat [1]". Need `fo combats --turn 8`. Off-by-one between events turn and combats default turn.
- T9 `fo combat 1`: lists system and 6 planets and fleets as participants with "HP 0/0 dealt 0" - noise; "Gancanagh [584] ship" has no monster type/design name.
- T9 Lost-ship not put under "Needs attention" (only in events). OK but a "LOSSES" line would be more visible.
- T10 BUG `fo undo 0` -> "ERROR: the order could not be rescinded: Adopt Policy PLC_CENTRALIZATION in category ECONOMIC_CATEGORY slot -1". Same for `fo undo 1` on "Focus Change 432 to FOCUS_INFLUENCE". Workarounds that did work: `fo de-adopt PLC_CENTRALIZATION` (committed spending went back to 0) and `fo focus 432 FOCUS_INDUSTRY` (numbers returned to before). The stale orders remain in `fo orders` (4 orders that net to nothing). Help says "undo <order id>  rescind an order issued this turn" with no exceptions.
- T10 Good: trial `fo adopt PLC_CENTRALIZATION` + `fo planet 416` gives a true what-if (industry +2.88, research +2.88, supply range -1, outpost cost 77 -> 95.7 in `fo production`). This is the ONLY way to get policy numbers. A `fo policy X --preview` (or filling the placeholders) would avoid issuing/cancelling real orders.
- T10 Confusing: after `fo focus 432 FOCUS_INFLUENCE` the empire income shown by `fo policies`/`fo empire` dropped +4.68 -> +2.69 and PP 16.42 -> 16.13 although the focus command said "new targets: influence -0.10" (better than -1.44). No explanation (transition penalty? current meter reset?). Cannot tell from the output whether switching a planet's focus costs me something this turn.
- T10 No what-if for focus without issuing the order; `fo planet` lists available foci but not expected output under each.
- T10 `fo production` header showed "17.21 PP/turn" while Centralization adoption was pending vs status "16.42" - header mixes current and projected values without saying so.
- T11 `fo galaxy --unexplored`: row "? [320]  jumps 2147483647  (48,108)" - INT_MAX leaks for an unreachable/unknown-route system; should be "?" or "no known route".
- T11 BUG `fo production move 0 1` printed "OK: item moved from #0 to #1" but the queue was unchanged (scout still #0). `fo production move 1 0` did the swap. Moving an item DOWN by one is a silent no-op.
- T11 Inconsistent: `fo galaxy` shows "foreign x1" at Stëra α [400] and `fo system 400` lists "(unnamed) [508] Concord(E2) 1 unarmed/scout ... at Stëra α [400]", but `fo fleets --all --system 400` and `fo fleets --foreign` both say "No fleets match." The system view apparently shows a last-known (stale) fleet without a "last seen turn N" note, while the planets in the same view do carry "last seen turn 10".
- T11 Friction: when PP became partly unspent ("3.47 of 16.64 PP are unspent") the status warned correctly - good. But nothing warns one turn ahead that the queue's last item is about to finish.
- T12 BUG (false success) `fo build BLD_REGIONAL_ADMIN 292` (292 = my brand-new outpost; `fo production options 292` and `fo building-type BLD_REGIONAL_ADMIN` both list 292 as a possible location: "can be enqueued now at: Whetuu γ III [292], Whetuu α I [416], Whetuu δ I [432]") printed "OK: queued #1 ship SD_OUTPOST_SHIP (design 32) x2 at Whetuu α I [416] ..." with exit 0 - i.e. it echoed the existing last queue item; nothing was added. Same for `fo build BLD_MILITARY_COMMAND 292`. `fo build BLD_MILITARY_COMMAND 416` did add an item. So either the location lists are wrong or the enqueue silently fails; in both cases the command reports OK.
- T12 BUG `fo production remove 2` -> "OK: removed #2 BLD_MILITARY_COMMAND from the production queue." but `fo production` still lists it. Repeated `fo production remove 3` (3 times, exit 0, "OK: removed #3 BLD_COL_ABADDONI") - queue unchanged, still 4 items. Could not remove test items at all this turn.
- T12 `fo build BLD_COL_ABADDONI 292` was accepted for a planet whose environment is HOSTILE for Abaddoni (targets: est.pop -6) with no warning. `fo production options 292` lists it without the expected population. The guide says "the environment is not uninhabitable" is enough, but a warning "target population -6: colony would die" is needed.
- T12 `fo production options 292` (an outpost) lists Orbital Drydock as buildable there and all ship designs as "NO VALID LOCATION (need shipyard / drydock?)" with cost "?" - 12 useless rows when a planet filter is given.
- T12 `fo targets`: "jumps" column silently changed meaning (T5: jumps from capital; now 0 for systems where I own a planet => jumps from nearest owned planet?). Not labelled. Lists planets in an enemy home system (Draco I/IV/II) as candidates without marking the system as enemy-owned. No sort by value, no cost column, no "recommended action" (outpost vs colony ship vs colony building).
- T12 `fo orders`: 5 undistinguishable "[n] Production" entries.
- T13 After end-turn the queue had only the 2 legitimate items, so the T12 `production remove` calls did take effect (or the server dropped the items); the in-turn `fo production` listing was stale/wrong after remove.
- T13 Swapped PLC_PROPAGANDA -> PLC_COLONIZATION in one turn (`de-adopt` + `adopt`) - worked; `fo production` immediately showed outpost cost 77.2 -> 58.5. Good. Progress % looked odd afterwards (13.7% -> 39.6% after one turn of 15.19 PP on a 58.5 PP item).
- T14 income after dropping Propaganda decays 1 IP per turn (4.61 -> 3.62 -> 2.61 -> 1.60); `fo adopt` said "expected next turn ... (income +3.62/turn)" - only the next turn's value, not where it settles. `fo empire` has no "income target".
- T15 `fo system 40`: natives shown well (species, pop, troops 12.6, def/shield). But annex cost / whether annexable is not shown in `fo system` or `fo planets --natives`.
- T15 CRASH: `fo planet 48` (native planet Stëra β I, Silexian, seen by my scout in the same system) -> "ERROR: connection closed without an answer (the game may have ended). See `fo-game status`." exit code 2. Every later `fo` call: "ERROR: cannot reach the game bridge for player AI_1 ([Errno 111] Connection refused). Last known bridge status: turn 15, running. The game server (pid 12944) is running". `fo-game status r1a` still claims "player AI_1: turn 15, waiting for your orders". The bridge never came back; the documented recovery (`fo-game stop/resume`) was not permitted in my sandbox, so the session ended at turn 15.

---

# FINAL REPORT (r1a, THE OPENING)

## 1. Progress
- Last turn reached: 15 (planned 30-35). The game bridge died on turn 15 when I ran `fo planet 48` (a native planet); see Bugs #1. I could not restart it: `fo-game stop r1a` / `fo-game resume r1a` were blocked by my own sandbox's permission system (not by the interface), and I did not try to get around that. Turn-15 orders (history analyser, queue reorder) were never sent.
- fo calls: about 161 (plus 5 `fo-game` calls). `fo py` was never used.
- Empire at turn 15: 3 planets - capital Whetuu α I [416] (pop ~25), colony Whetuu δ I [432] (founded T7 by the starting colony ship, pop ~1.5, target 13), outpost Whetuu γ III [292] (established T12, has the Abaddoni-liked CRYSTALS_SPECIAL). 18.7 PP, 5 RP, 27.75 IP (+1.6/turn and falling after a deliberate Propaganda -> Colonization swap). 5 ships: 3 scouts, 1 frigate parked at Whetuu γ, 1 outpost ship en route to Jhonaai I [308] (good env, est. pop 9; ETA ~3 turns, NOT verified). Production: 2 more outpost ships (58.5 PP each) + history analyser. 28 of 40 systems known.
- Techs done: GRO_PLANET_ECOL, GRO_GENETIC_ENG, LRN_ALGO_ELEGANCE, PRO_ROBOTIC_PROD, LRN_PHYS_BRAIN, plus GRO_SUBTER_HAB (appeared for free on T2). Policies: PLANETARY_INFRA, BUREAUCRACY, COLONIZATION.
- Notable: derelict specials at the first scouted system revealed ~13 systems on T2; lost one scout on T8 to a guard monster (57 dmg) at Stivan β; found both enemy regions (Joining capital Draco [0], Concord supply at [324]) and a native system (Stëra β: Silexian pop 13 with 12.6 troops and no defence; Volp fortress world).
- Colonisation verified twice end to end: colony ship (move T2, arrive T6, `colonize`, planet owned T7) and outpost ship (built T8, arrive T11, `colonize`, outpost T12). Both showed up in status events and holdings. The "colony building on an outpost" route, annexing, invading, ship design, diplomacy were NOT exercised.

## 2. Missing information
1. Policy numbers. `fo policy X` shows blank placeholders for every numeric value (Centralization, Bureaucracy, Technocracy, Algorithmic Research, Bootstrapping), e.g. "Increases ... stability by  [PLC_BUREAUCRACY_STABILITY_FLAT]". The only way to learn the effect was to issue `fo adopt`, read `fo planet`/`fo production`, and cancel.
2. Focus what-if. `fo planet` lists available foci but not the output under each; I had to issue `fo focus` to see targets, and the empire income then moved in a way the output did not explain (see 3.4).
3. Annex cost / annexability of natives is not in `fo system`, `fo planets --natives` or `fo targets`; asking `fo planet 48` for it crashed the bridge.
4. Danger at a move destination. `fo move` prints route/ETA/fuel but not "armed aggressive monster (57 dmg/bout) at destination"; `fo galaxy` only says "foreign x1" (monster? scout? warship?). I lost a scout this way (my error, but the data was available to warn).
5. Why things happened: free tech GRO_SUBTER_HAB on T2 (no cause shown); why an outpost has "supply range 0 (max 0)" when the guide says outposts extend supply (no contribution lines printed for supply on the outpost).
6. Where a changing value will settle: influence income after dropping/adopting a policy (only next-turn value given), research/industry after a new tech.
7. `fo targets` gives environment and est. pop but no cost, no travel time, no supply-range gain, no flag for "enemy home system" or "guarded by monster", and no ranking - so it does not really "rate" targets as the help says.
8. Per-turn growth of a new colony: stability 1 -> target 21.5 at +1/turn is warned about every turn ("may rebel") although it is just a new colony ramping up - no way to tell real trouble from normal ramp-up.
9. How many turns until the production queue runs dry (the warning comes only on the turn PP are already being wasted).
10. Whether TECH_COL_* "extinct species" techs (1 RP, "unlocks items: none") are useful.

## 3. Confusing or misleading output
1. Guide vs game: guide says PLC_PLANETARY_INFRA gives "+1 economic and +1 social slot"; the game gives +2 economic, 0 social (`fo policies`: "ECONOMIC_CATEGORY 2 free of 3 ... SOCIAL_CATEGORY 0 free of 1"). Guide recommends PLC_CENTRALIZATION early without mentioning +33% colony-pod cost and -1 supply range; recommends PLC_ALGORITHMIC_RESEARCH/TECHNOCRACY although they only affect research-FOCUSED planets (useless for an industry-focus capital).
2. `fo combats` on the turn the combat is reported says "No combats involving or seen by you on turn 9" while status says "At Stivan β [236]: there was Combat [1]"; need `--turn 8`.
3. `fo system 400` lists a Concord scout "at Stëra α [400]" while `fo fleets --all --system 400` and `fo fleets --foreign` say "No fleets match" (stale last-known fleet without a "last seen" tag).
4. After `fo focus 432 FOCUS_INFLUENCE` ("new targets: ... influence -0.10", better than -1.44) empire income dropped +4.68 -> +2.69 and PP 16.42 -> 16.13 with no explanation.
5. Production item text for batches: "x2 ... 99.6% done, 5 turns left" (percent of unit 1, ETA of batch).
6. `fo galaxy` "17 systems listed (of 18 known)" with no way shown to list the rest; "jumps 2147483647" for system [320].
7. `fo targets` "jumps" column changed from distance-from-capital to (apparently) distance-from-nearest-owned-planet without a label.
8. `fo orders`: "[13] Production", "[18] Set Fleet Aggress" - no item/fleet/stance.
9. Needs-attention noise: "COLONY SHIP waiting" for an outpost ship; "STATIONARY FLEETS without orders" every turn for a fleet I parked on purpose (no "hold/sentry" to silence it); POLICIES free-slot reminder every turn even when nothing useful is adoptable.
10. `fo tech GRO_SUBTER_HAB`: "status: complete ... progress 0% ... prerequisites: Planetary Ecology (MISSING)".
11. Event hints refer to the GUI ("right click on a planets picture", "thick lines") and repeat; turn-1 chat lines re-printed on turn 2.
12. `fo combat 1` lists the system, all 6 planets and both fleets as participants with "HP 0/0".
13. `fo-game status` (as the guide's troubleshooting says) without a name showed a different game (t4); and `fo-game status r1a` said "waiting for your orders" while the bridge was dead.
14. Exit code for the crashed call was 2 ("usage error" per guide), not 3.

## 4. Missing or impossible actions
1. Undo of policy adoption and focus change: `fo undo` refuses them (Bugs #3); worked around with `de-adopt` / re-`focus`.
2. No dry-run / preview for adopt, focus, build (cost and effect) - everything requires issuing a real order.
3. No "hold / sentry / explore automatically" for fleets; every scout needs manual routing each few turns (and a danger check per hop).
4. No multi-hop/waypoint move or "explore nearest unexplored avoiding monsters".
5. No way to split a x2 batch other than `quantity` + re-queue.
6. Could not recover from the bridge crash from inside `fo` (no `fo reconnect`); recovery needs `fo-game stop/resume`, which restarts from the autosave and drops the turn's orders.
7. Not tested (so unknown): annex, invade, design-create, diplomacy, scrap, colony building on an outpost to completion.

## 5. Bugs (exact command + output)
1. CRASH (blocker): `fo --game r1a planet 48` on turn 15 (48 = native planet Stëra β I, SILEXIAN, currently visible) -> "ERROR: connection closed without an answer (the game may have ended). See `fo-game status`." (exit 2). Afterwards every command: "ERROR: cannot reach the game bridge for player AI_1 ([Errno 111] Connection refused). Last known bridge status: turn 15, running. The game server (pid 12944) is running; ...". `fo planet` on my own planets (416, 432, 292) had worked; this was the first `fo planet` on a native planet. See /home/user/foai/games/r1a/players/AI_1/bridge.log (I did not read it).
2. False success: `fo build BLD_REGIONAL_ADMIN 292` and `fo build BLD_MILITARY_COMMAND 292` (292 = outpost; both listed for 292 by `fo production options 292`, and `fo building-type BLD_REGIONAL_ADMIN` says "can be enqueued now at: Whetuu γ III [292], ...") -> "OK: queued #1 ship SD_OUTPOST_SHIP (design 32) x2 at Whetuu α I [416] ..." exit 0; nothing was queued (it echoed the previous last item).
3. `fo undo 0` -> "ERROR: the order could not be rescinded: Adopt Policy PLC_CENTRALIZATION in category ECONOMIC_CATEGORY slot -1"; `fo undo 1` -> same for "Focus Change 432 to FOCUS_INFLUENCE". Help promises undo for any order.
4. `fo production remove 2` -> "OK: removed #2 BLD_MILITARY_COMMAND from the production queue." but `fo production` kept listing it for the rest of the turn; three further `fo production remove 3` calls each said "OK: removed #3 BLD_COL_ABADDONI" with the listing unchanged. Next turn the items were gone. (Stale listing or delayed removal - either way the in-turn view is wrong.)
5. `fo production move 0 1` -> "OK: item moved from #0 to #1." but order unchanged; `fo production move 1 0` swaps.
6. `fo galaxy --unexplored`: "? [320]  2147483647  (48,108) ...".
7. `fo combats` default turn off by one (see 3.2).
8. `fo build BLD_COL_ABADDONI 292` accepted on a planet hostile to the species (est. pop -6) with no warning. (Game allows it? Unsure - but then the interface should warn.)
9. `fo production options 292` lists BLD_SHIPYARD_ORBITAL_DRYDOCK for an unpopulated outpost; unsure whether it is really buildable there.
10. Unsure bug vs rule: GRO_SUBTER_HAB "researched" on T2 without its prerequisite; History Analyser cost 100 PP and outpost ship 74-77 PP seemed high but may be this game's rules.

## 6. Friction
- A normal turn needs status + several look-ups; scouting needs `galaxy --unexplored` + `fleets` + `fleets --all --system X` (danger check) + `move` per scout. A single `fo scout-options <fleet>` (reachable unexplored systems with ETA, fuel after arrival, known threats) would replace 3-4 calls.
- Policy evaluation took ~12 calls on T9-T10 (policy text useless -> adopt -> planet -> production -> orders -> undo fails -> de-adopt -> verify).
- The T12 build/remove confusion cost ~15 calls just to find out what state the queue was in.
- `fo planet` prints the full likes/dislikes lists (2 long lines) every time; move to `fo species`, or show only those currently in effect.
- `fo status` is good but prints only 5 research items and a daily hint; it lacks fleet arrivals/ETAs ("outpost ship arrives Jhonaai in 3 turns") and a one-line supply summary. Stationary-fleet and policy reminders repeat every turn.
- `end-turn` printing the next status directly is excellent; most quiet turns cost exactly 1 call.

## 7. What worked well
- `end-turn` returning the new status; "Needs attention" list (unspent PP/RP, idle ships) is the right idea.
- `fo move` output (route, jumps, ETA, fuel needed of available) - exactly what is needed.
- `fo planet` effect accounting per meter, and that it reflects pending orders (a true what-if after `adopt`).
- `fo adopt` printing projected stockpile and income; `fo research add` with several keys and automatic prerequisites, cumulative ETAs.
- `fo targets` est. pop matched reality (13 predicted, target 13 after founding); `fo colonize` confirmation text; colonisation flow worked first time for both colony and outpost ship.
- `fo empires` public stats comparison; `fo system` table; consistent `[id]` naming; clear error exit codes for refused orders.

## 8. Top 10 improvements (ranked)
1. Fix the bridge crash on `fo planet <native planet>` and make the bridge restart itself (or add `fo reconnect`) without losing the turn's orders; make `fo-game status` detect a dead bridge.
2. Never print "OK" unless the order verifiably took effect: verify the queue after `build` / `production remove|move` and report the real result (Bugs 2, 4, 5); re-read state after edits.
3. Fill in policy (and tech/building) numeric placeholders, or add `fo policy X --preview` showing the delta on PP/RP/IP/stability/supply/costs.
4. Add threat info to `fo move` (warn on armed aggressive monsters/enemies/defended enemy planets at destination or on the route) and to `fo galaxy` ("monster 57dmg/280HP" instead of "foreign x1").
5. Add what-if/preview for focus (`fo planet` showing expected output per available focus, including the transition penalty) and make `fo undo` work for adopt/focus or document the exceptions.
6. Make `fo targets` a real ranking: cost (outpost ship vs colony building), ETA from nearest shipyard, est. pop, specials liked/disliked by my species, supply gain, threats, enemy-owned system flag, annex cost for natives; and warn in `fo build BLD_COL_*`/`fo colonize` when est. pop <= 0.
7. Fix the guide's wrong/misleading advice (PLANETARY_INFRA slots, Centralization side-effects, research policies only for research-focus planets) and tailor "good early picks" to the player's species traits (BAD_RESEARCH etc.).
8. Status improvements: fleet ETAs/arrivals, queue-runs-dry-in-N-turns, income trend/target, losses line; let the player silence known-OK reminders (parked fleet, free slot, new-colony stability ramp).
9. Make `fo orders` descriptive ("Production: enqueue BLD_X at Y", "Stance fleet 452 -> passive") and consistent listings (`fleets --system` vs `system`; "last seen" tags on stale fleets; `combats` default turn; INT_MAX jumps; "N of M known").
10. Add higher-level fleet helpers: auto-explore / waypoint routes / hold, and a one-call scouting planner, to cut the 3-4 calls per scout per hop.
