# Replay format

Every game directory `games/<name>/` contains a `replay/` folder that the **server** fills while the game runs.
It records the true state of the whole galaxy (no fog of war), independent of what any player could see.

## Raw files (written by the server)

| file | written | content |
|---|---|---|
| `replay/static.json` | every turn (overwritten) | galaxy layout that never changes |
| `replay/turn_NNNN.json` | when turn NNNN is ready for the players (also at game start and after loading a save) | state of all empires, planets, fleets and fields at the start of turn NNNN |
| `replay/combats_NNNN.json` | while turn NNNN is processed, only if there was a combat | every combat resolved between turn NNNN and NNNN+1 |

`static.json`
```
{ "width": 495.9,
  "setup": {"seed": "...", "size": 30, "shape": "disc", "max_ai_aggression": "typical"},
  "systems": [ {"id": 96, "name": "Volantis", "x": 370.3, "y": 103.2, "star": "yellow", "lanes": [188, 124]} ] }
```

`turn_NNNN.json`
```
{ "turn": 12,
  "empires": [ { "id": 1, "name": "Hegemony", "player": "AI_1", "colour": [r,g,b,a], "capital": 100,
                 "eliminated": false, "won": false,
                 "pp": 18.1, "rp": 7.1, "ip": 5.9, "ip_stockpile": 44.7,      // per-turn output and influence stockpile
                 "policies": ["PLC_PROPAGANDA"], "techs": 14, "tech_list": ["GRO_PLANET_ECOL", ...],
                 "supply": [96, 188],                                          // systems in this empire's supply range
                 "research_queue": ["PRO_ROBOTIC_PROD", ...],                  // first 8 entries
                 "production_queue": ["Scout", ...],
                 "research_detail": [ {"tech": "GRO_GENETIC_ENG", "rp": 3.0, "turns_left": 3, "progress": 0.222} ],   // whole queue
                 "production_detail": [ {"name": "Outpost Ship", "kind": "BT_SHIP", "design": 32, "location": 220,
                                         "pp": 14.29, "progress": 0.379, "turns_left": 4, "quantity": 1, "batch": 1,
                                         "paused": false} ],                   // progress = fraction of the current unit; batch = built in parallel
                 "diplomacy": {"2": "war", "3": "peace"} } ],                  // status towards every other empire: war / peace / allied
  "planets": [ { "id": 100, "name": "Volantis I", "system": 96, "type": "inferno", "size": "large",
                 "owner": 1, "species": "SP_ABADDONI",                         // owner -1 = unowned; species "" = no population
                 // only for owned or populated planets:
                 "pop": 22.7, "industry": 17.8, "research": 7.1, "influence": 7.0, "happiness": 25.5,
                 "defense": 30, "shield": 8, "troops": 13.2, "supply": 1, "focus": "FOCUS_INDUSTRY",
                 "target_pop": 24, "target_industry": 19, "target_research": 7.1, "target_influence": 7.0,
                 "target_happiness": 26, "max_defense": 30, "max_shield": 8, "max_troops": 15,   // where the meters are heading
                 "buildings": ["BLD_SHIPYARD_BASE", ...],
                 "specials": ["GG_OUTPOST_SPECIAL", ...] } ],                  // any planet; omitted when empty
  "fleets":  [ { "id": 312, "name": "Scout Fleet", "owner": 1, "x": 443.7, "y": 405.4,
                 "system": 116,                                                // -1 while travelling between systems
                 "dest": -1, "next": -1,                                       // final destination / next system on the way (-1 = none)
                 "stance": "aggressive", "speed": 75.0, "monster": false,      // stance: passive / defensive / obstructive / aggressive
                 "ships": [ {"id": 316, "name": "Winter", "design": "SD_SCOUT", "hp": 40, "max_hp": 40,
                             "attack": 0, "fighter_attack": 0, "shield": 0,     // see below
                             "armed": false, "troops": 0, "colony": false, "fuel": 8.0,
                             "species": "SP_ABADDONI"} ] } ],
  "fields":  [ { "id": 416, "type": "FLD_NEBULA_1", "name": "Nebula",          // Void Rift, Nebula, Ion Storm, Molecular Cloud...
                 "x": 250.3, "y": 326.4,                                       // centre
                 "radius": 24.2,                                               // the field's size meter
                 "effect_radius": 21.7,                                        // it acts on everything within this distance of the centre
                 "speed": 0.0,                                                 // how far the field itself drifts per turn
                 "system": 108,                                                // system it sits in, -1 = deep space
                 "age": 60,                                                    // turns since it appeared (made with the galaxy: the turn number)
                 "effect": "Cloud of hydrogen gas ... Ship Speed is reduced by 20, Detection Range is reduced by 20, Stealth is increased by 20." } ] }
```
`fields` is written by servers started after fields were added to the replay; older snapshots have no such key
(readers must treat a missing key as "not recorded", not as "no fields"). `effect` is the game's own description of
the field type with the numbers filled in. `effect_radius` is `radius` x 0.9 (x 1.0 for `FLD_SUBSPACE_RIFT`), the
factor used by the game's field scripts; a fleet inside it on turn N has the field's effect in its values of turn N
(e.g. `speed` 55 instead of 75 inside a Nebula).

