"""Bridge core: socket server, turn lifecycle, logging, persistence.

Game logic (queries, orders, rendering) lives in commands.py / model.py, which
can be hot-reloaded with the `_reload` command.
"""
import atexit
import importlib
import json
import os
import socket
import time
import traceback

import freeOrionAIInterface as fo

_BRIDGE = None


def bridge():
    global _BRIDGE
    if _BRIDGE is None:
        _BRIDGE = Bridge()
    return _BRIDGE


def log_error(text):
    try:
        b = bridge()
        b.log("ERROR", text)
    except Exception:
        pass


class Bridge:
    def __init__(self):
        self.player = fo.playerName()
        self.run_dir = os.environ.get("FOAI_RUN_DIR", "/tmp/foai")
        self.pdir = os.path.join(self.run_dir, "players", self.player)
        self.turn_dir = os.path.join(self.pdir, "turns")
        os.makedirs(self.turn_dir, exist_ok=True)
        self.sock_path = os.path.join(self.run_dir, self.player + ".sock")
        self.sock = None
        self.turn = -1
        self.turn_open = False  # orders may be issued
        self.turn_ready = False  # turn snapshot written, queries allowed
        self.turn_started_at = 0.0
        self._logs_deadline = 0.0
        self._logs_next_poll = 0.0
        self.waiters = []  # connections waiting for the next turn
        self.inbox = []  # chat / diplomacy events received
        self.orders_this_turn = []  # log of order commands issued this turn
        self.persist = {"notes": [], "seen_sitrep_turn": 0}
        self.loaded = False
        self.prev_snapshot = None
        self.snapshot = None
        self.cmd_seq = self._last_seq()  # the numbering goes on after a restart of the game processes
        self._start_marked = False
        atexit.register(self._on_exit)
        self.log("INFO", "bridge created for player %s, run dir %s" % (self.player, self.run_dir))

    # ------------------------------------------------------------------ logging
    def log(self, level, text):
        try:
            with open(os.path.join(self.pdir, "bridge.log"), "a") as f:
                f.write("%s [%s] turn %s: %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), level, self.turn, text))
        except Exception:
            pass

    def jsonl(self, name, record):
        record = dict(record)
        record.setdefault("ts", round(time.time(), 3))
        record.setdefault("turn", self.turn)
        with open(os.path.join(self.pdir, name), "a") as f:
            f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")

    def _last_seq(self):
        """Highest command number already in commands.jsonl (0 for a new game)."""
        path = os.path.join(self.pdir, "commands.jsonl")
        last = 0
        try:
            with open(path, "rb") as f:
                f.seek(0, 2)
                size = f.tell()
                f.seek(max(0, size - 4000000))
                tail = f.read().decode("utf-8", "replace").splitlines()
            for line in reversed(tail):
                try:
                    seq = json.loads(line).get("seq")
                except Exception:
                    continue
                if isinstance(seq, int):
                    last = seq
                    break
        except Exception:
            pass
        return last

    def mark_start(self):
        """One line in commands.jsonl per start of the AI client process, so that a reader of the log sees
        where the game processes were restarted (orders typed before a restart in the same turn are lost)."""
        if self._start_marked:
            return
        self._start_marked = True
        try:
            self.jsonl("commands.jsonl", {"event": "bridge_start", "turn": self.turn, "resumed": bool(self.loaded), "pid": os.getpid()})
        except Exception:
            self.log("ERROR", "could not write the start marker: " + traceback.format_exc())

    def write_status(self, **extra):
        status = {
            "player": self.player,
            "turn": self.turn,
            "turn_open": self.turn_open,
            "turn_ready": self.turn_ready,
            "ts": round(time.time(), 3),
            "pid": os.getpid(),
        }
        status.update(extra)
        tmp = os.path.join(self.pdir, "status.json.tmp")
        with open(tmp, "w") as f:
            json.dump(status, f)
        os.replace(tmp, os.path.join(self.pdir, "status.json"))

    def _on_exit(self):
        try:
            self.log("INFO", "AI client process exiting")
            self.write_status(running=False, exited=True)
            for conn, _req in self.waiters:
                self._send(conn, {"ok": False, "out": "The game has ended or the AI client was shut down."})
            if self.sock is not None:
                self.sock.close()
            if os.path.exists(self.sock_path):
                os.unlink(self.sock_path)
        except Exception:
            pass

    # -------------------------------------------------------------- game hooks
    def start_new_game(self):
        self.log("INFO", "startNewGame")
        self.loaded = False

    def resume_loaded_game(self, saved_state_string):
        self.log("INFO", "resumeLoadedGame (%d chars of state)" % len(saved_state_string or ""))
        self.loaded = True
        try:
            if saved_state_string and not saved_state_string.lstrip().startswith("{"):
                # the save was made while the stock AI played this empire (autopilot): its state is not ours
                self.log("INFO", "saved state belongs to the stock AI (autopilot phase) - starting with empty bridge state")
            elif saved_state_string:
                self.persist.update(json.loads(saved_state_string))
        except Exception:
            self.log("ERROR", "could not parse saved state: " + traceback.format_exc())

    def prepare_for_save(self):
        fo.setSaveStateString(json.dumps(self.persist))

    def on_chat(self, sender_id, text):
        rec = {"kind": "chat", "turn": fo.currentTurn(), "from_player": sender_id, "text": text}
        try:
            rec["from_name"] = fo.playerName(sender_id)
            rec["from_empire"] = fo.playerEmpireID(sender_id)
        except Exception:
            pass
        try:
            if rec.get("from_empire") == fo.empireID() and sender_id >= 0:
                rec["own"] = True  # the server's echo of a line this player sent itself (already logged as chat_sent)
        except Exception:
            pass
        last = getattr(self, "_last_chat", None)
        key = (rec["turn"], sender_id, text)
        if last and last[0] == key and time.time() - last[1] < 5:
            return  # the server sends some notices twice
        self._last_chat = (key, time.time())
        self.inbox.append(rec)
        self.jsonl("messages.jsonl", rec)

    def on_diplomatic_message(self, message):
        rec = {
            "kind": "diplomatic_message",
            "turn": fo.currentTurn(),
            "from_empire": message.sender,
            "to_empire": message.recipient,
            "type": str(message.type),
        }
        try:
            if message.sender == fo.empireID():
                rec["own"] = True  # the server's echo of a message this player sent itself (already logged as diplomatic_message_sent)
        except Exception:
            pass
        self.inbox.append(rec)
        self.jsonl("messages.jsonl", rec)

    def on_diplomatic_status(self, update):
        rec = {
            "kind": "diplomatic_status",
            "turn": fo.currentTurn(),
            "empire1": update.empire1,
            "empire2": update.empire2,
            "status": str(update.status),
        }
        self.inbox.append(rec)
        self.jsonl("messages.jsonl", rec)

    def on_turn_start(self):
        self.turn = fo.currentTurn()
        self.turn_open = True
        self.turn_ready = False
        self.turn_started_at = time.time()
        self.orders_this_turn = []
        try:
            from . import model

            model.ANNEX_ORDERS.clear()
        except Exception:
            pass
        try:
            fo.initMeterEstimatesDiscrepancies()
            fo.updateMeterEstimates(False)
            fo.updateResourcePools()
        except Exception:
            self.log("ERROR", "meter/resource update failed: " + traceback.format_exc())
        pending = 0
        try:
            pending = fo.requestCombatLogs()
        except Exception:
            self.log("ERROR", "requestCombatLogs failed: " + traceback.format_exc())
        # some log ids are never delivered by the server; do not wait for those again every turn
        waitable = pending - getattr(self, "_logs_unavailable", 0)
        self._logs_deadline = time.time() + (2.0 if waitable > 0 else 0.0)
        self._logs_next_poll = time.time() + 0.15
        self.log("INFO", "turn start; %d combat logs requested" % pending)
        self._prune_autosaves()

    def _prune_autosaves(self):
        """Keeps the newest 5 autosaves plus one every 25 turns (the server writes one per turn)."""
        try:
            import glob

            base = os.path.join(os.environ.get("XDG_DATA_HOME", ""), "freeorion", "save")
            files = sorted(glob.glob(os.path.join(base, "*", "FreeOrion_*.mps")))
            if len(files) <= 5:
                return
            for f in files[:-5]:
                try:
                    turn = int(os.path.basename(f).split("_")[1])
                except Exception:
                    continue
                if turn % 25 != 0:
                    os.unlink(f)
        except Exception:
            self.log("ERROR", "autosave pruning failed: " + traceback.format_exc())

    def _finalize_turn_start(self):
        """Builds the turn snapshot once combat logs have arrived."""
        from . import commands

        try:
            self.prev_snapshot = self.snapshot
            self.snapshot = commands.build_turn_snapshot(self)
            path = os.path.join(self.turn_dir, "turn_%04d.json" % self.turn)
            with open(path, "w") as f:
                json.dump(self.snapshot, f, ensure_ascii=False, default=str)
        except Exception:
            self.log("ERROR", "snapshot failed: " + traceback.format_exc())
        self.turn_ready = True
        self.mark_start()
        self.write_status(running=True)
        self.log("INFO", "turn ready after %.2fs" % (time.time() - self.turn_started_at))
        waiters, self.waiters = self.waiters, []
        for conn, req in waiters:
            self._respond(conn, {"argv": ["status"], "after_wait": True, "orig": req})

    def on_idle(self):
        now = time.time()
        if self.turn_open and not self.turn_ready:
            done = now >= self._logs_deadline
            if done:
                try:
                    self._logs_unavailable = fo.requestCombatLogs()
                except Exception:
                    pass
            elif now >= self._logs_next_poll:
                self._logs_next_poll = now + 0.15
                try:
                    left = fo.requestCombatLogs()
                    done = left <= getattr(self, "_logs_unavailable", 0)
                except Exception:
                    done = True
            if done:
                self._finalize_turn_start()
        self._serve()

    # ------------------------------------------------------------------ socket
    def _ensure_socket(self):
        if self.sock is not None:
            return
        if os.path.exists(self.sock_path):
            os.unlink(self.sock_path)
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.bind(self.sock_path)
        s.listen(16)
        s.setblocking(False)
        self.sock = s
        self.log("INFO", "listening on " + self.sock_path)

    def _serve(self):
        self._ensure_socket()
        for _ in range(8):
            try:
                conn, _addr = self.sock.accept()
            except (BlockingIOError, InterruptedError):
                return
            try:
                conn.settimeout(5.0)
                data = b""
                while not data.endswith(b"\n"):
                    chunk = conn.recv(65536)
                    if not chunk:
                        break
                    data += chunk
                if not data.strip():
                    conn.close()  # liveness probe (fo-game status): connection opened and closed without a request
                    continue
                req = json.loads(data.decode("utf-8"))
            except Exception:
                self.log("ERROR", "bad request: " + traceback.format_exc())
                try:
                    conn.close()
                except Exception:
                    pass
                continue
            self._respond(conn, req)

    def _send(self, conn, resp):
        try:
            conn.settimeout(10.0)
            conn.sendall(json.dumps(resp, ensure_ascii=False, default=str).encode("utf-8") + b"\n")
        except Exception:
            self.log("ERROR", "send failed: " + traceback.format_exc())
        finally:
            try:
                conn.close()
            except Exception:
                pass

    def _respond(self, conn, req):
        from . import commands

        argv = list(req.get("argv") or [])
        t0 = time.time()
        self.cmd_seq += 1
        hold = False
        try:
            if argv and argv[0] == "_reload":
                from . import model, textutil

                importlib.reload(textutil)
                importlib.reload(model)
                from . import traits
                importlib.reload(traits)
                importlib.reload(commands)
                resp = {"ok": True, "out": "bridge modules reloaded"}
            else:
                resp = commands.dispatch(self, argv, req)
            if resp.get("hold"):
                hold = True
        except commands.CommandError as e:
            resp = {"ok": False, "out": "ERROR: " + str(e)}
            if getattr(e, "code", None):
                resp["code"] = e.code
        except Exception:
            resp = {"ok": False, "code": 2, "out": "INTERNAL ERROR in bridge:\n" + traceback.format_exc()}
            self.log("ERROR", "command %r failed:\n%s" % (argv, traceback.format_exc()))
        if hold:
            # response will be produced when the next turn is ready
            self.waiters.append((conn, req))
            self.jsonl(
                "commands.jsonl",
                {
                    "seq": self.cmd_seq,
                    "argv": argv,
                    "ok": True,
                    "exit": 0,
                    "ms": int((time.time() - t0) * 1000),
                    "json": bool(req.get("json")),
                    "held": True,  # the answer (the status of the next turn) is the following entry "... -> status"
                    "out": resp.get("note", "(waiting for next turn)"),
                },
            )
            return
        if req.get("after_wait"):
            orig = req.get("orig") or {}
            argv = list(orig.get("argv") or []) + ["->", "status"]
        if not resp.get("ok") and not resp.get("code"):
            # 1 = refused by the game rules, 2 = the command line itself is wrong (or an internal error)
            head = str(resp.get("out", ""))[:200]
            usage = "unknown command" in head or "unknown option" in head or head.startswith("ERROR: usage") or "needs a value" in head
            resp["code"] = 2 if (usage or head.startswith("INTERNAL ERROR")) else 1
        rec = {
            "seq": self.cmd_seq,
            "turn": self.turn,
            "argv": argv,
            "ok": bool(resp.get("ok")),
            # exit status the fo client returns: 0 ok, 1 refused by the game rules, 2 usage error / internal error
            "exit": 0 if resp.get("ok") else resp["code"],
            "ms": int((time.time() - t0) * 1000),
            "json": bool(req.get("json")),
            "out": resp.get("out", ""),
        }
        if req.get("json") and resp.get("data") is not None:
            rec["data"] = resp["data"]  # what a --json caller received besides the text
        self.jsonl("commands.jsonl", rec)
        self._send(conn, resp)

    # ------------------------------------------------------------- turn ending
    def end_turn(self):
        """Sends orders to the server. Called by the end-turn command."""
        from . import commands

        try:
            issued = [(oid, desc) for oid, desc in fo.issuedOrders()]
        except Exception:
            issued = []
        try:
            tags = commands.order_tags(self)
        except Exception:
            tags = {}
        final = []
        for oid, desc in issued:
            tag = tags.get(oid) or {}
            rec = {"id": oid, "desc": tag.get("desc") or desc, "engine_desc": desc}
            if tag.get("argv"):
                rec["command"] = tag["argv"]
            if tag.get("cancelled_by") is not None:
                rec["cancelled_by"] = tag["cancelled_by"]
            if tag.get("superseded_by") is not None:
                rec["superseded_by"] = tag["superseded_by"]
            final.append(rec)
        self.jsonl(
            "orders.jsonl",
            {
                "turn": self.turn,
                "commands": self.orders_this_turn,
                "final_orders": final,
                "turn_seconds": round(time.time() - self.turn_started_at, 1),
            },
        )
        self.turn_open = False
        self.turn_ready = False
        self.write_status(running=True)
        fo.doneTurn()
        self.log("INFO", "turn ended with %d orders" % len(issued))
