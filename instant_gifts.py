"""GT7 Instant Gifts: open a roulette ticket in Gifts and get your prize at once, no wheel.

A standalone mod for Gran Turismo 7 (PS4 v1.71 or v1.73) on RyGT. It works on its own and next to other
mods such as GT7 Classic Career, and it changes nothing about RyGT itself.

How it works: the wheel is a stage scene that the Gifts screen loads from a command file
(/stage/Menu/Roulette2/Roulette_item0..4.txt) and then fades in. This mod adds a small code
section, .igift, to Gran Turismo 7.exe and hooks three places:
- the entry of the stage command queue: right after a wheel file it queues the scene engine's own
  seek (resetSceneFrame) past the end of the spin, and it drops the wheel's fade-in, so the scene
  stays black behind the prize card (other screens' fades are left alone);
- the timeline's music events and the scene's entity sound (SNDE) events: while a wheel scene is
  loaded they start nothing, so the wheel is silent; this ends when the next scene loads or the
  stage is cleared.
The ticket is still drawn and paid by the game itself, and the prize card shows as usual.

The exe is changed in exactly these places: the .igift section appended at the end of the file,
6 bytes at the queue function's entry and four 5-byte jumps or calls, all checked before writing. Uninstall
puts them back byte for byte. No other mod's bytes are touched, and no backup copy is made.

Usage: py -3 instant_gifts.py install|uninstall|status "<RyGT folder>"
"""
from __future__ import annotations

import os
import shutil
import struct
import sys
import time
from pathlib import Path

VERSION = "1.1"
EXE_NAME = "Gran Turismo 7.exe"
SECTION_NAME = b".igift\0\0"
SECTION_FLAGS = 0xE0000020  # code | execute | read | write (three flag bytes live in it)

# Section code (built by tools/build_hook.py, which documents it). FIXUPS are the rel32 fields
# of its jumps into the game, filled in for the section's address at install time.
CODE = bytes.fromhex(
    "554889e55341544155415641574883ec084889fb4989d44989cd4589c64189f74d85e40f84100100004180ff"
    "020f84970000004584ff0f85fd0000004c89e7488d351a030000e8c301000085c07423c6059c03000000803d"
    "94030000000f84d6000000e80e010000e8e0000000e9cc000000803d770300000074264c89e7488d359b0200"
    "00e88401000085c07413c6055b03000000c6055503000001e99d000000803d49030000000f848b0000004c89"
    "e7488d3588020000e83001000085c07478c6052903000000eb6f4c89e7e8cc00000085c0751ec60513030000"
    "00c6050e03000000803d0603000000744ce85b000000eb45c605f702000001e8760000004c8d25b902000041"
    "803c240074224889df31f64c89e231c941b8ffffffffe87000000049ffc441807c24ff0075f5ebd7c605b902"
    "000001eb05e8380000004883c408415f415e415d415c5b5dc3c6059d020000004889df31f6488d1540020000"
    "31c941b8ffffffff4883ec08e8220000004883c408c34889df4489fe4c89e24c89e94589f04883ec08e80500"
    "00004883c408c3554889e54157e962feff0f31c0803c0700740548ffc0ebf54883f81d7239488d7c07e3488d"
    "354301000031c083f81d741483f818740b8a0c0780c9203a0c067516ffc0ebe70fb6471883e83083f8097706"
    "b801000000c331c0c331c08a0c0684c9740f8a2c0780cd2038cd750b48ffc0ebeab801000000c331c0c331c0"
    "8a0c068a2c0784c9740c80cd2038cd750f48ffc0ebea84ed7506b801000000c331c0c3803db8010000007409"
    "4883c408e9bbfeff0fe9b6ffff0f803da10100000074094883c408e9a4feff0fe99f00001080fa010f859601"
    "0010803d81010000000f8589010010e984020010803d6f010000007505e976030010c3"
)
ENTRY = {'queue': 0, 'sfx': 563, 'bgm': 586, 'snde': 609, 'snde2': 636}
# rel32 fields of the section's jumps into the game: (offset, which game address)
FIXUPS = [(0x19a, "resume"), (0x241, "sfx_exit"), (0x246, "sfx_fn"), (0x258, "sfx_exit"),
          (0x25d, "bgm_fn"), (0x266, "snde_exit"), (0x273, "snde_exit"), (0x278, "snde_play"),
          (0x286, "snde2_play")]
