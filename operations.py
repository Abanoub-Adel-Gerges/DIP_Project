"""
operations.py - every lecture topic as an `Operation` (title, parameters, run()).

The GUI builds its menu tree and parameter forms automatically from the
OPERATIONS list below, so adding a topic = adding one entry here.

Notice how little code the filters need: they all call the same
engine.filter_image()/spatial_filter() with a different kernel / reducer.
"""
import time

import engine as E

LECTURES = {
    2: "Lecture 2 - Histograms & contrast",
    3: "Lecture 3 - Intensity transformations",
    4: "Lecture 4 - Spatial filtering",
    5: "Lecture 5 - Derivatives & sharpening",
    6: "Lecture 6 - Noise & restoration",
    7: "Lecture 7 - Detection (points, lines, edges)",
    8: "Lecture 8 - Thresholding",
    9: "Lecture 9 - Morphology",
}


class Result:
    def __init__(self, image, transform=None, info=""):
        self.image = image
        self.transform = transform      # 256-entry LUT (transformation function) or None
        self.info = info


class Operation:
    def __init__(self, key, title, lectures, params, run, desc="",
                 uses_border=False, post_default="clip", kernel_text=None):
        self.key, self.title = key, title
        self.lectures = tuple(lectures) if isinstance(lectures, (tuple, list)) else (lectures,)
        self.params, self.run, self.desc = params, run, desc
        self.uses_border, self.post_default = uses_border, post_default
        self.kernel_text = kernel_text           # shown in the GUI for fixed-kernel ops


def P(name, label, kind, default, **kw):
    d = dict(name=name, label=label, kind=kind, default=default)
    d.update(kw)
    return d


def _border(p):
    return dict(edge=p.get("edge", "pad"), pad_value=p.get("pad_value", 0),
                mode=p.get("conv_mode", "correlation"))


# ---------------------------------------------------------------- helpers --

def _all_values_plane(img):
    return list(img.data)                       # every byte of the image


def _point_op(img, lut, info=""):
    """Apply one look-up table to every byte of the image."""
    planes = [E.apply_lut(pl, lut) for pl in E.split_planes(img)]
    return Result(E.merge_planes(planes, img.width, img.height), transform=lut, info=info)


def _linear(img, p, kernel, post=None):
    b = _border(p)
    out = E.filter_image(img, kernel, b["edge"], b["pad_value"], b["mode"], None,
                         post or p.get("post", "clip"), p.get("_progress"))
    return Result(out, info="kernel %dx%d, border=%s" % (len(kernel), len(kernel[0]), b["edge"]))


def _nonlinear(img, p, reducer, size, shape=None):
    kernel = shape or [[1] * size for _ in range(size)]      # 1 = pixel takes part
    b = _border(p)
    out = E.filter_image(img, kernel, b["edge"], b["pad_value"], b["mode"], reducer,
                         p.get("post", "clip"), p.get("_progress"))
    return Result(out, info="window %dx%d, border=%s" % (len(kernel), len(kernel[0]), b["edge"]))


SIZE = P("size", "Window size", "int", 3, min=1, max=51)


# ---------------------------------------------------------- Lecture 2 ------

def run_stretch_full(img, p):
    lo, hi = min(img.data), max(img.data)
    return _point_op(img, E.lut_stretch_full(lo, hi),
                     "r_min=%d, r_max=%d  ->  0..255" % (lo, hi))


def run_stretch_range(img, p):
    lo = p["rmin"] if p["rmin"] >= 0 else min(img.data)
    hi = p["rmax"] if p["rmax"] >= 0 else max(img.data)
    return _point_op(img, E.lut_stretch_range(lo, hi, p["smin"], p["smax"]),
                     "[%d,%d] -> [%d,%d]" % (lo, hi, p["smin"], p["smax"]))


def run_equalize(img, p):
    # one transformation for all channels (keeps colours consistent)
    lut = E.lut_equalization(E.histogram(_all_values_plane(img)))
    return _point_op(img, lut, "s_k = (L-1) * cumulative(n_j / n)")


# ---------------------------------------------------------- Lecture 3 ------

