# FreeOrion for agents: how to play through `fo`

FreeOrion is a turn-based 4X space strategy game (explore, expand, exploit, exterminate). You run one empire.
All players give orders for a turn, then the server resolves movement, combat, production and growth simultaneously.
There is no graphics here: everything is text. `fo help` lists all commands, `fo help <command>` explains one,
`fo guide <topic>` prints one section of this guide (topics = the `##` headings below, e.g. `fo guide combat`).

## Interface basics

- Every command is a separate shell call: `fo status`, `fo planets`, `fo move 312 188`. Output is plain text.
  `--json` (before the command or as the last argument) wraps the answer in JSON: `{"ok": true, "data": {...}, "text": "..."}`
  (`data` is present for the listing commands and for every command that changes something; errors are
  `{"ok": false, "error": "..."}`). `status` carries the queues, fleets under way, events, attention lines and other
  empires; `system` and `planet` carry all the numbers of the text (`planet` also the remaining lines as
  `text_lines`); an order answers with `{"changed", "orders": [{id, desc}], "done", "refused", "warnings"}`.
  Unknown options are rejected.
- Objects (systems, planets, fleets, ships, buildings) are shown as `Name [id]`. Refer to them by the number, or by
  exact name. Game content (techs, buildings, ship parts, hulls, policies, species, foci) is referred to by KEY, shown
  in brackets too: `Robotic Hull [SH_ROBOTIC]`, `GRO_PLANET_ECOL`, `PLC_PROPAGANDA`, `FOCUS_INDUSTRY`.
- A turn: `fo status` (what happened, what needs attention) -> look around -> give orders -> `fo end-turn`.
  `fo end-turn` sends your orders, waits for the other empires and the server, then prints the next turn's status.
- Orders can be changed until you end the turn: `fo orders` lists them, `fo undo <order id>` takes one back
  (colonise/invade/annex/scrap orders are deleted; policy, focus, move and stance orders are cancelled by issuing the
  opposite order; queue edits must be reversed by hand, e.g. `fo production remove <index>`).
  You do not need to undo before changing your mind: a second `fo move` / `fo stance` / `fo focus` / `fo invade` /
  `fo colonize` for the same fleet, planet or ship simply replaces the first (`fo orders` marks the earlier one
  "replaced by the later order N").
  Queue edits (research/production) apply immediately and stay in force over the following turns.
- **Try before you commit**: every number you see (`fo status`, `fo planet`, `fo production`, `fo policies`) already
  includes the orders given this turn. So you can `fo adopt X`, look at the effect, and `fo undo` it. For planet foci
  `fo focus <planet>` prints a what-if table without changing anything, including the transition cost of a switch.
- **Which number is "now"?** A turn is processed in this order: your orders -> invasions and colonisation ->
  movement -> combat -> growth, repair and regeneration -> production and research. So output meters (industry,
  research, influence, population, stability) are shown as they will count for this turn's production, while the
  stocks that movement and fights use (ship HP, fuel, planet defence / shield / troops) are shown as they are right
  now, before this turn's repair or regeneration. Where a repair or regeneration is pending, `fo fleet` and
  `fo planet` say so. "target"/"max" is where a meter is heading (most meters move about 1 per turn).
- Nothing happens automatically on your side. An empty research or production queue wastes the points. A fleet
  without orders stays where it is. `fo status` lists such things under "Needs attention".
- Information is limited to what your empire has detected ("fog of war"). Values for objects you cannot currently see
  are the last known ones and are marked ("last seen turn N", "LAST SEEN", "seen tN"): a remembered fleet may have
  moved or died, a remembered planet may have many more troops by now. `fo fleets --stale` lists remembered fleets.
- `fo notes add <text>` keeps a notebook that survives across turns; use it for plans. `fo pedia <word>` searches
  the in-game encyclopedia; `fo tech`, `fo policy`, `fo building-type`, `fo species`, `fo design` describe content.
- Reminders you do not need: `fo hold <fleet>` marks a fleet as parked on purpose, `fo mute <KIND>` silences one kind
  of "Needs attention" line for 10 turns. `fo end-turn --brief` / `fo status --brief` print a short status.
- Exit status: 0 = ok, 1 = the command was refused (the message says why), 2 = usage error (unknown command or
  option), 3 = cannot reach the game (not running, crashed, or timeout).

