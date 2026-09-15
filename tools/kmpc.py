#!/usr/bin/env python3
"""kmpc - compile a text KMP source into a binary Mario Kart Wii course.kmp.

The point of this tool is reviewability: the binary KMP that the game loads is
generated from a line-oriented text file that diffs cleanly in git.  It works in
both directions, so a KMP authored in a GUI editor can be decoded, committed,
and reviewed like any other source file.

    kmpc encode src/kmp/course.kmp.txt -o build/course/course.kmp
    kmpc decode course.kmp -o src/kmp/course.kmp.txt
    kmpc check  src/kmp/course.kmp.txt
    kmpc schema

Binary layout implemented here (big endian, as on the Wii):

    header   'RKMD', u32 file size, u16 section count, u16 header size,
             u32 version, u32 offset[section count]   (offsets are relative to
             the end of the header)
    section  4 byte magic, u16 entry count, u16 extra value, entries

Section field layouts follow the Custom Mario Kart Wiiki's KMP documentation.
Only the 15 standard sections exist; their order is fixed.
"""

from __future__ import annotations

import argparse
import struct
import sys

MAGIC = b"RKMD"
DEFAULT_VERSION = 2520  # 0x9d8, what the retail tracks use

SECTION_ORDER = [
    "KTPT", "ENPT", "ENPH", "ITPT", "ITPH", "CKPT", "CKPH", "GOBJ",
    "POTI", "AREA", "CAME", "JGPT", "CNPT", "MSPT", "STGI",
]

NONE8 = 0xFF
NONE16 = 0xFFFF


class KmpError(Exception):
    pass


# --------------------------------------------------------------------------
# field kinds
# --------------------------------------------------------------------------

def _fmt_float(v: float) -> str:
    if v == int(v) and abs(v) < 1e9:
        return str(int(v))
    # 9 significant digits round-trips any float32 exactly
    return "%.9g" % v


def _parse_float(tok: str) -> float:
    try:
        return float(tok)
    except ValueError:
        raise KmpError("not a number: %r" % tok)


def _parse_int(tok: str) -> int:
    tok = tok.strip()
    try:
        return int(tok, 0)
    except ValueError:
        raise KmpError("not an integer: %r" % tok)


def _split_list(text: str) -> list[str]:
    return [t.strip() for t in text.split(",") if t.strip() != ""]


class Kind:
    """A field type: how it is packed, and how it reads and writes as text."""

    def __init__(self, size, pack, unpack, to_text, from_text, doc):
        self.size = size
        self.pack = pack
        self.unpack = unpack
        self.to_text = to_text
        self.from_text = from_text
        self.doc = doc


def _scalar(fmt, doc, to_text=str, from_text=_parse_int, check=None):
    size = struct.calcsize(">" + fmt)

    def pack(v):
        if check is not None:
            check(v)
        return struct.pack(">" + fmt, v)

    def unpack(buf, off):
        return struct.unpack_from(">" + fmt, buf, off)[0]

    return Kind(size, pack, unpack, to_text, from_text, doc)


def _vec(n, doc):
    def pack(v):
        return struct.pack(">%df" % n, *v)

    def unpack(buf, off):
        return list(struct.unpack_from(">%df" % n, buf, off))

    def to_text(v):
        return ", ".join(_fmt_float(x) for x in v)

    def from_text(text):
        toks = _split_list(text)
        if len(toks) != n:
            raise KmpError("expected %d numbers, got %d" % (n, len(toks)))
        return [_parse_float(t) for t in toks]

    return Kind(4 * n, pack, unpack, to_text, from_text, doc)


def _nullable(fmt, none, doc):
    base = _scalar(fmt, doc)

    def to_text(v):
        return "-" if v == none else str(v)

    def from_text(text):
        text = text.strip()
        return none if text == "-" else _parse_int(text)

    return Kind(base.size, base.pack, base.unpack, to_text, from_text, doc)


def _enum(mapping, doc):
    rev = {v: k for k, v in mapping.items()}

    def to_text(v):
        return rev.get(v, str(v))

    def from_text(text):
        text = text.strip().lower()
        if text in mapping:
            return mapping[text]
        return _parse_int(text)

    return Kind(1, lambda v: struct.pack(">B", v),
                lambda buf, off: struct.unpack_from(">B", buf, off)[0],
                to_text, from_text, doc)


