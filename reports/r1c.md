# r1c - systematic audit of the `fo` text interface (final report)

Scope note: game `r1c` died on turn 1 when one of my bad-input tests (`fo annex 256`) crashed the game client (bug B1).
I could not recover it (`fo-game resume r1c` refuses while the client-less server is alive; stopping the server was not
permitted in my sandbox), so I started an identical game `r1c2` (`fo-game new --name r1c2 --stars 30 --opponents 2
--aggression typical --seed r1c --shape disc`, same galaxy and empire) and played that to turn 24. Replay/log findings
refer to `games/r1c2` unless `r1c` is named. `fo-game new` made r1c2 the default game; I set the default back to `t4`.
The server process of r1c (pid 18261) is still running without clients.

## 1. Coverage

Last turn reached: r1c turn 1 (crashed), r1c2 turn 24. About 152 tool calls; 257 `fo` commands in r1c + ~360 in r1c2.
`--json` tried on 33 commands. `--help` / `help <cmd>` tried on design-create, events, undo, research, production, diplomacy.

| command | works? | notes |
|---|---|---|
| help, help <cmd>, <cmd> --help | yes | `help research` lists category "SHIPS" that does not exist; alias `prod` only in `production --help` |
| guide, guide <topic> | yes | `guide nope` prints ERROR but exits 0; several statements wrong (see 3, 4) |
| rules | yes | raw rule keys, no explanations; not JSON |
| status | yes | good overview; PP/RP/pop are projected values (see I1); JSON lacks queues/policies |
| wait, end-turn, end-turn --no-wait | yes | `end-turn --bogus` ends the turn (unknown flags ignored) |
| orders | partly | opaque descriptions; contains refused orders (B8) |
| undo | NO | never works (B2) |
| events [--turn] [--last] | partly | `--turn N` crashes for a past turn with a combat (B6); `--last K` = last K turns, undocumented |
| combats, combat <id> [--full] | yes | clear report; "1 bouts" vs 4 rounds; `--json combat` is text |
| empire, empires, stats [STAT] | yes | `stats X` first row labelled turn 0; MILITARY_STRENGTH_STAT unexplained |
| galaxy (+--near --jumps --unexplored --all) | yes | default hides unreachable systems silently; jumps 2147483647 |
| system | yes | fields in a system only in JSON |
| path [--speed] | partly | `--speed 0` -> traceback; fuel forecast unreliable (I4) |
| research (show/available/add/--front/--pos/remove/clear) | yes | bad category -> empty table, no error; "Nothing to add." |
| tech | yes | unresolved placeholders in descriptions |
| production (show/options) | partly | options advertise invalid locations (B4) |
| production remove | partly | applied by server, but display + indices stale for the rest of the turn (B5) |
| production move | partly | moving down lands one position short (B5) |
| production quantity | yes | accepted on stale/removed items |
| production pause | yes | works |
| production resume | NO | no-op with "OK" (B3) |
| build, build --front | partly | false "OK" when the game rejects the location (B4) |
| build-ship (id, SD_ key, quantity, --front) | yes | display name ("Outpost Ship") not accepted although guide uses it |
| building-type (+--raw) | partly | no cost when item not currently enqueueable; "can be enqueued now at" wrong (B4) |
| fleets (+--foreign --monsters --all --system), fleet, ship | yes | ship "age 1073741825 turns" |
| move, stance | yes | no danger warning; good errors for enemy fleets |
| colonize | yes | good errors (other system, uninhabitable, owned, no pod); duplicate orders possible |
| invade | rejections only | error lists all reasons at once (good); not tested with real troop ships |
| scrap | yes (ship) | duplicate orders; no event when the ship disappears; building scrap not tested |
| split, merge | yes | new fleet does not inherit stance; "fleet ? [846]" |
| designs [--all], design, hulls, parts, design-create | yes | good slot errors; duplicate names allowed, no delete; hulls/parts not JSON |
| planets (+--all --owner --natives), planet | yes | values one turn old (I1); `--owner 9` -> empty table, no error |
| targets [--jumps --all] | yes | useful; natives annex cost shown |
| annex | CRASH / rejections | own planet kills the client (B1); natives without IP: good error |
| focus | yes | no warning about the immediate influence penalty |
| policies, policy, adopt, de-adopt | yes | good slot/IP errors; refused adopt leaves an order (B8); placeholders in text; not JSON |
| diplomacy (show, propose-peace, accept-peace, declare-war), chat | yes | peace with Concord obtained on T20; no validation of pointless messages |
| species, pedia | yes | not JSON |
| rename | yes | empty name -> wrong reason in error |
| notes (list/add/del/clear) | yes | `--json notes` is text; unknown subcommand ignored |
| py | yes | syntax error -> raw traceback |
| fo-replay summary / --all --every / turn N / html / bundle | yes | see 6 |

