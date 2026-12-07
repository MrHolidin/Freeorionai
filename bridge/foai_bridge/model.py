"""Extraction of game state from the FreeOrion AI API into plain dicts."""
import math

import freeOrionAIInterface as fo

M = fo.meterType
INVALID = -1
# annex orders issued this turn: order id -> planet id (maintained by commands.py)
ANNEX_ORDERS = {}


def map_items(mp):
    """(key, value) pairs of a dict or of a boost.python wrapped std::map."""
    if mp is None:
        return []
    if hasattr(mp, "items"):
        return list(mp.items())
    try:
        return [(e.key(), e.data()) for e in mp]
    except Exception:
        return []


def map_dict(mp):
    return dict(map_items(mp))


def enum_name(v):
    s = str(v)
    return s.split(".")[-1]


def universe():
    return fo.getUniverse()


def me():
    return fo.getEmpire()


def my_id():
    return fo.empireID()


_STOCK_METERS = None


def stock_meters():
    """Meters that hold a "stock" which combat, invasion and movement use up or test BEFORE this turn's effects
    (repair, regeneration, refuelling, troop growth) are applied."""
    global _STOCK_METERS
    if _STOCK_METERS is None:
        _STOCK_METERS = set()
        for name in ("structure", "defense", "shield", "troops", "fuel", "construction", "rebels"):
            if hasattr(fo.meterType, name):
                _STOCK_METERS.add(getattr(fo.meterType, name))
    return _STOCK_METERS


def cur(obj, mt):
    """The meter value that counts for this turn.

    The engine keeps two numbers per meter: "initial" (the true value after the previous turn was processed) and
    "current" (an estimate with this turn's effects already applied). The order of turn processing is: orders,
    invasion/colonisation, movement, combat, THEN effects (growth, repair, regeneration), then production/research.
    So output meters (industry, research, influence, population, stability...) count with their "current" value,
    while stocks that fights and movement use (ship structure, planet defence/shield/troops, fuel) count with their
    "initial" value: the estimate for those would already include repairs that have not happened yet.
    """
    try:
        if mt in stock_meters():
            return round(obj.initialMeterValue(mt), 2)
        return round(obj.currentMeterValue(mt), 2)
    except Exception:
        return 0.0


def nxt(obj, mt):
    """The engine's estimate of the meter after this turn's effects (repair, regeneration...) if nothing else happens."""
    try:
        return round(obj.currentMeterValue(mt), 2)
    except Exception:
        return 0.0


def prev(obj, mt):
    """Meter value one turn ago (the engine's "initial" value)."""
    try:
        return round(obj.initialMeterValue(mt), 2)
    except Exception:
        return 0.0


def proj(obj, mt):
    """Same as cur(); used for target/max meters."""
    return cur(obj, mt)


# ------------------------------------------------------------------- empires
def empire_name(eid):
    if eid is None or eid < 0:
        return "unowned"
    e = fo.getEmpire(eid)
    return e.name if e else "empire %d" % eid


def owner_label(eid):
    if eid is None or eid < 0:
        return "-"
    if eid == my_id():
        return "ME"
    return "%s(E%d)" % (empire_name(eid), eid)


STATUS_OVERRIDE = {}  # {empire id: status} changes received during the current turn (set by commands.live_diplo)


def diplo_status(eid):
    if eid == my_id() or eid < 0:
        return ""
    if eid in STATUS_OVERRIDE:
        return STATUS_OVERRIDE[eid]
    try:
        return enum_name(fo.getDiplomaticStatus(my_id(), eid))
    except Exception:
        return "?"