def _list6(doc):
    def pack(v):
        return struct.pack(">6B", *v)

    def unpack(buf, off):
        return list(struct.unpack_from(">6B", buf, off))

    def to_text(v):
        used = [x for x in v if x != NONE8]
        return ", ".join(str(x) for x in used) if used else "-"

    def from_text(text):
        text = text.strip()
        vals = [] if text == "-" else [_parse_int(t) for t in _split_list(text)]
        if len(vals) > 6:
            raise KmpError("at most 6 links, got %d" % len(vals))
        return vals + [NONE8] * (6 - len(vals))

    return Kind(6, pack, unpack, to_text, from_text, doc)


def _settings8(doc):
    def pack(v):
        return struct.pack(">8H", *v)

    def unpack(buf, off):
        return list(struct.unpack_from(">8H", buf, off))

    def to_text(v):
        return ", ".join(str(x) for x in v)

    def from_text(text):
        vals = [_parse_int(t) for t in _split_list(text)]
        if len(vals) > 8:
            raise KmpError("at most 8 settings, got %d" % len(vals))
        return vals + [0] * (8 - len(vals))

    return Kind(16, pack, unpack, to_text, from_text, doc)


def _rgba(doc):
    def to_text(v):
        return ", ".join("0x%02x" % x for x in v)

    def from_text(text):
        vals = [_parse_int(t) for t in _split_list(text)]
        if len(vals) != 4:
            raise KmpError("expected 4 colour components, got %d" % len(vals))
        return vals

    return Kind(4, lambda v: struct.pack(">4B", *v),
                lambda buf, off: list(struct.unpack_from(">4B", buf, off)),
                to_text, from_text, doc)


def _f32hi16(doc):
    """A float whose low 16 bits are dropped - how STGI stores the speed factor."""

    def pack(v):
        return struct.pack(">f", v)[:2]

    def unpack(buf, off):
        raw = bytes(buf[off:off + 2]) + b"\x00\x00"
        return struct.unpack(">f", raw)[0]

    return Kind(2, pack, unpack, _fmt_float, _parse_float, doc)


U8 = _scalar("B", "0..255")
U16 = _scalar("H", "0..65535")
U32 = _scalar("I", "0..2^32-1")
S16 = _scalar("h", "-32768..32767")
F32 = Kind(4, lambda v: struct.pack(">f", v),
           lambda buf, off: struct.unpack_from(">f", buf, off)[0],
           _fmt_float, _parse_float, "float")
VEC2 = _vec(2, "x, z")
VEC3 = _vec(3, "x, y, z")
U8N = _nullable("B", NONE8, "index, or - for none")
U16N = _nullable("H", NONE16, "index, or - for none")
BOOL = _enum({"off": 0, "on": 1, "false": 0, "true": 1}, "on / off")
POLE = _enum({"left": 0, "right": 1}, "left / right")
DISTANCE = _enum({"normal": 0, "narrow": 1}, "normal / narrow")
LIST6 = _list6("up to 6 group indices, or -")
SETTINGS8 = _settings8("8 object settings")
RGBA = _rgba("r, g, b, a")


# --------------------------------------------------------------------------
# section schema
# --------------------------------------------------------------------------

# Every entry is (field name, kind, default).  Padding fields are written back
# verbatim so that decode -> encode is byte identical.
GROUP_FIELDS = [
    ("start", U8, 0),
    ("length", U8, 0),
    ("prev", LIST6, None),
    ("next", LIST6, None),
    ("padding", U16, 0),
]