`combats_NNNN.json` (a list)
```
[ { "turn": 8, "system": 175, "system_name": "Acamar", "bouts": 4, "bouts_with_fire": 2,     // bouts run by the engine / bouts in which a shot was fired
    "empires": [3, 4],                                                                           // -1 = monsters / natives
    "damage": [ {"from": 3, "to": 4, "damage": 48} ],                                           // total damage empire -> empire
    "fighters_launched": {"3": 6},
    "objects": [ {"id": 485, "kind": "ship", "name": "Asterope", "owner": 3, "design": "SD_MARK_1",
                  "hp_after": 128, "max_hp": 128, "damage_dealt": 48, "damage_taken": 0,
                  "shots": 4, "hits_taken": 0, "destroyed": false} ] } ]
```
For planets `hp_after`/`max_hp` are the defence meter. Planets that took no part are omitted. `damage_dealt` /
`damage_taken` are the raw damage of the shots (the killing shot may exceed the HP that was left); `hp_after` is
never negative.
**Which meter value is in the snapshot.** The engine keeps two numbers per meter: the value left by the previous
turn ("initial") and a projection with the coming turn's growth already applied ("current"). The snapshot always
holds the one the engine really uses while it processes turn NNNN, which is also what the players' clients show:
- "stock" meters that combat, invasion and movement use up - ship `hp` (structure), `fuel` and `shield`, planet
  `defense`, `shield`, `troops` - are the *initial* values: repair, regeneration, refuelling and troop growth happen
  only after the fights of the turn. (The server throws its projection of these away before it processes the turn.
  Snapshots written by a server that was started before this was fixed show them one growth step too high - e.g.
  shield 8 for a besieged planet whose real shield was 0; such snapshots can be recognised by the missing `fields`
  key.)
- everything else (`pop`, `industry`, `research`, `influence`, `happiness`, `supply`, all `target_*` / `max_*`, fleet
  `speed`, ship `attack`) is the *current* value: the empires' PP / RP / IP of the turn are computed from them.