def run_identity(img, p):
    return _point_op(img, E.lut_identity(), "s = r")


def run_negative(img, p):
    return _point_op(img, E.lut_negative(), "s = 255 - r")


def run_threshold(img, p):
    return _point_op(img, E.lut_threshold(p["t"]), "s = 255 if r > %d else 0" % p["t"])


def run_log(img, p):
    return _point_op(img, E.lut_log(p["c"]), "s = c * log(1 + r)")


def run_power(img, p):
    return _point_op(img, E.lut_power(p["gamma"], p["c"]), "s = c * r^gamma  (r in 0..1)")


def run_slice(img, p):
    lo, hi = min(p["lo"], p["hi"]), max(p["lo"], p["hi"])
    return _point_op(img, E.lut_slice(lo, hi, p["keep"], p["level"], p["bg"]),
                     "highlight [%d,%d]" % (lo, hi))


def run_bitplane(img, p):
    if p["mode"].startswith("Single"):
        ks = [p["plane"]]
        planes = [E.bit_plane(pl, p["plane"]) for pl in E.split_planes(img)]
        info = "bit plane b%d" % p["plane"]
    else:
        try:
            ks = sorted({int(t) for t in p["planes"].replace(",", " ").split()}, reverse=True)
        except ValueError:
            raise ValueError("Planes must be numbers 0-7, e.g. '7 6 5'")
        if not ks or min(ks) < 0 or max(ks) > 7:
            raise ValueError("Planes must be numbers between 0 and 7")
        planes = [E.bit_planes_combined(pl, ks) for pl in E.split_planes(img)]
        info = "kept planes " + ",".join("b%d" % k for k in ks)
    return Result(E.merge_planes(planes, img.width, img.height), info=info)


# ---------------------------------------------------------- Lecture 4 ------

def run_general_filter(img, p):
    kernel = E.parse_matrix(p["matrix"])
    func = p["function"]
    if func.startswith("Weighted"):
        if p["normalize"]:
            kernel = E.normalize_kernel(kernel)
        return _linear(img, p, kernel)
    red = {"Median": E.r_median, "Min": E.r_min, "Max": E.r_max,
           "Midpoint": E.r_midpoint, "Mean": E.r_mean}[func]
    return _nonlinear(img, p, red, 0, shape=kernel)


def run_mean(img, p):
    return _linear(img, p, E.box_kernel(p["size"]))


def run_gaussian(img, p):
    return _linear(img, p, E.gaussian_kernel(p["size"], p["sigma"]))


def _order_stat(reducer):
    return lambda img, p: _nonlinear(img, p, reducer, p["size"])


# ---------------------------------------------------------- Lecture 5 ------

def run_laplacian_subtract(img, p):
    """g = f - laplacian(f)  (the formula version of the sharpening kernel)."""
    b = _border(p)
    lap = [[0, 1, 0], [1, -4, 1], [0, 1, 0]]
    laps, ow, oh = E.filter_planes(img, lap, b["edge"], b["pad_value"], b["mode"],
                                   progress=p.get("_progress"))
    planes = []
    for f, l in zip(E.split_planes(img), laps):
        if b["edge"] == "crop":                      # keep f aligned with cropped laplacian
            f = [f[(y + 1) * img.width + x + 1] for y in range(oh) for x in range(ow)]
        planes.append(E.finalize(E.combine_planes(f, l, "subtract"), "clip"))
    return Result(E.merge_planes(planes, ow, oh), info="g = f - laplacian(f)")


def _gradient_op(kx, ky):
    def run(img, p):
        b = _border(p)
        gx, ow, oh = E.filter_planes(img, kx, b["edge"], b["pad_value"], b["mode"])
        gy, _, _ = E.filter_planes(img, ky, b["edge"], b["pad_value"], b["mode"])
        how = "magnitude" if p["combine"].startswith("sqrt") else "abs_sum"
        planes = [E.finalize(E.combine_planes(a, c, how), p.get("post", "normalize"))
                  for a, c in zip(gx, gy)]
        return Result(E.merge_planes(planes, ow, oh), info="Gx and Gy filtered separately, then combined")
    return run