SCHEMA = {
    "KTPT": {
        "doc": "start positions; player -1 means the whole grid",
        "fields": [("pos", VEC3, None), ("rot", VEC3, None),
                   ("player", S16, -1), ("padding", U16, 0)],
    },
    "ENPT": {
        "doc": "enemy route points (CPU pathing)",
        "fields": [("pos", VEC3, None), ("range", F32, 100.0),
                   ("setting1", U16, 0), ("setting2", U8, 0), ("setting3", U8, 0)],
    },
    "ENPH": {"doc": "enemy route groups", "fields": GROUP_FIELDS},
    "ITPT": {
        "doc": "item route points (red and blue shells)",
        "fields": [("pos", VEC3, None), ("range", F32, 100.0),
                   ("setting1", U16, 0), ("setting2", U16, 0)],
    },
    "ITPH": {"doc": "item route groups", "fields": GROUP_FIELDS},
    "CKPT": {
        "doc": "checkpoints; type 0 is the lap trigger, - is a normal checkpoint",
        "fields": [("left", VEC2, None), ("right", VEC2, None),
                   ("respawn", U8, 0), ("type", U8N, NONE8),
                   ("prev", U8N, NONE8), ("next", U8N, NONE8)],
    },
    "CKPH": {"doc": "checkpoint groups", "fields": GROUP_FIELDS},
    "GOBJ": {
        "doc": "objects; presence 0x3f = visible in all modes",
        "fields": [("id", U16, None), ("padding", U16, 0),
                   ("pos", VEC3, None), ("rot", VEC3, None),
                   ("scale", VEC3, [1.0, 1.0, 1.0]),
                   ("route", U16N, NONE16), ("settings", SETTINGS8, None),
                   ("presence", U16, 0x3F)],
    },
    "POTI": {
        "doc": "object routes; a route holds points",
        "fields": [("pos", VEC3, None), ("setting1", U16, 0), ("setting2", U16, 0)],
        "route_fields": [("smooth", BOOL, 0), ("cyclic", BOOL, 0)],
    },
    "AREA": {
        "doc": "areas (camera switches, effects, shadows)",
        "fields": [("shape", U8, 0), ("type", U8, 0), ("camera", U8N, NONE8),
                   ("priority", U8, 0), ("pos", VEC3, None), ("rot", VEC3, None),
                   ("scale", VEC3, [1.0, 1.0, 1.0]),
                   ("setting1", U16, 0), ("setting2", U16, 0),
                   ("route", U8N, NONE8), ("enemy_point", U8N, NONE8),
                   ("padding", U16, 0)],
    },
    "CAME": {
        "doc": "cameras; the section's opening_index selects the intro camera",
        "fields": [("type", U8, 0), ("next", U8N, NONE8), ("shake", U8, 0),
                   ("route", U8N, NONE8), ("point_velocity", U16, 0),
                   ("zoom_velocity", U16, 0), ("view_velocity", U16, 0),
                   ("start", U8, 0), ("movie", U8, 0),
                   ("pos", VEC3, None), ("rot", VEC3, None),
                   ("zoom_start", F32, 60.0), ("zoom_end", F32, 60.0),
                   ("view_start", VEC3, None), ("view_end", VEC3, None),
                   ("time", F32, 60.0)],
        "extra": "opening_index",
    },
    "JGPT": {
        "doc": "respawn points",
        "fields": [("pos", VEC3, None), ("rot", VEC3, None),
                   ("id", U16, 0), ("range", S16, -1)],
    },
    "CNPT": {
        "doc": "cannon destinations",
        "fields": [("pos", VEC3, None), ("rot", VEC3, None),
                   ("id", U16, 0), ("effect", S16, -1)],
    },
    "MSPT": {
        "doc": "battle mode end positions",
        "fields": [("pos", VEC3, None), ("rot", VEC3, None),
                   ("id", U16, 0), ("padding", U16, 0)],
    },
    "STGI": {
        "doc": "stage info; exactly one entry",
        "fields": [("lap_count", U8, 3), ("pole_position", POLE, 0),
                   ("driver_distance", DISTANCE, 0), ("lens_flare", BOOL, 1),
                   ("padding", U8, 0), ("flare_color", RGBA, [0xFF, 0xFF, 0xFF, 0x4B]),
                   ("padding2", U8, 0), ("speed_factor", _f32hi16("float"), 1.0)],
    },
}

# Sections whose entry layout is a point list owned by groups.
GROUPED = {"ENPH": "ENPT", "ITPH": "ITPT", "CKPH": "CKPT"}


def entry_size(section: str) -> int:
    return sum(kind.size for _, kind, _ in SCHEMA[section]["fields"])


