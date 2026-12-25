#!/usr/bin/env python3
"""
Zouna engine patcher - Windows versions of these games:
  Asobo Studio:       Ratatouille, WALL-E, (Disney-Pixar) Up, Garfield 2, CT Special Forces: Nemesis Strike,
                      The Mummy: The Animated Series, Sitting Ducks
  Black Sheep Studio: Championsheep Rally, The Ugly Duckling and Me, Noddy Taxi
                      (their own branch of the engine, so some features differ or don't exist there)

It only changes bytes that are already in the EXE: it adds no code of its own and leaves no mark.

OPTIONS (pick one or several)
    timingfix Steady game speed and no inconsistent frame rate cap:
              - No 64 FPS cap (Ratatouille, WALL-E, Up, Garfield 2, CT Special Forces; the others never had
                it). The games wait "1 ms" in every frame, which Windows stretches to 15.6 ms (64 FPS)
                unless something in the game's process asked for a finer timer. Playing a video does that,
                so the cap comes and goes. Without the wait there is never a cap: use a frame rate
                limiter (graphics driver or RivaTuner), because physics can go wrong at high rates.
              - No speed-up at high frame rates or after many hours of playing (all Asobo games).
                Above 500 or 600 FPS, or when the game's clock has become coarse, a very short frame
                counted as too much time. It still helps to restart the game every few days.
              - The same speed at every launch (Mummy, Sitting Ducks, Black Sheep games): the CPU speed
                is measured for 3 seconds at start-up instead of 0.25. Start-up takes almost 3 s longer.
              - CT Special Forces: the game clock starts with the game instead of with Windows.
    windowed  Run in a window (Ratatouille, Garfield 2, CT Special Forces, Mummy, Sitting Ducks), without the
              right-click developer menu. Ratatouille, WALL-E, Up, Garfield 2 and CT Special Forces get
              the gray, key-controlled developer menu instead. It stays hidden until you run
              'EnablePopupMenu 1' (short: epm 1) from User.tsc; Up also needs 'EnableDebugViewport'.
              WALL-E and Up keep their own -W switch for the window. The Black Sheep games are not
              changed (startup script / Alt+Enter; they have neither menu).
              Together with debug, the right-click menu stays instead (Up then has both menus).
    debug     Developer features:
              - the console window (all games), in the Asobo games with working tab pages
              - the right-click developer menu, also in full screen (Asobo games)
              - WALL-E, Up: the hidden cheat button codes, if this EXE has them locked
                (they still need 'EnableDebugTools' in User.tsc)
              - Black Sheep games: plain-text .tsc scripts load too (before the ciphered .csc)
    all       all three (the default: the same as just pressing Enter)

EASY WAY (Windows)
    Drag the game's EXE onto this file. It asks which options you want (Enter = all).

COMMAND LINE
    python zouna_debug_patcher.py "C:\\Games\\WALL-E\\WALL-E.exe"                     ask, then patch
    python zouna_debug_patcher.py "...\\WALL-E.exe" -f windowed,debug                 only these options
    python zouna_debug_patcher.py "...\\WALL-E.exe" -f all --check                    show the changes, write nothing
    python zouna_debug_patcher.py "...\\WALL-E.exe" --restore                         undo
    python zouna_debug_patcher.py "...\\WALL-E.exe" -f debug -o patched.exe           write a separate file

ALREADY POSSIBLE WITHOUT A PATCH
    User.tsc (Asobo games, one command per line, next to the EXE): EnableDebugTools (button codes),
    EnablePopupMenu 1 (gray menu; needs 'windowed' without 'debug', except in Up),
    EnableDebugViewport (Up), EnableL2R2, DisableIngameConsole, DisplayFPS.
    WALL-E and Up: -W on the command line for a window. Black Sheep games: startup script or Alt+Enter.

The original is kept next to the EXE as <name>.exe.original. Running the patcher again always starts
from that original, so you can change your mind about the options at any time.

Needs Python 3.8 or newer. No other packages.
"""
import argparse
import os
import re
import struct
import sys

BACKUP_SUFFIX = ".original"
OPTIONS = ["timingfix", "windowed", "debug"]

OLD_ASOBO = ("The Mummy: The Animated Series", "Sitting Ducks")
BLACK_SHEEP = ("Championsheep Rally", "The Ugly Duckling and Me", "Noddy Taxi")