## Winning and losing

There are no victory points. You win by being the last empire standing (eliminating all others, i.e. taking or
destroying all their planets and ships), or by peace/alliance with the remaining ones. You are eliminated when you
have no planets and no ships. In practice: grow economy and territory, out-research and out-build the others, then
capture their planets with troops. `fo empires` and `fo stats` show how you compare; `fo score` ranks all empires by
a simple score from the public statistics (10 per populated planet, 3 per outpost, 2 per PP, 1 per RP).

Your species matters a lot: `fo species <SPECIES>` lists every trait with its concrete effect in numbers (e.g. GREAT
industry multiplies only the basic focus output, not the tech bonuses; GREAT weapons add damage per shot at each
weapon upgrade), the environments it can live in, its likes and dislikes, and the opinion it has of you.

## Resources

- **Industry (PP, production points)**: produced each turn by populated planets with industry focus. Spent on the
  production queue (ships, buildings). PP cannot be saved up normally: unspent PP are lost, except for a small
  amount that goes into the imperial stockpile (`fo empire`).
- **Research (RP)**: produced by planets with research focus. Spent on the research queue. Unspent RP are lost.
- **Influence (IP)**: the only resource with a real stockpile. Income per turn = sum of your planets' influence
  (the capital and influence-focus planets produce it, every colony costs some as upkeep, so income drops as you
  expand). Spent on adopting policies (one-time cost each) and annexing natives. A negative stockpile makes planets
  unstable - never let it go below 0. If income is negative, switch a planet to `FOCUS_INFLUENCE` or adopt
  `PLC_PROPAGANDA`.
- Each populated planet has one **focus** (`fo focus <planet> FOCUS_INDUSTRY|FOCUS_RESEARCH|FOCUS_INFLUENCE|...`)
  deciding what it produces. Changing focus has a temporary penalty, so do not flip it back and forth.
- Planet numbers move slowly towards a *target* each turn (+1 per turn typically). `fo planet <id>` shows current and
  target values and exactly which effects produce them.

## Research

- `fo research` shows the queue (first 20 rows, `--all` for everything); `fo research available [CATEGORY]` lists
  techs you can start, with cost and what they unlock; `fo tech <KEY>` gives details; `fo research add <TECH> [...]`
  enqueues (missing prerequisites are added automatically, in order); `--front` puts it first;
  `fo research move <TECH> <position>` reorders; `fo research remove <TECH>` (warns if queued techs depend on it).
- Each tech has a total cost and a minimum number of turns; at most cost/min-turns RP can be spent on it per turn, so
  keep several techs in the queue to use all RP.
- Categories: GROWTH (population, new species abilities), PRODUCTION (industry, PP), LEARNING (research), 
  CONSTRUCTION (supply range, infrastructure), SHIP_HULLS, SHIP_WEAPONS, SHIP_PARTS (armour, engines, troop pods),
  DEFENSE (planet defence, troops), SPY (detection, stealth). `fo research available SHIP` matches all three ship
  categories. `fo research done` lists what you already know.
- A queued tech showing 0 RP/turn is waiting for a prerequisite (the queue listing says which) or there is no RP left.
  Sometimes a tech arrives for free (from your species, a special on a planet you explored, or an event).
- Good early picks: `GRO_PLANET_ECOL`, `GRO_GENETIC_ENG`, `LRN_ALGO_ELEGANCE`, `GRO_SUBTER_HAB`, `LRN_PHYS_BRAIN`,
  `PRO_ROBOTIC_PROD` (big industry boost), `PRO_FUSION_GEN`, `GRO_SYMBIOTIC_BIO` (bigger population, more
  colonisable planets), `LRN_NASCENT_AI`, `SHP_ZORTRIUM_PLATE` (armour), `SHP_WEAPON_1_2..4` (better mass drivers),
  `SHP_MIL_ROBO_CONT` (robotic hull - the first good warship hull), `CON_ORBITAL_CON` (+1 supply range),
  `PRO_EXOBOTS` (colonise anything with Exobots), `PRO_ORBITAL_GEN` (gas giant generators).

## Production

- `fo production` shows the queue; `fo production options [planet]` lists what can be built and where;
  `fo build-ship <design> <planet> [n]` and `fo build <BUILDING> <planet>` enqueue items;
  `fo production remove|move|quantity|pause|resume` edit the queue.
