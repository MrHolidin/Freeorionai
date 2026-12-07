# Logs

Everything about a game lives in `games/<name>/`. `fo-game logs [NAME]` prints these paths.

## What the agent did and saw: `players/<player>/` (one folder per agent-controlled player, e.g. `AI_1`)

| file | format | content |
|---|---|---|
| `commands.jsonl` | one JSON object per line | **every** `fo` command the agent ran, in order: `{"seq", "ts", "turn", "argv": [...], "ok": true/false, "exit": the exit status fo returned (0/1/2), "ms": duration, "json": was --json used, "out": "<the full text the agent received>", "data": <the data part of the JSON answer, only for --json calls>}`. A `--json` caller received `{"ok", "data", "text"}` with `text` = `out` and `data` = `data`. This is the complete transcript of the agent's interaction with the game. `seq` counts the commands of the whole game and goes on after a stop/resume. `end-turn` (and `wait`) appears twice: when it was issued (`"held": true`, `out` is a placeholder) and (as `[..., "->", "status"]`) with the status text of the next turn it returned. Every start of the game process writes one marker line `{"event": "bridge_start", "turn", "ts", "resumed": true/false, "pid"}` - it has no `argv` and is not a command; order commands logged before such a marker on the same turn were lost with the restart unless the turn had been ended (`fo-replay` flags them LOST). For a command that changes something without `data` of its own, `data` is `{"changed", "orders": [{"id", "desc"}], "done", "refused", "warnings"}`. Entries the agent did not type: `["_reload"]` (maintenance: bridge code reloaded), and orders the interface gives on the agent's behalf appear only in `orders.jsonl` with `command` = `["explore", "(auto)"]` (auto-explore), `["move", "(route)"]` (next leg of a multi-leg route) or `["colonize", "(auto)"]` (settle on arrival). If the game process dies while a command is running, `fo` itself appends `{"argv", "ok": false, "crash": true, "out": reason}`. |
| `orders.jsonl` | one object per finished turn | `{"turn", "commands": [{"argv", "desc", "ok", "error"?}], "final_orders": [{"id", "desc", "engine_desc", "command", "cancelled_by"?}], "turn_seconds"}`. `commands`: one entry per order the turn's commands tried to issue, with a plain description; every command that tried to change something (orders, research / production queue edits, diplomacy, chat, also with a wrong option) is kept when refused, with `ok: false` and the `error` text. Each line also has `ts` (when the turn was ended). `final_orders`: the orders actually sent to the server at end of turn; `desc` is the bridge's description, `engine_desc` the engine's own dump of the order, `command` the `fo` command that created it, `cancelled_by` the id of a later counter-order issued by `fo undo` (the engine can delete only colonise / invade / annex / scrap orders; everything else is undone by an opposite order and both stay in the list), `superseded_by` the id of a later order for the same fleet / planet / ship that replaced this one. Orders the engine deleted are not in `final_orders` and the engine reuses their ids, so match `commands` to `final_orders` through `command`, not through ids quoted in descriptions. Diplomatic messages and chat take effect immediately; they appear in `commands` only. |
| `turns/turn_NNNN.json` | JSON | the agent's **view** at the start of turn NNNN (fog of war applies): resources, research and production queues, policies, researched techs, known empires and statistics, supplied systems, sitrep events, combats seen, the known fields (`fields`: ion storms, nebulae... with position, radius and effect), and every known system, planet and fleet (with ships) including visibility and last-seen turn. Foreign fleets that are not visible on that turn are included with `"stale": true` at the position and strength they had on `last_seen` (dropped after 30 turns). The capital of another empire is `-1` until the agent has scanned that planet. |
| `messages.jsonl` | one object per line | chat messages and diplomatic messages / status changes received (`kind`: `chat`, `diplomatic_message`, `diplomatic_status`) and sent by the agent (`chat_sent`, `diplomatic_message_sent`), each with `turn` and `ts`. The server echoes the agent's own lines back; such echoes carry `"own": true` and are not shown to the agent as received. |
| `bridge.log` | text | bridge life cycle: turn start/ready/end timing, combat-log fetching, internal errors with Python tracebacks. Lines before the first turn of a run say "turn -1". |
| `status.json` | JSON | current state for tooling: `player`, `turn`, `turn_ready` (queries allowed), `turn_open` (orders allowed), `ts` (last update), `pid`, `running` (false with `exited: true` after the client process ended). |

To see why an order failed: find the command in `commands.jsonl` (`"ok": false`, `out` holds the explanation the
agent saw) or the `error` field in `orders.jsonl`. `fo-replay summary --all` and the viewer's Agent tab show the same
per turn. To see what the agent knew when deciding: `turns/turn_NNNN.json` plus the `out` of its query commands.

Exit codes of `fo` (also useful when reading an agent's shell transcript): `0` success, `1` the game refused the
command (explanation on stdout), `2` usage error (unknown command / option / subcommand, wrong kind of argument; the same value is in `exit` of `commands.jsonl`), `3` the game cannot be
reached (not started, stopped, still starting, crashed, timeout) - the message says which and how to recover.
With `--json` the output is always one object: `{"ok": true, "data": ..., "text": "..."}` or
`{"ok": false, "error": "..."}` (the exit code tells the kind of failure).

## What really happened: `replay/`

Omniscient per-turn snapshots and combat records written by the server. See REPLAY.md and `fo-replay`.

## Game engine logs

| file | content |
|---|---|
| `freeoriond.log` | server log (turn processing, errors of the game rules scripts) of the current run |
| `ai-logs/AI_<n>.log` | log of each AI client process of the current run: stock AI decisions for opponents; for agent players the engine-side messages of the bridge |
| `engine-logs/run_NN/` | the two items above for every earlier run of the same game: the engine starts new log files at every start, so `fo-game` moves the old ones here before each launch (autopilot phase = `run_01`, then one folder per stop/resume) |
| `server.out` | stdout/stderr of the server and the exact command line of every launch/resume |
| `game.json` | game setup (seed, sizes, opponents, ports, which players are agents) |
| `xdg/data/freeorion/save/<name>/*.mps` | autosaves (the newest 5 and one every 25 turns are kept); `fo-game resume` uses the newest |

## JSON data added in the species-test round

- `fo species <SP>`: `trait_effects` (list of `{trait, effect, pedia}`: the concrete effect of each gameplay trait
  and the stringtable key that describes it) and the full `description`.
- `fo targets`: per candidate `pending` (own ships already ordered or flying there to settle/invade) and
  `special_opinions` (specials on the planet that one of your species likes or dislikes). The text output adds a
  table of enemy colonies (empires at war) within the jump range.
- `fo score`: list of `{empire, name, me, score}`; score = 10 x populated planets + 3 x outposts + 2 x PP + 1 x RP
  from the public statistics (one turn behind).