## 2. Bugs and wrong results

B1 (critical). `fo annex 256` (own capital) kills the game.
  Output: `ERROR: connection closed without an answer (the game may have ended). See \`fo-game status\`.` exit 2; every
  later command: `ERROR: cannot reach the game bridge for player AI_1 ([Errno 111] Connection refused).`
  ai-logs/AI_1.log last line: `Order.cpp:800 : AnnexOrder given context with no source...`; freeoriond.log: `AI Player #2,
  named "AI_1" quit before empire #1 ... Unable to recover server terminating`, all clients dropped.
  Consequences: (a) the crashing command is not in commands.jsonl; (b) the 65 orders of that turn were never written to
  orders.jsonl; (c) `fo-game status r1c` keeps saying "server: running ... player AI_1: turn 1, waiting for your orders"
  (status.json still running:true); (d) `fo-game resume r1c` answers "Game server is already running." - the guide's
  recovery advice ("see fo-game status / fo-game resume") does not work without a `fo-game stop` it never mentions.

B2 (major). `fo undo` never works. Fresh game, first order of the game:
  `fo move 280 168` -> `fo orders` shows `[0] Fleet Move 280 to 168` -> `fo undo 0` ->
  `ERROR: the order could not be rescinded: Fleet Move 280 to 168`. Same for production, rename, adopt, enqueue-tech orders.

B3 (major). `fo production resume <#>` does nothing but prints `OK: item #1 resumed.`
  T20: `production pause 1` -> PAUSED; `production resume 1` -> OK; `fo production` still "PAUSED"; on T21 the server still
  had it paused and `! PRODUCTION: 17.50 of 20 PP are unspent`. `fo py 'fo.issuePauseProductionOrder(1, False)'` returns 1
  and also has no effect. So `pause` is irreversible; the only way out is remove + re-add (49% progress lost).

B4 (major). False success of `fo build` and wrong location lists.
  T12: `fo build BLD_SHIPYARD_ORBITAL_DRYDOCK 164` (164 is an outpost) ->
  `OK: queued #0 ship SD_OUTPOST_SHIP (design 32) at Nekkar I [256] - 20.41 PP/turn, 13.4% done ...` (the text of the
  existing first queue item), exit 0. Same for `fo build BLD_REGIONAL_ADMIN 164`. Nothing was enqueued (queue on T13
  unchanged). `fo production options 164` listed both as buildable at Ishtar I [164], `fo building-type
  BLD_REGIONAL_ADMIN` said "can be enqueued now at: Kholdan I [64], Ishtar I [164], Nekkar I [256]".
  T1: `production options` lists "Abandon Outpost" as possible at the populated capital.

B5 (major). Production queue editing.
  - `production remove N` prints OK, but the item stays in `fo production` until the turn ends (marked "no progress (not
    funded)", JSON turns_left -1). The server does remove it. Meanwhile indices are stale: T6 `production remove 1`, then
    `build-ship SD_OUTPOST_SHIP 256 2` -> "queued #2", then `production quantity 1 1` -> "OK: quantity of #1 set to 1"
    for the removed item.
  - `production move 0 2` (3 items) prints "item moved from #0 to #2" but the item is at #1; `production move 0 1` prints
    "OK: item moved from #0 to #1" and nothing changes. Moving up works.

B6 (medium). `fo events --turn 12` (past turn that had a combat) -> `INTERNAL ERROR in bridge ... commands.py line 627,
  in combat_oneline ... TypeError: '>=' not supported between instances of 'str' and 'int'`. Reproducible; `events --turn 3`
  and `combats --turn 12` work.

B7 (medium). Other tracebacks: `fo path 124 168 --speed 0` -> ZeroDivisionError traceback; `fo py 'x='` -> raw traceback.
  The source line printed in tracebacks changed during my session (core.py line 298 first showed
  `resp = commands.dispatch(self, argv, req)`, later `if argv and argv[0] == "_reload":`), i.e. the file on disk no longer
  matched the running bridge, so traceback text can be misleading.

B8 (medium). A refused order stays in the order list. T22 (and T1 in r1c):
  `fo adopt PLC_SYSTEM_INFRA` -> `ERROR: the game refused to adopt ...: not enough influence: it costs 80 IP but only 39.39`
  but `fo orders` then shows `[2] Adopt Policy PLC_SYSTEM_INFRA in category ECONOMIC_CATEGORY slot -1` (cannot be undone,
  B2). It was sent and ignored by the server. Same class: the two dead "Production" orders of B4.

B9 (medium). Unknown options are silently ignored: `fo end-turn --bogus` ended my turn; `fo status --json` (flag after the
  command) prints text; `fo notes zzz` lists notes.

