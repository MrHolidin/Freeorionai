# QA audit of the FOAI toolset - game `r2c`

Auditor: AI agent playing empire Hegemony [1] (player AI_1) in game `r2c`.
Scope: `fo` (all commands), `fo-replay` (all sub-commands), logs under `games/r2c/`, docs `REPLAY.md` / `LOGS.md`.
Play: 23 turns (turn 30 -> 53), 1050 `fo` calls logged at the time of the log audit, every order kind issued
(move, stance, hold, split, merge, rename, colonize/outpost, invade, scrap, annex (refused only), focus, adopt, de-adopt,
research queue edits, production queue edits, build, build-ship, design-create, diplomacy, chat, undo of each kind).
Results of play: peace with Concord, 1 native planet invaded (Tarak α I [252]), 2 outposts founded, 1 monster killed,
3 own ships lost in combat.

Not tested (stated honestly):
- exit code 3 / "game not reachable" / crash record in `commands.jsonl`: needs a stopped or non-existent game; I was
  restricted to `FOAI_GAME=r2c` and may not stop games, and the sandbox denied the one attempt with another game name.
- a successful `annex` (cost 176.8 -> 254.7 IP and "outside supply network" the whole game), bombard, a populated
  colony via colony ship or `BLD_COL_*`, fighters/carriers, alliances, elimination/victory, `fo-game resume`.
- everything that needs contact with another empire (`fleets --foreign`, `planets --owner N`, foreign combat):
  both stock AIs (species SP_SLY, "wouldn't survive" on every planet in reach according to `ai-logs/AI_2.log`)
  sat on 1 planet for all 53 turns with their colony ships parked at home, so there was never anything foreign to see.

---

## 1. Summary and verdict

| part | verdict | why |
|---|---|---|
| 1 `fo` commands | **Sufficient to play, NOT sufficient in order bookkeeping (`orders` / `undo`) and in a few data points** | 1050 calls, no crash, no traceback from the tool itself, error messages mostly excellent. All numeric forecasts I could check (production ETA, influence stockpile, focus preview, path ETA and fuel, threat warnings, mute/hold) were exact. But: contradictory and duplicate ship orders are accepted, `fo orders` diverges from the real engine state after `undo`, one command reports ERROR and still issues an order, destroyed ships are shown as alive, weapon strength is shown 2x too low in three places, `targets` recommends a building that does not exist. |
| 2 replay | **Sufficient for "what happened and what did the agent order"; NOT sufficient for "why"** | Raw files match REPLAY.md field by field (0 undocumented, 0 missing fields in 53 turns). Events are present, not duplicated, and matched what I saw. Viewer has no JS errors and all tabs work. Gaps: agent notes / queries are not in the replay, a partially executed command is shown as REFUSED, final orders are shown without ids and with identical texts, `attack` is half the real value, `bouts` is always 4, some doc mismatches. |
| 3 logs | **Sufficient, with gaps** | `commands.jsonl` is complete (seq 1..1050 without gaps, full text, failed commands included). Gaps: with `--json` the log stores the text, not the JSON the agent received; exit codes are not logged; refused research/production/diplomacy commands are missing from `orders.jsonl`; turn views lack "last seen" fleets although documented; engine logs of the autopilot phase (turns 1-29) are overwritten; `bridge.log` gets a traceback on every `fo-game status` and one at every autopilot hand-over. |

---

## 2. Bugs (ranked)

Turn numbers are game turns of `r2c`; all commands were run with `FOAI_GAME=r2c`.

### HIGH

**H1. Contradictory / duplicate ship orders are accepted, and after `undo` the order list no longer matches the engine** (turn 41)
```
fo colonize 1126 212   -> OK ... will establish an outpost on Rollage III [212]
fo colonize 1126 204   -> OK: ship Malachite [1122] will establish an outpost on Rollage V [204] next turn.
fo colonize 1122 212   -> OK            (same single ship, third order; `fo orders` lists all three as active)
fo invade 1079 252 ; fo invade 1100 252 ; fo invade 1100 252 ; fo invade 1100 252
fo undo 6 ; fo undo 15 ; fo undo 2
fo py "[(s, u.getShip(s).orderedInvadePlanet, u.getShip(s).orderedColonizePlanet) for s in (1079,1083,1087,1122)]"
   -> [(1079, -1, -1), (1083, 252, -1), (1087, -1, -1), (1122, -1, -1)]
```
At that moment `fo orders` still listed 8 invade orders and 2 colonize orders, i.e. the player is told the invasion with
18 troops and the outpost are ordered while only 1 of 3 troop ships (6 troops vs 13 defenders) would have landed and
no outpost would have been founded. I only noticed through `fo fleet 1100` and `fo py`. After re-issuing, the turn was
sent with 12 invade orders (4 per ship), `Colonize 204 with 1122` and two `Colonize 212 with 1122`
(`orders.jsonl` turn 41, ids 1,3,7-14,16-19). Engine log at the same time:
`ColonizeOrder::UndoImpl ship is not about to colonize planet` (`ai-logs/AI_1.log`, 00:59:01).
Expected: a second colonize/invade order for a ship replaces or is refused; `fo orders` shows the effective state.
Related: every per-ship engine order of one `invade` gets the same text "ships [1079, 1083, 1087] invade planet
Tarak α I [252] with 18 troops", so undoing "one" of them silently un-orders one ship.