- `fo build-ship <design> <planet> 3` builds 3 ships one after another (each takes its minimum build time);
  add `--parallel` to build them at the same time (finishes sooner, needs 3x the PP per turn).
  A removed item stays listed as REMOVED (keeping its index) until the turn ends.
- Costs change: policies (e.g. Centralization), the number of ships/colonies you own (fleet and colony upkeep) and
  distance for colony buildings all alter prices from turn to turn.
- Items are funded in queue order. Like techs, an item has a minimum build time, and at most cost/min-turns PP can be
  spent on it per turn - queue several items to use all PP.
- Ships are built at planets with a shipyard (`BLD_SHIPYARD_BASE`; your capital has one; build more on other
  populated planets, they are cheap). Some hulls need extra buildings, e.g. robotic hulls need
  `BLD_SHIPYARD_ORBITAL_DRYDOCK` at the same planet. The drydock also repairs your ships that stop there.
- The production location must be connected by supply to where the PP are produced (see Supply).
- Every ship you own makes new ships 1% more expensive; every planet makes colony ships/outposts 6% more expensive.

## Exploration and the map

- The galaxy is a set of star systems connected by starlanes; fleets move only along starlanes.
  `fo galaxy` lists known systems; `fo system <id>` shows one in detail; `fo path <a> <b>` gives route, distance, ETA.
- Systems you have not visited are "unexplored": you do not know their planets. Send scouts. The easy way is
  **`fo explore <fleet>[,<fleet>...]`**: the fleet then picks the nearest unexplored system by itself every time it
  arrives, avoids known armed hostiles and enemy supply range, and status tells you when it stops or is lost. It
  keeps enough fuel to get back into your supply range and flies home to refuel before going on; with
  `fo explore <fleet> --one-way` it uses all its fuel to get as far as possible and then stays there as a
  watch post. When all targets are taken by other scouts it waits instead of stopping. A fleet that cannot move
  (speed 0) is refused. `fo explore --list` shows the fleets, `fo explore <fleet> --off` stops it. By hand: `fo move <fleet> <system>` (scouts should be
  `fo stance <fleet> passive`); `fo galaxy --unexplored` lists targets. Scouts still die now and then: a warship that
  arrives at the same time, or a guarded system nobody had seen yet. Build a replacement and continue.
- **Fuel**: a fleet spends 1 fuel every time it LEAVES (or passes through) a system outside your supply network;
  leaving a supplied system is free, wherever it goes. With less than 1 fuel a fleet outside supply cannot move.
  Arriving anywhere in your supply network refuels completely; elsewhere a fleet that stands still regains only 0.1
  per turn. `fo move` and `fo path` print the fuel a route needs. Supply ranges change: the count is made when the
  fleet actually leaves each system, so a route along the EDGE of your (or through contested) supply can cost more
  than announced - `fo move` / `fo path` name such systems and give the worst case. Plan routes so that ships are
  not stranded.
- **Fields** (ion storms, nebulae, molecular clouds, void rifts...) drift over the map and change the speed,
  stealth or detection of ships inside them; a Void Rift halves speed, a Nebula takes 20 off. `fo galaxy --fields`
  lists them with position, radius and effect; `fo system`, `fo fleet`, `fo path` and `fo move` say when a system,
  fleet or route is inside one, and ETAs take the slow-down into account.
- **Danger**: `fo galaxy` (fleets column), `fo system` and `fo path` show known armed monsters and enemies; `fo move`
  warns when the destination or a system on the route has them. Unarmed ships that enter a system with an aggressive
  monster, an enemy warship or an enemy planet with defence are usually shot down - passive stance does not save them.
- **Detection / stealth**: you see an object if it is within detection *range* of one of your planets or ships and
  its stealth is not higher than your empire's detection *strength* (raised by `SPY_DETECT_2`, `SPY_DETECT_3`, ...). Some monsters and
  planets are invisible early on.
- **Routes**: `fo move` takes the shortest path. `fo move <fleet> <system> --safe` routes around systems with known
  armed hostiles when a detour exists; `--via A,B` forces waypoints. Such multi-leg routes are continued
  automatically each turn and listed in `fo status` ("Multi-leg routes"); a new `fo move` cancels them.
