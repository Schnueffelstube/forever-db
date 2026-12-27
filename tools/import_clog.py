#!/usr/bin/env python3
"""Creature positions out of the game's own combat log (WoWCombatLog*.txt with Advanced Combat Logging on).

WoW Forever tells addons no position inside dungeons, but its combat log has the x, y of whoever a line is about, creatures
too, in the world's own coordinates (checked 2026-12-27: Ragefire Chasm, half of 180 creatures within 4 yd of a known spawn).
For every creature: the first place the log has it at. That is where it was seen, not where it spawns: a pulled one can stand
some yards off, one that walks is wherever it was met. The log has no height, so there is none here.

Left out: whatever a player controls, and whatever somebody brought along or called (the log names an owner). Nothing about
players is read into the result: no names, no GUIDs, no times.

  python tools/import_clog.py <log or folder> ... --out recorded/dbc-owner-clog.DBCollectorData.json

Read all logs in one go (the same folder again is fine): "times" is the most one reading found at that spot, so at least that often.

adds to the file: {"clog": {"<npc>": {"<map>": {"x,y": times seen there}}}}, the table players' uploads can bring too."""
import argparse, glob, json, os, re, sys

QUOTED = re.compile(r'"[^"]*"')
EVENTS = ("SWING", "SPELL", "RANGE")
NPC, BY_NPC, BY_PLAYER = 0x800, 0x200, 0x100          # unit flags: an NPC, controlled by the game, controlled by a player


def read(lines):
    """-> {creature GUID: (map, npc, x, y)}, the first position of each"""
    first, flags, out, adv, build = {}, {}, set(), False, ""
    for ln in lines:
        _, _, body = ln.partition("  ")
        ev, _, rest = body.partition(",")
        if ev == "COMBAT_LOG_VERSION":
            f = rest.strip().split(",")
            adv = "ADVANCED_LOG_ENABLED" in f and f[f.index("ADVANCED_LOG_ENABLED") + 1:][:1] == ["1"]
            build = (f[f.index("BUILD_VERSION") + 1:] or [""])[0] if "BUILD_VERSION" in f else ""
            continue
        if not adv or ev[:5] not in EVENTS or "Creature-" not in rest or not re.match(r"1\.[6-9]\d\.", build):
            continue                                   # (only WoW Forever's own logs: 1.60 and later)
        f = QUOTED.sub("", rest.rstrip("\r\n")).split(",")
        k = 8 if ev.startswith("SWING") else 11       # who did it, to whom (4 each), the spell (3), then the unit's details
        if len(f) < k + 18:
            continue
        for g, fl in ((f[0], f[2]), (f[4], f[6])):
            if g.startswith("Creature-") and g not in flags:
                try:
                    flags[g] = int(fl, 16)
                except ValueError:
                    pass
        g = f[k]
        if not g.startswith("Creature-") or g in first or g in out:
            continue
        if f[k + 1].strip("0"):                       # somebody's: a pet, a totem, called in the fight
            out.add(g)
            continue
        p = g.split("-")
        try:
            row = (int(p[3]), int(p[5]), round(float(f[k + 14]), 1), round(float(f[k + 15]), 1))
        except (ValueError, IndexError):
            continue
        if (row[2] or row[3]) and abs(row[2]) < 17100 and abs(row[3]) < 17100:
            first[g] = row
    return {g: r for g, r in first.items() if g in flags and flags[g] & NPC and flags[g] & BY_NPC and not flags[g] & BY_PLAYER}


def table(seen):
    out = {}
    for m, npc, x, y in seen.values():
        e = out.setdefault(str(npc), {}).setdefault(str(m), {})
        k = "%g,%g" % (x, y)
        e[k] = e.get(k, 0) + 1
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("logs", nargs="+")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    files = []
    for p in a.logs:
        files += sorted(glob.glob(os.path.join(p, "**", "*WoWCombatLog*.txt"), recursive=True)) if os.path.isdir(p) else [p]
    seen = {}
    for p in files:
        with open(p, encoding="utf-8", errors="replace") as f:
            for g, r in read(f).items():
                seen.setdefault(g, r)                 # (a log and its archived copy hold the same creatures)
    new = table(seen)
    old = {}
    if os.path.exists(a.out):
        with open(a.out, encoding="utf-8") as f:
            old = json.load(f)
    clog = old.setdefault("clog", {})
    for npc, maps in new.items():
        for m, spots in maps.items():
            e = clog.setdefault(npc, {}).setdefault(m, {})
            for k, n in spots.items():
                e[k] = max(e.get(k, 0), n)            # (the same log read twice adds nothing)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(old, f, separators=(",", ":"), ensure_ascii=False, sort_keys=True)
    print("combat logs: %d files, %d creatures of %d kinds on %d maps" % (len(files), len(seen), len(new), len({m for v in new.values() for m in v})))


if __name__ == "__main__":
    sys.exit(main())