**H2. A command answers ERROR (exit 1) but still issues an order** (turn 30)
```
fo move 1006,424 64   -> ERROR: fleet Herd 424 [424] is not yours        [exit 1]
fo orders             -> new entry "move fleet Recon Fleet 1006 [1006] to Wangülen [64]"
```
`orders.jsonl` turn 30 has it both ways: `commands`: `{"argv":["move","1006,424","64"], "ok": false, "error": "fleet Herd
424 [424] is not yours"}` and `final_orders` id 4 `"command": ["move","1006,424","64"]`. The guide says "ERROR ...
means the order was not issued; the game state is unchanged". Replay summary and viewer show it as `[REFUSED]`.

**H3. Destroyed ships and fleets are reported as alive, without any marker** (since turn 33, still at turn 53)
Peeper [1002] was destroyed in combat 3 on turn 32/33 (sitrep: "ship 'Peeper [1002]' was destroyed").
```
fo ship 1002  -> Ship Peeper [1002] | owner ME | fleet Eye One [1016] | at Arka β [236]
                 HP 40/40 | shield 0 | speed 75 | fuel 8/8 | detection 50 | stealth 5 | age 24 turns     (turn 53)
fo fleet 1016 -> Fleet Eye One [1016] | owner: ME | at Arka β [236], moving to Merak [12]
                 0 ship(s) ... HP 0/0 | speed 0 | fuel 0/0
```
The age even keeps counting. Expected: "destroyed on turn 33" or "no such object".

### MEDIUM

**M1. `undo` problems**
- Misleading refusal (turn 41): `fo undo 1` -> "ERROR: order 1 (ship Malachite [1122] colonizes planet Rollage V [204])
  cannot be undone automatically. The game engine can take back only these orders: colonize, invade, ..." - a colonize
  order, i.e. exactly a kind the text says can be undone. Same for `fo undo 5` (a move). Real reason: the order had been
  superseded; the message does not say so.
- Undo of a superseded order clobbers the current one (turn 30): `fo move 1006 12`, `fo move 1006 64`, then
  `fo undo 1` (the old move to Merak) issued `fo move 1006 196` and cancelled the *current* move to Wangülen.
  Superseded orders are not marked in `fo orders`.
- Order ids are reused inside a turn (turn 30): scrap orders had ids 225, 226, 228, 229; after undoing them the next
  orders got 228 (a move) and 229-232 (splits). In `orders.jsonl` turn 30, `commands` says "undo order 228: scrap
  building Automated History Analyser [992]" while `final_orders` id 228 is "move fleet Eye One [1006] to Merak [12]".
  An id is therefore not a stable reference, neither for the player nor for a log reader.
- `fo undo 17` (re-adopt Liberty) prints "will be adopted for a one-time cost of 17 IP" although nothing is charged.

**M2. Weapon strength shown 2x too low** (turns 30-53)
With SHP_WEAPON_1_2..1_4 researched, a Mass Driver does 36 per shot. `fo designs` before I owned such a ship:
SD_LARGE_MARK_1 "base attack 36, dmg/bout now 36+"; `design-create` said "damage/bout 36 or more". The built
cruiser does 72 per bout (combat 5: 4 shots, 144 damage in 2 bouts). After owning one, `fo designs` shows 72 but
`fo production options` still shows `attack 18` for Lancer (real 36) and 36 for ZLancer (real 72) at turn 53.
The replay inherits the low value (`"attack": 36.0` for the cruiser; empire tables and chart "Fleet attack").
The information needed (researched refinements) is known to the client from turn 1.

