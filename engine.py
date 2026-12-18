"""
engine.py  -  the DIP engine.

Everything here works on raw bytes / plain Python lists.  No numpy, PIL, OpenCV
or scipy is used for any processing.

Data model
----------
Image   : width, height, channels (1 = gray, 3 = RGB) and an interleaved
          ``bytearray`` of 8-bit samples (the "bytes" of the picture).
plane   : one channel as a flat row-major Python list (ints or floats).

Most of the work is done by ONE general function, :func:`spatial_filter`
(kernel matrix + edge-handling mode + optional non-linear reducer).  Every
filter in the lectures (mean, Gaussian, Laplacian, Sobel, median, ...) is just
a different call of that function - see operations.py.
"""
import math
import random

L = 256            # number of grey levels
EPS = 1e-6

# --------------------------------------------------------------------------
# Image container
# --------------------------------------------------------------------------


class Image:
    __slots__ = ("width", "height", "channels", "data")

    def __init__(self, width, height, channels=1, data=None):
        self.width, self.height, self.channels = width, height, channels
        self.data = data if data is not None else bytearray(width * height * channels)
        if len(self.data) != width * height * channels:
            raise ValueError("pixel buffer size does not match width*height*channels")

    def copy(self):
        return Image(self.width, self.height, self.channels, bytearray(self.data))

    def __repr__(self):
        return "Image(%dx%d, %d ch)" % (self.width, self.height, self.channels)


def split_planes(img):
    """Image -> list of planes (one flat list of ints per channel)."""
    c = img.channels
    return [list(img.data[k::c]) for k in range(c)]


def merge_planes(planes, width, height):
    """list of planes of ints 0..255 -> Image (interleaves byte by byte)."""
    c = len(planes)
    data = bytearray(width * height * c)
    for k, pl in enumerate(planes):
        data[k::c] = bytes(pl)
    return Image(width, height, c, data)


def to_gray(img):
    """RGB -> gray using the luminance weights 0.299 R + 0.587 G + 0.114 B."""
    if img.channels == 1:
        return img.copy()
    d, out = img.data, bytearray(img.width * img.height)
    j = 0
    for i in range(0, len(d), 3):
        out[j] = int(0.299 * d[i] + 0.587 * d[i + 1] + 0.114 * d[i + 2] + 0.5)
        j += 1
    return Image(img.width, img.height, 1, out)


def resize_nearest(img, new_w, new_h):
    """Nearest-neighbour resize (used for display zoom and for big images)."""
    new_w, new_h = max(1, int(new_w)), max(1, int(new_h))
    ch, w, h, src = img.channels, img.width, img.height, img.data
    xmap = [min(w - 1, int(x * w / new_w)) for x in range(new_w)]
    idx = [x * ch + k for x in xmap for k in range(ch)]
    out = bytearray()
    last_sy, last_row = -1, b""
    for y in range(new_h):
        sy = min(h - 1, int(y * h / new_h))
        if sy != last_sy:
            base = sy * w * ch
            last_row = bytes([src[base + i] for i in idx])
            last_sy = sy
        out += last_row
    return Image(new_w, new_h, ch, out)


# --------------------------------------------------------------------------
# Finishing a float plane into valid 8-bit values
# --------------------------------------------------------------------------

POST_MODES = ("clip", "abs", "normalize")


def finalize(plane, post="clip"):
    """float plane -> list of ints 0..255.

    clip      : round and clamp to [0,255]
    abs       : |value| then clamp   (good for derivative / edge filters)
    normalize : linearly map [min,max] -> [0,255] (shows signed results)
    """
    if post == "normalize":
        lo, hi = min(plane), max(plane)
        if hi - lo < 1e-12:
            return [0] * len(plane)
        k = 255.0 / (hi - lo)
        return [int((v - lo) * k + 0.5) for v in plane]
    if post == "abs":
        plane = [abs(v) for v in plane]
    return [0 if v <= 0 else (255 if v >= 255 else int(v + 0.5)) for v in plane]


