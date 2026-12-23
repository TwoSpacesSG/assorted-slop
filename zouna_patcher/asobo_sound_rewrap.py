#!/usr/bin/env python3
"""Puts the sound files of Asobo Studio (Zouna engine) games into standard containers, without re-encoding.

  asobo_sound_rewrap.py FILE [FILE ...] [-o DIR] [-f]

  .aif  music, Windows and Mac   ->  NAME.wav             Xbox ADPCM
  .joe  music, PlayStation 2     ->  NAME.ads             PlayStation ADPCM
  .vai  music, GameCube          ->  NAME_L.dsp, _R.dsp   GameCube ADPCM
  .sdx  voices, Windows and Mac  ->  folder NAME with one TT <number>.wav per clip, PCM or Xbox ADPCM

The results go next to each source file, or into DIR with -o. Existing files are only replaced with -f.
"""
import argparse, os, struct, sys

PCM, XBOX_ADPCM = 0x01, 0x69
XBOX_BLOCK, XBOX_SAMPLES = 0x24, 64  # per channel


class FormatError(Exception):
    pass


# ---- containers

def chunk(name, body):
    return name + struct.pack("<I", len(body)) + body + b"\0" * (len(body) & 1)


def wav(codec, channels, rate, data):
    if codec == PCM:
        fmt = struct.pack("<HHIIHH", PCM, channels, rate, rate * channels * 2, channels * 2, 16)
        extra = b""
    else:
        align = XBOX_BLOCK * channels
        fmt = struct.pack("<HHIIHHHH", codec, channels, rate, rate * align // XBOX_SAMPLES, align, 4, 2, XBOX_SAMPLES)
        extra = chunk(b"fact", struct.pack("<I", len(data) // align * XBOX_SAMPLES))
    return chunk(b"RIFF", b"WAVE" + chunk(b"fmt ", fmt) + extra + chunk(b"data", data))


# ---- music

def aif(d, name):
    if len(d) < 0x14:
        raise FormatError("too short")
    codec, channels, rate, _, align, bits = struct.unpack_from("<HHIIHH", d, 0)
    if codec != XBOX_ADPCM or not 1 <= channels <= 2 or align != XBOX_BLOCK * channels or bits != 4:
        raise FormatError("not an Asobo .aif (a normal Apple AIFF needs no conversion)")
    yield name + ".wav", wav(codec, channels, rate, d[0x14:])


def joe(d, name):
    if len(d) < 0x4020:
        raise FormatError("too short")
    rate, size = struct.unpack_from("<II", d, 0)
    if size != len(d) - 0x4020 or not 8000 <= rate <= 48000:
        raise FormatError("not a .joe with the known header (games before CT Special Forces use other ones)")
    head = chunk(b"SShd", struct.pack("<6I", 0x10, rate, 2, 0x10, 0xFFFFFFFF, 0xFFFFFFFF))
    yield name + ".ads", head + chunk(b"SSbd", d[0x4020:])


def vai(d, name):
    if len(d) < 0x4060:
        raise FormatError("too short")
    rate, size = struct.unpack_from(">II", d, 0)
    if size != len(d) - 0x4060 or not 8000 <= rate <= 48000:
        raise FormatError("not a .vai with the known header")
    block = 0x4000
    for c, side in enumerate("LR"):
        data = b"".join(d[i:i + block] for i in range(0x4060 + c * block, len(d), 2 * block))
        nibbles = len(data) * 2
        head = struct.pack(">IIIHHIII", len(data) // 8 * 14, nibbles, rate, 0, 0, 2, nibbles - 1, 2)
        head += d[0x0C + c * 0x20:0x2C + c * 0x20]     # 16 coefficients
        head += struct.pack(">HHHH", 0, data[0], 0, 0)  # gain, first frame header, history
        yield "%s_%s.dsp" % (name, side), head.ljust(0x60, b"\0") + data


# ---- voices

def crc_table():
    for c in range(0, 1 << 32, 1 << 24):
        for _ in range(8):
            c = (c << 1 ^ (0x04C11DB7 if c >> 31 else 0)) & 0xFFFFFFFF
        yield c


CRC = list(crc_table())


def name_hash(name):
    """The engine's Name_Z::GetID ("asobo32" in bff)."""
    h = 0
    for b in name.lower().encode("ascii"):
        h = h >> 8 ^ CRC[(b ^ h) & 0xFF]
    return h


def sdx_table(d):
    """Yields name, sample rate, start and end of the audio, and codec of every clip."""
    if d[:3] == b"TT ":  # Sitting Ducks, The Mummy: 256 entries with the names as text
        for pos in range(0, min(0x2000, len(d) - 0x1F), 0x20):
            name, rate, skip, offset, size, used = struct.unpack_from("<16sHHIII", d, pos)
            if used:  # the size doesn't include the lip-sync data
                name = name.split(b"\0")[0].decode("latin-1")
                yield os.path.splitext(name)[0], rate, offset + skip, offset + skip + size, PCM
        return
    version, count, zero, zero2 = struct.unpack_from("<4I", d.ljust(0x10, b"\xFF"), 0)
    if version not in (1002, 1003) or zero or zero2 or 0x10 + count * 0x10 > len(d):
        raise FormatError("not an .sdx with a known layout")
    names = {name_hash("TT %d.WAV" % n): "TT %d" % n for n in range(100000)}
    for i in range(count):
        h, rate, skip, offset, size = struct.unpack_from("<IHHII", d, 0x10 + i * 0x10)
        # a hash that is not from "TT <number>.WAV" is kept as a number, the way bff shows it
        name = names.get(h) or str(h - (h >> 31 << 32))
        yield name, rate, offset + skip, offset + size, PCM if version == 1002 else XBOX_ADPCM


def sdx(d, name):
    used = set()
    for clip, rate, start, end, codec in sdx_table(d):
        data = d[start:end]
        if not rate or not 0 < start <= end <= len(d):
            raise FormatError("%s: bad position or sample rate" % clip)
        if codec == PCM:
            good = len(data) % 2 == 0
        else:  # every block starts with a step index of up to 88 and a zero
            good = len(data) % XBOX_BLOCK == 0 and max(data[2::XBOX_BLOCK], default=0) <= 88 \
                and not any(data[3::XBOX_BLOCK])
        if not good:
            raise FormatError("%s: the audio is not in the expected codec" % clip)
        clip = "".join("_" if c in '<>:"/\\|?*' or c < " " else c for c in clip)
        if clip in used:
            raise FormatError("%s is in the file twice" % clip)
        used.add(clip)
        yield os.path.join(name, clip + ".wav"), wav(codec, 1, rate, data)


READERS = {".aif": aif, ".joe": joe, ".vai": vai, ".sdx": sdx}


def convert(path, folder, force):
    base, ext = os.path.splitext(os.path.basename(path))
    if ext.lower() not in READERS:
        raise FormatError("unknown file type")
    with open(path, "rb") as f:
        d = f.read()
    folder = os.path.dirname(path) if folder is None else folder
    files = [(os.path.join(folder, name), blob) for name, blob in READERS[ext.lower()](d, base)]
    if not files:
        raise FormatError("no clips in it")
    if not force:
        for target, _ in files:
            if os.path.exists(target):
                raise FormatError("%s already exists (use -f to replace)" % target)
    for target, blob in files:
        os.makedirs(os.path.dirname(target) or ".", exist_ok=True)
        with open(target, "wb") as f:
            f.write(blob)
    if ext.lower() == ".sdx":
        return "%d clips in %s" % (len(files), os.path.dirname(files[0][0]))
    return ", ".join(target for target, _ in files)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="+", metavar="FILE")
    p.add_argument("-o", "--output", metavar="DIR")
    p.add_argument("-f", "--force", action="store_true")
    a = p.parse_args()
    failed = False
    for path in a.files:
        try:
            print("%s -> %s" % (path, convert(path, a.output, a.force)))
        except (FormatError, OSError) as e:
            print("%s: %s" % (path, e), file=sys.stderr)
            failed = True
    sys.exit(failed)


if __name__ == "__main__":
    main()