def _default(section: str, name: str, kind: Kind, default):
    if default is None:
        if kind is LIST6:
            return [NONE8] * 6
        if kind is SETTINGS8:
            return [0] * 8
        if kind is VEC3:
            return [0.0, 0.0, 0.0]
        if kind is VEC2:
            return [0.0, 0.0]
        raise KmpError("[%s] entry is missing required field %r" % (section, name))
    return list(default) if isinstance(default, list) else default


# --------------------------------------------------------------------------
# document model
# --------------------------------------------------------------------------

class Kmp:
    def __init__(self):
        self.version = DEFAULT_VERSION
        self.sections = {name: [] for name in SECTION_ORDER}
        self.routes = []          # POTI: list of {"smooth","cyclic","points":[...]}
        self.opening_index = 0    # CAME extra value

    def count(self, section: str) -> int:
        if section == "POTI":
            return len(self.routes)
        return len(self.sections[section])


# --------------------------------------------------------------------------
# text -> model
# --------------------------------------------------------------------------

def parse_text(text: str, path: str = "<text>") -> Kmp:
    kmp = Kmp()
    section = None
    entry = None      # dict being filled
    fields = None     # field spec for the current entry
    route = None      # current POTI route

    def field_spec(sec, keyword):
        if sec == "POTI" and keyword == "route":
            return SCHEMA["POTI"]["route_fields"]
        return SCHEMA[sec]["fields"]

    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue

        def fail(msg):
            raise KmpError("%s:%d: %s" % (path, lineno, msg))

        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip().upper()
            if section not in SCHEMA:
                fail("unknown section %r" % section)
            entry = route = None
            fields = None
            continue

        if line.startswith("@"):
            key, _, value = line[1:].partition("=")
            key, value = key.strip().lower(), value.strip()
            if not _:
                fail("expected @key = value")
            if section is None:
                if key != "version":
                    fail("unknown file setting %r" % key)
                kmp.version = _parse_int(value)
            elif section == "CAME" and key == "opening_index":
                kmp.opening_index = _parse_int(value)
            else:
                fail("unknown setting %r in [%s]" % (key, section))
            continue

        if section is None:
            fail("data outside of a section")

        keyword = line.lower()
        if keyword in ("entry", "route", "point"):
            if section == "POTI":
                if keyword == "route":
                    route = {"smooth": 0, "cyclic": 0, "points": []}
                    kmp.routes.append(route)
                    entry, fields = route, field_spec(section, "route")
                    continue
                if keyword == "point":
                    if route is None:
                        fail("point before any route in [POTI]")
                    entry = {}
                    route["points"].append(entry)
                    fields = SCHEMA["POTI"]["fields"]
                    continue
                fail("[POTI] uses 'route' and 'point', not 'entry'")
            if keyword != "entry":
                fail("'%s' is only valid in [POTI]" % keyword)
            entry = {}
            kmp.sections[section].append(entry)
            fields = SCHEMA[section]["fields"]
            continue

        key, sep, value = line.partition("=")
        if not sep:
            fail("expected 'key = value', got %r" % line)
        key, value = key.strip().lower(), value.strip()
        if entry is None:
            fail("field %r before any entry" % key)
        spec = dict((n, k) for n, k, _ in fields)
        if key not in spec:
            fail("[%s] has no field %r (valid: %s)"
                 % (section, key, ", ".join(spec)))
        try:
            entry[key] = spec[key].from_text(value)
        except KmpError as exc:
            fail("field %r: %s" % (key, exc))

    return kmp


# --------------------------------------------------------------------------
# model -> text
# --------------------------------------------------------------------------

def to_text(kmp: Kmp) -> str:
    out = ["#KMP-TXT v1", "# generated by tools/kmpc.py - safe to edit by hand", ""]
    if kmp.version != DEFAULT_VERSION:
        out += ["@version = %d" % kmp.version, ""]

    for section in SECTION_ORDER:
        spec = SCHEMA[section]
        out.append("[%s]" % section)
        out.append("# %s" % spec["doc"])
        if section == "CAME":
            out.append("@opening_index = %d" % kmp.opening_index)

        if section == "POTI":
            for i, route in enumerate(kmp.routes):
                out.append("route            # %d" % i)
                for name, kind, _ in spec["route_fields"]:
                    out.append("  %-14s = %s" % (name, kind.to_text(route[name])))
                for j, point in enumerate(route["points"]):
                    out.append("  point          # %d.%d" % (i, j))
                    for name, kind, default in spec["fields"]:
                        value = point.get(name, _default(section, name, kind, default))
                        out.append("    %-12s = %s" % (name, kind.to_text(value)))
            out.append("")
            continue

        for i, entry in enumerate(kmp.sections[section]):
            out.append("entry            # %d" % i)
            for name, kind, default in spec["fields"]:
                if name.startswith("padding") and not entry.get(name):
                    continue
                value = entry.get(name, _default(section, name, kind, default))
                out.append("  %-14s = %s" % (name, kind.to_text(value)))
        out.append("")

    return "\n".join(out).rstrip() + "\n"