# --------------------------------------------------------------------------
# Histograms and point operations (look-up tables)
# --------------------------------------------------------------------------


def histogram(plane):
    """counts[r] = number of pixels with intensity r."""
    h = [0] * L
    for v in plane:
        h[v] += 1
    return h


def normalized_histogram(counts):
    """p(r_k) = n_k / n."""
    n = float(sum(counts)) or 1.0
    return [c / n for c in counts]


def apply_lut(plane, lut):
    return [lut[v] for v in plane]


def _clamp8(v):
    return 0 if v <= 0 else (255 if v >= 255 else int(v + 0.5))


def lut_identity():
    return list(range(L))


def lut_negative():
    return [L - 1 - r for r in range(L)]                      # s = max - r


def lut_threshold(t):
    return [255 if r > t else 0 for r in range(L)]            # 1.0 / 0.0


def lut_log(c=0.0):
    """s = c*log(1+r).  c <= 0  ->  automatic c = 255/log(256)."""
    c = c if c > 0 else (L - 1) / math.log(L)
    return [_clamp8(c * math.log(1 + r)) for r in range(L)]


def lut_power(gamma, c=1.0):
    """s = c * r^gamma with r normalised to [0,1] (result scaled back to 0..255)."""
    return [_clamp8((L - 1) * c * ((r / (L - 1.0)) ** gamma)) for r in range(L)]


def lut_slice(lo, hi, keep_background=False, level=255, background=0):
    """Grey-level slicing: highlight [lo,hi] with `level`; the rest is either
    suppressed to `background` or maintained."""
    out = []
    for r in range(L):
        if lo <= r <= hi:
            out.append(level)
        else:
            out.append(r if keep_background else background)
    return out


def lut_stretch_full(rmin, rmax):
    """s = (r - rmin) * (L-1) / (rmax - rmin)"""
    if rmax <= rmin:
        return lut_identity()
    return [_clamp8((r - rmin) * (L - 1) / float(rmax - rmin)) for r in range(L)]


def lut_stretch_range(rmin, rmax, smin, smax):
    """s = (r - rmin) * (smax - smin) / (rmax - rmin) + smin"""
    if rmax <= rmin:
        return lut_identity()
    return [_clamp8((r - rmin) * (smax - smin) / float(rmax - rmin) + smin) for r in range(L)]


def lut_equalization(counts):
    """s_k = (L-1) * sum_{j<=k} n_j / n   (returns the transformation function)."""
    n = float(sum(counts)) or 1.0
    lut, running = [], 0
    for k in range(L):
        running += counts[k]
        lut.append(_clamp8((L - 1) * running / n))
    return lut


def bit_plane(plane, k):
    """Binary image of bit k (0 = LSB ... 7 = MSB), shown as 0 / 255."""
    return [255 if (v >> k) & 1 else 0 for v in plane]


def bit_planes_combined(plane, ks):
    """Rebuild the image from the chosen bit planes only."""
    mask = 0
    for k in ks:
        mask |= 1 << k
    return [v & mask for v in plane]


# --------------------------------------------------------------------------
# Kernel helpers
# --------------------------------------------------------------------------


def parse_number(tok):
    tok = tok.strip()
    if "/" in tok:
        a, b = tok.split("/", 1)
        return float(a) / float(b)
    return float(tok)


def parse_matrix(text):
    """'1 2 1; 2 4 2; 1 2 1'  or multi-line text (commas / spaces / fractions ok)
    -> list of rows of floats.  Raises ValueError when not rectangular."""
    rows = []
    for line in text.replace(";", "\n").replace("[", " ").replace("]", " ").splitlines():
        toks = [t for t in line.replace(",", " ").split() if t]
        if toks:
            rows.append([parse_number(t) for t in toks])
    if not rows:
        raise ValueError("empty matrix")
    if any(len(r) != len(rows[0]) for r in rows):
        raise ValueError("matrix rows must all have the same length")
    return rows


def matrix_to_text(m):
    return "\n".join(" ".join("%g" % v for v in row) for row in m)