- Monsters roam or guard systems. `fo fleets --monsters` lists the ones you see with their attack and HP. Guard
  monsters stay in place; do not send unarmed ships through them (passive ships may slip by, but can be shot).

## Colonisation and growth

There are three ways to get planets. `fo targets` rates the candidates near your territory for each species you own.

1. **Outpost ship** (`SD_OUTPOST_SHIP`, design name "Outpost Ship"): claims any planet, including gas giants and
   asteroids and planets hostile to your species. An outpost has no population and no upkeep in influence worth
   mentioning; it extends supply range, gives vision, and claims the planet (and its specials) for later.
2. **Colony ship** (`SD_COLONY_SHIP`): carries your species and founds a populated colony. Only worth it on planets
   whose environment for that species is Good or Adequate (target population must be positive - `fo targets` shows
   the expected maximum population; a red/negative value means the colony would die out). Expensive.
3. **Colony building on an outpost** (no ship needed; often but not always cheaper than a colony ship - the price
   depends on the distance to your nearest planet of that species and grows with your number of colonies, so compare
   in `fo production options <planet>`): once you own an outpost, enqueue
   `fo build <colony building> <outpost planet>`; the building key is the prefix BLD_COL plus the species name, e.g. `BLD_COL_HUMAN`. Requirements: the outpost is supply-connected
   to one of your planets of that species with population >= 3 and stability >= 5, and the environment is not
   uninhabitable for the species. It takes ~5 turns and turns the outpost into a colony of that species.
   `fo production options <planet>` shows which colony buildings are possible there.

Procedure with ships: build the ship, then **`fo colonize <fleet> <planet>` from anywhere**: if the ship is in
another system it flies there (passive) and the colonise order is given by itself on the turn it arrives - status
says so, `fo colonize --list` shows what is pending, any `fo move` of that fleet cancels it. The colony appears the
turn after the order and the ship is consumed. Colonisation fails if armed enemies (including monsters, also ones
you cannot see) are in the system, so clear it first or pick another target.
A planet whose **stealth is above your detection strength** cannot be seen even from its own system, and a planet
you cannot see can be neither settled nor invaded: `fo targets` marks such planets "NOT POSSIBLE NOW" and
`fo colonize` refuses them (typical case: asteroids in volcanic ash, stealth 45 against detection strength 10 at
the start; research `SPY_DETECT_2`).

- New colonies start tiny and grow towards their target population. Bigger population = more output.
  Growth techs (`GRO_SUBTER_HAB`, `GRO_SYMBIOTIC_BIO`, ...) raise the target population of all your planets.
- Planet environment for a species: Good > Adequate > Poor > Hostile > Uninhabitable. Planet size (tiny..huge, gas
  giant) multiplies the population effect, for better or worse.
- Each colony costs influence upkeep and each additional colony raises the cost of the next. Expand, but watch IP.
- **Natives**: unowned planets with a population (`fo planets --natives`). Two ways to get them:
  *invade* with troop ships (`fo invade`; needs more troops than the planet has and its shield at 0 - many natives
  have no shield or defence at all), or *annex* peacefully with `fo annex <planet>` for IP. Annexing requires that you
  currently see the planet and that its system is inside your supply network; the cost grows with its population
  and stability (`fo planet <id>` shows the cost and what is missing, `fo help annex` the exact rules).
  Planets of ANOTHER EMPIRE can be annexed the same way when the conditions hold (their species likes you more than
  its owner, supply-connected to you) - `fo targets` and `fo planet` say when; a few special species can never be
  annexed. `fo status` reminds you ("ANNEX:") when a planet can be annexed right now and you can pay for it.
  Natives often have good specials and high population: valuable early targets. A freshly conquered planet starts
  at stability 0 and needs some turns (and liked policies / protection focus) to settle.

## Supply

- Each of your planets projects **supply range** some jumps along starlanes: tiny +2, small +1, medium 0,
  large -1, huge -2, gas giant -1, plus 1 for each of `CON_ORBITAL_CON` / `CON_CONTGRAV_ARCH`, plus the supply
  skill of the species living there (usually +1; an outpost has none). A new planet starts at 0 and gains 1 per
  turn. `fo targets` shows in column `range+` what a planet would project as your outpost: a medium outpost with
  range 0 covers only its own system and does not connect two supply groups. `fo galaxy` marks systems in your supply.