# --------------------------------------------------------------------------
# model -> binary
# --------------------------------------------------------------------------

def _pack_entry(section, entry, fields):
    chunks = []
    for name, kind, default in fields:
        value = entry.get(name, _default(section, name, kind, default))
        try:
            chunks.append(kind.pack(value))
        except (struct.error, TypeError) as exc:
            raise KmpError("[%s] field %r: bad value %r (%s)"
                           % (section, name, value, exc))
    return b"".join(chunks)


def encode(kmp: Kmp) -> bytes:
    bodies = []
    for section in SECTION_ORDER:
        spec = SCHEMA[section]
        if section == "POTI":
            total_points = sum(len(r["points"]) for r in kmp.routes)
            body = [struct.pack(">4sHH", b"POTI", len(kmp.routes), total_points)]
            for route in kmp.routes:
                body.append(struct.pack(">HBB", len(route["points"]),
                                        route["smooth"], route["cyclic"]))
                for point in route["points"]:
                    body.append(_pack_entry(section, point, spec["fields"]))
            bodies.append(b"".join(body))
            continue

        entries = kmp.sections[section]
        extra = kmp.opening_index if section == "CAME" else 0
        body = [struct.pack(">4sHH", section.encode("ascii"), len(entries), extra)]
        for entry in entries:
            body.append(_pack_entry(section, entry, spec["fields"]))
        bodies.append(b"".join(body))

    header_size = 0x10 + 4 * len(SECTION_ORDER)
    offsets, cursor = [], 0
    for body in bodies:
        offsets.append(cursor)
        cursor += len(body)

    header = struct.pack(">4sIHHI", MAGIC, header_size + cursor,
                         len(SECTION_ORDER), header_size, kmp.version)
    header += b"".join(struct.pack(">I", o) for o in offsets)
    return header + b"".join(bodies)


# --------------------------------------------------------------------------
# binary -> model
# --------------------------------------------------------------------------

def decode(data: bytes) -> Kmp:
    if len(data) < 0x10 or data[:4] != MAGIC:
        raise KmpError("not a KMP file (expected magic 'RKMD')")
    file_size, count, header_size, version = struct.unpack_from(">IHHI", data, 4)
    if file_size != len(data):
        print("warning: header says %d bytes, file is %d" % (file_size, len(data)),
              file=sys.stderr)
    if count != len(SECTION_ORDER):
        raise KmpError("expected %d sections, header says %d"
                       % (len(SECTION_ORDER), count))
    offsets = struct.unpack_from(">%dI" % count, data, 0x10)

    kmp = Kmp()
    kmp.version = version
    for index, section in enumerate(SECTION_ORDER):
        base = header_size + offsets[index]
        magic = data[base:base + 4].decode("ascii", "replace")
        if magic != section:
            raise KmpError("section %d: expected %r, found %r"
                           % (index, section, magic))
        n_entries, extra = struct.unpack_from(">HH", data, base + 4)
        cursor = base + 8
        spec = SCHEMA[section]

        if section == "POTI":
            for _ in range(n_entries):
                n_points, smooth, cyclic = struct.unpack_from(">HBB", data, cursor)
                cursor += 4
                route = {"smooth": smooth, "cyclic": cyclic, "points": []}
                for _ in range(n_points):
                    point = {}
                    for name, kind, _default_value in spec["fields"]:
                        point[name] = kind.unpack(data, cursor)
                        cursor += kind.size
                    route["points"].append(point)
                kmp.routes.append(route)
            continue

        if section == "CAME":
            kmp.opening_index = extra
        for _ in range(n_entries):
            entry = {}
            for name, kind, _default_value in spec["fields"]:
                entry[name] = kind.unpack(data, cursor)
                cursor += kind.size
            kmp.sections[section].append(entry)

    return kmp