**M3. `fo targets` recommends an impossible action** (turn 52/53)
```
fo targets -> Wangülen I [68] ... adequate (4)  colony ship or outpost+BLD_COL_OURBOOLS (pop 4)
fo building-type BLD_COL_OURBOOLS -> ERROR: unknown building type 'BLD_COL_OURBOOLS'. Did you mean: BLD_COL_UGMORS, ...
fo species SP_OURBOOLS -> can colonize: no
```

**M4. Diplomacy state is stale within the turn and reported repeatedly** (turn 30/31)
- After Concord accepted, `fo diplomacy` messages showed "turn 30: status between Concord(E2) and ME is now peace"
  while the Relations block, `fo status` and `fo empires` still said "war", and `fo diplomacy declare-war 2` answered
  "ERROR: you are already at war with Concord(E2)". Only turn 31 showed peace.
- Turn 31 status printed "! DIPLOMACY: Concord(E2) ACCEPTED your peace proposal - you are now at peace." five times
  (once per proposal I had sent).
- `propose-alliance 3`, `end-alliance 2` return "OK: sent ..." but leave no trace in `fo diplomacy`; `end-alliance`
  is not validated although we were never allied. A cancelled proposal shows as "ME -> Concord(E2): noMessage".
- The OK text says "Next turn's status reports whether it was accepted" although the AI answered at once.