def empires():
    out = []
    for pid in fo.allPlayerIDs():
        eid = fo.playerEmpireID(pid)
        if eid < 0:
            continue
        e = fo.getEmpire(eid)
        if not e:
            continue
        d = {
            "id": eid,
            "name": e.name,
            "player": fo.playerName(pid),
            "player_id": pid,
            "is_me": eid == my_id(),
            "is_ai": fo.playerIsAI(pid),
            "eliminated": bool(e.eliminated),
            "won": bool(e.won),
            # the capital of another empire is only known once the planet was scanned (no fog-of-war leak)
            "capital": e.capitalID if (eid == my_id() or (e.capitalID >= 0 and partial_seen_turn(e.capitalID) >= 0)) else -1,
            "colour": tuple(e.colour) if e.colour is not None else None,
            "status": diplo_status(eid),
        }
        out.append(d)
    out.sort(key=lambda d: d["id"])
    return out


# ------------------------------------------------------------------- objects
def visibility(obj_id):
    try:
        return enum_name(universe().getVisibility(obj_id, my_id()))
    except Exception:
        return "?"


def last_seen_turn(obj_id):
    """Last turn on which we had at least basic visibility of the object."""
    try:
        vis_turns = map_dict(universe().getVisibilityTurnsMap(obj_id, my_id()))
        best = -1
        for vis in (fo.visibility.basic, fo.visibility.partial, fo.visibility.full):
            t = vis_turns.get(vis, -1)
            if t > best:
                best = t
        return best
    except Exception:
        return -1


def partial_seen_turn(obj_id):
    try:
        vis_turns = map_dict(universe().getVisibilityTurnsMap(obj_id, my_id()))
        return max(vis_turns.get(fo.visibility.partial, -1), vis_turns.get(fo.visibility.full, -1))
    except Exception:
        return -1


def obj_name(obj_id):
    o = universe().getObject(obj_id)
    if not o:
        return "?"
    if o.name:
        return o.name
    if universe().getSystem(obj_id):
        return "unexplored system"
    return "unnamed"


def ref(obj_id):
    """`Name [id]` reference for any object."""
    if obj_id is None or obj_id < 0:
        return "-"
    return "%s [%d]" % (obj_name(obj_id), obj_id)


def system_neighbors(sid):
    try:
        nm = universe().getSystemNeighborsMap(sid, my_id())
        return {int(k): round(float(v), 1) for k, v in map_items(nm)}
    except Exception:
        return {}


def supply_ranges():
    try:
        return {int(k): int(v) for k, v in map_items(me().systemSupplyRanges)}
    except Exception:
        return {}


def supplied_systems(eid=None):
    try:
        e = me() if eid is None else fo.getEmpire(eid)
        return set(e.fleetSupplyableSystemIDs)
    except Exception:
        return set()


def system_info(sid, light=False):
    u = universe()
    s = u.getSystem(sid)
    if not s:
        return None
    d = {
        "id": sid,
        "name": s.name or "(unnamed)",
        "x": round(s.x, 1),
        "y": round(s.y, 1),
        "star": enum_name(s.starType),
        "explored": bool(me().hasExploredSystem(sid)),
        "planets": list(s.planetIDs),
        "neighbors": system_neighbors(sid),
    }
    if light:
        return d
    here = set(s.fleetIDs)
    for fid in u.fleetIDs:  # the system's own list can lag behind (e.g. fleets merged this turn)
        f = u.getFleet(fid)
        if f and f.systemID == sid:
            here.add(fid)
    d["fleets"] = [fid for fid in sorted(here) if not _destroyed(fid)]
    d["last_battle"] = s.lastTurnBattleHere if s.lastTurnBattleHere > 0 else None
    d["specials"] = list(s.specials)
    d["fields"] = fields_at(s.x, s.y)
    return d


_destroyed_cache = {"turn": -1, "ids": set()}


def _destroyed(obj_id):
    if _destroyed_cache["turn"] != fo.currentTurn():
        try:
            _destroyed_cache["ids"] = set(universe().destroyedObjectIDs(my_id()))
        except Exception:
            _destroyed_cache["ids"] = set()
        _destroyed_cache["turn"] = fo.currentTurn()
    return obj_id in _destroyed_cache["ids"]


def is_destroyed(obj_id):
    return _destroyed(obj_id)


