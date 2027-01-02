#!/usr/bin/env python3
r"""
Zouna engine patcher for the Windows versions of these games:
  Asobo:        Ratatouille, WALL-E, Up, Garfield 2, CT Special Forces: Nemesis Strike,
                The Mummy: The Animated Series, Sitting Ducks
  Black Sheep:  Championsheep Rally, The Ugly Duckling and Me, Noddy Taxi, The Magic Roundabout
  64-bit Asobo: Rush: A Disney-Pixar Adventure, A Plague Tale: Innocence, A Plague Tale: Requiem,
                Resonance: A Plague Tale Legacy (only debug changes these)

Drag the game's EXE onto this file and choose the features, or use the command line:
    python zouna_patcher.py "C:\Games\WALL-E\WALL-E.exe" [-f windowed,debug] [--check] [--restore] [-o new.exe]
To patch only the video library of Ratatouille, WALL-E or Up (for the 64 FPS), do the same with binkw32.dll.

FEATURES (Enter = all except debug)
    timingfix  Asobo games except Up: no speed-up at very high frame rates or after long sessions.
               Ratatouille, WALL-E and Up: a steady 64 FPS, also after videos (needs a change in binkw32.dll,
               which is patched along with the EXE if it is in the same folder; Up needs nothing else). The
               Mummy, Sitting Ducks and the Black Sheep games: the same speed at every launch (starting takes
               3 to 4 seconds longer).
    enhance    Ratatouille and Garfield 2: trilinear filtering, which was broken. Ratatouille, WALL-E and Up:
               real anisotropic filtering (choose Anisotropic in the settings; the level doesn't matter).
               Garfield 2: the same, but it needs 'SetTExtureFiltering 2' in User.tsc.
               The Mummy, Sitting Ducks, Championsheep Rally and Ugly Duckling: sharper shadows of moving
               characters and objects. The Mummy, Sitting Ducks and the Black Sheep games: faster loading.
    systemfix  Fixes the freeze on exit in CT Special Forces (Steam), the crash when a save file can't be
               written in Ratatouille (Russian), and Sitting Ducks (US) and The Magic Roundabout staying
               open in the background when their window is closed (Sitting Ducks: during a video).
    windowed   Asobo games only. Runs in a window (WALL-E and Up need -W on the command line), keeps
               running but silent without the focus, and hides the mouse pointer over the window. The
               gray developer menu replaces the right-click one; to use it, put 'EnablePopupMenu 1' in
               User.tsc (Up: also 'EnableDebugViewport').
    widescreen The Mummy and Sitting Ducks only. Replaces the six resolutions in the game's settings. The
               settings program still shows the old names:
                   640x480  is now 1280x720       1152x864  is now 1536x864
                   800x600  is now 1366x768       1280x1024 is now 1920x1080
                   1024x768 is now 1440x900       1600x1200 is now 2560x1440
    debug      Console window, right-click developer menu, cheat codes in WALL-E and Up (they also need
               'EnableDebugTools' in User.tsc). Black Sheep games: plain-text .tsc scripts, and the
               developer menu is a menu bar at the top of the window (Alt+Enter switches to a window;
               in The Magic Roundabout, take SetFullScreen out of the startup script).
               With windowed, the mouse pointer stays visible.
               64-bit games: console window; in Rush also the cheat codes (with 'EnableDebugTools').

Only existing bytes are changed. The originals are kept as <name>.original, and every run starts from them.
Needs Python 3.8 or newer.
"""
import argparse
import os
import re
import struct
import sys

BACKUP_SUFFIX = ".original"
FEATURES = ["timingfix", "enhance", "systemfix", "windowed", "widescreen", "debug"]
DEFAULT = [x for x in FEATURES if x != "debug"]           # just pressing Enter

OLD_ASOBO = ("The Mummy: The Animated Series", "Sitting Ducks")
BLACK_SHEEP = ("Championsheep Rally", "The Ugly Duckling and Me", "Noddy Taxi", "The Magic Roundabout")
NEW_ASOBO = ("Rush: A Disney-Pixar Adventure", "A Plague Tale: Innocence", "A Plague Tale: Requiem",
             "Resonance: A Plague Tale Legacy")           # 64-bit
BINK_GAMES = ("Ratatouille", "WALL-E", "Up")              # these play their videos with binkw32.dll
BINK = "Bink video library"