# ---------------------------------------------------------- Lecture 6 ------

def run_noise(img, p):
    import random
    rng = random.Random(p["seed"] if p["seed"] >= 0 else None)
    kind, w, h = p["type"], img.width, img.height
    out = []
    for pl in E.split_planes(img):
        if kind.startswith("Salt"):
            res = E.noise_salt_pepper(pl, p["p_salt"], p["p_pepper"], rng)
        elif kind.startswith("Gaussian"):
            res = E.noise_gaussian(pl, p["mean"], p["sigma"], rng)
        elif kind.startswith("Speckle"):
            res = E.noise_speckle(pl, p["sigma"], rng)
        else:
            res = E.noise_periodic(pl, w, h, p["amp"], p["fx"], p["fy"])
        out.append(E.finalize(res, "clip"))
    return Result(E.merge_planes(out, w, h), info=kind)


def run_geometric(img, p):
    return _nonlinear(img, p, E.r_geometric, p["size"])


def run_harmonic(img, p):
    return _nonlinear(img, p, E.r_harmonic, p["size"])


def run_contraharmonic(img, p):
    return _nonlinear(img, p, E.make_contraharmonic(p["q"]), p["size"])


def run_alpha(img, p):
    return _nonlinear(img, p, E.make_alpha_trimmed(p["d"]), p["size"])


def run_adaptive_median(img, p):
    b = _border(p)
    planes = []
    n = img.channels
    for c, pl in enumerate(E.split_planes(img)):
        cb = (lambda f, c=c: p["_progress"]((c + f) / n)) if p.get("_progress") else None
        res, _, _ = E.adaptive_median(pl, img.width, img.height, p["smax"], b["edge"], b["pad_value"], cb)
        planes.append(E.finalize(res, "clip"))
    return Result(E.merge_planes(planes, img.width, img.height), info="S_max = %d" % p["smax"])


# ---------------------------------------------------------- Lecture 8 ------

def run_global_threshold(img, p):
    gray = E.to_gray(img)
    plane = list(gray.data)
    t0 = None if p["init"].startswith("Mean") else float(p["t0"])
    t, path = E.global_threshold(E.histogram(plane), t0, p["delta"], p["max_iter"])
    lut = E.lut_threshold(t)
    out = E.merge_planes([E.apply_lut(plane, lut)], gray.width, gray.height)
    shown = " \u2192 ".join("%.1f" % v for v in path[:8]) + (" \u2192 \u2026" if len(path) > 8 else "")
    return Result(out, transform=lut,
                  info="T = %.2f after %d iteration(s):  %s" % (t, len(path) - 1, shown))


def run_multi_threshold(img, p):
    gray = E.to_gray(img)
    plane = list(gray.data)
    if p["mode"].startswith("Automatic"):
        t1, t2 = E.multi_thresholds_auto(E.histogram(plane))
    else:
        t1, t2 = sorted((p["t1"], p["t2"]))
    lut = E.lut_multi_threshold(t1, t2)
    out = E.merge_planes([E.apply_lut(plane, lut)], gray.width, gray.height)
    return Result(out, transform=lut,
                  info="T1 = %.1f, T2 = %.1f  \u2192  dark = 0, middle = 128, bright = 255" % (t1, t2))


def run_adaptive_threshold(img, p):
    gray = E.to_gray(img)
    out, st = E.adaptive_threshold(list(gray.data), gray.width, gray.height, p["blocks"], p["min_sep"],
                                   p["depth"], 8, 0.5, p.get("_progress"))
    return Result(E.merge_planes([out], gray.width, gray.height),
                  info="%d block(s): %d own threshold, %d borrowed from a neighbour, %d subdivided "
                       "(global T would be %.1f)" % (st["blocks"], st["own"], st["borrowed"],
                                                      st["subdivided"], st["global_T"]))


# ---------------------------------------------------------- Lecture 9 ------