def planet_info(pid):
    u = universe()
    p = u.getPlanet(pid)
    if not p:
        return None
    d = {
        "id": pid,
        "name": p.name or "(unnamed)",
        "system": p.systemID,
        "type": enum_name(p.type),
        "size": enum_name(p.size),
        "owner": p.owner,
        "species": p.speciesName or "",
        "focus": p.focus or "",
        "visibility": visibility(pid),
        "last_seen": partial_seen_turn(pid),
        "specials": list(p.specials),
        "buildings": [],
        "pop": cur(p, M.population),
        "pop_prev": prev(p, M.population),
        "target_pop": proj(p, M.targetPopulation),
        "industry": cur(p, M.industry),
        "target_industry": proj(p, M.targetIndustry),
        "research": cur(p, M.research),
        "target_research": proj(p, M.targetResearch),
        "influence": cur(p, M.influence),
        "target_influence": proj(p, M.targetInfluence),
        "happiness": cur(p, M.happiness),
        "happiness_prev": prev(p, M.happiness),
        "target_happiness": proj(p, M.targetHappiness),
        "supply": cur(p, M.supply),
        "max_supply": proj(p, M.maxSupply),
        "defense": cur(p, M.defense),
        "max_defense": proj(p, M.maxDefense),
        "shield": cur(p, M.shield),
        "max_shield": proj(p, M.maxShield),
        "troops": cur(p, M.troops),
        "max_troops": proj(p, M.maxTroops),
        "defense_next": nxt(p, M.defense),
        "shield_next": nxt(p, M.shield),
        "troops_next": nxt(p, M.troops),
        "construction": cur(p, M.construction),
        "stealth": cur(p, M.stealth),
        "detection": cur(p, M.detection),
    }
    for bid in p.buildingIDs:
        b = u.getBuilding(bid)
        if b and not _destroyed(bid):
            d["buildings"].append({"id": bid, "type": b.buildingTypeName, "scrapped": bool(b.orderedScrapped)})
    if p.owner == my_id():
        try:
            d["available_foci"] = list(p.availableFoci)
        except Exception:
            d["available_foci"] = []
        d["turns_since_focus_change"] = p.turnsSinceFocusChange if p.turnsSinceFocusChange < 30000 else None
    return d


def planet_env_for(pid, species_name):
    p = universe().getPlanet(pid)
    if not p or not species_name:
        return "?"
    try:
        return enum_name(p.environmentForSpecies(species_name))
    except Exception:
        return "?"


FLAK_PARTS = ("SR_WEAPON_0_1",)


def weapon_summary(ship):
    """Returns (attacks:list of (damage, shots, part), fighters dict) for a ship."""
    attacks = []
    fighters = {"capacity": 0, "damage": 0, "launch_rate": 0}
    design = ship.design
    if not design:
        return attacks, fighters
    seen_hangar = False
    for partname in design.parts:
        if not partname:
            continue
        part = fo.getShipPart(partname)
        if not part:
            continue
        pc = part.partClass
        if pc == fo.shipPartClass.shortRange:
            dmg = ship.currentPartMeterValue(M.capacity, partname)
            shots = int(ship.currentPartMeterValue(M.secondaryStat, partname)) or 1
            attacks.append((round(dmg, 1), shots, partname))
        elif pc == fo.shipPartClass.fighterBay:
            fighters["launch_rate"] += ship.currentPartMeterValue(M.capacity, partname)
        elif pc == fo.shipPartClass.fighterHangar and not seen_hangar:
            seen_hangar = True
            fighters["capacity"] = ship.currentPartMeterValue(M.capacity, partname)
            fighters["damage"] = ship.currentPartMeterValue(M.secondaryStat, partname)
            fighters["part"] = partname
            # what the fighters of this hangar type may shoot at (the parts' combatTargets conditions)
            fighters["targets"] = {"FT_HANGAR_0": "nothing (decoys)", "FT_HANGAR_1": "fighters", "FT_HANGAR_2": "ships+fighters", "FT_HANGAR_3": "ships",
                                   "FT_HANGAR_4": "ships+planets"}.get(partname, "ships+fighters")
    return attacks, fighters