- Inside your supply network: fleets refuel, PP is shared between planets, and you can build at any connected planet.
  Planets cut off from the capital's network cannot use its PP: your supplied systems can fall into several separate
  **supply groups** (an enemy or monster sits in between, or the ranges do not touch). `fo empire` lists the groups
  with the PP each one has, `fo galaxy` marks such systems `me(isolated)`, `fo production` tags items queued there,
  and status warns "SUPPLY SPLIT". Reconnect with an outpost in between or by clearing the blocker.
- Where several empires compete for the same system, the one with the higher range there gets it. Armed enemy ships
  set to obstructive/aggressive block your supply from spreading into their system.
- To extend your reach (for fuel, annexing, colony buildings) drop outposts in the direction you want to go.

## Stability

Each populated planet has **stability** (shown in `fo planets`; internally the "happiness" meter).
- Below 5: output grows slowly, the planet cannot supply colonists; at 0 or below it can rebel and breaks down.
  Around 10 and above most techs and buildings give their full bonuses; some need 12-16+. Aim for >= 10 everywhere.
- It is driven by: the species' **likes and dislikes** (certain policies, buildings, foci, specials - see
  `fo species <SPECIES>`): each liked thing adopted/present +stability, each disliked one -stability; distance from the
  capital; the capital itself (+); policies such as `PLC_RACIAL_PURITY`, `PLC_CONFORMANCE`; protection focus (x2 troops
  and defence, + stability); a negative influence stockpile (big malus).
- XENOPHOBIC species lose stability for every visible planet of another species within 4 jumps (-2.5 in the same
  system ... -0.5 at 4 jumps) and make nearby planets of other species unhappy; `fo planet <id>` lists the planets
  that count.
- `fo planet <id>` lists every contribution to stability. `fo policies` marks which policies your species like or
  dislike. Prefer liked policies; avoid disliked ones unless the benefit is worth it.

## Policies

- `fo policies` shows slots, adopted policies and what you can adopt; `fo adopt <POLICY>`, `fo de-adopt <POLICY>`.
- Adoption costs IP once (taken from the stockpile at the end of the turn; you must be able to afford everything you
  adopt in the same turn). Slots are limited per category (economic / social / military); more slots come from
  techs and from `PLC_PLANETARY_INFRA` (adopt it early: +2 economic slots; it occupies one itself).
  Adoption prices rise as your empire grows (more planets = higher cost), so the same policy is cheaper early.
  Re-adopting a policy in the same turn you de-adopted it is free and keeps its age.
- Early choices: `PLC_PROPAGANDA` (+influence, almost always first), `PLC_PLANETARY_INFRA` (slots).
  `PLC_CENTRALIZATION` gives more capital output but also +33% colony/outpost pod cost, -1 supply range and extra
  influence upkeep on colonies, and it blocks some later policies: only for a short boost, not while expanding.
  `PLC_ALGORITHMIC_RESEARCH` and `PLC_TECHNOCRACY` help only RESEARCH-focused planets, `PLC_INDUSTRIALISM` industry
  focused ones. Read `fo policy <KEY>` (it shows the real numbers) and check which policies your species like or
  dislike (`fo policies`, column "your species") before spending IP: a liked policy also raises stability.
- Some policies have prerequisites or exclude each other; `fo policy <POLICY>` names them and says whether you can
  adopt it right now and, if not, exactly why (`fo policies` shows the same in its status column). A prerequisite
  policy must have been adopted on an EARLIER turn. Policies become stronger
  the longer they have been adopted, so do not swap them often.

## Ships, fleets and designs

- Ships always belong to a fleet; orders are given to fleets. `fo fleets`, `fo fleet <id>`, `fo ship <id>`.
  `fo merge <fleet>[,<fleet>...] <into>` and `fo split <ship...>` regroup ships that are in the same system;
  `fo merge --all <into>` collects every other stationary fleet of the same role there (new ships always arrive as
  a fleet of their own).
- `fo move <fleet> <system>` sets a destination; the fleet keeps flying over several turns. Speed is that of the
  slowest ship. A new `fo move` replaces the old destination at any time; a fleet that is between two systems
  always completes its current starlane first (it cannot turn around mid-lane). Several fleets: `fo move 12,15 <system>`.