The agent's own snapshots (`players/<player>/turns/turn_NNNN.json`) follow the same rule, so the two agree for
everything the agent can see.
A ship's `attack` is its real damage per combat bout: every direct weapon's damage (with the owner's researched
refinements and the crew's skill) times its shots; `fighter_attack` is what its fighters add per bout once all are
launched; `shield` is subtracted from every shot that hits it.

## Tools: `bin/fo-replay`

```
fo-replay html    [--game NAME] [--out FILE]   self-contained HTML viewer -> games/<name>/replay.html
fo-replay summary [--game NAME] [--from T] [--to T] [--every N] [--all]
fo-replay turn N  [--game NAME]                true state of turn N as text tables (empires, planets, fleets, fields)
fo-replay bundle  [--game NAME] [--out FILE]   everything merged into one JSON -> games/<name>/replay.json
```

- **HTML viewer**: one file, no network needed, opens in any modern browser. Map with pan/zoom, turn slider and
  playback (Space, arrow keys), supply ranges, fleets, combat markers, fields (dashed translucent circle = the area
  in which the field acts; hover for its effect and the fleets inside); tabs with the empire table, charts over time
  (PP, RP, planets, population, techs, ships, attack, HP, influence), diplomatic relations and the full research /
  production queues of every empire, events of the turn plus the key events of the whole game (click to jump), the
  agent's commands/orders/sitreps for the turn (commands as typed and in order; refused ones are marked `REFUSED`
  with the reason, repeated ones that changed nothing `nothing changed`; answers of other empires stand under the
  diplomacy command they answer; automatic actions of the interface are listed separately; a banner shows turns on
  which the agent's client crashed or the game process was restarted), and details of a clicked system. In a window
  narrower than 900 px the map is placed above the panel and the page scrolls as a whole.
- **summary**: a text timeline for reading by a human or an AI: empire table every N turns and one line per notable
  event (combat, ships lost, colonisation, capture, elimination) and `!!` for a restart of the game process. `--all`
  adds techs, policies, ships built, buildings, fields that appeared / vanished, diplomatic status changes and, per
  agent, in the order it happened:
  - `>` every order command exactly as typed - one line per time it was typed, also when it was typed twice; the
    outcome follows in brackets: `[REFUSED: reason]`, `[PARTLY REFUSED: reason | still issued: ...]`,
    `[nothing changed]` (accepted, but e.g. already ordered), `[LOST: ...]` (typed before a restart of the same turn);
  - `<` under a diplomacy command: what the other empire answered (its chat lines, its diplomatic message, the new
    diplomatic status), i.e. the outcome of a proposal; `< player received:` for messages that answer no command;
  - `#` its notes and standing decisions (`fo notes add`, `hold`, `mute` incl. `mute --clear`, `explore`, `chat`);
  - `?` other commands that failed;
  - `~` automatic actions of the agent's interface that nobody typed (auto-explore, the next leg of a multi-leg route, settling on arrival after `fo colonize` from another system), with the order they produced;
  - `!!` the game process was restarted (resumed from autosave) / the agent's client crashed.
  Command lines are shell-quoted, i.e. shown as they were typed. `--from` / `--to` outside the recorded turns are
  refused with a message that names the recorded range.
- **turn N**: the true state of that turn as tables (planets, fleets with speed and the field they are in, fields
  with radius, systems and fleets inside and their effect), the events, and for each agent: restarts, automatic
  actions, order commands as typed (with answers of other empires), other messages received, the final orders with
  their ids, notes, and the complete list of everything it ran that turn in order.
- **bundle** (`format: "foai-replay-1"`): `game` (name of the game folder), `meta` (the content of `game.json`:
  settings the game was created with), `static` (systems; planets with `id, name, system, type, size` and
  `specials` (always a list) - `name` is the planet's latest name; `field_types` = `{type: {name, effect}}` for every
  field type seen in the game), `empires` (`id, name, player`, `colour` = the colour the viewer and its charts use
  for the empire, `game_colour` = the empire's colour inside the game `[r,g,b,a]`), `turns[]` (per turn: `empires`
  rows with derived totals `planets, pop, ships, armed, hp, attack, troops` - the raw `tech_list` is left out, use
  the `tech` events or the raw files; `planets` (dynamic part only, owned or populated planets); `fleets` (with
  `next`, `stance`, `speed`; ships as arrays
  `[id, name, design, hp, max_hp, attack, armed, troops, colony, fuel, fighter_attack, shield]`);
  `fields` (always a list; `id, type, name, x, y, radius, effect_radius, speed, system, age` as in the raw file plus
  `systems` / `fleets` = ids of the systems / fleets inside the effect radius; the effect text is in
  `static.field_types`);
  `events[]` = `{kind, empires, system, text}` derived by comparing consecutive turns; `combats[]` - `text` names
  every empire the engine put into the combat, also one without an object in the record), and
  `agents{player: {empire_id, commands_total, restarts, turns{N: {...}}}}` taken from the player logs (see LOGS.md;
  `commands_total` = lines of `commands.jsonl` that are commands, `restarts` = how often the game process was
  restarted). Per turn:
  - `commands` = every command that tried to change something, as typed and in order
    `[{cmd, desc, ok, i, error?, noop?, partial?, lost?, replies?}]` - orders, queue edits, diplomacy, designs; one
    entry per time the command was typed (never merged); `i` = its position in `trace`; a refused one has
    `ok: false` and `error` = the message the agent got (long messages are shortened at a word boundary and end with
    `...[cut, full text in commands.jsonl]`); `noop: true` = accepted but nothing changed (`desc` is the answer the
    agent got); `partial: true` = some of its orders were issued (`desc`), the rest refused (`error`); `lost: true` =
    typed before a restart of the game on the same turn, so it never reached the server; `replies` = what the other
    empire answered to a diplomacy command (text lines). An entry of `orders.jsonl` that matches no typed command
    (should not happen) is appended without `i`. The opposite orders that `fo undo` issues are not listed as
    commands of their own (the `undo` entry describes them);
  - `auto` = actions of the agent's interface that nobody typed `[{text, ok, order?, error?}]` - today the orders of
    auto-explore, a multi-leg route or settle-on-arrival, issued at the start of the turn (`order` = id of the engine order it produced, see `orders`);
  - `orders` = the engine orders finally sent to the server: `[{id, text, ids?, cancelled_by?, superseded_by?}]`
    (`ids` when one command produced several identical orders; `cancelled_by` = id of the counter-order issued by
    `fo undo`; `superseded_by` = id of a later order for the same fleet / planet / ship that replaced this one - only
    that later order counts; `auto: true` = issued by the interface itself, not typed). Diplomatic messages and chat are sent
    immediately and are therefore never in `orders`;
  - `failed` = other commands (queries, typos) that returned an error `[{cmd, error, i}]`;
  - `remarks` = the agent's own words and standing decisions `[{cmd, result, i}]`: `fo notes add ...`, `hold`, `mute`
    (also `mute --clear`), `explore`, `chat`. Together with `trace` this is what the replay knows about *why* the
    agent acted;
  - `restarts` = `[{after, ts}]`: the game process was restarted (resumed from autosave) on this turn after `after`
    commands of `trace` (0 = before the first). Known from the marker lines
    `{"event": "bridge_start", "turn", "ts"}` in `commands.jsonl` (the first marker of a game is the initial start,
    not a restart; marker lines are not commands) and, in logs written before the markers existed, from `seq`
    starting again at 1. Everything ordered on that turn before the restart is lost: the game continues from the
    autosave made at the start of the turn;
  - `trace` = everything the agent ran that turn, in order: `[[command line, exit code], ...]` (outputs are in
    `players/<player>/commands.jsonl`);
  - `seconds` = time the agent spent on the turn, `n_commands` = number of all `fo` calls (queries included),
    `crash` = the agent's client died during this turn (key present only then), `events` = sitreps the agent saw,
    `combats`, `messages` (received and sent; the records of `messages.jsonl` without `ts`, plus `after` = number of
    commands of `trace` typed before the message arrived and, for an answer, `reply_to` = `i` of the command it
    answers).
  `events, combats, messages, trace, remarks, failed, auto, restarts` (lists, `[]` when empty) and `n_commands` are
  present for every turn the agent has a log of. The turn that is still open has no `commands` / `orders` /
  `seconds` yet (those are written when the turn is ended).

Derived event kinds: `combat, ships_lost, ships_removed, ships_built, invasion, colonised, outpost, planet_captured,
planet_taken, planet_lost, depopulated, building, building_lost, tech, policy, diplomacy, capital, eliminated, won,
field` (`field` = a field appeared or is gone; only between two snapshots that both record fields).

Notes
- The snapshot of turn N is the state the players see at the start of turn N (after growth, production and combat of
  the previous turn). Combats in `combats_NNNN.json` happened between turn NNNN and NNNN+1 and are shown in the
  viewer on turn NNNN+1.
- A game resumed from an autosave continues to write into the same folder; the resumed turn's snapshot is rewritten.
  `summary`, `turn N`, the bundle (`restarts`) and the viewer's Agent tab show "game process restarted (resumed from
  autosave)" on that turn.
- Changes to the server-side snapshot script (`default/python/turn_events/foai_replay.py`) take effect when a game is
  started or resumed, not in a running server.
- With `fo-game new --autopilot T` the first T turns are played by the stock AI in every seat; they are in the replay
  too, but there are no agent logs for them.