def box_kernel(size, normalize=True):
    v = 1.0 / (size * size) if normalize else 1.0
    return [[v] * size for _ in range(size)]


def gaussian_kernel(size, sigma):
    """Sampled 2-D Gaussian, normalised to sum 1."""
    r = size // 2
    g = [[math.exp(-((x - r) ** 2 + (y - r) ** 2) / (2.0 * sigma * sigma))
          for x in range(size)] for y in range(size)]
    s = sum(sum(row) for row in g)
    return [[v / s for v in row] for row in g]


def normalize_kernel(m):
    s = sum(sum(r) for r in m)
    if abs(s) < 1e-12:
        return m
    return [[v / s for v in r] for r in m]


# --------------------------------------------------------------------------
# THE general spatial filter
# --------------------------------------------------------------------------

EDGE_MODES = ("pad", "extend", "wrap", "mirror", "crop", "omit")
EDGE_HELP = {
    "pad": "fill missing pixels with a constant (0 = black)",
    "extend": "replicate the border pixels",
    "wrap": "wrap around to the opposite side",
    "mirror": "reflect the image at its border",
    "crop": "only keep positions where the whole kernel fits (output is smaller)",
    "omit": "ignore missing neighbours (mean-like kernels are re-normalised)",
}


def _src_index(i, n, mode):
    """Where does out-of-range coordinate i come from? None = use pad value."""
    if 0 <= i < n:
        return i
    if mode == "extend":
        return 0 if i < 0 else n - 1
    if mode == "wrap":
        return i % n
    if mode == "mirror":
        if n == 1:
            return 0
        p = 2 * n - 2
        i %= p
        return i if i < n else p - i
    return None


def pad_plane(plane, w, h, top, bottom, left, right, mode, pad_value=0):
    """Return (padded flat list, padded width, padded height)."""
    pw, ph = w + left + right, h + top + bottom
    xs = [_src_index(x, w, mode) for x in range(-left, w + right)]
    out = []
    blank = [pad_value] * pw
    for y in range(-top, h + bottom):
        sy = _src_index(y, h, mode)
        if sy is None:
            out.extend(blank)
        else:
            base = sy * w
            out.extend([pad_value if sx is None else plane[base + sx] for sx in xs])
    return out, pw, ph


# ---- non-linear "reducers": take the neighbourhood values, return one value --

def r_mean(v):
    return sum(v) / len(v)


def r_median(v):
    s = sorted(v)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2.0


def r_min(v):
    return min(v)


def r_max(v):
    return max(v)


def r_midpoint(v):
    return (min(v) + max(v)) / 2.0


def r_geometric(v):
    if min(v) <= 0:
        return 0.0
    return math.exp(sum(math.log(x) for x in v) / len(v))


def r_harmonic(v):
    if min(v) <= 0:
        return 0.0
    return len(v) / sum(1.0 / x for x in v)


def make_contraharmonic(q):
    """sum(g^(Q+1)) / sum(g^Q): Q>0 removes pepper, Q<0 removes salt."""
    def f(v):
        v = [x if x > 0 else EPS for x in v]
        return sum(x ** (q + 1) for x in v) / sum(x ** q for x in v)
    return f


def make_alpha_trimmed(d):
    """Drop the d/2 lowest and d/2 highest values, average the rest."""
    k = int(d) // 2

    def f(v):
        s = sorted(v)
        if 2 * k >= len(s):
            return r_median(s)
        s = s[k:len(s) - k]
        return sum(s) / len(s)
    return f


REDUCERS = {
    "mean": r_mean, "median": r_median, "min": r_min, "max": r_max,
    "midpoint": r_midpoint, "geometric": r_geometric, "harmonic": r_harmonic,
}