- New ships appear in a new fleet at the planet that built them: armed ships with stance `aggressive`, unarmed
  ships with stance `defensive` (set scouts, colony and troop ships to `passive`). A fleet made with `fo split` keeps the stance of the fleet it came from.
- **Stance** (`fo stance <fleet> ...`): `passive` avoids combat (scouts, colony and troop ships); `defensive` only
  fights when attacked; `obstructive` also blocks enemy movement/supply; `aggressive` attacks everything hostile it
  sees, including planets and monsters. Warships that should attack or siege must be aggressive.
- **Designs**: `fo designs` lists what you can build (premade designs appear as their parts are researched).
  Make better ones with `fo design-create <name> <HULL> <PART>...` after checking `fo hulls` and `fo parts`;
  `fo design-delete <id>` removes one. The numbers in `fo designs` / `fo design` (damage per bout, HP, speed, fuel,
  detection) are what a ship built today really gets - researched refinements included. Attack and troop capacity
  also depend on the SPECIES of the planet that builds the ship (good or bad pilots / troops):
  `fo production options <planet>` and `fo design <id>` show the numbers per building planet.
  A design = hull (structure, speed, fuel, slots) + parts in external/internal slots.
  Rules of thumb: warships = best hull, roughly half weapons and half armour in external slots; a troop ship =
  hull full of `GT_TROOP_POD`; an outpost ship = any hull + `CO_OUTPOST_POD`. Re-design after each new weapon/armour
  tech; old ships are *not* upgraded except weapon damage refinements (`SHP_WEAPON_1_2` etc. upgrade existing guns).
- Damaged ships repair fully at a drydock of yours; a few hulls (robotic, organic lines) and some techs repair slowly anywhere, the rest do not heal in the field.

## Combat

- Combat happens automatically at the start of turn processing in every system where hostile parties meet and at
  least one of them is aggressive (or a planet with defence sees an enemy armed ship). You cannot control it.
- It lasts up to 4 bouts (rule `RULE_NUM_COMBAT_ROUNDS`, see `fo rules`) and stops earlier when nobody is left who
  can shoot. In each bout every weapon fires once at a random valid enemy target. Damage per shot = weapon damage - target's shield value (ships); armour/structure is the HP pool.
  Planets shoot with their defence value and have shields and defence that must be shot down before their
  "construction" takes damage; planets cannot be destroyed, only depleted.
- After combat survivors stay; damage persists until repaired: at a drydock of yours (full repair at the end of the
  turn the ship spends there), slowly by itself for some hulls (robotic) or with repair techs. `fo fleet` shows the
  pending repair. Results: `fo combats` lists this turn's combats, 
  `fo combat <id>` shows participants, damage dealt/taken and losses. `fo status` flags combats and lost ships.
- Estimating a fight: compare (sum of attack x number of bouts) with enemy total HP and vice versa - `fo fleet <id>` shows
  both for your fleets and for visible enemies. Shields matter a lot against many small weapons.
- Before a fight run **`fo simulate <system> [--with <fleet>,...] [--against <foreign fleet>,...] [--no-inbound]`**:
  it plays the battle a few hundred times with the engine's rules (shields reduce every shot, planets shoot with
  their current defence, fighters are launched bout by bout and ignore shields, flak hits only fighters) and prints
  the expected losses of both sides, what is left of each planet's shield/defence, and whether your troops would be
  enough afterwards. Known enemy fleets that arrive this turn are included (`--no-inbound` leaves them out);
  `--against` adds foreign fleets that are somewhere else, e.g. a force heading for your planet. The result is marked
  UNRELIABLE when it rests on old sightings or on a planet that was never scanned - then no win chance is printed.
  A planet seen some turns ago is assumed to have regrown its defence and shield to the remembered maximum. A
  "BLIND SPOT" line means the system is inside a field that hides ships (ion storm, nebula) or out of your detection
  range: enemy ships you cannot see are not counted. Without ships of your own there, it simulates the defence of your
  planets (use `--against` to name the attacker).
- `fo move` warns about known armed hostiles at the destination or on the route, and about visible hostile fleets
  that are flying there ("stopping there" / "passing through"); status lists the same as THREAT lines.
- A combat only starts if somebody there is **armed and aggressive** towards a party it is at war with (monsters and
  native planets count as at war with everybody). So an aggressive warship next to a defended native planet fights
  it EVERY turn (no repair, status reminds you with "STANCE:"); set it to obstructive if that is not intended.