def ship_info(shid):
    u = universe()
    s = u.getShip(shid)
    if not s:
        return None
    design = s.design
    attacks, fighters = weapon_summary(s)
    d = {
        "id": shid,
        "name": s.name or "(unnamed)",
        "fleet": s.fleetID,
        "system": s.systemID,
        "owner": s.owner,
        "design_id": s.designID,
        "design": design.name if design else "?",
        "hull": design.hull if design else "?",
        "parts": [p for p in design.parts if p] if design else [],
        "species": s.speciesName or "",
        "structure": cur(s, M.structure),
        "structure_next": nxt(s, M.structure),
        "max_structure": cur(s, M.maxStructure),
        "shield": nxt(s, M.shield),
        "fuel": cur(s, M.fuel),
        "max_fuel": cur(s, M.maxFuel),
        "speed": cur(s, M.speed),
        "detection": cur(s, M.detection),
        "stealth": cur(s, M.stealth),
        "attacks": attacks,
        # flak (SR_WEAPON_0_1) can only shoot fighters: it is not damage against ships or planets
        "damage_per_bout": round(sum(dmg * shots for dmg, shots, pn in attacks if pn not in FLAK_PARTS), 1),
        "flak_shots": sum(shots for _d, shots, pn in attacks if pn in FLAK_PARTS),
        "fighters": fighters,
        "troops": round(s.troopCapacity, 1),
        "colony_capacity": round(s.colonyCapacity, 1),
        "can_colonize": bool(s.canColonize),
        "can_invade": bool(s.canInvade),
        "can_bombard": bool(s.canBombard),
        "is_armed": bool(s.isArmed),
        "is_monster": bool(s.isMonster),
        "age": s.ageInTurns if s.ageInTurns < 100000 else None,
        "visibility": visibility(shid),
        "ordered_scrapped": bool(s.orderedScrapped),
        "ordered_colonize": s.orderedColonizePlanet,
        "ordered_invade": s.orderedInvadePlanet,
    }
    return d


def fleet_role(ships):
    """Short role description from ship capabilities."""
    roles = []
    if any(s["is_armed"] or s["fighters"]["capacity"] for s in ships):
        roles.append("warship")
    if any(s["can_colonize"] and s["colony_capacity"] > 0 for s in ships):
        roles.append("colony")
    if any(s["can_colonize"] and s["colony_capacity"] == 0 for s in ships):
        roles.append("outpost")
    if any(s["troops"] > 0 for s in ships):
        tr = sum(s["troops"] for s in ships)
        roles.append("troops(%s)" % (int(tr) if abs(tr - round(tr)) < 0.05 else round(tr, 1)))
    if not roles:
        roles.append("unarmed/scout")
    return "+".join(roles)


def fleet_fuel(f):
    """Fuel the fleet really has for this turn's movement (lowest of its ships; refuelling comes after movement)."""
    u = universe()
    vals = []
    for sid in f.shipIDs:
        sh = u.getShip(sid)
        if sh:
            vals.append(cur(sh, M.fuel))
    return round(min(vals), 2) if vals else round(f.fuel, 2)


