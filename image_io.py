"""
image_io.py - reading / writing image files byte by byte.

Natively supported (no imaging library, only `zlib` from the stdlib for PNG):
    PGM/PPM/PNM (P2,P3,P5,P6)   BMP (8/24/32-bit, uncompressed)   PNG (non-interlaced)
JPEG and other formats are decoded through Pillow *only if it is installed*
(decoding a JPEG by hand is far outside this course).  All processing is
still done by engine.py.
"""
import os
import struct
import zlib

from engine import Image


class UnsupportedFormat(Exception):
    pass


# ----------------------------------------------------------------- PNM -----

def _pnm_tokens(data):
    """Yield header tokens, skipping '#' comments; returns (tokens, pos)."""
    toks, i, n = [], 2, len(data)
    while len(toks) < 3 and i < n:
        if data[i:i + 1] == b"#":
            while i < n and data[i:i + 1] not in (b"\n", b"\r"):
                i += 1
        elif data[i:i + 1].isspace():
            i += 1
        else:
            j = i
            while j < n and not data[j:j + 1].isspace():
                j += 1
            toks.append(int(data[i:j]))
            i = j
    return toks, i


def read_pnm(path):
    data = open(path, "rb").read()
    magic = data[:2]
    if magic not in (b"P2", b"P3", b"P5", b"P6"):
        raise UnsupportedFormat("not a PNM file")
    ch = 3 if magic in (b"P3", b"P6") else 1
    if magic in (b"P2", b"P3"):                    # ASCII variants
        words = data.split()
        w, h, mx = int(words[1]), int(words[2]), int(words[3])
        vals = [int(x) for x in words[4:4 + w * h * ch]]
        px = bytearray(min(255, v * 255 // mx) for v in vals)
        return Image(w, h, ch, px)
    (w, h, mx), pos = _pnm_tokens(data)
    pos += 1                                       # single whitespace after maxval
    if mx < 256:
        px = bytearray(data[pos:pos + w * h * ch])
    else:                                          # 16-bit: keep the high byte
        px = bytearray(data[pos:pos + w * h * ch * 2:2])
    return Image(w, h, ch, px)


def to_pnm_bytes(img):
    """Binary P5/P6 bytes (also what Tk's PhotoImage understands directly)."""
    magic = b"P5" if img.channels == 1 else b"P6"
    return magic + b"\n%d %d\n255\n" % (img.width, img.height) + bytes(img.data)


def write_pnm(img, path):
    with open(path, "wb") as f:
        f.write(to_pnm_bytes(img))


# ----------------------------------------------------------------- BMP -----

def read_bmp(path):
    d = open(path, "rb").read()
    if d[:2] != b"BM":
        raise UnsupportedFormat("not a BMP file")
    off = struct.unpack_from("<I", d, 10)[0]
    hdr = struct.unpack_from("<I", d, 14)[0]
    w, h = struct.unpack_from("<ii", d, 18)
    bpp, comp = struct.unpack_from("<HI", d, 28)
    if comp not in (0, 3) or bpp not in (8, 24, 32):
        raise UnsupportedFormat("only uncompressed 8/24/32-bit BMP is supported")
    top_down = h < 0
    h = abs(h)
    palette = None
    if bpp == 8:
        pal = d[14 + hdr: off]
        palette = [(pal[i + 2], pal[i + 1], pal[i]) for i in range(0, len(pal) - 3, 4)]
    stride = ((w * bpp + 31) // 32) * 4
    rows = []
    for y in range(h):
        sy = y if top_down else h - 1 - y
        rows.append(d[off + sy * stride: off + sy * stride + w * bpp // 8])
    gray = bpp == 8 and all(r == g == b for r, g, b in palette)
    out = bytearray()
    for row in rows:
        if bpp == 8:
            if gray:
                out += bytes(palette[v][0] for v in row)
            else:
                for v in row:
                    out += bytes(palette[v])
        else:
            step = bpp // 8
            for i in range(0, len(row), step):          # BGR(A) -> RGB
                out += bytes((row[i + 2], row[i + 1], row[i]))
    return Image(w, h, 1 if gray else 3, out)


def write_bmp(img, path):
    """Gray images are written as 8-bit (grey palette), colour as 24-bit."""
    w, h, ch = img.width, img.height, img.channels
    bpp = 8 if ch == 1 else 24
    stride = ((w * bpp + 31) // 32) * 4
    pad = bytes(stride - w * bpp // 8)
    body = bytearray()
    for y in range(h - 1, -1, -1):
        row = img.data[y * w * ch:(y + 1) * w * ch]
        if ch == 3:
            row = bytes(b for i in range(0, len(row), 3) for b in (row[i + 2], row[i + 1], row[i]))
        body += row + pad
    palette = b"".join(bytes((v, v, v, 0)) for v in range(256)) if ch == 1 else b""
    off = 54 + len(palette)
    with open(path, "wb") as f:
        f.write(b"BM" + struct.pack("<IHHI", off + len(body), 0, 0, off))
        f.write(struct.pack("<IiiHHIIiiII", 40, w, h, 1, bpp, 0, len(body), 2835, 2835,
                            256 if ch == 1 else 0, 0))
        f.write(palette)
        f.write(body)


# ----------------------------------------------------------------- PNG -----

def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def read_png(path):
    d = open(path, "rb").read()
    if d[:8] != b"\x89PNG\r\n\x1a\n":
        raise UnsupportedFormat("not a PNG file")
    pos, idat, plte = 8, b"", None
    while pos < len(d):
        ln, typ = struct.unpack_from(">I4s", d, pos)
        body = d[pos + 8: pos + 8 + ln]
        if typ == b"IHDR":
            w, h, depth, ctype, _, _, interlace = struct.unpack(">IIBBBBB", body)
        elif typ == b"PLTE":
            plte = body
        elif typ == b"IDAT":
            idat += body
        elif typ == b"IEND":
            break
        pos += 12 + ln
    if interlace:
        raise UnsupportedFormat("interlaced PNG is not supported - re-save it without interlacing")
    nch = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ctype]
    bits = depth * nch
    bpp = max(1, bits // 8)
    stride = (w * bits + 7) // 8
    raw = zlib.decompress(idat)

    # --- undo the PNG row filters, byte by byte ---
    img_rows, prev = [], bytearray(stride)
    p = 0
    for _ in range(h):
        ft = raw[p]
        row = bytearray(raw[p + 1: p + 1 + stride])
        p += 1 + stride
        if ft == 1:
            for i in range(bpp, stride):
                row[i] = (row[i] + row[i - bpp]) & 255
        elif ft == 2:
            for i in range(stride):
                row[i] = (row[i] + prev[i]) & 255
        elif ft == 3:
            for i in range(stride):
                left = row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + ((left + prev[i]) >> 1)) & 255
        elif ft == 4:
            for i in range(stride):
                a = row[i - bpp] if i >= bpp else 0
                c = prev[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + _paeth(a, prev[i], c)) & 255
        img_rows.append(row)
        prev = row

    # --- turn rows into 8-bit samples ---
    out_ch = 1 if ctype in (0, 4) else 3
    out = bytearray()
    for row in img_rows:
        if depth == 8:
            samples = row
        elif depth == 16:
            samples = row[::2]
        else:                                           # 1,2,4 bit
            samples, mask = [], (1 << depth) - 1
            for byte in row:
                for s in range(8 - depth, -1, -depth):
                    samples.append((byte >> s) & mask)
            samples = samples[:w * nch]
            if ctype == 0:
                samples = [v * 255 // mask for v in samples]
        if ctype == 0:
            out += bytes(samples[:w])
        elif ctype == 4:
            out += bytes(samples[0:w * 2:2])
        elif ctype == 2:
            out += bytes(samples[:w * 3])
        elif ctype == 6:
            for i in range(0, w * 4, 4):
                out += bytes(samples[i:i + 3])
        else:                                           # palette
            for v in samples[:w]:
                out += plte[3 * v: 3 * v + 3]
    return Image(w, h, out_ch, out)


def png_bytes(img):
    """Encode an Image as PNG bytes in memory (used by the web UI)."""
    w, h, ch = img.width, img.height, img.channels
    raw = bytearray()
    for y in range(h):
        raw.append(0)                                   # filter type 0 (none)
        raw += img.data[y * w * ch:(y + 1) * w * ch]

    def chunk(typ, body):
        c = struct.pack(">I", len(body)) + typ + body
        return c + struct.pack(">I", zlib.crc32(typ + body) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0 if ch == 1 else 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
            + chunk(b"IEND", b""))


def write_png(img, path):
    with open(path, "wb") as f:
        f.write(png_bytes(img))


# ------------------------------------------------------------- dispatch ----

def load_image(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".pgm", ".ppm", ".pnm"):
        return read_pnm(path)
    if ext == ".bmp":
        return read_bmp(path)
    if ext == ".png":
        return read_png(path)
    try:                                                # optional: JPEG & co.
        from PIL import Image as PILImage
    except ImportError:
        raise UnsupportedFormat(
            "%s files need Pillow (pip install pillow) just to decode the file.\n"
            "Or convert the picture to PNG/BMP/PGM first." % ext)
    im = PILImage.open(path)
    im = im.convert("L") if im.mode in ("L", "1", "LA") else im.convert("RGB")
    return Image(im.width, im.height, 1 if im.mode == "L" else 3, bytearray(im.tobytes()))


def save_image(img, path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".pgm", ".ppm", ".pnm"):
        write_pnm(img, path)
    elif ext == ".bmp":
        write_bmp(img, path)
    elif ext == ".png" or ext == "":
        write_png(img, path if ext else path + ".png")
    else:
        raise UnsupportedFormat("save as .png, .bmp, .pgm or .ppm")