def spatial_filter(plane, w, h, kernel, edge="pad", pad_value=0,
                   mode="correlation", reducer=None, progress=None):
    """
    Slide `kernel` over a plane and return (out_plane_of_floats, out_w, out_h).

    kernel   : list of rows (any kh x kw, even sizes allowed).  The centre is
               at (kh//2, kw//2).
    edge     : how to get the missing neighbours at the border (EDGE_MODES).
    mode     : 'correlation' (slide as is) or 'convolution' (flip kernel 180 deg).
    reducer  : None -> linear filter   e = sum(weight * pixel)
               callable(values) -> non-linear filter (median, min, ...).  Only
               kernel entries != 0 take part, so the kernel is also the *shape*
               of the window (ones = included).
    """
    kh, kw = len(kernel), len(kernel[0])
    if mode == "convolution":
        kernel = [row[::-1] for row in kernel[::-1]]
    top, left = kh // 2, kw // 2
    bottom, right = kh - 1 - top, kw - 1 - left

    if edge == "omit":
        return _filter_omit(plane, w, h, kernel, top, left, reducer, progress)

    if edge == "crop":
        ow, oh = w - kw + 1, h - kh + 1
        if ow <= 0 or oh <= 0:
            raise ValueError("image is smaller than the filter")
        src, pw = plane, w
    else:
        ow, oh = w, h
        src, pw, _ = pad_plane(plane, w, h, top, bottom, left, right, edge, pad_value)

    taps = [(dy * pw + dx, kernel[dy][dx])
            for dy in range(kh) for dx in range(kw) if kernel[dy][dx] != 0]
    out = []
    for y in range(oh):
        rb = y * pw
        if reducer is None:                       # ---- linear: sum of w * pixel
            acc = [0.0] * ow
            for off, wt in taps:
                s0 = rb + off
                acc = [a + wt * v for a, v in zip(acc, src[s0:s0 + ow])]
            out.extend(acc)
        else:                                     # ---- non-linear: reduce window
            cols = [src[rb + off: rb + off + ow] for off, _ in taps]
            out.extend([reducer(vals) for vals in zip(*cols)])
        if progress and (y & 15) == 0:
            progress(y / float(oh))
    return out, ow, oh


def _filter_omit(plane, w, h, kernel, top, left, reducer, progress):
    """Border mode 'omit': neighbours outside the image are simply skipped."""
    kh, kw = len(kernel), len(kernel[0])
    taps = [(dy - top, dx - left, kernel[dy][dx])
            for dy in range(kh) for dx in range(kw) if kernel[dy][dx] != 0]
    total = sum(t[2] for t in taps)
    out = []
    for y in range(h):
        for x in range(w):
            vals, used = [], 0.0
            for dy, dx, wt in taps:
                yy, xx = y + dy, x + dx
                if 0 <= yy < h and 0 <= xx < w:
                    vals.append((wt, plane[yy * w + xx]))
                    used += wt
            if reducer is not None:
                out.append(reducer([v for _, v in vals]) if vals else 0.0)
            else:
                s = sum(wt * v for wt, v in vals)
                if abs(total) > 1e-9 and abs(used) > 1e-9 and abs(used - total) > 1e-12:
                    s *= total / used                 # keep the overall gain
                out.append(s)
        if progress and (y & 15) == 0:
            progress(y / float(h))
    return out, w, h