B10 (medium). `--json` is not JSON for: policies, policy, hulls, parts, species, species X, diplomacy, rules, notes, pedia,
  building-type, combat <id>, orders when empty ("No orders issued yet this turn."), and every error ("ERROR: ..." text).
  JSON with less than the text: `empire` (only {"resources"}), `status` (no queues, policies, holdings, other empires),
  `research` (no names, categories, unlocks, totals), `planet` (no likes/dislikes, effect accounting, environment).
  Sentinels leak: ship `age: 1073741825`, `turns_since_focus_change: 32772`, `last_battle: -65535`, galaxy
  `jumps 2147483647` (also in text).

B11 (low). Exit codes differ from the guide: usage errors exit 1 (guide: 2); "cannot reach the game" exits 2 (guide: 3);
  `guide nope` exits 0.

B12 (low). Text defects: tech and policy descriptions with unresolved placeholders, e.g. `fo tech PRO_ROBOTIC_PROD`:
  "on all planets with the Industry Focus by  [PRO_ROBOTIC_PROD_TARGET_INDUSTRY_PERPOP] per Population ... requires a
  stability of  [PRO_ROBOTIC_PROD_MIN_STABILITY]"; same in PLC_PROPAGANDA, PLC_BUREAUCRACY, PLC_TECHNOCRACY - the numbers
  a player needs are missing. `fo rename 296 ""` -> "rename rejected (object must be yours)". `fo fleet 862` after
  `scrap`: header "speed 0 | fuel 0/0", ship row "75, 8/8". T23: "Production: 20 PP/turn, 20 allocated" with the single
  item at "20.57 PP/turn". `adopt PLC_TECHNOCRACY` in the turn it was de-adopted says "one-time cost of 10 IP" but costs 0.

## 3. Inconsistencies (between commands, and prediction vs outcome)

I1. `planets` / `planet` show meter values one turn older than `status` / `empire` / replay.
  T4: status "industry 16 PP ... research 6.98 RP ... income +7.00 ... population 21.3"; `planets`: "pop 20.9/25, ind 15/16.6,
  res 6/7.0, inf 6/7". The production queue advanced by exactly 16 PP (54.3% -> 71.7% of 91.7), so status is right.
  T10: `fo planet 64` "stability: 1", replay turn 10 says 2.0; Nekkar ind 17.8 (fo planets) vs 18.8 (replay).
  T17: status 18.91 PP / 5 RP; planets sum 19.5 / 6; `empires` table and `stats` 19.5 / 6.
  `planet` prints "population 20 -> next turn 20.42" where "next turn" is what the server already has.
I2. Influence: after `adopt PLC_PROPAGANDA` `planet 256` says "influence +3.00 (target +7.00)" while status says
  "income +4.00/turn". T10: status "income +5.43/turn" at turn start, "+5.31/turn" later in the same turn, real change +5.40.
I3. IP forecasts were exact in 7 of 9 checks (T1, T3, T7, T11, T15, T21, T22). Misses: T9 "expected next turn: 12 IP",
  actual 10.43 (upkeep of the colony founded the same turn not included); T20 status implied 37.87 (33.36 + 4.51), actual 35.88 after
  `fo focus 64 FOCUS_INFLUENCE` (focus-change penalty with Bureaucracy; the focus command did not mention it).
I4. Fuel: `move`/`path`/guide say "each arrival at a system outside your supply network costs 1 fuel". Observed:
  Battle Fleet Tejat->Ishtar "fuel needed 1 of 4": T6 at Ishtar 4/4, T7 (left for Tschai) 3/4, T8 at Tschai 3.1/4, T9 3.2/4,
  T11 at Ithil 2.2/4, T12 (left Ithil) 1.1/4. Scout 288 at Hoyle α with 3.1: `move 288 68` (in supply) "fuel needed 0 of
  3.1" -> next turn 2/8. Fuel seems to be charged when leaving an unsupplied system; per-leg forecasts were wrong both ways.
I5. ETAs: all fleet ETAs (12 checked) and research/production "turns left" came true when the queue was not changed.
  Batch items: "x2 ... 92.5% done, 6 turns left" on T11, first ship delivered T12 (ETA is for the whole batch).
I6. Events vs state: all events matched visible changes (arrivals, colonisation, outposts, production, research, combat).
  Not reported as events: scrapped ship (T20), production cost jumps (outpost ship 74 -> 91.7 PP after adopting
  Centralization, back to 74.2 after dropping it), peace treaty (only as chat lines and in the status footer).
I7. T2 event "Subterranean Habitation [GRO_SUBTER_HAB] has been researched" after one turn with 5 RP (cost 24, prerequisite
  unknown); `fo tech` says "status: complete, progress 0%, prerequisites: Planetary Ecology (MISSING)". Probably a free
  species tech; nothing says so.