**M5. Production queue: REMOVED items can still be edited, indices shift** (turn 30)
`fo production move 5 0` -> "OK: Small Troop Ship moved from #5 to #0" and `fo production pause 6` -> "OK: item #6
Small Troop Ship paused." on items already marked REMOVED; live items change index although the guide says removed
items keep theirs; `fo status --brief` counts removed items ("Production queue: 10 items: Small Troop Ship no progress
(not funded); ..."); `fo planet 216` lists removed items unmarked.

**M6. Research queue: prerequisite is appended behind its dependent** (turn 30)
After `fo research remove PRO_NANOTECH_PROD`: `fo research add PRO_ADAPTIVE_AUTOMATION` -> "OK: Nanotech Production
[PRO_NANOTECH_PROD] queued at position 126", i.e. at the very end, far behind the tech that needs it.
`research remove` of a prerequisite gives no warning (the queue listing flags it afterwards).

**M7. `--json` is incomplete and in one case ignored**
- `fo notes --json` prints plain text (exit 0).
- No `data` at all for: `stats <STAT>`, `building-type`, `hulls`, `parts`, `policies`, `policy`, `diplomacy`,
  `species`, `pedia`, `rules`, `combat`, `mute`, `hold --list`.
- Partial `data`: `empire` (only `resources`; text has techs, supply, meters), `status` (no queues, holdings,
  policies, relations), `empires` (no statistics columns).
- `research available --json`: untranslated keys (`"short_description": "BUILDING_UNLOCK_SHORT_DESC"`,
  `"description": "CON_ARCH_MONOFILS_DESC"`, category `"CONSTRUCTION_CATEGORY"`) and another sort order than the text.
- `combats --json` participants are unlabeled arrays with negative HP (`"1002": [-14.0, 40.0]`) and include the
  system, planets and fleets as `[0.0, 0.0]`.
- Fog-of-war leak: `empires --json` (and `turns/turn_NNNN.json`) contain `"capital": 256` / `36` for empires I never
  saw, while the text says "unknown".

**M8. Documentation inside the tool is wrong in two places**
- `fo help design-create` example `fo design-create Lancer SH_BASIC_MEDIUM SR_WEAPON_1_1 SR_WEAPON_1_1 AR_STD_PLATE`
  -> "ERROR: part AR_STD_PLATE cannot be mounted in slot 3 (internal)...".
- `fo building-type BLD_SHIPYARD_BASE` ends with "(add --raw to see the exact scripted conditions and effects)";
  `fo building-type BLD_SHIPYARD_BASE --raw` -> "ERROR: unknown option --raw for `building-type`" (exit 2).

**M9. Orders that make no sense are accepted without warning**
- Immobile fleet (turn 41): `fo move 1126 64` (Outpost Base, speed 0) -> "OK: ... 1 jump, 39.1 uu, ETA None turns
  (speed 0), fuel needed 0 of 0."
- `fo scrap 284` (Imperial Palace) accepted silently; `fo scrap 1002` twice gives two scrap orders.
- `fo split 1002` on the only ship of fleet 1006 (turn 30): new fleet 1012, the old fleet vanishes, its move order
  and custom name are lost, no warning; then `fo merge 1006 1006` -> "there is no known object with id 1006".
- A refused policy order stays in the order list ("[14] adopt policy PLC_CENTRALIZATION (REFUSED by the game, no
  effect)") and is still transmitted: `freeoriond.log` has `Empire::AdoptPolicy asked to adopt policy
  PLC_CENTRALIZATION which is too expensive to adopt now` (twice), same for PLC_BOOTSTRAPPING and PLC_MODERATION.

**M10. Sitrep text bug** (turn 37): "At Miram δ [220]: the Hegemony [empire 1] fleet Recon Fleet 1030 [1030] was forced
to halt by a ERROR blockade." Cause visible in `ai-logs/AI_1.log`: 17x `VarText.cpp:352 : Substitution for tag:
empire and value: -1 returned empty optional<string>` (the blocker was a monster). The turn 33 variant was fine.

### LOW

- **Exit codes not as documented.** Missing arguments give exit 1 for most commands ("ERROR: missing arguments.
  Usage: ...") but exit 2 for `research add`, `notes add`, `py`; bad option values (`--speed abc`, `--turn x`,
  `--owner x`) give 1; unknown options give 2. LOGS.md: 2 = "unknown command / option, wrong arguments".
- **Arguments silently ignored or oddly accepted:** `fo system 196 extra`, `fo rules extra`; `fo notes bogus` lists
  notes (exit 0); `fo hold --off` without fleet just lists; `fo hold X --off` twice says "released" twice;
  `fo fleets --foreign --monsters`; `fo research add X --front --pos 1`; `fo research add X --pos -3` -> "Nothing
  changed ..."; `fo events --turn 99` / `--turn 0` -> "no record" exit 0; `fo events --last 0` shows the current turn;
  `fo planets --owner 99` -> 0 planets, no error; `fo targets --jumps -1` -> 0 candidates; `fo chat 1 hi` -> "OK: chat
  sent to ME".
- **Misleading messages:** `fo notes del x` -> "note number must be between 1 and 1"; `fo production move a b` ->
  "index must be between 0 and 6"; `fo rename 216 'Homeworld Rollage I'` (unchanged name) -> "rename rejected (the
  object must be yours; ...)"; `fo production options 252` (foreign planet) -> generic "ships need a shipyard";
  `fo build BLD_NOPE 216` -> "Did you mean: BLD_COL_ETTY?"; `fo policies` says PLC_MODERATION "blocked (prerequisite
  policy missing or excluded by an adopted policy)" without naming Technocracy, while `fo adopt PLC_MODERATION` at
  the same time said "not enough influence".
- **Undocumented but working:** `fo fleets --stale`, `fo research done` (both mentioned in hints, absent from usage).
- **Order list noise:** `fo research clear` creates one order per tech, all described "clear research queue" (127
  identical lines on turn 30); "(follow-up order)" duplicates for build-ship / build / split / merge.
- **No sitrep when a scrap takes effect** (shipyard 1043 scrapped turn 36, gone turn 37, events silent).
- **`fo fleet` header vs rows** after scrapping the only ship: header "speed 0 | fuel 0/0", ship row 75, 8/8.
- **Stale monster data:** Fafnir [420] had 204/240 HP in my own combat reports (turns 11, 33) but `fo fleet 424` kept
  "LAST SEEN turn 7 ... 240/240" until I killed it.
- **Design vs ship numbers differ:** SD_OUTPOST_BASE design HP 2 / detection 0 vs ship HP 12 / detection 25; Lancer
  design fuel 3.5 vs ship 4/4; `fo parts` "on your ships now" empty for DT_DETECTOR_1 while I owned scouts.
- **Guide vs behaviour:** guide says new warships start "obstructive"; Cruiser and Lancer appeared "aggressive".
  `fo help fleets` says 3 bouts against planets-only, guide says 4.
- **History gaps:** `fo events --turn 29` -> "no record" although `fo combats` knows the combats of turns 11 and 21;
  `fo stats SHIPS_LOST` history starts at turn 30 while `PP_OUTPUT` starts at turn 0 (turn 1 missing).
- **`fo empires`** statistics lag one turn (own "ship count 0" at turn 30 while `status` says 1 ship) without a note.
- **`fo empire`** lists Tarak α [248] in supply range while planet 252 carries "Not Connected to Empire Capital".
- **`fo-replay html --out /nonexistent_dir/x.html`** -> Python traceback (`FileNotFoundError`), exit 1.
- **`fo-replay summary`**: `--every 0` and `--every -2` behave like 1, `--from 40 --to 30` prints only the header,
  `--from 60` prints a "final (turn 53)" table; no message in any of these cases. `fo-replay --help` omits `--all`.
- **`fo-game status r2c`** writes an ERROR with a full Python traceback into `players/AI_1/bridge.log` every time it
  is called ("bad request: ... json.decoder.JSONDecodeError: Expecting value: line 1 column 1 (char 0)"); reproduced
  three times (00:49:43, 01:08:25 and again when re-run).

---

## 3. Inconsistencies and wrong predictions

Checked and **correct**: production ETAs (scout "2 turns" -> turn 32; shipyard "4 turns" -> 34; troop ships -> 37;
outpost base "4 turns" -> 41; scout -> 44), influence forecasts (turn 30 "expected next turn 10.97" -> 10.97; turn 32
12.28; turn 33 10.76; turn 38 49.73; turn 42 101.38), focus previews (capital industry 18.75 / research 11; planet 252
protection: stability 14, troops 38, defence 60 / shield 16), path ETA and fuel (troop fleet "ETA 4 turns, fuel needed
0 of 3" -> arrived turn 41 with 3/3; cruiser "fuel needed 1 of 2" -> 1.1/2), threat warnings (both scouts I sent
through warned systems were destroyed), invasion odds (18 troops vs 13 -> "INVASION SUCCEEDED"), `mute` expiry,
`hold` released by `move`.

Wrong or inconsistent:
1. **Research ETA ignores a known decline of RP.** Turn 30, after switching the capital to industry: "Zortrium ... 2
   turns left" (= turn 32); RP fell 13.84 -> 12.84 -> 11.84 as the same screen's target meters implied; turn 32 showed
   "99.7% done, 0.18 RP/turn, 1 turn left"; researched on turn 33.
2. **Replay vs `fo` on the same turn (31):** replay `production_detail.pp` Scout 6.12 / Troop Ship 5.88, `fo production`
   6.36 / 5.64 (`fo` was right: 11.6% progress on turn 32). Replay `turns_left` for the cruiser 16, `fo` 17.
3. **Combat length:** `fo combat` says "1 bouts" / "3 bouts", its `--full` log lists Round 1-4, the replay says
   `"bouts": 4` and "(4 bouts)" for every combat. Three different numbers for the same fight.
4. **Attack values:** see M2 (`designs` 72, `production options` 18/36, replay 36 for the same cruiser).
5. **Event text changes with later orders:** turn 42 status "INVASION SUCCEEDED ... your garrison is now 7 troops"
   became "11.4 troops" in the same turn after `fo focus 252 FOCUS_PROTECTION`. Current meters shown as "values that
   count for this turn's processing" also jump on a focus order (Miram γ I troops 18.3 -> 9.2).
6. **Diplomatic status** within turn 30: see M4.
7. **Costs drift without notice** between queueing and building (scout 12.2 -> 12.7, troop ship 29.6 -> 30.7 -> 30.4);
   documented, but the queue shows no "cost changed" hint.
8. **`fo orders` vs engine** after `undo`: see H1.

---

## 4. Replay problems

Commands run: `summary` (default, `--all`, `--from/--to`, `--every`, misuse), `turn N` (1, 42, 51, 0, 99, abc),
`bundle` (default, `--out`), `html` (default, `--out`). All exit 0 for valid input; `turn 99` -> "turn 99 not recorded
(have 1..53)" exit 1; bad integers exit 2.

Format
- Raw `static.json`, `turn_0001..0053.json`, `combats_0010/0020/0032/0036/0050.json`: every field of REPLAY.md is
  present, no undocumented field (checked over 159 empire rows, 2014 planet rows, 1252 fleets, 1321 ships).
- Bundle: top-level `game` and `meta` are undocumented; `agents.*.turns.N.failed` is documented as "non-order commands
  that returned an error" but also repeats every refused order command (turn 30: 103 of 230 entries duplicate
  `commands`); `tech_list` is dropped from the bundle's empire rows; `specials` of unowned planets (16 planets in the
  raw file) are lost because per-turn `planets` holds owned/populated planets only and `static.planets` has no specials;
  `static.planets[].name` is the final name ("Rollage Minor") for all turns.
- The open turn (53) has `events` and `combats` but no `commands` / `n_commands`; `commands_total` (1050) therefore
  differs from the sum of `n_commands` (1027). Not documented.
- `error` strings are cut at ~400 characters in `commands` and ~300 in `failed`, mid-word ("... a better opinion lower").

Content
- Events: all kinds I caused are there and match what `fo` told me (ships built turns 32/37/41/44/45/47/48/52/53,
  techs, policies adopted/dropped, WAR -> PEACE on 31, combats on 33/37/51 with correct losses, building gone on 37,
  outposts on 42/53, native planet taken + 3 troop ships landed on 42). No duplicates found in 53 turns.
- H2 is reproduced in the replay: `move 1006,424 64` is shown `[REFUSED]` although its order is in the turn's orders.
- Refused research / production / diplomacy commands (e.g. `production move 6 99`, `research add NOPE`,
  `diplomacy declare-war 2`) are not listed under `commands` and not printed by `summary --all`, although REPLAY.md
  promises "every order command the agent issued (refused ones as `[REFUSED: reason]`)". They only appear in `failed`.
- `orders` (final orders) are plain strings without ids, so "[cancelled by order 15]" cannot be resolved, and turn 41
  shows eleven identical lines "ships [1079, 1083, 1087] invade planet Tarak α I [252] with 18 troops" plus the stale
  "colonizes planet Rollage V [204]". A reader cannot tell which order won (the outpost went to 212).
- `attack` is the design base value, half the real damage for every empire (M2); the summary header says "sum of
  design attack values", the viewer chart says "Fleet attack (sum of weapon damage)".
- `bouts` is always 4, also when the fight ended after 1 or 2 bouts; `damage` counts overkill (54 on a 40 HP scout,
  `hp_after: -14`).
- `summary --all`: argv is joined without quoting (`fo rename 1006 Eye One`, `fo build-ship Small Troop Ship 216 2
  --parallel`, `fo rename 1006 ` for an empty name); multi-line errors break the one-line-per-command layout.
- Consumed outpost ships produce no `ships_removed` event (the outpost event implies it); a scrapped building appears
  only as "building(s) gone", indistinguishable from destruction unless the orders are read.
- Why did the agent act? Not reconstructible from the replay: `fo notes`, `hold`, `mute`, `chat` and all queries are
  absent (only `n_commands` counts them). My two notes of turn 30 exist only in `commands.jsonl`.

HTML viewer (`games/r2c/replay.html`, Playwright/Chromium, 1500x950 and 800x600)
- No console errors, no page errors, no failed requests. Slider, first/prev/next/last, arrow keys, Space, the three
  speeds, play-to-end, checkboxes, wheel zoom, drag pan, system click, chart hover and click, key-event click all work.
  Tabs Empires / Charts / Events / Agent / System render correct data for turns 1, 30, 33, 41, 42, 51, 53.
- Problems: Agent tab lists refused order commands twice (under "Order commands issued" and again under "Commands
  answered with an error"); messages are raw JSON lines (`{"kind":"diplomatic_message_sent",...}`); the bottom legend
  line overlaps map labels when zoomed or in a narrow window; planet kind "gasGiant gasGiant"; System tab shows
  no planet ids and no fuel / stance / speed for fleets; on turn 30 the Agent tab is ~58,000 characters with no
  filter or collapse.
- Screenshots: `/tmp/claude-0/s/920469251874/scratchpad/shots/` (e.g. `01_initial.png`, `t42_charts.png`,
  `t30_agent.png`, `t51_sys_arka.png`, `t41_agent_bottom.png`, `narrow.png`).

---

## 5. Log problems

`players/AI_1/commands.jsonl` - 1050 lines, seq 1..1050 without gaps, every command including unknown commands,
usage errors and commands sent while the server was processing; full output (longest 27,386 characters); `end-turn`
appears twice as documented.
- With `--json` (123 calls) `out` contains the plain text, not the JSON object the agent received; the `data` part is
  not logged anywhere. LOGS.md: "the full text the agent received".
- The process exit code is not logged; `ok: false` cannot distinguish 1 from 2.
- The 23 `[..., "->", "status"]` rows have no `json` key.

`players/AI_1/orders.jsonl` - 23 lines (turns 30-52), keys as documented plus an undocumented `ts`.
- Refused research / production / diplomacy commands and commands refused for an unknown option are not kept in
  `commands` (turn 30: `production move 6 99`, `production quantity 4 0`, `research add NOPE`, `build-ship 80 216 1
  --bogus`, 11 refused `diplomacy` calls), contrary to "a refused command is kept with `ok: false`".
- Rescinded orders vanish from `final_orders` and ids are reused (M1), so `commands` entries such as "undo order 228"
  point at a different order than `final_orders` id 228.
- Diplomatic messages are in `commands` but never in `final_orders` (they are sent at once); not documented.
- H2: the same command has `ok: false` in `commands` and an order in `final_orders`.

`players/AI_1/turns/turn_0030..0053.json` - all 24 present, content as documented except:
- "every known ... fleet ... including visibility and last-seen turn" is not true: fleets not currently visible are
  missing (turn 53: `fo fleets --monsters --stale` lists Herd 432 "LAST SEEN turn 36", the file has only 440, 456 and
  my own; turn 33 has only my scout although the monster fleet 424 was known).
- Contains the capital ids of never-seen empires (see M7).

`players/AI_1/messages.jsonl` - 32 lines; also contains sent messages (`diplomatic_message_sent`, `chat_sent`),
documented as "received" only; has `ts`. Complete for what I sent and received.

`players/AI_1/bridge.log`
- Startup: `[ERROR] turn -1: could not parse saved state: Traceback ... json.decoder.JSONDecodeError` right after
  "resumeLoadedGame (4136 chars of state)" - the state saved by the stock AI during autopilot is not JSON. Harmless
  here, but it is an ERROR with traceback in every autopilot game.
- `[ERROR] ... bad request: Traceback ...` for every `fo-game status` call (see LOW list).
- Otherwise clean: turn start / ready / "ended with N orders" for every turn, numbers match `orders.jsonl`.

Engine logs
- `freeoriond.log` and `ai-logs/AI_*.log` start at 00:47:28, the second server launch. The autopilot phase (launch
  00:47:04, turns 1-29) is overwritten; only `server.out` keeps both launches. LOGS.md does not mention this. Time
  stamps have no date.
- `freeoriond.log`: 80 `[error]` lines: 61x `UpdateCombatLogs can't fetch log with id = N ... skipping.` (the bridge
  requests combat logs every turn, also without combat: "1 combat logs requested"), 4x refused AdoptPolicy (M9),
  9x `SetTopLevelContent` and 6x Python converter warnings at start-up (stock FreeOrion noise).