# --------------------------------------------------------------------------
# validation
# --------------------------------------------------------------------------

def check(kmp: Kmp) -> tuple[list[str], list[str]]:
    errors, warnings = [], []

    def ref(section, entry_index, field, value, target, optional_none=None):
        if optional_none is not None and value == optional_none:
            return
        limit = kmp.count(target)
        if value >= limit:
            errors.append("%s[%d].%s = %d but there are %d %s entries"
                          % (section, entry_index, field, value, limit, target))

    if kmp.count("STGI") != 1:
        errors.append("STGI must hold exactly one entry, found %d" % kmp.count("STGI"))
    else:
        laps = kmp.sections["STGI"][0].get("lap_count", 3)
        if not 1 <= laps <= 9:
            errors.append("STGI lap_count = %d, must be 1..9" % laps)

    if kmp.count("KTPT") == 0:
        errors.append("KTPT is empty: the track has no start position")
    if kmp.count("JGPT") == 0:
        errors.append("JGPT is empty: nothing to respawn to")
    if kmp.count("CKPT") == 0:
        errors.append("CKPT is empty: laps can never be counted")
    if kmp.count("ENPT") == 0:
        warnings.append("ENPT is empty: CPU karts have no route to follow")
    if kmp.count("ITPT") == 0:
        warnings.append("ITPT is empty: red and blue shells have no route")
    if kmp.count("CAME") == 0:
        warnings.append("CAME is empty: the opening pan and replays will break")
    elif kmp.opening_index >= kmp.count("CAME"):
        errors.append("CAME opening_index = %d but there are %d cameras"
                      % (kmp.opening_index, kmp.count("CAME")))

    # group sections must cover their point section exactly once, in order
    for group_section, point_section in GROUPED.items():
        groups = kmp.sections[group_section]
        n_points = kmp.count(point_section)
        if n_points and not groups:
            errors.append("%s is empty but %s holds %d points"
                          % (group_section, point_section, n_points))
        covered = [0] * n_points
        for i, group in enumerate(groups):
            start = group.get("start", 0)
            length = group.get("length", 0)
            if length == 0:
                errors.append("%s[%d] has length 0" % (group_section, i))
            if start + length > n_points:
                errors.append("%s[%d] covers %s %d..%d but only %d points exist"
                              % (group_section, i, point_section, start,
                                 start + length - 1, n_points))
                continue
            for p in range(start, start + length):
                covered[p] += 1
            for field in ("prev", "next"):
                for link in group.get(field, []):
                    if link != NONE8 and link >= len(groups):
                        errors.append("%s[%d].%s references group %d of %d"
                                      % (group_section, i, field, link, len(groups)))
            if all(l == NONE8 for l in group.get("next", [])):
                warnings.append("%s[%d] has no next group: the route dead-ends"
                                % (group_section, i))
        for p, times in enumerate(covered):
            if times == 0:
                warnings.append("%s[%d] belongs to no %s group"
                                % (point_section, p, group_section))
            elif times > 1:
                errors.append("%s[%d] belongs to %d %s groups"
                              % (point_section, p, times, group_section))

    # checkpoints
    lap_triggers = [i for i, c in enumerate(kmp.sections["CKPT"])
                    if c.get("type", NONE8) == 0]
    if kmp.count("CKPT"):
        if not lap_triggers:
            errors.append("no checkpoint has type 0: laps will never be counted")
        elif lap_triggers != [0]:
            warnings.append("the lap trigger (type 0) is checkpoint %s, "
                            "conventionally it is checkpoint 0" % lap_triggers)
    key_types = [c.get("type", NONE8) for c in kmp.sections["CKPT"]
                 if c.get("type", NONE8) != NONE8]
    if key_types != sorted(key_types) or len(set(key_types)) != len(key_types):
        errors.append("checkpoint types must be unique and ascending, got %s" % key_types)
    for i, ckpt in enumerate(kmp.sections["CKPT"]):
        ref("CKPT", i, "respawn", ckpt.get("respawn", 0), "JGPT")
        ref("CKPT", i, "prev", ckpt.get("prev", NONE8), "CKPT", NONE8)
        ref("CKPT", i, "next", ckpt.get("next", NONE8), "CKPT", NONE8)
        if ckpt.get("left") == ckpt.get("right"):
            errors.append("CKPT[%d] has zero width (left == right)" % i)

    for i, gobj in enumerate(kmp.sections["GOBJ"]):
        if gobj.get("id", 0) == 0:
            errors.append("GOBJ[%d] has object id 0, which is not a valid object" % i)
        ref("GOBJ", i, "route", gobj.get("route", NONE16), "POTI", NONE16)
        if gobj.get("presence", 0x3F) == 0:
            warnings.append("GOBJ[%d] has presence 0: it never appears" % i)

    for i, area in enumerate(kmp.sections["AREA"]):
        if area.get("type", 0) == 0:
            ref("AREA", i, "camera", area.get("camera", NONE8), "CAME", NONE8)
        ref("AREA", i, "route", area.get("route", NONE8), "POTI", NONE8)
        ref("AREA", i, "enemy_point", area.get("enemy_point", NONE8), "ENPT", NONE8)

    for i, came in enumerate(kmp.sections["CAME"]):
        ref("CAME", i, "next", came.get("next", NONE8), "CAME", NONE8)
        ref("CAME", i, "route", came.get("route", NONE8), "POTI", NONE8)

    for i, route in enumerate(kmp.routes):
        if not route["points"]:
            errors.append("POTI route %d holds no points" % i)

    return errors, warnings