# How each game is recognised: a text that only its EXE contains.
SIGNS = [
    (b"RATATOUILLE_RT07", "Ratatouille"), (b"Ratatouille_Pack_External", "Ratatouille"),
    (b"Disney/Pixar WALL-E", "WALL-E"), (b"Disney/Pixar UP", "Up"),
    (b"Asobo Studio\\GARFIELD", "Garfield 2"), (b"CTFGameMgr_C", "CT Special Forces: Nemesis Strike"),
    (b"Asobo Studio\\The Mummy", "The Mummy: The Animated Series"), (b"DuckGameMgr_Z", "Sitting Ducks"),
    (b"CHAMPIONSHEEP", "Championsheep Rally"), (b"BREAKER_UGLYHAPPY", "The Ugly Duckling and Me"),
    (b"NODDY_FX_MINIGAME_MAP", "Noddy Taxi"), (b"LOGOROUNDABOUT_JAPANESE", "The Magic Roundabout"),
    (b"Rushx64_TNLSUB.pdb", NEW_ASOBO[0]), (b"ThePlaguex64_PCSUB.pdb", NEW_ASOBO[1]),
    (b"APT2_Steam.x64.Submission.pdb", NEW_ASOBO[2]), (b"Byzance_Steam.x64.Submission.pdb", NEW_ASOBO[3]),
    (b"_BinkOpenDirectSound@4\0_BinkOpenMiles@4\0", BINK),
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
        machine = self._u16(self.pe + 4)
        if self.d[self.pe:self.pe + 4] != b"PE\0\0" or machine not in (0x14C, 0x8664):
            raise PatchError("this is not a Windows program for PCs.")
        count = self._u16(self.pe + 6)
        self.opt = self.pe + 24
        if machine == 0x8664:                                 # 64-bit
            self.base, self.dirs = struct.unpack_from("<Q", self.d, self.opt + 24)[0], self.opt + 112
        else:
            self.base, self.dirs = self._u32(self.opt + 28), self.opt + 96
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
        rva = self._u32(self.dirs + 16)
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

    def imported(self, function):
        """Address of the slot through which the game calls this Windows function, or None."""
        rva = self._u32(self.dirs + 8)
        while rva and self._u32(self.off(self.base + rva) + 12):
            d = self.off(self.base + rva)
            names, slots = self._u32(d) or self._u32(d + 16), self._u32(d + 16)
            while True:
                name = self._u32(self.off(self.base + names))
                if not name:
                    break
                if not name & 0x80000000:
                    at = self.off(self.base + name) + 2
                    if self.d[at:at + len(function) + 1] == function.encode() + b"\0":
                        return self.base + slots
                names, slots = names + 4, slots + 4
            rva += 20
        return None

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

    def note(self, feature, text):
        self.notes.append("%s: %s" % (feature, text))

    # ---- timingfix --------------------------------------------------------------------------
    def timingfix(self):
        g = self.game
        if g == BINK:
            self._bink_timer()
            return
        if g in OLD_ASOBO + BLACK_SHEEP:
            self._cpu_speed()
        if g in BLACK_SHEEP:                  # these have exact 64-bit frame times
            where = "in full screen" if g == "The Magic Roundabout" else "in a window"
            self.note("timingfix", "there is no 64 FPS limit for this game (%s, the screen's refresh rate is "
                                   "the limit)" % where)
            return
        if g in OLD_ASOBO:
            self.note("timingfix", "there is no 64 FPS limit for this game")
        if g == "CT Special Forces: Nemesis Strike":
            # The game clock uses timer mode 4 (time since Windows started); mode 5 is the same
            # counter measured from the game's start-up. (The 7 bytes in the middle are filler, which
            # differs in the Steam version.)
            m = find(self.exe, "game clock", "6A (04) E8 ?? ?? ?? ?? 59 C3 ?? ?? ?? ?? ?? ?? ?? E9 EB FF FF FF")[0]
            self.write(m.start(1), b"\x05", "timingfix: game clock counts from game start (timer mode 5)")
        if g != "Up":                         # its clock stays exact, and it runs at 64 FPS
            self._short_frames()

    # Where the 64 FPS come from: the five newer Asobo games do a Sleep(1) at the start of every frame. It
    # lasts until the next step of the Windows timer, and there are 64 steps in a second.
    #
    # binkw32.dll asks Windows for timer steps of 1 ms whenever it starts a thread, and mostly forgets to take
    # that back. From the first video on, Sleep(1) then really lasts 1 ms and the 64 FPS limit is gone. It now
    # asks for 16 ms, which is no finer than the normal 15.6 ms. The threads only wake up every 16 and 77 ms
    # anyway, there is always 0.6 s of sound in reserve, and the clock is a different one.
    def _bink_timer(self):
        e, what = self.exe, "Bink timer"
        lo, hi = (min(s["raw"] for s in e.sections), max(s["raw"] + s["rsize"] for s in e.sections))
        for function, before, count in (("timeBeginPeriod", "89 43 08 ", 1), ("timeEndPeriod", "", 2)):
            slot = struct.pack("<I", e.imported(function) or 0).hex(" ").upper()
            for m in find(e, what, "6A (01) %sFF 15 %s" % (before, slot), expect=(count,), start=lo, end=hi):
                self.write(m.start(1), b"\x10", "timingfix: videos don't switch off the 64 FPS limit (%s)" % function)

    # Mummy, Sitting Ducks, Black Sheep games: start-up waits until GetTickCount has gone up by 250 and
    # counts the CPU cycles. The tick count moves in steps of 15.625 ms and the wait starts somewhere inside
    # a step, so the speed is up to 7% off. A longer wait makes that smaller.
    def _cpu_speed(self):
        e, what = self.exe, "CPU speed measurement"
        if self.game in OLD_ASOBO:
            # seconds per cycle = 0.25 / cycles: divide 3.0 instead
            m = find(e, what, "81 C6 (FA 00 00 00) FF D7 3B C6 72 FA 8D 44 24 ?? 50 E8 ?? ?? ?? ?? DF 6C 24 ?? "
                              "83 C4 04 DC 3D (?? ?? ?? ??)")[0]
            wait, factor, new = 3000, m.start(2), e.constant("<d", 3.0, what)             # 0% to +0.52%
            why = "timingfix: ... and divide 3 s by the cycles"
        else:
            # cycles per second = cycles (in units of 65536) * 65536 * 4.0: multiply by 0.24 or 0.25 instead
            m = find(e, what, "81 C6 (FA 00 00 00) FF D7 3B C6 72 FA 0F 31",
                              "81 C6 (FA 00 00 00) 8D A4 24 00 00 00 00 FF D7 3B C6 72 FA 0F 31")[0]
            code, fmt, wait, times = "D8 0D", "<f", 4164, 0.24            # -0.13% to +0.25%
            if self.game == "The Magic Roundabout":                       # has no 0.24, and uses doubles
                code, fmt, wait, times = "DD 05", "<d", 4000, 0.25        # 0% to +0.39%
            four = [x for x in pattern(code + " (?? ?? ?? ??)").finditer(e.d, m.end(), m.end() + 0x60)
                    if e.number(fmt, u32(x.group(1))) == 4.0]
            if not four:
                raise PatchError("could not find the code for '%s'." % what)
            factor, new = four[0].start(1), e.constant(fmt, times, what)
            why = "timingfix: ... and multiply by %g instead of 4" % times
        self.write(m.start(1), struct.pack("<I", wait), "timingfix: measure the CPU speed for %d ms" % wait)
        self.write(factor, struct.pack("<I", new), why)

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
        flags = re.search(rb"PATCH_FLAGS_([pP])_", e.d)       # Ratatouille, WALL-E: P = PAL mode
        pal = flags.group(1) == b"P" if flags else g in ("Garfield 2", "The Mummy: The Animated Series")
        if flags and pal:
            self.note("timingfix", "this is a PAL version, which the patcher doesn't know: the speed-up at "
                                   "high frame rates stays")
            return
        limit = 1 / 500 if pal else 1 / 600
        places = []
        if g == "WALL-E":                     # the same check twice: in the main loop and in a function
            for m in find(e, what, "D9 05 (?? ?? ?? ??) EB [BE|EA]", expect=range(2, 100)):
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

    # ---- enhance ----------------------------------------------------------------------------
    def enhance(self):
        g = self.game
        if g in OLD_ASOBO + BLACK_SHEEP:
            self._load_speed()
        if g in OLD_ASOBO + ("Championsheep Rally", "The Ugly Duckling and Me"):
            self._shadows()
        if g in ("Ratatouille", "Garfield 2"):
            self._trilinear()
        if g in BINK_GAMES + ("Garfield 2",):
            self._anisotropy()
        if g == "CT Special Forces: Nemesis Strike":
            self.note("enhance", "nothing to change in this game")

    # Distant surfaces use smaller versions of their textures. These games always switch hard from one version
    # to the next (filter 1, "point"), also with the trilinear setting. Now they blend (2, "linear").
    def _trilinear(self):
        m = find(self.exe, "trilinear filtering", "6A (01) 6A 07 57 50 FF")[0]
        self.write(m.start(1), b"\x02", "enhance: trilinear filtering (blend between texture sizes)")

    # The "Anisotropic" setting switches the filter on, but leaves its strength at 1, which is the same as off.
    def _anisotropy(self):
        e, what = self.exe, "anisotropic filtering"
        if self.game in ("Ratatouille", "Garfield 2"):        # a fixed 1
            m = find(e, what, "6A (01) 6A 0A 57 50 FF")[0]
            self.write(m.start(1), b"\x10", "enhance: anisotropic filtering 16x instead of 1x")
        else:
            # A field that starts as 1. What the graphics card can do (D3DCAPS9) is stored in the same object;
            # the strength is now read from its MaxAnisotropy: only the field's address changes.
            m = find(e, what, "8B 86 (?? ?? 00 00) 39 47 2C 74")[0]
            caps = find(e, what, "8D B7 (?? ?? 00 00) 56 6A 01 53 50 [8B 42 38|C7 44 24]")[0]
            self.write(m.start(1), struct.pack("<I", u32(caps.group(1)) + 0x6C),
                       "enhance: anisotropic filtering with the card's maximum (usually 16x) instead of 1x")
        if self.game == "Garfield 2":                         # has no setting for it
            self.note("enhance", "for anisotropic filtering, put 'SetTExtureFiltering 2' in User.tsc")
        else:
            self.note("enhance", "choose Anisotropic in the game's settings. The level doesn't matter")

    # A shadow is drawn into a picture of 128 x 128 pixels first, which is then laid over the ground. It
    # becomes 256 x 256. The size has to change in every place that uses it.
    def _shadows(self):
        e, what, size, places = self.exe, "shadow size", "68 (80 00 00 00) 68 (80 00 00 00) ", []
        if self.game in OLD_ASOBO:
            # The area of the picture that is drawn (all but a border of one pixel), and the picture itself.
            area = find(e, what, "6A 00 68 00 00 80 3F BF 01 00 00 00 8B ?? 6A 00 57 6A 00 6A 00 50 FF ?? AC 00 00 00 "
                                 "B8 (7E 00 00 00)")[0]
            self.write(area.start(1), struct.pack("<I", 254), "enhance: shadow pictures 256 pixels wide (254 drawn)")
            places = find(e, what, "6A 0C " + size + "8B CF 8B F0 E8", start=area.end(), end=area.end() + 0x800)
        else:
            # The memory for the picture, its description, and the area that is drawn. Noddy Taxi and The
            # Magic Roundabout have the same code with 256.
            for text in ("6A 01 50 " + size + "C6 44 24 ?? 02 89 44 24 ?? E8 ?? ?? ?? ?? 83 F8 FF",
                         "6A 08 EB 02 6A 0C 8B 0D ?? ?? ?? ?? " + size + "57 E8",
                         "FF ?? 9C 00 00 00 " + size + "6A 00 6A 00 8B CD E8"):
                places += find(e, what, text)
        for m in places:
            for k in (1, 2):
                self.write(m.start(k), struct.pack("<I", 256), "enhance: shadow pictures 256 pixels wide instead of 128")

    # Mummy, Sitting Ducks, Black Sheep games: a level file is a row of blocks, and one is read in pieces of
    # 32 KB (Mummy 128 KB), one piece per frame. A piece becomes 1 MB, or more in the games of PIECES. The
    # blocks are up to 1 MB, or 3 MB in Ugly Duckling and Noddy (Magic Roundabout: not checked). The game never
    # reads more than one block at once, and its buffer always holds a whole block. Sizes are counted in
    # sectors of 2 KB: pieces = sectors >> shift, rest = sectors & mask, so a piece must be a power of two.
    # (The mask has the sign bit; sectors are never negative, so the code for that case doesn't matter.)
    PIECES = {"The Ugly Duckling and Me": 2, "Noddy Taxi": 2, "The Magic Roundabout": 4}      # in MB

    def _load_speed(self):
        e, what, size = self.exe, "level loading", self.PIECES.get(self.game, 1)
        shift = {1: 9, 2: 10, 4: 11}[size]
        m = find(e, what, "8B C6 99 83 E2 ?? 03 C2 C1 F8 (??) 81 E6 (?? ?? ?? 80) 89 81 ?? ?? ?? ?? 79 05 4E 83 CE")[0]
        n = find(e, what, "68 (?? ?? ?? 00) 6A 01 51 E8 ?? ?? ?? ?? 83 C4 10 3D (?? ?? ?? 00) [75|0F 85]")[0]
        old = m.group(1)[0]
        if u32(m.group(2)) != 0x80000000 | (1 << old) - 1 or {u32(g) for g in n.groups()} != {2048 << old}:
            raise PatchError("could not find the code for '%s'." % what)
        why = "enhance: read level files in pieces of %d MB per frame instead of %d KB" % (size, 2 << old)
        self.write(m.start(1), bytes([shift]), why)
        self.write(m.start(2), struct.pack("<I", 0x80000000 | (1 << shift) - 1), why)
        for k in (1, 2):
            self.write(n.start(k), struct.pack("<I", 2048 << shift), why)

    # ---- systemfix --------------------------------------------------------------------------
    def systemfix(self):
        if self.game == "CT Special Forces: Nemesis Strike":
            self._exit_freeze()
        elif self.game == "Ratatouille":
            self._failed_save()
        elif self.game == "Sitting Ducks":
            self._lost_quit()
        elif self.game == "The Magic Roundabout":
            self._lost_close()
        else:
            self.note("systemfix", "nothing to fix in this game")

    # Exit tells the file loader thread to quit, waits for its "round finished" signal without a time
    # limit, and then for the thread itself. The thread doesn't signal again when it quits, so if the last
    # signal is already used up, the first wait never ends. Its time limit becomes 0. The Russian version
    # doesn't have that wait.
    def _exit_freeze(self):
        bad = find(self.exe, "exit freeze", "6A (FF) 8D 6E 10 C6 06 01 8B CD E8 ?? ?? ?? ?? 8B 46 04 6A FF 50 FF 15",
                   expect=(0, 1))
        if bad:
            self.write(bad[0].start(1), b"\x00", "systemfix: no endless wait for the file loader's signal at exit")
        else:
            find(self.exe, "exit freeze", "6A FF 8B 46 04 C6 06 01 50 FF 15")
            self.note("systemfix", "this version doesn't have the exit freeze")

    # If the save file can't be opened, the Russian version still closes it: push eax (0), jmp to the
    # fclose call. The jump now goes just past that call, to the code that cleans up the stack and
    # returns error 9. The other versions jump there already.
    def _failed_save(self):
        close = "56 E8 ?? ?? ?? ?? 83 C4 04 B8 09 00 00 00 89 47 18"
        write = "56 6A 01 8D [84 24 ?? ?? ?? ??|44 24 ??] 68 28 20 00 00 50 E8 ?? ?? ?? ?? 83 C4 10 83 F8 01 74 ?? "
        bad = find(self.exe, "failed save", "85 F6 75 03 50 EB (1E) " + write + close, expect=(0, 1))
        if bad:
            self.write(bad[0].start(1), b"\x23", "systemfix: a save file that can't be opened isn't closed any more")
        else:
            find(self.exe, "failed save", "85 F6 74 23 " + write + close)
            self.note("systemfix", "this version doesn't have the save crash")

    # Closing the window calls PostQuitMessage(0) in the US versions. While a video plays, the video
    # player's own message loop takes that message and ignores it, so the game never ends. The call now goes
    # to ExitProcess(0): only its address changes. The Russian version shuts down and exits there already.
    def _lost_quit(self):
        e, what = self.exe, "closed during a video"
        bad = find(e, what, "53 FF 15 (?? ?? ?? ??) EB ?? 8B C7 2B C3 74", expect=(0, 1))
        if bad:
            leave = e.imported("ExitProcess")
            if u32(bad[0].group(1)) != e.imported("PostQuitMessage") or not leave:
                raise PatchError("could not find the code for '%s'." % what)
            self.write(bad[0].start(1), struct.pack("<I", leave), "systemfix: closing the window always ends the game")
        else:
            find(e, what, "E8 ?? ?? ?? ?? E8 ?? ?? ?? ?? E8 ?? ?? ?? ?? 53 E8 ?? ?? ?? ?? 8B C7 2B C3 74")
            self.note("systemfix", "this version always ends when its window is closed")

    # Closing the window with its X posts a quit message and takes the focus away, which clears "active". The
    # message loops then wait with GetMessage, don't notice that it returned the quit message, and wait
    # forever for another one. "Window destroyed" posts a second quit message; it now goes to the code for
    # "window restored" instead, at the point where that sets "active", so the loops see the first one.
    def _lost_close(self):
        e, what = self.exe, "window closed"
        table, active = self._window_messages(what)
        entry = e.off(table) + 4                                                          # message 2: destroyed
        quit_code = e.off(u32(e.d[entry:entry + 4]))
        if e.d[quit_code:quit_code + 8] != b"\x6A\x00\xFF\x15" + struct.pack("<I", e.imported("PostQuitMessage") or 0):
            raise PatchError("could not find the code for '%s'." % what)
        self.write(entry, struct.pack("<I", e.va(active)), "systemfix: closing the window always ends the game")

    # The Magic Roundabout: the table of messages 1 to 8 in the window procedure (address), and the place in
    # "window restored" that sets "active" (file offset).
    def _window_messages(self, what):
        m = find(self.exe, what, "8D 46 FF 83 F8 07 77 ?? FF 24 85 (?? ?? ?? ??)")[0]
        a = find(self.exe, what, "83 FB 04 74 ?? 83 FB 01 74 ?? 8B 0D ?? ?? ?? ?? E8 ?? ?? ?? ?? (C6 05 ?? ?? ?? ?? 01) EB",
                 start=m.end(), end=m.end() + 0x80)[0]
        return u32(m.group(1)), a.start(1)

    # ---- windowed ---------------------------------------------------------------------------
    # The Direct3D setup ORs 1 ("full screen") into the option flags and sets params.Windowed = FALSE.
    # One byte each: the OR gets a register that adds nothing, and the store gets one that holds 1.
    # Both are needed: with the flag still set, the game hides the mouse pointer and misplaces the mouse.
    def windowed(self):
        g = self.game
        if g in BLACK_SHEEP:
            self.note("windowed", "not changed - use the startup script" +
                      ("" if g == "The Magic Roundabout" else " or Alt+Enter"))
            return
        if g in ("WALL-E", "Up"):
            self.note("windowed", "start the game with -W for a window")
        else:
            self._window()
        self._focus()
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

    # The games keep a flag "active". While it is 0, the message loop waits for messages (GetMessage)
    # instead of running the game. All of them clear it when the window is minimised; Ratatouille, WALL-E
    # and Up also when it loses the focus.
    def _focus(self):
        e, g = self.exe, self.game
        loops = find(e, "message loop", "80 3D (?? ?? ?? ??) (00) (74) 11 6A 01 6A 00",
                     "A0 (?? ?? ?? ??) 84 (C0) (74) 11 6A 01 6A 00", expect=range(1, 10))
        active = loops[0].group(1)
        act = active.hex(" ").upper()
        if any(m.group(1) != active for m in loops):
            raise PatchError("could not find the code for 'message loop'.")
        if g in BINK_GAMES:
            self._no_pause(act, loops)
        if "debug" in self.chosen:
            self.note("windowed", "debug keeps the mouse pointer visible, for its menu and console")
            return
        # Over the window, the pointer is only hidden if the full screen option is set. The test now looks
        # at "active" instead: only its address changes.
        m = find(e, "mouse pointer",
                 "F6 05 (?? ?? ?? ??) 01 [74 ??|0F 84 ?? ?? ?? ??] [6A 00|53] FF 15",
                 "84 1D (?? ?? ?? ??) 0F 84 ?? ?? ?? ?? 80 3D %s 00 0F 84 ?? ?? ?? ?? 6A 00 FF 15" % act,
                 "A1 (?? ?? ?? ??) 83 E0 01 33 C9 0B C1 0F 84 ?? ?? ?? ?? 38 0D %s 0F 84 ?? ?? ?? ?? 51 FF 15"
                 % act)[0]
        self.write(m.start(1), active, "windowed: mouse pointer hidden while the game is active")

    # The message loop tests "active" twice: before it takes a message and when it is done. Both tests now
    # wait while the "minimised" flag is set instead. "active" itself still follows the focus. (A third
    # place looks the same, but is in a function that nothing uses.)
    def _no_pause(self, active, loops):
        e = self.exe
        done = find(e, "message loop", "80 3D (%s) (00) (74) [AD|88] A0" % active,
                    "A0 (%s) 84 (C0) (74) AD A0" % active)[0]
        loops = [m for m in loops if 0 < done.start() - m.start() < 0xC0] + [done]
        if len(loops) != 2:
            raise PatchError("could not find the code for 'message loop' (%d matches)." % len(loops))
        m = find(e, "minimised window", "[C6 05 %s 00|88 1D %s] [C6 05 (?? ?? ?? ??) 01|88 1D (?? ?? ?? ??)] [E9|EB]"
                 % (active, active))[0]
        minimised = m.group(1) or m.group(2)
        for m in loops:
            why = "windowed: keep running without the focus (wait only while minimised)"
            self.write(m.start(1), minimised, why)
            if m.group(2) == b"\x00":                 # cmp flag, 0 / je  ->  cmp flag, 1 / je
                self.write(m.start(2), b"\x01", why)
            else:                                     # test al, al / je  ->  test al, al / jne
                self.write(m.start(3), b"\x75", why)
        # Closing the window sets "active" to 1, so that the loops stop waiting and the game can quit. They
        # wait for "minimised" now, so that is cleared instead.
        m = find(e, "window closed", "C6 05 (%s) (01) E8 ?? ?? ?? ?? [E9|EB]" % active)[0]
        why = "windowed: closing the window always ends the wait"
        self.write(m.start(1), minimised, why)
        self.write(m.start(2), b"\x00", why)
        if self.game == "WALL-E":
            # On losing the focus, WALL-E also sends itself WM_SIZE (5) with "minimised". That becomes
            # WM_NULL (0), which does nothing. Windows still sends the real one when it is minimised.
            m = find(e, "minimised message", "6A 00 53 6A (05) 50 FF 15")[0]
            self.write(m.start(1), b"\x00", "windowed: losing the focus doesn't count as minimised")
        # Losing the focus also calls the video manager's pause function, which nothing else uses. It turns
        # the volume to 0 and then calls BinkPause(video, 1); getting the focus back undoes both. With
        # BinkPause(video, 0) it only mutes. (Windows mutes the games' other sounds by itself.)
        m = find(e, "video pause", "83 FF 08 7C ?? 8B 8E A4 00 00 00 6A (01) 51 FF 15")[0]
        self.write(m.start(1), b"\x00", "windowed: videos are muted instead of paused without the focus")
        if self.game == "Up":
            m = find(e, "pause menu", "C6 05 %s 00 75 07 C6 05 ?? ?? ?? ?? (01) 8B 0D" % active)[0]
            self.write(m.start(1), b"\x00", "windowed: no pause menu when the focus is lost")

    # ---- widescreen ---------------------------------------------------------------------------
    # Mummy, Sitting Ducks: the registry value VideoMode (0 to 5) picks a width and height from a list in
    # the EXE. Only that one piece of code reads the list. The 3D view keeps its height and takes its width
    # from the resolution, so a wide one shows more at the sides and cuts nothing off.
    OLD_MODES = ((640, 480), (800, 600), (1024, 768), (1152, 864), (1280, 1024), (1600, 1200))
    NEW_MODES = ((1280, 720), (1366, 768), (1440, 900), (1536, 864), (1920, 1080), (2560, 1440))

    def widescreen(self):
        if self.game not in OLD_ASOBO:
            self.note("widescreen", "only changes The Mummy and Sitting Ducks")
            return
        e, what = self.exe, "list of resolutions"
        m = find(e, what, "8B 34 C5 (?? ?? ?? ??) 8B 04 C5 (?? ?? ?? ??)")[0]      # height, width
        at = e.off(u32(m.group(2)))
        old = struct.pack("<12I", *sum(self.OLD_MODES, ()))
        if u32(m.group(1)) != u32(m.group(2)) + 4 or e.d[at:at + len(old)] != old:
            raise PatchError("could not find the code for '%s'." % what)
        for i, (a, b) in enumerate(zip(self.OLD_MODES, self.NEW_MODES)):
            self.write(at + 8 * i, struct.pack("<2I", *b), "widescreen: %dx%d -> %dx%d" % (a + b))
        self.note("widescreen", "the settings program still shows the old names. Choose:")
        for a, b in zip(self.OLD_MODES, self.NEW_MODES):
            self.notes.append("           %-9s for %dx%d" % ("%dx%d" % a, *b))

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
        if self.game in NEW_ASOBO:
            self._console64()
            return
        self._console()
        if self.game in BLACK_SHEEP:
            self._scripts()
            self._menu_bar()
            if self.game == "The Magic Roundabout":
                self._console_focus()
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
        self._show_console()

    def _show_console(self):
        e = self.exe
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

    # The 64-bit games have the same console window. The function that sets its flags removes one of them
    # ("and edx, 0xFFFFFFFB" or F7); the lines after it are only there to recognise the place.
    def _console64(self):
        e, tail = self.exe, "[F7 D2|E9|83 E2]"
        m = find(e, "console tab pages", "83 E2 ([FB|F7]) 09 91 ?? ?? 00 00 C3 " + "CC " * 6 + tail,
                 "83 E2 ([FB|F7]) E9 ?? ?? ?? ?? " + "CC " * 8 + tail)[0]
        self.write(m.start(1), b"\xFF", "debug: console tab pages and text (flag 0x%02X let through)"
                   % (~m.group(1)[0] & 0xFF))
        self._show_console()
        if self.game == NEW_ASOBO[0]:
            # Rush asks a function that always says no; its "no" jump now goes to the next instruction.
            m = find(e, "cheat codes", "FF 90 20 02 00 00 84 C0 74 (??) 44 8B 44 24 58")[0]
            self.write(m.start(1), b"\x00", "debug: cheat button codes unlocked")
            self.note("debug", "the cheat codes also need 'EnableDebugTools' in User.tsc")
        if e._u32(e.dirs + 32):
            self.note("debug", "this EXE has a digital signature, which is no longer valid after patching. Whether "
                               "the game or Steam minds is not known")

    # Black Sheep games: the script loaders try <name>.tsc as plain text unless GameFlag bit 0x40000
    # is set, and then <name>.csc (encoded text). Retail sets the bit in the
    # GameFlag start value, so only .csc files load.
    def _scripts(self):
        self._gameflag_clear(0x40000, "script loading", "debug: plain .tsc scripts (GameFlag start value "
                                                         "without 0x40000)", None)

    # Black Sheep games: menu 117 is loaded and its entries work, but nothing opens it. When the game
    # registers its window class, it gives the window's title as the menu's name too, and there is no
    # such menu. With 117 as the name, Windows shows the menu as a menu bar and sends its clicks to the
    # game's window procedure, which already passes them on to the menu's functions.
    def _menu_bar(self):
        e = self.exe
        if not e.resource(4, 117):
            raise PatchError("could not find the developer menu (menu resource 117).")
        slot = struct.pack("<I", e.imported("RegisterClassA") or 0).hex(" ").upper()
        m = [x for x in find(e, "window class", "C7 44 24 (??) (?? ?? ?? ??) C7 44 24 (??) (?? ?? ?? ??) FF 15 " + slot)
             if x.group(2) == x.group(4) and x.group(3)[0] == x.group(1)[0] + 4]
        if not m:
            raise PatchError("could not find the code for 'window class'.")
        self.write(m[0].start(2), struct.pack("<I", 117), "debug: developer menu as a menu bar (menu resource 117)")

    # The Magic Roundabout pauses when its window isn't the active one, also while the console window is, and
    # only goes on when the user comes back from another program. "Window became active" now also goes to the
    # place that sets "active" (only the distance of a jump changes), so a click on the game is enough.
    def _console_focus(self):
        what = "window activated"
        m = find(self.exe, what, "66 85 DB 75 (??) 6A 00 FF 15 ?? ?? ?? ?? C6 05 ?? ?? ?? ?? 01 C6 05 ?? ?? ?? ?? 00")[0]
        distance = self._window_messages(what)[1] - m.end(1)
        if not 0 < distance < 0x80:
            raise PatchError("could not find the code for '%s'." % what)
        self.write(m.start(1), bytes([distance]), "debug: a click on the game resumes it after using the console window")

    def _gameflag_clear(self, bit, what, why, test):
        e = self.exe
        found = []
        for x in find(e, "GameFlag", "C7 05 (?? ?? ?? ??) (?? ?? ?? [00|01]) C3", expect=range(1, 50)):
            gf = x.group(1).hex(" ").upper()
            if len(list(pattern("F7 05 %s 00 00 04 00" % gf).finditer(e.d))) == 1:       # a script loader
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


def patch(data, features, game=None):
    """Returns (patched bytes, log, notes). Raises PatchError and changes nothing if anything is off."""
    exe = Exe(data)
    game = game or identify(data)
    p = Patcher(exe, game)
    p.chosen = features
    if game in NEW_ASOBO and set(features) - {"debug"}:
        p.notes.append("only debug changes this game")
    for name in FEATURES:
        if name in features and (game not in NEW_ASOBO or name == "debug"):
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


def parse_features(text):
    chosen = []
    for x in re.split(r"[,\s]+", (text.strip() or ",".join(DEFAULT)).lower()):
        if x not in ["all"] + FEATURES:
            raise PatchError("unknown feature: %s. Choose from: %s, all" % (x, ", ".join(FEATURES)))
        for y in (FEATURES if x == "all" else [x]):
            if y not in chosen:
                chosen.append(y)
    return chosen


class Target:
    """A file to patch, and its saved original."""
    def __init__(self, path):
        self.path, self.name = path, os.path.basename(path)
        self.backup = path + BACKUP_SUFFIX
        self.have_backup = os.path.isfile(self.backup)
        self.current = self.source = read(path)
        if self.have_backup:                # every run starts from the original
            self.source = read(self.backup)
        # The patcher leaves no mark in the file: a different saved original means it was patched.
        self.patched = self.source != self.current

    def save(self, result):
        """Write the patched file, or put the original back if nothing is changed in it."""
        if result == self.source:
            self.restore()
            return
        if not self.have_backup:
            write_safely(self.backup, self.source)
        if result != self.current:
            write_safely(self.path, result)

    def restore(self):
        if self.have_backup:
            write_safely(self.path, self.source)
            os.remove(self.backup)


def show(log):
    for off, old, new, why in log:
        print("  0x%06X  %-12s -> %-12s %s" % (off, old.hex(" "), new.hex(" "), why))


def run(args):
    path = os.path.abspath(args.exe)
    if not os.path.isfile(path):
        raise PatchError("file not found: %s" % path)
    main = Target(path)
    Exe(main.source)                # complains early about Mac files and the like
    game = identify(main.source)
    dll = os.path.join(os.path.dirname(path), "binkw32.dll")
    dll = Target(dll) if game in BINK_GAMES and os.path.isfile(dll) else None

    if args.restore:
        saved = [t for t in (main, dll) if t and t.have_backup]
        if not saved:
            raise PatchError("there is no %s next to the file, so there is nothing to undo."
                             % os.path.basename(main.backup))
        for t in saved:
            t.restore()
            print("Restored the original %s." % t.name)
        return

    if main.patched:
        print("Already patched - starting again from the saved original.")
    print("Game:     " + game)
    if game == BINK:
        features = ["timingfix"]
    else:
        if args.features is None:
            if sys.stdin and sys.stdin.isatty():
                args.features = input("Features (%s, all; Enter = all except debug): "
                                      % ", ".join(FEATURES))
            else:
                args.features = ""
        features = parse_features(args.features)
    print("Features: " + ", ".join(features))

    result, log, notes = patch(main.source, features, game)
    dll_result, dll_log = None, []           # None: binkw32.dll stays as it is
    if game in BINK_GAMES and "timingfix" in features:
        if not dll:
            notes.append("timingfix: there is no binkw32.dll next to the EXE. Patch it as well, or the 64 FPS "
                         "limit ends with the first video")
        elif args.output:
            if not dll.patched:
                notes.append("timingfix: with -o, only the EXE is written. Patch binkw32.dll as well, or the 64 "
                             "FPS limit ends with the first video")
        else:
            try:
                dll_result, dll_log, _ = patch(dll.source, ["timingfix"], identify(dll.source))
            except PatchError:
                notes.append("timingfix: binkw32.dll is a version the patcher doesn't know, so it stays as it is. "
                             "The 64 FPS limit ends with the first video")
    elif dll and dll.patched:
        notes.append("binkw32.dll stays patched. To undo that, run the patcher on it with --restore")
    for n in notes:
        print(n if n[0] == " " else "  Note - " + n)
    if log:
        print("Changes:")
        show(log)
    if dll_log:
        print("Changes in binkw32.dll:")
        show(dll_log)

    if args.check:
        print("\nCheck only: nothing was written.")
        return
    if args.output:
        out = os.path.abspath(args.output)
        if out in (path, main.backup):
            raise PatchError("the output must be a different file from the original and its backup.")
        if not log:
            print("\nNothing to change.")
            return
        write_safely(out, result)
        print("\nWrote " + out)
        return
    if not log and not dll_log and not main.have_backup:
        print("\nNothing to change.")
        return
    if dll_result:
        dll.save(dll_result)
    main.save(result)
    if log or dll_log:
        print("\nDone. The originals are saved with %s at the end of the name." % BACKUP_SUFFIX)
    else:
        print("\nNothing to patch for these features, so the originals are back in place.")


def main():
    ap = argparse.ArgumentParser(description="Patch Zouna engine games (Windows).")
    ap.add_argument("exe", nargs="?", help="the game's EXE, or binkw32.dll to patch only that")
    ap.add_argument("-f", "--features",
                    help="comma separated: %s, or all (asked if left out)" % ", ".join(FEATURES))
    ap.add_argument("-o", "--output", help="write the patched file here instead of replacing it")
    ap.add_argument("--check", action="store_true", help="show what would change, write nothing")
    ap.add_argument("--restore", action="store_true", help="put the original files back")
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