OBJECT_CHOICES = ["White (bright pixels)", "Black (dark pixels)"]
BINARIZE = P("thr", "Binarize input at  (-1 = automatic, lecture 8 algorithm)", "int", -1, min=-1, max=255)
OBJECT = P("object", "Object pixels are", "choice", OBJECT_CHOICES[0], choices=OBJECT_CHOICES)
SE_PARAM = P("se", "Structuring element (non-zero = part of the SE, origin = centre)", "matrix", "1 1 1\n1 1 1\n1 1 1")


def _object_mask(img, p):
    """Segment first (morphology works on bi-level images): returns (mask, w, h, bright, info)."""
    gray = E.to_gray(img)
    plane = list(gray.data)
    if p["thr"] < 0:
        t, _ = E.global_threshold(E.histogram(plane))
        how = "auto T=%.1f" % t
    else:
        t, how = p["thr"], "T=%d" % p["thr"]
    bright = p["object"].startswith("White")
    mask = [1 if (v > t) == bright else 0 for v in plane]      # object = 1
    return mask, gray.width, gray.height, bright, how


def _show_objects(mask, w, h, bright):
    """Objects keep their colour (white or black) on the opposite background."""
    return E.merge_planes([[255 if (m == 1) == bright else 0 for m in mask]], w, h)


def _show_edges(mask, w, h):
    return E.merge_planes([[255 if m else 0 for m in mask]], w, h)      # white lines on black


def _morph_op(fn, label):
    def run(img, p):
        se = E.parse_matrix(p["se"])
        mask, w, h, bright, how = _object_mask(img, p)
        out = fn(mask, w, h, se, p.get("_progress"))
        return Result(_show_objects(out, w, h, bright),
                      info="%s \u00b7 binarized (%s) \u00b7 SE %dx%d \u00b7 %d \u2192 %d object pixels"
                           % (label, how, len(se), len(se[0]), sum(mask), sum(out)))
    return run


def run_boundary(img, p):
    se = E.parse_matrix(p["se"])
    mask, w, h, _, how = _object_mask(img, p)
    eroded = E.morph(mask, w, h, se, "erode", p.get("_progress"))
    edge = E.mask_difference(mask, eroded)
    return Result(_show_edges(edge, w, h), info="\u03b2(A) = A \u2212 (A \u2296 B) \u00b7 binarized (%s) \u00b7 %d boundary pixels"
                  % (how, sum(edge)))


def run_morph_edges(img, p):
    se = E.parse_matrix(p["se"])
    mask, w, h, _, how = _object_mask(img, p)
    prog = p.get("_progress")
    v = p["variant"]
    if v.startswith("Dilated \u2212 Original"):
        edge = E.mask_difference(E.morph(mask, w, h, se, "dilate", prog), mask)
    elif v.startswith("Original \u2212 Eroded"):
        edge = E.mask_difference(mask, E.morph(mask, w, h, se, "erode", prog))
    else:
        edge = E.mask_difference(E.morph(mask, w, h, se, "dilate", prog), E.morph(mask, w, h, se, "erode", prog))
    return Result(_show_edges(edge, w, h), info="%s \u00b7 binarized (%s) \u00b7 %d edge pixels" % (v, how, sum(edge)))


# =========================================================== registry ======

OPERATIONS = []


def add(op):
    OPERATIONS.append(op)


# ---- Lecture 2
add(Operation("stretch_full", "Contrast stretching - full scale", (2,), [], run_stretch_full,
              "s = (r - r_min) * (L-1) / (r_max - r_min)"))
add(Operation("stretch_range", "Contrast stretching - specific range", (2,), [
    P("smin", "s_min (output low)", "int", 50, min=0, max=255),
    P("smax", "s_max (output high)", "int", 200, min=0, max=255),
    P("rmin", "r_min (-1 = image min)", "int", -1, min=-1, max=255),
    P("rmax", "r_max (-1 = image max)", "int", -1, min=-1, max=255)], run_stretch_range,
    "s = (r - r_min) * (s_max - s_min) / (r_max - r_min) + s_min"))
add(Operation("equalize", "Histogram equalization", (2,), [], run_equalize,
              "s_k = (L-1) * sum_{j<=k} n_j / n   (open the histogram window to see the transformation function)"))

