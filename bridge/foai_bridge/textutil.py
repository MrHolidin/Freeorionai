"""Text helpers: FreeOrion markup cleanup, display names, tables, stringtable search."""
import os
import re

import freeOrionAIInterface as fo

_LINK = re.compile(r"<(\w+) ([^<>]*)>(.*?)</\1>", re.S)
_TAG = re.compile(r"</?(?:i|u|b|rgba|s|pre|c|center|left|right)(?: [^<>]*)?>")
_OBJ_TAGS = {"planet", "system", "fleet", "ship", "building", "field"}


def _link_sub(m):
    kind, ref, text = m.group(1), m.group(2).strip(), m.group(3)
    text = clean(text)
    if kind in _OBJ_TAGS:
        return "%s [%s]" % (text, ref)
    if kind == "value":
        return named_value(ref) or (text or ref)
    if kind == "empire":
        return "%s [empire %s]" % (text, ref)
    if kind in ("rgba", "i", "u", "b"):
        return text
    if kind in ("shipdesign", "predefinedshipdesign"):
        return "%s [design %s]" % (text, ref) if ref and ref != text else text
    if ref and ref != text and kind not in ("encyclopedia",):
        return "%s [%s]" % (text, ref)
    return text


def named_value(key):
    """Value of a scripted named constant (the numbers in policy/tech descriptions), as text; '' if unknown."""
    try:
        if fo.namedRealDefined(key):
            v = fo.getNamedReal(key)
            return str(int(round(v))) if abs(v - round(v)) < 1e-6 else ("%.4f" % v).rstrip("0").rstrip(".")
        if fo.namedIntDefined(key):
            return str(fo.getNamedInt(key))
    except Exception:
        pass
    return ""


def clean(text):
    """Converts FreeOrion rich text to plain text, keeping object ids as `Name [id]`."""
    if not text:
        return ""
    prev = None
    while prev != text:
        prev = text
        text = _LINK.sub(_link_sub, text)
    text = _TAG.sub("", text)
    return text.replace("\r", "").strip()


def uname(key):
    """Display name for a content key (tech, building type, part, ...)."""
    if not key:
        return ""
    try:
        if fo.userStringExists(key):
            return fo.userString(key)
    except Exception:
        pass
    return key


def named(key):
    """`Display Name [KEY]`, or just the key when there is no translation."""
    n = uname(key)
    return key if n == key else "%s [%s]" % (n, key)


def udesc(key, limit=None):
    try:
        if key and fo.userStringExists(key):
            t = clean(fo.userString(key))
            if limit:
                t = " ".join(t.split())
            if limit and len(t) > limit:
                t = t[: limit - 3].rstrip() + "..."
            return t
    except Exception:
        pass
    return ""


def fnum(x, digits=1):
    try:
        x = float(x)
    except Exception:
        return str(x)
    if abs(x - round(x)) < 0.005:
        return str(int(round(x)))
    return ("%." + str(digits) + "f") % x


def table(rows, header=None, indent=""):
    """Formats rows (lists of cells) as an aligned text table."""
    rows = [[("" if c is None else " ".join(str(c).split())) for c in r] for r in rows]
    if header:
        rows = [list(header)] + rows
    if not rows:
        return ""
    ncol = max(len(r) for r in rows)
    for r in rows:
        r.extend([""] * (ncol - len(r)))
    widths = [max(len(r[i]) for r in rows) for i in range(ncol)]
    out = []
    for n, r in enumerate(rows):
        out.append(indent + "  ".join(c.ljust(widths[i]) for i, c in enumerate(r)).rstrip())
        if header and n == 0:
            out.append(indent + "  ".join("-" * widths[i] for i in range(ncol)))
    return "\n".join(out)


# ---------------------------------------------------------------- stringtable
_STRINGTABLE = None


def stringtable():
    """Parses the English stringtable into a dict (cached)."""
    global _STRINGTABLE
    if _STRINGTABLE is not None:
        return _STRINGTABLE
    table_ = {}
    res = fo.getOptionsDBOptionStr("resource.path")
    path = os.path.join(res, "stringtables", "en.txt")
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().split("\n")
    except Exception:
        _STRINGTABLE = table_
        return table_
    i = 0
    n = len(lines)
    key_re = re.compile(r"^[A-Z0-9_]+$")
    while i < n:
        line = lines[i].strip()
        if not line or line.startswith("#"):
            i += 1
            continue
        if key_re.match(line) and i + 1 < n:
            key = line
            val = lines[i + 1]
            i += 2
            if val.strip().startswith("'''"):
                buf = [val.strip()[3:]]
                if buf[0].endswith("'''"):
                    table_[key] = buf[0][:-3]
                    continue
                while i < n:
                    l2 = lines[i]
                    i += 1
                    if l2.rstrip().endswith("'''"):
                        buf.append(l2.rstrip()[:-3])
                        break
                    buf.append(l2)
                table_[key] = "\n".join(buf)
            else:
                table_[key] = val.strip()
        else:
            i += 1
    _STRINGTABLE = table_
    return table_
