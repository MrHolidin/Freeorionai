"""Bridge commands: queries, orders and their text rendering.

Every command is a function taking (ctx, args) and returning text (or a
(text, data) tuple). Commands are registered with @command.
"""
import json
import math
import os
import re
import traceback

import freeOrionAIInterface as fo

from . import model as m
from . import textutil as t
from . import traits
from .textutil import clean, fnum, named, table, uname

M = fo.meterType


class CommandError(Exception):
    code = None  # exit status for the fo client (None = 1: refused)


class UsageError(CommandError):
    code = 2


COMMANDS = {}
MERGED_AWAY = {}  # fleet id -> (turn, fleet it was merged into)
ALIASES = {}
GROUPS = ["Turn flow", "Empire", "Galaxy", "Research", "Production", "Ships and fleets", "Planets", "Policies", "Diplomacy", "Reference", "Misc"]


def command(name, usage, short, group, mutating=False, aliases=(), long=""):
    def deco(fn):
        COMMANDS[name] = {"fn": fn, "usage": usage, "short": short, "group": group, "mutating": mutating, "long": long}
        for a in aliases:
            ALIASES[a] = name
        return fn

    return deco


class Ctx:
    def __init__(self, bridge, argv, req):
        self.bridge = bridge
        self.argv = argv
        self.req = req
        self.warnings = []
        self.desc = None
        self._counter = None
        self._seen = _order_ids()
        self._last_tagged = []

    @property
    def counter(self):
        """argv of the fo command that cancels the effect of the orders just recorded."""
        return self._counter

    @counter.setter
    def counter(self, value):
        self._counter = value
        tags = order_tags(self.bridge)
        for oid in self._last_tagged:
            if oid in tags:
                tags[oid]["counter"] = value

    def tag(self, desc, key=None):
        """Attaches a description to the engine orders issued since the last call. `key` names what the order
        controls (e.g. ("move", fleet id)): a later order with the same key supersedes the earlier ones."""
        ids = _order_ids()
        tags = order_tags(self.bridge)
        # an order id freed by a rescind during this command is reused by the engine for the next order
        new = sorted(i for i in ids if i not in self._seen or (i in RESCINDED_IDS and i not in tags))
        RESCINDED_IDS.clear()
        self._seen = ids
        for oid in new:
            tags[oid] = {"desc": desc, "counter": None, "argv": list(self.argv), "key": key}
        if key is not None and new:
            for oid, tg in tags.items():
                if oid not in new and oid in ids and tg.get("key") == key and tg.get("superseded_by") is None and tg.get("cancelled_by") is None:
                    tg["superseded_by"] = new[-1]
        self._last_tagged = new
        self._counter = None
        return new

    def record(self, desc, ok=True, key=None):
        self.bridge.orders_this_turn.append({"argv": self.argv, "desc": desc, "ok": bool(ok)})
        if ok:
            self.desc = desc
        self.tag(desc if ok else desc + " (REFUSED by the game, no effect)", key if ok else None)


FREE_TEXT_COMMANDS = ("py", "chat", "notes", "rename", "design-create", "pedia", "help", "guide", "_reload")


_OPTS_CACHE = {}


def known_options(name):
    """Options a command understands: those in its usage/help text and those its code looks for."""
    if name not in _OPTS_CACHE:
        import inspect

        spec = COMMANDS[name]
        text = spec["usage"] + " " + spec.get("long", "")
        try:
            text += inspect.getsource(spec["fn"])
            if name == "research":
                text += inspect.getsource(research_add)
        except Exception:
            return set(a for a in ["--help"]) | _AnyOption()
        _OPTS_CACHE[name] = set(re.findall(r"--[a-z][a-z-]*", text)) | {"--help"}
    return _OPTS_CACHE[name]


class _AnyOption(set):
    def __contains__(self, item):
        return True


def order_tags(bridge):
    """{order id: {"desc", "counter", "argv"}} for the orders of the current turn (kept on the bridge object)."""
    tags = bridge.__dict__.setdefault("order_tags", {})
    if bridge.__dict__.get("order_tags_turn") != fo.currentTurn():
        tags.clear()
        bridge.__dict__["order_tags_turn"] = fo.currentTurn()
    return tags


def rescind_keyed(bridge, key):
    """Takes back (engine-level) the still valid orders of this turn tagged with `key`. Returns their descriptions."""
    tags = order_tags(bridge)
    out = []
    live = _order_ids()
    for oid in sorted(tags):
        tg = tags[oid]
        if oid in live and tg.get("key") == key and tg.get("cancelled_by") is None:
            if fo.rescindOrder(oid):
                out.append(tg["desc"])
                m.ANNEX_ORDERS.pop(oid, None)
                tags.pop(oid, None)
                RESCINDED_IDS.add(oid)  # the engine hands the same id to the next order: it must count as new
    return out


RESCINDED_IDS = set()


def _order_ids():
    try:
        return set(oid for oid, _ in fo.issuedOrders())
    except Exception:
        return set()


def dispatch(bridge, argv, req):
    if not argv:
        argv = ["help"]
    name = ALIASES.get(argv[0], argv[0])
    args = argv[1:]
    if name not in COMMANDS:
        close = [c for c in COMMANDS if c.startswith(name) or name in c]
        hint = (" Did you mean: %s?" % ", ".join(sorted(close)[:6])) if close else ""
        raise UsageError("unknown command %r.%s Run `fo help` for the list of commands." % (argv[0], hint))
    spec = COMMANDS[name]
    if "--help" in args or "-h" in args:
        return {"ok": True, "out": command_help(name)}
    if name not in ("help", "wait", "guide") and not bridge.turn_ready:
        if name == "end-turn":
            raise CommandError("the turn was already ended; the server is processing it. Run `fo wait`.")
        raise CommandError(
            "turn %d was already ended and the server is still processing it (other empires are moving). "
            "Run `fo wait` to block until the next turn starts." % bridge.turn
        )
    acting = is_action(name, args)
    if name not in FREE_TEXT_COMMANDS:
        known = known_options(name)
        for a_ in args:
            if a_.startswith("--") and a_ not in known and as_int(a_) is None:
                msg = "unknown option %s for `%s`. Usage: fo %s" % (a_, name, spec["usage"])
                if acting:
                    bridge.orders_this_turn.append({"argv": list(argv), "desc": "REFUSED", "ok": False, "error": msg})
                raise UsageError(msg)
    live_diplo(bridge)
    if name not in ("help", "guide", "wait", "_reload") and bridge.turn_ready:
        maybe_auto_explore(bridge)
    ctx = Ctx(bridge, argv, req)
    before = _order_ids()
    n_rec = len(bridge.orders_this_turn)
    try:
        result = spec["fn"](ctx, args)
    except CommandError as e_:
        if acting:
            # keep refused order commands (with the reason) in the turn's order log
            if len(bridge.orders_this_turn) > n_rec:
                bridge.orders_this_turn[-1]["error"] = str(e_)
                bridge.orders_this_turn[-1]["ok"] = False
            else:
                bridge.orders_this_turn.append({"argv": list(argv), "desc": "REFUSED", "ok": False, "error": str(e_)})
        raise
    finally:
        new_ids = sorted(_order_ids() - before)
        if new_ids:
            tags = order_tags(bridge)
            for oid in new_ids:
                if oid not in tags:
                    tags[oid] = {"desc": (ctx.desc + " (follow-up order)") if ctx.desc else ("issued by `fo %s`" % " ".join(str(a) for a in argv)), "counter": None, "argv": list(argv)}
            if name == "py":
                bridge.orders_this_turn.append({"argv": list(argv), "desc": "%d order(s) issued through fo py" % len(new_ids), "ok": True})
    if isinstance(result, dict):
        return result
    data = None
    if isinstance(result, tuple):
        text, data = result
    else:
        text = result
    if spec["mutating"]:
        refresh_after_order()
    for w_ in ctx.warnings:
        if w_ and w_ not in text:
            text += "\nWARNING: " + w_
    if acting and data is None:
        # every command that changes something answers with the same machine-readable summary
        tags = order_tags(bridge)
        recs = bridge.orders_this_turn[n_rec:]
        data = {
            "changed": bool(new_ids) or any(r_.get("ok") for r_ in recs),
            "orders": [{"id": oid, "desc": (tags.get(oid) or {}).get("desc", "")} for oid in new_ids],
            "done": [r_["desc"] for r_ in recs if r_.get("ok")],
            "refused": [r_.get("error") or r_["desc"] for r_ in recs if not r_.get("ok")],
            "warnings": list(ctx.warnings) + [ln.split("WARNING:", 1)[1].strip() for ln in str(text).splitlines() if "WARNING:" in ln and not any(w_ in ln for w_ in ctx.warnings if w_)],
        }
    resp = {"ok": True, "out": text}
    if data is not None:
        resp["data"] = data
    return resp


VIEW_WORDS = {"research": ("list", "show"), "production": ("options", "list", "show"), "notes": ("list", "show"), "mute": ("list",), "hold": (), "explore": ()}


def is_action(name, args):
    """True if this command line tries to change something (it is then kept in the turn's order log, also when refused)."""
    spec = COMMANDS[name]
    if spec["mutating"]:
        return True
    words = [a for a in args if not str(a).startswith("--")]
    if name in ("research", "production", "diplomacy", "chat"):
        return bool(words) and words[0].lower() not in VIEW_WORDS.get(name, ())
    if name == "focus":
        return len(words) >= 2
    return False


def live_diplo(bridge):
    """Diplomatic status changes received during this turn (the engine's own table lags until the next turn)."""
    over = {}
    try:
        me = m.my_id()
        for r in bridge.inbox:
            if r.get("kind") == "diplomatic_status" and r.get("turn") == fo.currentTurn():
                other = r["empire2"] if r["empire1"] == me else (r["empire1"] if r["empire2"] == me else None)
                if other is not None:
                    over[other] = str(r["status"]).split(".")[-1].lower()
    except Exception:
        pass
    m.STATUS_OVERRIDE = over


def refresh_after_order():
    try:
        fo.updateMeterEstimates(False)
        fo.updateResourcePools()
        fo.updateResearchQueue()
        fo.updateProductionQueue()
    except Exception:
        pass


# =============================================================== arg helpers
def pop_flag(args, flag):
    if flag in args:
        args.remove(flag)
        return True
    return False


def pop_opt(args, opt, default=None, conv=str):
    if opt in args:
        i = args.index(opt)
        if i + 1 >= len(args):
            raise UsageError("option %s needs a value" % opt)
        val = args[i + 1]
        del args[i : i + 2]
        try:
            return conv(val)
        except Exception:
            raise UsageError("bad value %r for option %s" % (val, opt))
    return default


def need(args, n, usage_of):
    if len(args) < n:
        raise UsageError("missing arguments. Usage: fo %s" % COMMANDS[usage_of]["usage"])


def as_int(tok):
    try:
        return int(str(tok).strip("[]#"))
    except Exception:
        return None


KIND_GETTERS = {
    "system": lambda u, i: u.getSystem(i),
    "planet": lambda u, i: u.getPlanet(i),
    "fleet": lambda u, i: u.getFleet(i),
    "ship": lambda u, i: u.getShip(i),
    "building": lambda u, i: u.getBuilding(i),
}
KIND_IDS = {
    "system": lambda u: u.systemIDs,
    "planet": lambda u: u.planetIDs,
    "fleet": lambda u: u.fleetIDs,
    "ship": lambda u: u.shipIDs,
    "building": lambda u: u.buildingIDs,
}


def resolve(tok, kinds):
    """Resolves an object id or name to (kind, id). kinds: tuple of allowed kinds."""
    u = m.universe()
    if isinstance(kinds, str):
        kinds = (kinds,)
    i = as_int(tok)
    if i is not None:
        for k in kinds:
            if KIND_GETTERS[k](u, i):
                if k in ("ship", "fleet", "building") and m.is_destroyed(i):
                    o = KIND_GETTERS[k](u, i)
                    raise CommandError("%s %s [%d] no longer exists: it was destroyed%s. (`fo events --last 5` / `fo combats` show recent losses.)"
                                       % (k, o.name or "", i, ", scrapped or used up" if k != "fleet" else " or emptied (its ships were destroyed, merged away or used up)"))
                return k, i
        o = u.getObject(i)
        if o:
            raise CommandError("object %d (%s) is not a %s" % (i, o.name, " or ".join(kinds)))
        if i in MERGED_AWAY and MERGED_AWAY[i][0] == fo.currentTurn():
            raise CommandError("fleet [%d] no longer exists: you merged its ships into fleet %s this turn" % (i, m.ref(MERGED_AWAY[i][1])))
        raise CommandError("there is no known object with id %d" % i)
    want = str(tok).strip().lower()
    exact, prefix = [], []
    for k in kinds:
        for oid in KIND_IDS[k](u):
            o = KIND_GETTERS[k](u, oid)
            if not o or not o.name or m.is_destroyed(oid):
                continue
            n = o.name.lower()
            if n == want:
                exact.append((k, oid))
            elif n.startswith(want):
                prefix.append((k, oid))
    cands = exact or prefix
    if len(cands) == 1:
        return cands[0]
    if not cands:
        raise CommandError("no %s named %r is known. Use the numeric id shown in [brackets]." % (" or ".join(kinds), tok))
    raise CommandError(
        "name %r is ambiguous: %s. Use the numeric id." % (tok, ", ".join("%s %s" % (k, m.ref(i)) for k, i in cands[:12]))
    )


def resolve_key(tok, candidates, what):
    """Resolves a content key (tech, building type, ...) by key or display name."""
    cands = list(candidates)
    want = str(tok).strip()
    up = want.upper().replace(" ", "_")
    for c in cands:
        if c == want or c.upper() == up:
            return c
    low = want.lower()
    by_name = [c for c in cands if uname(c).lower() == low]
    if len(by_name) == 1:
        return by_name[0]
    partial = [c for c in cands if up in c.upper() or low in uname(c).lower()]
    if len(partial) == 1:
        return partial[0]
    if not partial:
        locked = ""
        try:
            exists = (
                (what.endswith("building type") and fo.getBuildingType(up))
                or (what.endswith("policy") and up in set(fo.policies()))
                or (what.endswith("hull") and fo.getShipHull(up))
                or (what.endswith("part") and fo.getShipPart(up))
            )
            if exists and what.startswith("available"):
                locked = " %s exists in the game but is NOT unlocked for your empire yet (a tech must be researched first; search with `fo pedia %s`)." % (up, up)
        except Exception:
            pass
        import difflib

        close = difflib.get_close_matches(up, [c.upper() for c in cands], n=5, cutoff=0.6)
        hint = " Did you mean: %s?" % ", ".join(close) if close else ""
        raise CommandError("unknown %s %r.%s%s" % (what, tok, locked, hint))
    raise CommandError("%s %r is ambiguous: %s" % (what, tok, ", ".join(sorted(partial)[:15])))


def my_species():
    """Species living on my planets (name -> number of planets)."""
    u = m.universe()
    out = {}
    for pid in m.my_planet_ids():
        p = u.getPlanet(pid)
        if p.speciesName:
            out[p.speciesName] = out.get(p.speciesName, 0) + 1
    return out


def capital_system():
    cap = m.me().capitalID
    p = m.universe().getPlanet(cap)
    return p.systemID if p else -1


def jumps_from_home(sid):
    home = capital_system()
    if home < 0 or sid < 0:
        return None
    try:
        j = m.universe().jumpDistance(home, sid)
        return j if j >= 0 else None
    except Exception:
        return None


def my_system_ids():
    u = m.universe()
    return sorted({u.getPlanet(pid).systemID for pid in m.my_planet_ids()})


# ==================================================================== turn flow
@command("help", "help [command]", "list commands or show details of one command", "Misc")
def cmd_help(ctx, args):
    if args:
        name = ALIASES.get(args[0], args[0])
        if name not in COMMANDS:
            raise CommandError("unknown command %r" % args[0])
        return command_help(name)
    lines = [
        "fo - play FreeOrion from the command line. Usage: fo <command> [args]",
        "Objects (systems, planets, fleets, ships, buildings) are referred to by the numeric id shown in [brackets],",
        "or by exact name. Content (techs, buildings, parts, policies...) is referred to by its KEY, e.g. GRO_PLANET_ECOL.",
        "New to the game? Read `fo guide`. Typical turn: fo status -> orders -> fo end-turn.",
        "",
    ]
    for g in GROUPS:
        rows = [(spec["usage"], spec["short"]) for name, spec in COMMANDS.items() if spec["group"] == g and not name.startswith("_")]
        if not rows:
            continue
        lines.append(g + ":")
        lines.append(table(rows, indent="  "))
        lines.append("")
    lines.append("Add --help to any command for details. Add --json before the command (fo --json planets) for machine-readable output.")
    return "\n".join(lines)


def command_help(name):
    spec = COMMANDS[name]
    lines = ["Usage: fo " + spec["usage"], "", spec["short"]]
    if spec["long"]:
        lines += ["", spec["long"].strip()]
    al = [a for a, n in ALIASES.items() if n == name]
    if al:
        lines += ["", "Aliases: " + ", ".join(al)]
    return "\n".join(lines)


@command("wait", "wait", "block until the next turn is ready, then print its status", "Turn flow")
def cmd_wait(ctx, args):
    if ctx.bridge.turn_ready:
        return cmd_status(ctx, [])
    return {"ok": True, "hold": True, "note": "(waiting for next turn)"}


@command(
    "end-turn",
    "end-turn [--no-wait] [--brief]",
    "send this turn's orders and advance to the next turn",
    "Turn flow",
    aliases=("end", "endturn", "next"),
    long="""Sends all orders issued this turn to the server and ends your turn. The command then blocks until every
other empire has moved and the server has processed the turn (usually 5-60 s), and prints the status of the new turn.
With --no-wait it returns immediately; use `fo wait` later. With --brief the status printed for the new turn is the short
form (`fo status --brief`: no queue listings).""",
)
def cmd_end_turn(ctx, args):
    no_wait = pop_flag(args, "--no-wait")
    pop_flag(args, "--brief")
    try:
        ctx.bridge.persist["rq_end"] = {"turn": fo.currentTurn(), "q": {el["tech"]: [el["rp_spent"], el["allocation"], el["cost"]] for el in m.research_queue()}}
    except Exception:
        pass
    if args:
        raise CommandError("end-turn takes no arguments besides --no-wait and --brief (got %s); the turn was NOT ended" % " ".join(args))
    ctx.bridge.end_turn()
    if no_wait:
        return {"ok": True, "out": "Turn %d ended. Run `fo wait` to wait for the next turn." % ctx.bridge.turn}
    return {"ok": True, "hold": True, "note": "(turn ended; waiting for next turn)"}


UNDO_HELP = """The game engine can delete only these orders: colonize, invade, annex, scrap. For those the order
simply disappears. For policy adoption / de-adoption, focus changes, fleet moves and stances `fo undo` issues the
opposite order instead (both stay in `fo orders`, the net effect is nothing). Queue changes cannot be undone
automatically - reverse them yourself: `fo production remove <index>`, `fo research remove <TECH>`,
`fo production move`, `fo production quantity`. Fleet split/merge/rename cannot be undone
(merge the fleets again); a new design is removed with `fo design-delete`."""


@command("orders", "orders", "list the orders issued so far this turn (with ids for `undo`)", "Turn flow", long=UNDO_HELP)
def cmd_orders(ctx, args):
    issued = list(fo.issuedOrders())
    if not issued:
        return "No orders issued yet this turn.", []
    tags = order_tags(ctx.bridge)
    lines = ["Orders issued this turn (%d):" % len(issued)]
    data = []
    prev = None
    for oid, desc in issued:
        tag = tags.get(oid)
        text = tag["desc"] if tag else clean(desc)
        note = ""
        if tag and tag.get("cancelled_by") is not None:
            note = "  [cancelled by order %d]" % tag["cancelled_by"]
        elif tag and tag.get("superseded_by") is not None:
            note = "  [replaced by the later order %d - only that one counts]" % tag["superseded_by"]
        data.append({"id": oid, "desc": text, "engine_desc": desc, "cancelled_by": tag.get("cancelled_by") if tag else None, "superseded_by": tag.get("superseded_by") if tag else None})
        base = text.replace(" (follow-up order)", "")
        if prev is not None and prev[0] == base and prev[1] == note and tag and tag.get("argv") == prev[2]:
            # one command, several engine orders (e.g. new fleet + transfer): show them as one line
            lines[-1] = lines[-1].replace("]", ",%d]" % oid, 1)
            continue
        prev = (base, note, tag.get("argv") if tag else None)
        lines.append("  [%d] %s%s" % (oid, base, note))
    lines.append("Undo one with: fo undo <order id>   (what can be undone: fo orders --help)")
    return "\n".join(lines), data


@command("undo", "undo <order id>", "take back an order issued this turn (directly, or by issuing the opposite order)", "Turn flow", mutating=True, long=UNDO_HELP)
def cmd_undo(ctx, args):
    need(args, 1, "undo")
    oid = as_int(args[0])
    if oid is None:
        raise UsageError("order id must be a number (see `fo orders`)")
    known = dict(fo.issuedOrders())
    if oid not in known:
        raise CommandError("no order with id %d this turn (see `fo orders`)" % oid)
    tags = order_tags(ctx.bridge)
    tag = tags.get(oid) or {}
    desc = tag.get("desc") or clean(known[oid])
    if tag.get("cancelled_by") is not None:
        raise CommandError("order %d was already cancelled by order %d" % (oid, tag["cancelled_by"]))
    if tag.get("superseded_by") is not None and tag["superseded_by"] in known:
        raise CommandError("order %d (%s) has no effect any more: your later order %d replaced it. To change what happens, undo order %d (`fo undo %d`) or give a new order."
                           % (oid, desc, tag["superseded_by"], tag["superseded_by"], tag["superseded_by"]))
    if fo.rescindOrder(oid):
        m.ANNEX_ORDERS.pop(oid, None)
        tags.pop(oid, None)
        ctx.record("undo order %d: %s" % (oid, desc), True)
        return "Order %d rescinded: %s" % (oid, desc)
    counter = tag.get("counter")
    if counter:
        before = _order_ids()
        resp = dispatch(ctx.bridge, [str(a) for a in counter], ctx.req)
        new = sorted(_order_ids() - before)
        if new:
            tag["cancelled_by"] = new[-1]
            for n in new:
                if n in tags:
                    tags[n]["desc"] += " (issued by `fo undo %d`)" % oid
                    tags[n]["cancelled_by"] = None
        ctx.record("undo order %d by counter-order `fo %s`" % (oid, " ".join(str(a) for a in counter)), True)
        return ("Order %d (%s) cannot be deleted by the engine, so the opposite order was issued: fo %s\n%s"
                % (oid, desc, " ".join(str(a) for a in counter), resp.get("out", "")))
    ctx.record("undo order %d: %s" % (oid, desc), False)
    argv_ = tag.get("argv") or []
    if len(argv_) > 1 and argv_[1] in ("(auto)", "(route)"):
        key_ = tag.get("key") or ()
        fid_ = key_[1] if len(key_) > 1 and key_[0] == "move" else None
        raise CommandError("order %d (%s) was given by the interface itself (%s), not typed by you. To change it give the fleet your own order%s; "
                           "auto-explore is switched off with `fo explore%s --off`." % (
                               oid, desc, "auto-explore" if argv_[0] == "explore" else "a multi-leg route" if argv_[0] == "move" else "automatic colonisation",
                               " (`fo move %s <system>`)" % fid_ if fid_ else "", " %s" % fid_ if fid_ else " <fleet>"))
    raise CommandError("order %d (%s) cannot be undone automatically.\n%s" % (oid, desc, UNDO_HELP))


# ===================================================================== status
def sitrep_lines(turn=None):
    out = []
    cur_turn = fo.currentTurn()
    for s in fo.sitReps():
        if turn is not None and s["turn"] != turn:
            continue
        if s["template"] in ("RANDOM_BEGINNER_HINT", "SITREP_WELCOME", "CUSTOM_SITREP_INTRODUCTION"):
            continue  # greetings and tips about the graphical client: noise for an agent
        text = clean(s["text"])
        if not text:
            text = "%s %s" % (s["template"], dict(s["vars"]))
        if "BLOCKADED" in s["template"]:
            text = text.replace("by a ERROR blockade", "by a blockade of monsters or other unowned ships")
            text = text.rstrip(".") + ". (A blockade stops a fleet at that system; it may leave only along the starlane it arrived by, until the blockaders are gone or beaten.)"
        if s["template"] == "SITREP_PLANET_ANNEXED" and "ERROR" in text:
            try:
                text = text.replace("by ERROR", "by " + m.owner_label(int(dict(s["vars"]).get("annexer"))))
            except Exception:
                pass
        if s["template"] == "SITREP_SYSTEM_GOT_INCOMING_WARNING" and s["turn"] == cur_turn:
            try:
                text = text.rstrip("!.") + ": " + incoming_text(int(dict(s["vars"]).get("system")))
            except Exception:
                pass
        if s["template"] == "SITREP_POLICY_UNLOCKED":
            try:
                pn_ = dict(s["vars"]).get("policy")
                if pn_ and fo.getEmpire().policyAdopted(pn_):
                    continue  # the engine re-reports an unlock (e.g. a second unlocking source) for a policy that is already adopted
            except Exception:
                pass
        if s["template"] == "SITREP_TECH_RESEARCHED" and s["turn"] == cur_turn:
            try:
                tn = dict(s["vars"]).get("tech")
                rq_end = bridge_persist().get("rq_end") or {}
                if rq_end.get("turn") == cur_turn - 1:
                    q_ = rq_end["q"].get(tn)
                    # only when it was not in the queue at all: queued techs can finish with numbers that differ slightly
                    # from the client's projection (costs change when planets are gained), which is not "free"
                    if q_ is None and rq_end.get("q"):
                        text = text.rstrip(".") + " - it was not in your research queue: granted for free (by a special, a building, an event or a starting rule)."
            except Exception:
                pass
        out.append({"turn": s["turn"], "text": text, "template": s["template"], "label": s["label"], "vars": dict(s["vars"])})
    out.sort(key=lambda d: d["turn"])
    return [d for d in out if turn is not None or d["turn"] <= cur_turn]


def incoming_text(sid):
    """Who is flying to a system (for the engine's bare "enemy ships arrive" report)."""
    u = m.universe()
    parts = []
    armed = False
    for fid in m.visible_foreign_fleet_ids():
        f = u.getFleet(fid)
        if not f or f.systemID == sid or sid not in (f.nextSystemID, f.finalDestinationID):
            continue
        fi = m.fleet_info(fid)
        who = "monster" if f.owner < 0 else "%s (%s)" % (m.owner_label(f.owner), m.diplo_status(f.owner))
        dmg = fi.get("damage_per_bout", 0)
        ftr = any(s_["fighters"]["capacity"] for s_ in fi.get("ships", []))
        if dmg > 0 or ftr:
            armed = True
            parts.append("%s fleet %s, ARMED (%d ship%s, %s dmg/bout%s, %s HP)" % (who, m.ref(fid), fi["n_ships"], "" if fi["n_ships"] == 1 else "s", fnum(dmg), " + fighters" if ftr else "", fnum(fi.get("structure", 0))))
        else:
            parts.append("%s fleet %s, unarmed (%d ship%s, %s)" % (who, m.ref(fid), fi["n_ships"], "" if fi["n_ships"] == 1 else "s", fi.get("role", "?")))
    if not parts:
        return "the fleets are not visible to you right now (see `fo system %d`)" % sid
    return "; ".join(parts[:5]) + (" and %d more" % (len(parts) - 5) if len(parts) > 5 else "") + (". `fo simulate %d` estimates the fight" % sid if armed else ". No armed ship among them: no danger")


def collapse_events(reps):
    """Status view of the turn's reports: four or more reports of the same kind at the same place (ships damaged in
    one battle, a fleet's ships arriving) become one line; `fo events` keeps listing every report."""
    groups, order = {}, []
    for r in reps:
        v = r.get("vars") or {}
        key = (r["template"], v.get("system"), v.get("planet")) if (v.get("system") is not None or v.get("planet") is not None) else (id(r),)
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(r["text"])
    out = []
    for key in order:
        texts = groups[key]
        if len(texts) < 4:
            out.extend(texts)
            continue
        head = texts[0].split(": ", 1)[0] + ": " if (": " in texts[0] and all(t.startswith(texts[0].split(": ", 1)[0] + ": ") for t in texts)) else ""
        rest = [t[len(head):] for t in texts]
        out.append("%s%d reports of the same kind - %s ... and %d more like it (`fo events` lists all)" % (head, len(texts), "; ".join(x.rstrip(".") for x in rest[:2]), len(texts) - 2))
    return out


def combat_summaries(turn):
    """Combats reported at the start of player turn `turn` (they were fought while turn-1 was processed)."""
    out = []
    try:
        logs = fo.combatLogs(turn - 1)
    except Exception:
        return out
    u = m.universe()
    # only combats this empire took part in or was told about (the server hands out every log)
    me = m.my_id()
    told = set()
    try:
        for srep in fo.sitReps():
            v = dict(srep["vars"]).get("combat")
            if v is not None:
                told.add(int(v))
    except Exception:
        pass
    for log in logs:
        if me not in list(log["empires"]) and log["id"] not in told:
            continue
        events = list(log["events"])
        attacks = [e for e in events if e["type"] == "attack"]
        dmg_by_owner = {}
        for e in attacks:
            dmg_by_owner[e["attacker_owner"]] = dmg_by_owner.get(e["attacker_owner"], 0.0) + e["damage"]
        fire = len(set(e.get("bout", 0) for e in attacks))
        bouts = max([e.get("bout", 0) for e in events if "bout" in e] or [0])
        bouts = max(bouts, sum(1 for e in events if e["type"] in ("bout", "bout_begin")))
        out.append(
            {
                "id": log["id"],
                "turn": log["turn"],
                "system": log["system"],
                "empires": list(log["empires"]),
                "objects": list(log["objects"]),
                "destroyed": list(log["destroyed"]),
                "damaged": list(log["damaged"]),
                "bouts": bouts,
                "bouts_with_fire": fire,
                "n_attacks": len(attacks),
                "damage_by_owner": {int(k): round(v, 1) for k, v in dmg_by_owner.items()},
                # ships and planets only: [health after the combat (0 = destroyed), maximum]; fleets, systems and fighters are left out
                "participants": {int(k): (round(max(v[0], 0.0), 1), round(v[1], 1)) for k, v in dict(log["participants"]).items()
                                 if int(k) >= 0 and obj_kind(int(k)) in ("ship", "planet")},
            }
        )
    return out


def describe_obj(oid):
    """Short description of an object for combat reports (works for destroyed objects too)."""
    u = m.universe()
    o = u.getObject(oid)
    if not o:
        return "object %d" % oid
    owner = m.owner_label(o.owner)
    return "%s [%d] (%s)" % (o.name or "?", oid, owner)


def attention_items(ctx):
    items = []
    e = m.me()
    u = m.universe()
    res = m.resources()
    if res["pp"] - res["pp_spent"] > 0.05:
        wl_ = pp_waste_lines()
        items.append(
            "PRODUCTION: %s of %s PP are unspent and will be wasted%s"
            % (fnum(res["pp"] - res["pp_spent"], 2), fnum(res["pp"], 2),
               (": " + " | ".join(x.strip() for x in wl_)) if wl_ else ". Queue more items (`fo production options`).")
        )
    if res["rp"] - res["rp_spent"] > 0.05:
        items.append(
            "RESEARCH: %s of %s RP are unspent and will be wasted. Queue more techs (`fo research available`)."
            % (fnum(res["rp"] - res["rp_spent"], 2), fnum(res["rp"], 2))
        )
    elif len(list(e.researchQueue)) < 3:
        items.append("RESEARCH: only %d tech(s) in the research queue." % len(list(e.researchQueue)))
    ip_next = res.get("ip_next_stockpile", res["ip_stockpile"] + res["ip_production"])
    if res["ip_stockpile"] < 0 or ip_next < 0:
        items.append(
            "INFLUENCE: stockpile %s IP, expected next turn %s IP (income %+.2f/turn). A NEGATIVE stockpile lowers stability on all your planets, more the deeper it goes. "
            "Raise income now: influence focus on a planet (`fo focus <planet>` shows the effect), de-adopt a policy (`fo policies`), or build fewer ships/colonies (each raises upkeep)."
            % (fnum(res["ip_stockpile"], 2), fnum(ip_next, 2), res["ip_production"])
        )
    elif res["ip_production"] < -0.005:
        left = int(res["ip_stockpile"] / -res["ip_production"])
        if left <= 40:
            items.append(
                "INFLUENCE: income is negative (%+.2f IP/turn); the stockpile of %s IP lasts about %d more turn%s. Every colony (and outpost, less) adds influence upkeep each turn; policies cost their adoption price once, but some (e.g. Bureaucracy, Centralization) also reduce planets' influence while adopted - `fo planet <capital>` lists the influence lines. "
                "`fo focus <planet>` shows what an influence focus would give." % (res["ip_production"], fnum(res["ip_stockpile"], 2), left, "" if left == 1 else "s")
            )
    try:
        empty = {k: v for k, v in m.map_items(e.emptyPolicySlots) if v > 0}
    except Exception:
        empty = {}
    if empty:
        left = res["ip_stockpile"] - res["ip_spending_this_turn"]
        adopted_now = set(e.adoptedPolicies)
        can = []
        for name in e.availablePolicies:
            pol = fo.getPolicy(name)
            if not pol or name in adopted_now or empty.get(pol.category, 0) <= 0 or pol.adoptionCost() > left:
                continue
            if hasattr(e, "policyPrereqsAndExclusionsOK") and not e.policyPrereqsAndExclusionsOK(name):
                continue
            can.append((pol.adoptionCost(), name))
        if can:
            can.sort()
            items.append("POLICIES: free slots: %s; %d policies are adoptable with your %s IP, e.g. %s (`fo policies`)."
                         % (", ".join("%s x%d" % (k.replace("_CATEGORY", "").lower(), v) for k, v in empty.items()), len(can), fnum(left, 1),
                            ", ".join("%s %s IP" % (n, fnum(c)) for c, n in can[:3])))
    # idle fleets
    idle = []
    colony_idle = []
    for fid in m.my_fleet_ids():
        f = u.getFleet(fid)
        if f.systemID >= 0 and (f.finalDestinationID < 0 or f.finalDestinationID == f.systemID):
            info = m.fleet_info(fid)
            pending = [s for s in info["ships"] if s["ordered_colonize"] >= 0 or s["ordered_invade"] >= 0 or s["ordered_scrapped"]]
            if pending:
                continue
            if "outpost" in info["role"] or "colony" in info["role"]:
                colony_idle.append(info)
            elif f.speed <= 0 and info.get("damage_per_bout", 0) <= 0:
                continue  # immobile base hull (e.g. a detection Comsat): it cannot be given orders anyway
            else:
                idle.append(info)
    sg_ = supply_groups()
    try:
        in_any = set().union(*sg_) if sg_ else set()
        cut = [pid_ for pid_ in m.my_planet_ids() if u.getPlanet(pid_) and u.getPlanet(pid_).systemID not in in_any]
        if cut and sg_:
            items.append("OUT OF SUPPLY: planet(s) %s are outside your supply network: they share no PP with the rest, lose stability for not being connected to the capital, "
                         "and ships there get no fuel or repair. Usually an enemy's stronger supply range or a blockade took the system; raise supply range (techs, outposts nearby) "
                         "or clear the enemy. `fo galaxy` shows who supplies it." % ", ".join(m.ref(x) for x in cut[:6]))
    except Exception:
        pass
    if len(sg_) > 1:
        items.append("SUPPLY SPLIT: %d of your systems (%s) are cut off from the capital's supply group and share no PP with it; items queued there get almost no PP. See `fo empire`."
                     % (sum(len(g) for g in sg_[1:]), ", ".join(m.ref(x) for g in sg_[1:] for x in sorted(g))[:200]))
    held = set(ctx.bridge.persist.get("held") or []) | set(ctx.bridge.persist.get("explore") or [])
    for info in colony_idle:
        if info["id"] in held:
            continue
        kind = "OUTPOST SHIP" if "outpost" in info["role"] and "colony" not in info["role"] else "COLONY SHIP"
        items.append("%s waiting: fleet %s (%s) at %s. See `fo targets`; `fo hold %d` silences this." % (kind, m.ref(info["id"]), info["role"], m.ref(info["system"]), info["id"]))
    idle = [i for i in idle if i["id"] not in held]
    if idle:
        shown = ", ".join("%s(%s) at %s" % (m.ref(i["id"]), i["role"], m.ref(i["system"])) for i in idle[:16])
        more = " and %d more (ids: %s)" % (len(idle) - 16, ",".join(str(i["id"]) for i in idle[16:])) if len(idle) > 16 else ""
        items.append("STATIONARY FLEETS without orders: %s%s. (Parked on purpose? `fo hold <fleet>[,<fleet>]` silences this.)" % (shown, more))
    # unstable planets
    for pid in m.my_planet_ids():
        p = u.getPlanet(pid)
        if p.speciesName and m.cur(p, M.population) > 0:
            hap = m.cur(p, M.happiness)
            thap = m.proj(p, M.targetHappiness)
            if thap < 5:
                items.append(
                    "STABILITY: planet %s has stability %s and its TARGET is only %s; below 5 many bonuses are lost, at or below 0 it may rebel. See `fo planet %d` (what contributes) and `fo guide stability`."
                    % (m.ref(pid), fnum(hap), fnum(thap), pid)
                )
            elif hap <= 0 and thap - hap < 3:
                items.append("STABILITY: planet %s has stability %s (target %s). See `fo planet %d`." % (m.ref(pid), fnum(hap), fnum(thap), pid))
    # my aggressive fleets parked next to natives: a (pointless) combat every turn, which blocks repair
    try:
        seen_sys = set()
        for fid in m.my_fleet_ids():
            f = u.getFleet(fid)
            if not f or f.systemID < 0 or f.systemID in seen_sys or not f.hasArmedShips or not str(f.aggression).endswith("AGGRESSIVE"):
                continue
            if f.finalDestinationID >= 0 and f.finalDestinationID != f.systemID:
                continue
            seen_sys.add(f.systemID)
            nat = [r_ for r_ in combat_triggers(f.systemID) if "native planet" in r_]
            if nat:
                items.append("STANCE: at %s %s. A combat every turn means no repair for the ships involved." % (m.ref(f.systemID), nat[0]))
    except Exception:
        pass
    # threats: armed foreign fleets in or next to my systems
    mine = set(my_system_ids())
    near = set(mine)
    for sid in mine:
        near.update(m.system_neighbors(sid).keys())
    my_fleet_at = {}
    for fid_ in m.my_fleet_ids():
        f_ = u.getFleet(fid_)
        if not f_:
            continue
        for s_ in (f_.systemID, f_.finalDestinationID):
            if s_ is not None and s_ >= 0:
                my_fleet_at.setdefault(s_, set()).add(fid_)
    near.update(my_fleet_at.keys())
    groups = {}
    final_of = {}
    for fid in m.visible_foreign_fleet_ids():
        f = u.getFleet(fid)
        where = f.systemID if f.systemID >= 0 else f.nextSystemID
        if f.systemID < 0 and f.finalDestinationID in near and where not in near:
            where = f.finalDestinationID
        if f.systemID < 0:
            final_of[fid] = f.finalDestinationID
        if where in near:
            info = m.fleet_info(fid)
            if info["damage_per_bout"] <= 0:
                continue
            status = m.diplo_status(f.owner) if f.owner >= 0 else "monster" if info["has_monsters"] else "unowned"
            if status in ("peace", "allied"):
                continue
            g = groups.setdefault((where, f.owner if f.owner >= 0 else status, f.systemID >= 0), {"ids": [], "ships": 0, "dmg": 0.0, "hp": 0.0})
            g["ids"].append(fid)
            g["ships"] += info["n_ships"]
            g["dmg"] += info["damage_per_bout"]
            g["hp"] += info["structure"]
    # one line per system and owner, own systems first, strongest first
    for (where, owner, there), g in sorted(groups.items(), key=lambda kv: (kv[0][0] not in mine, -kv[1]["dmg"])):
        who = m.owner_label(owner) if isinstance(owner, int) else owner
        if len(g["ids"]) == 1:
            what = "armed %s fleet %s (%d ship%s, dmg/bout %s, HP %s)" % (who, m.ref(g["ids"][0]), g["ships"], "" if g["ships"] == 1 else "s", fnum(g["dmg"]), fnum(g["hp"]))
        else:
            what = "%d armed %s fleets %s (%d ships, together dmg/bout %s, HP %s)" % (len(g["ids"]), who, ",".join("[%d]" % x for x in sorted(g["ids"])[:8]) + ("..." if len(g["ids"]) > 8 else ""),
                                                                                    g["ships"], fnum(g["dmg"]), fnum(g["hp"]))
        extra_ = ""
        if not there:
            fin_ = set(final_of.get(x_, -1) for x_ in g["ids"])
            if fin_ == {where}:
                extra_ = ", stopping there"
            elif where not in fin_:
                extra_ = ", passing through (final destination %s)" % ", ".join(m.ref(x_) if x_ >= 0 else "unknown" for x_ in sorted(fin_))
        own_ = sorted(my_fleet_at.get(where, set()))
        if own_:
            extra_ += "; YOUR fleet(s) %s %s there" % (",".join("[%d]" % x_ for x_ in own_[:6]), "are/will be")
        loc_ = " (YOUR system)" if where in mine else (" (next to your territory)" if where not in my_fleet_at or any(where in m.system_neighbors(x_) for x_ in mine) else "")
        items.append("THREAT: %s %s %s%s%s. (`fo simulate %d` estimates a fight there)" % (what, "in" if there else "heading to", m.ref(where), loc_, extra_, where))
    # opportunities: planets that can be annexed right now, troop ships sitting next to a planet they could take
    try:
        stock_free = res["ip_stockpile"] - res.get("ip_spending_this_turn", 0.0)
        ordered_annex = set(m.ANNEX_ORDERS.values()) if isinstance(m.ANNEX_ORDERS, dict) else set()
        for pid in u.planetIDs:
            pl = u.getPlanet(pid)
            if not pl or pl.ownedBy(m.my_id()) or not pl.speciesName or m.visibility(pid) not in ("partial", "full"):
                continue
            if pid in ordered_annex or not fo.canAnnex(pid):
                continue
            cost = fo.annexationCost(pid)
            if 0 <= cost <= stock_free + 0.001:
                items.append("ANNEX: planet %s (%s, pop %s) can be annexed NOW for %s IP (you have %s IP uncommitted): `fo annex %d`."
                             % (m.ref(pid), pl.speciesName.replace("SP_", ""), fnum(m.cur(pl, M.population)), fnum(cost, 1), fnum(stock_free, 1), pid))
    except Exception:
        pass
    try:
        by_sys = {}
        by_fleets = {}
        for fid in m.my_fleet_ids():
            f = u.getFleet(fid)
            if f.systemID < 0 or (f.finalDestinationID >= 0 and f.finalDestinationID != f.systemID):
                continue
            tr = sum(u.getShip(x).troopCapacity for x in f.shipIDs if u.getShip(x) and not getattr(u.getShip(x), "orderedInvadePlanet", -1) >= 0)
            if tr > 0:
                by_sys[f.systemID] = by_sys.get(f.systemID, 0.0) + tr
                by_fleets.setdefault(f.systemID, []).append(fid)
        for sid, tr in by_sys.items():
            for pid in u.getSystem(sid).planetIDs:
                pl = u.getPlanet(pid)
                if not pl or pl.ownedBy(m.my_id()) or m.visibility(pid) not in ("partial", "full"):
                    continue
                if pl.unowned and not pl.speciesName:
                    continue
                if not pl.unowned and m.diplo_status(pl.owner) in ("peace", "allied"):
                    continue
                if m.cur(pl, M.shield) > 0:
                    continue
                need_tr = m.cur(pl, M.troops)
                if tr > need_tr:
                    fl_ = ",".join(str(x_) for x_ in sorted(by_fleets.get(sid, [])))
                    items.append("INVADE: your troop ships at %s carry %s troops and are not ordered to land; planet %s has shield 0 and %s troops - `fo invade %s %d` would take it this turn."
                                 % (m.ref(sid), fnum(tr, 1), m.ref(pid), fnum(need_tr, 1), fl_, pid))
    except Exception:
        pass
    pending = [r for r in ctx.bridge.inbox if r["kind"] == "diplomatic_message" and r["turn"] >= fo.currentTurn() - 1 and r.get("to_empire") == m.my_id() and "noMessage" not in r["type"]]
    for r in pending:
        st_ = m.diplo_status(r["from_empire"])
        if ("peace" in r["type"].lower() and st_ in ("peace", "allied")) or ("allies" in r["type"].lower() and st_ == "allied") or r["turn"] < fo.currentTurn():
            continue  # already answered, or lapsed with the end of its turn
        how_ = "accept-peace" if "peace" in r["type"].lower() else ("accept-alliance" if "allies" in r["type"].lower() else None)
        items.append("DIPLOMACY: %s sent you: %s%s (`fo diplomacy`)." % (m.owner_label(r["from_empire"]), r["type"],
                                                                         (" - answer this turn with `fo diplomacy %s %d` or `fo diplomacy reject %d`" % (how_, r["from_empire"], r["from_empire"])) if how_ else ""))
    seen_props = set()
    for r in ctx.bridge.persist.get("proposals") or []:
        if r["turn"] == fo.currentTurn() - 1 and (r["empire"], "peace" in r["type"].lower()) not in seen_props:
            seen_props.add((r["empire"], "peace" in r["type"].lower()))
            st = m.diplo_status(r["empire"])
            want = "peace" if "peace" in r["type"].lower() else "allied"
            if st == want or (want == "peace" and st == "allied"):
                items.append("DIPLOMACY: %s ACCEPTED your %s proposal - you are now at %s." % (m.owner_label(r["empire"]), want, st))
            else:
                items.append("DIPLOMACY: your %s proposal to %s was NOT accepted (status still: %s). Proposals expire after one turn; AI empires answer only by their status change." % ("peace" if want == "peace" else "alliance", m.owner_label(r["empire"]), st))
    # production about to run dry
    pq_ = [el for el in m.production_queue() if not el.get("removed") and not el["paused"]]
    if pq_ and res["pp"] - res["pp_spent"] <= 0.05:
        last = max((el["turns_left"] if el["turns_left"] is not None and el["turns_left"] >= 0 else 99) for el in pq_)
        if last <= 2:
            items.append("PRODUCTION: everything in the queue finishes within %d turn(s); queue more now or PP will be wasted after that (`fo production options`)." % last)
    muted = ctx.bridge.persist.get("muted") or {}
    turn = fo.currentTurn()
    items = [it for it in items if muted.get(it.split(":")[0].split(" ")[0], -1) < turn]
    return items


@command(
    "status",
    "status [--brief]",
    "overview of the current turn: resources, queues, events, things needing attention",
    "Turn flow",
    aliases=("s",),
)
def cmd_status(ctx, args):
    orig_argv = list((ctx.req.get("orig") or {}).get("argv") or [])
    brief = pop_flag(args, "--brief") or "--brief" in orig_argv
    maybe_auto_explore(ctx.bridge)
    e = m.me()
    u = m.universe()
    turn = fo.currentTurn()
    res = m.resources()
    cap = e.capitalID
    species = my_species()
    lines = []
    lines.append(
        "=== TURN %d === Empire: %s [empire %d], player %s | capital: %s in %s"
        % (turn, e.name, e.empireID, fo.playerName(), m.ref(cap), m.ref(capital_system()))
    )
    if e.eliminated:
        lines.append("!!! YOUR EMPIRE HAS BEEN ELIMINATED. The game is over for you.")
    if e.won:
        lines.append("!!! YOUR EMPIRE HAS WON THE GAME.")
    lines.append(
        "Resources: industry %s PP/turn (allocated %s) | research %s RP/turn (allocated %s) | influence: stockpile %s IP, income %+.2f/turn%s"
        % (
            fnum(res["pp"], 2),
            fnum(res["pp_spent"], 2),
            fnum(res["rp"], 2),
            fnum(res["rp_spent"], 2),
            fnum(res["ip_stockpile"], 2),
            res["ip_production"],
            ", spending %s this turn => %s next turn" % (fnum(res["ip_spending_this_turn"], 2), fnum(res["ip_next_stockpile"], 2)) if res["ip_spending_this_turn"] else "",
        )
    )
    my_planets = m.my_planet_ids()
    n_pop = sum(1 for pid in my_planets if u.getPlanet(pid).speciesName)
    my_fleets = m.my_fleet_ids()
    n_ships = sum(u.getFleet(fid).numShips for fid in my_fleets)
    lines.append(
        "Holdings: %d planets (%d populated, %d outposts) in %d systems | population %s | %d ships in %d fleets | species: %s"
        % (
            len(my_planets),
            n_pop,
            len(my_planets) - n_pop,
            len(my_system_ids()),
            fnum(res["population"]),
            n_ships,
            len(my_fleets),
            ", ".join("%s x%d" % (k, v) for k, v in species.items()) or "none",
        )
    )
    # queues
    rq = m.research_queue()
    pq = m.production_queue()
    if brief:
        nxt_r = "%s (%s)" % (rq[0]["tech"], eta_text(rq[0]["turns_left"])) if rq else "EMPTY"
        pq_live = [el for el in pq if not el.get("removed")]
        nxt_p = ("; ".join("%s%s %s" % (el["name"], " [design %s]" % el["design_id"] if el["type"] == "BT_SHIP" else "", prod_eta_short(el)) for el in pq_live[:3]) + ("; ... (+%d more)" % (len(pq_live) - 3) if len(pq_live) > 3 else "")) if pq_live else "EMPTY"
        lines.append("Research queue: %d techs, next: %s | Production queue: %d item%s: %s" % (len(rq), nxt_r, len(pq_live), "" if len(pq_live) == 1 else "s", nxt_p))
    else:
        lines.append("")
        lines.append("Research queue (%d):" % len(rq) + ("" if rq else " EMPTY"))
        for el in rq[:5]:
            lines.append(
                "  %s - %s RP/turn, %s%% done, %s"
                % (named(el["tech"]), fnum(el["allocation"], 2), fnum(100 * el["progress"]), eta_text(el["turns_left"]))
            )
        if len(rq) > 5:
            lines.append("  ... %d more (`fo research`)" % (len(rq) - 5))
        lines.append("Production queue (%d):" % len(pq) + ("" if pq else " EMPTY"))
        for el in pq[:6]:
            lines.append("  " + prod_item_text(el))
        if len(pq) > 6:
            lines.append("  ... %d more (`fo production`)" % (len(pq) - 6))
        adopted = list(e.adoptedPolicies)
        lines.append("Policies adopted: " + (", ".join(named(p) for p in adopted) if adopted else "none"))
    # fleets under way
    moving = []
    for fid in my_fleets:
        f = u.getFleet(fid)
        if f.finalDestinationID >= 0 and f.finalDestinationID != f.systemID:
            fi = m.fleet_info(fid)
            moving.append((fi.get("eta") if fi.get("eta") is not None else 999, "%s (%s%s) -> %s%s" % (m.ref(fid), fi["role"], ", auto-explore" if fid in (ctx.bridge.persist.get("explore") or []) else "", m.ref(fi["dest"]), ", ETA %d turn%s" % (fi["eta"], "" if fi["eta"] == 1 else "s") if fi.get("eta") is not None else ", ETA unknown (no fuel / no route?)")))
    expl = set(ctx.bridge.persist.get("explore") or [])
    if moving:
        moving.sort()
        lines.append("Fleets under way (%d): " % len(moving) + "; ".join(x[1] for x in moving[:10]) + (" ... (`fo fleets`)" if len(moving) > 10 else ""))
    en = ctx.bridge.persist.get("explore_notes") or {}
    wps_ = ctx.bridge.persist.get("waypoints") or {}
    if wps_:
        lines.append("Multi-leg routes: " + "; ".join("[%s] -> %s (final %s)" % (k_, m.ref(v_[0]), m.ref(v_[-1])) for k_, v_ in list(wps_.items())[:8]))
    ac_ = ctx.bridge.persist.get("auto_colonize") or {}
    if ac_:
        lines.append("Will settle on arrival: " + "; ".join("ship [%s] -> %s" % (k_, m.ref(v_)) for k_, v_ in list(ac_.items())[:8]))
    if expl or (en.get("turn") == turn and en.get("lines")):
        if expl:
            lines.append("Auto-explore: %d fleet%s%s" % (len(expl), "" if len(expl) == 1 else "s", (" (" + ", ".join("[%d]" % x for x in sorted(expl)) + ")") if expl else ""))
        if en.get("turn") == turn:
            lines += ["  ! " + n_ for n_ in en.get("lines", [])]
    # events
    lines.append("")
    reps = sitrep_lines(turn)
    lines.append("Events this turn (%d):" % len(reps) + ("" if reps else " none"))
    shown = collapse_events(reps)
    for text in shown[:40]:
        lines.append("  - " + text)
    if len(shown) > 40:
        lines.append("  ... %d more (`fo events`)" % (len(shown) - 40))
    combats = combat_summaries(turn)
    for c in combats:
        lines.append("  * COMBAT at %s: %s (`fo combat %d`)" % (m.ref(c["system"]), combat_oneline(c), c["id"]))
    for line in invasion_results() + scrap_results() + troop_watch():
        lines.append("  * " + line)
    msgs = []
    for r in ctx.bridge.inbox:
        if r["kind"] == "chat" and r["turn"] >= turn - 1 and not r.get("own") and r.get("from_empire") != m.my_id() and r.setdefault("_shown_turn", turn) == turn:
            msgs.append(r)
    for r in msgs[-8:]:
        lines.append("  > chat from %s (turn %d): %s" % (r.get("from_name", r["from_player"]), r["turn"], chat_text(r["text"])))
    # attention
    att = attention_items(ctx)
    lines.append("")
    lines.append("Needs attention (%d):" % len(att) + ("" if att else " nothing"))
    for a in att:
        lines.append("  ! " + a)
    # diplomacy line
    others = [d for d in m.empires() if not d["is_me"]]
    if others:
        lines.append("")
        lines.append(
            "Other empires: "
            + "; ".join("%s [empire %d]: %s%s" % (d["name"], d["id"], d["status"], " (eliminated)" if d["eliminated"] else "") for d in others)
        )
    notes = ctx.bridge.persist.get("notes") or []
    if notes:
        lines.append("")
        lines.append("Your notes (%d): `fo notes`" % len(notes))
    under_way = []
    for fid in my_fleets:
        f_ = u.getFleet(fid)
        if f_ and f_.finalDestinationID >= 0 and f_.finalDestinationID != f_.systemID:
            under_way.append({"fleet": fid, "name": f_.name, "dest": f_.finalDestinationID, "next": f_.nextSystemID, "eta": m.fleet_eta(f_), "role": m.fleet_info(fid).get("role")})
    data = {
        "turn": turn,
        "empire": {"id": e.empireID, "name": e.name, "player": fo.playerName(), "capital": cap, "capital_system": capital_system()},
        "resources": res,
        "holdings": {"planets": len(my_planets), "populated": n_pop, "outposts": len(my_planets) - n_pop, "systems": len(my_system_ids()),
                     "ships": n_ships, "fleets": len(my_fleets), "species": dict(species)},
        "research_queue": rq,
        "production_queue": [el for el in pq if not el.get("removed")],
        "policies": list(e.adoptedPolicies),
        "fleets_under_way": under_way,
        "auto_explore": {"fleets": sorted(expl), "notes": list(en.get("lines", [])) if en.get("turn") == turn else []},
        "auto_colonize": {str(k_): v_ for k_, v_ in ac_.items()},
        "routes": {str(k_): list(v_) for k_, v_ in wps_.items()},
        "events": reps,
        "combats": combats,
        "results": invasion_results() + scrap_results(),
        "chat": [{"from": r.get("from_name", r["from_player"]), "turn": r["turn"], "text": chat_text(r["text"])} for r in msgs[-8:]],
        "attention": att,
        "other_empires": [{"id": d["id"], "name": d["name"], "status": d["status"], "eliminated": d["eliminated"]} for d in others],
        "notes": len(notes),
    }
    return "\n".join(lines), data


def eta_text(turns):
    if turns is None or turns < 0:
        return "no progress (not funded)"
    return "%d turn%s left" % (turns, "" if turns == 1 else "s")


def prod_eta_short(el):
    """ETA of a production item for one-line summaries; for multi-unit items the next delivery and the whole item."""
    nx = el.get("next_unit_turns")
    if el["remaining"] > 1 and nx is not None and nx >= 0 and el["turns_left"] is not None and el["turns_left"] >= 0 and nx != el["turns_left"]:
        return "x%d: next unit in %d turn%s, all in %d" % (el["remaining"], nx, "" if nx == 1 else "s", el["turns_left"])
    return eta_text(el["turns_left"])


def prod_item_text(el):
    if el["type"] == "BT_SHIP":
        d = fo.getShipDesign(el["design_id"])
        what = "ship %s (design %d)" % (d.name if d else el["name"], el["design_id"])
    elif el["type"] == "BT_BUILDING":
        what = "building %s" % named(el["name"])
        try:
            if not el.get("removed") and el["name"] not in list(m.me().availableBuildingTypes):
                # e.g. an item that came with an annexed / captured planet
                what += " [CANNOT BE BUILT BY YOU: this building type is not unlocked for your empire - it will never get PP; remove it with `fo production remove %d`]" % el["index"]
        except Exception:
            pass
    else:
        what = "%s %s" % (el["type"], el["name"])
    n, block = el["remaining"], el["blocksize"]
    qty = ""
    if block > 1:
        qty = " x%d in parallel" % block + (" (%d such batches)" % n if n > 1 else "")
    elif n > 1:
        qty = " x%d one after another" % n
    cost = ""
    if el.get("cost") is not None:
        cost = " (cost %s PP%s, min %s turns%s)" % (fnum(el["cost"]), " each" if (n > 1 or block > 1) else "", el["min_turns"], " each" if n > 1 else "")
    if el.get("removed"):
        return "#%d %s%s at %s - REMOVED (disappears at end of turn)" % (el["index"], what, qty, m.ref(el["location"]))
    done = "%s%% done" % fnum(100 * el["progress"])
    if n > 1:
        done = "current unit %s%% done" % fnum(100 * el["progress"])
    eta = eta_text(el["turns_left"])
    if n > 1 and el["turns_left"] is not None and el["turns_left"] >= 0:
        eta = "all finished in %d turn%s" % (el["turns_left"], "" if el["turns_left"] == 1 else "s")
        nx = el.get("next_unit_turns")
        if nx is not None and nx >= 0:
            eta = "next unit in %d turn%s, " % (nx, "" if nx == 1 else "s") + eta
    iso = ""
    try:
        lp = m.universe().getPlanet(el["location"])
        if lp and isolated_note(lp.systemID):
            grp = next(g for g in supply_groups()[1:] if lp.systemID in g)
            iso = " [ISOLATED SUPPLY GROUP: only the %s PP made in that group can be spent on it - see `fo system %d`]" % (fnum(group_pp(grp), 2), lp.systemID)
    except Exception:
        pass
    blocked = ""
    try:
        if el["type"] == "BT_BUILDING" and el["allocation"] <= 0 and not el["paused"]:
            bt_ = fo.getBuildingType(el["name"])
            if bt_ and not bt_.canBeProduced(m.my_id(), el["location"]):
                blocked = (" [WAITING: the location requirement of this building is not met right now, so it gets no PP - usually it waits for another building on the "
                           "same planet (e.g. a drydock needs a finished shipyard) or for the planet's population/stability; `fo building-type %s`]" % el["name"])
    except Exception:
        pass
    return "#%d %s%s at %s - %s PP/turn, %s, %s%s%s%s%s" % (el["index"], what, qty, m.ref(el["location"]), fnum(el["allocation"], 2), done, eta, cost, " PAUSED (`fo production resume %d`)" % el["index"] if el["paused"] else "", iso, blocked)


def combat_oneline(c):
    parties = ", ".join(m.owner_label(e) if e >= 0 else "monsters/unowned" for e in c["empires"])
    lost = {}
    u = m.universe()
    for oid in c["destroyed"]:
        o = u.getObject(oid)
        owner = o.owner if o else -1
        lost[owner] = lost.get(owner, 0) + 1
    lost_txt = ", ".join("%s lost %d" % (m.owner_label(k) if k >= 0 else "monsters/unowned", v) for k, v in lost.items()) or "nothing destroyed"
    dmg = {int(k): v for k, v in (c.get("damage_by_owner") or {}).items()}  # keys are strings in saved snapshots
    dmg_txt = ", ".join("%s dealt %s" % (m.owner_label(k) if k >= 0 else "monsters/unowned", fnum(v)) for k, v in sorted(dmg.items()))
    return "%s; shots fired in %d bout(s) of up to %s; %s%s" % (parties, c.get("bouts_with_fire", c["bouts"]), fnum(rule_value("RULE_NUM_COMBAT_ROUNDS", 4)), lost_txt, "; damage: " + dmg_txt if dmg_txt else "")


@command("events", "events [--turn N] [--last K]", "situation reports (sitreps) of this or an earlier turn", "Turn flow",
         long="--turn N: events reported at the start of turn N. --last K: the last K turns including the current one.")
def cmd_events(ctx, args):
    turn = pop_opt(args, "--turn", None, int)
    last = pop_opt(args, "--last", None, int)
    cur_turn = fo.currentTurn()
    if last:
        turns = range(max(1, cur_turn - last + 1), cur_turn + 1)
    else:
        turns = [turn if turn is not None else cur_turn]
    lines = []
    data = []
    for tn in turns:
        if tn == cur_turn:
            reps = sitrep_lines(tn)
            combats = combat_summaries(tn)
        else:
            snap = load_snapshot(ctx.bridge, tn)
            if snap is None:
                lines.append("Turn %d: no record." % tn)
                continue
            reps = snap.get("events", [])
            combats = snap.get("combats", [])
        lines.append("Turn %d: %d event(s)" % (tn, len(reps)))
        for r in reps:
            lines.append("  - " + r["text"])
        for c in combats:
            lines.append("  * COMBAT at %s: %s (`fo combat %d`)" % (m.ref(c["system"]), combat_oneline(c), c["id"]))
        data.append({"turn": tn, "events": reps, "combats": combats})
    return "\n".join(lines), data


def load_snapshot(bridge, turn):
    path = os.path.join(bridge.turn_dir, "turn_%04d.json" % turn)
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return None


@command("combats", "combats [--turn N]", "list combats of this (or a given) turn", "Turn flow")
def cmd_combats(ctx, args):
    turn = pop_opt(args, "--turn", fo.currentTurn(), int)
    cs = combat_summaries(turn)
    if not cs:
        return "No combats involving or seen by you were reported at the start of turn %d (i.e. fought between turn %d and %d)." % (turn, turn - 1, turn), []
    lines = ["Combats reported at the start of turn %d (fought after the orders of turn %d):" % (turn, turn - 1)]
    for c in cs:
        lines.append("  Combat %d at %s: %s" % (c["id"], m.ref(c["system"]), combat_oneline(c)))
    lines.append("Details: fo combat <id>   (add --full for every shot)")
    return "\n".join(lines), cs


@command("combat", "combat <combat id> [--full]", "detailed report of one combat: participants, damage, losses", "Turn flow")
def cmd_combat(ctx, args):
    full = pop_flag(args, "--full")
    need(args, 1, "combat")
    cid = as_int(args[0])
    logs = [l for l in fo.combatLogs(-1) if l["id"] == cid]
    if logs and m.my_id() not in list(logs[0]["empires"]):
        told = set()
        for srep in fo.sitReps():
            v = dict(srep["vars"]).get("combat")
            if v is not None:
                told.add(int(v))
        if cid not in told:
            logs = []
    if not logs:
        raise CommandError("no combat with id %s is known to you (see `fo combats`)" % args[0])
    log = logs[0]
    u = m.universe()
    events = list(log["events"])
    destroyed = set(log["destroyed"])
    lines = ["Combat %d at %s, fought after the orders of turn %d (reported at the start of turn %d)" % (cid, m.ref(log["system"]), log["turn"], log["turn"] + 1)]
    cdata = {"id": cid, "system": log["system"], "turn": log["turn"]}
    parts = dict(log["participants"])
    dealt, taken, shots, hits = {}, {}, {}, {}
    fighters = {}  # owner -> {"launched": n, "dealt": dmg, "shots": n}
    obj_owner = {}
    n_bouts = 0
    for ev in events:
        if ev["type"] == "attack":
            dealt[ev["attacker"]] = dealt.get(ev["attacker"], 0.0) + ev["damage"]
            taken[ev["target"]] = taken.get(ev["target"], 0.0) + ev["damage"]
            shots[ev["attacker"]] = shots.get(ev["attacker"], 0) + 1
            hits[ev["target"]] = hits.get(ev["target"], 0) + 1
            obj_owner[ev["attacker"]] = ev.get("attacker_owner", -1)
            obj_owner[ev["target"]] = ev.get("target_owner", -1)
            n_bouts = max(n_bouts, ev.get("bout", 0))
            if ev["attacker"] < 0:  # fighters have temporary negative ids
                fz = fighters.setdefault(ev.get("attacker_owner", -1), {"launched": 0, "dealt": 0.0, "shots": 0})
                fz["dealt"] += ev["damage"]
                fz["shots"] += 1
        elif ev["type"] == "fighter_launch":
            o = u.getObject(ev["launched_from"])
            fz = fighters.setdefault(o.owner if o else -1, {"launched": 0, "dealt": 0.0, "shots": 0})
            if ev["number"] > 0:  # negative numbers are fighters recovered after the fight
                fz["launched"] += ev["number"]
    by_owner = {}
    for oid in log["objects"]:
        if oid < 0:
            continue
        o = u.getObject(oid)
        kind = obj_kind(oid)
        if kind not in ("ship", "planet"):
            continue
        involved = oid in dealt or oid in taken or oid in destroyed
        if kind == "planet" and not involved:
            continue  # bystander planet
        own = o.owner if o else -1
        if own < 0 and obj_owner.get(oid, -1) >= 0:
            own = obj_owner[oid]  # planets seen only vaguely have no known owner; the combat log knows it
        by_owner.setdefault(own, []).append(oid)
    for owner in fighters:
        by_owner.setdefault(owner, [])
    side_tot = {}
    for owner, oids in sorted(by_owner.items()):
        lines.append("")
        lines.append("Side: %s" % (m.owner_label(owner) if owner >= 0 else "unowned (monsters / natives)"))
        rows = []
        cdata.setdefault("objects", [])
        tot = side_tot.setdefault(owner, {"dealt": 0.0, "taken": 0.0, "ships": 0, "lost": 0})
        for oid in oids:
            o = u.getObject(oid)
            hp = parts.get(oid)
            kind = obj_kind(oid)
            design = ""
            if kind == "ship":
                sh = u.getShip(oid)
                try:
                    design = sh.design.name if sh and sh.design else ""
                except Exception:
                    design = ""
                tot["ships"] += 1
                tot["lost"] += 1 if oid in destroyed else 0
            tot["dealt"] += dealt.get(oid, 0.0)
            tot["taken"] += taken.get(oid, 0.0)
            if oid in destroyed:
                state = "DESTROYED"
            elif hp:
                state = "%s %s%s after combat" % ("HP" if kind == "ship" else "defence+shield+infrastructure", fnum(max(hp[0], 0)),
                                                  "/" + fnum(hp[1]) if hp[1] >= hp[0] else "")
            else:
                state = ""
            cdata["objects"].append({"id": oid, "name": (o.name if o else "") or None, "owner": owner, "kind": kind, "design": design, "destroyed": oid in destroyed,
                                     "hp_after": round(max(hp[0], 0), 2) if hp else None, "max_hp": round(hp[1], 2) if hp else None,
                                     "damage_dealt": round(dealt.get(oid, 0.0), 2), "shots": shots.get(oid, 0), "damage_taken": round(taken.get(oid, 0.0), 2), "hits_taken": hits.get(oid, 0)})
            rows.append(
                [
                    "%s [%d]" % (((o.name if o else "") or "(name not known)"), oid),
                    kind + (" " + design if design else ""),
                    state,
                    "dealt %s in %d shots" % (fnum(dealt.get(oid, 0)), shots.get(oid, 0)),
                    "took %s in %d hits" % (fnum(taken.get(oid, 0)), hits.get(oid, 0)),
                ]
            )
        fz = fighters.get(owner)
        if fz:
            tot["dealt"] += fz["dealt"]
            rows.append(["fighters", "launched %d" % fz["launched"], "", "dealt %s in %d shots" % (fnum(fz["dealt"]), fz["shots"]), ""])
        lines.append(table(rows, indent="  "))
    lines.append("")
    n_fire = len(set(ev.get("bout", 0) for ev in events if ev["type"] == "attack"))
    n_bouts = max(n_bouts, sum(1 for ev in events if ev["type"] in ("bout", "bout_begin")))
    lines.append("Totals (shots were fired in %d bout(s); a combat has up to %s bouts and stops early when nobody is left who can shoot):"
                 % (n_fire, fnum(rule_value("RULE_NUM_COMBAT_ROUNDS", 4))))
    for owner, tot in sorted(side_tot.items()):
        lines.append(
            "  %s: dealt %s damage, took %s; ships %d, destroyed %d"
            % (m.owner_label(owner) if owner >= 0 else "unowned (monsters / natives)", fnum(tot["dealt"]), fnum(tot["taken"]), tot["ships"], tot["lost"])
        )
    lines.append("(damage stays until repaired: `fo fleet <id>` shows pending repairs; most ships must return to one of your drydocks; planets regenerate defence and shields)")
    if full:
        lines.append("")
        lines.append("Event log:")
        bout_no_ = 0
        for ev in events:
            if ev["type"] == "attack":
                lines.append(
                    "  bout %d: %s -> %s with %s: power %s vs shield %s = %s damage"
                    % (
                        ev["bout"],
                        describe_obj(ev["attacker"]),
                        describe_obj(ev["target"]),
                        uname(ev["weapon"]) if ev["weapon"] else "?",
                        fnum(ev["power"]),
                        fnum(ev["shield"]),
                        fnum(ev["damage"]),
                    )
                )
            elif ev["type"] == "incapacitated":
                lines.append("  bout %d: %s destroyed/incapacitated" % (ev["bout"], describe_obj(ev["object"])))
            elif ev["type"] == "bout":
                if not any(e2["type"] == "bout_begin" for e2 in events):
                    bout_no_ += 1
                    lines.append("  --- bout %d ---" % bout_no_)
            elif ev["type"] == "bout_begin":
                lines.append("  --- bout %d ---" % ev["bout"])
            elif ev["type"] == "fighter_launch":
                if ev["number"] >= 0:
                    lines.append("  bout %d: %s launched %d fighters" % (ev["bout"], describe_obj(ev["launched_from"]), ev["number"]))
                else:
                    lines.append("  after combat: %s recovered %d fighters" % (describe_obj(ev["launched_from"]), -ev["number"]))
            else:
                txt = clean(ev.get("text") or "")
                if txt:
                    lines.append("  " + txt.replace("\n", " "))
    else:
        lines.append("")
        lines.append("Add --full for the shot-by-shot event log.")
    # same meaning as in the replay files: bouts = bouts the combat lasted, bouts_with_fire = bouts in which a shot was fired
    cdata["bouts"] = max(n_bouts, n_fire)
    cdata["bouts_with_fire"] = n_fire
    cdata["sides"] = [{"owner": owner, "damage_dealt": round(tot["dealt"], 2), "damage_taken": round(tot["taken"], 2), "ships": tot["ships"], "ships_destroyed": tot["lost"]}
                      for owner, tot in sorted(side_tot.items())]
    return "\n".join(lines), cdata


def obj_kind(oid):
    u = m.universe()
    if u.getShip(oid):
        return "ship"
    if u.getPlanet(oid):
        return "planet"
    if u.getFleet(oid):
        return "fleet"
    if u.getBuilding(oid):
        return "building"
    if u.getSystem(oid):
        return "system"
    return "object"


# ===================================================================== empire
@command("empire", "empire", "detailed numbers of your empire (resources, meters, supply, techs)", "Empire")
def cmd_empire(ctx, args):
    e = m.me()
    res = m.resources()
    lines = ["Empire %s [empire %d], player %s" % (e.name, e.empireID, fo.playerName())]
    lines.append("  capital: %s in %s" % (m.ref(e.capitalID), m.ref(capital_system())))
    lines.append("  industry: %s PP/turn, allocated %s; PP stockpile (imperial projects) %s" % (fnum(res["pp"], 2), fnum(res["pp_spent"], 2), fnum(res["pp_stockpile"], 2)))
    lines.append("  research: %s RP/turn, allocated %s" % (fnum(res["rp"], 2), fnum(res["rp_spent"], 2)))
    lines.append(
        "  influence: stockpile %s IP; income %+.2f IP/turn (sum of planets' influence; every colony costs upkeep); one-time spending this turn %s (policy adoption %s, annexation %s) => expected stockpile next turn %s"
        % (fnum(res["ip_stockpile"], 2), res["ip_production"], fnum(res["ip_spending_this_turn"], 2), fnum(res["ip_adoption_this_turn"], 2), fnum(res["ip_annex_this_turn"], 2), fnum(res["ip_next_stockpile"], 2))
    )
    lines.append("  population: %s on %d planets" % (fnum(res["population"]), len(m.my_planet_ids())))
    ntech = sum(1 for tn in fo.techs() if e.techResearched(tn))
    lines.append("  techs researched: %d of %d" % (ntech, len(list(fo.techs()))))
    sup = m.supplied_systems()
    lines.append("  supply range covers %d systems: %s" % (len(sup), ", ".join(m.ref(s) for s in sorted(sup)[:40]) + (" ..." if len(sup) > 40 else "")))
    sg = supply_groups()
    if len(sg) > 1:
        lines.append("  SUPPLY IS SPLIT into %d groups that do not share production (PP made in one group cannot be spent in another):" % len(sg))
        for i_, g_ in enumerate(sg):
            pp_ = group_pp(g_)
            lines.append("    %s: %s - %s PP available" % ("capital group" if i_ == 0 else "isolated group %d" % i_, ", ".join(m.ref(x) for x in sorted(g_)), fnum(pp_, 2) if pp_ is not None else "?"))
        lines.append("    Connect groups by extending supply range across the gap (outposts on the way, supply techs).")
    meters = []
    for name in ("METER_DETECTION_STRENGTH", "MILITARY_STRENGTH", "METER_STEALTH"):
        try:
            mt = e.getMeter(name)
            if mt:
                meters.append("%s %s" % (name, fnum(mt.current)))
        except Exception:
            pass
    if meters:
        lines.append("  empire meters: " + ", ".join(meters))
        lines.append("  (detection strength: you only see objects whose stealth is below it)")
    mvals = {}
    for name in ("METER_DETECTION_STRENGTH", "MILITARY_STRENGTH", "METER_STEALTH"):
        try:
            mvals[name] = e.getMeter(name).current
        except Exception:
            pass
    return "\n".join(lines), {
        "id": e.empireID, "name": e.name, "player": fo.playerName(), "capital": e.capitalID, "capital_system": capital_system(),
        "resources": res, "planets": list(m.my_planet_ids()), "techs_researched": ntech, "techs_total": len(list(fo.techs())),
        "supplied_systems": sorted(sup), "supply_groups": [{"systems": sorted(g_), "pp": group_pp(g_)} for g_ in sg],
        "meters": mvals, "policies": list(e.adoptedPolicies), "species": dict(my_species()),
    }


@command("empires", "empires", "all empires: diplomatic status, known planets and fleets, statistics", "Empire")
def cmd_empires(ctx, args):
    u = m.universe()
    rows = []
    data = []
    planets_by, ships_by = {}, {}
    for pid in u.planetIDs:
        p = u.getPlanet(pid)
        if p and p.owner >= 0:
            planets_by[p.owner] = planets_by.get(p.owner, 0) + 1
    for fid in u.fleetIDs:
        f = u.getFleet(fid)
        if f and f.owner >= 0 and not m.is_destroyed(fid):
            ships_by[f.owner] = ships_by.get(f.owner, 0) + f.numShips
    stats = empire_stats()
    for d in m.empires():
        cap = u.getPlanet(d["capital"]) if d["capital"] >= 0 else None
        row = [
            "%s [empire %d]" % (d["name"], d["id"]),
            "YOU" if d["is_me"] else d["status"],
            "eliminated" if d["eliminated"] else "",
            m.ref(cap.systemID) if cap else "unknown",
            planets_by.get(d["id"], 0),
            ships_by.get(d["id"], 0),
        ]
        for sname in STAT_SHOWN:
            row.append(fnum(stats.get(sname, {}).get(d["id"], float("nan"))) if d["id"] in stats.get(sname, {}) else "?")
        rows.append(row)
        d = dict(d)
        d["known_planets"] = planets_by.get(d["id"], 0)
        d["known_ships"] = ships_by.get(d["id"], 0)
        data.append(d)
    header = ["empire", "relation", "", "capital system", "known planets", "known ships"] + [s.replace("_", " ").lower() for s in STAT_SHOWN]
    out = table(rows, header)
    out += "\n(known planets/ships = what you have detected; statistics columns are public empire statistics as recorded when the previous turn was processed, so they lag `fo status` / `fo empire` by one turn (also for your own empire); military strength = damage x structure of the whole fleet, it grows with the square of fleet size)"
    others = [d for d in m.empires() if not d["is_me"] and not d["eliminated"]]
    pairs = []
    for i_, a_ in enumerate(others):
        for b_ in others[i_ + 1:]:
            try:
                st_ = m.enum_name(fo.getDiplomaticStatus(a_["id"], b_["id"]))
            except Exception:
                continue
            pairs.append({"empire1": a_["id"], "empire2": b_["id"], "status": st_})
    if pairs:
        not_war = ["%s - %s: %s" % (m.empire_name(x["empire1"]), m.empire_name(x["empire2"]), x["status"]) for x in pairs if x["status"] != "war"]
        out += "\nRelations among the other empires: " + ("; ".join(not_war) + "; all other pairs: war" if not_war else "all at war with each other")
        for d in data:
            d["relations"] = {str(x["empire2"] if x["empire1"] == d["id"] else x["empire1"]): x["status"] for x in pairs if d["id"] in (x["empire1"], x["empire2"])}
    return out, data


STAT_SHOWN = ["PLANET_COUNT", "SHIP_COUNT", "PP_OUTPUT", "RP_OUTPUT", "MILITARY_STRENGTH_STAT"]


def stat_records():
    """{stat name: {empire id: {turn: value}}} as plain dicts."""
    out = {}
    for stat_name, by_emp in m.map_items(m.universe().statRecords()):
        out[str(stat_name)] = {int(eid): {int(tn): float(v) for tn, v in m.map_items(turns)} for eid, turns in m.map_items(by_emp)}
    return out


def empire_stats():
    """Latest value of each public statistic per empire: {stat: {empire_id: value}}."""
    out = {}
    try:
        for stat_name, by_emp in stat_records().items():
            vals = {}
            for eid, turns in by_emp.items():
                if turns:
                    vals[int(eid)] = turns[max(turns)]
            out[stat_name] = vals
    except Exception:
        pass
    return out


SCORE_FORMULA = "10 x populated planets + 3 x outposts + 2 x PP output + 1 x RP output (an eliminated empire scores 0)"


def score_of(stats, eid):
    pl = stats.get("PLANET_COUNT", {}).get(eid)
    if pl is None:
        return None
    col = stats.get("COLONIES_COUNT", {}).get(eid, 0) or 0
    if pl <= 0:
        return 0.0
    return 10 * col + 3 * max(0, pl - col) + 2 * (stats.get("PP_OUTPUT", {}).get(eid, 0) or 0) + (stats.get("RP_OUTPUT", {}).get(eid, 0) or 0)


@command("score", "score", "game score of every empire from the public statistics", "Empire",
         long="Score = " + SCORE_FORMULA + ". Statistics are recorded when a turn is processed, so the score lags one turn.")
def cmd_score(ctx, args):
    stats = empire_stats()
    rows, data = [], []
    for d in m.empires():
        sc = score_of(stats, d["id"])
        col = stats.get("COLONIES_COUNT", {}).get(d["id"])
        pl = stats.get("PLANET_COUNT", {}).get(d["id"])
        rows.append((-(sc if sc is not None else -1), ["%s [empire %d]%s" % (d["name"], d["id"], " (YOU)" if d["is_me"] else ""), fnum(sc, 1) if sc is not None else "?",
                     fnum(col) if col is not None else "?", fnum(pl - col) if pl is not None and col is not None else "?",
                     fnum(stats.get("PP_OUTPUT", {}).get(d["id"])), fnum(stats.get("RP_OUTPUT", {}).get(d["id"]))]))
        data.append({"empire": d["id"], "name": d["name"], "me": d["is_me"], "score": sc})
    rows.sort(key=lambda r: r[0])
    out = table([r[1] for r in rows], ["empire", "score", "populated", "outposts", "PP", "RP"])
    out += "\nScore = %s. From public statistics recorded when the previous turn was processed (one turn behind)." % SCORE_FORMULA
    return out, data


@command("stats", "stats [STAT]", "public statistics of all empires (list, or history of one statistic)", "Empire")
def cmd_stats(ctx, args):
    recs = stat_records()
    names = sorted(recs)
    if not args:
        stats = empire_stats()
        emps = m.empires()
        rows = []
        for n in names:
            rows.append([n] + [fnum(stats[n].get(d["id"])) if d["id"] in stats[n] else "?" for d in emps])
        return table(rows, ["statistic"] + ["%s%s" % (d["name"], " (YOU)" if d["is_me"] else "") for d in emps]), stats
    name = resolve_key(args[0], names, "statistic")
    by_emp = recs[name]
    emps = m.empires()
    turns = sorted({tn for eid in by_emp for tn in by_emp[eid]})
    step = max(1, len(turns) // 25)
    rows = []
    for tn in turns[::step] + ([turns[-1]] if turns and (len(turns) - 1) % step else []):
        rows.append([tn] + [fnum(by_emp[d["id"]][tn]) if d["id"] in by_emp and tn in by_emp[d["id"]] else "" for d in emps])
    out = table(rows, ["turn"] + [d["name"] for d in emps])
    if name == "MILITARY_STRENGTH_STAT":
        out += "\n(MILITARY_STRENGTH_STAT is the game's own rating: (total damage all ships of the empire can deal in one battle) x (their total structure, plus a bonus for shields). It therefore grows with the SQUARE of fleet size - twice the fleet = four times the number. Use it only to compare empires.)"
    if len(turns) > len(rows):
        out += "\n(every %d. turn shown; --json has all turns)" % step
    return out, {"stat": name, "by_empire": {str(eid): {str(tn): v for tn, v in sorted(by_emp[eid].items())} for eid in by_emp}}


# ===================================================================== galaxy
def supply_groups():
    """Groups of systems of your supply network that share resources (PP): list of sets, the capital's group first.
    Systems can be in your fleet-supply range and still be cut off from the capital's group."""
    try:
        groups = [set(int(x) for x in g) for g in m.me().resourceSupplyGroups]
    except Exception:
        return []
    cap = capital_system()
    groups.sort(key=lambda g: (cap not in g, -len(g)))
    return groups


def group_pp(group):
    """PP available to a supply group this turn (None if unknown)."""
    try:
        u = m.universe()
        for planets, pp in m.map_dict(m.me().planetsWithAvailablePP).items():
            for pid in planets:
                pl = u.getPlanet(pid)
                if pl and pl.systemID in group:
                    return pp
        return 0.0
    except Exception:
        return None


def pp_waste_lines():
    """Explain where unspent PP is: per group of planets that share PP (engine planetsWithWastedPP)."""
    out = []
    try:
        u = m.universe()
        e = m.me()
        avail_raw = m.map_items(e.planetsWithAvailablePP)
        alloc = dict((frozenset(int(x) for x in k), v) for k, v in m.map_items(e.planetsWithAllocatedPP))
        avail = {}
        wasted = {}
        for k, v in avail_raw:
            fk = frozenset(int(x) for x in k)
            avail[fk] = v
            wasted[fk] = v - alloc.get(fk, 0.0)
        groups = supply_groups()
        cap_g = groups[0] if groups else set()
        q = m.production_queue()
        for planets, w in wasted.items():
            if w < 0.05:
                continue
            pids = [int(x) for x in planets]
            sids = set(u.getPlanet(x).systemID for x in pids if u.getPlanet(x))
            av = avail.get(planets, None)
            names = ", ".join(m.ref(x) for x in pids[:6]) + (" ..." if len(pids) > 6 else "")
            items_here = [el for el in q if el.get("location") is not None and u.getPlanet(el["location"]) and u.getPlanet(el["location"]).systemID in sids]
            if sids & cap_g:
                why = ("the capital's group: queued items here cannot absorb more (each item may take at most cost/min-turns per turn, items beyond the "
                       "projects in progress need more PP) - queue more items or more units")
            else:
                outside = not any(sids & g for g in groups)
                why = ("an ISOLATED group (%s), so its PP can only be spent on items located at these planets; %s"
                       % ("its system is outside your supply network, so the planet forms a group of its own" if outside else "not connected to the capital's supply group",
                          ("the item(s) queued here (%s) cannot absorb more per turn (each item takes at most cost/min-turns per turn): queue another item here, "
                           "or reconnect the group to the capital's supply" % ", ".join("#%d %s" % (el["index"], el["name"]) for el in items_here[:3])) if items_here else
                          "nothing is queued here: queue something at one of these planets, or reconnect the group (supply range techs, an outpost in between)"))
            out.append("  %s PP unspent in the group of %s (that group has %s PP): %s." % (fnum(w, 2), names, fnum(av, 2) if av is not None else "?", why))
    except Exception:
        pass
    return out


def isolated_note(sid):
    """Text if system sid is in a supply group of yours that is NOT connected to the capital's group, else ''."""
    groups = supply_groups()
    if len(groups) < 2 or sid in groups[0]:
        return ""
    grp = next((g for g in groups[1:] if sid in g), None)
    if grp is None:
        return ""
    pp = group_pp(grp)
    return ("SEPARATE SUPPLY GROUP (%s): not connected to your capital's group, so it shares no production with it - only the %s PP made inside this group can be spent here. "
            "Connect it by extending supply range over the gap between the groups (outpost on the way, supply techs such as CON_ORBITAL_CON)."
            % (", ".join(m.ref(x) for x in sorted(grp)), fnum(pp, 2) if pp is not None else "?"))


def i_am_present(sid):
    """True if one of my fleets or planets is in the system right now (so I have current detection there)."""
    u = m.universe()
    s = u.getSystem(sid)
    if not s:
        return False
    me = m.my_id()
    for fid in s.fleetIDs:
        f = u.getFleet(fid)
        if f and f.ownedBy(me) and not m.is_destroyed(fid):
            return True
    for pid in s.planetIDs:
        p = u.getPlanet(pid)
        if p and p.ownedBy(me):
            return True
    return False


def combat_planets():
    """Planets whose owner you learnt from combat (a planet that shoots, or is shot, reveals its owner even if it was
    never scanned): {planet id (str): {"owner", "turn", "dmg" per bout}}. Updated once per turn, kept in the save."""
    try:
        p = bridge_persist()
    except Exception:
        return {}
    d = p.setdefault("combat_planets", {})
    turn = fo.currentTurn()
    if p.get("combat_planets_turn") == turn:
        return d
    first = not p.get("combat_planets_turn")
    p["combat_planets_turn"] = turn
    me = m.my_id()
    try:
        logs = list(fo.combatLogs(-1))
    except Exception:
        return d
    for log in logs:
        if not first and log["turn"] < turn - 2:
            continue
        dealt, bouts = {}, {}
        owners = {}
        for ev in log["events"]:
            if ev["type"] != "attack":
                continue
            for oid, own in ((ev["attacker"], ev.get("attacker_owner", -1)), (ev["target"], ev.get("target_owner", -1))):
                if own is not None and own >= 0 and own != me and obj_kind(oid) == "planet":
                    owners[oid] = own
            if ev["attacker"] in owners:
                dealt[ev["attacker"]] = dealt.get(ev["attacker"], 0.0) + ev["damage"]
                bouts.setdefault(ev["attacker"], set()).add(ev["bout"])
        for oid, own in owners.items():
            rec = d.get(str(oid))
            per_bout = round(dealt.get(oid, 0.0) / max(1, len(bouts.get(oid, ()))), 1)
            if rec is None or log["turn"] >= rec["turn"]:
                d[str(oid)] = {"owner": own, "turn": log["turn"], "dmg": max(per_bout, rec["dmg"] if rec and rec["owner"] == own else 0)}
    return d


def combat_owner(pid):
    """(owner empire id, turn) of a planet as learnt from combat, if the universe data still shows it as unowned."""
    rec = combat_planets().get(str(pid))
    if not rec:
        return None
    pl = m.universe().getPlanet(pid)
    if pl and not pl.unowned:
        return None
    if m.partial_seen_turn(pid) > rec["turn"]:
        return None  # scanned after the combat: what the scan shows is newer
    return rec


def inbound_threats(sids):
    """Visible armed hostile fleets (not yet there) whose next or final destination is one of `sids`.
    Returns {sid: [(fid, text), ...]}."""
    u = m.universe()
    want = set(sids)
    out = {}
    for fid in m.visible_foreign_fleet_ids():
        f = u.getFleet(fid)
        if not f or f.empty:
            continue
        dests = [x for x in (f.finalDestinationID, f.nextSystemID) if x is not None and x >= 0 and x != f.systemID]
        hit = [x for x in dests if x in want]
        if not hit:
            continue
        if f.owner >= 0 and m.diplo_status(f.owner) in ("peace", "allied"):
            continue
        info = m.fleet_info(fid)
        if info.get("damage_per_bout", 0) <= 0:
            continue
        eta = m.fleet_eta(f) if f.finalDestinationID == hit[0] else None
        who = "monster" if f.owner < 0 else m.owner_label(f.owner)
        stop = "stops there" if f.finalDestinationID == hit[0] else "passes through (its final destination is %s)" % (
            m.ref(f.finalDestinationID) if f.finalDestinationID >= 0 else "unknown")
        txt = "%s fleet %s (%d ship%s, %s dmg/bout, %s HP) is heading there, %s%s" % (
            who, m.ref(fid), info["n_ships"], "" if info["n_ships"] == 1 else "s", fnum(info["damage_per_bout"]), fnum(info["structure"]),
            stop, ", arriving in about %d turn(s)" % eta if eta else "")
        out.setdefault(hit[0], []).append((fid, txt))
    return out


def system_threats(sid):
    """Known armed presence at a system that would shoot at my ships: monsters, fleets and planets of empires at war."""
    u = m.universe()
    s = u.getSystem(sid)
    out = []
    if not s:
        return out
    turn = fo.currentTurn()
    me = m.my_id()
    present = i_am_present(sid)
    for fid in s.fleetIDs:
        if m.is_destroyed(fid):
            continue
        f = u.getFleet(fid)
        if not f or f.empty or f.ownedBy(me):
            continue
        if f.owner >= 0 and m.diplo_status(f.owner) in ("peace", "allied"):
            continue
        fi = m.fleet_info(fid)
        dmg = fi.get("damage_per_bout", 0)
        fighters = sum(s_["fighters"]["capacity"] * s_["fighters"]["damage"] for s_ in fi.get("ships", []))
        if dmg <= 0 and fighters <= 0:
            continue
        seen = fi["last_seen"]
        stale = seen < turn
        if stale and present:
            continue  # I am there now and do not see it: it left or was destroyed (or is cloaked)
        who = "monster" if f.owner < 0 else m.owner_label(f.owner)
        stance = fi["aggression"].replace("FLEET_", "").lower()
        text = "%s fleet %s (%d ship%s, %s dmg/bout%s, %s HP, %s%s)" % (
            who, m.ref(fid), fi["n_ships"], "" if fi["n_ships"] == 1 else "s", fnum(dmg),
            " + fighters" if fighters > 0 else "", fnum(fi.get("structure", 0)), stance,
            ", last seen turn %d" % seen if stale else "")
        out.append({"kind": "monster" if f.owner < 0 else "fleet", "id": fid, "owner": f.owner, "damage": dmg, "hp": fi.get("structure", 0),
                    "stance": stance, "stale": stale, "seen": seen, "text": text})
    for pid in s.planetIDs:
        pl = u.getPlanet(pid)
        if not pl or pl.ownedBy(me):
            continue
        if pl.unowned:
            rec = combat_owner(pid)
            if rec and m.diplo_status(rec["owner"]) not in ("peace", "allied"):
                text = "%s planet %s (owner known from the combat of turn %d, where it dealt %s dmg/bout; never scanned, defence unknown)" % (
                    m.owner_label(rec["owner"]), m.ref(pid), rec["turn"], fnum(rec["dmg"]))
                out.append({"kind": "planet", "id": pid, "owner": rec["owner"], "damage": rec["dmg"], "hp": 0, "stance": "planet", "stale": True, "seen": rec["turn"], "text": text})
            continue
        if m.diplo_status(pl.owner) in ("peace", "allied"):
            continue
        d_now, d_max = m.cur(pl, M.defense), m.cur(pl, M.maxDefense)
        s_now, s_max = m.cur(pl, M.shield), m.cur(pl, M.maxShield)
        if max(d_now, d_max) <= 0:
            continue
        seen = m.partial_seen_turn(pid)
        # a planet shoots with its CURRENT defence; it regrows toward the maximum when it is left alone
        when = "now" if seen >= turn else "on turn %d" % seen
        text = "%s planet %s (defence %s %s%s, shield %s %s%s%s)" % (
            m.owner_label(pl.owner), m.ref(pid), fnum(d_now), when, (" - max %s" % fnum(d_max)) if d_max > d_now + 0.05 else "",
            fnum(s_now), when, (" - max %s" % fnum(s_max)) if s_max > s_now + 0.05 else "",
            "; not seen since turn %d, so probably regrown toward the max" % seen if seen < turn and (d_max > d_now + 0.05 or s_max > s_now + 0.05) else
            (", last seen turn %d" % seen if seen < turn else ""))
        out.append({"kind": "planet", "id": pid, "owner": pl.owner, "damage": d_now, "max_damage": d_max, "hp": d_now + s_now, "stance": "planet", "stale": seen < turn, "seen": seen, "text": text})
    out.sort(key=lambda d: -d["damage"])
    return out


def foreign_fleets_summary(sid):
    """Short description of the foreign fleets known at a system, for the galaxy table."""
    u = m.universe()
    s = u.getSystem(sid)
    turn = fo.currentTurn()
    present = i_am_present(sid)
    groups = {}
    for fid in s.fleetIDs:
        if m.is_destroyed(fid):
            continue
        f = u.getFleet(fid)
        if not f or f.empty or f.ownedBy(m.my_id()):
            continue
        fi = m.fleet_info(fid)
        stale = fi["last_seen"] < turn
        if stale and present:
            continue
        who = "monster" if f.owner < 0 else "E%d" % f.owner
        g = groups.setdefault(who, {"n": 0, "dmg": 0.0, "hp": 0.0, "seen": turn})
        g["n"] += fi["n_ships"]
        g["dmg"] += fi.get("damage_per_bout", 0)
        g["hp"] += fi.get("structure", 0)
        g["seen"] = min(g["seen"], fi["last_seen"])
    parts = []
    for who, g in sorted(groups.items()):
        parts.append("%s x%d %s%s" % (who, g["n"], "dmg %s hp %s" % (fnum(g["dmg"]), fnum(g["hp"])) if g["dmg"] > 0 else "unarmed",
                                      " (seen t%d)" % g["seen"] if g["seen"] < turn else ""))
    return ", ".join(parts)


def system_owner_tags(sid):
    u = m.universe()
    s = u.getSystem(sid)
    owners = {}
    natives = 0
    for pid in s.planetIDs:
        p = u.getPlanet(pid)
        if not p:
            continue
        if p.owner >= 0:
            owners[p.owner] = owners.get(p.owner, 0) + 1
        elif combat_owner(pid):
            owners[combat_owner(pid)["owner"]] = owners.get(combat_owner(pid)["owner"], 0) + 1
        elif p.speciesName:
            natives += 1
    tags = ["%s x%d" % (m.owner_label(k), v) for k, v in owners.items()]
    if natives:
        tags.append("natives x%d" % natives)
    return tags


@command(
    "galaxy",
    "galaxy [--near SYSTEM] [--jumps N] [--unexplored] [--all] [--fields]",
    "list known star systems with positions, starlanes, owners and supply",
    "Galaxy",
    aliases=("systems", "map"),
    long="""Without options lists systems within 6 jumps of your capital. --near/--jumps select another centre/radius,
--all lists every known system, --unexplored only systems you have not explored yet.
Columns: jumps = starlane jumps from your capital (empty = no known route); supply = "me" if in your supply network (fleets resupply there,
planets there can be reached by your production; "me(isolated)" = yours but cut off from the capital's supply group, see `fo empire`),
or the empire(s) whose supply range covers it if known;
lanes = neighbouring system ids (distance in uu). A "field" column appears for systems that lie inside a field
(nebula, void rift, ion storm...): fields change the speed, stealth or detection of ships inside them and drift slowly.
--fields lists only the known fields with position, radius, effect and the systems they cover.""",
)
def cmd_galaxy(ctx, args):
    u = m.universe()
    near = pop_opt(args, "--near", None)
    jumps = pop_opt(args, "--jumps", None, int)
    unexplored = pop_flag(args, "--unexplored")
    show_all = pop_flag(args, "--all")
    if pop_flag(args, "--fields"):
        return fields_listing()
    centre = capital_system()
    if near is not None:
        centre = resolve(near, "system")[1]
    if jumps is None:
        jumps = 6
    mine = m.supplied_systems()
    sgroups = supply_groups()
    other_supply = {}
    for d in m.empires():
        if d["is_me"]:
            continue
        for sid in m.supplied_systems(d["id"]):
            other_supply.setdefault(sid, []).append(d["id"])
    rows = []
    data = []
    no_route = 0
    for sid in u.systemIDs:
        s = u.getSystem(sid)
        if not s:
            continue
        j = None
        if centre >= 0:
            try:
                j = u.jumpDistance(centre, sid)
            except Exception:
                j = None
            if j is not None and (j < 0 or j > 100000):
                j = None  # no known starlane route
        if j is None:
            no_route += 1
        if not show_all and not unexplored and (j is None or j > jumps):
            continue
        explored = bool(m.me().hasExploredSystem(sid))
        if unexplored and explored:
            continue
        nb = m.system_neighbors(sid)
        sup = ("me" if (len(sgroups) < 2 or sid in sgroups[0]) else "me(isolated)") if sid in mine else ",".join("E%d" % e for e in other_supply.get(sid, []))
        fleets_here = [fid for fid in s.fleetIDs if not m.is_destroyed(fid)]
        mine_f = sum(1 for fid in fleets_here if u.getFleet(fid) and u.getFleet(fid).ownedBy(m.my_id()))
        foreign_txt = foreign_fleets_summary(sid)
        flds = m.fields_at(s.x, s.y)
        rows.append(
            (
                j if j is not None else 999,
                [
                    "%s [%d]" % (s.name or "?", sid),
                    "" if j is None else j,
                    "(%d,%d)" % (s.x, s.y),
                    m.enum_name(s.starType),
                    "yes" if explored else "NO",
                    len(s.planetIDs),
                    ", ".join(system_owner_tags(sid)),
                    sup,
                    ", ".join(x for x in ("mine x%d" % mine_f if mine_f else "", foreign_txt) if x),
                    " ".join("%d(%s)" % (k, fnum(v, 0)) for k, v in sorted(nb.items())),
                    ", ".join(f_["name"] for f_ in flds),
                ],
            )
        )
        data.append({"id": sid, "name": s.name, "jumps": j, "x": s.x, "y": s.y, "star": m.enum_name(s.starType), "explored": explored, "planets": list(s.planetIDs), "supply": sup, "lanes": nb,
                     "owners": system_owner_tags(sid), "my_fleets": mine_f, "foreign_fleets": foreign_txt, "fields": [f_["id"] for f_ in flds]})
    rows.sort(key=lambda r: (r[0], r[1][0]))
    header = ["system", "jumps", "pos", "star", "explored", "planets", "owners", "supply", "fleets", "lanes to: id(dist)", "field"]
    if not any(r[1][-1] for r in rows):
        header = header[:-1]
        for r in rows:
            r[1].pop()
    out = table([r[1] for r in rows], header)
    total = len(list(u.systemIDs))
    out += "\n%d systems listed (of %d known). Details: fo system <id>" % (len(rows), total)
    if len(rows) < total and not show_all:
        hidden = []
        if not unexplored and total - len(rows) - no_route > 0:
            hidden.append("%d are farther than %d jumps" % (total - len(rows) - no_route, jumps))
        if no_route and not unexplored:
            hidden.append("%d have no known starlane route yet" % no_route)
        if hidden:
            out += "\nNot listed: " + "; ".join(hidden) + " (use --all or --jumps N)."
    out += "\nfleets column: monster / E<empire id> x<ships> with total damage per bout and HP; 'seen tN' = remembered from turn N, may have moved."
    if m.fields():
        out += "\n%d field(s) known (they change ship speed / stealth / detection inside them): fo galaxy --fields" % len(m.fields())
    return out, data


def fields_listing():
    u = m.universe()
    fl = m.fields()
    if not fl:
        return "No fields (nebulae, storms, rifts) are known.", {"fields": []}
    rows, data = [], []
    for f_ in fl:
        covered = []
        for sid in u.systemIDs:
            s_ = u.getSystem(sid)
            if s_ and math.hypot(s_.x - f_["x"], s_.y - f_["y"]) <= f_["effect_radius"]:
                covered.append(sid)
        mine = [fid for fid in m.my_fleet_ids() if u.getFleet(fid) and math.hypot(u.getFleet(fid).x - f_["x"], u.getFleet(fid).y - f_["y"]) <= f_["effect_radius"]]
        rows.append(["%s [%d]" % (f_["name"], f_["id"]), "(%d,%d)" % (f_["x"], f_["y"]), fnum(f_["effect_radius"], 0), f_["effect"],
                     ", ".join(m.ref(x_) for x_ in covered) or "-", ", ".join(m.ref(x_) for x_ in mine) or "-"])
        data.append(dict(f_, systems=covered, my_fleets=mine))
    out = table(rows, ["field", "centre", "effect radius", "effect on what is inside", "systems inside now", "your fleets inside"])
    out += ("\nA ship is affected while it is within the effect radius of the centre (in a system or on a lane). Fields drift a little every turn and grow or shrink; "
            "ETAs of `fo move` / `fo path` count them as they lie now. `fo pedia <FLD_...>` has the description.")
    return out, {"fields": data}


@command("system", "system <system>", "details of a star system: planets, fleets, starlanes, supply", "Galaxy", aliases=("sys",))
def cmd_system(ctx, args):
    need(args, 1, "system")
    sid = resolve(args[0], "system")[1]
    u = m.universe()
    s = u.getSystem(sid)
    info = m.system_info(sid)
    explored = info["explored"]
    sup_mine = sid in m.supplied_systems()
    ranges = m.supply_ranges()
    lines = [
        "System %s [%d] at (%d,%d) | star: %s | %s | %s jumps from your capital"
        % (s.name or "?", sid, s.x, s.y, info["star"], "explored" if explored else "NOT explored (planets unknown until a ship visits)", jumps_from_home(sid))
    ]
    sup_others = [m.owner_label(d["id"]) for d in m.empires() if not d["is_me"] and sid in m.supplied_systems(d["id"])]
    lines.append(
        "Supply: %s%s%s"
        % (
            "in YOUR supply network" if sup_mine else "outside your supply network (ships here use fuel and cannot be resupplied)",
            "; your supply range value here: %d" % ranges[sid] if sid in ranges else "",
            "; supplied by: " + ", ".join(sup_others) if sup_others else "",
        )
    )
    if isolated_note(sid):
        lines.append("  " + isolated_note(sid))
    if info["last_battle"] and info["last_battle"] > 0:
        lines.append("Last battle here: turn %d" % info["last_battle"])
    for fld in info.get("fields") or []:
        lines.append("FIELD covering this system: %s [%d] (centre %s,%s, effect radius %s uu) - %s. Fields drift; `fo galaxy --fields` lists them all."
                     % (fld["name"], fld["id"], fnum(fld["x"], 0), fnum(fld["y"], 0), fnum(fld["effect_radius"], 0), fld["effect"]))
    if info["specials"]:
        lines.append("Specials: " + ", ".join(named(x) for x in info["specials"]))
    nb = info["neighbors"]
    lines.append("Starlanes: " + (", ".join("%s (%s uu)" % (m.ref(k), fnum(v, 0)) for k, v in sorted(nb.items())) or "none known"))
    lines.append("")
    if not s.planetIDs:
        lines.append("Planets: none known" + ("" if explored else " (system not explored)"))
    else:
        lines.append("Planets:")
        rows = []
        for pid in s.planetIDs:
            pi = m.planet_info(pid)
            if pi:
                rows.append(planet_row(pi))
        lines.append(table(rows, PLANET_HEADER, indent="  "))
    fl = [fid for fid in info["fleets"]]
    lines.append("")
    infos = [fi for fi in (m.fleet_info(fid) for fid in fl) if fi and fi["n_ships"] > 0]
    now = [fi for fi in infos if fi["owner"] == m.my_id() or fi["last_seen"] >= fo.currentTurn()]
    old = [fi for fi in infos if fi not in now]
    if now:
        lines.append("Fleets here (visible this turn):")
        lines.append(table([fleet_row(fi) for fi in now], FLEET_HEADER, indent="  "))
    else:
        lines.append("Fleets here: none visible this turn")
    if old:
        lines.append("Remembered foreign fleets (seen here on an earlier turn, NOT visible now - may be gone):")
        lines.append(table([fleet_row(fi) for fi in old], FLEET_HEADER, indent="  "))
    thr = system_threats(sid)
    if thr:
        lines.append("Threats to your ships here: " + "; ".join(x["text"] for x in thr))
    inbound = []
    for fid in u.fleetIDs:
        f = u.getFleet(fid)
        if f and not m.is_destroyed(fid) and not f.empty and f.systemID != sid and (f.finalDestinationID == sid or f.nextSystemID == sid):
            if f.ownedBy(m.my_id()) or m.last_seen_turn(fid) >= fo.currentTurn():
                inbound.append(fid)
    if inbound:
        lines.append("Fleets heading here:")
        rows = [fleet_row(m.fleet_info(fid)) for fid in inbound]
        lines.append(table(rows, FLEET_HEADER, indent="  "))
    data = dict(info)
    data["planet_details"] = [x for x in (m.planet_info(pid_) for pid_ in info.get("planets", [])) if x]
    fl_ = []
    for fid_ in info.get("fleets", []):
        f_ = u.getFleet(fid_)
        if not f_ or f_.empty or m.is_destroyed(fid_):
            continue
        fi_ = m.fleet_info(fid_)
        if fi_:
            fl_.append({k_: fi_.get(k_) for k_ in ("id", "name", "owner", "n_ships", "role", "damage_per_bout", "structure", "max_structure", "aggression", "speed", "dest", "last_seen", "stealth")})
    data["fleet_details"] = fl_
    try:
        data["threats"] = [{k_: x.get(k_) for k_ in ("kind", "owner", "damage", "text")} for x in system_threats(sid)]
        data["in_my_supply"] = sid in m.supplied_systems()
        data["combat_expected"] = combat_triggers(sid)
    except Exception:
        pass
    return "\n".join(lines), data


PLANET_HEADER = ["planet", "type", "size", "owner", "species", "pop", "focus", "ind", "res", "inf", "stab", "def/shd/troops", "notes"]


def planet_row(pi):
    notes = []
    if pi["specials"]:
        notes.append("specials: " + ",".join(pi["specials"]))
    if pi["buildings"]:
        notes.append("bld: " + ",".join(b["type"] for b in pi["buildings"]))
    if pi["owner"] != m.my_id() and pi["last_seen"] >= 0 and pi["last_seen"] < fo.currentTurn():
        notes.append("last seen turn %d" % pi["last_seen"])
    if pi["owner"] < 0 and combat_owner(pi["id"]):
        rec_ = combat_owner(pi["id"])
        notes.append("* OWNED BY %s (known only from the combat of turn %d, where it dealt %s dmg/bout)" % (m.owner_label(rec_["owner"]), rec_["turn"], fnum(rec_["dmg"])))
    elif pi["owner"] != m.my_id() and pi["last_seen"] < 0:
        sup_e = [d for d in m.empires() if not d["is_me"] and pi["system"] in m.supplied_systems(d["id"])]
        notes.append("never scanned: owner/population unknown" + ("; system is in the supply range of %s - probably theirs" % ", ".join(m.owner_label(d["id"]) for d in sup_e) if sup_e else ""))
    populated = bool(pi["species"])
    co_ = combat_owner(pi["id"]) if pi["owner"] < 0 else None
    unknown_ = pi["owner"] != m.my_id() and pi["last_seen"] < 0  # never scanned: the meters are not known, zeros would mislead
    return [
        "%s [%d]" % (pi["name"], pi["id"]),
        pi["type"],
        pi["size"],
        m.owner_label(pi["owner"]) if pi["owner"] >= 0 else (m.owner_label(co_["owner"]) + "*" if co_ else ("natives" if populated else ("?" if pi["last_seen"] < 0 else "-"))),
        pi["species"].replace("SP_", "") if populated else "",
        "%s/%s" % (fnum(pi["pop"]), fnum(pi["target_pop"])) if populated else "",
        pi["focus"].replace("FOCUS_", "").lower(),
        "%s/%s" % (fnum(pi["industry"]), fnum(pi["target_industry"])) if populated and pi["owner"] >= 0 else "",
        "%s/%s" % (fnum(pi["research"]), fnum(pi["target_research"])) if populated and pi["owner"] >= 0 else "",
        "%s/%s" % (fnum(pi["influence"], 2), fnum(pi["target_influence"], 2)) if pi["owner"] >= 0 else "",
        "%s/%s" % (fnum(pi["happiness"]), fnum(pi["target_happiness"])) if populated else "",
        "?/?/?" if unknown_ else "%s/%s/%s" % (fnum(pi["defense"]), fnum(pi["shield"]), fnum(pi["troops"])),
        "; ".join(notes),
    ]


FLEET_HEADER = ["fleet", "owner", "ships", "role", "dmg/bout", "HP", "speed", "fuel", "stance", "location / movement"]


def fleet_where(fi):
    if fi["owner"] != m.my_id() and 0 <= fi.get("last_seen", -1) < fo.currentTurn():
        where = m.ref(fi["system"]) if fi["system"] >= 0 else "(%d,%d) heading to %s" % (fi["x"], fi["y"], m.ref(fi["next"]))
        gone = ""
        if fi["system"] >= 0 and i_am_present(fi["system"]):
            det_ = my_detection_strength()
            st_ = fi.get("stealth", 0) or 0
            gone = (" - you are there now and do not see it: its remembered stealth %s is ABOVE your detection strength %s, so it is most likely still there, invisible to you "
                    "(you cannot shoot it, and it blocks colonising); %s" % (fnum(st_), fnum(det_), detect_tech_hint(st_))) if st_ > det_ else \
                   " - you are there now and do not see it although your detection strength %s beats its remembered stealth %s: it left or died" % (fnum(det_), fnum(st_))
        return "LAST SEEN turn %d at %s (not visible now, may have moved%s)" % (fi["last_seen"], where, gone)
    if fi["system"] >= 0:
        loc = "at %s" % m.ref(fi["system"])
    else:
        loc = "in transit (%d,%d) %s -> %s" % (fi["x"], fi["y"], m.ref(fi["prev"]), m.ref(fi["next"]))
    if fi["dest"] >= 0 and fi["dest"] != fi["system"]:
        loc += ", moving to %s" % m.ref(fi["dest"])
        if fi.get("eta") is not None:
            loc += " (ETA %d turn%s)" % (fi["eta"], "" if fi["eta"] == 1 else "s")
    return loc


def fleet_row(fi):
    owner = m.owner_label(fi["owner"]) if fi["owner"] >= 0 else ("monster" if fi["has_monsters"] else "unowned")
    return [
        "%s [%d]" % (fi["name"], fi["id"]),
        owner,
        fi["n_ships"],
        fi.get("role", ""),
        fnum(fi.get("damage_per_bout", 0)),
        "%s/%s" % (fnum(fi.get("structure", 0)), fnum(fi.get("max_structure", 0))),
        fnum(fi["speed"], 0),
        "%s/%s" % (fnum(fi["fuel"]), fnum(fi["max_fuel"])),
        fi["aggression"].replace("FLEET_", "").lower(),
        fleet_where(fi),
    ]


@command(
    "path",
    "path <from system> <to system> [--speed S]",
    "shortest known starlane route between two systems with distance and travel time",
    "Galaxy",
)
def cmd_path(ctx, args):
    speed_given = "--speed" in args
    speed = pop_opt(args, "--speed", 75.0, float)
    need(args, 2, "path")
    a = resolve(args[0], "system")[1]
    b = resolve(args[1], "system")[1]
    path, dist = m.route(a, b)
    if not path:
        raise CommandError("no known starlane route from %s to %s (explore more to reveal lanes)" % (m.ref(a), m.ref(b)))
    sup = m.supplied_systems()
    u = m.universe()
    if speed <= 0:
        raise CommandError("--speed must be a positive number (fleet speeds are shown by `fo fleets`)")
    pts = [(u.getSystem(x_).x, u.getSystem(x_).y) for x_ in path]
    turns, slowed = m.travel_turns(pts, speed)
    plain = int(math.ceil(dist / speed - 1e-6))
    lines = ["Route %s -> %s: %d jumps, %s uu, %d turns at speed %s%s%s" % (m.ref(a), m.ref(b), len(path) - 1, fnum(dist), turns, fnum(speed, 0),
                                                                          "" if speed_given else " (default; pass --speed S, fleet speeds are in `fo fleets`)",
                                                                          (" - %d turns without the field(s) on the way" % plain) if turns != plain else "")]
    acc = 0.0
    out_jumps = sum(1 for sid in path[:-1] if sid not in sup)
    risky = supply_at_risk(path[:-1])
    rows = []
    for i, sid in enumerate(path):
        if i:
            acc += u.linearDistance(path[i - 1], sid)
        thr = system_threats(sid)
        flds = m.fields_at(pts[i][0], pts[i][1])
        lines.append("  %2d. %s  %s uu%s%s%s%s" % (i, m.ref(sid), fnum(acc), "" if sid in sup else "  (outside your supply)",
                                                 "  (your supply, but on the border with %s: may change hands)" % risky[sid] if sid in risky else "",
                                                 "  FIELD: " + "; ".join("%s [%d]: %s" % (f_["name"], f_["id"], f_["effect"]) for f_ in flds) if flds else "",
                                                 "  THREAT: " + threats_text(thr) if thr else ""))
        rows.append({"system": sid, "distance": round(acc, 1), "in_my_supply": sid in sup, "supply_at_risk": sid in risky, "fields": [f_["id"] for f_ in flds],
                     "threats": [{"kind": x_["kind"], "id": x_["id"], "owner": x_["owner"], "damage": x_["damage"], "hp": x_["hp"], "stale": x_["stale"]} for x_ in thr]})
    lines.append("Fuel: leaving (or passing through) a system outside your supply network costs 1 fuel; this route needs %d fuel%s. "
                 "Arriving in your supply network refuels completely; elsewhere a stationary fleet regains 0.1 fuel per turn."
                 % (out_jumps, (" as supply stands now, up to %d if the border system%s %s fall%s out of your supply while you fly" % (
                     out_jumps + len(risky), "" if len(risky) == 1 else "s", ", ".join(m.ref(x_) for x_ in risky), "s" if len(risky) == 1 else "")) if risky else ""))
    if slowed:
        lines.append("Fields on the way slow ships down: %s. The time above counts them as they lie now; fields drift, so allow a turn or two."
                     % "; ".join("%s [%d] (%s)" % (f_["name"], f_["id"], f_["effect"]) for f_ in slowed))
    return "\n".join(lines), {"path": path, "distance": dist, "fuel_needed": out_jumps, "fuel_needed_worst_case": out_jumps + len(risky), "turns": turns, "speed": speed,
                              "turns_ignoring_fields": plain, "systems": rows, "fields_slowing": [f_["id"] for f_ in slowed]}


def supply_at_risk(sids):
    """Systems of the list that are in my supply network now but border another (not allied) empire's supply network:
    supply there can change hands from one turn to the next, and then leaving the system costs fuel. {system id: who}."""
    out = {}
    try:
        mine = m.supplied_systems()
        others = {}
        for d_ in m.empires():
            if d_["is_me"] or m.diplo_status(d_["id"]) == "allied":
                continue
            for x_ in m.supplied_systems(d_["id"]):
                others[x_] = d_["id"]
        for sid in sids:
            if sid not in mine:
                continue
            for nb in m.system_neighbors(sid).keys():
                if int(nb) in others:
                    out[sid] = m.owner_label(others[int(nb)])
                    break
    except Exception:
        pass
    return out


def threats_text(thr, limit=3):
    """Threat descriptions of one system; when more than `limit` are known, the totals are given so a big stack is not understated."""
    txt = "; ".join(x["text"] for x in thr[:limit])
    if len(thr) > limit:
        txt += "; ... %d armed units in all, together %s dmg/bout, %s HP (`fo system` lists them)" % (len(thr), fnum(sum(x["damage"] for x in thr)), fnum(sum(x["hp"] for x in thr)))
    return txt


# ==================================================================== planets
@command(
    "planets",
    "planets [--all | --owner EMPIRE_ID | --natives]",
    "list planets (default: your own) with population, output and stability",
    "Planets",
    long="""Columns show current/target values. pop = population, ind/res/inf = industry, research, influence output,
stab = stability (happiness), def/shd/troops = defence, shield and garrison troops.
Meters grow by about 1 per turn toward their target.""",
)
def cmd_planets(ctx, args):
    u = m.universe()
    show_all = pop_flag(args, "--all")
    natives = pop_flag(args, "--natives")
    owner = pop_opt(args, "--owner", None, int)
    rows = []
    data = []
    for pid in u.planetIDs:
        p = u.getPlanet(pid)
        if not p:
            continue
        if natives:
            if not (p.unowned and p.speciesName):
                continue
        elif owner is not None:
            if p.owner != owner:
                continue
        elif not show_all and not p.ownedBy(m.my_id()):
            continue
        pi = m.planet_info(pid)
        row = planet_row(pi)
        row.insert(1, m.ref(pi["system"]))
        rows.append((pi["system"], row))
        data.append(pi)
    rows.sort(key=lambda r: (r[0], r[1][0]))
    header = [PLANET_HEADER[0], "system"] + PLANET_HEADER[1:]
    out = table([r[1] for r in rows], header)
    out += "\n%d planets. Details: fo planet <id>" % len(rows)
    return out, data


@command("planet", "planet <planet>", "all details of one planet (meters, focus options, buildings, environment)", "Planets")
def cmd_planet(ctx, args):
    need(args, 1, "planet")
    pid = resolve(args[0], "planet")[1]
    u = m.universe()
    p = u.getPlanet(pid)
    pi = m.planet_info(pid)
    mine = p.ownedBy(m.my_id())
    lines = [
        "Planet %s [%d] in %s | %s %s | owner: %s"
        % (pi["name"], pid, m.ref(pi["system"]), pi["size"], pi["type"], m.owner_label(pi["owner"]) if pi["owner"] >= 0 else (
            "%s (learnt from the combat of turn %d; the planet itself was never scanned)" % (m.owner_label(combat_owner(pid)["owner"]), combat_owner(pid)["turn"]) if combat_owner(pid)
            else ("natives (unowned)" if pi["species"] else "nobody")))
    ]
    if not mine:
        if pi["last_seen"] < 0:
            lines.append("  You have never had detailed (partial) visibility of this planet; values below may be unknown/zero.")
        elif pi["last_seen"] < fo.currentTurn():
            det = my_detection_strength()
            if pi["stealth"] > det:
                why = "its stealth %s exceeds your empire's detection strength %s - %s; being close does not help" % (fnum(pi["stealth"]), fnum(det), detect_tech_hint(pi["stealth"]))
            elif i_am_present(pi["system"]):
                why = "you have objects in the system but none with enough detection RANGE reaches it, or its real stealth is higher than the remembered %s (your detection strength: %s)" % (fnum(pi["stealth"]), fnum(det))
            else:
                why = "no ship or planet of yours with detection range is near; your detection strength %s vs its remembered stealth %s" % (fnum(det), fnum(pi["stealth"]))
            lines.append("  ALL VALUES BELOW ARE OLD: last detailed sighting on turn %d. Not visible now because %s." % (pi["last_seen"], why))
    if pi["species"]:
        sp = fo.getSpecies(pi["species"])
        lines.append("  species: %s | population %s (last turn %s), target %s" % (named(pi["species"]), fnum(pi["pop"], 2), fnum(pi["pop_prev"], 2), fnum(pi["target_pop"], 2)))
        lines.append("  stability: %s (last turn %s), target %s" % (fnum(pi["happiness"], 2), fnum(pi["happiness_prev"], 2), fnum(pi["target_happiness"], 2)))
        if sp:
            adopted_ = set(m.me().adoptedPolicies)
            lk = [x for x in sp.likes if x in adopted_]
            dl = [x for x in sp.dislikes if x in adopted_]
            lines.append("  %s adopted policies this species LIKES: %s | DISLIKES: %s   (all likes/dislikes incl. buildings and specials: `fo species %s`)"
                         % ("your" if mine else "of YOUR (not the owner's)" if pi["owner"] >= 0 else "of YOUR", ", ".join(lk) or "none", ", ".join(dl) or "none", pi["species"]))
    else:
        lines.append("  no population (outpost or empty planet)")
    if pi["owner"] >= 0:
        lines.append(
            "  output: industry %s (target %s) | research %s (target %s) | influence %+.2f (target %+.2f)"
            % (fnum(pi["industry"], 2), fnum(pi["target_industry"], 2), fnum(pi["research"], 2), fnum(pi["target_research"], 2), pi["influence"], pi["target_influence"])
        )
    if mine:
        foci = pi.get("available_foci") or []
        since = pi.get("turns_since_focus_change")
        lines.append("  focus: %s | available: %s | last changed: %s" % (pi["focus"] or "none", ", ".join(foci) or "none", "never" if since is None or since > 30000 else "%d turns ago" % since))
        if foci:
            lines.append("  (compare what each focus would yield: `fo focus %d`; change with `fo focus %d <FOCUS>`)" % (pid, pid))
    lines.append(
        "  defence %s/%s | shield %s/%s | troops %s/%s | supply range %s (max %s) | stealth %s | detection %s"
        % (
            fnum(pi["defense"]),
            fnum(pi["max_defense"]),
            fnum(pi["shield"]),
            fnum(pi["max_shield"]),
            fnum(pi["troops"], 2),
            fnum(pi["max_troops"], 2),
            fnum(pi["supply"]),
            fnum(pi["max_supply"]),
            fnum(pi["stealth"]) if pi["stealth"] < 60000 else "unknown (never scanned)",
            fnum(pi["detection"]),
        )
    )
    regen = [(k, pi[k], pi[k + "_next"]) for k in ("defense", "shield", "troops") if abs(pi.get(k + "_next", pi[k]) - pi[k]) >= 0.05]
    if regen:
        lines.append("    (these are the values that count if it is attacked or invaded THIS turn; unless it is attacked again they change at the end of the turn to: %s)"
                     % ", ".join("%s %s" % (k.replace("defense", "defence"), fnum(v2, 2)) for k, _v, v2 in regen))
    if pi["specials"]:
        lines.append("  specials: " + "; ".join("%s - %s" % (named(x), t.udesc(x + "_DESC", 160) or t.udesc(x + "_DESCRIPTION", 160)) for x in pi["specials"]))
    if pi["buildings"]:
        lines.append("  buildings: " + ", ".join("%s [%d]%s" % (named(b["type"]), b["id"], " (being scrapped)" if b["scrapped"] else "") for b in pi["buildings"]))
    # environment for my species
    envs = []
    for sp_name in sorted(my_species()):
        envs.append("%s: %s" % (sp_name, m.planet_env_for(pid, sp_name)))
    if envs:
        lines.append("  environment for your species: " + ", ".join(envs))
    if not mine and p.unowned:
        lines.append("  " + colonize_hint(pid))
    if not mine and (pi["owner"] >= 0 or pi["species"]):
        lines += takeover_lines(pid, pi)
    pend = []
    try:
        sysobj = u.getSystem(pi["system"])
        for fid in (sysobj.fleetIDs if sysobj else []):
            fl = u.getFleet(fid)
            if not fl or not fl.ownedBy(m.my_id()):
                continue
            for shid in fl.shipIDs:
                sh = u.getShip(shid)
                if sh and sh.orderedColonizePlanet == pid:
                    pend.append("ship %s will colonise/outpost it at the end of this turn" % m.ref(shid))
                if sh and sh.orderedInvadePlanet == pid:
                    pend.append("ship %s will invade it with %s troops" % (m.ref(shid), fnum(sh.troopCapacity, 1)))
    except Exception:
        pass
    if pend:
        lines.append("  YOUR PENDING ORDERS on this planet: " + "; ".join(pend))
    if mine:
        q = [el for el in m.production_queue() if el["location"] == pid]
        if q:
            lines.append("  production queue items here: " + "; ".join("#%d %s" % (el["index"], el["name"]) for el in q))
    acct = meter_accounting(pid)
    if acct:
        lines.append("  what contributes to the main meters (from effect accounting):")
        lines.extend("    " + a for a in acct)
    xl = xenophobia_lines(p)
    lines.extend(xl)
    data = dict(pi)
    data["detectable"] = not stealth_block(p)
    if not mine:
        try:
            data["takeover"] = takeover_lines(pid, pi)
            if p.speciesName:
                dg_ = annex_diagnosis(pid) or {}
                data["annex"] = {"possible_now": bool(fo.canAnnex(pid)), "cost": fo.annexationCost(pid), "never": bool(dg_.get("never")),
                                 "missing": list(dg_.get("missing") or [])}
        except Exception:
            pass
    # everything the text says beyond the numbers above (effect accounting, forecasts, notes), line by line
    data["text_lines"] = lines[1:]
    return "\n".join(lines), data


ACCT_METERS = [
    ("targetPopulation", "target population"),
    ("targetIndustry", "target industry"),
    ("targetResearch", "target research"),
    ("targetInfluence", "target influence"),
    ("targetHappiness", "target stability"),
    ("maxSupply", "supply range"),
    ("maxTroops", "max troops"),
]


def xenophobia_lines(p):
    """XENOPHOBIC species: which planets of other species count (species_macros/xenophobic.py), and for a planet near
    a xenophobic species' planet the harassment malus."""
    out = []
    try:
        u = m.universe()
        if not p or not p.speciesName or p.systemID < 0:
            return out
        sp = fo.getSpecies(p.speciesName)
        me = m.my_id()
        maxj = 4
        def near(cond):
            res = []
            for pid2 in u.planetIDs:
                q = u.getPlanet(pid2)
                if not q or q.id == p.id or not q.speciesName or q.systemID < 0 or not cond(q):
                    continue
                try:
                    j = u.jumpDistance(p.systemID, q.systemID)
                except Exception:
                    continue
                if j is None or j < 0 or j > maxj:
                    continue
                res.append((j, q))
            return sorted(res, key=lambda x: x[0])
        def low_brain(q):
            s2 = fo.getSpecies(q.speciesName)
            return bool(s2 and "LOW_BRAINPOWER" in list(s2.tags))
        def conc(q):
            return any(u.getBuilding(b) and u.getBuilding(b).buildingTypeName == "BLD_CONC_CAMP" for b in q.buildingIDs)
        if sp and "XENOPHOBIC" in list(sp.tags):
            purity = False
            try:
                purity = fo.getEmpire().policyAdopted("PLC_RACIAL_PURITY")
            except Exception:
                pass
            rows = near(lambda q: q.speciesName != p.speciesName and not low_brain(q) and not conc(q)
                        and not (purity and q.ownedBy(p.owner)))
            if rows:
                cur_vis = [(j, q) for j, q in rows if m.visibility(q.id) in ("partial", "full")]
                tot = sum(0.5 * (maxj + 1 - j) for j, q in cur_vis)
                out.append("  XENOPHOBIC (%s): planets of other species within %d jumps (each costs this planet 0.5 x (5 - jumps) target stability "
                           "while you can SEE it this turn): %s. Counting the currently visible ones: %s target stability%s."
                           % (p.speciesName, maxj, "; ".join("%s %s at %d jump(s)%s" % (m.ref(q.id), q.speciesName, j,
                              "" if m.visibility(q.id) in ("partial", "full") else " (not visible now - counts when seen)") for j, q in rows[:10]),
                              "about -" + fnum(tot, 1) if tot else "0 now", " (the effect accounting above may lag one turn)" if tot else ""))
            else:
                out.append("  XENOPHOBIC (%s): no planets of other species within %d jumps - no stability malus now." % (p.speciesName, maxj))
        elif not (sp and "LOW_BRAINPOWER" in list(sp.tags)):
            xen = near(lambda q: q.speciesName != p.speciesName and "XENOPHOBIC" in list((fo.getSpecies(q.speciesName) or sp).tags))
            if xen:
                out.append("  NEAR XENOPHOBES: %s - this planet loses about %s target stability ('xenophobic harassment', 0.5 x (5 - jumps) each)."
                           % ("; ".join("%s %s at %d jump(s)" % (m.ref(q.id), q.speciesName, j) for j, q in xen[:6]), fnum(sum(0.5 * (5 - j) for j, q in xen), 1)))
    except Exception:
        pass
    return out


DETECT_TECHS = [("SPY_DETECT_1", 10), ("SPY_DETECT_2", 30), ("SPY_DETECT_3", 50), ("SPY_DETECT_4", 70), ("SPY_DETECT_5", 200)]


def detect_tech_hint(stealth):
    """Which SPY_DETECT tech gives a detection strength above `stealth` (strength is that of the best one researched)."""
    try:
        e = fo.getEmpire()
        for tech, strength in DETECT_TECHS:
            if strength > (stealth or 0):
                if e.techResearched(tech):
                    return "your techs already give strength %d; the planet's real stealth may be higher than remembered" % strength
                return "research %s (detection strength %d > stealth %s; `fo tech %s`)" % (tech, strength, fnum(stealth), tech)
        return "no detection tech beats stealth %s" % fnum(stealth)
    except Exception:
        return "research detection techs (SPY_DETECT_1..5 give strength 10/30/50/70/200)"


_UNLOCKERS = {}


def policy_unlockers(name):
    """Techs / policies / buildings whose unlock list contains policy `name` (cached per process)."""
    if not _UNLOCKERS:
        _UNLOCKERS["_built"] = True
        rx = re.compile(r'Item type = \S+ name = "(PLC_\w+)"')
        try:
            for tn in fo.techs():
                tch = fo.getTech(tn)
                for it in (tch.unlockedItems if tch else []):
                    if "olicy" in str(it.type):
                        _UNLOCKERS.setdefault(it.name, []).append(("tech", tn))
        except Exception:
            pass
        try:
            for pn in fo.policies():
                for x in rx.findall(fo.getPolicy(pn).dump()):
                    _UNLOCKERS.setdefault(x, []).append(("policy", pn))
        except Exception:
            pass
        try:
            for k in t.stringtable():
                if k.startswith("BLD_") and fo.getBuildingType(k):
                    for x in rx.findall(fo.getBuildingType(k).dump(0)):
                        _UNLOCKERS.setdefault(x, []).append(("building", k))
        except Exception:
            pass
    return _UNLOCKERS.get(name, [])


def unlock_hint(name):
    e = fo.getEmpire()
    out = []
    for kind, n in policy_unlockers(name):
        if kind == "tech":
            st = "researched" if e.techResearched(n) else ("%d%% done" % round(100 * min(1.0, e.researchProgress(n) / max(0.001, fo.getTech(n).researchCost(m.my_id())))))
            out.append("tech %s (%s; `fo tech %s`)" % (n, st, n))
        elif kind == "policy":
            out.append("adopting policy %s%s" % (n, " (adopted)" if e.policyAdopted(n) else ""))
        else:
            out.append("building %s" % n)
    return ("unlocked by: " + " or ".join(out)) if out else "no unlocking tech/policy/building found in the content"


def meter_accounting(pid):
    """Human readable breakdown of what feeds a planet's target meters."""
    out = []
    try:
        obj_acc = m.map_dict(m.map_dict(m.universe().effectAccounting)[pid])
    except Exception:
        return out
    for mname, label in ACCT_METERS:
        try:
            mt = getattr(fo.meterType, mname)
            infos = obj_acc[mt]
        except Exception:
            continue
        parts = []
        for info in infos:
            change = info.meterChange
            if abs(change) < 0.005:
                continue
            cause = info.specificCause or info.customLabel or m.enum_name(info.causeType)
            label2 = info.customLabel
            txt = uname(cause)
            if label2 and label2 != cause:
                extra = clean(re.sub(r"%\d%\s*", "", uname(label2))).strip()
                extra = re.sub(r"\s+", " ", extra)
                if extra and extra.lower() not in ("tech", "building", "policy", "special", "species", ""):
                    txt += " (%s)" % extra
            try:
                src = m.universe().getObject(info.sourceID)
                if src is not None and src.owner >= 0 and src.owner != m.my_id():
                    txt += " [effect of %s%s]" % (m.owner_label(src.owner), ": their propaganda reaches you on turns when you can see any of their objects, so it comes and goes"
                                                  if cause == "PLC_PROPAGANDA" else "")
            except Exception:
                pass
            parts.append("%s %+.2f" % (txt, change))
        if parts:
            out.append("%s: %s" % (label, "; ".join(parts)))
    return out


def takeover_lines(pid, pi):
    """How a planet of natives or of another empire can be taken, with the numbers that matter for planning."""
    u = m.universe()
    p = u.getPlanet(pid)
    out = []
    status = m.diplo_status(pi["owner"]) if pi["owner"] >= 0 else "natives"
    if status in ("peace", "allied"):
        return ["  taking it: you are at %s with its owner; invading or annexing needs war (`fo diplomacy`)." % status]
    out.append("  taking it by INVASION: land more troops than it has (%s now, maximum %s) on a turn at whose START its shield is 0 (now %s of %s). Troops and shield regrow "
               "(troops +1 per turn) only in turns in which the planet is not attacked - keep shooting it until you land. The owner can raise the maximum while you approach "
               "(protection focus doubles troops and defence; garrison techs/policies add): re-check before landing; status reports such a change as TROOPS."
               % (fnum(pi["troops"], 1), fnum(pi["max_troops"], 1), fnum(pi["shield"]), fnum(pi["max_shield"])))
    if pi["owner"] >= 0 and pi["species"]:
        try:
            cost = fo.annexationCost(pid)
            can = fo.canAnnex(pid)
            dg = annex_diagnosis(pid)
            if dg and dg.get("never"):
                out.append("  taking it by ANNEXATION: impossible for the species %s." % pi["species"])
            elif can:
                out.append("  taking it by ANNEXATION: possible NOW for %s IP (`fo annex %d`); you have %s IP. %s" % (fnum(cost, 1), pid, fnum(m.resources()["ip_stockpile"], 1), annex_cost_breakdown(pid)))
            else:
                out.append("  taking it by ANNEXATION (colonies of an empire you are at war with can be annexed like natives): cost %s IP, currently NOT possible. %s"
                           % (fnum(cost, 1) if cost is not None and cost >= 0 else "?", annex_requirements(pid)))
        except Exception:
            pass
    try:
        caps = dict((d_["capital"], d_["id"]) for d_ in m.empires() if d_.get("capital", -1) >= 0)
        if pid in caps:
            out.append("  NOTE: this is the CAPITAL of %s. Much of the output and supply range shown here comes from being a capital (palace bonuses, capital-only techs and policies) "
                       "and does NOT come with the planet: after capture expect roughly what an ordinary colony of this size and focus yields." % m.owner_label(caps[pid]))
        elif pi["owner"] >= 0:
            out.append("  NOTE: output shown is under its present owner (their techs, policies and focus); under you it follows YOUR techs and policies, and newly conquered planets "
                       "start unhappy for some turns.")
    except Exception:
        pass
    return out


def colonize_hint(pid):
    u = m.universe()
    p = u.getPlanet(pid)
    rec = combat_owner(pid)
    if rec:
        return ("owned by %s (you know this from the combat of turn %d): it cannot be outposted or colonised. To take it you must invade with troops; its troops, "
                "defence and shield stay unknown until you can scan it (your detection strength %s must exceed its stealth, and a ship must be in range)."
                % (m.owner_label(rec["owner"]), rec["turn"], fnum(my_detection_strength())))
    if p.speciesName:
        cost = None
        try:
            cost = fo.annexationCost(pid)
        except Exception:
            pass
        can = False
        try:
            can = fo.canAnnex(pid)
        except Exception:
            pass
        dg = annex_diagnosis(pid)
        if dg and dg.get("never"):
            return "natives: can be invaded with troop ships (needs more troops than the planet's %s). Annexation is IMPOSSIBLE for the species %s (fixed rule of that species)." % (
                fnum(m.cur(p, M.troops), 1), p.speciesName)
        return "natives: can be invaded with troop ships (needs more troops than the planet's %s), or annexed with influence%s%s." % (
            fnum(m.cur(p, M.troops), 1),
            " for %s IP" % fnum(cost, 1) if cost is not None and cost >= 0 else "",
            " (annexation currently possible: `fo annex %d`. %s)" % (pid, annex_cost_breakdown(pid)) if can else " (annexation currently NOT possible. " + annex_requirements(pid) + ")",
        )
    sb_ = stealth_block(p)
    if sb_:
        return "unowned, but it can NOT be claimed now: " + sb_ + "."
    return "unowned: can be claimed with an outpost ship (any planet type), or settled with a colony ship of a species for which the environment is not uninhabitable."


@command(
    "targets",
    "targets [--jumps N] [--all]",
    "colonisation / expansion targets: unowned planets near your territory rated per species",
    "Planets",
    long="""Lists unowned planets in explored systems within N jumps (default 4) of any of your systems, with a suggested use.
env columns: environment of the planet for each of your species (good > adequate > poor > hostile; uninhabitable = cannot live there).
est.pop = estimated target population for that species (rough estimate from the stock AI formulas; > 0 is viable).
Any planet (also uninhabitable ones, asteroids and gas giants) can be claimed as an OUTPOST: no population, but it
extends supply range, gives access to specials and can later be populated by building a colony building on it.""",
)
def cmd_targets(ctx, args):
    jumps = pop_opt(args, "--jumps", 4, int)
    show_all = pop_flag(args, "--all")
    u = m.universe()
    mine = my_system_ids()
    species = sorted(my_species())
    sup = m.supplied_systems()
    foreign_supply = {}
    for d in m.empires():
        if not d["is_me"]:
            for sid in m.supplied_systems(d["id"]):
                foreign_supply.setdefault(sid, []).append(d["id"])
    rows = []
    data = []
    skipped_foreign = 0
    n_hidden = 0
    pending = {}
    try:
        for shid_, pid_ in (ctx.bridge.persist.get("auto_colonize") or {}).items():
            if u.getShip(int(shid_)) and not m.is_destroyed(int(shid_)):
                pending.setdefault(int(pid_), []).append("ship [%s] flying there to settle" % shid_)
        for fid_ in m.my_fleet_ids():
            f_ = u.getFleet(fid_)
            for shid_ in (f_.shipIDs if f_ else []):
                sh_ = u.getShip(shid_)
                if sh_ and sh_.orderedColonizePlanet >= 0:
                    pending.setdefault(sh_.orderedColonizePlanet, []).append("ship [%d] settles it this turn" % shid_)
                if sh_ and sh_.orderedInvadePlanet >= 0:
                    pending.setdefault(sh_.orderedInvadePlanet, []).append("ship [%d] invades it this turn" % shid_)
    except Exception:
        pass
    likes_ = {}
    for sp_ in species:
        so_ = fo.getSpecies(sp_)
        if so_:
            for x_ in so_.likes:
                likes_.setdefault(x_, []).append("liked by " + sp_.replace("SP_", ""))
            for x_ in so_.dislikes:
                likes_.setdefault(x_, []).append("DISLIKED by " + sp_.replace("SP_", ""))
    enemy_rows = []
    for sid in u.systemIDs:
        s = u.getSystem(sid)
        if not s:
            continue
        dist = None
        for ms in mine:
            try:
                j = u.jumpDistance(ms, sid)
            except Exception:
                j = -1
            if 0 <= j < 100000 and (dist is None or j < dist):
                dist = j
        if not show_all and (dist is None or dist > jumps):
            continue
        thr = system_threats(sid)
        det_now = my_detection_strength()
        thr_txt = "; ".join("%s %s dmg" % (x["kind"] if x["owner"] < 0 else "E%d %s" % (x["owner"], x["kind"]), fnum(x["damage"])) for x in thr[:2])
        for pid in s.planetIDs:
            p = u.getPlanet(pid)
            if p and not p.unowned and not p.ownedBy(m.my_id()) and p.speciesName and m.diplo_status(p.owner) == "war":
                try:
                    pe = m.planet_info(pid)
                    ann = ""
                    c_ = fo.annexationCost(pid)
                    if c_ is not None and c_ >= 0:
                        ann = "annex %s IP%s" % (fnum(c_, 1), "" if fo.canAnnex(pid) else " (not possible now)")
                    enemy_rows.append(((dist if dist is not None else 999, -pe["pop"]), [
                        "%s [%d]" % (pe["name"], pid), m.ref(sid), "" if dist is None else dist, m.owner_label(p.owner), p.speciesName.replace("SP_", ""),
                        fnum(pe["pop"]), "%s (max %s)" % (fnum(pe["troops"], 1), fnum(pe["max_troops"], 1)),
                        "%s/%s" % (fnum(pe["shield"]), fnum(pe["max_shield"])), "%s/%s" % (fnum(pe["defense"]), fnum(pe["max_defense"])),
                        ("t%d" % pe["last_seen"]) if pe["last_seen"] < fo.currentTurn() else "now", ann,
                        "; ".join(pending.get(pid, []))]))
                except Exception:
                    pass
                continue
            if not p or not p.unowned:
                continue
            pi = m.planet_info(pid)
            if pi["last_seen"] < 0 and sid in foreign_supply:
                skipped_foreign += 1  # never scanned, inside a foreign supply range: almost certainly an enemy planet
                continue
            envs, best = [], (None, None)
            for sp in species:
                env = m.planet_env_for(pid, sp)
                est = est_max_pop(p, sp)
                sp_obj = fo.getSpecies(sp)
                can_col = bool(sp_obj and sp_obj.canColonize)
                envs.append("%s%s" % (env, "" if est is None else " (%s)" % fnum(est)) + ("" if can_col else " [cannot colonise]"))
                if can_col and est is not None and (best[0] is None or est > best[0]):
                    best = (est, sp)
            natives = ""
            score = 0.0
            if p.speciesName:
                natives = "%s pop %s troops %s" % (p.speciesName.replace("SP_", ""), fnum(pi["pop"]), fnum(pi["troops"], 1))
                old_ = pi["last_seen"] < fo.currentTurn()
                if pi["shield"] > 0:
                    sh_ = ", shield %s must be shot to 0" % fnum(pi["shield"])
                elif pi["max_shield"] > 0:
                    sh_ = ", shield 0 of max %s %s: it regrows when nobody attacks, must be 0 when you land" % (fnum(pi["max_shield"]), ("on t%d" % pi["last_seen"]) if old_ else "now")
                else:
                    sh_ = ""
                how = "invade (> %s troops%s%s)" % (fnum(pi["troops"], 1), (", max %s" % fnum(pi["max_troops"], 1)) if pi["max_troops"] > pi["troops"] + 0.05 else "", sh_)
                score = 10 + pi["pop"]
                try:
                    c = fo.annexationCost(pid)
                    dg = annex_diagnosis(pid)
                    if dg and dg.get("never"):
                        natives += " (can never be annexed)"
                    elif c >= 0:
                        can = fo.canAnnex(pid)
                        natives += " annex %s IP%s" % (fnum(c, 1), "" if can else " (not yet possible)")
                        if can:
                            how = "annex (%s IP) or " % fnum(c, 1) + how
                except Exception:
                    pass
                if pi["last_seen"] < fo.currentTurn():
                    natives += " [seen t%d]" % pi["last_seen"]
            elif best[0] is not None and best[0] >= 3:
                bname_ = "BLD_COL_" + best[1].replace("SP_", "")
                how = ("colony ship or outpost+%s (pop %s)" % (bname_, fnum(best[0]))) if fo.getBuildingType(bname_) else "colony ship of %s (pop %s)" % (best[1], fnum(best[0]))
                score = best[0]
            else:
                how = "outpost ship"
                score = 1.0 if pi["specials"] else 0.5
            if pi["type"] in ("gasGiant", "asteroids") and not p.speciesName:
                how += " (gas giant: generator later)" if pi["type"] == "gasGiant" else " (asteroids: mining/hulls later)"
            hidden_ = det_now < m.cur(p, M.stealth) < 60000
            if m.cur(p, M.stealth) >= 60000:
                how += " (stealth unknown: never scanned)"
            if hidden_:
                how = "NOT POSSIBLE NOW: stealth %s > your detection strength %s (later: %s)" % (fnum(m.cur(p, M.stealth)), fnum(det_now), how.split(" (")[0])
                score = -1.0
                n_hidden += 1
            if pid in pending:
                how = "PENDING (%s) | %s" % ("; ".join(pending[pid]), how)
            spec_txt = ",".join("%s%s" % (x_, " (%s)" % "/".join(likes_[x_]) if x_ in likes_ else "") for x_ in pi["specials"])
            rows.append(
                (
                    (dist if dist is not None else 999, -score),
                    [
                        "%s [%d]" % (pi["name"], pid),
                        m.ref(sid),
                        "" if dist is None else dist,
                        "yes" if sid in sup else ("E%s" % ",".join(str(x) for x in foreign_supply[sid]) if sid in foreign_supply else "no"),
                        outpost_supply_range(pi),
                        pi["type"],
                        pi["size"],
                    ]
                    + envs
                    + [how, natives, spec_txt, thr_txt],
                )
            )
            data.append({"planet": pid, "system": sid, "jumps": dist, "in_supply": sid in sup, "foreign_supply": foreign_supply.get(sid, []), "type": pi["type"], "size": pi["size"],
                         "env": dict(zip(species, envs)), "best_use": how, "outpost_supply_range": outpost_supply_range(pi), "detectable": not hidden_, "stealth": m.cur(p, M.stealth), "natives": natives, "specials": pi["specials"], "special_opinions": {x_: likes_[x_] for x_ in pi["specials"] if x_ in likes_},
                         "pending": pending.get(pid, []), "threats": [x["text"] for x in thr]})
    rows.sort(key=lambda r: r[0])
    header = ["planet", "system", "jumps*", "supply", "range+", "type", "size"] + ["env %s (est.pop)" % sp.replace("SP_", "") for sp in species] + ["best use", "natives", "specials", "known threats in system"]
    out = table([r[1] for r in rows], header)
    out += "\n%d candidate planets, nearest first, better ones first within the same distance." % len(rows)
    out += "\n* jumps = starlane jumps from the NEAREST system where you own a planet. supply: yes = inside your supply network; E<n> = inside that empire's supply (contested / risky)."
    costs = []
    try:
        for d in ship_options():
            if d["cost"] is None or not d["can_colonize"]:
                continue
            costs.append((d["cost"], "%s %s [design %d] %s PP" % ("outpost ship" if not d["colony_capacity"] else "colony ship", d["name"], d["id"], fnum(d["cost"]))))
    except Exception:
        pass
    if costs:
        out += "\nYou can build now: " + "; ".join(c[1] for c in sorted(costs)[:4]) + ". BASE designs have no engine: they only reach planets in the system where they are built. A colony building BLD_COL_<SPECIES> turns an outpost you already own into a colony without a ship; its price depends on the distance to your nearest planet of that species and grows with the number of your colonies - compare prices in `fo production options <planet>`."
    out += ("\nrange+ = supply range (in starlane jumps) the planet would project as YOUR OUTPOST with your present techs: tiny +2, small +1, medium 0, large -1, huge -2, "
            "gas giant -1, asteroids 0, plus 1 for each of CON_ORBITAL_CON / CON_CONTGRAV_ARCH; a populated colony adds its species' supply skill (usually +1). "
            "Range 0 supplies only its own system - it does not bridge a gap between two supply groups.")
    if n_hidden:
        out += "\n%d planet(s) marked NOT POSSIBLE NOW are too stealthy to be detected: a planet you cannot see can be neither settled nor invaded, a ship sent there waits in vain. Detection strength comes from the best SPY_DETECT tech researched: SPY_DETECT_1/2/3/4/5 = 10/30/50/70/200 (yours now: %s); `fo planet <id>` names the tech a planet needs." % (n_hidden, fnum(my_detection_strength()))
    if skipped_foreign:
        out += "\n%d never-scanned planets inside foreign supply ranges are left out (most likely enemy colonies; see `fo system <id>`)." % skipped_foreign
    if any(x_ in likes_ for r_ in data for x_ in r_["specials"]):
        out += ("\nspecials marked liked/DISLIKED: a species' planets get more/less stability (about +/-0.5 x a factor, more on the planet itself) when such a special is "
                "in your empire or nearby; a colony of a species ON a planet with a special it dislikes is unhappy. Buildings count too (`fo species <SP>` lists all).")
    if enemy_rows:
        enemy_rows.sort(key=lambda r: r[0])
        out += "\n\nEnemy colonies within %d jumps (empires you are at war with) - taken by invasion (troops > theirs, shield 0) or annexation:\n" % jumps
        out += table([r[1] for r in enemy_rows], ["planet", "system", "jumps", "owner", "species", "pop", "troops", "shield", "defence", "seen", "annex", "pending"])
        out += "\nDetails and requirements: `fo planet <id>`; estimate the fight: `fo simulate <system>`."
    out += "\nSystems you have not explored show no planets - send scouts. See `fo guide colonisation`."
    return out, data


def colony_viability_warning(ship, planet):
    """WARNING text when a colony ship would found a colony whose target population is <= 0 (it dies out)."""
    try:
        if ship.colonyCapacity <= 0 or not ship.speciesName:
            return ""
        mp = est_max_pop(planet, ship.speciesName)
        if mp is None or mp > 0:
            return ""
        return ("WARNING: estimated target population of %s on %s is %s (environment %s): the new colony would SHRINK AND DIE OUT, "
                "losing the ship. Pick a target with positive estimated pop in `fo targets`, or wait for growth techs (GRO_SUBTER_HAB, GRO_SYMBIOTIC_BIO ...). "
                "Undo with `fo undo` / `fo move`." % (ship.speciesName, m.ref(planet.id), fnum(mp, 1), m.planet_env_for(planet.id, ship.speciesName)))
    except Exception:
        return ""


def est_max_pop(planet, species_name):
    try:
        from colonization.calculate_population import calc_max_pop

        sp = fo.getSpecies(species_name)
        if not sp:
            return None
        detail = []
        return round(calc_max_pop(planet, sp, detail), 1)
    except Exception:
        return None


# ===================================================================== fleets
@command(
    "fleets",
    "fleets [--foreign | --monsters | --all] [--stale] [--system SYSTEM]",
    "list fleets (default: your own) with strength, fuel and movement",
    "Ships and fleets",
    long="""dmg/bout = total damage of all weapons per combat bout (a combat has 4 bouts - rule RULE_NUM_COMBAT_ROUNDS);
HP = current/max structure; fuel = jumps the fleet can still make outside your supply range.
--foreign lists fleets of other empires and monsters you currently detect; add --stale to include fleets you do not
see any more, at the position and strength they had when LAST SEEN (they may have moved, grown or died since).""",
)
def cmd_fleets(ctx, args):
    u = m.universe()
    foreign = pop_flag(args, "--foreign")
    monsters = pop_flag(args, "--monsters")
    show_all = pop_flag(args, "--all")
    stale = pop_flag(args, "--stale") or pop_flag(args, "--remembered")
    sysf = pop_opt(args, "--system", None)
    sid_filter = resolve(sysf, "system")[1] if sysf else None
    ids = []
    if (show_all or not (foreign or monsters)) and not (stale and not show_all and not foreign and not monsters):
        ids += m.my_fleet_ids()
    if stale and not (foreign or monsters or show_all):
        foreign = True
    n_remembered = len(m.visible_foreign_fleet_ids(current_only=False)) - len(m.visible_foreign_fleet_ids())
    if show_all or foreign or monsters:
        for fid in m.visible_foreign_fleet_ids(current_only=not stale):
            f = u.getFleet(fid)
            if monsters and not show_all and not foreign and f.owner >= 0:
                continue
            ids.append(fid)
    rows = []
    data = []
    for fid in ids:
        fi = m.fleet_info(fid)
        if not fi:
            continue
        if sid_filter is not None and fi["system"] != sid_filter:
            continue
        rows.append(fleet_row(fi))
        data.append(fi)
    hint = ""
    if (show_all or foreign or monsters) and not stale and n_remembered > 0:
        hint = "\n%d more foreign fleet(s) were seen on earlier turns but are not visible now; add --stale to list them with their last known position." % n_remembered
    if not rows:
        return "No fleets match." + hint, []
    out = table(rows, FLEET_HEADER)
    out += "\n%d fleets. Details: fo fleet <id>" % len(rows) + hint
    return out, data


@command("fleet", "fleet <fleet>", "details of a fleet and each of its ships", "Ships and fleets")
def cmd_fleet(ctx, args):
    need(args, 1, "fleet")
    fid = resolve(args[0], "fleet")[1]
    fi = m.fleet_info(fid)
    lines = [
        "Fleet %s [%d] | owner: %s | %s" % (fi["name"], fid, m.owner_label(fi["owner"]) if fi["owner"] >= 0 else ("monster" if fi["has_monsters"] else "unowned"), fleet_where(fi)),
        "  %d ship(s), role %s | damage/bout %s | HP %s/%s | speed %s | fuel %s/%s | stance %s | stealth %s | detection range %s"
        % (
            fi["n_ships"],
            fi["role"],
            fnum(fi["damage_per_bout"]),
            fnum(fi["structure"]),
            fnum(fi["max_structure"]),
            fnum(fi["speed"], 0),
            fnum(fi["fuel"]),
            fnum(fi["max_fuel"]),
            fi["aggression"].replace("FLEET_", "").lower(),
            fnum(fi["stealth"]),
            fnum(fi["detection"]),
        ),
    ]
    if fi["owner"] != m.my_id() and fi["last_seen"] < fo.currentTurn():
        lines.append("  NOTE: not currently visible; last seen on turn %d." % fi["last_seen"])
    for f_ in m.fields_at(fi["x"], fi["y"]):
        extra = ""
        if f_["type"] == "FLD_VOID_RIFT" or f_["type"].startswith("FLD_NEBULA"):
            extra = " Its speed in open space is %s." % fnum(m.base_speed(fi["speed"], fi["x"], fi["y"]), 0)
        lines.append("  INSIDE A FIELD: %s [%d] - %s.%s The numbers shown already include this; they return to normal the turn after the fleet has left the field (`fo galaxy --fields`)."
                     % (f_["name"], f_["id"], f_["effect"], extra))
    if fi.get("structure_next", fi["structure"]) > fi["structure"] + 0.05:
        trig = []
        try:
            if fi["owner"] == m.my_id() and fi["system"] >= 0 and (fi.get("dest", -1) < 0 or fi.get("dest") == fi["system"]):
                trig = combat_triggers(fi["system"])
        except Exception:
            trig = []
        if trig:
            lines.append("  HP shown is what the ships have if they fight THIS turn. A repair of +%s HP (-> %s/%s) is possible at the end of this turn, BUT ships that take part in a combat "
                         "are not repaired that turn, and a combat is expected here: %s."
                         % (fnum(fi["structure_next"] - fi["structure"]), fnum(fi["structure_next"]), fnum(fi["max_structure"]), "; ".join(trig)))
        else:
            lines.append("  HP shown is what the ships have if they fight THIS turn. Repair pending at the end of this turn (drydock, self-repairing hull, techs): +%s HP -> %s/%s "
                         "(only if the fleet is not in a combat this turn)."
                         % (fnum(fi["structure_next"] - fi["structure"]), fnum(fi["structure_next"]), fnum(fi["max_structure"])))
    rows = [ship_row(si) for si in fi["ships"]]
    lines.append(table(rows, SHIP_HEADER, indent="  "))
    if fi["owner"] == m.my_id():
        lines.append("  Orders: fo move %d <system> | fo stance %d <passive|defensive|obstructive|aggressive> | fo split / fo merge" % (fid, fid))
    return "\n".join(lines), fi


SHIP_HEADER = ["ship", "design", "hull", "HP", "shield", "weapons (dmg x shots)", "speed", "fuel", "troops", "colony", "species", "notes"]


def ship_row(si):
    weapons = ", ".join("%s x%d" % (fnum(d), s) for d, s, _ in si["attacks"])
    if si["fighters"]["capacity"]:
        weapons += " + %s fighters of %s dmg each" % (fnum(si["fighters"]["capacity"]), fnum(si["fighters"]["damage"]))
    notes = []
    if si["ordered_colonize"] >= 0:
        notes.append("will colonize %s" % m.ref(si["ordered_colonize"]))
    if si["ordered_invade"] >= 0:
        notes.append("will invade %s" % m.ref(si["ordered_invade"]))
    if si["ordered_scrapped"]:
        notes.append("being scrapped")
    colony = ""
    if si["can_colonize"]:
        colony = "outpost" if si["colony_capacity"] == 0 else "colony pop %s" % fnum(si["colony_capacity"])
    return [
        "%s [%d]" % (si["name"], si["id"]),
        si["design"],
        si["hull"],
        "%s/%s" % (fnum(si["structure"]), fnum(si["max_structure"])),
        fnum(si["shield"]),
        weapons,
        fnum(si["speed"], 0),
        "%s/%s" % (fnum(si["fuel"]), fnum(si["max_fuel"])),
        fnum(si["troops"]) if si["troops"] else "",
        colony,
        si["species"].replace("SP_", ""),
        "; ".join(notes),
    ]


@command("ship", "ship <ship>", "details of one ship: design, parts, meters", "Ships and fleets")
def cmd_ship(ctx, args):
    need(args, 1, "ship")
    shid = resolve(args[0], "ship")[1]
    si = m.ship_info(shid)
    lines = [
        "Ship %s [%d] | owner %s | fleet %s | at %s" % (si["name"], shid, m.owner_label(si["owner"]), m.ref(si["fleet"]), m.ref(si["system"]) if si["system"] >= 0 else "in transit"),
        "  design: %s [design %d] | hull %s | parts: %s" % (si["design"], si["design_id"], named(si["hull"]), ", ".join(named(p) for p in si["parts"]) or "none"),
        "  HP %s/%s | shield %s | speed %s | fuel %s/%s | detection %s | stealth %s | age %s turns"
        % (fnum(si["structure"]), fnum(si["max_structure"]), fnum(si["shield"]), fnum(si["speed"], 0), fnum(si["fuel"]), fnum(si["max_fuel"]), fnum(si["detection"]), fnum(si["stealth"]), si["age"] if si["age"] is not None else "?"),
    ]
    if si["attacks"]:
        lines.append("  weapons: " + ", ".join("%s: %s dmg x %d shots/bout" % (uname(p), fnum(d), s) for d, s, p in si["attacks"]) + " => %s damage per bout" % fnum(si["damage_per_bout"]))
    if si["fighters"]["capacity"]:
        lines.append("  fighters: %s in hangars, %s damage each, launch %s per bout" % (fnum(si["fighters"]["capacity"]), fnum(si["fighters"]["damage"]), fnum(si["fighters"]["launch_rate"])))
    if si["troops"]:
        lines.append("  troops: %s (can invade planets)" % fnum(si["troops"], 2))
    if si["can_colonize"]:
        lines.append("  colonisation: %s; crew species %s" % ("outpost pod (no population)" if si["colony_capacity"] == 0 else "colony pod with %s population" % fnum(si["colony_capacity"]), si["species"] or "none"))
    return "\n".join(lines), si


def own_fleet(tok):
    fid = resolve(tok, "fleet")[1]
    f = m.universe().getFleet(fid)
    if not f.ownedBy(m.my_id()):
        raise CommandError("fleet %s is not yours" % m.ref(fid))
    return fid, f


@command(
    "move",
    "move <fleet>[,<fleet>...] <system> [--safe] [--via SYSTEM[,SYSTEM...]]",
    "order a fleet to move to a system (shortest known route; --safe avoids known threats, --via picks the route)",
    "Ships and fleets",
    mutating=True,
    long="""The fleet follows starlanes; it keeps moving over several turns until it arrives. Ordering a move to the
system the fleet is in cancels movement. The reply shows route, ETA and fuel use. Fleets cannot move without fuel
outside your supply range (fuel regenerates slowly, and fully inside supply).
--safe      take the shortest route that does not pass through any system with known armed hostiles
            (aggressive/obstructive monsters and enemy fleets, hostile armed planets); fails if there is none.
--via A,B   fly through the given systems in that order.
Such routes are flown as legs: the interface re-issues the move at each intermediate stop for you.""",
)
def cmd_move(ctx, args):
    via = pop_opt(args, "--via", None)
    safe = pop_flag(args, "--safe")
    need(args, 2, "move")
    if "," in args[0]:
        toks = [x for x in args[0].split(",") if x]
        for tok in toks:  # check everything before ordering anything: an ERROR must mean nothing was ordered
            own_fleet(tok)
        resolve(args[1], "system")
        outs = []
        for tok in toks:
            try:
                outs.append(cmd_move(ctx, [tok, args[1]] + (["--via", via] if via else []) + (["--safe"] if safe else [])))
            except CommandError as e_:
                outs.append("NOT MOVED: fleet %s: %s" % (tok, e_))
        etas = set(re.findall(r"ETA (?:about )?(\d+) turn", "\n".join(outs)))
        if len(etas) > 1:
            outs.append("NOTE: these fleets arrive on different turns (ETAs: %s). To arrive together, `fo merge` them first (a fleet moves at the speed of its slowest ship) or start the faster ones later."
                        % ", ".join(sorted(etas, key=int)))
        return "\n".join(outs)
    fid, f = own_fleet(args[0])
    sid = resolve(args[1], "system")[1]
    u = m.universe()
    if f.speed <= 0 and sid != f.systemID:
        raise CommandError("fleet %s cannot move: its speed is 0 (an immobile design such as an outpost base can only be used in the system where it was built)" % m.ref(fid))
    wp_store = ctx.bridge.persist.setdefault("waypoints", {})
    if via or safe:
        return move_routed(ctx, fid, f, sid, [resolve(x, "system")[1] for x in via.split(",") if x] if via else [], safe)
    wp_store.pop(str(fid), None)
    warn = []
    lead = 0.0
    if f.systemID >= 0:
        start = f.systemID
    else:
        # in transit: the engine always continues to the next system on the lane first (no reversing mid-lane)
        start = f.nextSystemID
        ns = u.getSystem(start)
        lead = math.hypot(ns.x - f.x, ns.y - f.y) if ns else 0.0
    path, dist = ([start], 0.0) if start == sid else m.route(start, sid)
    if not path:
        raise CommandError("no known starlane route from %s to %s" % (m.ref(start), m.ref(sid)))
    dist += lead
    sup = m.supplied_systems()
    # 1 fuel is used each time the fleet LEAVES (or passes through) a system outside its supply network
    fuel_needed = sum(1 for s_ in path[:-1] if s_ not in sup)
    if fuel_needed > m.fleet_fuel(f) + 0.001:
        warn.append("WARNING: the route needs %d fuel but the fleet has %s; it will stop when fuel runs out." % (fuel_needed, fnum(m.fleet_fuel(f))))
    prev_dest = f.finalDestinationID
    res = fo.issueFleetMoveOrder(fid, sid)
    held_ = ctx.bridge.persist.get("held") or []
    if res and fid in held_ and sid != f.systemID:
        held_.remove(fid)
        warn.append("NOTE: fleet %s was on hold (`fo hold`); this order ends the hold. If you undo the order, hold it again with `fo hold %d`." % (m.ref(fid), fid))
    expl_ = ctx.bridge.persist.get("explore") or []
    if res and fid in expl_:
        expl_.remove(fid)
        warn.append("NOTE: fleet %s was on auto-explore; your move order ends that (`fo explore %d` restarts it)." % (m.ref(fid), fid))
    ctx.record("move fleet %s to %s" % (m.ref(fid), m.ref(sid)), res, key=("move", fid))
    if prev_dest >= 0 and prev_dest != sid:
        ctx.counter = ["move", fid, prev_dest]
    elif f.systemID >= 0 and f.systemID != sid:
        ctx.counter = ["move", fid, f.systemID]
    if not res:
        raise CommandError("move order rejected by the game (fleet %s to %s). The destination may be unreachable." % (m.ref(fid), m.ref(sid)))
    eta, slowed = m.travel_turns(m.route_points(f, path), f.speed) if f.speed > 0 else (None, [])
    plain_eta = int(math.ceil(dist / f.speed - 1e-6)) if f.speed > 0 else None
    here_fields = [f_ for f_ in m.fields_at(f.x, f.y) if f_ in slowed]
    jumps = len(path) - 1 + (1 if f.systemID < 0 else 0)
    risky = supply_at_risk(path[:-1])
    if risky:
        warn.append("NOTE: fuel %d is what the route costs as supply stands NOW. %s %s in your supply but border%s another empire's supply (%s); if supply there changes hands "
                    "while you fly, the route costs up to %d fuel." % (fuel_needed, ", ".join(m.ref(x_) for x_ in risky), "is" if len(risky) == 1 else "are", "s" if len(risky) == 1 else "",
                                                                       ", ".join(sorted(set(risky.values()))), fuel_needed + len(risky)))
        if fuel_needed + len(risky) > m.fleet_fuel(f) + 0.001 and fuel_needed <= m.fleet_fuel(f) + 0.001:
            warn.append("WARNING: in that case the fleet's fuel (%s) is NOT enough, and with 0 fuel it cannot leave an unsupplied system." % fnum(m.fleet_fuel(f)))
    if slowed:
        warn.append("NOTE: %s on the route: the ETA counts the lower speed inside (base speed %s%s); it would be %s turn(s) in open space. Fields drift, so allow a turn or two."
                    % ("; ".join("%s [%d] (%s)" % (f_["name"], f_["id"], f_["effect"]) for f_ in slowed), fnum(m.base_speed(f.speed, f.x, f.y), 0),
                       ", the fleet is inside one now" if here_fields else "", plain_eta))
    if f.systemID >= 0 and start == sid:
        lines = ["OK: fleet %s stays at %s (movement cancelled)." % (m.ref(fid), m.ref(sid))]
    else:
        lines = ["OK: fleet %s will move to %s: %d jump%s, %s uu, ETA %s turn%s (speed %s), fuel needed %d of %s."
                 % (m.ref(fid), m.ref(sid), jumps, "" if jumps == 1 else "s", fnum(dist), eta, "" if eta == 1 else "s", fnum(f.speed, 0), fuel_needed, fnum(m.fleet_fuel(f)))]
        if f.systemID < 0:
            lines.append("  the fleet is in transit (%s uu before %s): it first completes the current lane, ships cannot reverse mid-lane" % (fnum(lead), m.ref(start)))
        lines.append("  route: " + ("(in transit) -> " if f.systemID < 0 else "") + " -> ".join(m.ref(s_) for s_ in path))
    # known armed hostiles on the way
    fi = m.fleet_info(fid)
    check = [s_ for s_ in (path if f.systemID < 0 else path[1:])]
    for s_ in check:
        thr = system_threats(s_)
        if thr:
            warn.append("WARNING: armed hostiles at %s%s: %s." % (m.ref(s_), " (DESTINATION)" if s_ == sid else " (on the route; an obstructive/aggressive enemy stops and fights you there)", threats_text(thr, 4)))
    try:
        inb = inbound_threats(check)
        for s_, rows in inb.items():
            for _fid, txt in rows:
                warn.append("WARNING: armed hostile on the way to %s%s: %s. Status lists it as THREAT; your fleet arrives in %s turn(s)%s."
                            % (m.ref(s_), " (DESTINATION)" if s_ == sid else " (on your route)", txt, eta if s_ == sid else "<= %s" % eta,
                               "" if fi.get("damage_per_bout", 0) > 0 else " - this fleet is UNARMED"))
    except Exception:
        pass
    if not m.me().hasExploredSystem(sid) and not any("(DESTINATION)" in w for w in warn):
        foes = [d_ for d_ in m.empires() if not d_["is_me"] and m.diplo_status(d_["id"]) == "war" and sid in m.supplied_systems(d_["id"])]
        if foes:
            warn.append("WARNING: the destination %s has never been explored and lies inside the supply range of %s (at war with you): expect defended planets or warships there that you cannot see yet. "
                        "Unarmed ships are usually shot on arrival." % (m.ref(sid), ", ".join(m.owner_label(d_["id"]) for d_ in foes)))
    try:
        if any("(DESTINATION)" in w for w in warn) and fi.get("damage_per_bout", 0) > 0:
            est, _d = combat_estimate(sid, [fid])
            if est:
                warn.append("  estimate if you fight there: " + _d["headline"] + "  (details: `fo simulate %d --with %d`)" % (sid, fid))
    except Exception:
        pass
    if any(w.startswith(("WARNING: armed", "WARNING: armed hostile on the way")) for w in warn):
        warn.append("  your fleet: %s dmg/bout, %s HP, stance %s. Compare before going in (`fo fleet %d`); undo with `fo move %d %s`."
                    % (fnum(fi.get("damage_per_bout", 0)), fnum(fi.get("structure", 0)), fi["aggression"].replace("FLEET_", "").lower(), fid, fid,
                       prev_dest if prev_dest >= 0 and prev_dest != sid else (f.systemID if f.systemID >= 0 else start)))
    lines += warn
    return "\n".join(lines)


def dangerous_systems():
    """Systems with known armed hostiles that would attack (non-passive fleets/monsters, hostile planets)."""
    out = set()
    for sid in m.universe().systemIDs:
        if any(t_["stance"] != "passive" for t_ in system_threats(sid)):
            out.add(sid)
    return out


def route_avoiding(start, dest, avoid):
    """Shortest known starlane path that does not enter the systems in `avoid` (start and dest are always allowed)."""
    import heapq

    u = m.universe()
    me = m.my_id()
    dist = {start: 0.0}
    prev = {}
    heap = [(0.0, start)]
    while heap:
        d, cur = heapq.heappop(heap)
        if cur == dest:
            break
        if d > dist.get(cur, 1e18):
            continue
        for nb, ln in m.system_neighbors(cur).items():
            nb = int(nb)
            if nb in avoid and nb != dest:
                continue
            nd = d + float(ln)
            if nd < dist.get(nb, 1e18):
                dist[nb] = nd
                prev[nb] = cur
                heapq.heappush(heap, (nd, nb))
    if dest not in dist:
        return [], 0.0
    path = [dest]
    while path[-1] != start:
        path.append(prev[path[-1]])
    path.reverse()
    return path, round(dist[dest], 1)


def move_routed(ctx, fid, f, sid, via, safe):
    """Move along a route that differs from the engine's shortest path, by flying it as a chain of waypoints."""
    u = m.universe()
    start = f.systemID if f.systemID >= 0 else f.nextSystemID
    avoid = (dangerous_systems() - {start}) if safe else set()
    stops = via + [sid]
    path = [start]
    for stop in stops:
        if safe and stop in avoid and stop != sid:
            raise CommandError("--via %s conflicts with --safe: known armed hostiles are there (`fo system %d`)" % (m.ref(stop), stop))
        leg, _d = route_avoiding(path[-1], stop, avoid) if safe else m.route(path[-1], stop)
        if not leg:
            if safe:
                raise CommandError("no known route from %s to %s that avoids all systems with known armed hostiles (%s). Without --safe: `fo path %d %d`."
                                   % (m.ref(path[-1]), m.ref(stop), ", ".join(m.ref(x) for x in sorted(avoid)[:8]) or "none", path[-1], stop))
            raise CommandError("no known starlane route from %s to %s" % (m.ref(path[-1]), m.ref(stop)))
        path += leg[1:]
    # waypoints: the fewest stops such that the engine's own shortest path between them follows this route
    wps = []
    i = 0
    while i < len(path) - 1:
        j = len(path) - 1
        while j > i + 1 and m.route(path[i], path[j])[0] != path[i:j + 1]:
            j -= 1
        wps.append(path[j])
        i = j
    for stop in via:  # the fleet must really stop at explicit --via systems only if the route needs it; keep it simple: no forced stop
        pass
    if not wps:
        raise CommandError("fleet %s is already at %s" % (m.ref(fid), m.ref(sid)))
    sup = m.supplied_systems()
    fuel_needed = sum(1 for s_ in path[:-1] if s_ not in sup)
    res = fo.issueFleetMoveOrder(fid, wps[0])
    for key in ("held", "explore"):
        lst_ = ctx.bridge.persist.get(key) or []
        if res and fid in lst_:
            lst_.remove(fid)
    ctx.record("move fleet %s to %s along the route %s" % (m.ref(fid), m.ref(sid), " -> ".join(str(x) for x in path)), res, key=("move", fid))
    if f.systemID >= 0:
        ctx.counter = ["move", fid, f.systemID]
    if not res:
        raise CommandError("move order rejected by the game (fleet %s to %s)" % (m.ref(fid), m.ref(wps[0])))
    store = ctx.bridge.persist.setdefault("waypoints", {})
    if len(wps) > 1:
        store[str(fid)] = wps
    else:
        store.pop(str(fid), None)
    eta = 0
    lead = 0.0
    if f.systemID < 0:
        ns = u.getSystem(start)
        lead = math.hypot(ns.x - f.x, ns.y - f.y) if ns else 0.0
    prev = start
    for k, w in enumerate(wps):
        seg = path[path.index(prev):path.index(w) + 1]
        d_ = m.path_length(seg) + (lead if k == 0 else 0.0)
        eta += int(math.ceil(d_ / f.speed - 1e-6)) if f.speed > 0 else 0
        prev = w
    total = m.path_length(path) + lead
    lines = ["OK: fleet %s will move to %s along a %s route: %d jumps, %s uu, ETA about %d turns (speed %s), fuel needed %d of %s."
             % (m.ref(fid), m.ref(sid), "threat-avoiding" if safe else "chosen", len(path) - 1, fnum(total), eta, fnum(f.speed, 0), fuel_needed, fnum(m.fleet_fuel(f))),
             "  route: " + " -> ".join(m.ref(s_) for s_ in path)]
    if len(wps) > 1:
        lines.append("  flown as %d legs with stops at %s: the interface re-issues the move at each stop automatically (visible in `fo orders`); "
                     "a stop ends that turn's movement, so this takes a little longer than the distance suggests. Any new `fo move` for the fleet cancels the rest of the route."
                     % (len(wps), ", ".join(m.ref(w) for w in wps[:-1])))
    direct, ddist = m.route(start, sid)
    if direct and direct != path:
        lines.append("  (the direct route would be %d jumps, %s uu: %s)" % (len(direct) - 1, fnum(ddist), " -> ".join(str(x) for x in direct)))
    if fuel_needed > m.fleet_fuel(f) + 0.001:
        lines.append("WARNING: the route needs %d fuel but the fleet has %s; it will stop when fuel runs out." % (fuel_needed, fnum(m.fleet_fuel(f))))
    for s_ in path[1:]:
        thr = system_threats(s_)
        if thr:
            lines.append("WARNING: armed hostiles at %s%s: %s." % (m.ref(s_), " (DESTINATION)" if s_ == sid else " (on the route)", "; ".join(x["text"] for x in thr[:4])))
    return "\n".join(lines)


def waypoint_step(bridge):
    """Sends fleets that fly a multi-leg route (fo move --via/--safe) on to their next waypoint. Returns notes."""
    store = bridge.persist.get("waypoints") or {}
    notes = []
    if not store:
        return notes
    u = m.universe()
    ctx = Ctx(bridge, ["move", "(route)"], {})
    for key in list(store):
        fid = int(key)
        wps = store[key]
        f = u.getFleet(fid)
        if not f or m.is_destroyed(fid) or not f.ownedBy(m.my_id()) or f.empty:
            store.pop(key)
            notes.append("fleet [%d], which was flying a multi-leg route to %s, no longer exists" % (fid, m.ref(wps[-1])))
            continue
        if f.systemID == wps[0]:
            wps.pop(0)
            if not wps:
                store.pop(key)
                continue
            thr = [t_ for t_ in system_threats(wps[0]) if t_["stance"] != "passive"]
            res = fo.issueFleetMoveOrder(fid, wps[0])
            ctx.record("route: fleet %s continues to %s (final destination %s)" % (m.ref(fid), m.ref(wps[0]), m.ref(wps[-1])), res, key=("move", fid))
            if thr:
                notes.append("fleet %s continues its route to %s where armed hostiles are now known: %s" % (m.ref(fid), m.ref(wps[0]), "; ".join(x["text"] for x in thr[:2])))
        elif f.finalDestinationID != wps[0]:
            store.pop(key)  # the fleet was given other orders
    return notes


def flanking_bonus(ship_id):
    """Per-shot damage that the Flanking policy currently adds to a ship of mine (0 if none). The bonus is conditional
    (ship stood still in a system where I had more armed ships than the enemy), so it must not be assumed for an attack."""
    try:
        if "PLC_FLANKING" not in set(m.me().adoptedPolicies):
            return 0.0
        boost = fo.getNamedReal("PLC_FLANKING_DAMAGE_BOOST")
        sh = m.universe().getShip(ship_id)
        if not sh or boost <= 0:
            return 0.0
        real = m.design_real(sh.designID, sh.speciesName or None) or {}
        base = dict((pn, v_[0]) for pn, v_ in (real.get("parts") or {}).items())
        for pn in ("SR_WEAPON_1_1", "SR_WEAPON_2_1", "SR_WEAPON_3_1", "SR_WEAPON_4_1"):
            if pn in base:
                diff = sh.currentPartMeterValue(M.capacity, pn) - base[pn]
                if abs(diff - boost) < 0.05:
                    return float(boost)
    except Exception:
        pass
    return 0.0


def turns_to(f, sid):
    """Turns a fleet needs to reach system sid at its present speed (None if unknown, 0 if it is there)."""
    u = m.universe()
    try:
        if f.systemID == sid:
            return 0
        if f.speed <= 0:
            return None
        if f.systemID >= 0:
            start, lead = f.systemID, 0.0
        else:
            start = f.nextSystemID
            ns = u.getSystem(start)
            lead = math.hypot(ns.x - f.x, ns.y - f.y) if ns else 0.0
        dist = lead if start == sid else lead + m.path_length(list(u.shortestPath(start, sid, m.my_id())))
        if start != sid and dist <= lead:
            return None
        return max(1, int(math.ceil(dist / f.speed - 1e-6)))
    except Exception:
        return None


def inbound_hostiles(sid):
    """Armed hostile fleets that are visible now, not at system sid, and flying to it: [(fleet id, turns or None)]."""
    u = m.universe()
    out = []
    for fid in m.visible_foreign_fleet_ids():
        f = u.getFleet(fid)
        if not f or f.empty or f.systemID == sid or m.is_destroyed(fid):
            continue
        if sid not in (f.nextSystemID, f.finalDestinationID):
            continue
        if f.owner >= 0 and m.diplo_status(f.owner) in ("peace", "allied"):
            continue
        fi = m.fleet_info(fid)
        if fi.get("damage_per_bout", 0) <= 0 and not any(s_["fighters"]["capacity"] for s_ in fi.get("ships", [])):
            continue
        out.append((fid, turns_to(f, sid)))
    return out


def combat_triggers(sid, my_fleet_ids=None):
    """Why a combat will take place at a system this turn with the present stances, following the engine's rule: a combat
    starts when a party with an ARMED AGGRESSIVE fleet there sees a planet or a fleet of a party it is at war with. Monsters
    and native (unowned, populated) planets count as at war with everybody. Returns a list of reasons (empty: no combat
    expected from what is known)."""
    u = m.universe()
    s = u.getSystem(sid)
    if not s:
        return []
    me = m.my_id()
    turn = fo.currentTurn()
    reasons = []
    mine = []
    for fid in (my_fleet_ids if my_fleet_ids is not None else s.fleetIDs):
        f = u.getFleet(fid)
        if f and f.ownedBy(me) and not f.empty and not m.is_destroyed(fid):
            mine.append(f)
    my_aggr = [f for f in mine if f.hasArmedShips and str(f.aggression).endswith("AGGRESSIVE")]
    hostile_planets, native_planets = [], []
    for pid in s.planetIDs:
        pl = u.getPlanet(pid)
        if not pl or pl.ownedBy(me):
            continue
        if pl.unowned:
            if pl.speciesName and m.visibility(pid) in ("partial", "full") and m.partial_seen_turn(pid) >= turn:
                native_planets.append(pid)
        elif m.diplo_status(pl.owner) == "war":
            hostile_planets.append(pid)
    foreign = []
    for fid in s.fleetIDs:
        f = u.getFleet(fid)
        if not f or f.empty or f.ownedBy(me) or m.is_destroyed(fid):
            continue
        fi = m.fleet_info(fid)
        if fi["last_seen"] < turn:
            continue
        if f.owner >= 0 and m.diplo_status(f.owner) != "war":
            continue
        foreign.append((fid, f, fi))
    if my_aggr:
        who = ", ".join(m.ref(f.id) for f in my_aggr[:3])
        if hostile_planets:
            reasons.append("your aggressive fleet %s attacks the enemy planet %s" % (who, ", ".join(m.ref(x) for x in hostile_planets[:3])))
        if native_planets:
            reasons.append("your AGGRESSIVE fleet %s attacks the native planet %s every turn (natives count as hostile for aggressive fleets; "
                           "`fo stance <fleet> obstructive` stops that)" % (who, ", ".join(m.ref(x) for x in native_planets[:3])))
        if foreign:
            reasons.append("your aggressive fleet %s attacks %s" % (who, ", ".join(("monster " if f.owner < 0 else "") + m.ref(fid) for fid, f, _fi in foreign[:3])))
    if mine:
        for fid, f, fi in foreign:
            if fi.get("damage_per_bout", 0) > 0 and fi["aggression"].endswith("AGGRESSIVE"):
                reasons.append("the aggressive %s %s attacks you if it can see your ships" % ("monster" if f.owner < 0 else "enemy fleet", m.ref(fid)))
                break
    return reasons


def _sim_units(sid, with_fleets, against=(), inbound=True):
    """Units for a combat estimate at system sid: (mine, hostile, notes, flags)."""
    u = m.universe()
    me = m.my_id()
    turn = fo.currentTurn()
    mine, foes, notes = [], [], []
    flags = {"stale": 0, "inbound": [], "natives": [], "unknown_planets": 0, "flank_dropped": 0.0}
    sysobj = u.getSystem(sid)
    my_fleets = set(with_fleets)
    for fid in sysobj.fleetIDs:
        f = u.getFleet(fid)
        if not f or f.empty or m.is_destroyed(fid):
            continue
        if f.ownedBy(me):
            my_fleets.add(fid)
    present = i_am_present(sid)

    def ship_units(fid, side, label, drop_flank=False):
        fi = m.fleet_info(fid)
        for si in fi["ships"]:
            fb = flanking_bonus(si["id"]) if drop_flank else 0.0
            shots, flak = [], 0
            for d_, n_, pn in si["attacks"]:
                if pn in m.FLAK_PARTS:
                    flak += n_
                else:
                    shots += [max(0.0, d_ - (fb if pn.startswith("SR_WEAPON_") else 0.0))] * n_
            if fb:
                flags["flank_dropped"] = fb
            ft = si.get("fighters") or {}
            cap = int(ft.get("capacity") or 0)
            side.append({"id": si["id"], "name": "%s [%d]" % (si["name"], si["id"]), "kind": "ship", "hp": si["structure"], "shield": si["shield"],
                         "shots": shots, "flak": flak, "label": label, "troops": si.get("troops", 0),
                         "hangar": cap, "launch": int(ft.get("launch_rate") or 0) if cap else 0, "fdmg": float(ft.get("damage") or 0) if cap else 0.0,
                         "ftargets": ft.get("targets", "ships+fighters")})
        return fi

    for fid in sorted(my_fleets):
        f = u.getFleet(fid)
        eta = turns_to(f, sid) if f else 0
        ship_units(fid, mine, "ME", drop_flank=bool(eta and eta > 1))
    aggressive = any(u.getFleet(fid) and u.getFleet(fid).hasArmedShips and str(u.getFleet(fid).aggression).endswith("AGGRESSIVE") for fid in my_fleets)
    if flags["flank_dropped"]:
        notes.append("Flanking bonus (+%s per shot, shown on your parked ships) is NOT counted for the fleets that need more than one turn to get here: "
                     "it only applies to ships that stood still in a system with more armed ships than the enemy, and is lost in transit" % fnum(flags["flank_dropped"]))
    elif any(flanking_bonus(x_["id"]) for x_ in mine if x_["kind"] == "ship"):
        notes.append("your weapon damage includes the Flanking bonus your ships have right now; it stays only while they stand still with more armed ships than the enemy has here")

    def add_foreign(fid, why=None):
        f = u.getFleet(fid)
        fi = m.fleet_info(fid)
        if fi["last_seen"] < turn:
            flags["stale"] = max(flags["stale"], turn - fi["last_seen"])
            notes.append("fleet %s is REMEMBERED from turn %d (%d turns ago): it may have left, been reinforced, repaired or grown since (monsters such as Dyson Forests "
                         "and Krill swarms gain HP over time)" % (m.ref(fid), fi["last_seen"], turn - fi["last_seen"]))
        if why:
            notes.append(why)
        ship_units(fid, foes, "monster" if f.owner < 0 else m.owner_label(f.owner))

    seen_foreign = set()
    for fid in sysobj.fleetIDs:
        f = u.getFleet(fid)
        if not f or f.empty or f.ownedBy(me) or m.is_destroyed(fid):
            continue
        if f.owner >= 0 and m.diplo_status(f.owner) in ("peace", "allied"):
            continue
        if m.fleet_info(fid)["last_seen"] < turn and present:
            continue
        seen_foreign.add(fid)
        add_foreign(fid)
    for fid in against:
        if fid not in seen_foreign:
            seen_foreign.add(fid)
            add_foreign(fid, "fleet %s added on your request (--against)" % m.ref(fid))
    for fid, eta in inbound_hostiles(sid):
        if fid in seen_foreign:
            continue
        fi = m.fleet_info(fid)
        desc = "%s fleet %s (%d ship%s, %s dmg/bout, %s HP) is flying here%s" % (
            "monster" if u.getFleet(fid).owner < 0 else m.owner_label(u.getFleet(fid).owner), m.ref(fid), fi["n_ships"], "" if fi["n_ships"] == 1 else "s",
            fnum(fi.get("damage_per_bout", 0)), fnum(fi.get("structure", 0)), (", expected in about %d turn%s" % (eta, "" if eta == 1 else "s")) if eta else "")
        if inbound:
            seen_foreign.add(fid)
            flags["inbound"].append(fid)
            add_foreign(fid, "INCLUDED as if it were here: " + desc + " (leave it out with --no-inbound)")
        else:
            notes.append("NOT included (--no-inbound): " + desc)
    for pid in sysobj.planetIDs:
        pl = u.getPlanet(pid)
        if not pl:
            continue
        if pl.ownedBy(me):
            mine.append({"id": pid, "name": m.ref(pid), "kind": "planet", "pshield": m.cur(pl, M.shield), "pdef": m.cur(pl, M.defense), "pcon": m.cur(pl, M.construction),
                         "label": "ME", "troops": m.cur(pl, M.troops)})
            continue
        owner = pl.owner
        rec = combat_owner(pid) if pl.unowned else None
        if rec:
            owner = rec["owner"]
        if owner >= 0 and m.diplo_status(owner) in ("peace", "allied"):
            continue
        if owner < 0:
            # natives: the engine lets AGGRESSIVE armed fleets attack every visible populated unowned planet, and it shoots back
            if not pl.speciesName:
                continue
            tot = m.cur(pl, M.defense) + m.cur(pl, M.shield) + m.cur(pl, M.construction)
            if not aggressive:
                if m.cur(pl, M.defense) > 0:
                    notes.append("native planet %s (defence %s, shield %s) is left out: natives only fight fleets whose stance is AGGRESSIVE, and none of yours here is"
                                 % (m.ref(pid), fnum(m.cur(pl, M.defense)), fnum(m.cur(pl, M.shield))))
                continue
            flags["natives"].append(pid)
            notes.append("native planet %s is INCLUDED because a fleet of yours is aggressive (aggressive fleets attack natives every turn; use obstructive to leave them alone)" % m.ref(pid))
            if tot <= 0:
                notes.append("native planet %s has no defence, shield or infrastructure left: the 'fight' is a formality but it still counts as combat (no repair, no supply growth)" % m.ref(pid))
        pdef, psh, pcon = m.cur(pl, M.defense), m.cur(pl, M.shield), m.cur(pl, M.construction)
        if rec:
            pdef = max(pdef, rec["dmg"])
            flags["unknown_planets"] += 1
            notes.append("planet %s was never scanned: only its attack seen in combat (%s/bout) is used; its real defence/shield is UNKNOWN (probably much higher)" % (m.ref(pid), fnum(rec["dmg"])))
        elif m.partial_seen_turn(pid) < turn:
            flags["stale"] = max(flags["stale"], turn - m.partial_seen_turn(pid))
            mdef, msh = m.cur(pl, M.maxDefense), m.cur(pl, M.maxShield)
            if mdef > pdef or msh > psh:
                notes.append("planet %s: values REMEMBERED from turn %d (defence %s, shield %s then). An undisturbed planet regrows them, so the estimate assumes "
                             "the remembered MAXIMUM (defence %s, shield %s); the owner may have raised the maximum since. Scout first for real numbers."
                             % (m.ref(pid), m.partial_seen_turn(pid), fnum(pdef), fnum(psh), fnum(mdef), fnum(msh)))
                pdef, psh = max(pdef, mdef), max(psh, msh)
            else:
                notes.append("planet %s: values REMEMBERED from turn %d (defence %s, shield %s = its known maximum); the owner may have raised them since"
                             % (m.ref(pid), m.partial_seen_turn(pid), fnum(pdef), fnum(psh)))
        foes.append({"id": pid, "name": m.ref(pid), "kind": "planet", "pshield": psh, "pdef": pdef, "pcon": pcon,
                     "label": "natives" if owner < 0 else m.owner_label(owner), "troops": m.cur(pl, M.troops)})
    for x_ in mine + foes:
        if x_["kind"] == "planet":
            x_["hp"] = x_["pshield"] + x_["pdef"] + x_["pcon"]
    return mine, foes, notes, flags


def simulate_combat(mine, foes, runs=300, bouts=4):
    """Monte-Carlo estimate of one turn of combat with the engine's rules: all shots of a bout are simultaneous; every
    weapon fires once per bout at a random enemy ship or planet (planets are targets while they have defence, shield or
    infrastructure); a ship's shield is subtracted from every weapon shot; planets shoot one shot per bout with their
    current defence, at ships only, and take damage on shield, then defence, then infrastructure; hangars launch
    `launch` fighters per bout, a fighter attacks from the bout after its launch and ignores ship shields; flak and
    fighters that may target fighters destroy one enemy fighter per hit."""
    import random

    rng = random.Random(12345)
    keys = ("my_lost", "foe_lost", "my_hp", "foe_hp", "my_wipe", "foe_wipe", "my_dealt", "foe_dealt", "my_fighter_dealt", "foe_fighter_dealt", "my_troops_left", "bouts")
    acc = dict((k, 0.0) for k in keys)
    planet_acc = {}

    def alive(x_):
        return x_["cur"] > 0

    for _r in range(runs):
        a = [dict(x_, cur=x_["hp"], left=x_.get("hangar", 0)) for x_ in mine]
        b = [dict(x_, cur=x_["hp"], left=x_.get("hangar", 0)) for x_ in foes]
        fl = {"a": [], "b": []}  # fighters in flight: [damage, targets]
        nb = 0
        for bout in range(bouts):
            la = [x_ for x_ in a if alive(x_)]
            lb = [x_ for x_ in b if alive(x_)]
            if not la or not lb:
                break

            def can_fire(side, key):
                return any((x_["kind"] == "ship" and (x_["shots"] or (x_["left"] > 0 and x_["launch"] > 0 and x_["fdmg"] > 0))) or (x_["kind"] == "planet" and x_["pdef"] > 0) for x_ in side) or bool(fl[key])

            if not can_fire(la, "a") and not can_fire(lb, "b"):
                break
            nb += 1
            hits = []     # (target, damage, ignores shield, key, by fighter)
            kills = {"a": 0, "b": 0}  # fighters of that side shot down this bout
            new = {"a": [], "b": []}
            for side, other, sk, ok, dk in ((la, lb, "a", "b", "my"), (lb, la, "b", "a", "foe")):
                o_ships = [x_ for x_ in other if x_["kind"] == "ship"]
                o_all = other
                for x_ in side:
                    if x_["kind"] == "planet":
                        if x_["pdef"] > 0 and o_ships:
                            hits.append((rng.choice(o_ships), x_["pdef"], False, dk, False))
                        continue
                    for dmg in x_["shots"]:
                        hits.append((rng.choice(o_all), dmg, False, dk, False))
                    for _i in range(x_["flak"]):
                        if len(fl[ok]) - kills[ok] > 0:
                            kills[ok] += 1
                    if x_["left"] > 0 and x_["launch"] > 0:
                        n_ = min(x_["launch"], x_["left"])
                        x_["left"] -= n_
                        new[sk] += [[x_["fdmg"], x_["ftargets"]]] * n_
                for fdmg, ftg in fl[sk]:
                    pool = []
                    if "ships" in ftg:
                        pool += o_ships
                    if "planets" in ftg:
                        pool += [x_ for x_ in other if x_["kind"] == "planet"]
                    nf = (len(fl[ok]) - kills[ok]) if "fighters" in ftg else 0
                    tot = len(pool) + max(0, nf)
                    if tot <= 0:
                        continue
                    if rng.randrange(tot) < len(pool):
                        if fdmg > 0:
                            hits.append((rng.choice(pool), fdmg, True, dk, True))
                    else:
                        kills[ok] += 1
            for tgt, dmg, pierce, dk, by_f in hits:
                if tgt["kind"] == "ship":
                    eff = dmg if pierce else max(0.0, dmg - tgt["shield"])
                    tgt["cur"] -= eff
                else:
                    eff = min(dmg, max(0.0, tgt["cur"]))
                    tgt["cur"] -= eff
                    rest = eff
                    for k_ in ("pshield", "pdef", "pcon"):
                        d_ = min(tgt[k_], rest)
                        tgt[k_] -= d_
                        rest -= d_
                acc[dk + "_dealt"] += eff
                if by_f:
                    acc[dk + "_fighter_dealt"] += eff
            for k_ in ("a", "b"):
                if kills[k_] > 0:
                    rng.shuffle(fl[k_])
                    del fl[k_][:kills[k_]]
                fl[k_] += new[k_]
        acc["bouts"] += nb
        acc["my_lost"] += sum(1 for x_ in a if x_["kind"] == "ship" and x_["cur"] <= 0)
        acc["foe_lost"] += sum(1 for x_ in b if x_["kind"] == "ship" and x_["cur"] <= 0)
        acc["my_hp"] += sum(max(0.0, x_["cur"]) for x_ in a)
        acc["foe_hp"] += sum(max(0.0, x_["cur"]) for x_ in b)
        acc["my_troops_left"] += sum(x_.get("troops", 0) for x_ in a if x_["kind"] == "ship" and x_["cur"] > 0)
        acc["my_wipe"] += 1 if all(x_["cur"] <= 0 for x_ in a if x_["kind"] == "ship") and any(x_["kind"] == "ship" for x_ in a) else 0
        acc["foe_wipe"] += 1 if all(x_["cur"] <= 0 for x_ in b) else 0
        for x_ in list(b) + list(a):
            if x_["kind"] == "planet":
                pa = planet_acc.setdefault(x_["id"], {"shield": 0.0, "defense": 0.0, "shield_zero": 0})
                pa["shield"] += x_["pshield"]
                pa["defense"] += x_["pdef"]
                pa["shield_zero"] += 1 if x_["pshield"] <= 0.001 else 0
    out = {k: v / runs for k, v in acc.items()}
    out["planets"] = dict((pid, {"shield": round(v["shield"] / runs, 1), "defense": round(v["defense"] / runs, 1), "shield_zero_chance": round(v["shield_zero"] / float(runs), 2)})
                          for pid, v in planet_acc.items())
    return out


def detection_cover(sid):
    """(best detection margin at system sid from my ships/planets: detection range - distance, list of detection-reducing fields there)."""
    u = m.universe()
    sy = u.getSystem(sid)
    if not sy:
        return None, []
    best = None
    objs = []
    for fid in m.my_fleet_ids():
        f = u.getFleet(fid)
        if f:
            objs.extend(u.getShip(x) for x in f.shipIDs)
    objs.extend(u.getPlanet(x) for x in m.my_planet_ids())
    for o in objs:
        if not o:
            continue
        try:
            r = m.cur(o, M.detection)
        except Exception:
            continue
        d = math.hypot(o.x - sy.x, o.y - sy.y)
        if best is None or r - d > best:
            best = r - d
    fields = []
    try:
        for f_ in m.fields_at(sy.x, sy.y):
            if "detection" in f_.get("effect", "").lower() or f_["type"] in ("FLD_ION_STORM",):
                fields.append(f_)
    except Exception:
        pass
    return best, fields


def combat_estimate(sid, with_fleets=(), against=(), inbound=True):
    """(text lines, data) of a combat estimate at a system, or (None, None) when there is nothing to fight."""
    mine, foes, notes, flags = _sim_units(sid, list(with_fleets), list(against), inbound)
    my_ships = [x_ for x_ in mine if x_["kind"] == "ship"]
    my_planets_only = not my_ships and any(x_["kind"] == "planet" for x_ in mine) and any(x_["kind"] == "ship" for x_ in foes)
    if not foes or not (my_ships or my_planets_only):
        return None, None
    r = simulate_combat(mine, foes)

    def raw(x_):
        return sum(x_["shots"]) if x_["kind"] == "ship" else x_["pdef"]

    def side_text(units):
        ships = [x_ for x_ in units if x_["kind"] == "ship"]
        planets = [x_ for x_ in units if x_["kind"] == "planet"]
        txt = "%d ship%s (%s raw dmg/bout, %s HP%s)" % (len(ships), "" if len(ships) == 1 else "s", fnum(sum(raw(x_) for x_ in ships)), fnum(sum(x_["hp"] for x_ in ships)),
                                                     ", shields %s" % "/".join(sorted(set(fnum(x_["shield"]) for x_ in ships))) if any(x_["shield"] for x_ in ships) else "")
        nf = sum(x_["hangar"] for x_ in ships if x_["fdmg"] > 0)
        if nf:
            txt += " + %d fighters (%s dmg each, at most %d launched per bout, they strike from bout 2 and ignore shields)" % (
                nf, "/".join(sorted(set(fnum(x_["fdmg"]) for x_ in ships if x_["hangar"] and x_["fdmg"] > 0))), sum(min(x_["launch"], x_["hangar"]) for x_ in ships if x_["fdmg"] > 0))
        if planets:
            txt += " + %d planet%s (%s dmg/bout; shield %s, defence %s, infrastructure %s)" % (
                len(planets), "" if len(planets) == 1 else "s", fnum(sum(x_["pdef"] for x_ in planets)), fnum(sum(x_["pshield"] for x_ in planets)),
                fnum(sum(x_["pdef"] for x_ in planets)), fnum(sum(x_["pcon"] for x_ in planets)))
        return txt

    n_my = len(my_ships)
    foe_ships = [x_ for x_ in foes if x_["kind"] == "ship"]
    foe_planets = [x_ for x_ in foes if x_["kind"] == "planet"]
    n_foe = len(foe_ships)
    labels = sorted(set(x_["label"] for x_ in foes))
    my_hp0 = sum(x_["hp"] for x_ in my_ships)
    my_pl_hp0 = sum(x_["hp"] for x_ in mine if x_["kind"] == "planet")
    foe_hp0 = sum(x_["hp"] for x_ in foes)
    stale = flags["stale"]
    unreliable = stale > 1 or flags["unknown_planets"]
    lines = ["Combat estimate at %s for ONE turn (up to 4 bouts), average of 300 simulated battles:" % m.ref(sid)]
    if unreliable:
        lines.append("  !! UNRELIABLE: part of the enemy data is %s. Treat the numbers below as a LOWER bound of the enemy's strength; scout first (`fo system %d` shows what is current)."
                     % (("%d turns old" % stale) if stale > 1 else "unknown (a planet that was never scanned)", sid))
    try:
        cover, dfields = detection_cover(sid)
        blind = []
        if dfields:
            blind.append("the system lies inside %s (%s)" % (", ".join("%s [%d]" % (f_["name"], f_["id"]) for f_ in dfields), "; ".join(f_["effect"] for f_ in dfields)))
        if cover is not None and cover < 0:
            blind.append("none of your ships or planets has detection range reaching it now")
        if blind:
            unreliable = True
            lines.append("  !! BLIND SPOT: %s - enemy ships there may be INVISIBLE to you and are not counted. Treat the enemy side as a lower bound." % "; ".join(blind))
    except Exception:
        pass
    lines += ["  you:   " + side_text(mine),
              "  enemy: %s - %s" % (", ".join(labels), side_text(foes)),
              "  damage that gets through shields, whole turn: you deal ~%s%s, you take ~%s%s" % (
                  fnum(r["my_dealt"], 0), (" (%s of it by fighters)" % fnum(r["my_fighter_dealt"], 0)) if r["my_fighter_dealt"] >= 0.5 else "",
                  fnum(r["foe_dealt"], 0), (" (%s of it by fighters)" % fnum(r["foe_fighter_dealt"], 0)) if r["foe_fighter_dealt"] >= 0.5 else ""),
              "  expected result: you lose %s of %d ships (HP left %s of %s%s); enemy loses %s of %d ships (HP left%s %s of %s)"
              % (fnum(r["my_lost"], 1), n_my, fnum(r["my_hp"], 0), fnum(my_hp0 + my_pl_hp0, 0), ", your planets included" if my_pl_hp0 else "",
                 fnum(r["foe_lost"], 1), n_foe, " incl. planets" if foe_planets else "", fnum(r["foe_hp"], 0), fnum(foe_hp0, 0))]
    result_line = lines[-1].strip()
    if unreliable:
        lines.append("  chance all your ships die this turn: %s%d%% (no chance for the enemy's destruction is given: the enemy data is %s)" % (
            "" if round(100 * r["my_wipe"]) >= 100 else "at least ", round(100 * r["my_wipe"]), "too old" if stale > 1 else "incomplete"))
    elif n_foe:
        lines.append("  chance that every enemy ship%s is destroyed this turn: %d%% | chance all your ships die this turn: %d%%" % (
            " and planet defence" if foe_planets else "", round(100 * r["foe_wipe"]), round(100 * r["my_wipe"])))
    else:
        lines.append("  chance all your ships die this turn: %d%%" % round(100 * r["my_wipe"]))
    if my_planets_only:
        lines[-1] = "  chance that every enemy ship is destroyed this turn: %d%% (you have no ships here: only your planet(s) fight)" % round(100 * r["foe_wipe"])
    chance_line = lines[-1].strip()
    for x_ in [y_ for y_ in mine if y_["kind"] == "planet"]:
        pr = r["planets"].get(x_["id"])
        if pr:
            lines.append("  your planet %s after this turn's fight: shield ~%s (now %s), defence ~%s (now %s); chance its shield is 0: %d%%. A planet cannot be destroyed; with "
                         "shield 0 at the start of a later turn enemy troops can land (its troops now: %s%s)."
                         % (x_["name"], fnum(pr["shield"], 0), fnum(x_["pshield"], 0), fnum(pr["defense"], 0), fnum(x_["pdef"], 0), int(round(100 * pr["shield_zero_chance"])),
                            fnum(x_.get("troops", 0), 1), " - an outpost with 0 troops falls to any troop ship" if not x_.get("troops") else ""))

    for x_ in foe_planets:
        pr = r["planets"].get(x_["id"])
        if not pr:
            continue
        lines.append("  planet %s after this turn's fight: shield ~%s (now %s), defence ~%s (now %s); chance its shield is 0: %d%% - troops can only land on a planet whose shield is 0 "
                     "at the START of a turn, so invade the turn AFTER it was shot down (defending troops now: %s)"
                     % (x_["name"], fnum(pr["shield"], 0), fnum(x_["pshield"], 0),
                        fnum(pr["defense"], 0), fnum(x_["pdef"], 0), round(100 * pr["shield_zero_chance"]), fnum(x_.get("troops", 0))))
    my_troops = sum(x_.get("troops", 0) for x_ in my_ships)
    if my_troops > 0:
        lines.append("  your troops aboard: %s now, ~%s expected to survive the fight (troop ships are hit like any other ship)" % (fnum(my_troops), fnum(r["my_troops_left"], 1)))
    if r["my_dealt"] > 0 and r["foe_hp"] > 0 and not unreliable:
        lines.append("  at this rate the enemy lasts about %d more turn(s) after this one; you about %s. (Repair between turns is not counted: monsters regenerate, planets regrow "
                     "defence and shield only in turns in which they are not attacked.)" % (
                         max(1, int(math.ceil(r["foe_hp"] / max(1.0, r["my_dealt"])))),
                         ("%d" % max(1, int(math.ceil(r["my_hp"] / max(1.0, r["foe_dealt"])))) if r["foe_dealt"] > 0 else "indefinitely (they cannot hurt you)")))
    lines += ["  note: " + n_ for n_ in notes]
    trig = combat_triggers(sid) if not with_fleets else []
    if trig:
        lines.append("  a combat WILL take place here this turn as things stand: " + "; ".join(trig))
    lines.append("  not modelled: stealth (unseen ships cannot be shot), reinforcements you cannot see, other empires fighting each other, special monster weapons. "
                 "Combat only starts if someone is aggressive (or obstructive against an aggressive visitor).")
    data = dict((k, (round(v, 2) if isinstance(v, float) else v)) for k, v in r.items())
    data.update(my_ships=n_my, enemy_ships=n_foe, system=sid, unreliable=bool(unreliable), data_age_turns=stale, inbound_included=flags["inbound"], natives_included=flags["natives"],
                my_units=[{"id": x_["id"], "kind": x_["kind"], "hp": x_["hp"]} for x_ in mine], enemy_units=[{"id": x_["id"], "kind": x_["kind"], "hp": x_["hp"], "owner": x_["label"]} for x_ in foes],
                notes=notes, headline=("UNRELIABLE (enemy data %s): " % (("%d turns old" % stale) if stale > 1 else "incomplete") if unreliable else "") + result_line + "; " + chance_line)
    return lines, data


@command(
    "simulate",
    "simulate <system> [--with <fleet>[,<fleet>...]] [--against <fleet>[,<fleet>...]] [--no-inbound]",
    "estimate a battle at a system: your fleets there (plus --with ones) against the known hostiles there and those flying in",
    "Ships and fleets",
    aliases=("sim",),
    long="""Plays the battle 300 times with the engine's combat rules and prints average losses for ONE turn of combat (up to 4
bouts): every weapon fires once per bout at a random enemy, a ship's shield is subtracted from each weapon shot, planets
shoot with their current defence and take damage on shield, then defence, then infrastructure; fighters are launched
bout by bout, strike from the bout after their launch and ignore shields. Uses the HP ships have right now.
  --with <fleets>     adds fleets of yours that are elsewhere (to judge an attack before moving in)
  --against <fleets>  adds foreign fleets that are elsewhere ("what if this fleet comes here / what if I meet it")
  --no-inbound        leaves out hostile armed fleets that are flying to the system (they are INCLUDED by default,
                      as if they had already arrived - the cautious assumption)
For enemy planets it also says what shield and defence are left afterwards (an invasion needs shield 0). Native planets are
included only if one of your fleets there is aggressive (aggressive fleets attack natives). When the enemy data is
remembered from earlier turns the estimate is marked UNRELIABLE and gives no chance of destroying the enemy.""",
)
def cmd_simulate(ctx, args):
    with_ = pop_opt(args, "--with", None)
    against_ = pop_opt(args, "--against", None)
    no_inbound = pop_flag(args, "--no-inbound")
    need(args, 1, "simulate")
    sid = resolve(args[0], "system")[1]
    extra = [own_fleet(tok)[0] for tok in with_.split(",") if tok] if with_ else []
    against = []
    for tok in (against_.split(",") if against_ else []):
        if not tok:
            continue
        fid = resolve(tok, "fleet")[1]
        f = m.universe().getFleet(fid)
        if not f or f.ownedBy(m.my_id()):
            raise CommandError("--against needs a FOREIGN fleet id (see `fo fleets --foreign`); %s is yours" % m.ref(fid))
        if m.is_destroyed(fid):
            raise CommandError("fleet [%d] is known to be destroyed" % fid)
        against.append(fid)
    lines, data = combat_estimate(sid, extra, against, not no_inbound)
    if lines is None:
        mine, foes, notes, _fl = _sim_units(sid, extra, against, not no_inbound)
        if not foes:
            txt = "No known hostile ships or armed planets at %s and none known to be flying there (see `fo system %d`); nothing to simulate." % (m.ref(sid), sid)
            if notes:
                txt += "\n" + "\n".join("  note: " + n_ for n_ in notes)
            txt += "\n  To test a fight against a fleet that is elsewhere: fo simulate %d --against <foreign fleet>" % sid
            return txt, {"system": sid, "nothing_to_simulate": True, "notes": notes}
        return "You have no ships at %s; name the attackers: fo simulate %d --with <fleet>[,<fleet>...]" % (m.ref(sid), sid), {"system": sid, "nothing_to_simulate": True}
    return "\n".join(lines), data


@command(
    "hold",
    "hold [<fleet>[,<fleet>...]] [--off] [--list]",
    "mark fleets as parked on purpose so status stops reminding you about them",
    "Ships and fleets",
    long="""A held fleet is left out of the "STATIONARY FLEETS / COLONY SHIP waiting" reminders. It is purely a note for the
interface: the fleet's stance and behaviour do not change. `fo move` releases the hold automatically.
`fo hold --list` shows held fleets, `fo hold <fleet> --off` releases one.""",
)
def cmd_hold(ctx, args):
    off = pop_flag(args, "--off")
    show = pop_flag(args, "--list")
    held = ctx.bridge.persist.setdefault("held", [])
    u = m.universe()
    held[:] = [fid for fid in held if u.getFleet(fid) and u.getFleet(fid).ownedBy(m.my_id()) and not m.is_destroyed(fid)]
    if show or not args:
        return "Held fleets: " + (", ".join(m.ref(fid) for fid in held) or "none"), {"held": list(held)}
    out = []
    for tok in args[0].split(","):
        if not tok:
            continue
        fid, _f = own_fleet(tok)
        if off:
            if fid in held:
                held.remove(fid)
            out.append("released %s" % m.ref(fid))
        else:
            if fid not in held:
                held.append(fid)
            out.append("holding %s" % m.ref(fid))
    return "OK: " + ", ".join(out) + "."


@command(
    "explore",
    "explore [<fleet>[,<fleet>...]] [--bold] [--one-way] [--off] [--list]",
    "auto-explore: the fleet keeps flying to the nearest unexplored system by itself, turn after turn",
    "Ships and fleets",
    mutating=True,
    long="""Puts fleets (normally scouts) on auto-explore. Each time such a fleet is idle, the interface orders it to the nearest
unexplored system that no other fleet of yours is heading to, that it can reach with its fuel, and that has no known armed
hostiles at it or on the way. The order is issued at the start of every turn (you see it in `fo orders` and in status).
It only picks targets from which the fleet still has the fuel to fly back to your supply range, and returns there to refuel
when nothing else is in reach; `--one-way` drops that reserve (the fleet explores until its fuel is gone and is then stuck
far away, regaining 0.1 fuel per turn). When nothing suitable is left, auto-explore ends for that fleet and status tells you why. An unarmed fleet is set to passive stance (tries to avoid combat).
By default systems inside the supply range of an empire you are at war with are skipped (their planets and warships shoot
scouts); `--bold` includes them (expect to lose the scout sooner or later).
`fo explore` or `fo explore --list` shows auto-exploring fleets; `fo explore <fleet> --off` or any `fo move <fleet> ...`
hands the fleet back to you (a move already under way is not cancelled by --off).""",
)
def cmd_explore(ctx, args):
    off = pop_flag(args, "--off")
    show = pop_flag(args, "--list")
    bold = pop_flag(args, "--bold")
    one_way = pop_flag(args, "--one-way")
    lst = ctx.bridge.persist.setdefault("explore", [])
    bold_lst = ctx.bridge.persist.setdefault("explore_bold", [])
    ow_lst = ctx.bridge.persist.setdefault("explore_one_way", [])
    u = m.universe()
    if show or not args:
        if not lst:
            return "No fleets on auto-explore. `fo explore <fleet>[,<fleet>...]` starts it (see `fo fleets` for your scouts).", {"exploring": [], "bold": []}
        rows = []
        for fid in lst:
            f = u.getFleet(fid)
            if not f:
                continue
            dest = f.finalDestinationID
            rows.append("  %s%s at %s, fuel %s: %s" % (m.ref(fid), " (bold)" if fid in bold_lst else "", m.ref(f.systemID) if f.systemID >= 0 else "(in transit)", fnum(m.fleet_fuel(f)),
                                                  ("heading to %s" % m.ref(dest)) if dest >= 0 and dest != f.systemID else "idle"))
        notes = ctx.bridge.persist.get("explore_notes") or {}
        extra = ["  note: " + n_ for n_ in notes.get("lines", [])] if notes.get("turn") == fo.currentTurn() else []
        return "\n".join(["Auto-exploring fleets (%d):" % len(rows)] + rows + extra), {"exploring": list(lst), "bold": list(bold_lst), "notes": notes.get("lines", []) if notes.get("turn") == fo.currentTurn() else []}
    fids = []
    for tok in args[0].split(","):
        if tok:
            fids.append(own_fleet(tok)[0])
    if off:
        out = []
        for fid in fids:
            if fid in lst:
                lst.remove(fid)
                out.append("%s is no longer auto-exploring" % m.ref(fid))
            else:
                out.append("%s was not auto-exploring" % m.ref(fid))
        return "OK: " + "; ".join(out) + ". (A move already ordered continues; `fo move <fleet> <system>` changes it.)"
    if not off:
        for fid in fids:  # check everything before changing anything
            if u.getFleet(fid).speed <= 0:
                raise CommandError("fleet %s cannot explore: its speed is 0 (an immobile design). Nothing was changed." % m.ref(fid))
    out = []
    for fid in fids:
        f = u.getFleet(fid)
        fi = m.fleet_info(fid)
        if one_way and fid not in ow_lst:
            ow_lst.append(fid)
        elif not one_way and fid in ow_lst:
            ow_lst.remove(fid)
        if fi.get("damage_per_bout", 0) <= 0 and m.enum_name(f.aggression) != "FLEET_PASSIVE":
            try:
                cmd_stance(ctx, [str(fid), "passive"])
            except CommandError:
                pass
        if fid not in lst:
            lst.append(fid)
        if bold and fid not in bold_lst:
            bold_lst.append(fid)
        elif not bold and fid in bold_lst:
            bold_lst.remove(fid)
        held_ = ctx.bridge.persist.get("held") or []
        if fid in held_:
            held_.remove(fid)
    notes = auto_explore(ctx.bridge, only=set(fids), ctx=ctx)
    for fid in fids:
        f = u.getFleet(fid)
        dest = f.finalDestinationID
        if fid not in lst:
            out.append("fleet %s: NOT started (see note)" % m.ref(fid))
        elif dest >= 0 and dest != f.systemID:
            out.append("fleet %s auto-explores; first target %s (ETA %s turn(s))" % (m.ref(fid), m.ref(dest), m.fleet_info(fid).get("eta")))
        else:
            out.append("fleet %s auto-explores (waiting, see note)" % m.ref(fid))
    started = [fid for fid in fids if fid in lst]
    if not started:
        raise CommandError("auto-explore was not started: " + " | ".join(notes or ["no target"]))
    return "\n".join(["OK: " + "; ".join(out) + "."] + ["  note: " + n_ for n_ in notes]
                     + ["  A fleet on auto-explore gets a new target automatically every time it arrives. Stop with `fo explore <fleet> --off`."])


def auto_explore(bridge, only=None, ctx=None):
    """Gives every idle auto-exploring fleet its next target. Returns notes about anything unusual."""
    p = bridge.persist
    lst = p.get("explore") or []
    notes = []
    if not lst:
        return notes
    u = m.universe()
    me = m.my_id()
    e = m.me()
    if ctx is None:
        ctx = Ctx(bridge, ["explore", "(auto)"], {})
    sup = m.supplied_systems()
    taken = set()
    for fid in m.my_fleet_ids():
        f = u.getFleet(fid)
        if f and f.finalDestinationID >= 0 and f.finalDestinationID != f.systemID:
            taken.add(f.finalDestinationID)
    danger_cache = {}

    def danger(sid):
        if sid not in danger_cache:
            danger_cache[sid] = [t_ for t_ in system_threats(sid) if t_["stance"] != "passive"]
        return danger_cache[sid]

    unexplored = [sid for sid in u.systemIDs if not e.hasExploredSystem(sid)]
    enemy_sup = set()
    for eid in m.all_empire_ids() if hasattr(m, "all_empire_ids") else fo.allEmpireIDs():
        if eid != me and m.diplo_status(eid) == "war":
            enemy_sup |= m.supplied_systems(eid)
    bold_lst = p.get("explore_bold") or []
    ow_lst = p.get("explore_one_way") or []
    # jumps from every known system to the nearest system of my supply network = fuel needed to get home from there
    home_cost = dict((sid, 0) for sid in sup)
    frontier = list(sup)
    while frontier:
        nxt_ = []
        for sid in frontier:
            for nb in m.system_neighbors(sid).keys():
                nb = int(nb)
                if nb not in home_cost:
                    home_cost[nb] = home_cost[sid] + 1
                    nxt_.append(nb)
        frontier = nxt_
    for fid in list(lst):
        f = u.getFleet(fid)
        if not f or m.is_destroyed(fid) or not f.ownedBy(me) or f.empty:
            lst.remove(fid)
            notes.append("auto-exploring fleet [%d] no longer exists (destroyed or merged)" % fid)
            continue
        if only is not None and fid not in only:
            continue
        dest = f.finalDestinationID
        moving = dest >= 0 and dest != f.systemID
        if moving and (not e.hasExploredSystem(dest) or (dest in sup and m.fleet_fuel(f) < 1)):
            continue  # still on its way to an unexplored system (or back to supply for fuel)
        start = f.systemID if f.systemID >= 0 else f.nextSystemID
        fuel = m.fleet_fuel(f)
        max_fuel = f.maxFuel
        reserve = fid not in ow_lst
        best = None
        n_fuel = n_danger = n_taken = n_reserve = 0
        guarded = []
        hostile = []
        hostile_ok = 0
        for sid in unexplored:
            if sid == start:
                continue
            if sid in taken:
                n_taken += 1
                continue
            path, dist = m.route(start, sid)
            if not path or len(path) < 2:
                continue
            # a destination inside enemy supply, or a route through it (enemy supply can blockade and hides defenders)
            is_hostile = sid in enemy_sup or any(s_ in enemy_sup for s_ in path[1:-1])
            fuel_needed = sum(1 for s_ in path[:-1] if s_ not in sup)
            bad = [s_ for s_ in path[1:] if danger(s_)]
            if is_hostile and fid not in bold_lst:
                hostile.append(sid)
                if not bad and fuel_needed <= fuel + 0.001:
                    hostile_ok += 1
                continue
            if fuel_needed > fuel + 0.001:
                n_fuel += 1
                continue
            # keep enough fuel to fly back to supply from the target (unless --one-way)
            if reserve and sid not in sup and fuel - fuel_needed + 0.001 < home_cost.get(sid, len(path) - 1):
                n_fuel += 1
                n_reserve += 1
                continue
            if bad:
                n_danger += 1
                if bad[0] not in guarded:
                    guarded.append(bad[0])
                continue
            if best is None or dist < best[0]:
                best = (dist, sid, path, fuel_needed)
        if best:
            dist, sid, path, fuel_needed = best
            res = fo.issueFleetMoveOrder(fid, sid)
            ctx.record("auto-explore: move fleet %s to %s, not yet explored (%d jumps, fuel %d of %s)" % (m.ref(fid), m.ref(sid), len(path) - 1, fuel_needed, fnum(fuel)), res, key=("move", fid))
            if res:
                taken.add(sid)
            else:
                notes.append("fleet %s: the game rejected the move to %s" % (m.ref(fid), m.ref(sid)))
            continue
        if n_fuel and start not in sup and fuel < max_fuel - 0.001:
            # go home to refuel: nearest supplied system reachable with the fuel left
            home = None
            for sid in sup:
                path, dist = m.route(start, sid)
                if not path or len(path) < 2:
                    continue
                if sum(1 for s_ in path[:-1] if s_ not in sup) > fuel + 0.001 or any(danger(s_) for s_ in path[1:]):
                    continue
                if home is None or dist < home[0]:
                    home = (dist, sid)
            if home:
                res = fo.issueFleetMoveOrder(fid, home[1])
                ctx.record("auto-explore: fleet %s returns to supply at %s to refuel (fuel %s)" % (m.ref(fid), m.ref(home[1]), fnum(fuel)), res, key=("move", fid))
                notes.append("fleet %s is low on fuel (%s of %s) and returns to %s to refuel, then continues exploring" % (m.ref(fid), fnum(fuel), fnum(max_fuel), m.ref(home[1])))
            else:
                hc = home_cost.get(start)
                notes.append("fleet %s waits at %s with fuel %s of %s (+0.1 per turn outside supply): %s%s Options: `fo explore %d --one-way` (explore on without keeping "
                             "fuel to come back), `fo explore %d --off` and park it, or `fo scrap`."
                             % (m.ref(fid), m.ref(start), fnum(fuel), fnum(max_fuel),
                                ("your supply network is %d jump(s) away, more than its fuel allows (or the way is guarded); " % hc) if hc is not None else "no route back to your supply is known; ",
                                ("%d unexplored system(s) are within reach but skipped to keep fuel for the way back." % n_reserve) if n_reserve else "no unexplored system is within its fuel range.",
                                fid, fid))
            continue
        if moving:
            continue
        if n_taken and not (n_danger or hostile or n_fuel):
            # the only unexplored systems known right now are targets of my other fleets: wait, more will be discovered
            notes.append("fleet %s waits at %s: the %d unexplored system(s) known so far are already targets of your other fleets; it gets a target as soon as new systems are discovered"
                         % (m.ref(fid), m.ref(start), n_taken))
            continue
        lst.remove(fid)
        if n_danger:
            why = "the remaining unexplored systems are behind armed hostiles at %s%s" % (", ".join(m.ref(s_) for s_ in guarded[:4]), " and more" if len(guarded) > 4 else "")
        elif hostile:
            why = ("the %d remaining unexplored system(s) lie inside, or can only be reached through, the supply range of empires you are at war with (%s%s), "
                   "where scouts get blockaded and shot; %s"
                   % (len(hostile), "e.g. " if len(hostile) > 4 else "", ", ".join(m.ref(s_) for s_ in hostile[:4]),
                      ("`fo explore %d --bold` sends it there anyway" % fid) if hostile_ok else
                      "--bold would not help either (known armed hostiles block the way, or the fuel does not reach); `fo move %d <system>` sends it at your own risk" % fid))
        elif n_reserve:
            why = ("the remaining unexplored systems are too far to fly there AND back to your supply range with %s fuel (maximum %s). `fo explore %d --one-way` drops the return reserve "
                   "(the fleet then ends up without fuel far away: +0.1 fuel per turn); more supply range or fuel techs/parts extend the reach" % (fnum(fuel), fnum(max_fuel), fid))
        elif n_fuel:
            why = "the remaining unexplored systems are beyond its fuel range (%s fuel, maximum %s)" % (fnum(fuel), fnum(max_fuel))
        else:
            why = "no reachable unexplored system is left"
        notes.append("AUTO-EXPLORE ENDED for fleet %s at %s: %s. The fleet is yours to command again." % (m.ref(fid), m.ref(start), why))
    if only is None:
        p["explore_notes"] = {"turn": fo.currentTurn(), "lines": notes}
    return notes


def maybe_auto_explore(bridge):
    """Runs the auto-explore step once per turn (called before the first command of a turn is executed)."""
    p = bridge.persist
    turn = fo.currentTurn()
    if not (p.get("explore") or p.get("waypoints") or p.get("auto_colonize")) or p.get("explore_turn") == turn:
        return
    p["explore_turn"] = turn
    try:
        notes_ = waypoint_step(bridge) + auto_colonize_step(bridge)
        auto_explore(bridge)
        if notes_:
            en_ = p.get("explore_notes") or {}
            p["explore_notes"] = {"turn": turn, "lines": (en_.get("lines", []) if en_.get("turn") == turn else []) + notes_}
        refresh_after_order()
    except Exception:
        import traceback

        p["explore_notes"] = {"turn": turn, "lines": ["internal error in auto-explore: " + traceback.format_exc().strip().splitlines()[-1]]}


MUTE_KINDS = ["SUPPLY", "POLICIES", "STATIONARY", "COLONY", "OUTPOST", "RESEARCH", "PRODUCTION", "STABILITY", "THREAT", "INFLUENCE", "DIPLOMACY", "ANNEX", "INVADE", "STANCE"]


@command(
    "mute",
    "mute [<KIND> [turns]] [--clear]",
    "silence one kind of 'Needs attention' reminder for some turns",
    "Turn flow",
    long="""KIND is the first word of the reminder: SUPPLY, POLICIES, STATIONARY, COLONY, OUTPOST, RESEARCH, PRODUCTION, STABILITY,
THREAT, INFLUENCE, DIPLOMACY, ANNEX, INVADE, STANCE. Default 10 turns. `fo mute` lists what is muted, `fo mute --clear` un-mutes everything.
For single parked fleets prefer `fo hold <fleet>`.""",
)
def cmd_mute(ctx, args):
    muted = ctx.bridge.persist.setdefault("muted", {})
    turn = fo.currentTurn()
    for k in [k for k, v in muted.items() if v < turn]:
        del muted[k]
    if pop_flag(args, "--clear"):
        muted.clear()
        return "OK: nothing is muted."
    if not args:
        return "Muted reminders: " + (", ".join("%s until turn %d" % (k, v) for k, v in sorted(muted.items())) or "none") + ". Kinds: " + ", ".join(MUTE_KINDS), {"muted": dict(muted), "kinds": list(MUTE_KINDS)}
    kind = args[0].upper()
    if kind not in MUTE_KINDS:
        raise CommandError("unknown reminder kind %r. Kinds: %s" % (args[0], ", ".join(MUTE_KINDS)))
    n = as_int(args[1]) if len(args) > 1 else 10
    if not n or n < 1:
        raise CommandError("turns must be a positive number")
    muted[kind] = turn + n - 1
    return "OK: %s reminders are muted until turn %d (`fo mute --clear` to undo)." % (kind, turn + n - 1)


STANCES = {"passive": 0, "defensive": 1, "obstructive": 2, "aggressive": 3}


@command(
    "stance",
    "stance <fleet> <passive|defensive|obstructive|aggressive>",
    "set how a fleet behaves towards enemies",
    "Ships and fleets",
    mutating=True,
    aliases=("aggression",),
    long="""passive: tries to avoid combat and does not block enemies (good for scouts, colony ships).
defensive: fights only if attacked. obstructive: also blockades enemy movement and supply.
aggressive: attacks everything it is at war with, including planets and monsters.""",
)
def cmd_stance(ctx, args):
    need(args, 2, "stance")
    if "," in args[0]:
        for tok in args[0].split(","):
            if tok:
                own_fleet(tok)
        if args[1].lower() not in STANCES:
            raise CommandError("stance must be one of: " + ", ".join(STANCES))
        outs = [cmd_stance(ctx, [tok, args[1]]) for tok in args[0].split(",") if tok]
        return "\n".join(outs)
    fid, f = own_fleet(args[0])
    st = args[1].lower()
    if st not in STANCES:
        raise CommandError("stance must be one of: " + ", ".join(STANCES))
    old_st = m.enum_name(f.aggression).replace("FLEET_", "").lower()
    if old_st == st:
        return "Fleet %s already has stance %s; nothing changed." % (m.ref(fid), st)
    res = fo.issueFleetAggressionOrder(fid, STANCES[st])
    ctx.record("set stance of fleet %s to %s (was %s)" % (m.ref(fid), st, old_st), res, key=("stance", fid))
    if old_st in STANCES and old_st != st:
        ctx.counter = ["stance", fid, old_st]
    if not res:
        raise CommandError("stance order rejected")
    return "OK: fleet %s stance set to %s." % (m.ref(fid), st)


def own_ships_from(tok):
    """Accepts a ship or a fleet; returns list of own ship ids."""
    kind, oid = resolve(tok, ("ship", "fleet"))
    u = m.universe()
    if kind == "ship":
        s = u.getShip(oid)
        if not s.ownedBy(m.my_id()):
            raise CommandError("ship %s is not yours" % m.ref(oid))
        return [oid]
    f = u.getFleet(oid)
    if not f.ownedBy(m.my_id()):
        raise CommandError("fleet %s is not yours" % m.ref(oid))
    return list(f.shipIDs)


@command(
    "colonize",
    "colonize <ship|fleet> <planet> | colonize --list",
    "order a colony or outpost ship to settle a planet (flies there first if it is in another system)",
    "Ships and fleets",
    mutating=True,
    aliases=("colonise",),
    long="""The planet must be unowned and unpopulated. If the ship is in the planet's system the order is given now and the
ship is consumed at the start of next turn. If the ship is ELSEWHERE, its fleet is sent to the planet's system and the
interface gives the colonise order by itself on the turn the ship arrives (you see it in status and `fo orders`;
`fo colonize --list` shows pending ones, any `fo move` of that fleet cancels it). An unarmed fleet is set to passive.
Colonisation fails if enemy armed ships (also ones you cannot see) are in the system or if another empire colonises the
same planet in the same turn.""",
)
def cmd_colonize(ctx, args):
    pend = ctx.bridge.persist.setdefault("auto_colonize", {})
    u = m.universe()
    if pop_flag(args, "--list") or not args:
        rows = []
        for k_, v_ in sorted(pend.items()):
            sh_ = u.getShip(int(k_))
            if sh_:
                f_ = u.getFleet(sh_.fleetID)
                p_ = u.getPlanet(v_)
                gone = bool(f_ and p_ and f_.finalDestinationID != p_.systemID and sh_.systemID != p_.systemID)
                rows.append("  ship %s (fleet %s) -> planet %s%s" % (m.ref(int(k_)), m.ref(sh_.fleetID), m.ref(v_),
                            ", ETA %s turn(s)" % m.fleet_eta(f_) if f_ and not gone else "  [CANCELLED: the fleet is no longer flying there]"))
        return "Ships that will settle on arrival (%d):\n%s" % (len(rows), "\n".join(rows) or "  none") + (
            "" if rows else "\nUsage: fo colonize <ship|fleet> <planet>"), {"pending": dict(pend)}
    need(args, 2, "colonize")
    ships = own_ships_from(args[0])
    pid = resolve(args[1], "planet")[1]
    p = u.getPlanet(pid)
    cands = [sid for sid in ships if u.getShip(sid).canColonize]
    if not cands:
        raise CommandError("no ship there can colonise (needs a colony pod or outpost pod part)")
    errs = []
    hidden = hidden_threats(p.systemID)
    away = [shid for shid in cands if u.getShip(shid).systemID != p.systemID or u.getShip(shid).systemID < 0]
    if away and len(away) == len(cands):
        # fly there first; the colonise order is issued automatically on arrival
        shid = away[0]
        s = u.getShip(shid)
        why = colonize_precheck(s, p)
        if why:
            raise CommandError("colonising %s would fail: %s" % (m.ref(pid), why))
        f = u.getFleet(s.fleetID)
        out = cmd_move(ctx, [str(s.fleetID), str(p.systemID)])
        if isinstance(out, tuple):
            out = out[0]
        pend[str(shid)] = pid
        try:
            if not f.hasArmedShips and m.enum_name(f.aggression) != "FLEET_PASSIVE":
                cmd_stance(ctx, [str(s.fleetID), "passive"])
        except CommandError:
            pass
        kind = "an outpost" if s.colonyCapacity == 0 else "a colony of %s" % s.speciesName
        txt = out + "\nOK: ship %s will establish %s on %s by itself on the turn it arrives (the order is then given automatically; `fo colonize --list`, cancel with any `fo move %d ...`)." % (
            m.ref(shid), kind, m.ref(pid), s.fleetID)
        if hidden:
            txt += "\nWARNING: " + hidden
        vw = colony_viability_warning(s, p)
        if vw:
            txt += "\n" + vw
        return txt
    if hidden:
        ctx.warnings.append(hidden)
    for shid in cands:
        s = u.getShip(shid)
        if s.systemID != p.systemID or s.systemID < 0:
            errs.append("ship %s is not in the planet's system %s (move its fleet there first)" % (m.ref(shid), m.ref(p.systemID)))
            continue
        replaced = []
        if s.orderedColonizePlanet == pid:
            return "Ship %s is already ordered to settle %s this turn; nothing changed." % (m.ref(shid), m.ref(pid))
        if s.orderedColonizePlanet >= 0 or s.orderedInvadePlanet >= 0:
            replaced = rescind_keyed(ctx.bridge, ("shiporder", shid))
        res = fo.issueColonizeOrder(shid, pid)
        if res:
            ctx.record("ship %s colonizes planet %s" % (m.ref(shid), m.ref(pid)), True, key=("shiporder", shid))
            if replaced:
                ctx.warnings.append("this replaces the ship's earlier order: " + "; ".join(replaced))
            kind = "outpost" if s.colonyCapacity == 0 else "colony of %s (pop %s)" % (s.speciesName, fnum(s.colonyCapacity))
            extra = ""
            if s.colonyCapacity > 0:
                env = m.planet_env_for(pid, s.speciesName)
                extra = " Environment for %s: %s." % (s.speciesName, env)
                vw = colony_viability_warning(s, p)
                if vw:
                    extra += "\n" + vw
            return "OK: ship %s will establish %s %s on %s next turn.%s%s" % (m.ref(shid), "an" if kind[0] in "aeiou" else "a", kind, m.ref(pid), extra,
                                                                             "\n  (this replaces the ship's earlier order of this turn: %s)" % "; ".join(replaced) if replaced else "")
        errs.append(colonize_failure_reason(s, p))
    raise CommandError("colonise order rejected: " + "; ".join(errs))


def outpost_supply_range(pi):
    """Supply range a planet would project as an outpost of this empire (size modifier plus researched range techs)."""
    mod = {"tiny": 2, "small": 1, "medium": 0, "large": -1, "huge": -2, "asteroids": 0, "gasGiant": -1}.get(str(pi.get("size")), 0)
    if str(pi.get("type")) == "gasGiant":
        mod = -1
    e = m.me()
    for tn in ("CON_ORBITAL_CON", "CON_CONTGRAV_ARCH", "CON_GAL_INFRA"):
        try:
            if e.techResearched(tn):
                mod += 1
        except Exception:
            pass
    return max(0, mod)


def stealth_block(p):
    """Text if the planet cannot be detected by this empire at all (then it can be neither colonised nor invaded)."""
    try:
        st_, det = m.cur(p, M.stealth), my_detection_strength()
    except Exception:
        return ""
    if st_ > det:
        return "its stealth %s is above your detection strength %s, so you cannot see it even from the same system, and a planet you cannot see can be neither settled nor invaded (%s)" % (
            fnum(st_), fnum(det), detect_tech_hint(st_))
    return ""


def colonize_precheck(s, p):
    """Reason why ship s can certainly not settle planet p (None if nothing known speaks against it)."""
    sb_ = stealth_block(p)
    if sb_:
        return "planet %s: %s" % (m.ref(p.id), sb_)
    if not p.unowned:
        return "planet %s is owned by %s" % (m.ref(p.id), m.owner_label(p.owner))
    if combat_owner(p.id):
        return "planet %s belongs to %s (known from combat)" % (m.ref(p.id), m.owner_label(combat_owner(p.id)["owner"]))
    if p.speciesName or m.cur(p, M.population) > 0:
        return "planet %s is populated by natives (%s); it must be invaded or annexed instead" % (m.ref(p.id), p.speciesName)
    if s.colonyCapacity > 0 and m.planet_env_for(p.id, s.speciesName) == "uninhabitable":
        return "planet %s is uninhabitable for %s; only an outpost ship can claim it" % (m.ref(p.id), s.speciesName)
    return None


def hidden_threats(sid):
    """Text about armed foreign ships that are known or remembered at a system (colonisation fails while they are there)."""
    u = m.universe()
    sysobj = u.getSystem(sid)
    if not sysobj:
        return ""
    turn = fo.currentTurn()
    det = my_detection_strength()
    parts = []
    for fid in sysobj.fleetIDs:
        f = u.getFleet(fid)
        if not f or f.empty or f.ownedBy(m.my_id()) or m.is_destroyed(fid):
            continue
        if f.owner >= 0 and m.diplo_status(f.owner) in ("peace", "allied"):
            continue
        fi = m.fleet_info(fid)
        if fi.get("damage_per_bout", 0) <= 0 and not any(s_["fighters"]["capacity"] for s_ in fi.get("ships", [])):
            continue
        who = "monster" if f.owner < 0 else m.owner_label(f.owner)
        if fi["last_seen"] >= turn:
            parts.append("armed %s fleet %s is there now" % (who, m.ref(fid)))
        else:
            st_ = fi.get("stealth", 0) or 0
            parts.append("armed %s fleet %s was seen there on turn %d (%s)" % (
                who, m.ref(fid), fi["last_seen"],
                "its stealth %s is above your detection strength %s: you would NOT see it even while it is there" % (fnum(st_), fnum(det)) if st_ > det else "not visible now, it may have left"))
    if not parts:
        return ""
    return "colonisation FAILS while armed enemy or monster ships are in the system, seen or unseen: " + "; ".join(parts[:4]) + ". Destroy or wait them out first (`fo system %d`)." % sid


def auto_colonize_step(bridge):
    """Gives the colonise order for ships that were sent to a planet with `fo colonize` and have arrived. Returns notes."""
    pend = bridge.persist.get("auto_colonize") or {}
    notes = []
    if not pend:
        return notes
    u = m.universe()
    ctx = Ctx(bridge, ["colonize", "(auto)"], {})
    for key in list(pend):
        shid, pid = int(key), pend[key]
        s = u.getShip(shid)
        p = u.getPlanet(pid)
        if not s or m.is_destroyed(shid) or not s.ownedBy(m.my_id()) or not p:
            pend.pop(key)
            notes.append("ship [%d], which was on its way to settle %s, no longer exists" % (shid, m.ref(pid)))
            continue
        f = u.getFleet(s.fleetID)
        if s.systemID == p.systemID and s.systemID >= 0:
            pend.pop(key)
            why = colonize_precheck(s, p)
            res = False if why else fo.issueColonizeOrder(shid, pid)
            if res:
                ctx.record("auto-colonise: ship %s has arrived and settles planet %s" % (m.ref(shid), m.ref(pid)), True, key=("shiporder", shid))
                hid = hidden_threats(p.systemID)
                notes.append("ship %s has arrived at %s and was ordered to settle %s (happens when you end this turn; `fo orders` / `fo undo` to stop it)%s"
                             % (m.ref(shid), m.ref(p.systemID), m.ref(pid), ". WARNING: " + hid if hid else ""))
            else:
                notes.append("ship %s has arrived at %s but could NOT be ordered to settle %s: %s. The ship waits for your orders."
                             % (m.ref(shid), m.ref(p.systemID), m.ref(pid), why or colonize_failure_reason(s, p)))
        elif not f or f.finalDestinationID != p.systemID:
            pend.pop(key)
            notes.append("ship %s is no longer flying to %s (its fleet got other orders or was stopped): the automatic colonisation of %s is cancelled"
                         % (m.ref(shid), m.ref(p.systemID), m.ref(pid)))
        elif not p.unowned or p.speciesName:
            pend.pop(key)
            notes.append("planet %s is no longer free (owner: %s): the automatic colonisation by ship %s is cancelled; the fleet keeps flying - give it new orders"
                         % (m.ref(pid), m.owner_label(p.owner) if not p.unowned else "natives", m.ref(shid)))
    return notes


def colonize_failure_reason(s, p):
    if not p.unowned:
        return "planet %s is owned by %s" % (m.ref(p.id), m.owner_label(p.owner))
    if p.speciesName or m.cur(p, M.population) > 0:
        return "planet %s is populated by natives (%s); it must be invaded or annexed instead" % (m.ref(p.id), p.speciesName)
    if s.colonyCapacity > 0 and m.planet_env_for(p.id, s.speciesName) == "uninhabitable":
        return "planet %s is uninhabitable for %s; only an outpost ship can claim it" % (m.ref(p.id), s.speciesName)
    if stealth_block(p):
        return "planet %s: %s" % (m.ref(p.id), stealth_block(p))
    if m.visibility(p.id) not in ("partial", "full"):
        return "you need current detection (partial visibility) of planet %s" % m.ref(p.id)
    return "the game rejected it (ship %s, planet %s); enemy armed ships in the system or planet already targeted?" % (m.ref(s.id), m.ref(p.id))


@command(
    "invade",
    "invade <ship|fleet>[,<ship|fleet>...] <planet>",
    "order troop ships to invade a planet in their current system",
    "Ships and fleets",
    mutating=True,
    long="""All given troop ships land next turn and are consumed. The invasion succeeds if total troops landed exceed the
planet's troops and the planet's SHIELD is 0 (shoot the shields down first with armed ships set to aggressive, and keep
them in the system). Invading a planet of an empire requires being at war with it. Natives can be invaded any time.""",
)
def cmd_invade(ctx, args):
    need(args, 2, "invade")
    ships = []
    for tok in args[0].split(","):
        if tok:
            ships += own_ships_from(tok)
    pid = resolve(args[1], "planet")[1]
    u = m.universe()
    p = u.getPlanet(pid)
    done, errs, troops, already = [], [], 0.0, []
    for shid in ships:
        s = u.getShip(shid)
        if not s.canInvade:
            continue
        if s.systemID != p.systemID or s.systemID < 0:
            errs.append("ship %s is not in system %s" % (m.ref(shid), m.ref(p.systemID)))
            continue
        if s.orderedInvadePlanet == pid:
            already.append(shid)
            continue
        if s.orderedInvadePlanet >= 0 or s.orderedColonizePlanet >= 0:
            rescind_keyed(ctx.bridge, ("shiporder", shid))
        if fo.issueInvadeOrder(shid, pid):
            done.append(shid)
            troops += s.troopCapacity
            ctx.record("ship %s invades planet %s with %s troops" % (m.ref(shid), m.ref(pid), fnum(s.troopCapacity, 1)), True, key=("shiporder", shid))
        else:
            errs.append("ship %s: rejected" % m.ref(shid))
    if not done and already and not errs:
        tot_ = sum(u.getShip(x_).troopCapacity for x_ in already)
        return "Nothing changed: %d ship(s) with %s troops are already ordered to invade %s this turn." % (len(already), fnum(tot_, 1), m.ref(pid))
    if not done:
        if not errs:
            errs.append("no troop ships given")
        if p.ownedBy(m.my_id()):
            errs.append("planet is yours")
        if m.cur(p, M.shield) > 0:
            errs.append("planet shield is %s; it must be 0 (shoot it down with armed ships in an earlier turn's combat)" % fnum(m.cur(p, M.shield)))
        if m.visibility(pid) not in ("partial", "full"):
            errs.append("you cannot see the planet this turn (visibility: %s), and a planet you cannot see cannot be invaded: you need a ship or planet with detection range "
                        "reaching it AND an empire detection strength (yours: %s) above the planet's stealth (%s)%s"
                        % (m.visibility(pid), fnum(my_detection_strength()), fnum(m.cur(p, M.stealth)) if m.cur(p, M.stealth) < 60000 else "unknown",
                           " - " + detect_tech_hint(m.cur(p, M.stealth)) if my_detection_strength() <= m.cur(p, M.stealth) < 60000 else ""))
        if p.unowned and not p.speciesName and not combat_owner(pid):
            errs.append("the planet is empty and unowned: use an outpost or colony ship instead")
        errs = [e_ for e_ in errs if not e_.endswith(": rejected")] or errs
        raise CommandError("invade order rejected: " + "; ".join(errs))
    # all my ships ordered to invade this planet this turn (several commands add up)
    total, all_ships = 0.0, []
    sysobj = u.getSystem(p.systemID)
    for fid in (sysobj.fleetIDs if sysobj else []):
        f = u.getFleet(fid)
        if not f or not f.ownedBy(m.my_id()):
            continue
        for shid in f.shipIDs:
            s = u.getShip(shid)
            if s and s.orderedInvadePlanet == pid:
                total += s.troopCapacity
                all_ships.append(shid)
    inv = ctx.bridge.persist.setdefault("invasions", [])
    inv[:] = [r for r in inv if not (r["turn"] == fo.currentTurn() and r["planet"] == pid) and r["turn"] >= fo.currentTurn() - 3]
    ptroops = m.cur(p, M.troops)
    seen = m.partial_seen_turn(pid)
    inv.append({"turn": fo.currentTurn(), "planet": pid, "ships": all_ships, "troops": round(total, 1), "defenders_seen": round(ptroops, 1), "seen_turn": seen})
    msg = "OK: %d ship(s) with %s troops will invade %s." % (len(done), fnum(troops, 1), m.ref(pid))
    msg += "\n  total ordered against this planet this turn: %s troops in %d ship(s); defending troops: %s, shield: %s." % (fnum(total, 1), len(all_ships), fnum(ptroops, 1), fnum(m.cur(p, M.shield)))
    if seen < fo.currentTurn():
        msg += ("\nWARNING: the defender numbers are OLD (%s) - the planet is not visible in detail now, the real troops/shield may be much higher. "
                "Bring a ship with enough detection (planet stealth %s vs your detection strength %s) or expect surprises."
                % ("from turn %d" % seen if seen >= 0 else "never scanned", fnum(m.cur(p, M.stealth)), fnum(my_detection_strength())))
    if total <= ptroops:
        msg += "\nWARNING: your total troops (%s) do not exceed the defenders (%s) - as it stands the invasion will FAIL and the troop ships are lost. Add more troop ships this turn or undo (`fo orders`, `fo undo`)." % (fnum(total, 1), fnum(ptroops, 1))
    if m.cur(p, M.shield) > 0:
        msg += "\nWARNING: the planet's shield is up (%s) - the invasion will FAIL. Troops land at the very start of turn processing, before this turn's combat, so the shield must already be 0 now." % fnum(m.cur(p, M.shield))
    else:
        msg += "\n  (troops land at the start of turn processing, before movement and combat: the troops and shield shown are what they will meet)"
    try:
        in_grp = any(p.systemID in g for g in supply_groups())
        if not in_grp:
            owners = [d_["id"] for d_ in m.empires() if not d_["is_me"] and p.systemID in m.supplied_systems(d_["id"])]
            msg += ("\nNOTE: %s is outside your supply network%s. After capture it starts unconnected: about -10 stability ('not connected to the empire capital'), "
                    "its production cannot reach your other planets, and it cannot be defended by supply/repair. A captured planet adds its own supply range "
                    "a turn later, which may or may not win the system back%s."
                    % (m.ref(p.systemID), " (supplied by %s now)" % ", ".join(m.owner_label(x) for x in owners) if owners else "",
                       "; the other empire's range there is stronger while it keeps planets nearby" if owners else ""))
    except Exception:
        pass
    msg += "\nThe result is reported in next turn's status."
    return msg


def my_detection_strength():
    try:
        return fo.getEmpire().getMeter("METER_DETECTION_STRENGTH").current
    except Exception:
        return 0.0


def invasion_results():
    """Outcome lines for the invasions ordered last turn (derived from what happened to the ships and the planet)."""
    out = []
    try:
        inv = bridge_persist().get("invasions") or []
    except Exception:
        return out
    u = m.universe()
    turn = fo.currentTurn()
    for r in inv:
        if r["turn"] != turn - 1:
            continue
        alive = [sh for sh in r["ships"] if u.getShip(sh) and not m.is_destroyed(sh) and u.getShip(sh).ownedBy(m.my_id()) and u.getShip(sh).troopCapacity > 0]
        p = u.getPlanet(r["planet"])
        if not p:
            continue
        if alive and len(alive) == len(r["ships"]):
            continue  # order was undone / never executed
        if p.ownedBy(m.my_id()):
            out.append("INVASION SUCCEEDED: %s captured with %s troops sent (defenders shown before: %s); your garrison is now %s troops."
                       % (m.ref(r["planet"]), fnum(r["troops"], 1), fnum(r["defenders_seen"], 1), fnum(m.cur(p, M.troops), 1)))
        else:
            out.append("INVASION FAILED: %s was not captured. %s troops in %d ship(s) were sent and are lost (defenders shown before: %s%s); the planet now shows %s troops, shield %s."
                       % (m.ref(r["planet"]), fnum(r["troops"], 1), len(r["ships"]) - len(alive), fnum(r["defenders_seen"], 1),
                          ", data from turn %d" % r["seen_turn"] if r["seen_turn"] < r["turn"] else "", fnum(m.cur(p, M.troops), 1), fnum(m.cur(p, M.shield))))
    return out


def troop_watch():
    """Lines about foreign planets near me whose MAXIMUM troops changed since I last saw them (a new garrison tech, or the
    owner switched the planet to protection focus, which doubles troops and defence): the number an invasion must beat moves."""
    try:
        p_ = bridge_persist()
    except Exception:
        return []
    turn = fo.currentTurn()
    cache = p_.get("troop_watch") or {}
    if cache.get("turn") == turn:
        return list(cache.get("lines") or [])
    known = p_.setdefault("troop_max", {})
    u = m.universe()
    me = m.my_id()
    lines = []
    try:
        mine = set(my_system_ids())
        near = set(mine)
        for _i in range(3):
            for sid in list(near):
                near.update(int(x_) for x_ in m.system_neighbors(sid).keys())
        for fid in m.my_fleet_ids():
            f = u.getFleet(fid)
            if f:
                near.update(x_ for x_ in (f.systemID, f.finalDestinationID) if x_ >= 0)
        for pid in u.planetIDs:
            pl = u.getPlanet(pid)
            if not pl or pl.ownedBy(me) or not (pl.speciesName or not pl.unowned):
                continue
            if m.partial_seen_turn(pid) < turn:
                continue
            if pl.owner >= 0 and m.diplo_status(pl.owner) in ("peace", "allied"):
                continue
            mx = m.cur(pl, M.maxTroops)
            old = known.get(str(pid))
            known[str(pid)] = [mx, turn]
            if old is None or abs(mx - old[0]) < 2 or pl.systemID not in near:
                continue
            lines.append("TROOPS: %s (%s) now has a troop maximum of %s, it was %s when you saw it on turn %d; troops there now: %s, +1 per turn up to the maximum in turns "
                         "in which it is not attacked. %s" % (m.ref(pid), "natives" if pl.unowned else m.owner_label(pl.owner), fnum(mx, 1), fnum(old[0], 1), old[1], fnum(m.cur(pl, M.troops), 1),
                                                              "(Protection focus doubles troops and defence; garrison techs and policies add.)" if mx > old[0] else ""))
    except Exception:
        pass
    p_["troop_watch"] = {"turn": turn, "lines": lines}
    return lines


def scrap_results():
    """Confirmation lines for the scrap orders of last turn (the game itself reports nothing)."""
    out = []
    try:
        scr = bridge_persist().get("scraps") or []
    except Exception:
        return out
    u = m.universe()
    turn = fo.currentTurn()
    for r in scr:
        if r["turn"] != turn - 1:
            continue
        obj = u.getShip(r["id"]) if r["kind"] == "ship" else u.getBuilding(r["id"])
        gone = obj is None or m.is_destroyed(r["id"])
        if gone:
            out.append("SCRAPPED as ordered: %s %s is gone (no refund)." % (r["kind"], r["name"]))
        elif not getattr(obj, "orderedScrapped", False):
            pass  # the order was taken back before the turn ended
        else:
            out.append("NOT SCRAPPED: %s %s still exists although a scrap order was given last turn (it must be at one of your planets / in your supply range)." % (r["kind"], r["name"]))
    return out


def bridge_persist():
    from .core import bridge

    return bridge().persist


@command("annex", "annex <planet>", "annex a populated planet (natives, or a colony of another empire) using influence points", "Planets", mutating=True,
         long="""Annexation makes a populated planet join your empire peacefully for a one-time influence (IP) cost.
Requirements (game rules, all must hold):
  - the planet has population and is unowned (natives) - planets of empires you are at war with qualify too;
  - you can currently SEE the planet (it is within detection range of one of your ships or planets this turn);
  - the planet's system is inside your supply network (see `fo galaxy`, column supply; extend it with outposts);
  - it was not conquered, annexed or colonised in the last turn and has no rebel troops;
  - your influence stockpile covers the cost.
Cost = population x 5 x 1.1^stability x 1.2^(opinion of its owner - opinion of you) + part of its buildings' cost,
at least 5 IP. So small, unstable planets are cheap; a species that likes your policies is cheaper.
`fo planet <id>` shows the current cost and which requirement is missing.""")
def cmd_annex(ctx, args):
    need(args, 1, "annex")
    pid = resolve(args[0], "planet")[1]
    cost = fo.annexationCost(pid)
    stock = m.resources()["ip_stockpile"]
    if not fo.canAnnex(pid):
        raise CommandError("planet %s cannot be annexed now (cost would be %s IP; you have %s IP). %s" % (m.ref(pid), fnum(cost, 1), fnum(stock, 1), annex_requirements(pid)))
    committed = m.resources().get("ip_spending_this_turn", 0.0)
    if cost > stock - committed + 0.001:
        raise CommandError(
            "planet %s can be annexed but you cannot afford it: cost %s IP, stockpile %s IP, already committed this turn %s IP."
            % (m.ref(pid), fnum(cost, 1), fnum(stock, 1), fnum(committed, 1))
        )
    res = fo.issueAnnexOrder(pid)
    ctx.record("annex planet %s for %s IP" % (m.ref(pid), fnum(cost, 1)), res)
    if not res:
        raise CommandError("annex order rejected by the game. " + annex_requirements(pid))
    ids = [oid for oid, _d in fo.issuedOrders()]
    if ids:
        m.ANNEX_ORDERS[max(ids)] = pid
    return "OK: planet %s will be annexed next turn for %s IP (stockpile %s IP). Check `fo status` next turn to confirm." % (m.ref(pid), fnum(cost, 1), fnum(stock, 1))


def annex_diagnosis(pid):
    """Which parts of the species' annexation condition fail: {"never": bool, "missing": [texts]} or None (old game binary)."""
    if not hasattr(fo, "annexDiagnosis"):
        return None
    try:
        parts = [(str(txt), bool(ok)) for txt, ok in fo.annexDiagnosis(pid)]
    except Exception:
        return None
    u = m.universe()
    p = u.getPlanet(pid)
    out = {"never": False, "missing": []}
    known = [
        # the supply requirement must be tested first: its text also contains the "TurnsSince..." tests of the annexing planet
        ("ResourceSupplyConnected", "its system %s is not supply-CONNECTED to a planet you have owned for more than one turn - extend your supply range to it "
                                    "(fleet supply alone is not enough; see the supply groups in `fo empire`)" % m.ref(p.systemID)),
        ("TurnsSinceLastConquered", "the planet was conquered last turn (wait a turn)"),
        ("TurnsSinceAnnexation", "the planet was annexed last turn (wait a turn)"),
        ("TurnsSinceColonization", "the planet was colonised last turn (wait a turn)"),
        ("VisibleToEmpire", "you cannot see the planet now - park a ship in its system or extend detection range/strength"),
        ("Population", "the planet has no population"),
        ("RebelTroops", "there are rebel troops on the planet"),
        ("OwnedBy", "it is owned by an empire you are not at war with"),
        ("Building name", "it requires a certain building (see the raw condition)"),
    ]
    for txt, ok in parts:
        flat = " ".join(txt.split())
        if ok:
            continue
        if flat in ("NoObject", "None") or flat.startswith("NoObject"):
            out["never"] = True
            continue
        for key, human in known:
            if key in flat:
                out["missing"].append(human)
                break
        else:
            out["missing"].append("special requirement of this species not met: " + flat[:300])
    if len(parts) == 1 and not parts[0][1] and not out["missing"]:
        out["never"] = True
    return out


def annex_requirements(pid):
    """Explains which annexation requirement is not met."""
    u = m.universe()
    p = u.getPlanet(pid)
    if not p.speciesName or m.cur(p, M.population) <= 0:
        return "Only populated planets can be annexed (use an outpost or colony ship for empty planets)."
    missing = []
    me = m.my_id()
    if not p.unowned:
        if p.ownedBy(me):
            return "The planet is already yours."
        try:
            at_war = fo.getEmpire().atWarWith(p.owner) if hasattr(fo.getEmpire(), "atWarWith") else True
        except Exception:
            at_war = True
        if not at_war:
            missing.append("it is owned by an empire you are not at war with")
    try:
        vis = m.visibility(pid)
    except Exception:
        vis = "?"
    if vis not in ("partial", "full"):
        missing.append("you cannot currently see the planet (visibility now: %s) - park a ship in its system or extend detection range" % vis)
    try:
        supplied = set(int(x) for x in fo.getEmpire().fleetSupplyableSystemIDs)
    except Exception:
        supplied = set()
    if p.systemID not in supplied:
        missing.append("its system %s is outside your supply network - extend supply range there (outpost nearby, supply techs)" % m.ref(p.systemID))
    diag = annex_diagnosis(pid)
    if diag is not None:
        if diag.get("never"):
            return ("IMPOSSIBLE: planets of the species %s can never be annexed (a fixed rule of that species). "
                    "The only way to get this planet is invasion with troops (`fo planet %d` shows its troops)." % (named(p.speciesName), pid))
        missing = diag["missing"] or missing
    if not missing:
        missing.append("it was conquered/annexed/colonised last turn, has rebel troops, or its system is not supply-CONNECTED to one of your established planets")
    txt = annex_cost_breakdown(pid)
    return "Missing: " + "; ".join(missing) + "." + (" " + txt if txt else "") + " Requirements: `fo help annex`."


def species_opinion(species, empire_id):
    try:
        return float(fo.speciesOpinionOfEmpire(species, empire_id)[0])
    except Exception:
        return None


OPINION_HELP = ("Opinion of a species about an empire moves at most 1 per turn toward a target the server computes (clients cannot see the "
                "target): policies the species likes raise it, disliked ones lower it; founding colonies of it raises it; invading its planets "
                "and losing/destroying its ships lower it. It matters for annexation: the annex cost is multiplied by "
                "base^(owner's opinion - your opinion), so a higher opinion of YOU makes its planets cheaper to annex.")


def annex_cost_breakdown(pid):
    """One line explaining the engine's default annexation cost for planet pid (Species.cpp DefaultAnnexationCost)."""
    try:
        p = m.universe().getPlanet(pid)
        cost = fo.annexationCost(pid)
        if not p or not p.speciesName or cost is None or cost < 0:
            return ""
        pop = m.cur(p, M.population)
        stab = m.cur(p, M.happiness)
        scal = rule_value("RULE_ANNEX_COST_SCALING", None)
        ob = rule_value("RULE_ANNEX_COST_OPINION_EXP_BASE", None)
        sb = rule_value("RULE_ANNEX_COST_STABILITY_EXP_BASE", None)
        mn = rule_value("RULE_ANNEX_COST_MINIMUM", 0.0)
        mine = species_opinion(p.speciesName, m.my_id()) or 0.0
        owner_op = 0.0 if p.unowned else (species_opinion(p.speciesName, p.owner) or 0.0)
        if not all(isinstance(x, float) for x in (scal, ob, sb)):
            return "Annex cost %s IP. %s" % (fnum(cost, 1), OPINION_HELP)
        core = scal * pop * (ob ** (owner_op - mine)) * (sb ** stab)
        rest = cost - core
        parts = ["pop %s x %s" % (fnum(pop, 1), fnum(scal, 2)),
                 "x [%s^(%s's opinion of the owner %s - its opinion of you %s) = %s]" % (fnum(ob, 2), p.speciesName, fnum(owner_op, 1), fnum(mine, 1), fnum(ob ** (owner_op - mine), 2)),
                 "x [%s^(planet stability %s) = %s]" % (fnum(sb, 2), fnum(stab, 1), fnum(sb ** stab, 2))]
        txt = "Annex cost %s IP = %s" % (fnum(cost, 1), " ".join(parts))
        if abs(rest) >= 0.5:
            txt += " + %s for buildings on it" % fnum(rest, 1) if cost > mn + 0.01 else " (raised to the minimum %s)" % fnum(mn, 1)
        txt += (". Cost changes when population, stability or opinions change (opinion moves up to 1 per turn; liked policies raise "
                "%s's opinion of you, disliked ones lower it; see `fo species %s`)." % (p.speciesName, p.speciesName))
        return txt
    except Exception:
        return ""


@command("scrap", "scrap <ship|building>", "scrap a ship or building (takes effect next turn)", "Ships and fleets", mutating=True)
def cmd_scrap(ctx, args):
    need(args, 1, "scrap")
    fl_ = m.universe().getFleet(as_int(args[0])) if as_int(args[0]) is not None else None
    if fl_ is not None and not m.is_destroyed(fl_.id):
        raise CommandError("%s is a fleet; scrap its ships one by one: %s" % (m.ref(fl_.id), " ; ".join("fo scrap %d" % sid_ for sid_ in fl_.shipIDs)))
    kind, oid = resolve(args[0], ("ship", "building"))
    obj = m.universe().getShip(oid) if kind == "ship" else m.universe().getBuilding(oid)
    if obj is not None and getattr(obj, "orderedScrapped", False):
        return "Nothing changed: %s %s is already ordered to be scrapped this turn (`fo orders`, `fo undo <id>` to take it back)." % (kind, m.ref(oid))
    res = fo.issueScrapOrder(oid)
    ctx.record("scrap %s %s" % (kind, m.ref(oid)), res, key=("scrap", oid))
    if not res:
        raise CommandError("scrap order rejected (object must be yours)")
    scr = ctx.bridge.persist.setdefault("scraps", [])
    scr[:] = [r_ for r_ in scr if r_["turn"] >= fo.currentTurn() - 1 and r_["id"] != oid]
    scr.append({"turn": fo.currentTurn(), "id": oid, "kind": kind, "name": m.ref(oid)})
    warn = ""
    if kind == "building" and obj is not None and obj.buildingTypeName in ("BLD_IMPERIAL_PALACE", "BLD_REGIONAL_ADMIN", "BLD_SHIPYARD_BASE"):
        warn = "\nWARNING: %s is a key building (capital functions / supply range / ship construction). Take it back with `fo undo` if this was not intended." % named(obj.buildingTypeName)
    return "OK: %s %s will be scrapped at the end of this turn (no refund; `fo orders` + `fo undo <id>` takes it back this turn).%s" % (kind, m.ref(oid), warn)


@command(
    "split",
    "split <ship> [<ship> ...] [--name NAME]",
    "move ships out of their fleet into a new fleet",
    "Ships and fleets",
    mutating=True,
)
def cmd_split(ctx, args):
    name = pop_opt(args, "--name", None)
    need(args, 1, "split")
    u = m.universe()
    ships = []
    for tok in args:
        shid = resolve(tok, "ship")[1]
        if not u.getShip(shid).ownedBy(m.my_id()):
            raise CommandError("ship %s is not yours" % m.ref(shid))
        ships.append(shid)
    first = u.getShip(ships[0])
    if first.systemID < 0:
        raise CommandError("ships must be in a system (not in transit) to be reorganised")
    parent = u.getFleet(first.fleetID)
    if parent is not None and set(parent.shipIDs) <= set(ships):
        raise CommandError("these are ALL the ships of fleet %s - there is nothing to split off (the fleet would only lose its name and its move order). "
                           "Use `fo rename %d <name>` / `fo move %d <system>` on the fleet itself." % (m.ref(parent.id), parent.id, parent.id))
    parent_stance = m.enum_name(parent.aggression).replace("FLEET_", "").lower() if parent else None
    new_id = fo.issueNewFleetOrder(name or ("%s fleet" % first.name), ships[0])
    if new_id is None or new_id <= 0:
        raise CommandError("could not create a new fleet")
    if parent_stance in STANCES:
        fo.issueFleetAggressionOrder(new_id, STANCES[parent_stance])
    for shid in ships[1:]:
        if not fo.issueFleetTransferOrder(shid, new_id):
            ctx.warnings.append("ship %s could not be transferred (different system?)" % m.ref(shid))
    ctx.record("split ships %s into new fleet %d" % (ships, new_id), True)
    return "OK: new fleet [%d] created with ship(s) %s, stance %s (same as the old fleet).%s" % (new_id, ", ".join(m.ref(s) for s in ships), parent_stance, (" " + " ".join(ctx.warnings)) if ctx.warnings else "")


@command("merge", "merge <fleet>[,<fleet>...] <into fleet> | merge --all <into fleet>", "move all ships of one or more fleets into another fleet in the same system", "Ships and fleets", mutating=True,
         long="""`fo merge 12,15,18 20` empties fleets 12, 15 and 18 into fleet 20. `fo merge --all 20` takes every other stationary fleet of
yours in the same system that has the same role as fleet 20 (warships into a warship fleet, troop ships into a troop fleet...).
New ships always appear as a fleet of their own; the merged fleet keeps the stance of the target fleet and moves at the
speed of its slowest ship.""")
def cmd_merge(ctx, args):
    all_ = pop_flag(args, "--all")
    u = m.universe()
    if all_:
        need(args, 1, "merge")
        dst, fd = own_fleet(args[0])
        if fd.systemID < 0:
            raise CommandError("fleet %s is in transit; fleets can only be merged inside a system" % m.ref(dst))
        role = m.fleet_info(dst)["role"].split("(")[0]
        srcs = []
        for fid in u.getSystem(fd.systemID).fleetIDs:
            f = u.getFleet(fid)
            if fid == dst or not f or not f.ownedBy(m.my_id()) or f.empty or m.is_destroyed(fid):
                continue
            if f.finalDestinationID >= 0 and f.finalDestinationID != f.systemID:
                continue
            if m.fleet_info(fid)["role"].split("(")[0] == role:
                srcs.append(fid)
        if not srcs:
            return "Nothing changed: no other stationary fleet of yours with the same role (%s) is at %s." % (role, m.ref(fd.systemID))
    else:
        need(args, 2, "merge")
        dst, fd = own_fleet(args[-1])
        srcs = []
        for tok in ",".join(args[:-1]).split(","):
            if tok:
                src, fs = own_fleet(tok)
                if src == dst:
                    raise CommandError("fleet %s cannot be merged into itself" % m.ref(dst))
                if fs.systemID < 0 or fs.systemID != fd.systemID:
                    raise CommandError("fleet %s is not in the same system as fleet %s (%s): fleets must be in one system to merge. Nothing was changed."
                                       % (m.ref(src), m.ref(dst), m.ref(fd.systemID) if fd.systemID >= 0 else "in transit"))
                srcs.append(src)
    dst_ref = m.ref(dst)
    total, done = 0, []
    for src in srcs:
        fs = u.getFleet(src)
        src_ref = m.ref(src)
        n = 0
        for shid in list(fs.shipIDs):
            if fo.issueFleetTransferOrder(shid, dst):
                n += 1
        ctx.record("merge fleet %s into %s (%d ships)" % (src_ref, dst_ref, n), n > 0)
        total += n
        if n:
            done.append(src_ref)
            MERGED_AWAY[src] = (fo.currentTurn(), dst)
        for store in ("held", "explore"):
            lst_ = ctx.bridge.persist.get(store) or []
            if src in lst_:
                lst_.remove(src)
    if not total:
        raise CommandError("no ships could be transferred")
    fi = m.fleet_info(dst)
    return "OK: %d ship(s) from %s moved into fleet %s (emptied fleets no longer exist). Fleet %s now: %d ships, %s, damage/bout %s, HP %s, speed %s, stance %s." % (
        total, ", ".join(done), dst_ref, dst_ref, fi["n_ships"], fi["role"], fnum(fi["damage_per_bout"]), fnum(fi["structure"]), fnum(fi["speed"], 0),
        fi["aggression"].replace("FLEET_", "").lower())


@command("rename", "rename <object> <new name>", "rename one of your fleets, ships or planets", "Misc", mutating=True)
def cmd_rename(ctx, args):
    need(args, 2, "rename")
    kind, oid = resolve(args[0], ("fleet", "ship", "planet"))
    name = " ".join(args[1:]).strip()
    if not name:
        raise CommandError("the new name must not be empty")
    res = fo.issueRenameOrder(oid, name)
    ctx.record("rename %s %d to %s" % (kind, oid, name), res)
    if not res:
        raise CommandError("rename rejected (the object must be yours; fleets and ships can be renamed, planets only if you own them)")
    return "OK: %s [%d] renamed to %s." % (kind, oid, name)


# ==================================================================== research
@command(
    "research",
    "research [--all | available [CATEGORY] | done [CATEGORY] | add <TECH>... [--front|--pos N] | move <TECH> <N> | remove <TECH> | clear]",
    "show the research queue, list researchable techs, or change the queue",
    "Research",
    long="""`fo research` shows the queue. `fo research available` lists techs you can research now (all prerequisites known),
cheapest first, optionally for one category (GROWTH, PRODUCTION, LEARNING, CONSTRUCTION, DEFENSE, SHIPS, SPY_...).
`fo research add TECH` appends a tech; prerequisites that are missing are added automatically before it.
`fo research add TECH --front` / `--pos N` / `fo research move TECH N` put it at a position (prerequisites that are
further back are pulled in front of it; ones already earlier stay where they are). `fo research` lists the first 20
queue items, `--all` the whole queue. `fo research done` lists what you have researched.
RP are spent on queue items in order; each tech can absorb at most cost/min_turns RP per turn, the rest flows to the next item.
Unspent RP are lost.""",
)
def cmd_research(ctx, args):
    e = m.me()
    show_all = pop_flag(args, "--all")
    if args and args[0] == "move":
        need(args, 3, "research")
        if as_int(args[2]) is None or as_int(args[2]) < 0:
            raise UsageError("position must be a number >= 0. Usage: fo research move <TECH> <N>")
        return research_add(ctx, [args[1], "--pos", args[2]])
    if args and args[0] in ("done", "researched", "known"):
        names = sorted(n for n in fo.techs() if e.techResearched(n))
        cat = args[1].upper() if len(args) > 1 else None
        by = {}
        for n in names:
            c = fo.getTech(n).category.replace("_CATEGORY", "")
            if cat and cat not in c:
                continue
            by.setdefault(c, []).append(n)
        lines = ["Researched techs (%d of %d):" % (len(names), len(list(fo.techs())))]
        for c in sorted(by):
            lines.append("  %s (%d): %s" % (c, len(by[c]), ", ".join(by[c])))
        return "\n".join(lines), by
    if args and args[0] == "available":
        cat = args[1].upper() if len(args) > 1 else None
        cats = sorted(set(fo.getTech(n).category.replace("_CATEGORY", "") for n in fo.techs() if fo.getTech(n)))
        if cat and not any(cat in c for c in cats) and cat.endswith("S") and any(cat[:-1] in c for c in cats):
            cat = cat[:-1]  # SHIPS -> SHIP_HULLS, SHIP_PARTS, SHIP_WEAPONS
        if cat and not any(cat in c for c in cats):
            raise CommandError("unknown tech category %r. Categories: %s" % (args[1], ", ".join(cats)))
        rows = []
        data = []
        for name in m.researchable_techs():
            ti = m.tech_info(name)
            if cat and cat not in ti["category"].upper():
                continue
            if ti["cost"] >= 9000:
                continue  # placeholder techs that cannot be researched in practice
            rows.append((ti["cost"], [named(name), ti["category"].replace("_CATEGORY", ""), fnum(ti["cost"]), ti["min_turns"], "queued" if ti["in_queue"] else "", unlock_text(ti), t.udesc(ti["short_description"], 70)]))
            data.append(ti)
        rows.sort(key=lambda r: r[0])
        out = table([r[1] for r in rows], ["tech", "category", "cost RP", "min turns", "", "unlocks", "summary"])
        out += "\n%d researchable techs. Details: fo tech <KEY>. Queue: fo research add <KEY>" % len(rows)
        return out, data
    if args and args[0] == "add":
        return research_add(ctx, args[1:])
    if args and args[0] in ("remove", "rm", "dequeue"):
        need(args, 2, "research")
        try:
            name = resolve_key(args[1], [el["tech"] for el in m.research_queue()], "queued tech")
        except CommandError:
            known_ = None
            try:
                known_ = resolve_key(args[1], fo.techs(), "tech")
            except CommandError:
                pass
            if known_:
                raise CommandError("%s is not in the research queue (nothing to remove); `fo research` shows the queue" % named(known_))
            raise
        res = fo.issueDequeueTechOrder(name)
        ctx.record("dequeue tech %s" % name, res)
        refresh_after_order()
        deps = [el["tech"] for el in m.research_queue() if name in (m.tech_info(el["tech"]) or {}).get("prerequisites", [])]
        return "OK: %s removed from the research queue.%s" % (named(name), " WARNING: still queued techs need it and will wait forever: %s (remove them too or re-add %s)." % (", ".join(deps[:6]), name) if deps else "")
    if args and args[0] == "clear":
        names = [el["tech"] for el in m.research_queue()]
        for name in names:
            fo.issueDequeueTechOrder(name)
        ctx.record("clear research queue", True)
        refresh_after_order()
        return "OK: research queue cleared (%d techs removed)." % len(names)
    if args:
        raise UsageError("unknown research subcommand %r. See `fo research --help`." % args[0])
    rq = m.research_queue()
    res = m.resources()
    lines = ["Research: %s RP/turn, %s allocated%s" % (fnum(res["rp"], 2), fnum(res["rp_spent"], 2), "" if res["rp"] - res["rp_spent"] < 0.05 else " (%s WASTED - add techs)" % fnum(res["rp"] - res["rp_spent"], 2))]
    rows = []
    no_rp_said = False
    queued = [el["tech"] for el in rq]
    for i, el in enumerate(rq):
        ti = m.tech_info(el["tech"])
        note = unlock_text(ti)
        el["name"] = uname(el["tech"])
        el["category"] = ti["category"].replace("_CATEGORY", "")
        el["unlocks"] = ti["unlocked_items"]
        if el["allocation"] <= 0:
            missing = [p_ for p_ in ti["prerequisites"] if not e.techResearched(p_)]
            if missing:
                unq = [p_ for p_ in missing if p_ not in queued]
                why = "WAITING for prerequisite %s" % ", ".join(missing) + (" - NOT in the queue, add it: fo research add %s" % " ".join(unq) if unq else " (queued)")
            elif res["rp"] - res["rp_spent"] < 0.05:
                why = "no RP left this turn (items above use it all)" if not no_rp_said else "no RP left"
                no_rp_said = True
            else:
                why = "gets no RP this turn"
            note = why + ("; " + note if note else "")
            el["blocked"] = why
        rows.append([i, named(el["tech"]), el["category"], fnum(el["cost"]), "%s%%" % fnum(100 * el["progress"]), fnum(el["allocation"], 2), eta_text(el["turns_left"]), note])
    n_rows = len(rows)
    if not show_all and n_rows > 20:
        rows = rows[:20]
    lines.append(table(rows, ["#", "tech", "category", "cost RP", "done", "RP/turn", "ETA", "notes / unlocks"]) if rows else "  (queue is empty)")
    if n_rows > len(rows):
        lines.append("... %d more queued techs not shown (`fo research --all`)." % (n_rows - len(rows)))
    lines.append("A tech can absorb at most cost/min-turns RP per turn; the rest flows to the next items. ETA is cumulative.")
    lines.append("List options: fo research available [CATEGORY] | researched: fo research done | details: fo tech <KEY>")
    return "\n".join(lines), {"rp": res["rp"], "rp_spent": res["rp_spent"], "queue": rq}


def unlock_text(ti):
    items = ["%s %s" % (k.replace("UIT_", "").lower(), n) for k, n in ti["unlocked_items"]]
    txt = ", ".join(items)
    if len(txt) > 90:
        txt = txt[:87] + "..."
    return txt


def research_add(ctx, args):
    front = pop_flag(args, "--front")
    pos = pop_opt(args, "--pos", None, int)
    if not args:
        raise CommandError("usage: fo research add <TECH> [--front|--pos N]")
    e = m.me()
    added, msgs = [], []
    names_ = [resolve_key(tok, fo.techs(), "tech") for tok in args]  # every name is checked before anything is queued
    next_base = None
    for name in names_:
        if e.techResearched(name):
            msgs.append("%s is already researched." % named(name))
            continue
        # collect missing prerequisites in dependency order
        order = []

        def visit(tn, seen):
            if tn in seen or e.techResearched(tn):
                return
            seen.add(tn)
            tech = fo.getTech(tn)
            if not tech:
                return
            for pre in tech.prerequisites:
                visit(pre, seen)
            order.append(tn)

        visit(name, set())
        if hasattr(fo, "techResearchable") and not fo.techResearchable(name):
            msgs.append("NOT QUEUED: %s cannot be researched - it is only granted by a special, a building or an event." % named(name))
            continue
        base = 0 if front else (pos if pos is not None else -1)
        if base >= 0 and next_base is not None:
            base = next_base  # several techs with --front / --pos: keep them in the order given
        touched = {}
        q0 = [el.tech for el in e.researchQueue]
        was_queued = name in q0
        if base < 0 and name in q0 and any(tn not in q0 for tn in order[:-1]):
            base = q0.index(name)  # the tech is queued but a prerequisite is not: put the prerequisite right before it
        if base < 0:
            for tn in order:
                if not e.researchQueue.inQueue(tn):
                    fo.issueEnqueueTechOrder(tn, -1)
                    ctx.tag("enqueue tech %s%s" % (tn, "" if tn == name else " (prerequisite of %s)" % name))
                    touched[tn] = "added"
        else:
            cur = base
            for tn in order:
                q_now = [el.tech for el in e.researchQueue]
                qi = q_now.index(tn) if tn in q_now else None
                if tn != name and qi is not None and qi < cur:
                    continue  # a prerequisite that is already earlier in the queue than it has to be
                if tn == name and qi is not None:
                    cur = min(cur, len(q_now) - 1)  # moving a queued tech: the last possible position is the end of the queue
                if qi is None or qi != cur:
                    # the engine inserts BEFORE the tech that stands at the given index now: moving a tech further back needs index + 1 (or -1 = end)
                    eng_pos = cur if (qi is None or qi > cur) else (cur + 1 if cur + 1 < len(q_now) else -1)
                    fo.issueEnqueueTechOrder(tn, eng_pos)
                    ctx.tag("%s tech %s %s position %d%s" % ("move" if qi is not None else "enqueue", tn, "to" if qi is not None else "at", cur, "" if tn == name else " (prerequisite of %s)" % name))
                    touched[tn] = "moved" if qi is not None else "added"
                cur += 1
            q_now = [el.tech for el in e.researchQueue]
            next_base = (q_now.index(name) + 1) if name in q_now else cur
        if touched:
            ctx.bridge.orders_this_turn.append({"argv": ctx.argv, "desc": "%s tech %s%s" % ("move" if was_queued else "enqueue", name, " with prerequisites %s" % ", ".join(order[:-1]) if order[:-1] else ""), "ok": True})
        added.append((name, order, touched))
    refresh_after_order()
    rq = m.research_queue()
    by = {el["tech"]: (i, el) for i, el in enumerate(rq)}
    lines = []
    for name, order, touched in added:
        if name not in by:
            lines.append("NOT QUEUED: %s (the game refused; it may not be researchable)." % named(name))
            continue
        i, el = by[name]
        if not touched and pos is not None and i > pos:
            pre_ = [tn for tn in order[:-1] if tn in by and by[tn][0] >= pos]
            lines.append("No change: %s stays at position %d, it cannot move to %d because its unresearched prerequisite(s) %s must come first (they occupy the places before it)."
                         % (named(name), i, pos, ", ".join("%s at %d" % (tn, by[tn][0]) for tn in pre_) or "-"))
            continue
        if not touched:
            lines.append("No change: %s is already at position %d of the research queue%s." % (
                named(name), i, "" if pos is None and not front else (" (the last position; the queue has %d techs)" % len(rq)) if i == len(rq) - 1 and (pos or 0) >= i else ""))
            continue
        line = "OK: %s is at position %d of the research queue (cost %s RP, %s)." % (named(name), i, fnum(el["cost"]), eta_text(el["turns_left"]))
        pre = [tn for tn in order[:-1] if tn in by]
        if pre:
            line += " Prerequisites before it: " + ", ".join("%s at %d%s" % (tn, by[tn][0], " (%s)" % touched[tn] if tn in touched else "") for tn in pre) + "."
        if pos is not None and i > pos and any(tn in touched for tn in order[:-1]):
            line += " (Not at %d: its unresearched prerequisites were placed first.)" % pos
        waiting = [el2["tech"] for j, el2 in enumerate(rq) if j < i and fo.getTech(el2["tech"]) and name in list(fo.getTech(el2["tech"]).prerequisites)]
        if waiting:
            line += " NOTE: %s need%s it and now stand%s before it in the queue: no RP go to them until it is done." % (", ".join(waiting[:5]), "s" if len(waiting) == 1 else "", "s" if len(waiting) == 1 else "")
        lines.append(line)
    lines += msgs
    if not lines:
        lines.append("Nothing changed: %s already in the research queue (use --front or --pos N to move it; see `fo research`)." % ", ".join(args))
    return "\n".join(lines)


def script_effects(obj, limit=1400):
    """The effects part of a scripted definition (tech, policy, building...) flattened to one line: the exact numbers of the
    game rules. None if the game binary cannot dump it."""
    try:
        dump = obj.dump() if not hasattr(obj, "partClass") else obj.dump(0)
    except TypeError:
        try:
            dump = obj.dump(0)
        except Exception:
            return None
    except Exception:
        return None
    flat = " ".join(str(dump).split())
    i = flat.find("effectsgroups")
    if i < 0:
        return ""
    flat = flat[i + len("effectsgroups"):].lstrip(" =")
    flat = re.sub(r"\s*graphic = \"[^\"]*\"\s*$", "", flat)
    flat = re.sub(r'accountinglabel = "\w+" ?', "", flat)
    flat = re.sub(r"\[\s+", "[", re.sub(r"\s+\]", "]", flat))
    # every building / policy carries the same boilerplate groups for species that like or dislike it: summarise them
    groups = re.split(r"(?=EffectsGroup\b)", flat)
    kept, dropped = [], 0
    for g_ in groups:
        if g_.startswith("EffectsGroup") and ("SpeciesLikes name" in g_ or "SpeciesDislikes name" in g_ or "SetSpeciesEmpireOpinion" in g_ or "SetSpeciesSpeciesOpinion" in g_):
            dropped += 1
            continue
        kept.append(re.sub(r"// from \w+ ", "", g_).strip())
    flat = " | ".join(x_ for x_ in kept if x_ and x_ not in ("[", "]"))
    flat = re.sub(r'\]?\s*icon = "[^"]*"', "", flat).strip("[] ")
    if dropped:
        flat = (flat + " | " if flat else "") + "(+ the standard stability/opinion effects on species that like or dislike it, see `fo species`)"
    flat = re.sub(r"(\d+\.\d*?[1-9])0+\b", r"\1", flat)
    flat = re.sub(r"(\d+)\.0+\b", r"\1", flat)
    if limit and len(flat) > limit:
        flat = flat[:limit].rstrip() + " ... (cut; --raw shows everything)"
    return flat


_REF_CACHE = {}


def referenced_by(key):
    """Other techs, policies and building types whose scripted rules mention `key` (apart from species likes): the places
    where its further consequences are defined."""
    if not _REF_CACHE:
        try:
            for n_ in fo.techs():
                try:
                    _REF_CACHE[("tech", n_)] = fo.getTech(n_).dump()
                except Exception:
                    pass
            for n_ in fo.policies():
                try:
                    _REF_CACHE[("policy", n_)] = fo.getPolicy(n_).dump()
                except Exception:
                    pass
            for n_ in [k for k in t.stringtable() if k.startswith("BLD_") and not k.endswith("_DESC")]:
                bt_ = fo.getBuildingType(n_)
                if bt_:
                    _REF_CACHE[("building", n_)] = bt_.dump(0)
        except Exception:
            pass
        _REF_CACHE[("", "")] = ""
    out = []
    pat = re.compile(r'(?<!SpeciesLikes name = )(?<!SpeciesDislikes name = )"%s"' % re.escape(key))
    for (kind, n_), dump in sorted(_REF_CACHE.items()):
        if n_ == key or not dump:
            continue
        if pat.search(dump):
            out.append((kind, n_))
    return out


def referenced_line(key):
    refs = referenced_by(key)
    if not refs:
        return None
    return ("  the rules of these also mention it (its further consequences are defined there): "
            + ", ".join("%s %s" % (k_, n_) for k_, n_ in refs[:14]) + (" +%d more" % (len(refs) - 14) if len(refs) > 14 else "")
            + "  - look at them with `fo tech|policy|building-type <KEY>`")


EFFECT_LEGEND = ("(game script: Target = the object that is changed, Source = your capital or the object that carries the effect, Value = the meter's value before this effect; "
                 "SetTarget<X>/SetMax<X> change what a meter grows towards; scope = which objects are changed, activation = when)")


@command("tech", "tech <TECH> [--raw]", "details of a technology: cost, prerequisites, what it unlocks, description, exact effects", "Research")
def cmd_tech(ctx, args):
    raw = pop_flag(args, "--raw")
    need(args, 1, "tech")
    name = resolve_key(args[0], fo.techs(), "tech")
    ti = m.tech_info(name)
    done_ = m.me().techResearched(name)
    lines = [
        "Tech %s | category %s | status: %s%s" % (named(name), ti["category"].replace("_CATEGORY", ""), "RESEARCHED" if done_ else ti["status"], " (in queue)" if ti["in_queue"] else ""),
        ("  cost %s RP, minimum %d turns" % (fnum(ti["cost"]), ti["min_turns"])) + ("" if done_ else ", progress %s%%" % fnum(100 * ti["progress"])),

        "  prerequisites: " + (", ".join("%s%s" % (named(p), " (done)" if m.me().techResearched(p) else (" (not researched - but not needed any more)" if done_ else " (MISSING)")) for p in ti["prerequisites"]) or "none"),
        "  unlocks items: " + (", ".join("%s %s" % (k.replace("UIT_", "").lower(), named(n)) for k, n in ti["unlocked_items"]) or "none"),
        "  leads to techs: " + (", ".join(named(x) for x in ti["unlocked_techs"]) or "none"),
        "  summary: " + t.udesc(ti["short_description"]),
        "  description: " + t.udesc(ti["description"]),
    ]
    eff = script_effects(fo.getTech(name), None if raw else 1400)
    if eff:
        lines.append("  exact effects " + EFFECT_LEGEND + ":")
        lines.append("    " + eff)
    elif eff == "":
        lines.append("  exact effects: none of its own (it only unlocks the items / techs listed above)")
    ti["effects_script"] = eff
    return "\n".join(lines), ti


# ================================================================== production
def building_options(planet_filter=None):
    e = m.me()
    eid = m.my_id()
    pids = m.my_planet_ids()
    out = []
    for name in e.availableBuildingTypes:
        bt = fo.getBuildingType(name)
        if not bt or name == "BLD_SUPER_TEST":
            continue
        locs = []
        for pid in pids:
            if planet_filter is not None and pid != planet_filter:
                continue
            try:
                # both conditions are needed: the engine silently ignores an enqueue that is not also producible
                if bt.canBeEnqueued(eid, pid) and bt.canBeProduced(eid, pid):
                    locs.append(pid)
            except Exception:
                pass
        if not locs:
            continue
        cost = bt.productionCost(eid, locs[0])
        time_ = bt.productionTime(eid, locs[0])
        out.append({"name": name, "locations": locs, "cost": round(cost, 1), "min_turns": int(time_)})
    return out


def ship_options(planet_filter=None):
    e = m.me()
    eid = m.my_id()
    pids = m.my_planet_ids()
    out = []
    for did in e.availableShipDesigns:
        d = fo.getShipDesign(did)
        if not d:
            continue
        locs = []
        for pid in pids:
            if planet_filter is not None and pid != planet_filter:
                continue
            try:
                if d.productionLocationForEmpire(eid, pid):
                    locs.append(pid)
            except Exception:
                pass
        info = m.design_info(did)
        if locs:
            info["cost"], info["min_turns"] = m.design_cost_at(did, locs[0])
        else:
            info["cost"], info["min_turns"] = None, None
        info["locations"] = locs
        out.append(info)
    return out


def part_actuals():
    """{part name: (capacity, secondary stat)} as currently measured on my own ships (includes tech upgrades and species skill)."""
    u = m.universe()
    out = {}
    for fid in m.my_fleet_ids():
        f = u.getFleet(fid)
        for shid in f.shipIDs:
            sh = u.getShip(shid)
            if not sh or not sh.design:
                continue
            for pn in set(p_ for p_ in sh.design.parts if p_):
                try:
                    cap = sh.currentPartMeterValue(M.maxCapacity, pn)
                    sec = sh.currentPartMeterValue(M.maxSecondaryStat, pn)
                except Exception:
                    continue
                if cap > 0 and (pn not in out or cap > out[pn][0]):
                    out[pn] = (round(cap, 2), round(sec, 2))
    return out


def design_actual(info, actuals=None):
    """Damage per bout of a design with today's weapon upgrades, where known from existing ships: (value, complete?)."""
    if info.get("damage_per_bout_now") is not None:  # measured by the engine for a ship built now
        return (info["damage_per_bout_now"], True) if (info["damage_per_bout_now"] or info.get("is_armed")) else None
    actuals = part_actuals() if actuals is None else actuals
    total, complete, any_weapon = 0.0, True, False
    for pn in info["parts"]:
        part = fo.getShipPart(pn)
        if not part or part.partClass != fo.shipPartClass.shortRange:
            continue
        any_weapon = True
        if pn in actuals:
            total += actuals[pn][0] * max(1, int(actuals[pn][1] or 1))
        else:
            complete = False
            total += part.capacity * max(1, int(part.secondaryStat or 1))
    if not any_weapon:
        return None
    return round(total, 1), complete


def attack_text(info, act):
    if act is None:
        return "attack %s" % fnum(info["attack"])
    ftr = (" + fighters up to %s/bout once launched" % fnum(info["fighter_damage_per_bout_now"])) if info.get("fighter_damage_per_bout_now") else ""
    return "damage/bout %s%s%s (base value without upgrades: %s)" % (fnum(act[0]), "" if act[1] else " or more - some weapons not yet measured on a ship of yours", ftr, fnum(info["attack"]))


def design_species_lines(did, locs=None):
    """Lines that show how a design's numbers differ with the species that builds it (pilot and troop skills), for my
    planets where it can be built. Empty when every such species gives the same ship."""
    u = m.universe()
    d = fo.getShipDesign(did)
    if locs is None:
        locs = [p for p in m.my_planet_ids() if d and d.productionLocationForEmpire(m.my_id(), p)]
    by_sp = {}
    for pid in locs:
        sp = u.getPlanet(pid).speciesName
        if sp:
            by_sp.setdefault(sp, []).append(pid)
    rows = []
    for sp, pids in sorted(by_sp.items()):
        real = m.design_real(did, sp)
        if not real:
            continue
        rows.append((sp, pids, real))
    sig = set((r_["damage_per_bout"], r_["fighter_damage_per_bout"], r_["troops"], r_["structure"], r_["shield"], r_["speed"], r_["fuel"]) for _sp, _p, r_ in rows)
    if len(sig) < 2:
        return []
    out = ["  The crew species changes the ship (pilot / troop skills). Built at:"]
    for sp, pids, r_ in rows:
        out.append("    %s (%s): damage/bout %s%s, HP %s, shields %s, troops %s, speed %s, fuel %s" % (
            ", ".join(m.ref(p_) for p_ in pids[:4]) + (" +%d more" % (len(pids) - 4) if len(pids) > 4 else ""), named(sp), fnum(r_["damage_per_bout"]),
            (" + fighters %s" % fnum(r_["fighter_damage_per_bout"])) if r_["fighter_damage_per_bout"] else "", fnum(r_["structure"]), fnum(r_["shield"]), fnum(r_["troops"]),
            fnum(r_["speed"], 0), fnum(r_["fuel"])))
    return out


def design_purpose(info):
    tags = []
    if info["is_armed"] or info["has_fighters"]:
        tags.append("warship")
    if info["can_colonize"]:
        tags.append("outpost" if info["colony_capacity"] == 0 else "colony")
    if info["can_invade"]:
        tags.append("troops %s" % fnum(info["troops"]))
    if not tags:
        tags.append("scout/utility")
    return "+".join(tags)


@command(
    "production",
    "production [options [PLANET] | remove <#> | move <#> <new #> | quantity <#> <N> | pause <#> | resume <#>]",
    "show the production queue, list what can be built where, or edit the queue",
    "Production",
    aliases=("prod",),
    long="""`fo production` shows the queue; `fo production options` lists every building and ship design you can produce now and
at which of your planets. Add items with `fo build` (buildings) and `fo build-ship` (ships).
PP are spent on queue items in order; each item can absorb at most cost/min_turns PP per turn (so nothing finishes faster
than its minimum build time). Unspent PP are lost, so keep enough items queued. Ships need a planet with a shipyard
(BLD_SHIPYARD_BASE) and a species that can build ships; outposts cannot build ships.""",
)
def cmd_production(ctx, args):
    if args and args[0] == "options":
        pf = resolve(args[1], "planet")[1] if len(args) > 1 else None
        lines = []
        bo = building_options(pf)
        lines.append("Buildings you can enqueue:")
        rows = []
        for b in sorted(bo, key=lambda b: b["cost"]):
            locs = ", ".join(m.ref(p) for p in b["locations"][:6]) + (" +%d more" % (len(b["locations"]) - 6) if len(b["locations"]) > 6 else "")
            rows.append([named(b["name"]), fnum(b["cost"]), b["min_turns"], locs, t.udesc(b["name"] + "_DESC", 90)])
        lines.append(table(rows, ["building", "cost PP", "min turns", "possible locations", "summary"], indent="  ") if rows else "  none")
        so = ship_options(pf)
        u_ = m.universe()
        opt_species = (u_.getPlanet(pf).speciesName or None) if pf is not None else None
        if opt_species is None and m.me().capitalID >= 0:
            opt_species = u_.getPlanet(m.me().capitalID).speciesName or None
        species_matter = False
        lines.append("")
        lines.append("Ship designs you can build:")
        rows = []
        n_noloc = sum(1 for d in so if not d["locations"])
        for d in sorted(so, key=lambda d: (d["cost"] is None, d["cost"] or 0)):
            if pf is not None and not d["locations"]:
                continue
            locs = ", ".join(m.ref(p) for p in d["locations"][:5]) + (" +%d more" % (len(d["locations"]) - 5) if len(d["locations"]) > 5 else "")
            real = m.design_real(d["id"], opt_species) or {}
            d["real"] = real
            if real.get("damage_per_bout", 0) != (m.design_real(d["id"]) or {}).get("damage_per_bout", 0) or len(set(
                    (m.design_real(d["id"], u_.getPlanet(p_).speciesName) or {}).get("damage_per_bout", 0) for p_ in d["locations"] if u_.getPlanet(p_).speciesName)) > 1:
                species_matter = True
            rows.append(
                [
                    "%s [design %d]" % (d["name"], d["id"]),
                    design_purpose(d),
                    fnum(d["cost"]) if d["cost"] is not None else "?",
                    d["min_turns"] if d["min_turns"] is not None else "?",
                    fnum(real.get("damage_per_bout", d["attack"])) + (" +ftr %s" % fnum(real["fighter_damage_per_bout"]) if real.get("fighter_damage_per_bout") else ""),
                    fnum(real.get("structure", d["structure"])),
                    fnum(real.get("troops", d.get("troops", 0))) if (real.get("troops") or d.get("troops")) else "",
                    fnum(d["speed"], 0),
                    fnum(d["fuel"]),
                    locs or "NO VALID LOCATION (need shipyard / drydock?)",
                ]
            )
        lines.append(table(rows, ["design", "purpose", "cost PP", "min turns", "dmg/bout", "HP", "troops", "speed", "fuel", "can be built at"], indent="  ") if rows else "  none")
        lines.append("  dmg/bout, HP and troops are what a ship built NOW gets (researched upgrades included) with a crew of %s%s."
                     % (named(opt_species) if opt_species else "your capital's species", (" - the species of %s" % m.ref(pf)) if pf is not None else " (your capital's species)"))
        if species_matter and pf is None:
            lines.append("  Some of your other shipyard planets have a species with different pilot/troop skills: `fo production options <planet>` or `fo design <id>` shows the numbers there.")
        if pf is not None and n_noloc:
            lines.append("  (%d designs cannot be built at %s: every ship needs a shipyard (BLD_SHIPYARD_BASE) on a populated planet whose species can build ships; some hulls need more "
                         "(e.g. a drydock BLD_SHIPYARD_ORBITAL_DRYDOCK, or special yards) - `fo hulls` and `fo design <id>` name the requirement)" % (n_noloc, m.ref(pf)))
        lines.append("")
        lines.append("Enqueue: fo build <BUILDING> <planet>   |   fo build-ship <design id> <planet> [quantity]")
        lines.append("Design details: fo design <id>; building details: fo building-type <KEY>; create designs: fo design-create --help")
        return "\n".join(lines), {"buildings": bo, "ships": so}
    if args and args[0] in ("remove", "rm", "dequeue"):
        need(args, 2, "production")
        idx = prod_index(args[1])
        el = m.production_queue()[idx]
        if el.get("removed"):
            raise CommandError("item #%d (%s) is already marked for removal; it disappears when the turn ends" % (idx, el["name"]))
        res = fo.issueDequeueProductionOrder(idx)
        refresh_after_order()
        ok = bool(res) and m.production_queue()[idx].get("removed")
        ctx.record("dequeue production item %d (%s)" % (idx, el["name"]), ok)
        if not ok:
            raise CommandError("the game refused to remove item #%d (%s)" % (idx, el["name"]))
        return ("OK: #%d %s is marked for removal: it gets no more PP now and disappears from the queue when the turn ends "
                "(until then it keeps its index and is shown as REMOVED). Progress already made is lost.\n" % (idx, el["name"])) + cmd_production(ctx, [])[0]
    if args and args[0] == "move":
        need(args, 3, "production")
        idx = prod_index(args[1])
        new = prod_index(args[2])
        if idx == new:
            raise CommandError("item #%d is already at that position" % idx)
        if m.production_queue()[idx].get("removed"):
            raise CommandError("item #%d was removed this turn (it disappears when the turn ends) and cannot be moved" % idx)
        name = m.production_queue()[idx]["name"]
        # the engine inserts *before* the given position counted in the old queue, so moving down needs target + 1
        res = fo.issueRequeueProductionOrder(idx, new + 1 if new > idx else new)
        refresh_after_order()
        pq = m.production_queue()
        ok = bool(res) and pq[new]["name"] == name
        ctx.record("move production item %d (%s) to position %d" % (idx, name, new), ok)
        if not ok:
            raise CommandError("the game did not move item #%d to #%d" % (idx, new))
        return "OK: %s moved from #%d to #%d.\n" % (name, idx, new) + cmd_production(ctx, [])[0]
    if args and args[0] == "quantity":
        need(args, 3, "production")
        idx = prod_index(args[1])
        n = as_int(args[2])
        if not n or n < 1:
            raise UsageError("quantity must be a positive number")
        el = m.production_queue()[idx]
        if el.get("removed"):
            raise CommandError("item #%d (%s) was removed this turn" % (idx, el["name"]))
        if el["type"] != "BT_SHIP":
            raise CommandError("only ship items have a quantity (item #%d is a building)" % idx)
        res = fo.issueChangeProductionQuantityOrder(idx, n, el["blocksize"])
        refresh_after_order()
        ok = bool(res) and m.production_queue()[idx]["remaining"] == n
        ctx.record("set quantity of production item %d (%s) to %d" % (idx, el["name"], n), ok)
        if not ok:
            raise CommandError("the game did not change the quantity of item #%d" % idx)
        el2_ = m.production_queue()[idx]
        return "OK: item #%d now builds %d ship(s) in total%s. %s" % (
            idx, el2_["remaining"] * max(1, el2_["blocksize"]),
            " (%d batches of %d ships built in parallel: `quantity` sets the number of batches)" % (el2_["remaining"], el2_["blocksize"]) if el2_["blocksize"] > 1
            else " one after another (use `fo build-ship ... --parallel` to build several at the same time)",
            prod_item_text(el2_))
    if args and args[0] in ("pause", "resume"):
        need(args, 2, "production")
        idx = prod_index(args[1])
        want = args[0] == "pause"
        el = m.production_queue()[idx]
        if el.get("removed"):
            raise CommandError("item #%d (%s) was removed this turn (it disappears when the turn ends) and cannot be paused or resumed" % (idx, el["name"]))
        if el["paused"] == want:
            raise CommandError("item #%d (%s) is %s" % (idx, el["name"], "already paused" if want else "not paused"))
        res = fo.issuePauseProductionOrder(idx, want)
        refresh_after_order()
        ok = bool(res) and m.production_queue()[idx]["paused"] == want
        ctx.record("%s production item %d (%s)" % (args[0], idx, el["name"]), ok)
        ctx.counter = ["production", "resume" if want else "pause", idx]
        if not ok:
            raise CommandError("the game did not %s item #%d (%s)" % (args[0], idx, el["name"]))
        return "OK: item #%d %s %sd.\n" % (idx, el["name"], args[0]) + cmd_production(ctx, [])[0]
    if args:
        raise UsageError("unknown production subcommand %r. See `fo production --help`." % args[0])
    pq = m.production_queue()
    res = m.resources()
    wl = pp_waste_lines() if res["pp"] - res["pp_spent"] >= 0.05 else []
    lines = ["Production: %s PP/turn, %s allocated%s" % (fnum(res["pp"], 2), fnum(res["pp_spent"], 2), "" if res["pp"] - res["pp_spent"] < 0.05 else
                                                       " (%s WASTED%s)" % (fnum(res["pp"] - res["pp_spent"], 2), ":" if wl else " - queue more items"))]
    lines += wl
    if not pq:
        lines.append("  (queue is empty)")
    for el in pq:
        lines.append("  " + prod_item_text(el))
    lines.append("What can be built: fo production options")
    return "\n".join(lines), pq


def prod_index(tok):
    i = as_int(tok)
    n = len(m.production_queue())
    if i is None or i < 0 or i >= n:
        raise CommandError("production queue index must be between 0 and %d (see `fo production`)" % (n - 1))
    return i


@command(
    "build",
    "build <BUILDING> <planet> [--front]",
    "enqueue a building at one of your planets",
    "Production",
    mutating=True,
    long="""Example: fo build BLD_SHIPYARD_BASE 1234. See `fo production options` for what can be built where.
To populate one of your OUTPOSTS with a species use the colony buildings BLD_COL_<SPECIES> (cheap, needs a planet of that
species with population >= 3 connected by supply).""",
)
def cmd_build(ctx, args):
    front = pop_flag(args, "--front")
    need(args, 2, "build")
    name = resolve_key(args[0], [b for b in m.me().availableBuildingTypes], "available building type")
    pid = resolve(args[1], "planet")[1]
    bt = fo.getBuildingType(name)
    eid = m.my_id()
    if not (bt.canBeEnqueued(eid, pid) and bt.canBeProduced(eid, pid)):
        opts = [b for b in building_options() if b["name"] == name]
        where = ", ".join(m.ref(p) for p in opts[0]["locations"][:10]) if opts and opts[0]["locations"] else "nowhere at the moment"
        raise CommandError("%s cannot be built at %s. Valid locations now: %s. Requirements: see `fo building-type %s`." % (named(name), m.ref(pid), where, name))
    try:
        dump0 = " ".join(bt.dump(0).split())
        queued_same = [el_ for el_ in m.production_queue() if el_["type"] == "BT_BUILDING" and el_["name"] == name and not el_.get("removed")]
        one_per_empire = bool(re.search(r'Number low = 0 high = 0 condition = And \[ ?Building name = "%s"' % name, dump0))
        if queued_same and (one_per_empire or any(el_["location"] == pid for el_ in queued_same)):
            where_ = ", ".join(m.ref(el_["location"]) for el_ in queued_same)
            raise CommandError("%s is already on your production queue (at %s) and %s: a second one would never be built and would block PP. "
                               "`fo production` shows the queue; `fo production remove <#>` takes the other one off." % (
                                   named(name), where_, "only one per empire may exist" if one_per_empire else "only one per planet may exist"))
    except CommandError:
        raise
    except Exception:
        pass
    n_before = len(m.production_queue())
    res = fo.issueEnqueueBuildingProductionOrder(name, pid)
    refresh_after_order()
    pq = m.production_queue()
    ok = bool(res) and len(pq) == n_before + 1 and pq[-1]["name"] == name
    ctx.record("enqueue building %s at %s" % (name, m.ref(pid)), ok)
    if not ok:
        raise CommandError("the game rejected enqueueing %s at %s (nothing was added to the queue). Requirements: see `fo building-type %s`." % (named(name), m.ref(pid), name))
    warn = colony_building_warning(name, pid)
    if front and len(pq) > 1:
        fo.issueRequeueProductionOrder(len(pq) - 1, 0)
        refresh_after_order()
        pq = m.production_queue()
        el = pq[0]
    else:
        el = pq[-1]
    return "OK: queued " + prod_item_text(el) + warn


def colony_building_warning(name, pid):
    """Warns when a BLD_COL_<SPECIES> building would put a species on a planet where it cannot live."""
    if not name.startswith("BLD_COL_"):
        return ""
    sp = "SP_" + name[len("BLD_COL_"):]
    try:
        planet = m.universe().getPlanet(pid)
        mp = est_max_pop(planet, sp)
    except Exception:
        return ""
    if mp is None:
        return ""
    if mp <= 0:
        return ("\nWARNING: estimated max population of %s on %s is %s - the colony would die out (the PP would be wasted). "
                "Choose a species with a better environment for this planet (`fo planet %d`) or research growth techs first." % (sp, m.ref(pid), fnum(mp), pid))
    if mp < 3:
        return "\nNote: estimated max population of %s on %s is only %s." % (sp, m.ref(pid), fnum(mp))
    return ""


@command(
    "build-ship",
    "build-ship <design id|name> [<planet> [quantity]] [--front] [--parallel]",
    "enqueue ships of a design at one of your planets with a shipyard",
    "Production",
    mutating=True,
    aliases=("buildship", "ship-build"),
)
def cmd_build_ship(ctx, args):
    front = pop_flag(args, "--front")
    parallel = pop_flag(args, "--parallel")
    need(args, 1, "build-ship")
    did = resolve_design(args[0])
    if len(args) == 1:
        # no location given: capital if it can build the design, else the first valid location
        opts = [s_ for s_ in ship_options() if s_["id"] == did]
        locs = list(opts[0]["locations"]) if opts else []
        cap = fo.getEmpire().capitalID
        if not locs:
            raise CommandError("design %s cannot be built anywhere right now (see `fo designs`, `fo production options`)" % args[0])
        pid = cap if cap in locs else locs[0]
    else:
        pid = resolve(args[1], "planet")[1]
    qty = as_int(args[2]) if len(args) > 2 else 1
    if not qty or qty < 1:
        raise UsageError("quantity must be a positive number")
    d = fo.getShipDesign(did)
    eid = m.my_id()
    if not d.productionLocationForEmpire(eid, pid):
        opts = [s for s in ship_options() if s["id"] == did]
        where = ", ".join(m.ref(p) for p in opts[0]["locations"][:10]) if opts and opts[0]["locations"] else "nowhere at the moment"
        raise CommandError(
            "design %s [design %d] cannot be built at %s. Valid locations now: %s. Ships need a shipyard (BLD_SHIPYARD_BASE) on a populated planet "
            "whose species can build ships; some hulls need extra buildings (e.g. drydock BLD_SHIPYARD_ORBITAL_DRYDOCK)." % (d.name, did, m.ref(pid), where)
        )
    n_before = len(m.production_queue())
    res = fo.issueEnqueueShipProductionOrder(did, pid)
    refresh_after_order()
    pq = m.production_queue()
    ok = bool(res) and len(pq) == n_before + 1 and pq[-1]["design_id"] == did
    ctx.record("enqueue %d x ship design %d (%s) at %s" % (qty, did, d.name, m.ref(pid)), ok)
    if not ok:
        raise CommandError("the game rejected enqueueing design %d at %s (nothing was added to the queue)" % (did, m.ref(pid)))
    idx = len(pq) - 1
    if qty > 1:
        if parallel:
            fo.issueChangeProductionQuantityOrder(idx, 1, qty)
        else:
            fo.issueChangeProductionQuantityOrder(idx, qty, 1)
    if front and len(pq) > 1:
        fo.issueRequeueProductionOrder(idx, 0)
        idx = 0
    refresh_after_order()
    el = m.production_queue()[idx]
    return "OK: queued " + prod_item_text(el)


def resolve_design(tok):
    e = m.me()
    i = as_int(tok)
    ids = list(e.availableShipDesigns)
    all_ids = list(e.allShipDesigns)
    if i is not None:
        if i in ids:
            return i
        if i in all_ids:
            raise CommandError("design %d is known but not buildable yet (missing tech for hull or parts)" % i)
        raise CommandError("no design with id %d (see `fo designs`)" % i)
    low = str(tok).lower()

    def names(d):
        n = fo.getShipDesign(d).name
        return (n.lower(), uname(n).lower())

    exact = [d for d in ids if fo.getShipDesign(d) and low in names(d)]
    part = [d for d in ids if fo.getShipDesign(d) and any(low in x for x in names(d))]
    c = exact or part
    if len(c) == 1:
        return c[0]
    if not c:
        raise CommandError("no buildable design named %r (see `fo designs`)" % tok)
    raise CommandError("design name %r is ambiguous: %s" % (tok, ", ".join("%s [design %d]" % (fo.getShipDesign(d).name, d) for d in c[:10])))


@command("building-type", "building-type <BUILDING> [--raw]", "details of a building type: cost, description, where it can be built", "Production", aliases=("bt",))
def cmd_building_type(ctx, args):
    raw = pop_flag(args, "--raw")
    need(args, 1, "building-type")
    names = [k for k in t.stringtable() if k.startswith("BLD_") and not k.endswith("_DESC")]
    names = [n for n in names if fo.getBuildingType(n)]
    name = resolve_key(args[0], names, "building type")
    bt = fo.getBuildingType(name)
    e = m.me()
    avail = name in list(e.availableBuildingTypes)
    lines = ["Building %s | %s" % (named(name), "available to you" if avail else "NOT yet available (needs a tech)")]
    opts = [b for b in building_options() if b["name"] == name] if avail else []
    if opts:
        o = opts[0]
        lines.append("  cost %s PP, min %d turns" % (fnum(o["cost"]), o["min_turns"]))
        lines.append("  can be enqueued now at: " + ", ".join(m.ref(p) for p in o["locations"]))
    elif avail:
        lines.append("  cannot be enqueued at any of your planets right now (location requirements not met or already built)")
    est_cost = None
    if not opts:
        try:
            cap_ = e.capitalID
            est_cost = (round(bt.productionCost(m.my_id(), cap_), 1), int(bt.productionTime(m.my_id(), cap_)))
            if 0 < est_cost[0] < 100000:
                lines.append("  cost about %s PP, min %d turns (computed for your capital; some prices depend on the planet)" % (fnum(est_cost[0]), est_cost[1]))
            else:
                est_cost = None
        except Exception:
            est_cost = None
    lines.append("  description: " + (t.udesc(bt.description) or t.udesc(name + "_DESC")))
    try:
        dump0 = " ".join(bt.dump(0).split())
        loc_txt = dump0[dump0.find("location ="):dump0.find("effectsgroups") if "effectsgroups" in dump0 else len(dump0)]
        needs_b = sorted(set(x_ for x_ in re.findall(r'(?<!Not )Contains condition = (?:And \[ ?)?Building name = "(\w+)"', loc_txt) if x_ != name))
        plain = []
        if needs_b:
            plain.append("the planet must already have: %s (queue that first; this item gets no PP until it stands)" % ", ".join(named(x_) for x_ in needs_b))
        if re.search(r'Not Contains condition = (?:And \[ ?)?Building name = "%s"' % name, loc_txt):
            plain.append("only one per planet")
        if re.search(r'Number low = 0 high = 0 condition = And \[ ?Building name = "%s"' % name, loc_txt):
            plain.append("only ONE per empire (do not queue a second one elsewhere: it would never be built)")
        if "OwnerHasTech" in loc_txt:
            plain.append("needs tech(s): " + ", ".join(sorted(set(re.findall(r'OwnerHasTech name = "(\w+)"', loc_txt)))))
        if "Species" in loc_txt and "Population" in loc_txt or "Not Population high = 0" in loc_txt:
            plain.append("the planet must be populated")
        if plain:
            lines.append("  requirements in short: " + "; ".join(plain))
    except Exception:
        pass
    try:
        dump = bt.dump(0)
        mm = re.search(r"\n\s*location =\s*\n(.*?)\n\s*enqueue location =\s*\n(.*?)\n\s*(?:effectsgroups|icon|$)", dump, re.S)
        if mm:
            flat = [re.sub(r"\[\s+", "[", re.sub(r"\s+\]", "]", " ".join(x.split()))) for x in mm.groups()]
            lines.append("  where it can be built (game script; Source = your empire's capital, 'jumps' = starlane jumps): " + flat[0][:900])
            if flat[1] and flat[1] != flat[0]:
                lines.append("  extra rule for putting it on the queue: " + flat[1][:600])
    except Exception:
        pass
    if raw:
        lines.append("  raw definition (FOCS):")
        lines.append(bt.dump(2))
    else:
        eff = script_effects(bt, 1400)
        if eff:
            lines.append("  exact effects " + EFFECT_LEGEND + ":")
            lines.append("    " + eff)
        rl = referenced_line(name)
        if rl:
            lines.append(rl)
        lines.append("  (add --raw to see the complete scripted definition)")
    return "\n".join(lines), {"name": name, "available": avail, "cost": opts[0]["cost"] if opts else (est_cost[0] if est_cost else None), "min_turns": opts[0]["min_turns"] if opts else (est_cost[1] if est_cost else None),
                              "locations": list(opts[0]["locations"]) if opts else [], "description": t.udesc(bt.description) or t.udesc(name + "_DESC")}


# ===================================================================== designs
@command("designs", "designs [--all]", "list ship designs you can build (--all: also not yet buildable ones)", "Ships and fleets")
def cmd_designs(ctx, args):
    show_all = pop_flag(args, "--all")
    e = m.me()
    avail = set(e.availableShipDesigns)
    ids = list(e.allShipDesigns) if show_all else list(avail)
    rows = []
    data = []
    cap = e.capitalID
    actuals = part_actuals()
    for did in sorted(ids):
        info = m.design_info(did)
        if not info:
            continue
        cost, turns = m.design_cost_at(did, cap)
        act = design_actual(info, actuals)
        info["damage_per_bout_now"] = act[0] if act else 0
        rows.append(
            [
                "%s [design %d]" % (info["name"], did),
                info["display_name"] if info["display_name"] != info["name"] else "",
                design_purpose(info),
                "yes" if did in avail else "no",
                fnum(cost) if cost is not None else "?",
                turns if turns is not None else "?",
                fnum(info["attack"]),
                ("%s%s" % (fnum(act[0]), "" if act[1] else "+")) if act else "0",
                fnum(info["structure"]),
                fnum(info["shields"]),
                fnum(info["speed"], 0),
                fnum(info["fuel"]),
                fnum(info["detection"]),
                fnum(info["stealth"]),
                info["hull"],
                ",".join(info["parts"]),
            ]
        )
        info["cost"] = cost
        data.append(info)
    out = table(rows, ["design", "shown in events as", "purpose", "buildable", "cost PP", "min turns", "base attack", "dmg/bout now", "HP", "shield", "speed", "fuel", "detect", "stealth", "hull", "parts"])
    if hasattr(fo, "designStats"):
        out += ("\nbase attack = sum of the weapons' base damage; dmg/bout now, HP, shield, speed, fuel, detect, stealth = what a ship built TODAY at your capital"
                "\nreally has (computed by the game engine: researched refinements and the crew species' skills included). Compare with `fo fleets`.")
    else:
        out += ("\nbase attack = sum of the weapons' base damage; dmg/bout now = what a ship built today really fires per bout (weapon upgrades from techs"
                "\nincluded, measured on your existing ships; '+' = a weapon type you have not built yet is counted with its base value). Compare with `fo fleets`.")
    out += ("\nRemove a design of your own: fo design-delete <design id>."
            "\nCreate your own: fo design-create --help. Build: fo build-ship <design id> <planet>")
    return out, data


@command("design", "design <design id|name>", "details of a ship design", "Ships and fleets")
def cmd_design(ctx, args):
    need(args, 1, "design")
    i = as_int(args[0])
    did = i if (i is not None and fo.getShipDesign(i)) else resolve_design(args[0])
    info = m.design_info(did)
    cost, turns = m.design_cost_at(did, m.me().capitalID)
    d = fo.getShipDesign(did)
    lines = [
        "Design %s [design %d] | %s | cost %s PP, min %s turns (at your capital)" % (info["name"], did, design_purpose(info), fnum(cost) if cost is not None else "?", turns),
        "  hull: %s" % named(info["hull"]),
        "  parts: " + (", ".join(named(p) for p in info["parts"]) or "none"),
        "  %s | HP %s | shields %s | speed %s | fuel %s | detection %s | stealth %s | troops %s | colony capacity %s"
        % (attack_text(info, design_actual(info)), fnum(info["structure"]), fnum(info["shields"]), fnum(info["speed"], 0), fnum(info["fuel"]), fnum(info["detection"]), fnum(info["stealth"]), fnum(info["troops"]), fnum(info["colony_capacity"])),
    ]
    if did not in set(m.me().availableShipDesigns):
        lines.append("  can be built at: nowhere - this is NOT one of your designs (a design of another empire, a monster, or one whose hull/parts you have not unlocked). "
                     "To build something like it, unlock its hull and parts and use `fo design-create`.")
        return "\n".join(lines), info
    locs = [p for p in m.my_planet_ids() if d.productionLocationForEmpire(m.my_id(), p)]
    lines.append("  can be built at: " + (", ".join(m.ref(p) for p in locs) or "none of your planets right now"))
    sp_lines = design_species_lines(did, locs)
    if sp_lines:
        lines.append("  The numbers above are for a crew of %s (your capital)." % named(info.get("measured_for_species") or "?"))
        lines += sp_lines
    info["by_location_species"] = dict((sp, m.design_real(did, sp)) for sp in set(m.universe().getPlanet(p_).speciesName for p_ in locs) if sp)
    return "\n".join(lines), info


@command(
    "hulls",
    "hulls",
    "ship hulls available for your own designs (slots, structure, speed, cost)",
    "Ships and fleets",
)
def cmd_hulls(ctx, args):
    e = m.me()
    hdata = []
    rows = []
    cap = e.capitalID
    for name in e.availableShipHulls:
        h = fo.getShipHull(name)
        if not h:
            continue
        slots = [m.enum_name(s) for s in h.slots]
        counts = {}
        for s in slots:
            counts[s] = counts.get(s, 0) + 1
        try:
            cost = h.productionCost(m.my_id(), cap, -1)
            time_ = h.productionTime(m.my_id(), cap, -1)
        except Exception:
            cost, time_ = None, None
        rows.append([named(name), ", ".join("%s x%d" % (k, v) for k, v in counts.items()) or "no slots", fnum(h.structure), fnum(h.speed, 0), fnum(h.fuel), fnum(h.stealth), fnum(cost) if cost is not None else "?", time_, t.udesc(name + "_DESC", 80)])
        hdata.append({"hull": name, "slots": counts, "structure": h.structure, "speed": h.speed, "fuel": h.fuel, "stealth": h.stealth, "cost": round(cost, 2) if cost is not None else None, "min_turns": time_})
    return table(rows, ["hull", "slots", "structure", "speed", "fuel", "stealth", "cost PP", "min turns", "summary"]) + "\n(a design's HP = hull structure + armour parts; techs can add more to built ships)", hdata


@command("parts", "parts", "ship parts available for your own designs (class, capacity, slot types, cost)", "Ships and fleets")
def cmd_parts(ctx, args):
    e = m.me()
    actuals = part_actuals()
    rows = []
    pdata = []
    cap = e.capitalID
    for name in e.availableShipParts:
        p = fo.getShipPart(name)
        if not p:
            continue
        slots = [m.enum_name(s) for s in p.mountableSlotTypes]
        try:
            cost = p.productionCost(m.my_id(), cap, -1)
        except Exception:
            cost = None
        now = actuals.get(name)
        pdata.append({"part": name, "class": m.enum_name(p.partClass), "base_capacity": p.capacity, "capacity_on_your_ships": now[0] if now else None,
                      "secondary_stat": round(p.secondaryStat, 3), "slots": slots, "cost": round(cost, 2) if cost is not None else None})
        rows.append((m.enum_name(p.partClass), [named(name), m.enum_name(p.partClass), fnum(p.capacity, 2), fnum(now[0], 2) if now else "", fnum(p.secondaryStat, 2), "/".join(slots), fnum(cost) if cost is not None else "?", t.udesc(name + "_DESC", 90)]))
    rows.sort(key=lambda r: r[0])
    out = table([r[1] for r in rows], ["part", "class", "base capacity", "on your ships now", "2nd stat", "fits slots", "cost PP", "summary"])
    out += "\n'on your ships now' = the value measured on ships you own (base + refinement techs + species skill); empty = you have no ship with this part, expect about the base value until its own refinement techs are researched."
    out += "\ncapacity meaning by class: shortRange = damage per shot (2nd stat = shots per bout); armour = structure; shields = damage blocked per hit;\ntroops = troop capacity; colony = colonists (0 = outpost pod); fuel/speed/detection/stealth = bonus; fighterHangar = fighters carried (2nd stat = fighter damage); fighterBay = launch rate."
    return out, pdata


@command(
    "design-delete",
    "design-delete <design id|name>",
    "remove a ship design from your list of designs",
    "Ships and fleets",
    mutating=True,
    long="""Removes the design from your empire's design list (`fo designs`, `fo production options`). Ships already built
and items already in the production queue are not affected. To rename or change a design: delete it and create a new one.""",
)
def cmd_design_delete(ctx, args):
    need(args, 1, "design-delete")
    if not hasattr(fo, "issueDeleteShipDesignOrder"):
        raise CommandError("this game runs on an older client without design deletion; `fo-game stop` + `fo-game resume` it once")
    i = as_int(args[0])
    did = i if (i is not None and fo.getShipDesign(i)) else resolve_design(args[0])
    e = m.me()
    mine = set(e.allShipDesigns) if hasattr(e, "allShipDesigns") else set(e.availableShipDesigns)
    d = fo.getShipDesign(did)
    if did not in mine:
        raise CommandError("design %d (%s) is not in your design list (see `fo designs`)" % (did, d.name if d else "?"))
    res = fo.issueDeleteShipDesignOrder(did)
    still = did in (set(m.me().allShipDesigns) if hasattr(e, "allShipDesigns") else set(m.me().availableShipDesigns))
    ok = bool(res) and not still
    ctx.record("delete ship design %s [design %d]" % (d.name, did), ok)
    if not ok:
        raise CommandError("the game refused to delete design %d (%s)" % (did, d.name))
    queued = [el for el in m.production_queue() if el.get("design_id") == did and not el.get("removed")]
    return "OK: design %s [design %d] removed from your design list.%s This cannot be undone with `fo undo`; re-create it with `fo design-create` if needed." % (
        d.name, did, (" %d item(s) of it already in the production queue stay there." % len(queued)) if queued else "")


@command(
    "design-create",
    "design-create <name> <HULL> [PART ...]",
    "create a new ship design from a hull and parts",
    "Ships and fleets",
    mutating=True,
    long="""Parts are assigned to the hull's slots in order: give one part per slot in the order the slots are listed by
`fo hulls` (external slots first as listed there); use the word EMPTY to leave a slot empty.
Example (SH_BASIC_MEDIUM has 2 external + 1 internal slot): fo design-create Lancer SH_BASIC_MEDIUM SR_WEAPON_1_1 AR_STD_PLATE FU_BASIC_TANK
Remove a design again with `fo design-delete <design id>`.
External slots take weapons/armour/detectors..., internal slots take fuel tanks/troop pods/shields..., see `fo parts`.
The new design gets an id and can be built with `fo build-ship` in the same turn.""",
)
def cmd_design_create(ctx, args):
    need(args, 2, "design-create")
    e = m.me()
    name = args[0]
    hull = resolve_key(args[1], list(e.availableShipHulls), "available hull")
    h = fo.getShipHull(hull)
    slots = [m.enum_name(s) for s in h.slots]
    parts = []
    for tok in args[2:]:
        if tok.upper() in ("EMPTY", "-", "NONE"):
            parts.append("")
        else:
            parts.append(resolve_key(tok, list(e.availableShipParts), "available part"))
    if len(parts) > len(slots):
        raise CommandError("hull %s has only %d slots (%s) but %d parts were given" % (hull, len(slots), ", ".join(slots), len(parts)))
    parts += [""] * (len(slots) - len(parts))
    for i, (pn, slot) in enumerate(zip(parts, slots)):
        if pn:
            p = fo.getShipPart(pn)
            ok = any(m.enum_name(s) == slot for s in p.mountableSlotTypes)
            if not ok:
                raise CommandError("part %s cannot be mounted in slot %d (%s). Slots of %s in order: %s. Use EMPTY to skip a slot." % (pn, i + 1, slot, hull, ", ".join(slots)))
    if not fo.validShipDesign(hull, parts):
        raise CommandError("the game considers this design invalid (hull %s, parts %s)" % (hull, parts))
    for did_ in e.allShipDesigns:
        d_ = fo.getShipDesign(did_)
        if d_ and d_.name.lower() == name.lower():
            raise CommandError("you already have a design named %r [design %d]; choose another name, or remove the old one first with `fo design-delete %d`" % (d_.name, did_, did_))
    before = set(e.allShipDesigns)
    res = fo.issueCreateShipDesignOrder(name, "designed by agent", hull, parts, "", "", False)
    ctx.record("create ship design %s: hull %s parts %s" % (name, hull, parts), res)
    if not res:
        raise CommandError("the game rejected the design (duplicate name or invalid?)")
    after = set(m.me().allShipDesigns)
    new = sorted(after - before)
    if new:
        info = m.design_info(new[-1])
        cost, turns = m.design_cost_at(new[-1], e.capitalID)
        act = design_actual(info)
        extra = ""
        if info["troops"]:
            sp_ = info.get("measured_for_species")
            extra += (", troop capacity %s when built by %s crew (your capital's species; this already includes that species' troop skill - "
                      "other species give other numbers, `fo production options <planet>` shows them per planet)" % (fnum(info["troops"]), sp_)
                      if sp_ else ", troop capacity %s (base, before the troop skill of the species that builds it)" % fnum(info["troops"]))
        if info["can_colonize"]:
            extra += ", colony capacity %s" % fnum(info["colony_capacity"]) if info["colony_capacity"] else ", outpost pod"
        txt = "OK: design %s created with id [design %d] (%s): %s, HP %s, speed %s%s, cost %s PP. Build with: fo build-ship %d [<planet>]" % (
            name, new[-1], design_purpose(info), attack_text(info, act), fnum(info["structure"]), fnum(info["speed"], 0), extra, fnum(cost) if cost is not None else "?", new[-1])
        sp_lines = design_species_lines(new[-1])
        if sp_lines:
            txt += "\n  The numbers above are for a crew of %s (your capital).\n" % named(info.get("measured_for_species") or "?") + "\n".join(sp_lines)
        return txt
    return "OK: design %s created (find its id with `fo designs`)." % name


# ==================================================================== policies
@command(
    "policies",
    "policies",
    "adopted policies, free slots and policies available for adoption",
    "Policies",
    long="""Adopting a policy costs influence points (IP) ONCE, taken from your IP stockpile on the turn you adopt it; the
stockpile must cover all policies adopted in the same turn. De-adopting gives nothing back. Each policy occupies a slot of
its category (ECONOMIC_CATEGORY, SOCIAL_CATEGORY, MILITARY_CATEGORY); slots are unlocked by techs and buildings.
Species like or dislike certain policies, which changes stability on their planets. Some policies exclude each other
or need another policy to have been adopted for some turns first (see `fo policy <KEY>`).""",
)
def cmd_policies(ctx, args):
    e = m.me()
    res = m.resources()
    lines = ["Influence: stockpile %s IP, income %+.2f IP/turn; adoption spending already committed this turn: %s IP => %s IP left to spend now" % (fnum(res["ip_stockpile"], 2), res["ip_production"], fnum(res["ip_spending_this_turn"], 2), fnum(res["ip_stockpile"] - res["ip_spending_this_turn"], 2))]
    total = m.map_dict(e.totalPolicySlots)
    empty = m.map_dict(e.emptyPolicySlots)
    lines.append("Slots: " + ", ".join("%s %d free of %d" % (k, empty.get(k, 0), v) for k, v in total.items()))
    adopted = list(e.adoptedPolicies)
    likes = species_policy_opinions()
    rows = []
    pdata = {"ip_stockpile": res["ip_stockpile"], "ip_income": res["ip_production"], "ip_committed_this_turn": res["ip_spending_this_turn"],
             "slots_total": total, "slots_free": empty, "adopted": [], "available": []}
    for name in adopted:
        p = fo.getPolicy(name)
        rows.append([named(name), p.category, "since turn %s" % e.turnPolicyAdopted(name), likes.get(name, ""), t.udesc(p.shortDescription, 90)])
        pdata["adopted"].append({"policy": name, "category": p.category, "adopted_turn": e.turnPolicyAdopted(name), "species_opinion": likes.get(name, "")})
    lines.append("Adopted:")
    lines.append(table(rows, ["policy", "category", "", "your species", "summary"], indent="  ") if rows else "  none")
    rows = []
    for name in e.availablePolicies:
        if name in adopted:
            continue
        p = fo.getPolicy(name)
        if not p:
            continue
        can = e.policyPrereqsAndExclusionsOK(name) if hasattr(e, "policyPrereqsAndExclusionsOK") else True
        note = "" if can else "blocked: " + ("; ".join(policy_block_reasons(name)) or "prerequisite policy missing or excluded by an adopted policy")
        if can and empty.get(p.category, 0) <= 0:
            note = "no free %s slot" % p.category.replace("_CATEGORY", "").lower()
        elif can and p.adoptionCost() > res["ip_stockpile"] - res["ip_spending_this_turn"]:
            note = "too expensive now"
        rows.append((p.category, p.adoptionCost(), [named(name), p.category, fnum(p.adoptionCost(), 2), note or "can adopt now", likes.get(name, ""), t.udesc(p.shortDescription, 90)]))
        pdata["available"].append({"policy": name, "category": p.category, "cost": round(p.adoptionCost(), 2), "can_adopt_now": not note, "blocked": note, "species_opinion": likes.get(name, "")})
    rows.sort(key=lambda r: (r[0], r[1]))
    lines.append("Available to adopt:")
    lines.append(table([r[2] for r in rows], ["policy", "category", "cost IP (one-time)", "status", "your species", "summary"], indent="  ") if rows else "  none")
    lines.append("Adopt: fo adopt <POLICY> | drop: fo de-adopt <POLICY> | details: fo policy <POLICY>")
    return "\n".join(lines), pdata


def policy_relations(name):
    """(prerequisites, exclusions) of a policy; exclusions work both ways."""
    if not hasattr(fo, "policyExclusions"):
        return [], []
    excl = set(fo.policyExclusions(name))
    for other in fo.policies():
        if other != name and name in set(fo.policyExclusions(other)):
            excl.add(other)
    return list(fo.policyPrerequisites(name)), sorted(excl)


def policy_block_reasons(name):
    """Why the prerequisites / exclusions check of the game fails for a policy (empty list = nothing blocks it)."""
    e = m.me()
    pre, excl = policy_relations(name)
    out = []
    turn = fo.currentTurn()
    for a_ in e.adoptedPolicies:
        if a_ in excl:
            out.append("excluded by your adopted policy %s (`fo de-adopt %s` first)" % (a_, a_))
    for pr in pre:
        if not e.policyAdopted(pr):
            out.append("needs policy %s adopted first (on an earlier turn)" % pr)
        elif e.turnPolicyAdopted(pr) >= turn:
            out.append("its prerequisite %s was adopted only this turn; it counts from next turn" % pr)
    return out


def species_policy_opinions():
    """policy name -> text like 'liked by HUMAN' for species in my empire."""
    out = {}
    for sp_name in my_species():
        sp = fo.getSpecies(sp_name)
        if not sp:
            continue
        for x in sp.likes:
            out.setdefault(x, []).append("LIKED by %s" % sp_name.replace("SP_", ""))
        for x in sp.dislikes:
            out.setdefault(x, []).append("DISLIKED by %s" % sp_name.replace("SP_", ""))
    return {k: ", ".join(v) for k, v in out.items()}


@command("policy", "policy <POLICY>", "details of a policy", "Policies")
def cmd_policy(ctx, args):
    raw = pop_flag(args, "--raw")
    need(args, 1, "policy")
    name = resolve_key(args[0], fo.policies(), "policy")
    p = fo.getPolicy(name)
    e = m.me()
    lines = [
        "Policy %s | category %s | adoption cost %s IP (one-time) | %s" % (named(name), p.category, fnum(p.adoptionCost(), 2), "ADOPTED (since turn %s)" % e.turnPolicyAdopted(name) if e.policyAdopted(name) else ("unlocked" if e.policyAvailable(name) else "not yet unlocked - " + unlock_hint(name))),
        "  summary: " + t.udesc(p.shortDescription),
        "  description: " + t.udesc(p.description),
    ]
    pre, excl = policy_relations(name)
    lines.append("  requires: " + (", ".join(named(x) + (" (adopted)" if e.policyAdopted(x) else " (NOT adopted)") for x in pre) or "no other policy"))
    lines.append("  cannot be combined with: " + (", ".join(named(x) + (" (ADOPTED NOW)" if e.policyAdopted(x) else "") for x in excl) or "-"))
    if not e.policyAdopted(name) and e.policyAvailable(name):
        why = policy_block_reasons(name)
        free = m.map_dict(e.emptyPolicySlots).get(p.category, 0)
        if free <= 0:
            why.append("no free %s slot" % p.category.replace("_CATEGORY", "").lower())
        res_ = m.resources()
        if p.adoptionCost() > res_["ip_stockpile"] - res_["ip_spending_this_turn"] + 0.001:
            why.append("costs %s IP, you have %s IP uncommitted" % (fnum(p.adoptionCost(), 2), fnum(res_["ip_stockpile"] - res_["ip_spending_this_turn"], 2)))
        lines.append("  can you adopt it now: " + ("NO - " + "; ".join(why) if why else "yes (`fo adopt %s`)" % name))
    op = species_policy_opinions().get(name)
    if op:
        lines.append("  your species: " + op)
    eff = script_effects(p, None if raw else 1400)
    if eff:
        lines.append("  exact effects " + EFFECT_LEGEND + ":")
        lines.append("    " + eff)
    return "\n".join(lines), {"name": name, "effects_script": eff, "category": str(p.category), "cost": round(p.adoptionCost(), 2), "adopted": bool(e.policyAdopted(name)), "available": bool(e.policyAvailable(name)),
                              "requires": list(pre), "excludes": list(excl), "blocked_by": policy_block_reasons(name) if not e.policyAdopted(name) else [], "species_opinion": op or ""}


@command("adopt", "adopt <POLICY>", "adopt a policy (one-time IP cost from the stockpile)", "Policies", mutating=True)
def cmd_adopt(ctx, args):
    need(args, 1, "adopt")
    e = m.me()
    name = resolve_key(args[0], list(e.availablePolicies), "available policy")
    p = fo.getPolicy(name)
    if e.policyAdopted(name):
        raise CommandError("%s is already adopted" % named(name))
    cat = p.category
    empty = m.map_dict(e.emptyPolicySlots).get(cat, 0)
    if empty <= 0:
        other = [r_ for r_ in policy_block_reasons(name) if "slot" not in r_]
        raise CommandError("no free %s slot. De-adopt another %s policy first (`fo policies`).%s" % (cat, cat, (" Also: " + "; ".join(other) + ".") if other else ""))
    res_now = m.resources()
    before = set(e.adoptedPolicies)
    dropped_now = any(tg.get("key") == ("policy", name) for tg in order_tags(ctx.bridge).values())
    # refuse BEFORE ordering: an order the server would reject must not sit in the order list
    block = policy_block_reasons(name) if hasattr(e, "policyPrereqsAndExclusionsOK") and not e.policyPrereqsAndExclusionsOK(name) else []
    if block:
        raise CommandError("cannot adopt %s: %s. See `fo policy %s`." % (named(name), "; ".join(block), name))
    left_ = res_now["ip_stockpile"] - res_now["ip_spending_this_turn"]
    if not dropped_now and p.adoptionCost() > left_ + 0.001:
        raise CommandError("cannot adopt %s: not enough influence - it costs %s IP but only %s IP of your stockpile are uncommitted this turn (income %+.2f IP/turn)."
                           % (named(name), fnum(p.adoptionCost(), 2), fnum(left_, 2), res_now["ip_production"]))
    res = fo.issueAdoptPolicyOrder(name, cat, -1)
    refresh_after_order()
    ok = name in set(m.me().adoptedPolicies)
    ctx.record("adopt policy %s" % name, ok, key=("policy", name))
    ctx.counter = ["de-adopt", name]
    if not ok:
        ctx.counter = None
        left = res_now["ip_stockpile"] - res_now["ip_spending_this_turn"]
        if p.adoptionCost() > left + 0.001:
            why = "not enough influence: it costs %s IP but only %s IP of your stockpile are uncommitted this turn (income %+.2f IP/turn)" % (fnum(p.adoptionCost(), 2), fnum(left, 2), res_now["ip_production"])
        elif hasattr(e, "policyPrereqsAndExclusionsOK") and not e.policyPrereqsAndExclusionsOK(name):
            why = "; ".join(policy_block_reasons(name)) or "a prerequisite policy is missing (it must have been adopted on an earlier turn) or an adopted policy excludes it"
        else:
            why = "unknown reason (prerequisites, exclusions or slot)"
        raise CommandError("the game refused to adopt %s: %s. See `fo policy %s`." % (named(name), why, name))
    res2 = m.resources()
    if m.me().turnPolicyAdopted(name) < fo.currentTurn():
        return "OK: %s stays adopted (it was already adopted before this turn, so re-adopting it costs nothing). Influence stockpile %s IP, expected next turn: %s IP (income %+.2f/turn)." % (
            named(name), fnum(res2["ip_stockpile"], 2), fnum(res2["ip_next_stockpile"], 2), res2["ip_production"])
    txt = "OK: %s will be adopted for a one-time cost of %s IP. Influence stockpile %s IP, expected next turn: %s IP (income %+.2f/turn)." % (named(name), fnum(p.adoptionCost(), 2), fnum(res2["ip_stockpile"], 2), fnum(res2["ip_next_stockpile"], 2), res2["ip_production"])
    if res2["ip_next_stockpile"] < 0:
        txt += ("\nWARNING: the stockpile goes NEGATIVE next turn. A negative influence stockpile lowers stability on all your planets. "
                "Take the order back with `fo de-adopt %s` or raise income first (`fo focus <planet>`)." % name)
    return txt


@command("de-adopt", "de-adopt <POLICY>", "stop a policy", "Policies", mutating=True, aliases=("deadopt", "unadopt"))
def cmd_deadopt(ctx, args):
    need(args, 1, "de-adopt")
    e = m.me()
    name = resolve_key(args[0], list(e.adoptedPolicies), "adopted policy")
    res = fo.issueDeadoptPolicyOrder(name)
    ctx.record("de-adopt policy %s" % name, res, key=("policy", name))
    ctx.counter = ["adopt", name]
    if not res:
        raise CommandError("the game refused to de-adopt %s" % name)
    return "OK: %s will be de-adopted." % named(name)


@command(
    "focus",
    "focus <planet> [<FOCUS>]",
    "set what a planet concentrates on (industry, research, influence, ...)",
    "Planets",
    mutating=True,
    long="""Typical foci: FOCUS_INDUSTRY (PP), FOCUS_RESEARCH (RP), FOCUS_INFLUENCE (IP), FOCUS_PROTECTION (defence/troops x2).
Without <FOCUS> it prints a what-if table: the targets the planet (and the empire) would get under each available
focus, without changing anything. Output meters then grow ~1 per turn toward the new target, while the old focus'
output is lost quickly, so a change costs output for some turns. Changing again soon after gives a stability penalty.""",
)
def cmd_focus(ctx, args):
    need(args, 1, "focus")
    pid = resolve(args[0], "planet")[1]
    p = m.universe().getPlanet(pid)
    if not p.ownedBy(m.my_id()):
        raise CommandError("planet %s is not yours" % m.ref(pid))
    foci = list(p.availableFoci)
    if not foci:
        raise CommandError("planet %s has no focus options (outposts have none)" % m.ref(pid))
    if len(args) == 1:
        return focus_preview(pid, foci)
    tok = args[1].upper()
    if not tok.startswith("FOCUS_"):
        tok = "FOCUS_" + tok
    if tok not in foci:
        raise CommandError("focus %s is not available on %s. Available: %s" % (tok, m.ref(pid), ", ".join(foci)))
    old = p.focus
    if old == tok:
        raise CommandError("planet %s already has focus %s" % (m.ref(pid), tok))
    res = fo.issueChangeFocusOrder(pid, tok)
    ctx.record("set focus of planet %s to %s (was %s)" % (m.ref(pid), tok, old), res, key=("focus", pid))
    if old:
        ctx.counter = ["focus", pid, old]
    if not res:
        raise CommandError("focus order rejected")
    refresh_after_order()
    pi = m.planet_info(pid)
    r = m.resources()
    return ("OK: focus of %s changed %s -> %s. Planet targets now: industry %s, research %s, influence %+.2f.\n"
            "  Empire this turn: %s PP, %s RP, influence income %+.2f/turn.\n"
            "  How it plays out: the output of the OLD focus drops right away / within a few turns, the new one climbs about +1 per turn toward its target\n"
            "  (influence +1 per turn too), so total output dips for some turns. Changing again within a few turns adds a stability penalty. Take back this turn: `fo undo` (see `fo orders`)."
            % (m.ref(pid), old, tok, fnum(pi["target_industry"], 2), fnum(pi["target_research"], 2), pi["target_influence"], fnum(r["pp"], 2), fnum(r["rp"], 2), r["ip_production"]))


def focus_preview(pid, foci):
    """Table of what each available focus would give (no order is issued)."""
    p = m.universe().getPlanet(pid)
    if not hasattr(fo, "focusPreview"):
        return "Available foci of %s: %s (current: %s). This game was started with an older client without focus preview; set one with `fo focus %d <FOCUS>` and look at `fo planet %d`, then `fo undo`." % (m.ref(pid), ", ".join(foci), p.focus, pid, pid)
    cur_focus = p.focus
    base = dict(fo.focusPreview(pid, cur_focus)) if cur_focus else {}
    rows = []
    data = {}
    bureaucracy = m.me().policyAdopted("PLC_BUREAUCRACY")
    for fc in foci:
        d = dict(fo.focusPreview(pid, fc)) if fc != cur_focus else base
        if not d:
            continue
        data[fc] = {k: round(v, 2) for k, v in d.items()}

        def delta(key):
            return "%+.2f" % (d[key] - base[key]) if base and key in base and key in d else ""

        # what the planet yields on the turn the order is given: the engine's estimate with the new focus already
        # contains the one-off focus change penalties (species rule; Bureaucracy: -3 influence)
        first = None
        if "industry" in d:
            first = {"industry": round(d["industry"], 2), "research": round(d["research"], 2), "influence": round(d["influence"], 2)}
            data[fc]["this_turn"] = first
            if base and "empire_industry" in d and "empire_industry" in base:
                data[fc]["empire_this_turn_change"] = {"pp": round(d["empire_industry"] - base["empire_industry"], 2), "rp": round(d["empire_research"] - base["empire_research"], 2),
                                                       "ip": round(d["empire_influence"] - base["empire_influence"], 2)}
        rows.append([
            fc + (" (current)" if fc == cur_focus else ""),
            fnum(d.get("target_industry", 0), 2), fnum(d.get("target_research", 0), 2), "%+.2f" % d.get("target_influence", 0),
            fnum(d.get("target_happiness", 0), 1), fnum(d.get("max_troops", 0), 1), "%s/%s" % (fnum(d.get("max_defense", 0)), fnum(d.get("max_shield", 0))), fnum(d.get("max_supply", 0)),
            "" if fc == cur_focus else "PP %s, RP %s, IP %s" % (delta("empire_target_industry"), delta("empire_target_research"), delta("empire_target_influence")),
            ("ind %s, res %s, inf %+.2f" % (fnum(first["industry"], 2), fnum(first["research"], 2), first["influence"])) if first else "?",
        ])
    refresh_after_order()
    out = "What each focus would give on %s (targets the meters grow toward, about +1 per turn; nothing is changed by this command):\n" % m.ref(pid)
    out += table(rows, ["focus", "target industry", "target research", "target influence", "target stability", "max troops", "max def/shield", "supply range", "change of EMPIRE targets vs now", "this planet's output THIS turn if set now"], indent="  ")
    out += ("\nSet it with: fo focus %d <FOCUS>. Switching has a transition cost, shown in the last column (computed by the game engine): output the new focus does not"
            " favour drops at once and then about 1 per turn down to its new target, while the favoured output only climbs about 1 per turn%s."
            " The targets are reached after roughly |target - current| turns; changing focus again within a few turns adds a stability penalty."
            % (pid, "; with Bureaucracy adopted every focus change also costs this planet 3 influence once (it regrows 1 per turn)" if bureaucracy else ""))
    return out, data


# =================================================================== diplomacy
DIPLO_ACTIONS = {
    "peace": "peaceProposal",
    "propose-peace": "peaceProposal",
    "accept-peace": "acceptPeaceProposal",
    "allies": "alliesProposal",
    "propose-alliance": "alliesProposal",
    "accept-alliance": "acceptAlliesProposal",
    "end-alliance": "endAllies",
    "war": "warDeclaration",
    "declare-war": "warDeclaration",
    "cancel": "cancelProposal",
    "reject": "rejectProposal",
}


@command(
    "diplomacy",
    "diplomacy [<action> <empire id>]",
    "show relations and messages, or send a diplomatic message",
    "Diplomacy",
    long="""Actions: propose-peace (short: peace), accept-peace, propose-alliance (short: allies), accept-alliance, end-alliance,
declare-war (short: war), cancel (withdraw your proposal), reject (refuse theirs).
All empires start at war with each other. A proposal stays open only for the current turn. Most empires answer at once
or not at all: run `fo diplomacy` right after proposing - if the status did not change, the proposal was not accepted
(their refusal usually also arrives as a chat line). Some empires answer only while they play their turn, so look
again later in the turn and next turn. Empires usually refuse peace early on. War can be declared any time and applies at once.""",
)
def cmd_diplomacy(ctx, args):
    if args:
        need(args, 2, "diplomacy")
        action = args[0].lower()
        if action not in DIPLO_ACTIONS:
            raise UsageError("unknown action %r. Actions: propose-peace, accept-peace, propose-alliance, accept-alliance, end-alliance, declare-war, cancel, reject "
                             "(short forms: peace, allies, war)" % action)
        eid = as_int(args[1])
        ids = [d["id"] for d in m.empires() if not d["is_me"]]
        if eid not in ids:
            raise CommandError("empire id must be one of %s (see `fo empires`)" % ids)
        mtype = getattr(fo.diplomaticMessageType, DIPLO_ACTIONS[action])
        st = m.diplo_status(eid)
        kind = DIPLO_ACTIONS[action]
        if kind == "warDeclaration" and st == "war":
            raise CommandError("you are already at war with %s" % m.owner_label(eid))
        if kind == "peaceProposal" and st in ("peace", "allied"):
            raise CommandError("you are already at %s with %s" % (st, m.owner_label(eid)))
        if kind == "alliesProposal" and st == "allied":
            raise CommandError("you are already allied with %s" % m.owner_label(eid))
        if kind == "alliesProposal" and st == "war":
            raise CommandError("you are at war with %s: make peace first (`fo diplomacy propose-peace %d`), an alliance can only be proposed at peace" % (m.owner_label(eid), eid))
        if kind == "endAllies" and st != "allied":
            raise CommandError("you are not allied with %s (status: %s)" % (m.owner_label(eid), st))
        if kind == "cancelProposal":
            mine_open = [r for r in ctx.bridge.persist.get("proposals") or [] if r["turn"] == fo.currentTurn() and r["empire"] == eid and not r.get("cancelled")]
            if not mine_open:
                raise CommandError("you have no open proposal to %s this turn (proposals expire at the end of the turn they were sent in)" % m.owner_label(eid))
            for r in mine_open:
                r["cancelled"] = True
        if kind in ("acceptPeaceProposal", "acceptAlliesProposal", "rejectProposal"):
            want = "peaceProposal" if kind == "acceptPeaceProposal" else ("alliesProposal" if kind == "acceptAlliesProposal" else "Proposal")
            got = [r for r in ctx.bridge.inbox if r["kind"] == "diplomatic_message" and r["turn"] >= fo.currentTurn() - 1 and r.get("from_empire") == eid and r.get("to_empire") == m.my_id() and want.lower() in r["type"].lower()]
            if not got:
                raise CommandError("%s has not sent you such a proposal this turn (see `fo diplomacy`)" % m.owner_label(eid))
        if kind in ("peaceProposal", "alliesProposal"):
            props = ctx.bridge.persist.setdefault("proposals", [])
            props[:] = [r for r in props if r["turn"] >= fo.currentTurn() - 2]
            props.append({"turn": fo.currentTurn(), "empire": eid, "type": kind})
        fo.sendDiplomaticMessage(fo.diplomaticMessage(m.my_id(), eid, mtype))
        ctx.record("diplomatic message %s to empire %d" % (DIPLO_ACTIONS[action], eid), True)
        ctx.bridge.jsonl("messages.jsonl", {"kind": "diplomatic_message_sent", "turn": fo.currentTurn(), "to_empire": eid, "type": DIPLO_ACTIONS[action]})
        ctx.bridge.inbox.append({"kind": "diplomatic_sent", "turn": fo.currentTurn(), "from_empire": m.my_id(), "to_empire": eid, "type": DIPLO_ACTIONS[action]})
        tail = ""
        if kind in ("peaceProposal", "alliesProposal"):
            tail = (" AI empires answer at once or not at all: run `fo diplomacy` now - if the status did not change, it was not accepted"
                    " (the proposal lapses at the end of this turn; the other empire may still accept later in this turn).")
        elif kind in ("warDeclaration", "endAllies", "acceptPeaceProposal", "acceptAlliesProposal"):
            tail = " The new status applies at once (see `fo diplomacy`)."
        return ("OK: sent %s to %s. Diplomatic messages are sent immediately (they are not orders: no undo, not listed in `fo orders`).%s"
                % (DIPLO_ACTIONS[action], m.owner_label(eid), tail),
                {"sent": DIPLO_ACTIONS[action], "to_empire": eid, "status": m.diplo_status(eid)})
    lines = ["Relations:"]
    for d in m.empires():
        if d["is_me"]:
            continue
        lines.append("  %s [empire %d] (player %s): %s%s" % (d["name"], d["id"], d["player"], d["status"], " - eliminated" if d["eliminated"] else ""))
    recent = [r for r in ctx.bridge.inbox if r["turn"] >= fo.currentTurn() - 3]
    lines.append("Messages received in the last 3 turns:" + ("" if recent else " none"))
    for r in recent:
        if r["kind"] == "chat" and (r.get("own") or r.get("from_empire") == m.my_id()):
            continue  # the server's echo of your own chat line (listed as "you wrote")
        if r["kind"] == "chat":
            lines.append("  turn %d chat from %s: %s" % (r["turn"], r.get("from_name", r["from_player"]), chat_text(r["text"])))
        elif r["kind"] == "diplomatic_message":
            if "noMessage" in r["type"] or r.get("from_empire") == m.my_id():
                continue  # the engine's echo of a cancelled / lapsed proposal, or of our own message (listed as "you sent")
            lines.append("  turn %d: %s -> %s: %s" % (r["turn"], m.owner_label(r["from_empire"]), m.owner_label(r["to_empire"]), r["type"]))
        elif r["kind"] == "diplomatic_sent":
            lines.append("  turn %d: you sent %s to %s" % (r["turn"], r["type"], m.owner_label(r["to_empire"])))
        elif r["kind"] == "chat_sent":
            lines.append("  turn %d: you wrote to %s: %s" % (r["turn"], r.get("to", "?"), r.get("text", "")))
        elif r["kind"] == "diplomatic_status":
            lines.append("  turn %d: status between %s and %s is now %s" % (r["turn"], m.owner_label(r["empire1"]), m.owner_label(r["empire2"]), str(r["status"]).split(".")[-1]))
    lines.append("Send: fo diplomacy <propose-peace|propose-alliance|accept-peace|accept-alliance|end-alliance|declare-war|cancel|reject> <empire id> | fo chat <empire id|all> <text>")
    data = {
        "relations": [{"empire": d["id"], "name": d["name"], "status": d["status"], "eliminated": d["eliminated"]} for d in m.empires() if not d["is_me"]],
        "messages": [dict(r) for r in recent if not (r["kind"] == "diplomatic_message" and "noMessage" in r["type"])],
    }
    return "\n".join(lines), data


@command("chat", "chat <empire id|all> <text>", "send a chat message to another player or to everyone", "Diplomacy")
def cmd_chat(ctx, args):
    need(args, 2, "chat")
    text = " ".join(args[1:])
    if args[0].lower() == "all":
        fo.sendChatMessage(-1, text)
        to = "everyone"
    else:
        eid = as_int(args[0])
        pid = fo.empirePlayerID(eid) if eid is not None else -1
        if pid is None or pid < 0:
            raise CommandError("unknown empire id %r" % args[0])
        fo.sendChatMessage(pid, text)
        to = m.owner_label(eid)
    ctx.bridge.jsonl("messages.jsonl", {"kind": "chat_sent", "turn": fo.currentTurn(), "to": to, "text": text})
    ctx.bridge.inbox.append({"kind": "chat_sent", "turn": fo.currentTurn(), "to": to, "text": text})
    ctx.bridge.orders_this_turn.append({"argv": list(ctx.argv), "desc": "chat to %s" % to, "ok": True})
    return "OK: chat sent to %s." % to


# =================================================================== reference
@command("species", "species [SPECIES]", "list species you know, or show traits, likes and environments of one", "Reference")
def cmd_species(ctx, args):
    u = m.universe()
    if not args:
        seen = {}
        for pid in u.planetIDs:
            p = u.getPlanet(pid)
            if p and p.speciesName:
                d = seen.setdefault(p.speciesName, {"mine": 0, "other": 0, "native": 0})
                if p.ownedBy(m.my_id()):
                    d["mine"] += 1
                elif p.unowned:
                    d["native"] += 1
                else:
                    d["other"] += 1
        rows = []
        for name, d in sorted(seen.items()):
            sp = fo.getSpecies(name)
            rows.append([named(name), d["mine"], d["other"], d["native"], "yes" if sp and sp.canColonize else "no", "yes" if sp and sp.canProduceShips else "no", ", ".join(skill_tags(sp)) if sp else ""])
        sdata = [{"species": name, "your_planets": d["mine"], "other_empire_planets": d["other"], "native_planets": d["native"],
                  "traits": skill_tags(fo.getSpecies(name)) if fo.getSpecies(name) else []} for name, d in sorted(seen.items())]
        return table(rows, ["species", "your planets", "other empires", "native planets", "can colonize", "can build ships", "traits"]) + "\nDetails: fo species <KEY>", sdata
    names = [k for k in t.stringtable() if k.startswith("SP_") and fo.getSpecies(k)]
    name = resolve_key(args[0], names, "species")
    sp = fo.getSpecies(name)
    lines = ["Species %s | can colonize: %s | can build ships: %s" % (named(name), "yes" if sp.canColonize else "no", "yes" if sp.canProduceShips else "no")]
    wf = rule_value("RULE_SHIP_WEAPON_DAMAGE_FACTOR", 6.0)
    wf = wf if isinstance(wf, float) else 6.0
    st_ = t.stringtable()
    tags_ = traits.gameplay_tags(sp)
    trait_rows = []
    lines.append("  traits (everything not listed is average):" if tags_ else "  traits: average in everything")
    for tag in tags_:
        eff = traits.effect_text(tag, wf)
        pd = ""
        for k_ in traits.desc_keys(tag):
            if k_ in st_ and st_[k_]:
                pd = k_
                break
        trait_rows.append({"trait": tag, "effect": eff, "pedia": pd or None})
        lines.append("    %s: %s%s" % (tag, eff or "(no direct numbers known)", " [fo pedia %s]" % pd if pd else ""))
    envs = {}
    for pt in ("swamp", "toxic", "inferno", "radiated", "barren", "tundra", "desert", "terran", "ocean", "asteroids", "gasGiant"):
        env = m.enum_name(sp.getPlanetEnvironment(getattr(fo.planetType, pt)))
        envs.setdefault(env, []).append(pt)
    for env in ("good", "adequate", "poor", "hostile", "uninhabitable"):
        if env in envs:
            lines.append("  %s environment: %s" % (env, ", ".join(envs[env])))
    lines.append("  foci: " + ", ".join(sp.foci))
    lines.append("  likes: " + (", ".join(named(x) for x in sp.likes) or "-"))
    lines.append("  dislikes: " + (", ".join(named(x) for x in sp.dislikes) or "-"))
    try:
        op = fo.speciesOpinionOfEmpire(name, m.my_id())
        lines.append("  opinion of your empire: %s. %s" % (fnum(op[0], 2), OPINION_HELP))
    except Exception:
        pass
    lines.append("  description: " + t.udesc(sp.description, 4000))
    try:
        if name + "_GAMEPLAY_DESC" in st_:
            lines.append("  gameplay notes: " + t.udesc(name + "_GAMEPLAY_DESC", 4000))
    except Exception:
        pass
    sdata = {"species": name, "can_colonize": bool(sp.canColonize), "can_produce_ships": bool(sp.canProduceShips), "traits": skill_tags(sp),
             "environments": envs, "foci": list(sp.foci), "likes": list(sp.likes), "dislikes": list(sp.dislikes),
             "trait_effects": trait_rows, "description": t.udesc(sp.description, 100000)}
    return "\n".join(lines), sdata


def skill_tags(sp):
    return [x for x in traits.gameplay_tags(sp) if not x.startswith("AVERAGE_")]


def _old_skill_tags(sp):
    out = []
    for tag in sp.tags:
        for q in ("GREAT_", "GOOD_", "BAD_", "VERY_BAD_", "ULTIMATE_", "NO_", "AVERAGE_"):
            if tag.startswith(q) and not tag.startswith("AVERAGE_"):
                out.append(tag)
                break
        else:
            if tag in ("TELEPATHIC", "PHOTOTROPHIC", "LITHIC", "ORGANIC", "ROBOTIC", "SELF_SUSTAINING", "GASEOUS", "CAN_NOT_COLONIZE"):
                out.append(tag)
    return out


@command(
    "pedia",
    "pedia <KEY or text>",
    "look up the in-game encyclopedia / description of any content key or search by text",
    "Reference",
    long="""Examples: fo pedia SUPPLY ; fo pedia stability ; fo pedia BLD_MILITARY_COMMAND ; fo pedia SH_ROBOTIC.
With a KEY it prints that entry's description. Otherwise it searches names of entries and lists matches.""",
)
def cmd_pedia(ctx, args):
    need(args, 1, "pedia")
    st = t.stringtable()
    q = " ".join(args)
    key = q.upper().replace(" ", "_")
    out = []
    seen_text = set()
    for cand in (key, key + "_DESC", key + "_DESCRIPTION", key + "_TEXT", key + "_VALUE_DESC", key + "_ARTICLE_TEXT", key + "_TITLE", key + "_TITLE_TEXT", "METER_" + key + "_VALUE_DESC"):
        if cand in st and len(st[cand]) > 0:
            body = _pedia_text(st, st[cand])
            if body in seen_text:
                continue
            seen_text.add(body)
            out.append("%s:\n%s" % (cand, body))
    if out and any(len(o) > 120 for o in out):
        return "\n\n".join(out[:4])
    # full-text search over every article-like entry; title matches rank first
    words = [w for w in re.split(r"\s+", q.lower()) if w]
    hits = []
    for k, v in st.items():
        if k.startswith(("OPTIONS_DB_", "RULE_", "COMMAND_LINE_", "HOTKEY_", "GSETUP_", "OPTIONS_")) and not q.lower().startswith(("rule", "option")):
            continue
        if len(v) < 60 and not k.endswith(_PEDIA_SUFFIXES):
            continue
        base = _PEDIA_SUFFIX_RE.sub("", k)
        title = st.get(base + "_TITLE") or st.get(base) or ""
        if len(title) > 80:
            title = ""
        hay_title = (base.replace("_", " ") + " " + title).lower()
        hay_body = v.lower()
        if all(w in hay_title for w in words):
            score = 3
        elif all(w in hay_body for w in words):
            score = 1 + min(1.0, sum(hay_body.count(w) for w in words) / 10.0)
        else:
            continue
        hits.append((-score, k, base, title))
    if not hits:
        if out:
            return "\n\n".join(out[:4])
        raise CommandError("nothing found for %r. Try a single keyword (e.g. `fo pedia supply`), a content KEY, or `fo guide`." % q)
    hits.sort()
    title_hits = [h for h in hits if h[0] <= -3]
    if len(title_hits) == 1 and not out:
        h = title_hits[0]
        return "%s%s:\n%s" % (h[1], " (%s)" % clean(h[3]) if h[3] else "", _pedia_text(st, st[h[1]]))
    lines = list(out[:2])
    lines.append("%d encyclopedia entries match %r (title matches first). Show one with: fo pedia <KEY>" % (len(hits), q))
    rows = []
    for _score, k, base, title in hits[:40]:
        snippet = " ".join(_pedia_text(st, st[k]).split())
        rows.append([k, clean(title), snippet[:110] + ("..." if len(snippet) > 110 else "")])
    lines.append(table(rows, ["KEY", "title", "text"]))
    if len(hits) > 40:
        lines.append("... %d more; refine the search" % (len(hits) - 40))
    return "\n".join(lines)


def chat_text(text):
    """Chat lines from stock AIs contain stringtable references like [[AI_FIRST_TURN_GREETING_MSG3]]."""
    try:
        def _with_arg(mo):
            # server notices such as [[PLAYER_LEFT_GAME,AI_4]]: stringtable key plus one argument
            tmpl = fo.userString(mo.group(1))
            return tmpl.replace("%1%", mo.group(2).strip()) if tmpl and tmpl != mo.group(1) else mo.group(0)
        text = re.sub(r"\[\[([A-Z0-9_]+),([^\]]*)\]\]", _with_arg, str(text))
        return " ".join(_pedia_text(t.stringtable(), text).split())
    except Exception:
        return text


_PEDIA_SUFFIXES = ("_DESC", "_DESCRIPTION", "_TEXT", "_VALUE_DESC")
_PEDIA_SUFFIX_RE = re.compile(r"_(VALUE_DESC|SHORT_DESC|DESC|DESCRIPTION|ARTICLE_TEXT|TEXT)$")
_ST_REF = re.compile(r"\[\[(\w+)\]\]")
_ST_LINK = re.compile(r"\[\[(\w+) (\w+)\]\]")


def _pedia_text(st, text, depth=0):
    """Expands stringtable references ([[KEY]] and [[type KEY]]) and strips markup."""

    def ref(mo):
        k = mo.group(1)
        if k in st and depth < 3:
            return _pedia_text(st, st[k], depth + 1)
        return k

    def link(mo):
        kind, k = mo.group(1), mo.group(2)
        if kind == "value":
            return t.named_value(k) or k
        name = st.get(k, st.get(k + "_TITLE", ""))
        if name and len(name) < 80 and name != k:
            return "%s [%s]" % (name, k)
        return k

    text = _ST_LINK.sub(link, text)
    text = _ST_REF.sub(ref, text)
    text = re.sub(r"<img [^>]*>(</img>)?", "", text)
    return clean(text)


@command("guide", "guide [topic]", "how to play: game concepts and how to use this interface", "Reference")
def cmd_guide(ctx, args):
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "GUIDE.md")
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except Exception:
        raise CommandError("guide file not found: %s" % path)
    if not args:
        return text
    topic = " ".join(args).lower()
    sections = re.split(r"(?m)^(?=## )", text)
    titles = [s.split("\n", 1)[0].lstrip("# ").strip() for s in sections if s.startswith("## ")]
    hits = [s for s in sections if s.startswith("## ") and topic in s.split("\n", 1)[0].lower()]
    note = ""
    if not hits:
        body = sorted([s for s in sections if s.startswith("## ") and topic in s.lower()], key=lambda s: -s.lower().count(topic))
        if body:
            hits = body[:2]
            note = ("(no section title contains %r; showing the %d section(s) that mention it most%s. All sections: %s)\n\n"
                    % (topic, len(hits), "; it is also mentioned in: " + "; ".join(b.split("\n", 1)[0].lstrip("# ").strip() for b in body[2:8]) if len(body) > 2 else "",
                       "; ".join(titles)))
    if not hits:
        raise CommandError("no guide section about %r. Sections: %s" % (topic, "; ".join(titles)))
    return note + "\n".join(h.rstrip() + "\n" for h in hits)


@command("rules", "rules", "game rules and galaxy setup of this game", "Reference")
def cmd_rules(ctx, args):
    gs = fo.getGalaxySetupData()
    lines = [
        "Galaxy: %d systems, shape %s, age %s, planet density %s, starlanes %s, specials %s, monsters %s, natives %s, max AI aggression %s"
        % (gs.size, m.enum_name(gs.shape), m.enum_name(gs.age), m.enum_name(gs.planetDensity), m.enum_name(gs.starlaneFrequency), m.enum_name(gs.specialsFrequency), m.enum_name(gs.monsterFrequency), m.enum_name(gs.nativeFrequency), m.enum_name(gs.maxAIAggression)),
        "Rules:",
    ]
    rules = fo.getGameRules()
    for name, val in sorted(m.map_items(rules.getRulesAsStrings())):
        lines.append("  %s = %s" % (name, val))
    return "\n".join(lines), {"galaxy": {"systems": gs.size, "shape": m.enum_name(gs.shape), "seed": gs.seed, "max_ai_aggression": m.enum_name(gs.maxAIAggression)},
                             "rules": {name: val for name, val in m.map_items(rules.getRulesAsStrings())}}


def rule_value(name, default=None):
    """Numeric value of a game rule (see `fo rules`)."""
    try:
        for n_, val in m.map_items(fo.getGameRules().getRulesAsStrings()):
            if n_ == name:
                try:
                    return float(val)
                except ValueError:
                    return val
    except Exception:
        pass
    return default


# ======================================================================== misc
@command("notes", "notes [add <text> | del <#> | clear]", "your persistent notebook (kept across turns and saved with the game)", "Misc", aliases=("note",))
def cmd_notes(ctx, args):
    notes = ctx.bridge.persist.setdefault("notes", [])
    if args and args[0] == "add":
        text = " ".join(args[1:]).strip()
        if not text:
            raise CommandError("usage: fo notes add <text>")
        notes.append({"turn": fo.currentTurn(), "text": text})
        return "OK: note %d saved." % len(notes)
    if args and args[0] in ("del", "rm", "delete"):
        i = as_int(args[1]) if len(args) > 1 else None
        if i is None or i < 1 or i > len(notes):
            raise CommandError("note number must be between 1 and %d" % len(notes))
        del notes[i - 1]
        return "OK: note deleted."
    if args and args[0] == "clear":
        notes.clear()
        return "OK: notes cleared."
    if args:
        raise UsageError("unknown notes subcommand %r. Usage: fo notes | fo notes add <text> | fo notes del <number> | fo notes clear" % args[0])
    if not notes:
        return "No notes. Add one with: fo notes add <text>", []
    return "\n".join("%d. (turn %d) %s" % (i + 1, n["turn"], n["text"]) for i, n in enumerate(notes)), [dict(n) for n in notes]


@command(
    "py",
    "py <python code>",
    "run Python inside the game client (escape hatch; `fo` = freeOrionAIInterface)",
    "Misc",
    long="""Executes the code in the AI client with `fo` (the FreeOrion AI interface module), `m` (bridge model helpers) and
`u` (universe) predefined. The value of the last expression, or anything printed, is returned.
Example: fo py "fo.getEmpire().productionPoints". API reference: default/python/AI/freeOrionAIInterface.pyi""",
)
def cmd_py(ctx, args):
    import ast
    import contextlib
    import io

    code = " ".join(args)
    if not code.strip():
        raise CommandError("usage: fo py <python code>")
    env = {"fo": fo, "m": m, "t": t, "u": m.universe(), "bridge": ctx.bridge}
    buf = io.StringIO()
    try:
        try:
            tree = ast.parse(code, mode="exec")
        except SyntaxError as e_:
            raise CommandError("Python syntax error in your code: %s (line %s, column %s)" % (e_.msg, e_.lineno, e_.offset))
        last = None
        if tree.body and isinstance(tree.body[-1], ast.Expr):
            last = ast.Expression(tree.body.pop().value)
        with contextlib.redirect_stdout(buf):
            exec(compile(tree, "<fo py>", "exec"), env)
            if last is not None:
                val = eval(compile(last, "<fo py>", "eval"), env)
                if val is not None:
                    print(repr(val))
    except CommandError:
        raise
    except Exception:
        tb = traceback.format_exc().split("\n")
        keep = [ln for i_, ln in enumerate(tb) if i_ == 0 or "<fo py>" in ln or (ln and not ln.startswith(" "))]
        return {"ok": False, "out": buf.getvalue() + "ERROR: your Python code raised an exception:\n" + "\n".join(keep)}
    return buf.getvalue() or "(no output)"


# ==================================================================== snapshot
def build_turn_snapshot(bridge):
    """Full state as known to the player at the start of the turn (written to turns/turn_NNNN.json)."""
    u = m.universe()
    turn = fo.currentTurn()
    e = m.me()
    snap = {
        "turn": turn,
        "player": bridge.player,
        "empire_id": m.my_id(),
        "empire_name": e.name,
        "capital": e.capitalID,
        "resources": m.resources(),
        "research_queue": m.research_queue(),
        "production_queue": m.production_queue(),
        "policies": list(e.adoptedPolicies),
        "techs_researched": [tn for tn in fo.techs() if e.techResearched(tn)],
        "empires": m.empires(),
        "stats": empire_stats(),
        "supplied_systems": sorted(m.supplied_systems()),
        "events": sitrep_lines(turn),
        "combats": combat_summaries(turn),
        "fields": m.fields(),
        "systems": [],
        "planets": [],
        "fleets": [],
    }
    for sid in u.systemIDs:
        si = m.system_info(sid, light=True)
        if si:
            snap["systems"].append(si)
    for pid in u.planetIDs:
        pi = m.planet_info(pid)
        if pi:
            snap["planets"].append(pi)
    for fid in u.fleetIDs:
        f = u.getFleet(fid)
        if not f or f.empty or m.is_destroyed(fid):
            continue
        seen = m.last_seen_turn(fid)
        if not f.ownedBy(m.my_id()) and seen < turn - 30:
            continue  # remembered positions older than 30 turns are dropped from the view
        fi = m.fleet_info(fid)
        if fi:
            if not f.ownedBy(m.my_id()) and seen < turn:
                fi["stale"] = True  # not visible now: position and strength as last seen on turn fi["last_seen"]
            snap["fleets"].append(fi)
    return snap