# ---- Lecture 3
add(Operation("identity", "Identity  (s = r)", (3,), [], run_identity, "Leaves the image unchanged."))
add(Operation("negative", "Negative  (s = max - r)", (3,), [], run_negative))
add(Operation("threshold", "Thresholding", (3, 8), [P("t", "Threshold", "int", 128, min=0, max=255)],
              run_threshold, "s = 255 if r > T else 0"))
add(Operation("log", "Log transform  (s = c log(1+r))", (3,),
              [P("c", "c  (0 = automatic 255/log256)", "float", 0.0, min=0, max=500, step=1)], run_log,
              "Expands dark values, compresses bright ones."))
add(Operation("power", "Power law  (s = c r^gamma)", (3,), [
    P("c", "c", "float", 1.0, min=0, max=10, step=0.1),
    P("gamma", "gamma", "float", 0.5, min=0.01, max=10, step=0.05)], run_power,
    "gamma<1 brightens, gamma>1 darkens."))
add(Operation("slice", "Grey-level slicing", (3,), [
    P("lo", "Range low", "int", 100, min=0, max=255),
    P("hi", "Range high", "int", 180, min=0, max=255),
    P("level", "Highlight level", "int", 255, min=0, max=255),
    P("keep", "Maintain other levels (else suppress)", "bool", False),
    P("bg", "Suppressed level", "int", 0, min=0, max=255, when=("keep", [False]))],
    run_slice, "Highlights a band of intensities; the rest is suppressed or maintained."))
add(Operation("bitplane", "Bit-plane slicing", (3,), [
    P("mode", "Mode", "choice", "Single plane", choices=["Single plane", "Keep selected planes"]),
    P("plane", "Plane (0=LSB ... 7=MSB)", "int", 7, min=0, max=7, when=("mode", ["Single plane"])),
    P("planes", "Planes to keep (e.g. 7 6 5)", "text", "7 6 5", when=("mode", ["Keep selected planes"]))],
    run_bitplane, "MSB planes carry the structure, LSB planes mostly noise."))

# ---- Lecture 4
add(Operation("filter", "General spatial filter (your matrix)", (4,), [
    P("matrix", "Filter matrix", "matrix", "1 1 1\n1 1 1\n1 1 1"),
    P("function", "Function", "choice", "Weighted sum (linear)",
      choices=["Weighted sum (linear)", "Median", "Min", "Max", "Midpoint", "Mean"]),
    P("normalize", "Divide matrix by its sum", "bool", True, when=("function", ["Weighted sum (linear)"]))],
    run_general_filter,
    "Any x*y matrix. For Median/Min/Max/Midpoint the non-zero entries define the window shape.",
    uses_border=True))
add(Operation("mean", "Average (mean) filter  NxN", (4, 6), [SIZE], run_mean,
              "Every weight = 1/N^2 (slide: 3x3 all 1/9).  Arithmetic mean filter of lecture 6.",
              uses_border=True))
add(Operation("gaussian", "Gaussian smoothing  (size, sigma)", (4,), [
    SIZE, P("sigma", "Sigma", "float", 1.0, min=0.1, max=20, step=0.1)], run_gaussian,
    "Weighted average: nearby pixels count more.", uses_border=True))
add(Operation("median", "Median", (4, 6), [SIZE], _order_stat(E.r_median),
              "Middle value of the sorted window - great against salt & pepper.", uses_border=True))
add(Operation("min", "Min", (4, 6), [SIZE], _order_stat(E.r_min), "Smallest value in window.", uses_border=True))
add(Operation("max", "Max", (4, 6), [SIZE], _order_stat(E.r_max), "Largest value in window.", uses_border=True))
add(Operation("midpoint", "Midpoint  ((min+max)/2)", (4, 6), [SIZE], _order_stat(E.r_midpoint),
              uses_border=True))

