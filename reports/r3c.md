# r3c - audit of `fo`, the replay and the logs (game g3c)

Auditor: tester agent r3c. Game `g3c` (30 systems, 3 empires; I played Hegemony = empire 1 = player AI_1, species
SP_ABADDONI; stock-AI autopilot until turn 30). No source code was read; `fo py` was not used; `fo-game` was run
only as `fo-game logs g3c`.

## 1. Verdicts

| area | verdict | main reasons |
|---|---|---|
| `fo` commands | **sufficient with gaps** | A whole game phase (expansion, design, war, siege, invasion, diplomacy) could be played with text only; refusals are explained, almost every prediction I checked was exact. Gaps: fields (Void Rift / Nebula) are invisible although they halve speeds and break ETAs; contradictory `colonize` orders leave an untracked engine order; `simulate` ignores arriving fleets and native planets; `--json data` is much poorer than the text for the main overview commands. |
| replay | **sufficient with gaps** | Raw files, `summary`, `turn N`, `bundle` and the HTML viewer agree with what happened (colonies, combats, losses, capture) and show per turn what the agent ordered, what was refused and why, plus its notes. But regenerating meters (defence, shield, troops, fuel) in the snapshots are one growth step ahead of what the engine really used - during a 12-turn siege and the invasion the replay shows shield 8 / troops 6 where the true values were 0 / 3. Stale / replaced orders are not always marked. |
| logs | **sufficient** (small gaps) | `commands.jsonl` contained every one of my ~617 commands (also usage errors and refusals) with exactly the text and data I received; `orders.jsonl`, `messages.jsonl`, turn snapshots and `bridge.log` match LOGS.md. From the logs alone one can tell what the agent knew, did and what failed. Gaps: `seq` restarts at 1 after a resume, a few undocumented entry shapes, one exit status logged differently from what the shell got, engine error spam. |

## 2. What I did

- Played turns 30 -> 53 (23 end-turns), about 617 `fo` commands (106 of them answered with an error on purpose or by
  refusal). The machine was restarted at turn 51; the game was resumed from the autosave and I continued.
- Exercised every command of `fo help` (except `py`, forbidden), most of them with wrong arguments / unknown options,
  and 66 command lines with `--json` (all valid JSON).
- Orders: moves (`--safe`, `--via`, contradictory, repeated), stance, focus (what-if and set), research
  add/move/remove/clear/`--front`/`--pos`, production options/remove/move/quantity/pause/resume, `build`,
  `build-ship` (`--front`, `--parallel`), own designs (R3C Zort [1146] built on T49, R3C Half created and deleted),
  policies adopt/de-adopt (Propaganda, Liberty -> Algorithmic Research), merge/split/rename/hold/scrap, explore
  (`--bold`, `--off`, `--list`), mute, notes add/del/clear, chat, diplomacy (peace proposals to both AIs, both refused),
  `fo orders` / `fo undo` for move, stance, focus, policy, scrap, colonize, invade.
- Events in the game: 3 outposts (Mirach I T34, Diadem I T40, Perseus II T53), 1 colony via `BLD_COL_ABADDONI`
  (Mirach I, T46), 17 combats (scout kill T35, natives planet + E3 warship at Chort β T37-38, 12-turn siege of the E3
  outpost Thabit β III, loss of my scout T46), invasion and capture of Thabit β III [244] on T52->53 with 12 troops.
- Logs: compared my own command list with `commands.jsonl` (multiset comparison, nothing missing), 66/66 `--json`
  answers identical to the logged `out` / `data`, read `orders.jsonl`, `messages.jsonl`, `turns/`, `bridge.log`,
  `status.json`, `freeoriond.log`, `ai-logs/`, `engine-logs/run_01..02`, `server.out`, autosaves.
- Replay: raw files field by field against REPLAY.md, `summary` (plain, `--all`, `--from/--to/--every`, misuse),
  `turn N`, `bundle`, `html`; viewer opened in headless Chromium at 1600x950 and 420x800: all five tabs, slider,
  first/prev/play/next/last, Space and arrow keys, speed select, three checkboxes, wheel zoom, drag, click on a
  system, click on a key event, click on a chart; several screenshots inspected by eye.