DATA = {  # offset: text, compared case-insensitively so stored OR 0x20
    0x300: b'/Roulette2/Roulette_item?.txt',
    0x320: b'setScreenColorScaleTarget 1 0.5',
    0x340: b'setScreenColorScaleTarget ',
    0x360: b'clearStage',
}
RESTORE_OFF, CMDS_OFF, BLOB_SIZE = 0x3a0, 0x3c0, 0x400
RESTORE = b"setScreenColorScaleTarget 1 0"
# Queued right after a wheel file: seek its clock (60 frames per second) far past the spin's end.
COMMANDS = [b"resetSceneFrame 36000"]

# Patch sites per game version (exe RVAs): (rva, original bytes, entry, kind)
#   queue: entry of the stage queue function (push rbp / mov rbp,rsp / push r15 are replayed)
#   sfx/bgm: "call" of the sound player setup in the timeline's SFXP and BGMP events
#   snde/snde2: where the two entity event handlers start an SNDE (entity sound) event
# and the game addresses the section jumps back to. 1.73 was matched to 1.71 function by function.
GAMES = {
    "1.71": {
        "sites": [
            (0x2189500, bytes.fromhex("554889e54157"), "queue", "jmp"),
            (0x21753B6, bytes.fromhex("e875636a00"), "sfx", "call"),
            (0x21756E8, bytes.fromhex("e843266a00"), "bgm", "call"),
            (0x20E63BC, bytes.fromhex("80fa017424"), "snde", "jmp"),
            (0x34F2B58, bytes.fromhex("e9c30b0000"), "snde2", "jmp"),
        ],
        "targets": {"resume": 0x2189506, "sfx_exit": 0x217551D, "sfx_fn": 0x281B730,
                    "bgm_fn": 0x2817D30, "snde_exit": 0x20E63C1, "snde_play": 0x20E63E5,
                    "snde2_play": 0x34F3720},
    },
    "1.73": {
        "sites": [
            (0x1F7A940, bytes.fromhex("554889e54157"), "queue", "jmp"),
            (0x1F664C6, bytes.fromhex("e8952e6100"), "sfx", "call"),
            (0x1F667F8, bytes.fromhex("e8e3f26000"), "bgm", "call"),
            (0x1ED620C, bytes.fromhex("80fa017424"), "snde", "jmp"),
            (0x35FF858, bytes.fromhex("e9c30b0000"), "snde2", "jmp"),
        ],
        "targets": {"resume": 0x1F7A946, "sfx_exit": 0x1F6662D, "sfx_fn": 0x2579360,
                    "bgm_fn": 0x2575AE0, "snde_exit": 0x1ED6211, "snde_play": 0x1ED6235,
                    "snde2_play": 0x3600420},
    },
}


def section_blob(game: dict, section_rva: int) -> bytes:
    blob = bytearray(BLOB_SIZE)
    blob[:len(CODE)] = CODE
    for at, name in FIXUPS:
        struct.pack_into("<i", blob, at, game["targets"][name] - (section_rva + at + 4))
    for off, text in DATA.items():
        low = bytes(b | 0x20 for b in text)
        blob[off:off + len(low)] = low
    blob[RESTORE_OFF:RESTORE_OFF + len(RESTORE)] = RESTORE
    cmds = b"".join(c + b"\0" for c in COMMANDS) + b"\0"
    assert CMDS_OFF + len(cmds) <= 0x3F0
    blob[CMDS_OFF:CMDS_OFF + len(cmds)] = cmds
    return bytes(blob)


def site_bytes(rva: int, orig: bytes, entry: str, kind: str, section_rva: int) -> bytes:
    rel = struct.pack("<i", section_rva + ENTRY[entry] - (rva + 5))
    return (b"\xe9" if kind == "jmp" else b"\xe8") + rel + b"\x90" * (len(orig) - 5)


def align(v: int, a: int) -> int:
    return (v + a - 1) // a * a