I8. Combat: fo "1 bouts" vs replay "(4 bouts)"; enemy planet "defence 73/103 after combat" (fo) vs "30 / 60" (replay HTML).
I9. Naming: design 148 is "SD_MARK_1" (fleets, designs, production text), "Frigate Ms" (events, production JSON, remove
  message); tech categories "GROWTH" (research available) vs "GROWTH_CATEGORY" (tech); guide/help category "SHIPS" vs real
  SHIP_WEAPONS / SHIP_PARTS; `help diplomacy` lists 8 actions, the error message 11.
I10. Guide vs game: PLC_PLANETARY_INFRA "+1 economic and +1 social slot" - observed economic 1 -> 3, social unchanged.
  `hulls` footnote says structure is a base value still to be multiplied; SH_BASIC_MEDIUM 80 = HP 80 of a built design.
  Design SD_MARK_1 "fuel 3.5", the ship has 4/4. Empire "supply range covers 1 systems" with planet supply range 2 (T1).

## 4. Unclear output, unclear errors, undocumented terms

- `fo orders`: "Production" (x16), "Scrap", "Set Fleet Aggress", "Ship Design" carry no parameters; research `clear` shows
  as 6 separate orders; superseded orders stay. Not usable to check what will be sent.
- "unknown available building type 'BLD_GAS_GIANT_GEN'" (same text for a real but locked building and a typo);
  "unknown tech 'NOPE'" without suggestions; "Nothing to add." for an already queued tech; `research available NOPE` and
  `planets --owner 9` print empty tables.
- `research remove` takes a key, `production remove` an index; research positions start at 0 and `--pos 99` is clamped.
- Production line "x2 ... (cost 73.8 PP ...)": per unit or batch is not said; percentage is of one unit.
- Status event text is GUI text: "please click on the word **Greetings**".
- Species traits (BAD_RESEARCH, GREAT_INFLUENCE, LITHIC) need a `pedia` lookup each; MILITARY_STRENGTH_STAT, "detection
  strength", `uu` are not explained where shown. Accounting labels are odd ("Propaganda Broadcasts +4.00",
  "Cultural Archives +10.00" for target industry).
- `targets`: "jumps" changes meaning (from capital early, later 0 for systems where I own a planet); "uninhabitable" vs
  "uninhabitable (0)".
- `galaxy` default: "2 systems listed (of 3 known)" without saying `--all` shows the rest.
- "STATIONARY FLEETS without orders" repeats every turn for a parked guard fleet; "COLONY SHIP waiting" for outpost ships.
- `diplomacy` log line "ME -> Concord(E2): noMessage"; `accept-peace` without a proposal and `declare-war` while at war
  both answer OK. Diplomatic messages are sent immediately and are not in `fo orders` (not documented).
- `events --last K` is not explained; `building-type` omits cost when the item is not enqueueable right now.

## 5. Missing information or actions

- No working undo (B2) and no way to resume a paused item (B3).
- No warning when moving unarmed ships into a system with an enemy armed planet/fleet (lost a scout at Pyrrus β, which
  `galaxy` already listed as "Joining(E3) x1").
- Fields (ion storm etc.): system 48 slowed my scout 75 -> 55 and raised stealth; only `--json system` shows "fields": [408],
  no command describes field 408.
- No "hold/sentry" order to silence the stationary-fleet reminder; no per-fleet remaining range ("can reach / can return").
- No command to delete or obsolete a design; duplicate design names are allowed.
- No cause for cost changes or free techs; no event for scrapping; `planet` does not show a pending colonise/outpost order.
- Policy adoption: nothing shows that re-adopting in the same turn is free, or how slots will change.
- `focus`: no statement of the immediate penalty (Kholdan influence -1.54 -> -3.56 the next turn).
- First-unit ETA of batch items; refund on scrap; what `allowed_stockpile` means.
- Recovery: guide should say `fo-game stop NAME` then `fo-game resume NAME`; `fo-game status` should detect a dead client.

## 6. Replay and logs

Good:
- `fo-replay summary --all` is a readable timeline: per-turn empire table, events of all empires (research, policies,
  builds, colonisation, combat, losses) and the agent's order commands. `turn N` gives true state of empires, owned planets
  and all fleets. Numbers agree with what `fo status` showed me (T2, T3, T10, T11, T16, T17, T24: PP, RP, IP, pop, techs).
- HTML viewer rendered without JS errors (Chromium): map, slider, supply shading, charts, events, per-turn Agent tab
  (commands with decoded descriptions, final orders, sitreps), System tab, combat table. `bundle` works.