- `ai-logs/AI_1.log`: 51 `[error]` lines, all explained by my misuse tests or by M10/H1 (17x VarText, 11x AnnexOrder
  condition, RenameOrder, ScrapOrder, ColonizeOrder::Check, `ColonizeOrder::UndoImpl ship is not about to colonize
  planet`, `IssueFleetTransferOrder : passed ship that is already in the target fleet`). No tracebacks, no crash.
- `ai-logs/AI_2.log`, `AI_3.log`: no real errors; 264 warnings in AI_3 (stock AI). They explain the passive opponents
  ("SP_SLY wouldn't survive" for every candidate planet).

Other files: `status.json`, `game.json`, `server.out` (2 launches with full command line), autosaves (turn 25 and
49-53, as documented) are present and correct. `fo-game logs r2c` omits `status.json`, `server.out`, `game.json` and
the autosave folder, and lists `orders.jsonl` / `messages.jsonl` before they exist (they are created at the first
finished turn / first message).

Not logged at all: exit codes, JSON payloads, the state of `hold` / `mute` / notes per turn (only reconstructible by
replaying `commands.jsonl`), and any statement of intent by the agent.

---

## 6. Missing information / actions for an AI player

1. **An effective-orders view.** After several orders for one object the player cannot see which one counts
   (H1, M1). At least mark superseded orders and refuse a second colonize / invade for the same ship.