class Pe:
    def __init__(self, data: bytearray):
        self.d = data
        if data[:2] != b"MZ":
            raise ValueError("not a Windows executable")
        self.pe = struct.unpack_from("<I", data, 0x3C)[0]
        if data[self.pe:self.pe + 4] != b"PE\0\0":
            raise ValueError("not a PE executable")
        self.nsec_at = self.pe + 6
        self.opt = self.pe + 24
        opt_size = struct.unpack_from("<H", data, self.pe + 20)[0]
        if struct.unpack_from("<H", data, self.opt)[0] != 0x20B:
            raise ValueError("not a 64-bit executable")
        self.sec_table = self.opt + opt_size

    @property
    def nsec(self) -> int:
        return struct.unpack_from("<H", self.d, self.nsec_at)[0]

    def sections(self):
        out = []
        for i in range(self.nsec):
            o = self.sec_table + 40 * i
            name = bytes(self.d[o:o + 8])
            vsz, va, rsz, rptr = struct.unpack_from("<IIII", self.d, o + 8)
            out.append((o, name, va, vsz, rptr, rsz))
        return out

    def file_off(self, rva: int) -> int:
        for _, _, va, vsz, rptr, rsz in self.sections():
            if va <= rva < va + min(vsz, rsz):
                return rptr + rva - va
        raise ValueError(f"RVA {rva:#x} is not in the file")

    def ours(self):
        # Not always the last section: on 1.73 GT7 Classic Career appends one too.
        for s in self.sections():
            if s[1] == SECTION_NAME:
                return s
        return None


def _sites_now(data: bytearray, pe: Pe, game: dict) -> list[bytes] | None:
    try:
        return [bytes(data[pe.file_off(r):pe.file_off(r) + len(o)]) for r, o, _, _ in game["sites"]]
    except ValueError:
        return None


def detect(data: bytearray) -> tuple[str, dict, str]:
    """(game version, its table, state). State: not installed, installed, older version installed."""
    pe = Pe(data)
    sec = pe.ours()
    for ver, game in GAMES.items():
        cur = _sites_now(data, pe, game)
        if cur is None:
            continue
        if all(c == o for c, (_, o, _, _) in zip(cur, game["sites"])):
            return ver, game, "not installed"  # an unused .igift section may be left; it is reused
        if sec is None:
            continue
        if not all(c == o or c[:1] in (b"\xe8", b"\xe9") for c, (_, o, _, _) in zip(cur, game["sites"])):
            continue
        want = [site_bytes(r, o, e, k, sec[2]) for r, o, e, k in game["sites"]]
        if cur == want:
            blob = section_blob(game, sec[2])
            live = bytearray(data[sec[4]:sec[4] + BLOB_SIZE])
            live[0x3F0:0x3F3] = blob[0x3F0:0x3F3]  # the three flags change while the game runs
            if bytes(live) == blob:
                return ver, game, "installed"
        return ver, game, "older version installed"
    raise RuntimeError("unexpected bytes at a patch site; this needs GT7 v1.71 or v1.73 on RyGT")


def state(data: bytearray) -> str:
    return detect(data)[2]


def install_exe(data: bytearray) -> bytearray:
    ver, game, st = detect(data)
    if st != "not installed":
        raise RuntimeError("Instant Gifts is already installed")
    pe = Pe(data)
    sec = pe.ours()
    if sec is not None and sec[3] >= BLOB_SIZE:
        rva = sec[2]  # left behind because another mod's section came after it: reuse it
        data[sec[4]:sec[4] + BLOB_SIZE] = section_blob(game, rva)
    else:
        if sec is not None:
            raise RuntimeError("an unexpected .igift section is present")
        secs = pe.sections()
        sec_align, file_align = struct.unpack_from("<II", data, pe.opt + 32)
        size_of_headers = struct.unpack_from("<I", data, pe.opt + 60)[0]
        # Certificate table (data directory 4): appending after a signature would break it.
        if struct.unpack_from("<II", data, pe.opt + 112 + 8 * 4) != (0, 0):
            raise RuntimeError("the exe is signed; refusing to change it")
        new_hdr = pe.sec_table + 40 * len(secs)
        if new_hdr + 40 > size_of_headers or any(data[new_hdr:new_hdr + 40]):
            raise RuntimeError("no room for another section header")
        last = secs[-1]
        rva = align(last[2] + last[3], sec_align)
        raw = align(max(len(data), last[4] + last[5]), file_align)
        blob = section_blob(game, rva)
        raw_size = align(len(blob), file_align)
        data.extend(b"\0" * (raw - len(data)))
        data.extend(blob + b"\0" * (raw_size - len(blob)))
        struct.pack_into("<8sIIIIIIHHI", data, new_hdr, SECTION_NAME, len(blob), rva, raw_size, raw,
                         0, 0, 0, 0, SECTION_FLAGS)
        struct.pack_into("<H", data, pe.nsec_at, len(secs) + 1)
        struct.pack_into("<I", data, pe.opt + 56, align(rva + len(blob), sec_align))  # SizeOfImage
    for site in game["sites"]:
        at = pe.file_off(site[0])
        data[at:at + len(site[1])] = site_bytes(*site, rva)
    return data