- `commands.jsonl` keeps every command with full output, ok flag, ms and turn: the reason for a rejected order is there.
- `turns/turn_NNNN.json` is a rich fog-of-war snapshot (queues with progress, known objects with visibility/last_seen,
  events with template+vars, stats, supplied systems). `messages.jsonl` has chat, diplomatic messages and status changes.

Missing or wrong:
- A crashed turn is invisible: in `r1c` the crashing command is not in commands.jsonl, orders.jsonl does not exist, and
  `fo-replay summary --game r1c --all` shows turn 1 with no agent commands and no hint that the game ended abnormally.
- Order outcome is not recorded. orders.jsonl marks `"ok": true` for the no-op builds (B4) and the no-op resume (B3), and
  the refused adopt (B8) appears in final_orders; nothing says what the server applied. A reviewer sees
  "> AI_1: fo build BLD_SHIPYARD_ORBITAL_DRYDOCK 164" as a normal order.
- `final_orders` are as opaque as `fo orders` ("Production", "Scrap", "Set Fleet Aggress"): the exact order set cannot be
  reconstructed from them; only from the command list.
- Rejected commands: the replay shows `[FAILED]` only for some (`undo 0`, `rename 328 Mine`), without the reason, and
  omits the others (45 failed commands in r1c2; I saw only these 2 marked). Read-only commands and their outputs are not in the replay at all,
  so "what the agent looked at before deciding" needs commands.jsonl.
- A command that produced several orders is repeated once per order (8 identical `fo research add ...` lines on turn 1).
  Orders issued through `fo py` are not attributed (T21: final_orders has 2 "Production", commands list 1).
- For `--json` calls commands.jsonl stores the text rendering and not the flag (0 of 356 entries hold JSON), although
  LOGS.md says `out` is what the agent saw.
- Replay snapshots (`replay/turn_NNNN.json`) lack: diplomatic status (the T20 peace is nowhere in summary/HTML), research
  progress, production item details (location, progress, quantity, paused), fleet fuel/stance/route/ETA, planet target
  meters and specials, unowned-planet details, fields/monsters detail, per-empire visibility. Agent notes are only in
  command outputs.
- messages.jsonl stores the greeting as raw key "[[AI_FIRST_TURN_GREETING_MSG302]]" while `fo status` showed the text.
- Summary without `--all` prints turn tables for turns 1, 11, last (plus event turns) without saying which rule is used.
- HTML: right-hand tables are clipped at 1500 px width (Troops / Shield columns cut off); Agent tab shows no failures.
- Inconsistent with play: combat bouts 4 (replay) vs 1 (fo); planet meters one step ahead of `fo planets` (I1).

Suggestions: write each command to commands.jsonl before executing it and flush orders.jsonl incrementally; after each
turn diff the queue/policy/fleet state against the issued orders and record "applied / ignored by server" per order;
give final_orders full parameters; add diplomacy, queue progress and fleet fuel/stance to the replay snapshots; add an
"abnormal end" marker; show failed commands with their error text in the Agent tab.

## 7. Top 10 improvements (by impact)

1. Make `annex` (and every order command) validate before calling the engine so no input can kill the client; when the
   client dies, make `fo-game status` say so and let `fo-game resume` restart it; document stop+resume.
2. Fix `undo` (or remove it and say so), and fix `production resume`.
3. Verify the effect of every order before printing OK (`build`, `production remove/move/resume`, `adopt`): re-read the
   queue/state and report what actually changed; never leave refused orders in the list.
4. Make `fo orders` and `final_orders` self-describing (item, planet, index, fleet, stance) and mark superseded ones.
5. Make `planets`/`planet` show the same current values that `status` uses, and label projections as projections.
6. Finish `--json` for all commands, return errors as JSON, and reject unknown options instead of ignoring them.
7. Fix the production display after `remove` (no stale indices) and the `move` off-by-one.
8. Correct the fuel model in `move`/`path`/guide, and add a danger warning for destinations with armed enemies.
9. Resolve the placeholders in tech/policy descriptions and explain cost changes, free techs and focus penalties.
10. Replay/logs: log commands before execution, record per-order outcome and failure text, add diplomacy and queue
    detail to the snapshots, fix `events --turn N` for combat turns.

---

# Appendix: running notes taken during the session
## Running notes