# How each game is recognised: a text that only its EXE contains.
SIGNS = [
    (b"RATATOUILLE_RT07", "Ratatouille"), (b"Ratatouille_Pack_External", "Ratatouille"),
    (b"Disney/Pixar WALL-E", "WALL-E"), (b"Disney/Pixar UP", "Up"),
    (b"Asobo Studio\\GARFIELD", "Garfield 2"), (b"CTFGameMgr_C", "CT Special Forces: Nemesis Strike"),
    (b"Asobo Studio\\The Mummy", "The Mummy: The Animated Series"), (b"DuckGameMgr_Z", "Sitting Ducks"),
    (b"CHAMPIONSHEEP", "Championsheep Rally"), (b"BREAKER_UGLYHAPPY", "The Ugly Duckling and Me"),
    (b"NODDY_FX_MINIGAME_MAP", "Noddy Taxi"),
]


class PatchError(Exception):
    """A problem we can explain to the user."""


# --------------------------------------------------------------------------- small PE (EXE) reader

class Exe:
    def __init__(self, data):
        self.d = bytearray(data)
        if self.d[:2] != b"MZ":
            raise PatchError("this is not a Windows EXE file. (The .x86 and .ppc files are the Mac versions; "
                             "this patcher only handles the Windows ones.)")
        self.pe = self._u32(0x3C)
        if self.d[self.pe:self.pe + 4] != b"PE\0\0" or self._u16(self.pe + 4) != 0x14C:
            raise PatchError("this is not a 32-bit Windows program.")
        count = self._u16(self.pe + 6)
        self.opt = self.pe + 24
        self.base = self._u32(self.opt + 28)
        self.sections = []
        table = self.opt + self._u16(self.pe + 20)
        for i in range(count):
            h = table + 40 * i
            vsize, va, rsize, raw = struct.unpack_from("<4I", self.d, h + 8)
            self.sections.append(dict(name=bytes(self.d[h:h + 8]).rstrip(b"\0"), vsize=vsize, va=va,
                                      rsize=rsize, raw=raw))
        self.text = next((s for s in self.sections if s["name"] == b".text"), None)
        self.rdata = next((s for s in self.sections if s["name"] == b".rdata"), None)
        if not self.text or not self.rdata:
            raise PatchError("the EXE has an unusual layout - it may be packed or copy-protected.")

    def _u16(self, o):
        return struct.unpack_from("<H", self.d, o)[0]

    def _u32(self, o):
        return struct.unpack_from("<I", self.d, o)[0]

    def off(self, va):
        rva = va - self.base
        for s in self.sections:
            if s["va"] <= rva < s["va"] + s["rsize"]:
                return rva - s["va"] + s["raw"]
        raise PatchError("internal: address 0x%X is outside the file" % va)

    def in_text(self, va):
        return 0 <= va - self.base - self.text["va"] < self.text["rsize"]

    def va(self, off):
        for s in self.sections:
            if s["raw"] <= off < s["raw"] + s["rsize"]:
                return off - s["raw"] + s["va"] + self.base
        raise PatchError("internal: offset 0x%X is outside the sections" % off)

    def resource(self, rtype, rid):
        """File offset and size of the first language version of a numbered resource, or None."""
        rva = self._u32(self.opt + 96 + 16)
        if not rva:
            return None
        root = self.off(self.base + rva)

        def child(table, wanted):
            named, ids = struct.unpack_from("<HH", self.d, table + 12)
            for i in range(named + ids):
                name, target = struct.unpack_from("<II", self.d, table + 16 + 8 * i)
                if wanted is None or (not name & 0x80000000 and name == wanted):
                    return target
            return None

        t = child(root, rtype)
        t = t is not None and t & 0x80000000 and child(root + (t & 0x7FFFFFFF), rid)
        t = t and t & 0x80000000 and child(root + (t & 0x7FFFFFFF), None)
        if not t or t & 0x80000000:
            return None
        data_rva, size = struct.unpack_from("<II", self.d, root + t)
        return self.off(self.base + data_rva), size

    def number(self, fmt, va):
        return struct.unpack_from(fmt, self.d, self.off(va))[0]

    def is_number(self, fmt, va, value):
        try:
            return abs(self.number(fmt, va) - value) < 1e-7
        except (PatchError, struct.error):
            return False

    def constant(self, fmt, value, what):
        """Address of a read-only constant (e.g. the double 3.0) that the game's own code already uses."""
        s, size = self.rdata, struct.calcsize(fmt)
        packed = struct.pack(fmt, value)
        text = bytes(self.d[self.text["raw"]:self.text["raw"] + self.text["rsize"]])
        pos = self.d.find(packed, s["raw"], s["raw"] + s["rsize"])
        while pos >= 0:
            va = self.va(pos)
            if va % size == 0 and struct.pack("<I", va) in text:
                return va
            pos = self.d.find(packed, pos + 1, s["raw"] + s["rsize"])
        raise PatchError("could not find the constant %s for '%s'." % (value, what))