def fleet_info(fid, with_ships=True):
    u = universe()
    f = u.getFleet(fid)
    if not f:
        return None
    d = {
        "id": fid,
        "name": f.name or "(unnamed)",
        "owner": f.owner,
        "system": f.systemID,
        "x": round(f.x, 1),
        "y": round(f.y, 1),
        "dest": f.finalDestinationID,
        "next": f.nextSystemID,
        "prev": f.previousSystemID,
        "speed": round(f.speed, 1),
        "fuel": fleet_fuel(f),
        "max_fuel": round(f.maxFuel, 2),
        "aggression": enum_name(f.aggression),
        "ship_ids": [sid for sid in f.shipIDs],
        "n_ships": f.numShips,
        "has_monsters": bool(f.hasMonsters),
        "visibility": visibility(fid),
        "last_seen": last_seen_turn(fid),
    }
    if with_ships:
        ships = [si for si in (ship_info(sid) for sid in f.shipIDs) if si]
        d["ships"] = ships
        d["damage_per_bout"] = round(sum(s["damage_per_bout"] for s in ships), 1)
        d["structure"] = round(sum(s["structure"] for s in ships), 1)
        d["structure_next"] = round(sum(s["structure_next"] for s in ships), 1)
        d["max_structure"] = round(sum(s["max_structure"] for s in ships), 1)
        d["shields"] = max([s["shield"] for s in ships] or [0])
        d["troops"] = round(sum(s["troops"] for s in ships), 1)
        d["role"] = fleet_role(ships)
        d["stealth"] = min([s["stealth"] for s in ships] or [0])
        d["detection"] = max([s["detection"] for s in ships] or [0])
    if d["dest"] >= 0 and d["dest"] != d["system"]:
        d["eta"] = fleet_eta(f)
    return d


def path_length(path):
    u = universe()
    total = 0.0
    for a, b in zip(path, path[1:]):
        total += u.linearDistance(a, b)
    return total


# ---------------------------------------------------------------------- fields
# Fields are drifting regions of space (nebulae, storms, rifts). Ships inside (within 0.9 x the field's size of its
# centre) get the effects below; the engine applies them at the end of a turn for the position the ship then has.
FIELD_EFFECTS = {
    "FLD_VOID_RIFT": "ship speed halved",
    "FLD_NEBULA_1": "ship speed -20, detection -20, stealth +20",
    "FLD_NEBULA_2": "ship speed -20, detection -20, stealth +20",
    "FLD_NEBULA_3": "ship speed -20, detection -20, stealth +20",
    "FLD_ION_STORM": "stealth +40 and detection -40 for everything inside",
    "FLD_MOLECULAR_CLOUD": "ship shields reduced",
    "FLD_NANITE_SWARM": "repairs ships inside a little every turn",
    "FLD_METEOR_BLIZZARD": "ships inside produce a little research",
    "FLD_ACCRETION_DISC": "planets of the affected system: supply range -1",
    "FLD_SUBSPACE_RIFT": "DANGER: pulls in and destroys ships and planets inside",
}
_FIELD_CACHE = {"turn": None, "list": []}


def fields():
    """All fields I know of: [{id, type, name, x, y, radius (size), effect_radius, effect}]."""
    turn = fo.currentTurn()
    if _FIELD_CACHE["turn"] == turn:
        return _FIELD_CACHE["list"]
    u = universe()
    out = []
    try:
        ids = list(u.fieldIDs)
    except Exception:
        ids = []
    for fid in ids:
        try:
            f = u.getField(fid)
            if not f or is_destroyed(fid):
                continue
            size = f.initialMeterValue(M.size)
            if size <= 0:
                size = f.currentMeterValue(M.size)
            t = f.fieldTypeName
            out.append({"id": fid, "type": t, "name": (fo.userString(t) if fo.userStringExists(t) else t), "x": round(f.x, 1), "y": round(f.y, 1), "radius": round(size, 1), "effect_radius": round(size * 0.9, 1),
                        "effect": FIELD_EFFECTS.get(t, "see `fo pedia %s`" % t)})
        except Exception:
            continue
    _FIELD_CACHE["turn"] = turn
    _FIELD_CACHE["list"] = out
    return out


def fields_at(x, y):
    return [fl for fl in fields() if math.hypot(fl["x"] - x, fl["y"] - y) <= fl["effect_radius"]]


def field_speed(base, x, y):
    """Speed a ship with unmodified speed `base` has while at (x, y)."""
    v = base
    for fl in fields_at(x, y):
        if fl["type"] == "FLD_VOID_RIFT":
            v = v * 0.5
        elif fl["type"].startswith("FLD_NEBULA"):
            v = max(5.0, v - 20.0)
    return v