### Turn 1 raw notes
- status T1: event text contains GUI-only advice ("please click on the word **Greetings**") and raw markup.
- `galaxy` (default) prints "2 systems listed (of 3 known)" without saying how to see the third (`--all`); `galaxy --unexplored`/`--all` show `? [48]` with `jumps 2147483647` (INT_MAX leaking for "no known route").
- `empire`: "supply range covers 1 systems" while planet 256 has supply range 2 and `system 124` says "your supply range value here: 2" (unexplored neighbour not counted? check later).
- `research available NOPE` / `research available SHIPS` -> empty table, exit 0, no "unknown category" error. Guide lists category "SHIPS" but real categories are SHIP_WEAPONS / SHIP_PARTS (also DEFENSE, SPY ok). `fo tech` shows "GROWTH_CATEGORY", `research available` shows "GROWTH".
- `tech PRO_ROBOTIC_PROD`: description has unresolved placeholders: "by  [PRO_ROBOTIC_PROD_TARGET_INDUSTRY_PERPOP] per Population", "stability of  [PRO_ROBOTIC_PROD_MIN_STABILITY]" - the numbers that matter are missing.
- usage errors (`fo tech` without arg, `fo research add`) exit 1, guide says usage error = 2.
- `research add X` for already queued tech: "Nothing to add." (exit 0) - does not say "already queued at position N".
- `research add LRN_PHYS_BRAIN --pos 99` silently clamps; order text says "at index 99".
- `research remove 0` -> "unknown queued tech '0'": remove takes key only, production remove takes index only (asymmetry; not stated in error).
- `--json research`: array of {tech, allocation, turns_left, cost, progress, rp_spent, min_turns}; lacks name, category, unlocks, total RP/allocated/wasted that the text shows.
- guide: 'design name "Outpost Ship"' but `build-ship "Outpost Ship"` -> "no buildable design named 'Outpost Ship'"; only SD_OUTPOST_SHIP or id works. Yet `production remove` prints "removed #2 Outpost Ship".
- `build BLD_GAS_GIANT_GEN 256` -> "unknown available building type" (same message as for a nonexistent key BLD_NOPE; does not say "not unlocked yet, needs tech PRO_ORBITAL_GEN").
- production queue: `x2 ... (cost 73.8 PP, min 3 turns)` - unclear whether cost is per item or for the batch.
- BUG `production move 0 2` printed "item moved from #0 to #2" but the item landed at #1.
- BUG (major): after `production pause 2`, all further production edits are silently ignored although they print OK: `production resume 2` -> "OK: item #2 resumed." but still PAUSED; `production remove 2` -> "OK: removed #2 Outpost Ship" but item still listed; `production remove 1` -> "OK: removed #1 Scout" but still listed, now 0 PP "not funded"; `pause 0` worked, `resume 0` did not. `fo py 'fo.issuePauseProductionOrder(0, False)'` returns 1 but no change either. Queue ended as 3 items, 0 PP allocated, 14 wasted.
- `fo orders`: every production order is shown only as "Production" (16 identical lines) - impossible to know which is which; JSON has only {id, desc}.
- `fo undo 50` (a production order) -> "ERROR: the order could not be rescinded: Production" (no hint what to do instead).
- `fo orders` lists 35 research queue orders incl. ones that cancel each other (clear = 6-7 "Remove Tech" orders).
- `fo py 'x='` prints a raw Python traceback exposing bridge path (/home/user/foai/bridge/foai_bridge/commands.py line 2906), exit 1.
- `--json notes` prints the plain-text notes, not JSON. `notes zzz` (unknown subcommand) silently lists notes, exit 0.
- `rename 296 ""` -> "rename rejected (object must be yours)" (wrong reason; object is mine, name is empty).
- `events --last 1` prints all events of the turn; `--last K` meaning is not explained in `events --help`.
- `building-type X`: help promises "cost, description, where it can be built" but output has no cost / build time (only in --raw FOCS); for an item already queued says "cannot be enqueued at any of your planets right now".
- `stats PLANET_COUNT` history labels the first row "turn 0" while game turn is 1.
- `diplomacy accept-peace 2` with no pending proposal and `declare-war 2` while already at war both answer "OK: sent ..."; not listed in `fo diplomacy` message log (only the peaceProposal is). Diplomatic messages are not in `fo orders` (sent immediately, cannot be undone; undocumented). Error text lists extra actions (allies, peace, war) not in `help diplomacy`.
- `fo orders`: "Set Fleet Aggress" (no fleet id, no stance), "Ship Design" (no name), "Production" (nothing).
- BUG (major): `fo undo <id>` failed for every order type tried (production, rename, fleet move, adopt policy, enqueue tech): "ERROR: the order could not be rescinded: <desc>".
- BUG: refused `adopt PLC_CENTRALIZATION` ("ERROR: the game refused ... not enough influence") still left "[54] Adopt Policy PLC_CENTRALIZATION ..." in `fo orders` (and it cannot be undone).
- After `adopt PLC_PROPAGANDA`: `planet 256` "influence +3.00 (target +7.00)", accounting "Propaganda Broadcasts +4.00; Imperial Palace +3.00", but status/empire say "income +4.00/turn". Inconsistent (7 vs 4).
- `path 124 168 --speed 0` -> INTERNAL ERROR in bridge, ZeroDivisionError traceback.
- `ship 300`: "age 1073741825 turns" (garbage). Ship fuel 4/4 vs design SD_MARK_1 "fuel 3.5"; `parts` says FU_BASIC_TANK capacity 0.50.
- `hulls` footnote says structure is a base value to be multiplied by a rule factor, but SH_BASIC_MEDIUM 80 == design HP 80 of SD_OUTPOST_SHIP (already multiplied).
- design-create: good slot errors. Duplicate names allowed (two "AuditWar2" -> `design AuditWar2` ambiguous); no command to delete/obsolete a design.
- CRASH (critical): `fo annex 256` (annexing my own capital) -> "ERROR: connection closed without an answer (the game may have ended)", exit 2 (guide says 3 = cannot reach game). ai-logs/AI_1.log last line: "Order.cpp:800 : AnnexOrder given context with no source..."; the AI client process died, freeoriond logged "AI Player #2, named AI_1 quit ... Unable to recover server terminating", saved FreeOrion_0001_*.mps and dropped all clients. The crashing command is NOT in commands.jsonl (last entry is the previous `focus 256`), all 65 orders of turn 1 were lost (orders.jsonl never written).
  After the crash: `fo-game status r1c` still says "server: running ... player AI_1: turn 1, waiting for your orders" (stale, status.json running:true), `fo-game resume r1c` says "Game server is already running." -> the guide's recovery advice (`fo-game status` / `fo-game resume`) does not work without `fo-game stop` first, which the guide does not mention.

