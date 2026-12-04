"""Entry builder for news-image-20261203.

Validates the bundled entry.png (PNG format, size and dimension caps),
then copies it byte-for-byte into $MAKEFUN_OUTPUT_DIR without re-encoding.
Exits 0 and prints a JSON receipt on success.
"""

import hashlib
import json
import os
import struct
import sys

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
IHDR_TAG = b"IHDR"
IEND_TAG = b"IEND"
IEND_TRAILER_BYTES = 12
BYTE_CAP = 1 << 20
DIM_CAP = 1024


def fail(msg):
    print(json.dumps({"ok": False, "error": msg}))
    sys.exit(1)


def read_ihdr(data):
    if len(data) < 24 or data[:8] != PNG_MAGIC:
        fail("not a PNG file")
    if data[12:16] != IHDR_TAG:
        fail("missing IHDR chunk")
    width, height = struct.unpack(">II", data[16:24])
    return int(width), int(height)


def check_iend_trailer(path):
    size = os.path.getsize(path)
    if size < IEND_TRAILER_BYTES:
        fail(f"file is {size} bytes, too short to hold an IEND trailer")
    with open(path, "rb") as fh:
        fh.seek(-IEND_TRAILER_BYTES, os.SEEK_END)
        trailer = fh.read(IEND_TRAILER_BYTES)
    if len(trailer) != IEND_TRAILER_BYTES:
        fail("could not read the trailing 12 bytes of the PNG")
    length = struct.unpack(">I", trailer[:4])[0]
    if length != 0:
        fail(f"IEND chunk declares length {length}, expected 0")
    if trailer[4:8] != IEND_TAG:
        fail("PNG does not end with an IEND chunk")


def digest_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()


def run():
    here = os.path.dirname(os.path.abspath(__file__))
    src = os.path.join(here, "entry.png")

    if not os.path.isfile(src):
        fail(f"source entry.png not found at {src}")

    with open(src, "rb") as fh:
        head = fh.read(24)
    width, height = read_ihdr(head)

    nbytes = os.path.getsize(src)
    if nbytes > BYTE_CAP:
        fail(f"entry.png is {nbytes} bytes, cap is {BYTE_CAP}")
    if width > DIM_CAP or height > DIM_CAP:
        fail(f"entry.png is {width}x{height}, cap is {DIM_CAP}x{DIM_CAP}")
    check_iend_trailer(src)

    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or os.path.join(here, "out")
    os.makedirs(out_dir, exist_ok=True)
    dst = os.path.join(out_dir, "entry.png")

    with open(src, "rb") as fin, open(dst, "wb") as fout:
        while True:
            block = fin.read(1 << 16)
            if not block:
                break
            fout.write(block)

    if os.path.getsize(dst) != nbytes:
        fail("byte size differs after copy")
    if digest_of(dst) != digest_of(src):
        fail("sha256 differs after copy")

    print(json.dumps({
        "ok": True,
        "copied": os.path.abspath(dst),
        "width": width,
        "height": height,
        "bytes": nbytes,
        "sha256": digest_of(dst),
        "iend": True,
        "trailer_bytes": IEND_TRAILER_BYTES,
    }))


if __name__ == "__main__":
    try:
        run()
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001 - report any failure as JSON
        fail(f"{type(exc).__name__}: {exc}")
