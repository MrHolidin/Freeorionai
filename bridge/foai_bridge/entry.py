"""Entry points called by the FreeOrion AI client (C++) for an agent-driven player.

The AI client calls generateOrders() once per turn. We return False from it,
which (with the FOAI patch of the AI client) defers the end of turn. The
client then calls idle() ~100 times per second while it waits; idle() serves
commands arriving on a unix socket until an `end-turn` command calls
fo.doneTurn().
"""
import traceback

from . import core


def _guard(fn, *args):
    try:
        return fn(*args)
    except Exception:  # never let an exception kill the AI client
        core.log_error("exception in %s:\n%s" % (getattr(fn, "__name__", fn), traceback.format_exc()))


def startNewGame():  # noqa: N802
    _guard(core.bridge().start_new_game)


def resumeLoadedGame(saved_state_string):  # noqa: N802
    _guard(core.bridge().resume_loaded_game, saved_state_string)


def prepareForSave():  # noqa: N802
    _guard(core.bridge().prepare_for_save)


def handleChatMessage(sender_id, message_text):  # noqa: N802
    _guard(core.bridge().on_chat, sender_id, message_text)


def handleDiplomaticMessage(message):  # noqa: N802
    _guard(core.bridge().on_diplomatic_message, message)


def handleDiplomaticStatusUpdate(status_update):  # noqa: N802
    _guard(core.bridge().on_diplomatic_status, status_update)


def generateOrders():  # noqa: N802
    _guard(core.bridge().on_turn_start)
    return False  # defer end of turn until fo.doneTurn()


def idle():
    _guard(core.bridge().on_idle)