# ---- Fixed-kernel presets (lectures 4, 5, 7) -> all call the same _linear()
PRESETS = [
    # key, title, lectures, kernel text, post, description
    ("weighted16", "Weighted average 3x3  (/16)", (4), "1/16 2/16 1/16\n2/16 4/16 2/16\n1/16 2/16 1/16", "clip",
     "Weighted sum / 16"),
    ("identity_k", "Identity filter 3x3", (4), "0 0 0\n0 1 0\n0 0 0", "clip", "Leaves the image alone."),
    ("d1x", "1st derivative X  f(x+1)-f(x)", (5), "0 0 0\n0 -1 1\n0 0 0", "abs", ""),
    ("d1y", "1st derivative Y  f(y+1)-f(y)", (5), "0 0 0\n0 -1 0\n0 1 0", "abs", ""),
    ("d2x", "2nd derivative X", (5), "0 0 0\n1 -2 1\n0 0 0", "abs", "f(x+1)+f(x-1)-2f(x)"),
    ("d2y", "2nd derivative Y", (5), "0 1 0\n0 -2 0\n0 1 0", "abs", "f(y+1)+f(y-1)-2f(y)"),
    ("lap", "Laplacian (simple)", (5), "0 1 0\n1 -4 1\n0 1 0", "abs", ""),
    ("lap_var", "Laplacian (variant, 8-neighbour)", (5), "1 1 1\n1 -8 1\n1 1 1", "abs", ""),
    ("lap_enh", "Laplacian enhancement (kernel)", (5), "0 -1 0\n-1 5 -1\n0 -1 0", "clip",
     "Sharpening: g = f - laplacian(f) as ONE kernel."),
    ("sobel_x", "Sobel X (vertical edges)", (5, 7), "-1 0 1\n-2 0 2\n-1 0 1", "abs", ""),
    ("sobel_y", "Sobel Y (horizontal edges)", (5, 7), "-1 -2 -1\n0 0 0\n1 2 1", "abs", ""),
    ("prewitt_x", "Prewitt X (vertical edges)", (7), "-1 0 1\n-1 0 1\n-1 0 1", "abs", ""),
    ("prewitt_y", "Prewitt Y (horizontal edges)", (7), "-1 -1 -1\n0 0 0\n1 1 1", "abs", ""),
    ("point", "Point detection", (7), "-1 -1 -1\n-1 8 -1\n-1 -1 -1", "abs", ""),
    ("line_h", "Line detection - horizontal", (7), "-1 -1 -1\n2 2 2\n-1 -1 -1", "abs", ""),
    ("line_p45", "Line detection - +45 deg", (7), "-1 -1 2\n-1 2 -1\n2 -1 -1", "abs", ""),
    ("line_v", "Line detection - vertical", (7), "-1 2 -1\n-1 2 -1\n-1 2 -1", "abs", ""),
    ("line_m45", "Line detection - -45 deg", (7), "2 -1 -1\n-1 2 -1\n-1 -1 2", "abs", ""),
]
PRESET_KERNELS = {}            # title -> kernel text (also offered in the matrix editor)

for key, title, lec, text, post, desc in PRESETS:
    lecs = tuple(lec) if isinstance(lec, tuple) else (lec,)
    PRESET_KERNELS[title] = text
    add(Operation(key, title, lecs, [],
                  (lambda t: (lambda img, p: _linear(img, p, E.parse_matrix(t))))(text),
                  desc, uses_border=True, post_default=post, kernel_text=text))

add(Operation("lap_sub", "Laplacian enhancement  g = f - lap(f)", (5), [], run_laplacian_subtract,
              "Same result as the sharpening kernel, computed with the formula (filter, then subtract).",
              uses_border=True))
add(Operation("sobel_mag", "Sobel gradient magnitude", (5, 7), [
    P("combine", "Combine", "choice", "sqrt(Gx^2+Gy^2)", choices=["sqrt(Gx^2+Gy^2)", "|Gx|+|Gy|"])],
    _gradient_op(E.parse_matrix("-1 0 1\n-2 0 2\n-1 0 1"), E.parse_matrix("-1 -2 -1\n0 0 0\n1 2 1")),
    "Runs the Sobel X and Sobel Y filters, then combines them.", uses_border=True, post_default="normalize"))