# --------------------------------------------------------------------------
# cli
# --------------------------------------------------------------------------

def _print_schema():
    print("KMP sections, in binary order (entry sizes in bytes):\n")
    for section in SECTION_ORDER:
        spec = SCHEMA[section]
        print("[%s]  %d bytes/entry - %s" % (section, entry_size(section), spec["doc"]))
        if section == "POTI":
            for name, kind, default in spec["route_fields"]:
                print("    route.%-12s %-28s default %s"
                      % (name, kind.doc, kind.to_text(default)))
        for name, kind, default in spec["fields"]:
            try:
                shown = kind.to_text(_default(section, name, kind, default))
            except KmpError:
                shown = "required"
            print("    %-18s %-28s default %s" % (name, kind.doc, shown))
        print()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("encode", help="text KMP -> binary course.kmp")
    p.add_argument("input")
    p.add_argument("-o", "--output", required=True)
    p.add_argument("--no-check", action="store_true",
                   help="skip validation (not recommended)")

    p = sub.add_parser("decode", help="binary course.kmp -> text KMP")
    p.add_argument("input")
    p.add_argument("-o", "--output", help="defaults to stdout")

    p = sub.add_parser("check", help="validate a text or binary KMP")
    p.add_argument("input")

    sub.add_parser("schema", help="print the section and field reference")

    args = parser.parse_args(argv)

    if args.command == "schema":
        _print_schema()
        return 0

    def load(path):
        with open(path, "rb") as fh:
            blob = fh.read()
        if blob[:4] == MAGIC:
            return decode(blob)
        return parse_text(blob.decode("utf-8"), path)

    try:
        if args.command == "decode":
            kmp = decode(open(args.input, "rb").read())
            text = to_text(kmp)
            if args.output:
                with open(args.output, "w") as fh:
                    fh.write(text)
                print("wrote %s" % args.output)
            else:
                sys.stdout.write(text)
            return 0

        kmp = load(args.input)
        errors, warnings = check(kmp)
        for w in warnings:
            print("warning: %s" % w, file=sys.stderr)
        for e in errors:
            print("error: %s" % e, file=sys.stderr)

        if args.command == "check":
            print("%s: %d error(s), %d warning(s)"
                  % (args.input, len(errors), len(warnings)))
            return 1 if errors else 0

        if errors and not args.no_check:
            print("refusing to write %s while errors remain (--no-check overrides)"
                  % args.output, file=sys.stderr)
            return 1
        blob = encode(kmp)
        with open(args.output, "wb") as fh:
            fh.write(blob)
        print("wrote %s (%d bytes)" % (args.output, len(blob)))
        return 0

    except KmpError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
