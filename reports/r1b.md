# r1b play-test report: mid-game and war (takeover at turn 60)

Scope: played turns 60 -> 86 through `fo --game r1b` only. No `fo py`. I did not read source or log files. I used `fo-game status|stop|resume` three times, only to recover from bridge crashes (the guide's troubleshooting section points there). Important caveat: after the third restart (turn 63) the interface behaved differently (`fo targets` and `fo planet 30` stopped crashing, `fo combat` had a new layout, `fo status` gained "* COMBAT ..." and "! THREAT" lines), so the code seems to have changed under me; findings from turns 60-63 may already be fixed and are marked "(T60-63)".

## 1. Progress

- Last turn reached: 86. `fo` calls: 229 (about 9 of them were calls that failed because the bridge was dead), plus 3 x `fo-game stop/resume`.
- Empire, turn 60 -> 86: planets 4 -> 9 (8 populated, 1 outpost), population 52 -> 96, industry 35.6 -> 37 PP, research 14 -> 14 RP, influence stockpile 46.7 -> 101.9 IP (never negative; income was +4 to +5.6 for most of the game and is -0.07 on the last turn because of three fresh colonies; not yet fixed), species 2 -> 5. Ships 6 -> 7. Left unfixed at the end: 11 PP unspent on turn 86, two free policy slots, three new planets at stability 1-4.
- Designs created: `Raider` (robotic hull, 3 mass drivers + zortrium + tank; 3 built), `Legion` (robotic hull, 5 troop pods, 10 troops; 6 built), `Lancer` (lasers; not built, see section 2), and an accidental second `Raider` on a small hull (duplicate name accepted).
- Fleet handling: merge, split --name, rename, stance all used and worked.
- Combat: 7 real fights studied. Atlas vs Integration planet (T62, knocked defence/shield to 0); Atlas vs same-class Integration Atlas + planet (T63, mine left with 58/376 HP, retreated and repaired at a drydock I built); Atlas+Raider vs planets and decoy (T75); killed 2 arriving troop ships (T76); Raider vs enemy Atlas, both destroyed (T77), exactly as the listed dmg/bout and HP predicted; Atlas+Raider vs "Nemesis" (T85, enemy left with 34 HP). Enemy Atlas shot up my troop fleet at a blockade (T75). Lost: 3 scouts (2 flown into enemy capitals, 1 blockaded), 1 Raider.
- Invasions: 4 attempts, 3 captures.
  1. T64, Concord planet Oa α III in my own system, 6 troops: FAILED. Interface said "defending troops: 0" (a turn-33 value); real was about 15.
  2. T70, same planet, 24 troops: captured (9.1 troops left).
  3. T81, Integration planet Adhafera II, 20 troops vs 16.1 shown: captured.
  4. T83, native planet Retepsia I, 20 troops vs 19.5 shown: captured (pop 15).
  Plus one colony ship landed on Retepsia II (T85).
- Annexation: `fo targets` / `fo planet 30` quote 254.7 IP for Retepsia I, far beyond reach (income about 1-5 IP/turn), so not viable; `fo annex 30` nevertheless answered "OK" with 91 IP in the bank (bug, section 5).
- Diplomacy: proposed peace to all three empires on T60; all refused, visible only as taunting chat lines next turn. Not retried.
- Economy: adopted Algorithmic Research, reprioritised research (Exobots, Genetic Eng., Militia Training, Lasers, Orbital Construction, Orbital Generation completed), built a drydock, switched the captured Sly planet to influence focus (income -0.04 -> +2.95).

## 2. Missing information

1. Real troop strength of planets I cannot fully see. `fo invade` printed "defending troops: 0, shield: 0" for a planet whose data was 31 turns old and did not say so; the invasion failed. Needed: age of the troop/shield figures in the invade confirmation, and an estimate when stale (the planet page's own "max troops" lines summed to 19.2 with an "unknown -19.20" line).
2. Result of a ground battle. The only output is "there was a ground battle with Concord". No attacker/defender troop numbers, no "invasion failed, N ships lost" line. I had to infer the defenders (about 15) from the troops left after the second, successful attempt.
3. Why I cannot see an object. `fo planet 415` said "not currently in detection range" and "stealth 5" for a planet in my own system; the truth was stealth 45 vs my detection strength 10. The interface should state current visibility level and, where known, "stealth exceeds your detection strength".
4. Effective combat values of a design before building. `fo designs` / `design-create` show part base values (Raider "attack 54") while the built ship fires 3 x 36 = 108; `fo parts` shows Mass Driver 18 while ships fire 36 (30 with Derthrean crew). I could not tell whether a new Laser (listed 30) beats my upgraded Mass Driver (36 real), so I could not decide on the Lancer design. Needed: current upgraded damage per part, and the species modifier of the build location.
5. Foreign fleets I remember but do not currently see. `fo fleets --foreign/--all/--monsters` list only currently visible fleets; remembered ones appear only inside `fo system <id>`. There is no "all known foreign fleets with last-seen turn" list, so finding threats means walking every system.
6. Whether a remembered fleet still exists. A guard monster last seen on turn 20 was shown as present in `fo system` even while my warship sat in that system and saw nothing.
7. What is about to arrive. "Next turn enemy ships arrive!" (T76) gave no composition; the T85 "! THREAT ... dmg/bout 72, HP 376 heading to Adhafera" line was exactly right. Availability seems to depend on detection, which is fine, but the first case should say "composition unknown".
8. Blockade rules in practice: which lanes a blockaded fleet may leave by, and whether my move order will be honoured. Also no warning when a route (new or already running) passes through a system with known armed enemies; I lost a scout and 288 HP of troop ships that way.
9. Enemy empires: owner of barely-seen planets is shown as "-", so both enemy capitals look unowned; Integration's capital stayed "unknown" all game; `fo empires` gives planet/ship counts but nothing about where.
10. Which techs I already have (`fo empire` only says "33 of 209"), and why a queued tech gets 0 RP (PRO_ORBITAL_GEN sat at #0 with "0 RP/turn" for about 20 turns).
11. Effect of a policy on my empire in numbers before adopting. Table summaries are "Boosts Research", "Boosts Ship Damage"; `fo policy` text has empty placeholders. Algorithmic Research changed my 14 RP by nothing. I left two slots empty and 100 IP unused because I could not evaluate the options cheaply.
12. Semantics of production quantity (sequential, not parallel) and absolute completion turns.
13. How much fuel regenerates per turn inside/outside supply, and how supply range will change after a capture (it decided whether troop ships could reach the next target).
14. Species numeric modifiers: traits are listed as keys (BAD_WEAPONS, NO_OFFENSE_TROOPS, GOOD_OFFENSE_TROOPS) without the multiplier.

## 3. Confusing or misleading output

1. "WARNING: your troops do not exceed the defenders - the invasion will FAIL and the ships are lost." printed for each of two 10-troop orders against 16.1 (and later 19.5) defenders. Combined 20 troops won both times. The check must sum all invasion orders on the planet this turn.
2. "Information last updated on turn 33 (not currently in detection range)" for a planet in a system where I own two planets and a warship that shoots it every turn (stealth was the cause).
3. `fo system` fleet tables do not mark stale fleets (ghost monster "Herd 695 ... aggressive at Altamid", Integration scout "at Oa α" last seen T58). Later builds added "last seen turn N" for planets in this view, still not for fleets.
4. Enemy capital planets listed under "Side: unowned (monsters / natives)" in combat reports (T60-63 layout) and with owner "-" in `fo system`; `fo targets` lists Concord's capital "Royal Nit α I [400]" as a colonisation candidate.
5. `fo designs` attack/HP columns (base values) vs `fo fleet` values (real): 54 vs 108 for the same design.
6. `fo production` after `remove`: says OK but the item stays listed until next turn (T60), which made me remove "again".
7. `fo move` on an in-transit fleet: route/ETA start from the next system ("0 jumps, 0 uu, ETA 0 turns" while 9 and 36 uu away; "ETA 2 turns" for a trip that really was 1 + 2). The guide says such a fleet "finishes or reverses"; mine never reversed although it was 4 uu out.
8. Combat 19/20 (T60-63 layout): "dealt 1 in 2 shots" with 30-damage weapons; the log line "power 30 vs shield 0 = 1 damage" does not explain that the planet simply had 1 point left. Reports also listed the system object and fleet objects as participants with "HP 0/0". The newer layout is much better.
9. Combat header "Combat 23 ..., fought after the orders of turn 62 (reported at the start of turn 63)" is clear; the old "on turn 59" style and `fo status` "this turn" were ambiguous by one turn.
10. `fo research available SHIPS` returns "0 researchable techs": the guide names the category SHIPS, the real ones are SHIP_WEAPONS, SHIP_HULLS, SHIP_PARTS. No error for an unknown category.
11. `fo focus` hint "meters move ~1 per turn toward targets": influence jumped by 3 in one turn.
12. Effect-accounting labels: "Cultural Archives +12.50" under target industry, bare "Abaddoni +4.00 ... Abaddoni -10.50" under max troops, "unknown -19.20".
13. `fo-game status` reported "player AI_1: turn 60, waiting for your orders" while the bridge was dead and every `fo` call failed; the `fo` error text suggested waiting a few seconds.
14. Peace proposals: no explicit "rejected by X" line; `fo status` showed 5 chat lines, `fo diplomacy` 6 for the same turn.
15. Planet "defence 0/143 after combat" in combat reports while `fo planet` shows defence 0/30, shield 0/88: the 143 is an unexplained sum.

## 4. Missing or impossible actions

1. Build N ships in parallel with one command (blocksize); only sequential quantity exists.
2. Delete/obsolete or rename a design (I am stuck with two designs named Raider; name lookups are now ambiguous).
3. Acknowledge/sentry a fleet so it stops appearing under "STATIONARY FLEETS without orders"; same for deliberately empty policy slots.
4. Multi-leg or conditional movement: no waypoints, no "follow/escort fleet X", no "avoid system Y", no "arrive together". Escorting troop ships one turn behind the warships took manual timing and failed once.
5. One invade order for several fleets/ships (each fleet or ship is a separate call; 2-3 calls per landing).
6. An explicit "retreat"/"evade" preview: can this fleet leave, by which lane.
7. See details of an order before undoing it: `fo orders` prints only "[3] Production", "[0] Ship Design".
8. List known foreign fleets/planets including remembered ones (see 2.5), list researched techs.
9. A non-interactive way to see only what changed at end of turn (I piped `end-turn` through sed to cut the queues).
Not tried, so no claim: scrap, alliance proposals, chat, `--json`, notes beyond one check.

## 5. Bugs

1. (T60-63) Bridge crash: `fo targets` -> "ERROR: connection closed without an answer (the game may have ended). See `fo-game status`."; then every command: "ERROR: cannot reach the game bridge for player AI_1 ([Errno 111] Connection refused). Last known bridge status: turn 60, running. The game server (pid 12179) is running; ...". Same crash from `fo planet 30` (T60) and `fo annex 30` (T63); the common factor is native planet Retepsia I [30]. Recovery only by `fo-game stop r1b` + `fo-game resume r1b`; `fo-game resume` alone says "Game server is already running." Orders of the turn are lost. After the T63 restart `targets` and `planet 30` worked and `annex 30` worked on T83.
2. `fo annex 30` with 91.1 IP: "OK: planet Retepsia I [30] will be annexed next turn for 254.7 IP." (exit 0). Should be refused.
3. Invade warning not cumulative (section 3.1): tells the player a winning invasion "will FAIL".
4. `fo production remove 1` -> "OK: removed #1 HY Seeder Mk. 1" but `fo production` still lists it for the rest of the turn (T60).
5. `fo production move 1 4` -> "OK: item moved from #1 to #4." Item ended at #3 of 5.
6. `fo move` for in-transit fleets: wrong start point, jumps, distance and ETA ("0 jumps, 0 uu, ETA 0 turns"); behaviour differs from the guide's "reverses along its current starlane".
7. `fo merge A B` output: "moved from fleet ? [2538]" (name missing).
8. `fo design-create` allows duplicate names silently.
9. `fo policy PLC_RACIAL_PURITY`: unresolved placeholders, e.g. "The bonus grows by  [PLC_RACIAL_PURITY_STABILITY_PER_TURN] per turn after adopting the policy, up to a maximum of  [PLC_RACIAL_PURITY_TARGET_STABILITY_SELF]".
10. `fo research available SHIPS`: silently empty for a category the guide advertises.
11. Ghost fleets shown as present in `fo system` (section 3.3); possibly a game-memory rule, but with my own detection in the system the interface could tell the object is gone.
Unsure whether bug or rule: new split fleet got stance obstructive instead of the parent's aggressive; new troop ships default to defensive; passive scouts were shot on arrival at both enemy capitals.

## 6. Friction

- Call budget: about 9 calls per turn early on; a full takeover orientation cost about 35 calls (status, empire, planets, fleets, empires, galaxy, several `system`, policies, research, designs, hulls, parts, species). A single `fo briefing` for a takeover (holdings, neighbours with last-seen ages, known threats within N jumps, idle assets, weakest known targets with troops/shields and my available troops) would save most of it.
- `end-turn` reprints both queues and all policies every turn (40+ lines); I filtered it. A `--brief` mode (events, combats, needs attention, changes only) would help. The repeated "Combat at Oa α: ME dealt 1" siege line appeared 12 turns running.
- Invasion planning needs `planet` (troops, shield), `fleet` (my troops), `path` (ETA, fuel), `system` (enemies) per target: 4-5 calls. `fo targets` could carry a column "troops needed / my troops in range / ETA".
- Parallel builds: one call per ship. Per-fleet stance + move for every new ship: 2 calls each (new troop ships should default to passive).
- Tables are very wide (species likes/dislikes on every planet page run to 1,500+ characters; `policies`, `research available` need 200+ columns). I cut them with `cut`/`sed` all the time. `fo planet` should hide likes/dislikes unless asked.
- Crash recovery costs 3 commands and the turn's orders.

## 7. What worked well

- `fo status`: queues, events, "Needs attention", and (later) "* COMBAT ..." summaries and "! THREAT" lines. I could play most turns from `end-turn` output alone.
- `fo move` confirmation: route, jumps, distance, ETA, "fuel needed X of Y" and the out-of-fuel warning.
- `fo fleet` / `fo fleets`: dmg/bout, HP, per-ship weapons. Duel outcomes computed from them were right twice, once to the exact bout.
- New-layout `fo combat`: per-ship dealt/taken, shots, "after combat" HP, totals per side.
- `fo invade` confirmation shows defenders and shield; displayed troop numbers were exact when fresh (20 vs 19.5 and 20 vs 16.1 both won).
- `fo adopt` / `fo focus` projections of IP; one-time policy cost matched the stockpile.
- `fo design-create` errors (slot order explained); `fo production options <planet>` (found the no-shipyard troop base that way); `fo targets` once it ran (environment per species, annex cost).
- Help text and the guide were enough to start without other documentation.

## 8. Top 10 improvements, ranked

1. Never let a command kill the bridge; catch per-command exceptions and make `fo`/`fo-game status` detect a dead bridge and say how to restart (or auto-restart).
2. Age and reliability on every remembered number: mark stale fleets/planets in all listings, say "troops as of turn 33" in `fo invade`, show visibility level and the reason an object is not visible (stealth vs detection strength), and drop or flag ghosts when I have detection on the spot.
3. Invasion support: cumulative troop check across orders, and after the turn an explicit result line (attackers, defenders, survivors, captured or not, ships lost).
4. Effective design stats: real damage per shot with current refinements and crew species, real HP, troop capacity in `designs`, `parts`, `design-create`; so old and new weapons can be compared.
5. A threat/intel view: all known foreign armed fleets and planets (including remembered, with last-seen turn and inferred owner), sorted by distance to my systems; warn in `fo move` and each turn when a route crosses a system with known armed enemies or a blockade.
6. Correct `fo move` for in-transit fleets (true start point, ETA, reverse or not) and explain blockade exits.
7. Validate before saying OK: `annex` without IP, `production remove/move` reflecting the real queue immediately, duplicate design names, unknown research category.
8. Cheaper turns: `end-turn --brief`, a takeover/overview briefing, parallel batch builds, multi-fleet `invade`/`move`, default passive stance for unarmed ships, a way to silence acknowledged "stationary fleet"/"free slot" reminders.
9. Decision numbers for policies and techs: what it would change for my empire (RP/PP/IP/stability delta), which prerequisite blocks an item, why a queued tech gets 0 RP, list of researched techs; fill the empty placeholders in policy text.
10. Diplomacy and ownership clarity: explicit "peace proposal rejected by X" status, and show enemy capitals as owned by that empire (or "owner unknown, probably X") instead of "-"/"unowned" so they are not offered as colony targets.

---
# r1b play-test log (mid-game and war scenario, takeover at turn 60)

## Running log of findings (raw, chronological)

### Turn 60 - orientation
- BUG (severe): `fo targets` killed the bridge. Output: `ERROR: connection closed without an answer (the game may have ended). See \`fo-game status\`.`
  Every later command: `ERROR: cannot reach the game bridge for player AI_1 ([Errno 111] Connection refused). Last known bridge status: turn 60, running. The game server (pid 12179) is running; if the game was just started wait a few seconds and retry.`
  `fo-game status` kept saying `player AI_1: turn 60, waiting for your orders` (misleading: bridge was dead). `fo-game resume` -> "Game server is already running."  Only `fo-game stop r1b` + `fo-game resume r1b` recovered it (from the turn-60 autosave; unsent orders would have been lost). The guide's troubleshooting line ("If fo says it cannot connect, the game is not running: see fo-game status / fo-game resume") does not cover this case (server running, bridge dead).
- INCONSISTENT: `fo fleets --all` / `--foreign` list only currently visible foreign fleets (3 Joining scouts), but `fo system 310` lists Integration scout [773] at Oa α (last seen turn 58), `fo system 355` lists monster Herd 695 (last seen turn 20), `fo galaxy` shows "foreign x1" in several systems, and `fo empires` says "known ships" Concord 4 / Joining 17 / Integration 2. `fo fleets --monsters` says "No fleets match." although I know a guard monster at Altamid that my warship is 1 turn from attacking. There is no command that lists all remembered foreign/monster fleets; I'd have to `fo system` every system.
- `fo system` fleet table does not flag stale fleets (773 shown as "at Oa α" with no "last seen" marker; only `fo fleet 773` says "NOTE: not currently visible; last seen on turn 58"). Planets do get "last seen turn N" in the notes column.
- CONFUSING: enemy planet Oa α III [415] (Concord) in my own system: `fo planet 415` says "Information last updated on turn 33 (not currently in detection range)" and stealth 5 (my detection strength is 10, I have 2 planets + a warship in the system). Yet combat 19 on turn 59 lists it as a participant (HP 0/63, took 1). The "not currently in detection range" explanation is evidently wrong (probably stealth, and the shown stealth 5 is a stale turn-33 value). I cannot tell whether it is invadable (troops 0/0 as of turn 33).
- Combat report 19: `Ravivar [2282] ship HP 178/208 dealt 1 in 2 shots took 0` - weapons are 30 x1, 30 x1, so 2 shots dealing 1 damage total is unexplained (shield? defence meter? only last bout?). Also lists `Oa α [310] system HP 0/0` under "Side: unowned (monsters / natives)" and my fleet object "Battle Fleet 2287 fleet HP 0/0" as participants: noise.
- GOOD: `fo status` on takeover gives a solid overview (queues, needs attention, stationary fleets). `fo fleet` shows dmg x shots and HP for both sides so the Altamid monster fight could be estimated (72x4=288 vs 250 HP; 57x4=228 vs my 376 HP).
- BUG (severe, turn 60): `fo planet 30` (native planet Retepsia I, Ugmors) killed the bridge exactly like `fo targets`. Turn 63: `fo annex 30` killed it too. After the third stop/resume (turn 63) `fo targets` and `fo planet 30` suddenly worked and `fo combat` output had a new format, so the interface code apparently changed under me mid-game.
- NOTE for developer: each crash needed `fo-game stop r1b; fo-game resume r1b` (2 extra commands + ~10 s) and silently discards all orders issued this turn.
- `fo research available SHIPS` -> "0 researchable techs" (no error). Guide says category is SHIPS; real categories are SHIP_WEAPONS / SHIP_HULLS / SHIP_PARTS. Unknown category should be an error listing valid ones.
- Research queue: `#0 Orbital Generation [PRO_ORBITAL_GEN] - 0 RP/turn, 0% done, 46 turns left` sits first in the queue and gets 0 RP for many turns with no explanation (prerequisite missing? which?).
- `fo empire` says "techs researched: 33 of 209" but there is no way to list WHICH techs are researched.
- `fo designs` "attack" column shows base part damage (36 for 2 mass drivers) but real ships show 36 x1, 36 x1 (Abaddoni) or 30 x1, 30 x1 (Derthrean BAD_WEAPONS). `fo parts` says Mass Driver capacity 18. Nothing tells me the upgraded/real damage of a design before building or that pilot species changes it.
- `fo design-create` accepts a duplicate name without warning ("Raider" twice -> `ERROR: design name 'Raider' is ambiguous` later). No command to delete/obsolete a design. Output of design-create for a troop ship does not show troop capacity (only attack/HP/speed/cost); had to call `fo design 2335`.
- BUG (display): `fo production remove 1` -> "OK: removed #1 HY Seeder Mk. 1 from the production queue." but `fo production` in the same turn still listed both Seeders; I removed "again" (#2) and it also said OK. Next turn exactly one Seeder was gone. So the removal is real but the queue display is stale for the rest of the turn (guide: "Queue edits apply immediately"). Risk: double removal of the wrong item.
- `fo orders` is uninformative: prints `[3] Production`, `[0] Ship Design` ... with no detail of what each order does, so `fo undo` is guesswork.
- Policy cost: guide says one-time; confirmed by stockpile (46.65 -> 33.70 after adopting 14 IP policy -> 34.75). `fo adopt` printed an accurate projection. GOOD.
- `fo policy PLC_RACIAL_PURITY` has unresolved placeholders: "The bonus grows by  [PLC_RACIAL_PURITY_STABILITY_PER_TURN] per turn ... up to a maximum of  [PLC_RACIAL_PURITY_TARGET_STABILITY_SELF]" - the numbers one needs are missing.
- GHOST MONSTER: `fo system 355` showed `Herd 695 monster warship 57 250/280 aggressive at Altamid` next to my own fleet after I arrived (turn 61), with no stale marker. No combat happened. `fo fleet 695`: "NOTE: not currently visible; last seen on turn 20". `fo combats --turn 53` shows Concord vs Integration fought there; the monster is evidently long dead. I planned a fight against a ghost. The system/galaxy views must mark (or drop) fleets that are not currently visible when I have detection in that system.
- Enemy capitals shown as unowned: `fo system 210` -> `Royal Nit α I [400] gasGiant owner -  ... details never scanned`; `fo system 295` -> `Imperial King β II [305] owner -`. Combat 21 lists `Imperial King β II [305] planet` under "Side: unowned (monsters / natives)" although it shot my scout for 90. `fo planets --owner 3` -> 0 planets. `fo targets` lists `Royal Nit α I [400]` as a colonisation candidate. `fo empires` meanwhile says Concord capital system = Nit α. The interface should infer/mark "owner unknown (probably Concord capital)".
- Both scouts set to `passive` were destroyed on arrival at enemy capitals (King β turn 61, Nit α turn 62). `fo move` gives no warning that the destination contains known armed enemies/defended planets (the info was there: 14 foreign fleets at King β).
- Diplomacy: `fo diplomacy propose-peace N` works; answers only come as taunting chat lines ("We will see you dead first!"). No explicit "proposal rejected" status line. `fo status` showed 5 chat lines, `fo diplomacy` 6 (one "What? Aren't you dead yet?" from AI_2 dropped in status).
- Turn 63 combat 25 (my Atlas vs Integration planet Adhafera II): report readable; knocked def/shield to 0.
- Turn 64 combat 27: an Integration Atlas (same class) arrived unannounced; my ship went 346 -> 58 HP. No warning was possible: foreign fleets in transit toward a system I occupy were not visible/listed. Report was clear ("dealt 217 in 8 shots, took 288 in 8 hits"; decoy soaked a shot, 2 shots wasted on the planet for 1 dmg).
- New ships default to stance `defensive` even troop ships (guide recommends passive) - minor.
- INVASION 1 (turn 64): `fo invade 2543 415` -> "OK: 1 ship(s) with 6 troops will invade Oa α III [415] (defending troops: 0, shield: 0)". The "defending troops: 0" is a turn-33 value (planet "Information last updated on turn 33") but the confirmation does not say so. Result turn 65: only event "On Oa α III [415]: there was a ground battle with Concord [empire 2]." Planet still Concord, my ship gone. No outcome, no numbers (attackers 6 vs defenders ?). `fo planet 415` still shows troops 0/0 (turn 33). The "max troops" accounting lines sum to 19.2 with an "unknown -19.20" fudge line, which is the only hint that real troops may be ~19.

### Turns 65-86 (raw log, continued)
- T65/66: `fo build-ship 25 425 2` / `fo production quantity 1 4` build the copies ONE AFTER ANOTHER (x4 troop bases: "3.78 PP/turn ... 11 turns left"); nothing says quantity is sequential. To build in parallel I had to issue `fo build-ship 25 425 1 --front` three times (3 calls).
- T66: my last scout (ordered T62 to Retepsia via Adhafera) was "forced to halt by a Integration blockade" at Adhafera and destroyed. `fo move` did not warn that the route passes a system where I had just fought an armed enemy; long-running move orders are never re-checked/flagged.
- T67: `fo merge 2538 2382` -> "OK: 1 ship(s) moved from fleet ? [2538] into fleet Troop Fleet 2382 [2382]." (source fleet name shown as "?").
- T69: I ended two turns in a row and missed that 3 troop bases + a Raider were delivered a turn earlier than the "turns left" shown at queue time (3 turns shown, arrived after 3 end-turns counted from T66 = T69; my misread, but ETA as an absolute turn number would prevent it).
- T70: `fo design-create Lancer SH_ROBOTIC SR_WEAPON_2_1 x3 ...` -> "attack 90 ... cost 152.1 PP". `fo designs` lists Raider (3 mass drivers) as attack 54, but the built Raider shows `36 x1, 36 x1, 36 x1` = 108/bout. So the table says Lancer 90 > Raider 54 while the real comparison may be 90 (or more?) vs 108. I could not find out what a new laser would really do, so I did not build it.
- T70: `fo policies`: "blocked (prerequisite policy missing or excluded by an adopted policy)" for PLC_MODERATION / PLC_INSURGENCY / PLC_NATIVE_APPROPRIATION - does not say which policy/tech is the blocker.
- T70->71 INVASION 2: 4 troop bases, 24 troops -> "Oa α III [415] was captured by Hegemony". Planet then showed troops 9.11 => defenders had been ~14.9 (interface had said 0). Planet now shows `stealth 45` (interface had said `stealth 5` and "not currently in detection range"): the real reason I never saw it was stealth 45 > my detection strength 10, which no output told me.
- T71: `fo focus 415 FOCUS_INFLUENCE` -> "new targets: ... influence +2.97 (meters move ~1 per turn toward targets)". Empire income went -0.04 -> +2.95 in ONE turn (good for me, but the "~1 per turn" hint was wrong here).
- T71: `fo production move 1 4` -> "OK: item moved from #1 to #4." but the item ended at #3 (queue had 5 items #0..#4; result: Raider, Legion, Legion, Seeder, Troopers). Moving up (`move 3 2`) was exact.
- T73: `fo split 2282 --name "Home Guard"` -> "OK: new fleet [2917] created with ship(s) Ravivar [2282]." (name applied but not echoed). New fleet stance was `obstructive` although the parent fleet was `aggressive`.
- T76: Strike Force (Atlas+Raider) arrived at Adhafera; the enemy Atlas had left along the same lane in the opposite direction (no combat in lanes) and caught my troop fleet following one turn behind at Altamid: "fleet Legion Group [2382] was forced to halt by a Integration blockade", 288 damage to the 2 Legions (112/400 HP left). Nothing in the interface shows foreign fleets in transit unless within detection range, and nothing tells which exits a blockaded fleet may use.
- T76: event "At Adhafera [330]: Next turn enemy ships arrive!" - no way to see what is arriving (`fo fleets --all` showed only the Atlas at Altamid). It turned out to be 2 troop ships (destroyed, combat 38).
- T76: `fo move 2892 310` for a fleet in transit 4 uu out of Oa α toward Altamid printed "route: Altamid [355] -> Oa α [310]: 1 jumps, 87.8 uu, ETA 2 turns". The fleet did NOT reverse (guide: "first finishes or reverses along its current starlane"); it flew on to Altamid. T77 `fo move 2892 355` printed "0 jumps, 0 uu, ETA 0 turns ... route: Altamid [355]" while still 9 uu away. Same at T82 for fleet 2970 mid-lane ("0 jumps, 0 uu, ETA 0 turns", 36 uu away). Path/ETA for in-transit fleets starts from the next system and ignores the remaining leg.
- T78 combat 40: Raider (108/bout, 288 HP) vs IN Atlas (72/bout, 356 HP) -> both destroyed in bout 4 ("ME dealt 432, Integration dealt 288"). Exactly what dmg/bout x 4 vs HP predicted on T76: the fleet numbers ARE sufficient to estimate a duel.
- T78: `fo move 2970 25` -> "WARNING: the route needs 3 fuel but the fleet has 2; it will stop when fuel runs out." Useful. (The fleet arrived anyway with fuel 0/2 because supply ranges shifted.)
- T81 INVASION 3: `fo invade 2377 335` and `fo invade 2533 335` each answered "OK: 1 ship(s) with 10 troops will invade Adhafera II [335] (defending troops: 16.1, shield: 0). WARNING: your troops do not exceed the defenders - the invasion will FAIL and the ships are lost." The warning ignores the other invasion order on the same planet; 20 > 16.1 and the planet was captured on T82.
- T83: `fo annex 30` with 91 IP in the stockpile -> "OK: planet Retepsia I [30] will be annexed next turn for 254.7 IP." (exit 0). The order should have been refused (help: "you need the IP in your stockpile"; `fo targets` said "annex 254.7 IP (not yet possible)"). No IP was deducted; I invaded in the same turn so I cannot say what the annex order alone would have done.
- T83->84 INVASION 4 (natives): 2 Legions, 20 troops vs "defending troops: 19.5" (again with the false "will FAIL" warning) -> "Retepsia I [30] was captured". Displayed troop numbers are exact.
- T85: `! THREAT: armed Integration(E4) fleet unnamed [3215] (1 ships, dmg/bout 72, HP 376) heading to Adhafera [330] (YOUR system).` - exactly the warning I needed; combat 48 next turn left it at 34 HP. GOOD.
- T85->86: colony ship -> `fo colonize 3058 35` -> "will establish a colony of SP_ABADDONI (pop 1) ... Environment: good" -> colonised. GOOD.
- Research stayed at exactly 14 RP from T60 to T86 although I adopted PLC_ALGORITHMIC_RESEARCH on T60 ("Boosts Research"); nothing predicted or explained the zero effect.
- "Needs attention: STATIONARY FLEETS without orders" lists every garrison/siege fleet every turn (6 fleets at the end); "POLICIES: free policy slots" nags every turn too. No way to acknowledge.