add(Operation("prewitt_mag", "Prewitt gradient magnitude", (7), [
    P("combine", "Combine", "choice", "sqrt(Gx^2+Gy^2)", choices=["sqrt(Gx^2+Gy^2)", "|Gx|+|Gy|"])],
    _gradient_op(E.parse_matrix("-1 0 1\n-1 0 1\n-1 0 1"), E.parse_matrix("-1 -1 -1\n0 0 0\n1 1 1")),
    "Runs the Prewitt X and Y filters, then combines them.", uses_border=True, post_default="normalize"))

# ---- Lecture 6
add(Operation("noise", "Add noise", (6,), [
    P("type", "Noise type", "choice", "Salt & pepper",
      choices=["Salt & pepper", "Gaussian  (I + n)", "Speckle  (I(1+n))", "Periodic (sinusoidal)"]),
    P("p_salt", "Salt probability", "float", 0.03, min=0, max=1, step=0.01, when=("type", ["Salt & pepper"])),
    P("p_pepper", "Pepper probability", "float", 0.03, min=0, max=1, step=0.01, when=("type", ["Salt & pepper"])),
    P("mean", "Mean", "float", 0.0, min=-255, max=255, step=1, when=("type", ["Gaussian  (I + n)"])),
    P("sigma", "Sigma / std-dev", "float", 20.0, min=0, max=255, step=1,
      when=("type", ["Gaussian  (I + n)", "Speckle  (I(1+n))"])),
    P("amp", "Amplitude", "float", 40.0, min=0, max=255, step=1, when=("type", ["Periodic (sinusoidal)"])),
    P("fx", "Frequency X (cycles)", "float", 20.0, min=0, max=200, step=1, when=("type", ["Periodic (sinusoidal)"])),
    P("fy", "Frequency Y (cycles)", "float", 0.0, min=0, max=200, step=1, when=("type", ["Periodic (sinusoidal)"])),
    P("seed", "Random seed (-1 = random)", "int", -1, min=-1, max=99999)], run_noise,
    "g(x,y) = f(x,y) + eta(x,y).  Periodic noise needs frequency-domain filtering to remove."))
add(Operation("geometric", "Geometric mean filter", (6,), [SIZE], run_geometric,
              "(product of window)^(1/mn)", uses_border=True))
add(Operation("harmonic", "Harmonic mean filter", (6,), [SIZE], run_harmonic,
              "mn / sum(1/g) - good for salt noise, fails on pepper.", uses_border=True))
add(Operation("contraharmonic", "Contraharmonic mean filter", (6,), [
    SIZE, P("q", "Order Q (+ removes pepper, - removes salt)", "float", 1.5, min=-5, max=5, step=0.5)],
    run_contraharmonic, "sum(g^(Q+1)) / sum(g^Q)", uses_border=True))
add(Operation("alpha", "Alpha-trimmed mean filter", (6,), [
    SIZE, P("d", "d  (values dropped, d/2 each end)", "int", 4, min=0, max=50)],
    run_alpha, "Sort, drop d/2 lowest + d/2 highest, average the rest.", uses_border=True))
add(Operation("adaptive_median", "Adaptive median filter", (6,), [
    P("smax", "Max window size S_max", "int", 7, min=3, max=21)], run_adaptive_median,
    "Window grows from 3x3 up to S_max until the median is not an impulse. (crop/omit behave like extend)",
    uses_border=True))


def operations_for_lecture(n):
    return [op for op in OPERATIONS if n in op.lectures]


# ---- Lecture 8 (the single-value threshold above is listed here too)
add(Operation("global_thr", "Basic global thresholding (iterative)", (8,), [
    P("init", "Initial estimate of T", "choice", "Mean grey level", choices=["Mean grey level", "Manual"]),
    P("t0", "Initial T", "int", 128, min=0, max=255, when=("init", ["Manual"])),
    P("delta", "T_inf  (stop when T changes less than)", "float", 0.5, min=0.01, max=10.0, step=0.05),
    P("max_iter", "Max iterations", "int", 100, min=1, max=200)], run_global_threshold,
    "Split into G1 (> T) and G2 (<= T), T = (mu1 + mu2) / 2, repeat until T settles. "
    "Works best when the histogram is bimodal. Colour images are converted to gray first."))