2. **Destroyed objects** should say so (H3), and the turn status should list ships lost since last turn by name.
3. **True weapon strength** of designs before building them, and for `production options` (M2).
4. **Combat estimate.** Threat hints give "monster 30 dmg"; there is no "your fleet vs that fleet" estimate. I lost a
   Lancer to learn that 2 ships with 108 dmg/bout beat a 204 HP monster dealing 54-60 per shot.
5. **Research ETA** that follows the projected RP (section 3, item 1).
6. **History before take-over:** `fo events` has nothing for turns 1-29 although the autopilot lost 3 ships there;
   the agent starts without knowing why systems are marked dangerous.
7. **Bombard:** `fo undo` and LOGS.md name bombard orders, but `fo help` has no bombard command.
8. **Design management:** no delete / rename / obsolete; test designs (`Empty`, `Gap`, `Lancer2`) stay in every
   listing for the rest of the game.
9. **Why is a planet not connected?** `fo empire` lists the system as supplied while the planet shows "Not Connected
   to Empire Capital"; no command explains supply connection.
10. **Annexation outlook:** the refusal explains cost and the missing condition well, but there is no way to see
    how the cost will develop (it rose from 176.8 to 254.7 IP while I saved for it).
11. **A scrap / queue-edit confirmation event** on the following turn.
12. **A way to record intent with the orders** (e.g. a per-turn comment that lands in `orders.jsonl` and the replay);
    `fo notes` is not carried into the replay.