- **Flanking** (policy `PLC_FLANKING`) adds damage only for ships that stand still in a system where you have more
  armed stationary ships than the enemy has ships; a fleet that flies in to attack does not get it on arrival.
  `fo simulate` and `fo fleet` count it only when it applies.
- To **take a planet**: 1) bring armed aggressive ships and keep them there until the planet's shield is 0 (shown by
  `fo planet <id>`; troops land BEFORE the combat of the turn, so the shield must have been shot down on an earlier
  turn); 2) in a turn when the shield is 0, with troop ships in the same system,
  `fo invade <fleet>[,<fleet>...] <planet>`; the TOTAL troops of all ships ordered against the planet that turn must
  exceed the planet's troops (the reply shows the running total and warns if the defender numbers are old - a planet
  you cannot see in detail may have far more troops than remembered). Troop ships are consumed either way. Next
  turn's status says "INVASION SUCCEEDED/FAILED". Warships must already have brought the shield to 0 on an earlier
  turn and stay in the system; troop ships arriving together with the first attack are shot at.
  A captured planet keeps its population and buildings; stability starts low.
- Planet defence and troops grow with DEFENSE techs (`DEF_DEFENSE_NET_1`, `DEF_GARRISON_1`) and protection focus.

## Diplomacy

- Everyone starts at war with everyone. `fo diplomacy` shows the status with each empire and pending proposals;
  `fo diplomacy propose-peace <empire id>` proposes peace, `fo diplomacy accept-peace <empire id>` accepts a
  proposal, `fo diplomacy declare-war <empire id>` declares war (`fo help diplomacy` lists all actions).
  Other empires accept peace only sometimes. Some answer at once, others only while they play their own turn
  (a proposal stays open until the end of the turn), and a new status applies immediately - look at `fo diplomacy`
  right after proposing and again later in the turn. An alliance can only be proposed while at peace.
  `fo empires` also shows how the other empires stand with each other.
- `fo chat <empire id|all> <text>` sends a message; incoming messages show in `fo status`.

## A reasonable opening

1. Turn 1: `fo status`, `fo planet <capital>`, `fo research available`, `fo production options`, `fo policies`,
   `fo galaxy`, `fo targets`.
2. Research queue: 6-8 techs from the list in the Research section (growth + production + learning first).
3. Production: 1-2 scouts, then outpost ships for the best nearby targets, keep the queue non-empty.
4. Policies: `PLC_PROPAGANDA` on turn 1; `PLC_PLANETARY_INFRA` as soon as IP allows; then whatever fits your
   species' likes and your planets' foci (see the Policies section).
5. Put both starting scouts on auto-explore (`fo explore <id>,<id>`), or steer them by hand in different directions (passive). Keep the starting warship at home as defence, or use
   it to check nearby systems for monsters.
6. Every turn: read `fo status`, fix everything under "Needs attention", keep both queues full, colonise whatever
   `fo targets` rates well, keep influence income >= 0.
7. From around turn 30-50: robotic hull warships with the best weapons/armour, defend your systems, then go after
   the weakest neighbour with warships + troop ships.

## Troubleshooting

- "ERROR: ..." means the order was not issued; the text says why. The game state is unchanged.
- What a tech, policy or building really does: `fo tech <KEY>`, `fo policy <KEY>`, `fo building-type <KEY>` print
  the description AND the "exact effects" taken from the game scripts (who is affected, by how much, under which
  condition); `--raw` prints the full script. Descriptions alone are sometimes vague ("boost of 25%").
- An order accepted now can still fail when the turn is processed (e.g. colonising a planet when an armed enemy
  arrived at the same time). Check `fo status`/`fo events` on the next turn.
- If `fo` says it cannot reach the game (exit status 3): `fo-game status <game>` tells whether the game is stopped or
  its client crashed; `fo-game resume <game>` restarts it from the latest autosave in both cases (orders of the
  unfinished turn are lost - re-issue them).
- "OK" answers are verified against the game state after the order. If something still looks wrong, `fo orders`
  shows exactly what will be sent at the end of the turn.
- `fo py '<python>'` runs code inside the game client (`fo` there is the `freeOrionAIInterface` module) for anything
  the commands do not cover.