# ---- Lecture 9
add(Operation("erosion", "Erosion", (9,), [SE_PARAM, OBJECT, BINARIZE],
              _morph_op(lambda m, w, h, se, pr: E.morph(m, w, h, se, "erode", pr), "erosion"),
              "g = 1 where the SE FITS inside the object. Splits joined objects and strips away extrusions, "
              "but shrinks objects."))
add(Operation("dilation", "Dilation", (9,), [SE_PARAM, OBJECT, BINARIZE],
              _morph_op(lambda m, w, h, se, pr: E.morph(m, w, h, se, "dilate", pr), "dilation"),
              "g = 1 where the SE HITS the object. Repairs breaks and intrusions, but enlarges objects."))
add(Operation("opening", "Opening  (erosion, then dilation)", (9,), [SE_PARAM, OBJECT, BINARIZE],
              _morph_op(E.morph_open, "opening"),
              "f \u25cb s = (f \u2296 s) \u2295 s. Removes small objects and thin bridges, keeps the size of what is left."))
add(Operation("closing", "Closing  (dilation, then erosion)", (9,), [SE_PARAM, OBJECT, BINARIZE],
              _morph_op(E.morph_close, "closing"),
              "f \u2022 s = (f \u2295 s) \u2296 s. Fills small holes and gaps, keeps the size of the objects."))
add(Operation("boundary", "Boundary extraction", (9,), [SE_PARAM, OBJECT, BINARIZE], run_boundary,
              "\u03b2(A) = A \u2212 (A \u2296 B): the object minus its erosion leaves the outline (3x3 square SE in the lecture)."))
add(Operation("morph_edges", "Edge detection (erosion / dilation)", (9,), [
    P("variant", "Edge type", "choice", "Original \u2212 Eroded  (inner edge)",
      choices=["Original \u2212 Eroded  (inner edge)", "Dilated \u2212 Original  (outer edge)",
               "Dilated \u2212 Eroded  (thick edge)"]),
    SE_PARAM, OBJECT, BINARIZE], run_morph_edges,
    "Subtract the eroded image from the original, or the original from the dilated image."))

# Structuring elements offered in the matrix editor's preset list (lecture 9)
PRESET_KERNELS.update({
    "SE: Square 3x3": "1 1 1\n1 1 1\n1 1 1",
    "SE: Cross 3x3 (disc radius 1)": "0 1 0\n1 1 1\n0 1 0",
    "SE: Square 5x5": "\n".join([" ".join(["1"] * 5)] * 5),
    "SE: Disc radius 2": "0 1 1 1 0\n1 1 1 1 1\n1 1 1 1 1\n1 1 1 1 1\n0 1 1 1 0",
    "SE: Horizontal line 1x5": "1 1 1 1 1",
    "SE: Vertical line 5x1": "1\n1\n1\n1\n1",
})

add(Operation("multi_thr", "Multiple thresholding  (T1, T2)", (8,), [
    P("mode", "Thresholds", "choice", "Automatic (iterative, 3 groups)",
      choices=["Automatic (iterative, 3 groups)", "Manual"]),
    P("t1", "T1", "int", 85, min=0, max=255, when=("mode", ["Manual"])),
    P("t2", "T2", "int", 170, min=0, max=255, when=("mode", ["Manual"]))], run_multi_threshold,
    "For histograms with more than two peaks one threshold is not enough: pixels are split into "
    "dark (<= T1), middle (T1..T2) and bright (> T2). Automatic mode runs the lecture's iterative algorithm "
    "with three groups. Open the Histograms tab to see the steps."))
add(Operation("adaptive_thr", "Adaptive thresholding (sub-images)", (8,), [
    P("blocks", "Blocks per side  (image is cut into N x N sub-images)", "int", 4, min=1, max=16),
    P("min_sep", "Min. separation of the two groups  (mu1 - mu2)", "int", 30, min=1, max=120),
    P("depth", "Subdivide troublesome blocks up to depth", "int", 1, min=0, max=3)], run_adaptive_threshold,
    "Uneven illumination ruins a single threshold. Every sub-image gets its own threshold from the global "
    "algorithm; blocks without a clear object/background split are subdivided further, or borrow the "
    "threshold of the nearest good block."))