def pattern(text):
    """'8B ?? (?? ??) [6A 00|50]' -> regex. ?? is any byte, brackets capture, [a|b] is either."""
    out = b""
    for tok in re.findall(r"\(|\)|\[|\]|\||\?\?|[0-9A-F]{2}", text):
        out += {"(": b"(", ")": b")", "[": b"(?:", "]": b")", "|": b"|", "??": b"."}.get(tok) \
            or re.escape(bytes.fromhex(tok))
    return re.compile(out, re.S)


def find(exe, what, *texts, expect=(1,), start=None, end=None):
    """Find a byte signature in the program code. Must match exactly the expected number of times."""
    s = exe.text
    lo = s["raw"] if start is None else start
    hi = s["raw"] + s["rsize"] if end is None else end
    hits = []
    for t in texts:
        hits += list(pattern(t).finditer(exe.d, lo, hi))
    if len(hits) not in expect:
        raise PatchError("could not find the code for '%s' (%d matches). This EXE is a version the patcher "
                         "does not know, or it is already modified or copy-protected." % (what, len(hits)))
    return hits


def u32(b):
    return struct.unpack("<I", b)[0]


# --------------------------------------------------------------------------- the patches
# Every patch changes bytes in place. Nothing is added to the EXE.

class Patcher:
    def __init__(self, exe, game):
        self.exe = exe
        self.game = game
        self.log = []
        self.notes = []

    def write(self, off, new, why):
        old = bytes(self.exe.d[off:off + len(new)])
        if old != new:
            self.exe.d[off:off + len(new)] = new
            self.log.append((off, old, bytes(new), why))

    def note(self, option, text):
        self.notes.append("%s: %s" % (option, text))

    # ---- timingfix --------------------------------------------------------------------------
    def timingfix(self):
        if self.game in OLD_ASOBO + BLACK_SHEEP:
            self._cpu_speed()
        else:
            self._no_frame_wait()
        if self.game == "CT Special Forces: Nemesis Strike":
            # The game clock uses timer mode 4 (time since Windows started); mode 5 is the same
            # counter measured from the game's start-up.
            m = find(self.exe, "game clock", "6A (04) E8 ?? ?? ?? ?? 59 C3 90 90 90 90 90 90 90 E9 EB FF FF FF")[0]
            self.write(m.start(1), b"\x05", "timingfix: game clock counts from game start (timer mode 5)")
        if self.game not in BLACK_SHEEP:      # these take the time from exact 64-bit cycle counts
            self._short_frames()

    # Mummy, Sitting Ducks, Black Sheep games: start-up waits until GetTickCount has gone up by 250 and
    # counts the CPU cycles. The tick count moves in steps of 15.6 ms, so that is up to 7% off. Wait 3000.
    def _cpu_speed(self):
        if self.game in OLD_ASOBO:
            # seconds per cycle = 0.25 / cycles: divide 3.0 instead
            m = find(self.exe, "CPU speed measurement",
                     "81 C6 (FA 00 00 00) FF D7 3B C6 72 FA 8D 44 24 ?? 50 E8 ?? ?? ?? ?? DF 6C 24 ?? 83 C4 04 "
                     "DC 3D (?? ?? ?? ??)")[0]
            factor, new = m.start(2), self.exe.constant("<d", 3.0, "CPU speed measurement")
            why = "timingfix: ... and divide 3.0 s by the cycles"
        else:
            # cycles per second = cycles (in units of 65536) * 65536 * 4.0: multiply by 1/3 instead of 4.0
            m = find(self.exe, "CPU speed measurement", "81 C6 (FA 00 00 00) FF D7 3B C6 72 FA 0F 31")[0]
            four = [x for x in pattern("D8 0D (?? ?? ?? ??)").finditer(self.exe.d, m.end(), m.end() + 0x60)
                    if self.exe.number("<f", u32(x.group(1))) == 4.0]
            if not four:
                raise PatchError("could not find the code for 'CPU speed measurement'.")
            factor, new = four[0].start(1), self.exe.constant("<f", 1 / 3, "CPU speed measurement")
            why = "timingfix: ... and multiply by 1/3 instead of 4"
        self.write(m.start(1), struct.pack("<I", 3000), "timingfix: measure the CPU speed for 3000 ms")
        self.write(factor, struct.pack("<I", new), why)

    # The message loop starts with Sleep(1) in every frame. That lasts one Windows timer step: 15.6 ms
    # (64 FPS), or 1 ms while something in the process has asked for it with timeBeginPeriod(1), as the
    # Bink video DLL and DirectShow do. Sleep(0) only gives way to other threads that are ready to run.
    # In the background the loop still does its own Sleep(100) (the 6A 64 part; both must call the same
    # function), so an inactive game doesn't take a whole CPU core.
    def _no_frame_wait(self):
        m = find(self.exe, "frame wait",
                 "83 EC 1C 53 55 56 57 6A (01) FF 15 (?? ?? ?? ??)",                       # Ratatouille, WALL-E, Up
                 "90 90 90 90 90 90 6A (01) FF 15 (?? ?? ?? ??) E9 43 FF FF FF")[0]        # Garfield 2, CTSF
        find(self.exe, "frame wait", "74 08 6A 64 FF 15 " + m.group(2).hex(" ").upper(),
             start=m.start() - 0x80, end=m.end() + 0xC0)
        self.write(m.start(1), b"\x00", "timingfix: no 64 FPS cap (Sleep(1) -> Sleep(0) in every frame)")
        self.note("timingfix", "the frame rate has no cap now; use a frame rate limiter")

    # A frame shorter than 1/600 s (1/500 s in PAL mode) counts as 1/600 s; in Sitting Ducks only a frame
    # of 0 s is replaced, by 1/60 s. So the game runs too fast above that frame rate, and also once its
    # clock (24 bits of precision) has become so coarse that many frames seem to take 0 s. The limit
    # becomes 0.0001 s, a constant every one of these games already has. Longer frames are not affected.
    def _short_frames(self):
        e, g, what = self.exe, self.game, "shortest frame"
        if g == "Sitting Ducks":
            m = find(e, what, "D8 15 ?? ?? ?? ?? DF E0 F6 C4 41 74 08 DD D8 D9 05 (?? ?? ?? ??) "
                              "8B 44 24 04 89 86 B0 03 00 00 5E 59 C3")[0]
            self._shortest([(m.start(1), "<f")], "1/60 s for a frame of 0 s")
            return
        flags = re.search(rb"PATCH_FLAGS_([pP])_", e.d)       # Ratatouille, WALL-E, Up: P = PAL mode
        pal = flags.group(1) == b"P" if flags else g in ("Garfield 2", "The Mummy: The Animated Series")
        if flags and pal:
            self.note("timingfix", "this is a PAL version, which the patcher doesn't know: the speed-up at "
                                   "high frame rates stays")
            return
        limit = 1 / 500 if pal else 1 / 600
        places = []
        if g in ("WALL-E", "Up"):             # the same check twice: in the main loop and in a function
            for m in find(e, what, "D9 05 (?? ?? ?? ??) EB [BE|C0|EA]", expect=range(2, 100)):
                if e.is_number("<f", u32(m.group(1)), limit):
                    places.append((m.start(1), "<f"))
        else:                                 # compare with the limit, then load it
            for m in find(e, what, "D8 1D (?? ?? ?? ??) DF E0 F6 C4 41 [74|7A] ?? D9 05 (?? ?? ?? ??)",
                          "DC 15 (?? ?? ?? ??) DF E0 F6 C4 41 7A 14 DD D8 D9 05 (?? ?? ?? ??)", expect=range(1, 100)):
                first = "<d" if m.group(0)[0] == 0xDC else "<f"
                if e.is_number(first, u32(m.group(1)), limit) and e.is_number("<f", u32(m.group(2)), limit):
                    places += [(m.start(1), first), (m.start(2), "<f")]
        if len(places) != 2:
            raise PatchError("could not find the code for '%s' (%d matches)." % (what, len(places)))
        self._shortest(places, "1/%d s" % round(1 / limit))

    def _shortest(self, places, old):
        tiny = struct.unpack("<f", struct.pack("<f", 0.0001))[0]      # the games' doubles are rounded like this
        for off, fmt in places:
            self.write(off, struct.pack("<I", self.exe.constant(fmt, tiny, "shortest frame")),
                       "timingfix: shortest frame 0.0001 s instead of " + old)

    # ---- windowed ---------------------------------------------------------------------------
    # The Direct3D setup ORs 1 ("full screen") into the option flags and sets params.Windowed = FALSE.
    # One byte each: the OR gets a register that adds nothing, and the store gets one that holds 1.
    # Both are needed: with the flag still set, the game hides the mouse pointer and misplaces the mouse.
    def windowed(self):
        g = self.game
        if g in BLACK_SHEEP:
            self.note("windowed", "not changed - use the startup script or Alt+Enter")
            return
        if g in ("WALL-E", "Up"):
            self.note("windowed", "start the game with -W for a window" +
                      ("" if "debug" in self.chosen else "; this option only changes the developer menu"))
        else:
            self._window()
        if "debug" in self.chosen:            # debug wants the right-click menu, and wins
            if g not in OLD_ASOBO + ("Up",):
                self.note("windowed", "debug keeps the right-click menu; for the gray menu, choose "
                                      "windowed without debug")
        elif g in OLD_ASOBO:                  # these have no gray menu
            self._rightclick_off()
        else:
            self._graymenu()
            self.note("windowed", "to use the gray menu, put 'EnablePopupMenu 1'%s in User.tsc"
                      % (" and 'EnableDebugViewport'" if g == "Up" else ""))

    def _window(self):
        c7 = "C7 [85|87] ?? ?? 00 00 00 00 00 80 "
        variants = [
            # Ratatouille US/UK: or [flags], eax -> ecx (0); Windowed = edx (the device type, 1 = hardware)
            (0x0D, 0x10, c7 + "09 (05) ?? ?? ?? ?? 8B 95 ?? ?? 00 00 8B 85 ?? ?? 00 00 52 8B 54 24 ?? 52 "
                              "89 (8D) ?? ?? 00 00 89 0E"),
            # Ratatouille RU: or esi, eax -> esi; Windowed = edx (the device type, 1 = hardware)
            (0xF6, 0x10, c7 + "8B 35 ?? ?? ?? ?? 83 C4 04 0B (F0) 89 35 ?? ?? ?? ?? 8B 85 ?? ?? 00 00 "
                              "8D B5 ?? ?? 00 00 56 57 52 8B 95 ?? ?? 00 00 52 8B 54 24 ?? 52 53 "
                              "89 (8D) ?? ?? 00 00 89 0E"),
            # Garfield 2: or esi, edx -> esi; Windowed = edx (1)
            (0xF6, 0x10, c7 + "8B 35 ?? ?? ?? ?? 83 C4 04 0B (F2) 89 35 ?? ?? ?? ?? 8D B5 ?? ?? 00 00 56 50 "
                              "8B 85 ?? ?? 00 00 53 50 8B 44 24 ?? 50 89 (8D) ?? ?? 00 00"),
            # Sitting Ducks, The Mummy, CT Special Forces: or ecx, eax -> ecx; Windowed = eax (1)
            (0xC9, 0x00, c7 + "8B 0D ?? ?? ?? ?? 83 C4 ?? 0B (C8) [89 5C 24 14|C7 44 24 1C 47 00 00 00|] "
                              "89 0D ?? ?? ?? ?? 89 (9F|BD|9D) ?? ?? 00 00"),
        ]
        for no_flag, reg, text in variants:
            hits = find(self.exe, "windowed mode", text, expect=(0, 1))
            if hits:
                m = hits[0]
                self.write(m.start(1), bytes([no_flag]), "windowed: don't set the full screen option")
                self.write(m.start(2), bytes([m.group(2)[0] & 0xC7 | reg]), "windowed: Direct3D Windowed = TRUE")
                return
        raise PatchError("could not find the code for 'windowed mode'. This EXE is a version the patcher "
                         "does not know, or it is already modified or copy-protected.")

    # ---- the developer menus (Asobo games) ----------------------------------------------------
    # The right-click handler starts with "if (full screen) return".
    def _rightclick_code(self):
        if self.game == "Up":
            # Groups: distance of the full-screen jump, the "right button not pressed" jump.
            return find(self.exe, "right-click menu",
                        "83 E0 01 33 C9 0B C1 75 (??) A1 ?? ?? ?? ?? 38 48 1D (74) ??")[0]
        return find(self.exe, "right-click menu",
                    "F6 05 ?? ?? ?? ?? 01 57 8B F9 (75) (??) A1 ?? ?? ?? ?? 80 78 1D 00 74",   # Ratatouille, WALL-E
                    "A8 01 57 8B F9 (75) (??) A1 ?? ?? ?? ?? 8A 48 1D 84 C9 74",              # Garfield 2, CTSF
                    "F6 05 ?? ?? ?? ?? 01 (75) (??) 81 7C 24 04 05 02 00 00 75")[0]            # Mummy, Sitting Ducks

    # debug: the full-screen jump goes to the next instruction, so the menu opens in full screen too.
    def _rightclick_always(self):
        m = self._rightclick_code()
        self.write(m.start(1 if self.game == "Up" else 2), b"\x00", "debug: right-click menu also in full screen")

    # Mummy, Sitting Ducks: the full-screen jump is always taken, so the menu never opens.
    def _rightclick_off(self):
        self.write(self._rightclick_code().start(1), b"\xEB", "windowed: no right-click menu")

    # The console owns a PopupMenu_Z: the gray menu, drawn by the engine and driven by keys. Right
    # after building it, the Windows console turns it into WinPopupMenu_Z (the right-click menu) by
    # storing that class's function table. Storing PopupMenu_Z's own table there instead gives the
    # gray menu and no right-click menu. It still does nothing until EnablePopupMenu is run.
    def _graymenu(self):
        e = self.exe
        rc = self._rightclick_code()
        if self.game == "Up":
            # In a window, Up's right-click handler runs the gray menu itself whenever the right button
            # is up. Make it do that when the button is pressed too.
            self.write(rc.start(2), b"\xEB", "windowed: gray menu instead of the right-click menu")
            return
        found = []
        for m in find(e, "gray developer menu", "E8 (?? ?? ?? ??) C7 [06|07] (?? ?? ?? ??) 8B [CE|CF] EB 02",
                      expect=range(1, 10)):
            ctor = e.va(m.start()) + 5 + struct.unpack("<i", m.group(1))[0]
            if not e.in_text(ctor):
                continue
            c = e.off(ctor)                                   # the constructor stores PopupMenu_Z's table
            v = re.search(rb"\xC7[\x00-\x07](....)", bytes(e.d[c:c + 0x60]), re.S)
            if not v:
                continue
            try:
                win = [e._u32(e.off(u32(m.group(2))) + 4 * i) for i in range(5)]
                gen = [e._u32(e.off(u32(v.group(1))) + 4 * i) for i in range(5)]
            except PatchError:
                continue
            for k in range(3):                                # k: update, k+1: draw, k+2: the same in both
                if not all(e.in_text(x) for x in (win[k], win[k + 1], gen[k], gen[k + 1])):
                    continue
                code = [bytes(e.d[e.off(x):e.off(x) + 0x18]) for x in (gen[k], gen[k + 1])]
                if (win[k] != gen[k] and win[k + 2] == gen[k + 2]
                        and all(b"\x00\x00\x10\x00" in x for x in code)      # both test the EnablePopupMenu bit
                        and 0 <= rc.start() - e.off(win[k]) < 0x10):          # and this is the right-click handler
                    found.append((m, v.group(1)))
        if len(found) != 1:
            raise PatchError("could not find the code for 'gray developer menu' (%d matches)." % len(found))
        m, table = found[0]
        self.write(m.start(2), table, "windowed: gray menu instead of the right-click menu")

    # ---- debug ------------------------------------------------------------------------------
    def debug(self):
        self._console()
        if self.game in BLACK_SHEEP:
            self._scripts()
            self.note("debug", "there is no right-click developer menu to switch on (Black Sheep Studio's own "
                               "branch of the engine doesn't open one)")
            return
        # In full screen the right-click menu is blocked. Not needed if 'windowed' forces a window;
        # WALL-E and Up still start in full screen unless they get -W.
        if "windowed" not in self.chosen or self.game in ("WALL-E", "Up"):
            self._rightclick_always()
        if self.game in ("WALL-E", "Up"):
            self._codes()

    # WALL-E and Up: CheckDebugCode gives up when letter 0x16 of the PATCH_FLAGS string is a
    # lower-case c. (The other lock, GameMgr->DebugTools, is switched on by EnableDebugTools.)
    def _codes(self):
        flags = list(re.finditer(rb"PATCH_FLAGS_[pP]_[dD]_[bB]_[lL]_[mM]_([cC])\0", self.exe.d))
        if len(flags) != 1:
            raise PatchError("could not find the PATCH_FLAGS string.")
        if flags[0].group(1) == b"C":
            self.note("debug", "the cheat button codes are already unlocked in this EXE (capital C)")
            return
        self.write(flags[0].start(1), b"C", "debug: cheat button codes unlocked (PATCH_FLAGS letter c -> C)")

    # Asobo games: the console is a dialog (resource 109) created at startup but never shown.
    # The "visible" style makes Windows show it when it is created. Right after creating it, the
    # game sets console flag 0x40 ("console window active"), which shows the tab pages and sends the
    # console text to the Message page; the set-flag function masks 0x40 off ("and eax, 0xFFFFFFBF"),
    # so the mask becomes 0xFFFFFFFF. The Mummy and Sitting Ducks do the same with flag 0x01.
    # Black Sheep games: GameFlag bit 0x80000 (set in the start value) stops the console window
    # being created at all and silences console printing. Clearing it there switches both on.
    def _console(self):
        if self.game in BLACK_SHEEP:
            self._gameflag_clear(0x80000, "console", "debug: console window (GameFlag start value without 0x80000)",
                                 "F7 05 %s 00 00 08 00")
            return
        e = self.exe
        m = find(e, "console tab pages",
                 "8B 44 24 04 83 E0 (BF) 09 81 ?? ?? 00 00 C2 04 00",
                 "8B 44 24 04 8B 91 (?? ?? 00 00) [83 E0|24] ([BF|FE]) 0B D0 89 91 (?? ?? 00 00) C2 04 00")[0]
        if m.lastindex == 3 and m.group(1) != m.group(3):
            raise PatchError("could not find the code for 'console tab pages'.")
        mask = 1 if m.lastindex == 1 else 2
        self.write(m.start(mask), b"\xFF", "debug: console tab pages and text (flag 0x%02X let through)"
                   % (~m.group(mask)[0] & 0xFF))
        res = e.resource(5, 109)
        if not res:
            raise PatchError("could not find the console window (dialog resource 109).")
        off, size = res
        tpl = bytes(e.d[off:off + size])
        if "Console".encode("utf-16le") + b"\0\0" not in tpl:
            raise PatchError("dialog resource 109 is not the console window.")
        style_at = off + (12 if tpl[:4] == b"\x01\x00\xFF\xFF" else 0)
        style = e._u32(style_at)
        self.write(style_at, struct.pack("<I", style | 0x10000000), "debug: console window shown (WS_VISIBLE)")

    # Black Sheep games: the script loaders try <name>.tsc as plain text unless GameFlag bit 0x40000
    # is set, and then <name>.csc (lines stored with every byte NOT-ed). Retail sets the bit in the
    # GameFlag start value, so only .csc files load.
    def _scripts(self):
        self._gameflag_clear(0x40000, "script loading", "debug: plain .tsc scripts (GameFlag start value "
                                                         "without 0x40000)", None)

    def _gameflag_clear(self, bit, what, why, test):
        e = self.exe
        found = []
        for x in find(e, "GameFlag", "C7 05 (?? ?? ?? ??) (?? ?? ?? 00) C3", expect=range(1, 50)):
            gf = x.group(1).hex(" ").upper()
            n = len(list(pattern("F7 05 %s 00 00 04 00" % gf).finditer(e.d))) + \
                len(list(pattern("A1 %s 83 C4 08 A9 00 00 04 00" % gf).finditer(e.d)))
            if n == 2:
                found.append(x)
        if len(found) != 1:
            raise PatchError("could not find the GameFlag start value (%d matches)." % len(found))
        x = found[0]
        if test and not list(pattern(test % x.group(1).hex(" ").upper()).finditer(e.d)):
            raise PatchError("could not find the code for '%s'." % what)
        value = u32(e.d[x.start(2):x.end(2)])        # current value: the other GameFlag patch may have run
        if value & bit:
            self.write(x.start(2), struct.pack("<I", value & ~bit), why)