def uninstall_exe(data: bytearray) -> bytearray:
    """Removes this or any earlier version: every site that jumps or calls into .igift is restored.
    The section itself is removed when it is the last one; if another mod appended a section after
    it, it stays as unused bytes (nothing jumps to it) so that mod's section keeps its place."""
    ver, game, _ = detect(data)
    pe = Pe(data)
    sec = pe.ours()
    if sec is None:
        raise RuntimeError("no .igift section")
    hdr, _, va, vsz, rptr, _ = sec
    for rva, orig, _, _ in game["sites"]:
        at = pe.file_off(rva)
        cur = bytes(data[at:at + len(orig)])
        if cur[:1] in (b"\xe8", b"\xe9") and va <= rva + 5 + struct.unpack("<i", cur[1:5])[0] < va + max(vsz, 0x1000):
            data[at:at + len(orig)] = orig
        elif cur != orig:
            raise RuntimeError(f"unexpected bytes at {rva:#x}")
    if pe.sections()[-1][1] != SECTION_NAME:
        return data
    sec_align = struct.unpack_from("<I", data, pe.opt + 32)[0]
    data[hdr:hdr + 40] = b"\0" * 40
    struct.pack_into("<H", data, pe.nsec_at, pe.nsec - 1)
    prev = Pe(data).sections()[-1]
    struct.pack_into("<I", data, pe.opt + 56, align(prev[2] + prev[3], sec_align))
    del data[rptr:]
    return data


def write_exe(exe: Path, data: bytes) -> None:
    tmp = exe.with_name(exe.name + ".igift.tmp")
    tmp.write_bytes(data)
    for _ in range(25):
        try:
            os.replace(tmp, exe)
            return
        except PermissionError:
            time.sleep(0.25)
    tmp.unlink(missing_ok=True)
    raise PermissionError(f"could not write {exe}: close Gran Turismo 7 and RyGTLauncher first")



def main(argv: list[str]) -> int:
    if len(argv) < 3 or argv[1] not in ("install", "uninstall", "status"):
        print(__doc__.strip().splitlines()[-1])
        return 2
    # A dragged-in folder with spaces can arrive split or with stray quotes.
    cmd, root = argv[1], Path(" ".join(argv[2:]).replace('"', "").strip())
    exe = root / EXE_NAME
    if not exe.is_file():
        print(f"{EXE_NAME} not found in {root}")
        return 1
    data = bytearray(exe.read_bytes())
    st = state(data)
    # Version 1 put scene copies here; they are no longer used.
    for old in root.glob("user/savedata/*/download0/APP_DATA/gt7_instant_gifts"):
        shutil.rmtree(old, ignore_errors=True)
    if cmd == "status":
        print(f"Instant Gifts {VERSION}: {st} (GT7 {detect(data)[0]})")
        return 0
    if cmd == "install":
        if st != "not installed":
            data = uninstall_exe(data)
        write_exe(exe, install_exe(data))
        if state(bytearray(exe.read_bytes())) != "installed":
            raise RuntimeError("verification after install failed")
        print(f"Instant Gifts {VERSION} installed. Open a ticket in Gifts to try it.")
        return 0
    sec = Pe(data).ours()
    if st != "not installed" or (sec is not None and Pe(data).sections()[-1] == sec):
        write_exe(exe, uninstall_exe(data))
    print("Instant Gifts removed.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except Exception as exc:  # show a plain message, not a traceback, to players
        print(f"Error: {exc}")
        sys.exit(1)