def adaptive_median(plane, w, h, smax=7, edge="extend", pad_value=0, progress=None):
    """Adaptive median filter (lecture 6): window grows 3,5,... up to smax until
    the median is not an impulse; then keep the pixel if it is not an impulse."""
    r = smax // 2
    src, pw, _ = pad_plane(plane, w, h, r, r, r, r, edge if edge in ("pad", "extend", "wrap", "mirror") else "extend", pad_value)
    out = []
    for y in range(h):
        for x in range(w):
            z = plane[y * w + x]
            s, res = 3, None
            while True:
                rr = s // 2
                vals = []
                for yy in range(y + r - rr, y + r + rr + 1):
                    b = yy * pw
                    vals.extend(src[b + x + r - rr: b + x + r + rr + 1])
                vals.sort()
                zmin, zmax, zmed = vals[0], vals[-1], vals[len(vals) // 2]
                if zmin < zmed < zmax:            # stage A passed
                    res = z if zmin < z < zmax else zmed
                    break
                s += 2
                if s > smax:
                    res = zmed
                    break
            out.append(res)
        if progress and (y & 15) == 0:
            progress(y / float(h))
    return out, w, h


# --------------------------------------------------------------------------
# Applying a filter to a whole (possibly colour) image
# --------------------------------------------------------------------------


def filter_planes(img, kernel, edge="pad", pad_value=0, mode="correlation",
                  reducer=None, progress=None):
    """Return (list of float planes, out_w, out_h) - raw, not clamped yet."""
    planes, n = split_planes(img), img.channels
    out_planes, ow, oh = [], img.width, img.height
    for c, pl in enumerate(planes):
        cb = (lambda f, c=c: progress((c + f) / n)) if progress else None
        res, ow, oh = spatial_filter(pl, img.width, img.height, kernel, edge,
                                     pad_value, mode, reducer, cb)
        out_planes.append(res)
    return out_planes, ow, oh


def filter_image(img, kernel, edge="pad", pad_value=0, mode="correlation",
                 reducer=None, post="clip", progress=None):
    """Convenience: spatial_filter on every channel -> finished Image."""
    planes, ow, oh = filter_planes(img, kernel, edge, pad_value, mode, reducer, progress)
    return merge_planes([finalize(p, post) for p in planes], ow, oh)


def combine_planes(a, b, how="magnitude"):
    """Combine two float planes of equal size (e.g. Sobel X and Y)."""
    if how == "magnitude":
        return [math.sqrt(x * x + y * y) for x, y in zip(a, b)]
    if how == "abs_sum":
        return [abs(x) + abs(y) for x, y in zip(a, b)]
    if how == "add":
        return [x + y for x, y in zip(a, b)]
    if how == "subtract":
        return [x - y for x, y in zip(a, b)]
    raise ValueError(how)


# --------------------------------------------------------------------------
# Noise models (lecture 6):  g = f + eta
# --------------------------------------------------------------------------


def noise_salt_pepper(plane, p_salt, p_pepper, rng=random):
    out = list(plane)
    for i in range(len(out)):
        u = rng.random()
        if u < p_pepper:
            out[i] = 0
        elif u < p_pepper + p_salt:
            out[i] = 255
    return out


def noise_gaussian(plane, mean, sigma, rng=random):
    """I + Noise,  Noise ~ N(mean, sigma^2)."""
    return [v + rng.gauss(mean, sigma) for v in plane]


def noise_speckle(plane, sigma, rng=random):
    """I * (1 + Noise)."""
    return [v * (1.0 + rng.gauss(0.0, sigma)) for v in plane]


def noise_periodic(plane, w, h, amplitude, freq_x, freq_y, phase=0.0):
    """I + A*sin(2*pi*(fx*x/w + fy*y/h) + phase): sinusoidal interference."""
    out = []
    two_pi = 2 * math.pi
    for y in range(h):
        py = freq_y * y / float(h)
        for x in range(w):
            out.append(plane[y * w + x] +
                       amplitude * math.sin(two_pi * (freq_x * x / float(w) + py) + phase))
    return out


# --------------------------------------------------------------------------
# Lecture 8: basic global thresholding
# --------------------------------------------------------------------------


def global_threshold(counts, t0=None, delta=0.5, max_iter=100):
    """Basic global thresholding (iterative) - works on the histogram.

    1. T = initial estimate (default: average grey level)
    2. G1 = pixels > T,  G2 = pixels <= T
    3. mu1, mu2 = mean grey level of G1 and of G2
    4. T = (mu1 + mu2) / 2
    5. repeat 2-4 until T changes by less than `delta`  (the lecture's T_inf)

    Returns (T, [T0, T1, T2, ...]) - the history shows how T converged.
    """
    n = sum(counts)
    if n == 0:
        return 127.5, [127.5]
    t = float(t0) if t0 is not None else sum(r * c for r, c in enumerate(counts)) / float(n)
    history = [t]
    for _ in range(int(max_iter)):
        s1 = n1 = s2 = n2 = 0
        for r, c in enumerate(counts):
            if r > t:
                s1 += r * c
                n1 += c
            else:
                s2 += r * c
                n2 += c
        if n1 == 0 or n2 == 0:            # everything on one side: nothing to split
            break
        new_t = (s1 / float(n1) + s2 / float(n2)) / 2.0
        history.append(new_t)
        done = abs(new_t - t) < delta
        t = new_t
        if done:
            break
    return t, history


def class_means(counts, t):
    """(mu1, mu2): mean grey level of G1 (> t) and G2 (<= t); None if a group is empty."""
    s1 = n1 = s2 = n2 = 0
    for r, c in enumerate(counts):
        if r > t:
            s1 += r * c
            n1 += c
        else:
            s2 += r * c
            n2 += c
    return (s1 / float(n1) if n1 else None), (s2 / float(n2) if n2 else None)


def lut_multi_threshold(t1, t2, levels=(0, 128, 255)):
    """Two thresholds -> three regions:  r<=T1 | T1<r<=T2 | r>T2  (multi-modal histograms)."""
    lo, mid, hi = levels
    return [lo if r <= t1 else (mid if r <= t2 else hi) for r in range(L)]


def multi_thresholds_auto(counts, delta=0.5, max_iter=100):
    """T1, T2 for a three-peak histogram - the lecture's iterative algorithm with THREE groups.

    Start with T1 = (r_min + mean)/2 and T2 = (mean + r_max)/2, then repeat:
        G1 = r <= T1,  G2 = T1 < r <= T2,  G3 = r > T2
        mu1, mu2, mu3 = mean grey level of each group
        T1 = (mu1 + mu2)/2,  T2 = (mu2 + mu3)/2
    until both thresholds change by less than `delta`.
    """
    n = sum(counts)
    if n == 0:
        return 85.0, 170.0
    levels = [r for r, c in enumerate(counts) if c]
    mean = sum(r * c for r, c in enumerate(counts)) / float(n)
    t1, t2 = (levels[0] + mean) / 2.0, (mean + levels[-1]) / 2.0
    for _ in range(int(max_iter)):
        sums, cnts = [0, 0, 0], [0, 0, 0]
        for r, c in enumerate(counts):
            k = 0 if r <= t1 else (1 if r <= t2 else 2)
            sums[k] += r * c
            cnts[k] += c
        mu = [sums[k] / float(cnts[k]) if cnts[k] else None for k in range(3)]
        n1 = (mu[0] + mu[1]) / 2.0 if mu[0] is not None and mu[1] is not None else t1
        n2 = (mu[1] + mu[2]) / 2.0 if mu[1] is not None and mu[2] is not None else t2
        done = abs(n1 - t1) < delta and abs(n2 - t2) < delta
        t1, t2 = n1, n2
        if done:
            break
    return t1, t2


def adaptive_threshold(plane, w, h, blocks=4, min_sep=30, max_depth=1, min_block=8,
                       delta=0.5, progress=None):
    """Basic adaptive thresholding: the image is cut into blocks (sub-images) and each
    block gets its OWN threshold from the global algorithm.

    A block is 'good' when its two groups are clearly separated (mu1 - mu2 >= min_sep),
    i.e. it really contains object AND background.  A troublesome block (no clear
    split) is subdivided into four, up to `max_depth` times.  Blocks that are still
    not good (uniform: all background or all object) borrow the threshold of the
    nearest good block, so the threshold follows the illumination.

    Returns (binary plane of 0/255, stats dict).
    """
    blocks = max(1, min(int(blocks), w, h))
    xs = [int(round(i * w / float(blocks))) for i in range(blocks + 1)]
    ys = [int(round(i * h / float(blocks))) for i in range(blocks + 1)]
    gt = global_threshold(histogram(plane), delta=delta)[0]
    leaves = []                                    # [x0, x1, y0, y1, T or None]

    def block_counts(x0, x1, y0, y1):
        cnt = [0] * L
        for y in range(y0, y1):
            for v in plane[y * w + x0: y * w + x1]:
                cnt[v] += 1
        return cnt

    def visit(x0, x1, y0, y1, depth):
        if x1 <= x0 or y1 <= y0:
            return
        cnt = block_counts(x0, x1, y0, y1)
        t, _ = global_threshold(cnt, delta=delta)
        mu1, mu2 = class_means(cnt, t)
        if mu1 is not None and mu2 is not None and mu1 - mu2 >= min_sep:
            leaves.append([x0, x1, y0, y1, t])
        elif depth < max_depth and (x1 - x0) >= 2 * min_block and (y1 - y0) >= 2 * min_block:
            mx, my = (x0 + x1) // 2, (y0 + y1) // 2
            for a, b, c, d in ((x0, mx, y0, my), (mx, x1, y0, my), (x0, mx, my, y1), (mx, x1, my, y1)):
                visit(a, b, c, d, depth + 1)
            stats["subdivided"] += 1
        else:
            leaves.append([x0, x1, y0, y1, None])

    stats = {"blocks": 0, "subdivided": 0, "own": 0, "borrowed": 0, "global_T": gt}
    for j in range(blocks):
        for i in range(blocks):
            visit(xs[i], xs[i + 1], ys[j], ys[j + 1], 0)
        if progress:
            progress(0.5 * (j + 1) / blocks)
    good = [lf for lf in leaves if lf[4] is not None]
    out = [0] * (w * h)
    for n, (x0, x1, y0, y1, t) in enumerate(leaves):
        if t is None:                              # borrow from the nearest good block
            if good:
                cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
                t = min(good, key=lambda g: ((g[0] + g[1]) / 2.0 - cx) ** 2 + ((g[2] + g[3]) / 2.0 - cy) ** 2)[4]
            else:
                t = gt
            stats["borrowed"] += 1
        else:
            stats["own"] += 1
        for y in range(y0, y1):
            base = y * w
            out[base + x0: base + x1] = [255 if v > t else 0 for v in plane[base + x0: base + x1]]
        if progress:
            progress(0.5 + 0.5 * (n + 1) / len(leaves))
    stats["blocks"] = len(leaves)
    return out, stats


# --------------------------------------------------------------------------
# Lecture 9: binary morphology  (1 = object pixel, 0 = background)
# --------------------------------------------------------------------------


def morph(mask, w, h, se, op, progress=None):
    """Erosion or dilation of a 0/1 plane by a structuring element.

    se : list of rows; every entry != 0 belongs to the SE, origin = centre.
    op : 'erode'  -> 1 where the SE FITS  (all its pixels cover object pixels)
         'dilate' -> 1 where the SE HITS  (any of its pixels covers an object pixel)
    Pixels outside the image count as background.
    (Same sliding-window idea as spatial_filter, built on the same pad_plane.)
    """
    kh, kw = len(se), len(se[0])
    top, left = kh // 2, kw // 2
    src, pw, _ = pad_plane(mask, w, h, top, kh - 1 - top, left, kw - 1 - left, "pad", 0)
    taps = [dy * pw + dx for dy in range(kh) for dx in range(kw) if se[dy][dx] != 0]
    if not taps:
        raise ValueError("The structuring element is empty - put at least one non-zero value in it.")
    erode = op == "erode"
    out = []
    for y in range(h):
        rb = y * pw
        acc = src[rb + taps[0]: rb + taps[0] + w]
        for off in taps[1:]:
            row = src[rb + off: rb + off + w]
            acc = [a & b for a, b in zip(acc, row)] if erode else [a | b for a, b in zip(acc, row)]
        out.extend(acc)
        if progress and (y & 15) == 0:
            progress(y / float(h))
    return out


def morph_open(mask, w, h, se, progress=None):
    """Opening  f o s = (f erode s) dilate s."""
    return morph(morph(mask, w, h, se, "erode", progress), w, h, se, "dilate", progress)


def morph_close(mask, w, h, se, progress=None):
    """Closing  f . s = (f dilate s) erode s."""
    return morph(morph(mask, w, h, se, "dilate", progress), w, h, se, "erode", progress)


def mask_difference(a, b):
    """Set difference A - B for two 0/1 planes."""
    return [x & (1 - y) for x, y in zip(a, b)]