def base_speed(speed_now, x, y):
    """Undo the field effects of the present position: the speed the fleet has in open space."""
    v = speed_now
    for fl in fields_at(x, y):
        if fl["type"] == "FLD_VOID_RIFT":
            v = v * 2.0
        elif fl["type"].startswith("FLD_NEBULA"):
            v = v + 20.0
    return v


def travel_turns(points, speed_now):
    """Turns needed to fly along the polyline `points` [(x, y), ...] starting at points[0], taking the speed changes
    inside fields into account (as the fields lie now; they drift slowly). Returns (turns, slowed: list of field dicts)."""
    if len(points) < 2:
        return 0, []
    if speed_now <= 0:
        return None, []
    if not fields():
        d = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(points, points[1:]))
        return int(math.ceil(d / speed_now - 1e-6)), []
    base = base_speed(speed_now, points[0][0], points[0][1])
    slowed = {}
    seg = 0
    x, y = points[0]
    turns = 0
    while seg < len(points) - 1 and turns < 500:
        v = field_speed(base, x, y)
        if v < base - 0.01:
            for fl in fields_at(x, y):
                if fl["type"] == "FLD_VOID_RIFT" or fl["type"].startswith("FLD_NEBULA"):
                    slowed[fl["id"]] = fl
        left = max(v, 0.1)
        turns += 1
        while left > 1e-6 and seg < len(points) - 1:
            tx, ty = points[seg + 1]
            d = math.hypot(tx - x, ty - y)
            if d <= left + 1e-6:
                left -= d
                x, y = tx, ty
                seg += 1
            else:
                x += (tx - x) * left / d
                y += (ty - y) * left / d
                left = 0.0
    return turns, list(slowed.values())


def route_points(f, path):
    """Polyline for a fleet flying the system path `path` (its first element is the fleet's system or next system)."""
    u = universe()
    pts = [(f.x, f.y)]
    for sid in path:
        s = u.getSystem(sid)
        if s and (abs(s.x - pts[-1][0]) > 1e-6 or abs(s.y - pts[-1][1]) > 1e-6):
            pts.append((s.x, s.y))
    return pts


def fleet_eta(f):
    """Estimated turns until a moving fleet reaches its final destination (speed changes inside fields included)."""
    u = universe()
    try:
        if f.speed <= 0:
            return None
        dest = f.finalDestinationID
        if dest < 0:
            return None
        start = f.systemID if f.systemID >= 0 else f.nextSystemID
        path = [start] if start == dest else list(u.shortestPath(start, dest, my_id()))
        turns, _sl = travel_turns(route_points(f, path), f.speed)
        return turns
    except Exception:
        return None


def route(start, dest):
    """Shortest known path between two systems: (path ids, distance)."""
    u = universe()
    path = [int(x) for x in u.shortestPath(start, dest, my_id())]
    return path, round(path_length(path), 1)


# -------------------------------------------------------------- empire level
def resources():
    e = me()
    rq = e.researchQueue
    pq = e.productionQueue
    rp = e.resourceProduction(fo.resourceType.research)
    pp = e.productionPoints
    ip_prod = e.resourceProduction(fo.resourceType.influence)
    ip_stock = e.resourceStockpile(fo.resourceType.influence)
    # policies have a ONE-TIME adoption cost, paid from the stockpile on the turn of adoption
    turn = fo.currentTurn()
    adopting_cost = 0.0
    for name in e.adoptedPolicies:
        pol = fo.getPolicy(name)
        if pol and e.turnPolicyAdopted(name) == turn:
            adopting_cost += pol.adoptionCost()
    annex_cost = 0.0
    for pid in list(ANNEX_ORDERS.values()):
        try:
            annex_cost += max(0.0, fo.annexationCost(pid))
        except Exception:
            pass
    d = {
        "pp": round(pp, 2),
        "pp_spent": round(pq.totalSpent, 2),
        "rp": round(rp, 2),
        "rp_spent": round(rq.totalSpent, 2),
        "ip_stockpile": round(ip_stock, 2),
        "ip_production": round(ip_prod, 2),
        "ip_spending_this_turn": round(adopting_cost + annex_cost, 2),
        "ip_adoption_this_turn": round(adopting_cost, 2),
        "ip_annex_this_turn": round(annex_cost, 2),
        "ip_next_stockpile": round(ip_stock + ip_prod - adopting_cost - annex_cost, 2),
        "ip_net": round(ip_prod, 2),
        "population": round(e.population(), 1),
    }
    try:
        d["pp_stockpile"] = round(e.resourceAvailable(fo.resourceType.stockpile), 2)
    except Exception:
        d["pp_stockpile"] = 0.0
    return d