- Could not exercise: a successful `annex` (the only natives I could see are Ancient Guardians, "can never be
  annexed"), an accepted peace / alliance (both AIs refuse), exit code 3 (the game was always reachable when I
  called `fo`; the restart happened between my commands).

Predictions that I checked and that were exact: influence stockpile of the next turn (5 times, to 0.01), focus change
numbers for this turn (PP 13.5 / RP 10.76 / IP +3.05), `fo path` distance / ETA / fuel (outside fields), production
progress and "N turns left", colony building 5 turns, design stats of my own design (HP 376, damage 72, fuel 2.5),
combat damage per bout 144, `simulate` "you take ~6", invasion forecast ("12 troops vs 3, shield 0 - would take it this
turn" -> "INVASION SUCCEEDED").

## 3. Findings

### HIGH

**H1. Replay snapshots show regenerating meters one growth step ahead of what the engine used (shield, defence,
troops, fuel).** Files `games/g3c/replay/turn_0041.json` ... `turn_0052.json`, planet 244 (E3 outpost besieged by my
fleet 917), compared with the agent view `players/AI_1/turns/turn_00NN.json` and `fo planet 244`:
```
replay turn_0052: {'owner': 3, 'defense': 6.0, 'shield': 8.0, 'troops': 6.0, 'max_shield': 8.0, 'max_troops': 6.0}
agent  turn_0052: {'owner': 3, 'defense': 0.0, 'shield': 0.0, 'troops': 3.0, 'max_shield': 8.0, 'max_troops': 6.0}
fo planet 244:    defence 0/30 | shield 0/8 | troops 3/6 ... change at the end of the turn to: defence 6, shield 8, troops 6
```
The agent values are the true ones: every combat of the siege dealt exactly 1 damage (nothing to shoot down), and on
T52 12 troops captured the planet ("defenders shown before: 3"), which is impossible against shield 8. The same on the
new owner's side (`turn_0053`: replay defense 6 / shield 8, agent 0 / 0). Fuel too: fleet 917 replay 1.1 / 1.2 / 0.1 /
0.2 on T37-40, agent 1.0 / 1.1 / 0.1 / 0.1 (the replay is not even self-consistent: 1.2 - 1 jump = 0.1?); natives
planet Chort β Asteroids [256] shield 3432 / 2940 in the replay vs 3424 / 2932 for the agent. REPLAY.md says "All
meter values in the snapshots are the *current* values, i.e. the ones the engine uses while processing that turn".
`fo-replay turn N`, the bundle and the viewer's System tab repeat the wrong numbers. A reader of the replay concludes
that the agent invaded a shielded planet with 6 defenders, i.e. cannot reconstruct why the invasion worked.
Expected: snapshot = the values the players' clients see on that turn.

**H2. Contradictory `colonize` orders leave an engine order that the bridge does not track, cannot undo and does not
mark.** T33: `fo colonize 863 8`, `fo colonize 863 4`, `fo colonize 863 8` (each answered OK). After that:
```
fo orders ->  [1] Colonize 4 with 859
              [2] ship Cor Leonis [859] colonizes planet Mirach I [8]
fo undo 1 ->  ERROR: order 1 (Colonize 4 with 859) cannot be undone automatically.
              The game engine can take back only these orders: colonize, invade, annex, scrap. ...
orders.jsonl turn 33 final_orders: {"id": 1, "desc": "Colonize 4 with 859", "command": null}, {"id": 2, ...}
```
Two colonise orders for the same ship went to the server; the outpost appeared on planet 8, but nothing in `fo`,
`orders.jsonl`, `fo-replay turn 33`, the bundle (`orders` without `superseded_by`) or the viewer says which one
counted, and the error text contradicts itself (a colonize order "cannot be undone", "the engine can take back only
... colonize"). Expected: the second command removes the first engine order (as `fo undo` does), or the survivor is
marked `superseded_by`, and `fo undo` works on it. (A single colonize / undo / colonize sequence on T39 and
invade / undo / invade on T52 worked correctly.)

**H3. Fields (Void Rift, Nebula...) are invisible in `fo` and in the replay, although they halve ship speed; ETAs and
design speeds are silently wrong.** My troop fleet 1180 (speed 60) was shown with speed 30, ETA at T44 "7 turns", at
T46 "5 turns", at T47 "7 turns", arrival T52; the new R3C Zort had speed 38 where `fo design` / `fo designs` say 75;
scouts showed speed 55 and 37.5. The only explanation is in `fo pedia` ("Void Rift ... reduces ship Speed by 50%").
No command lists fields: `fo system` has nothing, `fo --json system 16` -> `"fields": []`, `fo galaxy`, `fo path`
(ETA computed without them), `fo fleet` (no reason given for the reduced speed); the replay has no fields either, so
a reader sees fleets crawl without cause. Expected: fields in `fo system` / `fo galaxy` / `fo path`, a note in
`fo fleet` ("speed 30 of 60: inside Void Rift"), and fields in the replay snapshots.

### MEDIUM

**M1. An auto-explore move replaced by a manual move is not marked superseded.** `orders.jsonl` turn 30:
`{"id": 16, "desc": "auto-explore: move fleet Battle Fleet 917 [917] to Thabit δ [72] ..."}` and
`{"id": 18, "desc": "move fleet Battle Fleet 917 [917] to Alhague [16]"}` - no `superseded_by` on 16, while order 17
(stance) correctly carries `"cancelled_by": 19, "superseded_by": 19`. Viewer and `fo-replay turn 30` show both moves
as valid.

**M2. `fo simulate` leaves out combatants.** (a) T36 at Chort β [248]: simulate listed only an E3 scout; the real
combat was my aggressive fleet against the native planet Chort β Asteroids (576 damage dealt to it) - the planet was
not in the simulation. (b) `fo simulate 248` -> "nothing to simulate" while `fo fleets --foreign` showed E3 warship
[428] arriving there with ETA 1 (the fight happened next turn); same at 144 with an incoming scout. Expected: natives
/ planets that an aggressive fleet will attack are included; known arrivals are at least mentioned.

**M3. `--json` `data` carries much less than the text for the overview commands.** `empire` (only `resources`; no
capital, supply groups, techs, meters), `status` (turn, resources, attention, events, combats - no queues, fleets
under way, auto-explore notes, policies, holdings, other empires), `galaxy` (no owner / fleet columns), `path` (path,
distance, fuel_needed - no ETA, no supply flags, no threats), `system` (ids only), `planet` (no effect accounting, no
annex diagnosis, no "values change at end of turn"), `combat`. `simulate`, `pedia`, `guide`, `help`, `rules` and every
"OK / Nothing changed" order answer (`invade`, `notes clear`...) have no `data` at all. A JSON-only agent must parse
`text` anyway.

**M4. Auto-explore strands scouts although `fo guide` / `fo help explore` say it minds fuel and returns to supply.**
Scout 324 ended at Rukbat β with fuel 0 ("waits ... for fuel (0; +0.1 per turn outside supply)", still there 20 turns
later); scout 760 sat at Chih Nu with fuel 3.1 of 5 needed and was shot on T46; `fo explore 917` chose a target
needing "fuel 2 of 2" for a warship with 2 fuel.

**M5. Negative influence is not flagged.** `fo adopt PLC_PROPAGANDA` -> "expected next turn: -0.44 IP" without a
warning; next turn `fo status`: "stockpile -0.44 IP" and "Needs attention (0)" although the guide says the stockpile
must never go below 0 (the INFLUENCE reminder exists as a mute kind).

**M6. `fo research move` reports a no-op as success with a wrong explanation.** `fo research move DEF_GARRISON_2 999`
-> "No change: DEF_GARRISON_2 is already at position N (its prerequisites must stay before it)", exit 0 - the request
was to move it *back*, prerequisites are irrelevant, and it could have moved. Same for `PRO_FUSION_GEN 999`.

**M7. Combat data disagree between `fo` and the replay.** `fo --json combat 1` -> `"bouts": 1`; replay
`combats_0034.json` -> `"bouts": 4, "bouts_with_fire": 1`. `fo --json combats` participants contain
`"772": [-104.0, 40.0]` (negative HP) and entries for the fleet and the system object with `[0, 0]`. The enemy ship is
nameless in `fo combat 1` ("[772]") while the replay knows "Modesty". `fo combat 10`: "Chih Nu II ... 48/39 after
combat" (value above its maximum).

**M8. `fo explore 956` (a speed-0 Comsat) answers "OK: ... NOT started" with exit 0**, gives a wrong reason ("the 3
remaining unexplored system(s) are inside the supply range of empires you are at war with" while `fo galaxy
--unexplored` listed 13 and the ship cannot move at all), still issues a stance -> passive order and still prints the
hint "It gets a new target automatically". Expected: refusal (exit 1), reason "fleet cannot move", no side order.

**M9. `fo-replay summary --all` is not "as typed".** Identical consecutive commands are collapsed (`fo move 863 168`
twice and `fo diplomacy propose-peace 3` twice appear once); a pseudo command `> AI_1: fo explore '(auto)'` appears
that was never typed (REPLAY.md: "shown as they were typed") and without the target it chose; `fo mute --clear` is
missing from the `#` lines; the AIs' refusal of my peace proposals (chat messages in `messages.jsonl`) is not in the
summary at all, so a reader does not learn the outcome of the diplomatic exchange.

**M10. HTML viewer in a narrow window (420 px): the map collapses to a strip about 40 px wide**; the legend line
below it is wrapped one word per line and the turn label is clipped ("Turn 39 / 5"). The right-hand panel stays
usable. Screenshot `/tmp/claude-0/s/920469251874/scratchpad/r3c/v_narrow_initial.png`. Expected: map above the panel.

**M11. `fo production options`: column "attack" is the base value** (SD_MARK_1: 18) while `fo designs` shows
"dmg/bout now" 36 for the same design - two different numbers for the same thing in two commands.

**M12. `fo build BLD_MILITARY_COMMAND` was accepted twice (planets 272 and 172) with OK**, although
`fo building-type BLD_MILITARY_COMMAND` says it cannot be enqueued when one is already enqueued. (I removed both, so
the outcome at build time is unverified.)

**M13. Diplomacy help contradicts itself.** `fo help diplomacy`: "check `fo diplomacy` next turn"; the answer to
`fo diplomacy propose-peace 2`: "AI empires answer at once ... run `fo diplomacy` now". The help lists 8 actions, the
error for an unknown action lists 11 (also `allies`, `peace`, `war`).

**M14. Engine log error on every turn.** `freeoriond.log`: `[error] server : ServerApp.cpp:1102 : UpdateCombatLogs
can't fetch log with id = 0 ... skipping.` - 57 times in `engine-logs/run_02`, 15 times in the 2 turns after the
resume; `bridge.log` says "turn start; 2 combat logs requested" on turns with one combat and "17 combat logs requested"
after the resume. Harmless for play, but it buries real errors. Also `ai-logs/AI_1.log`: 11 x `[error] ai :
Order.cpp : AnnexOrder given planet that does not meet its species annexation condition: SP_ANCIENT_GUARDIANS` - more
often than I ran `fo annex` (queries seem to issue trial orders).

### LOW

- L1. `commands.jsonl`: `seq` restarts at 1 after the resume (line 607: `"seq": 1` after `"seq": 606`); LOGS.md does
  not say so and there is no resume marker in `commands.jsonl` / `orders.jsonl`; `turn_seconds` of turn 51 (121.5)
  counts only the time after the resume. `fo-replay summary` and the viewer show no sign of the restart either.
- L2. `fo help nope` returned exit 2 to the shell but `commands.jsonl` has `"exit": 1` for it.
- L3. Exit codes for wrong arguments are uneven: `fo undo abc`, `fo research bogus`, `fo production frobnicate`,
  `fo build-ship 1133 272 0` -> 1 (usage errors, expected 2); `fo notes bogus` prints the notes with exit 0.
- L4. `commands.jsonl`: the "issued" `end-turn` / `wait` entries have no `exit` and no `json` key; internal entries
  `["_reload"]` and `["explore", "(auto)"]` are undocumented. `status.json` has undocumented keys `player`, `ts`,
  `running`. `bridge.log` starts with "turn -1".
- L5. `orders.jsonl`: `commands[].desc` for `research move X N` says "enqueue tech X".
- L6. Own messages are logged twice in `messages.jsonl` (`chat_sent` + `chat`; `diplomatic_message_sent` +
  `diplomatic_message` with `from_empire: 1`), and `fo status` / `fo diplomacy` show my own chat as "chat from AI_1".
- L7. Bundle: `failed` is absent (not `[]`) when nothing failed; `static.planets[].specials` absent when empty;
  `empires[]` has undocumented `game_colour`, `slot`.
- L8. `fo-game logs g3c` says the replay files are "produced by `fo-replay html` / `fo-replay export`" - there is no
  `export` subcommand (it is `bundle`).
- L9. Error text "designs cannot be deleted or renamed" (in the `fo undo` refusal) vs the existing `design-delete`.
- L10. `fo research remove X` on a tech not in the queue: "unknown queued tech"; `fo research add` prints "(added)"
  for prerequisites that were already queued.
- L11. `fo status`: "Production queue: 8 items" counted items I had just removed in the same turn.
- L12. `fo help mute` lists 10 kinds, `fo mute` lists 13 (SUPPLY, ANNEX, INVADE missing in the help).
- L13. `fo production options <planet>`: "7 designs cannot be built at Perseus Prime: ships need a shipyard" although
  that planet has a shipyard (a drydock is what is missing).
- L14. `fo production quantity <#> 2` on a `--parallel` item answers "OK ... x2 in parallel" - unclear whether it set
  the batch size or the number of batches.
- L15. `fo empires` statistics lag one turn (RP 19.0 vs 20.05 in `fo empire`) without saying so.
- L16. Summary line for a combat without fire: "shots fired in 0 of 4 bouts - Hegemony: 2 ship(s)" (one side only).
- L17. `fo guide` says outposts extend supply, but the medium outpost Mirach I had supply range 0 and caused a
  "SUPPLY SPLIT" for 6 turns; `fo targets` does not show the supply range a planet would give.
- L18. Charts tab: y-axis ticks of integer series are fractional ("3.8", "7.5" planets, "7.5" ships).
- L19. `fo-replay`: `--from 60` (beyond the last turn) answers "--from 60 is after --to 53" (true, but `--to` was not
  given). Misuse is otherwise handled well (exit 1 with a reason, exit 2 for bad syntax).

## 4. Every `fo` command

| command | result | remark |
|---|---|---|
| `wait` | ok | after `end-turn --no-wait` prints the new status |
| `end-turn [--no-wait] [--brief]` | ok | unknown option refused (2); logged twice as documented |
| `orders` | problem | stale raw engine order after contradictory colonize (H2) |
| `undo` | problem | works for move/stance/focus/policy/scrap/colonize/invade; H2; `undo abc` exit 1 (L3) |
| `status [--brief]` | problem | no warning for negative IP (M5); counts removed items (L11); `--json` thin (M3) |
| `events [--turn --last]` | ok | bad turn / bad number refused |
| `combats [--turn]` | problem | JSON participants with negative HP and non-combatants (M7) |
| `combat <id> [--full]` | problem | bouts differ from replay, nameless enemy ship, 48/39 (M7) |
| `mute` | ok | help lists fewer kinds than exist (L12) |
| `empire` | problem | text good; `--json` only `resources` (M3) |
| `empires` | ok | stats lag one turn (L15) |
| `stats [STAT]` | ok | unknown stat refused |
| `galaxy` (all options) | problem | no fields (H3); JSON lacks owner / fleet columns (M3) |
| `system` | problem | no fields (H3); JSON ids only (M3) |
| `path [--speed]` | problem | distance / fuel / threats correct; ETA ignores fields (H3); JSON thin (M3) |
| `research` (all sub-actions) | problem | add/remove/clear/--front/--pos ok; `move` no-op message wrong (M6); L10 |
| `tech` | ok | |
| `production` (all sub-actions) | problem | remove/move/pause/resume ok; "attack" column (M11); L13, L14 |
| `build` | problem | duplicate one-per-empire building accepted (M12) |
| `build-ship` | ok | `--front`, `--parallel`, default planet ok; quantity 0 -> exit 1 (L3) |
| `building-type [--raw]` | ok | |
| `fleets` (all options) | ok | stale fleets marked with last-seen turn |
| `fleet` | problem | reduced speed without a reason (H3) |
| `ship` | ok | destroyed / used-up ship explained |
| `move [--safe] [--via]` | ok | contradictory moves: later one replaces, marked superseded (except M1) |
| `simulate [--with]` | problem | omits natives planet and arriving fleets (M2); no JSON data |
| `hold` | ok | survives resume |
| `explore` | problem | strands scouts (M4); speed-0 fleet "OK: NOT started" (M8) |
| `stance` | ok | undo by counter-order, both marked |
| `colonize` | problem | forecast and result correct; contradictory orders (H2) |
| `invade` | ok | forecast exact, repeated order "Nothing changed", undo and re-issue correct |
| `scrap` | ok | undo ok |
| `split` / `merge` | ok | refusals explained (different systems, foreign fleets) |
| `designs [--all]` / `design` | ok | real stats matched the built ship (speed aside, H3) |
| `hulls` / `parts` | ok | |
| `design-create` / `design-delete` | ok | invalid part / slot refused with reason; premade design not deletable |
| `planets` (all options) / `planet` | ok | "values that count this turn / change at end of turn" is very useful; JSON thin (M3) |
| `targets` | ok | L17 |
| `annex` | ok (refusal only) | reason given ("can never be annexed"); success path not testable |
| `focus` | ok | what-if numbers exact |
| `policies` / `policy` / `adopt` / `de-adopt` | problem | IP forecast exact; no warning when it goes negative (M5) |
| `diplomacy` | problem | works, AI answers shown; help inconsistencies (M13) |
| `chat` | ok | own chat echoed as received (L6) |
| `species` / `pedia` / `guide` / `rules` | ok | no JSON data for pedia / guide / rules |
| `help [command]` | ok | exit status logged as 1, returned 2 (L2) |
| `rename` | ok | fleet, ship, planet |
| `notes add / del / clear` | ok | `notes bogus` exit 0 (L3) |
| `py` | not tested | forbidden by the task |
| unknown command / option, `--json` errors | ok | exit 2, `{"ok": false, "error": ...}` |

## 5. What works well

- Refusals are specific and say what to do instead; order commands verify the effect ("Nothing changed: ... already
  ordered"), and `fo invade` / `fo planet` / `fo focus` / `fo adopt` give forecasts that turned out exact.
- `fo status` "Needs attention" (INVADE, OUTPOST SHIP waiting, SUPPLY SPLIT, stationary fleets) with `hold` / `mute`
  kept the turn loop short; `status --brief` is enough for most turns.
- `commands.jsonl` is a complete, faithful transcript: every command, refused ones and usage errors included, with the
  exact output and data; `orders.jsonl` separates what was tried from what was finally sent, with `cancelled_by` /
  `superseded_by`.
- Restart at turn 51: notes, holds, auto-explore state, queues and designs survived; `orders.jsonl`, the turn
  snapshots and the replay continue without a gap or duplicate; the old engine logs moved to `engine-logs/run_02`,
  `server.out` has the launch line, `bridge.log` the "resumeLoadedGame" record; the replay of turn 51 was rewritten as
  REPLAY.md says.
- Replay: raw files have exactly the documented fields; events (outposts, colony, ships lost by name, capture,
  invasion landing) match what I saw in play; `fo-replay turn N` and the viewer's Agent tab show order commands, red
  `[REFUSED]` with the reason, the final orders with ids, the notes ("the agent's own words") and the full trace.
- HTML viewer: one self-contained file, no network requests, no console errors in any of my sessions; all controls,
  keys, tabs, chart and event click-to-jump work at 1600 px width.