### Game r1c lost at turn 1 -> continued in replacement game r1c2 (same seed/setup)
r1c could not be recovered by me: `fo-game resume r1c` refuses ("already running") while the client-less server is alive, and stopping the server was not permitted in my sandbox. I started `fo-game new --name r1c2 --stars 30 --opponents 2 --aggression typical --seed r1c --shape disc` (identical galaxy/empire) and reset the default game back to t4 (`fo-game use t4`) because `fo-game new` silently makes the new game the default for everybody.

### Turns 1-20 raw notes (r1c2)
- undo broken from the very first order: T1 `move 280 168` -> `[0] Fleet Move 280 to 168`; `undo 0` -> "ERROR: the order could not be rescinded: Fleet Move 280 to 168".
- `production move 0 2` (3 items) -> "item moved from #0 to #2" but lands at #1; `production move 0 1` -> "OK: item moved from #0 to #1" and nothing changes. Moving up (2->0, 1->0, 2->1) works.
- `production remove N`: says OK but the item stays in `fo production` (now "no progress (not funded)", JSON turns_left -1) until the turn ends; the server does remove it. While it is displayed, indices are stale: T6 `production remove 1` then `build-ship ... 2` reported "queued #2" and `production quantity 1 1` answered "OK: quantity of #1 set to 1" for the already-removed item.
- T2 event "Subterranean Habitation [GRO_SUBTER_HAB] has been researched" after 1 turn with 5 RP (cost 24, prerequisite GRO_PLANET_ECOL not yet known). `tech GRO_SUBTER_HAB`: "status: complete ... progress 0% ... prerequisites: Planetary Ecology (MISSING)". The other empires researched it normally on T8. No explanation anywhere (free species tech?).
- status/empire resource numbers vs planets table: T4 status "industry 16 PP, research 6.98 RP, income +7.00, population 21.3"; `planets`: "pop 20.9/25 ind 15/16.6 res 6/7.0 inf 6/7". Production progress proves 16 PP were really spent (54.3% -> 71.7% of 91.7 PP). T17: status 18.91 PP / 5 RP, planets sum 19.5 / 6, `empires`/stats 19.5 / 6. => `planets`/`planet` "current" values are one turn old; `planet` "population 20 -> next turn 20.42" where the "next turn" value is what the server already has. Replay confirms: T10 replay Kholdan I pop 1.2 stab 2.0, Nekkar ind 18.8; `fo planets` T10: pop 1.1, stab 1, ind 17.8. T17 replay Kholdan I pop 2.3 stab 9; fo: 2.1 / 8.
- T10 status at turn start "income +5.43/turn", a few commands later in the same turn (after `colonize`) "income +5.31/turn"; real change to T11 was +5.40.
- T9 `adopt PLC_CENTRALIZATION`: "expected next turn: 12 IP"; actual T10 10.43 (new colony upkeep not included in forecast). Other IP forecasts were exact (T1 16, T3 14, T7 12, T11 6.53, T15 15.20).
- Outpost ship cost 74 -> 91.7 PP the turn after adopting Centralization, back to 74.2 after dropping it, 95.7 when re-adopted; never explained by `policy PLC_CENTRALIZATION`, status or events.
- PLC_PLANETARY_INFRA: guide says "+1 economic and +1 social slot"; observed ECONOMIC 1 -> 3, SOCIAL stays 1.
- fuel: `move` forecasts vs reality. Battle Fleet 296: Tejat->Ishtar "fuel needed 1 of 4": T6 at Ishtar (outside supply) fuel 4/4; T7 (in transit to Tschai) 3/4; T8 at Tschai 3.1/4; T9 3.2/4; T11 at Ithil 2.2/4; T12 leaving Ithil 1.1/4. Scout 288 T18 at Hoyle α 3.1/8, `move 288 68` (Pandemonium, in supply) says "fuel needed 0 of 3.1" -> T19 in transit fuel 2/8. Looks like fuel is charged when leaving an unsupplied system, not on arrival as guide/`move`/`path` say. Per-leg forecast wrong both ways.
- system 48 (Maretta) contains a field (only in `--json system 48`: "fields": [408]); scout speed there 55 instead of 75 and stealth 15 instead of 5 with no explanation in text; no command shows fields.
- `targets`: "uninhabitable" vs "uninhabitable (0)" formatting; "jumps" column silently changes meaning (from capital -> from nearest own planet?).
- T11 event "At Ithil [204]: Next turn enemy ships arrive!" - it was one unarmed Concord scout; event text gives no id (system 204 "Fleets heading here" does - good).
- T11 moved scout 280 into Pyrrus β (enemy capital, listed in galaxy as "Joining(E3) x1"): no warning from `move`; scout destroyed T12 (planet def 30 + frigate).
- combat: `combats`/`combat 1` say "1 bouts", event log shows Round 1..4, replay says "(4 bouts)". Enemy planet: fo "defence 73/103 after combat ... took 0", replay table "HP after 30 / 60". `--json combat 1` is not JSON.
- BUG false OK: T12 `build BLD_SHIPYARD_ORBITAL_DRYDOCK 164` and `build BLD_REGIONAL_ADMIN 164` (164 = outpost) both answered "OK: queued #0 ship SD_OUTPOST_SHIP (design 32) at Nekkar I [256] ..." (text of the existing first item), exit 0. Nothing was enqueued (queue unchanged on T13), 2 dead "Production" orders were sent. `production options 164` and `building-type BLD_REGIONAL_ADMIN` ("can be enqueued now at: Kholdan I [64], Ishtar I [164], Nekkar I [256]") had advertised these locations.
- `production options 164` (outpost): ship designs listed with cost "?" and "NO VALID LOCATION (need shipyard / drydock?)" - fine, but 12 useless rows.
- batch `x2`: "92.5% done, 6 turns left" on T11, first ship delivered T12 - ETA shown is for the whole batch only; percentage is of one unit.
- "STATIONARY FLEETS without orders" lists a deliberately parked guard fleet every turn; no way to mark a fleet as holding.
- `colonize 304 64` twice -> two identical orders "[0] Colonize 64 with 308, [1] Colonize 64 with 308"; `scrap 842` twice -> "[2] Scrap, [3] Scrap". `planet 64` does not show a pending colonisation.
- `split 842 --name "Audit Wing"`: new fleet gets stance obstructive although source fleet was passive. After `scrap 842`: `fleet 862` header "speed 0 | fuel 0/0" while ship row says 75 and 8/8. `merge` message: "from fleet ? [846]".
- no event when a ship is scrapped (T20: ship count 4 -> 3, nothing in `events`).
- `fo help research` lists categories "GROWTH, PRODUCTION, LEARNING, CONSTRUCTION, DEFENSE, SHIPS, SPY_..."; real ones: SHIP_WEAPONS, SHIP_PARTS, SPY, DEFENSE...
- `guide nope` prints "ERROR: no guide section" with exit 0. `fo status --json` (flag after the command) is silently ignored and prints text. Alias `prod` only mentioned in `production --help`.
- --json is NOT JSON for: policies, policy X, hulls, parts, species, species X, diplomacy, rules, notes, pedia, building-type, combat <id>, orders (when empty: "No orders issued yet this turn."), and all errors ("ERROR: ..." plain text). `--json empire` = only {"resources":...} (no capital/techs/supply/meters). `--json status` lacks queues/policies/holdings/other empires. `--json planet` lacks likes/dislikes, effect accounting, environment; `turns_since_focus_change: 32772`, `--json system`: `last_battle: -65535`, ship `age: 1073741825`.
- naming: one design has 3 names: "SD_MARK_1" (fleets/designs/production text), "Frigate Ms" (events, production JSON `name`, remove message), id 148. build-ship accepts only SD_ key or id.