def research_queue():
    e = me()
    out = []
    for el in e.researchQueue:
        t = fo.getTech(el.tech)
        cost = t.researchCost(my_id()) if t else 0
        out.append(
            {
                "tech": el.tech,
                "allocation": round(el.allocation, 2),
                "turns_left": el.turnsLeft,
                "cost": round(cost, 1),
                "progress": round(min(1.0, e.researchProgress(el.tech) / cost), 3) if cost else 0.0,
                "rp_spent": round(e.researchProgress(el.tech), 2),
                "min_turns": t.researchTime(my_id()) if t else 0,
            }
        )
    return out


def production_queue():
    e = me()
    out = []
    try:
        nxt = list(fo.productionNextItemTurns()) if hasattr(fo, "productionNextItemTurns") else []
    except Exception:
        nxt = []
    for idx, el in enumerate(e.productionQueue):
        d = {
            "index": idx,
            "next_unit_turns": nxt[idx] if idx < len(nxt) else None,
            "name": el.name,
            "type": enum_name(el.buildType),
            "design_id": el.designID,
            "location": el.locationID,
            "allocation": round(el.allocation, 2),
            "progress": round(el.progress, 3),
            "turns_left": el.turnsLeft,
            "remaining": el.remaining,
            "blocksize": el.blocksize,
            "paused": bool(el.paused),
            "removed": bool(getattr(el, "removed", False)),
            "allowed_stockpile": bool(el.allowedStockpile),
        }
        try:
            cost, time_ = e.productionCostAndTime(el)
            d["cost"] = round(cost, 1)
            d["min_turns"] = int(time_)
        except Exception:
            d["cost"] = None
            d["min_turns"] = None
        out.append(d)
    return out


def my_planet_ids():
    u = universe()
    return [pid for pid in u.planetIDs if (u.getPlanet(pid) and u.getPlanet(pid).ownedBy(my_id()))]


def my_fleet_ids():
    u = universe()
    out = []
    for fid in u.fleetIDs:
        f = u.getFleet(fid)
        if f and f.ownedBy(my_id()) and not f.empty and not _destroyed(fid):
            out.append(fid)
    return out


def visible_foreign_fleet_ids(current_only=True):
    u = universe()
    out = []
    turn = fo.currentTurn()
    for fid in u.fleetIDs:
        f = u.getFleet(fid)
        if not f or f.ownedBy(my_id()) or f.empty or _destroyed(fid):
            continue
        if current_only and last_seen_turn(fid) < turn:
            continue
        out.append(fid)
    return out


def tech_info(name):
    t = fo.getTech(name)
    if not t:
        return None
    e = me()
    return {
        "name": name,
        "category": t.category,
        "cost": round(t.researchCost(my_id()), 1),
        "min_turns": t.researchTime(my_id()),
        "status": enum_name(e.getTechStatus(name)),
        "progress": round(min(1.0, e.researchProgress(name) / max(0.001, t.researchCost(my_id()))), 3),
        "prerequisites": list(t.prerequisites),
        "unlocked_techs": list(t.unlockedTechs),
        "unlocked_items": [(enum_name(i.type), i.name) for i in t.unlockedItems],
        "short_description": t.shortDescription,
        "description": t.description,
        "in_queue": bool(e.researchQueue.inQueue(name)),
    }