def identify(data):
    for text, game in SIGNS:
        if text in data:
            return game
    raise PatchError("this does not look like one of the supported Zouna engine games.")


def patch(data, options, game=None):
    """Returns (patched bytes, log, notes). Raises PatchError and changes nothing if anything is off."""
    exe = Exe(data)
    game = game or identify(data)
    p = Patcher(exe, game)
    p.chosen = options
    for name in OPTIONS:
        if name in options:
            getattr(p, name)()
    return bytes(exe.d), p.log, p.notes


# --------------------------------------------------------------------------- files and user interface

def read(path):
    with open(path, "rb") as f:
        return f.read()


def write_safely(path, data):
    """Write to a temporary file first, so a crash can never leave half an EXE behind."""
    tmp = path + ".tmp"
    try:
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def parse_options(text):
    chosen = []
    for x in re.split(r"[,\s]+", (text.strip() or "all").lower()):
        if x not in ["all"] + OPTIONS:
            raise PatchError("unknown option: %s. Choose from: %s, all" % (x, ", ".join(OPTIONS)))
        for y in (OPTIONS if x == "all" else [x]):
            if y not in chosen:
                chosen.append(y)
    return chosen


def run(args):
    path = os.path.abspath(args.exe)
    if not os.path.isfile(path):
        raise PatchError("file not found: %s" % path)
    backup = path + BACKUP_SUFFIX
    have_backup = os.path.isfile(backup)
    if args.restore:
        if not have_backup:
            raise PatchError("there is no %s next to the EXE, so there is nothing to undo." % os.path.basename(backup))
        write_safely(path, read(backup))
        os.remove(backup)
        print("Restored the original EXE.")
        return

    current = read(path)
    if have_backup and read(backup) != current:
        # The patcher leaves no mark in the EXE: a different saved original means it was patched.
        print("Already patched - starting again from the saved original.")
        source = read(backup)
    else:
        source = current
    Exe(source)                     # complains early about Mac files and the like
    game = identify(source)
    print("Game:    " + game)
    if args.options is None:
        if sys.stdin and sys.stdin.isatty():
            args.options = input("Options (%s; several with commas; Enter = all): " % ", ".join(OPTIONS))
        else:
            args.options = "all"
    options = parse_options(args.options)
    print("Options: " + ", ".join(options))

    result, log, notes = patch(source, options, game)
    for n in notes:
        print("  Note - " + n)
    if not log:
        if source is not current and not (args.check or args.output):
            write_safely(path, source)
            os.remove(backup)
            print("\nNothing to patch for these options, so the original EXE is back in place.")
        else:
            print("\nNothing to change.")
        return
    print("Changes:")
    for off, old, new, why in log:
        print("  0x%06X  %-12s -> %-12s %s" % (off, old.hex(" "), new.hex(" "), why))

    if args.check:
        print("\nCheck only: everything was found, nothing was written.")
        return
    if args.output:
        out = os.path.abspath(args.output)
        if out in (path, backup):
            raise PatchError("the output must be a different file from the game's EXE and its backup.")
        write_safely(out, result)
        print("\nWrote " + out)
        return
    if source is current and not have_backup:
        write_safely(backup, current)
    write_safely(path, result)
    print("\nDone. The original is saved as " + os.path.basename(backup))


def main():
    ap = argparse.ArgumentParser(description="Patch Zouna engine games (Windows).")
    ap.add_argument("exe", nargs="?", help="the game's EXE")
    ap.add_argument("-f", "--options", "--features", dest="options",
                    help="comma separated: timingfix, windowed, debug, or all (asked if left out)")
    ap.add_argument("-o", "--output", help="write the patched EXE here instead of replacing it")
    ap.add_argument("--check", action="store_true", help="show what would change, write nothing")
    ap.add_argument("--restore", action="store_true", help="put the original EXE back")
    args = ap.parse_args()
    code = 0
    try:
        if not args.exe:
            if not (sys.stdin and sys.stdin.isatty()):
                ap.error("give the path of the game's EXE")
            args.exe = input("Path of the game's EXE (you can drag it into this window): ").strip().strip('"')
        run(args)
    except PatchError as err:
        print("\nNot patched: %s" % err)
        code = 1
    except PermissionError:
        print("\nNot patched: Windows did not allow writing there. Close the game, then either run this from an "
              "administrator Command Prompt or copy the game out of Program Files.")
        code = 1
    return code


if __name__ == "__main__":
    sys.exit(main())