13. **Opponent visibility:** with fog of war and passive opponents `fo empires` was the only source and its numbers
    lag one turn without saying so.

---

## 7. Every `fo` command

| command | result | note |
|---|---|---|
| `help` | problem | `help design-create` example is invalid (M8); `fleets --stale`, `research done` undocumented |
| `guide` | problem | minor contradictions with behaviour (default stance, bout count, "ERROR = nothing issued") |
| `status` | problem | 5x duplicate ACCEPTED line; event text changes with later orders; `--json` partial; counts REMOVED items |
| `wait` | ok | returns status at once when the turn is open |
| `end-turn` | ok | `--no-wait`, `--brief`, extra-argument guard all work; ~0.3 s per turn |
| `orders` | problem | not the effective state after undo (H1); identical texts; 127 "clear research queue" lines; refused order listed |
| `undo` | problem | misleading refusals, clobbers current order, id reuse, wrong cost text (M1) |
| `events` | problem | nothing before turn 30; `--turn 99` exit 0; no event for scrap |
| `combats` | problem | `--json` participants unlabeled, negative HP |
| `combat` | problem | bout count differs from `--full` log and from replay; no `--json` data |
| `mute` | ok | expiry correct; no `--json` data |
| `empire` | problem | `--json` only resources; supply list vs "not connected" unexplained |
| `empires` | problem | statistics lag a turn; `--json` leaks unseen capitals |
| `stats` | problem | histories start at different turns; no `--json` data for a single stat |
| `galaxy` | ok | unrounded coordinates in `--json` only |
| `system` | ok | extra arguments ignored |
| `path` | ok | ETA and fuel correct in every case checked |
| `research` | problem | ETA ignores RP decline; prerequisite appended at end (M6); option mix accepted; exit 2 vs 1 |
| `tech` | ok | |
| `production` | problem | REMOVED items editable, index shift (M5); misleading index error |
| `build` | ok | good refusal texts; odd "did you mean" |
| `build-ship` | ok | duplicate "(follow-up order)" entries in `orders` |
| `building-type` | problem | advertises non-existent `--raw` (M8); no `--json` data |
| `fleets` | ok | `--stale` undocumented; contradictory filters accepted |
| `fleet` | problem | destroyed fleet shown as existing (H3); header vs row after scrap |
| `ship` | problem | destroyed ship shown alive with full HP (H3) |
| `move` | problem | partial execution with ERROR (H2); immobile fleet accepted, "ETA None turns" (M9) |
| `hold` | ok | `--off` without fleet lists; double release not noticed |
| `stance` | ok | |
| `colonize` | problem | second / third order for the same ship accepted (H1) |
| `invade` | problem | repeated orders accumulate, per-ship orders share one text (H1) |
| `scrap` | problem | duplicates accepted, capital building without warning, no follow-up event |
| `split` | problem | splitting the only ship destroys the fleet, loses its order and name silently |
| `merge` | ok | |
| `designs` | problem | attack understated until a ship exists (M2) |
| `design` | ok | design vs built-ship numbers differ slightly |
| `hulls` | ok | no `--json` data |
| `parts` | problem | "on your ships now" empty for detector; no `--json` data |
| `design-create` | problem | understated damage text; designs cannot be removed |
| `planets` | ok | `--owner 99` gives 0 rows without error |
| `planet` | problem | lists removed queue items unmarked; meters jump with pending orders |
| `targets` | problem | recommends non-existent BLD_COL_OURBOOLS (M3) |
| `annex` | ok (refusal only) | clear explanation; success path not testable |
| `focus` | ok | previews correct |
| `policies` | problem | "blocked" without naming the blocking policy; no `--json` data |
| `policy` | ok | no `--json` data |
| `adopt` | problem | refused order stays in list and is sent to the server (M9); forecasts correct |
| `de-adopt` | ok | |
| `diplomacy` | problem | stale status in-turn, missing traces, unvalidated `end-alliance` (M4) |
| `chat` | ok | chat to self accepted |
| `species` | ok | no `--json` data |
| `pedia` | ok | no `--json` data |
| `rules` | ok | extra arguments ignored; no `--json` data |
| `rename` | ok | misleading message for unchanged name |
| `notes` | problem | `--json` ignored; odd bounds message; not carried into replay |
| `py` | ok | errors and tracebacks of user code reported cleanly; exit 2 on missing code |
| (exit code 3 path) | not tested | see top of report |