def researchable_techs():
    e = me()
    out = []
    for name in fo.techs():
        if e.getTechStatus(name) == fo.techStatus.researchable:
            if hasattr(fo, "techResearchable") and not fo.techResearchable(name):
                continue  # only granted by specials / events; the game refuses to queue it
            out.append(name)
    return out


def design_info(design_id):
    d = fo.getShipDesign(design_id)
    if not d:
        return None
    info = {
        "id": design_id,
        "name": d.name,
        "display_name": fo.userString(d.name) if fo.userStringExists(d.name) else d.name,
        "hull": d.hull,
        "parts": [p for p in d.parts if p],
        "attack": round(d.attack, 1),
        "structure": round(d.structure, 1),
        "shields": round(d.shields, 1),
        "speed": round(d.speed, 1),
        "fuel": round(d.fuel, 1),
        "detection": round(d.detection, 1),
        "stealth": round(d.stealth, 1),
        "troops": round(d.troopCapacity, 1),
        "colony_capacity": round(d.colonyCapacity, 1),
        "can_colonize": bool(d.canColonize),
        "can_invade": bool(d.canInvade),
        "is_armed": bool(d.isArmed),
        "has_fighters": bool(d.hasFighters),
        "is_monster": bool(d.isMonster),
    }
    real = design_real(design_id)
    if real:
        # what a ship of this design built NOW at the capital really has (tech refinements, crew species skills)
        for k_dst, k_src in (("structure", "structure"), ("shields", "shield"), ("speed", "speed"), ("fuel", "fuel"), ("detection", "detection"), ("stealth", "stealth")):
            info[k_dst] = real[k_src]
        if real["troops"]:
            info["troops"] = real["troops"]
        info["damage_per_bout_now"] = real["damage_per_bout"]
        info["fighter_damage_per_bout_now"] = real["fighter_damage_per_bout"]
        info["measured_for_species"] = real["species"]
    return info


_REAL_CACHE = {"turn": None}


def design_real(design_id, species=None):
    """Real meters of a ship of this design if built now with the given crew species (default: the capital's), from
    the engine (fo.designStats, measured on a temporary ship). None with an old client binary."""
    if not hasattr(fo, "designStats"):
        return None
    if species is None:
        cap = universe().getPlanet(me().capitalID) if me().capitalID >= 0 else None
        species = (cap.speciesName if cap else "") or ""
    if _REAL_CACHE.get("turn") != fo.currentTurn():
        _REAL_CACHE.clear()
        _REAL_CACHE["turn"] = fo.currentTurn()
    key = (design_id, species)
    if key in _REAL_CACHE:
        return _REAL_CACHE[key]
    out = None
    try:
        d = dict(fo.designStats(design_id, species))
        if d:
            parts = [tuple(p_) for p_ in d["parts"]]
            sr, tr, hg = int(fo.shipPartClass.shortRange), int(fo.shipPartClass.troops), int(fo.shipPartClass.fighterHangar)
            dmg = sum(cap * max(1, int(sec or 1)) for n_, cls, cap, sec in parts if cls == sr and n_ not in FLAK_PARTS)
            troops = sum(cap for _n, cls, cap, _sec in parts if cls == tr)
            hangars = [(cap, sec) for _n, cls, cap, sec in parts if cls == hg]
            fighters = sum(c_ for c_, _s in hangars) * (hangars[0][1] if hangars else 0.0)
            out = {
                "species": species,
                "damage_per_bout": round(dmg, 1),
                "fighter_damage_per_bout": round(fighters, 1),
                "troops": round(troops, 1),
                "parts": {n_: (round(cap, 2), round(sec, 2)) for n_, _cls, cap, sec in parts},
            }
            for k_ in ("structure", "shield", "fuel", "speed", "stealth", "detection"):
                out[k_] = round(d.get(k_, 0.0), 1)
    except Exception:
        out = None
    _REAL_CACHE[key] = out
    return out


def design_cost_at(design_id, pid):
    d = fo.getShipDesign(design_id)
    try:
        return round(d.productionCost(my_id(), pid), 1), int(d.productionTime(my_id(), pid))
    except Exception:
        return None, None
