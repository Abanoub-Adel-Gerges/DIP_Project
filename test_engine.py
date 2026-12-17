"""Run:  python test_engine.py     (checks the engine against the lecture slides)"""
import os
import random
import tempfile

import engine as E
import image_io
import operations as O
from filter_store import FilterStore

ok = 0


def check(name, cond):
    global ok
    assert cond, "FAILED: " + name
    ok += 1
    print("  ok  ", name)


# --- slide 19: averaging the 3x3 neighbourhood -> 98.3333
win = [104, 100, 108, 99, 106, 98, 95, 90, 85]
out, _, _ = E.spatial_filter(win, 3, 3, E.box_kernel(3), edge="crop")
check("slide 19 mean = 98.3333", abs(out[0] - 98.3333) < 1e-3)

# --- slides 14-16: min / max / median of the example window
ex = [15, 2, 8, 200, 5, 12, 9, 7, 10]
check("slide 14 min = 2", E.r_min(ex) == 2)
check("slide 15 max = 200", E.r_max(ex) == 200)
check("slide 16 median = 9", E.r_median(ex) == 9)

# --- slides 40-42: padded 5x5 versions of [[1,2,3],[4,5,6],[7,8,9]]
img = [1, 2, 3, 4, 5, 6, 7, 8, 9]
def padded(mode):
    p, pw, ph = E.pad_plane(img, 3, 3, 1, 1, 1, 1, mode, 0)
    return [p[i * pw:(i + 1) * pw] for i in range(ph)]
check("slide 40 pad", padded("pad") == [[0] * 5, [0, 1, 2, 3, 0], [0, 4, 5, 6, 0], [0, 7, 8, 9, 0], [0] * 5])
check("slide 41 extend", padded("extend") == [[1, 1, 2, 3, 3], [1, 1, 2, 3, 3], [4, 4, 5, 6, 6],
                                              [7, 7, 8, 9, 9], [7, 7, 8, 9, 9]])
check("slide 42 wrap", padded("wrap") == [[9, 7, 8, 9, 7], [3, 1, 2, 3, 1], [6, 4, 5, 6, 4],
                                          [9, 7, 8, 9, 7], [3, 1, 2, 3, 1]])

# --- slide 8: e' = v*e + r*a + ...   (identity kernel & hand-computed value)
k = [[1, 2, 3], [4, 5, 6], [7, 8, 9]]
o, _, _ = E.spatial_filter(img, 3, 3, k, edge="crop")
check("slide 8 weighted sum", o[0] == sum(a * b for a, b in zip(img, range(1, 10))))

# --- slide 47: convolution = correlation with the kernel flipped 180 degrees
asym = [[1, 2, 0], [0, 0, 0], [0, 0, 3]]
big = list(range(25))
c1, _, _ = E.spatial_filter(big, 5, 5, asym, edge="extend", mode="convolution")
c2, _, _ = E.spatial_filter(big, 5, 5, [[3, 0, 0], [0, 0, 0], [0, 2, 1]], edge="extend")
check("slide 47 convolution == flipped correlation", c1 == c2)

# --- crop gives a smaller image, omit renormalises a mean at the corner
o, w, h = E.spatial_filter(list(range(25)), 5, 5, E.box_kernel(3), edge="crop")
check("crop size 3x3", (w, h) == (3, 3))
o, w, h = E.spatial_filter([10] * 25, 5, 5, E.box_kernel(3), edge="omit")
check("omit keeps flat image flat", all(abs(v - 10) < 1e-9 for v in o))
o, _, _ = E.spatial_filter([10] * 25, 5, 5, E.box_kernel(3), edge="pad")
check("zero padding darkens the corner (10*4/9)", abs(o[0] - 40 / 9.0) < 1e-9)

# --- even kernel sizes work too (4x4)
o, w, h = E.spatial_filter(list(range(36)), 6, 6, E.box_kernel(4), edge="extend")
check("4x4 kernel keeps size", (w, h) == (6, 6))

# --- point operations
check("negative", E.lut_negative()[0] == 255 and E.lut_negative()[255] == 0)
check("stretch full", E.lut_stretch_full(50, 150)[50] == 0 and E.lut_stretch_full(50, 150)[150] == 255)
check("stretch range", E.lut_stretch_range(0, 100, 50, 150)[100] == 150)
flat = [0] * 50 + [255] * 50
lut = E.lut_equalization(E.histogram(flat))
check("equalization monotone & ends at 255", lut[255] == 255 and all(lut[i] <= lut[i + 1] for i in range(255)))
check("bit plane 7", E.bit_plane([127, 128, 255], 7) == [0, 255, 255])
check("keep planes 7,6", E.bit_planes_combined([255, 63, 128], [7, 6]) == [192, 0, 128])
check("normalized histogram sums to 1", abs(sum(E.normalized_histogram(E.histogram([1, 1, 2, 3]))) - 1) < 1e-9)

# --- lecture 5: kernel [0 -1 0; -1 5 -1; 0 -1 0] == f - laplacian(f)
random.seed(1)
im = E.merge_planes([[random.randrange(256) for _ in range(30 * 20)]], 30, 20)
p = {"edge": "extend", "post": "clip"}
a = [op for op in O.OPERATIONS if op.key == "lap_enh"][0].run(im, dict(p)).image
b = [op for op in O.OPERATIONS if op.key == "lap_sub"][0].run(im, dict(p)).image
check("Laplacian kernel == f - lap(f)", a.data == b.data)

# --- median beats mean on salt & pepper (lecture 6 slide 33)
clean = E.Image(40, 40, 1, bytearray([100] * 1600))
noisy_plane = E.noise_salt_pepper([100] * 1600, 0.05, 0.05, random.Random(3))
noisy = E.merge_planes([noisy_plane], 40, 40)
med = E.filter_image(noisy, [[1] * 3] * 3, "extend", reducer=E.r_median)
avg = E.filter_image(noisy, E.box_kernel(3), "extend")
err = lambda im_: sum(abs(x - 100) for x in im_.data)
check("median error < mean error", err(med) < err(avg))

# --- adaptive median and contraharmonic run & clean the impulse noise
am, _, _ = E.adaptive_median(noisy_plane, 40, 40, 7)
check("adaptive median removes most noise", sum(abs(v - 100) for v in am) < sum(abs(v - 100) for v in noisy_plane) * 0.2)

# --- file I/O round trips
d = tempfile.mkdtemp()
rgb = E.merge_planes([[i % 256 for i in range(7 * 5)], [255 - i for i in range(35)], [7] * 35], 7, 5)
gray = E.merge_planes([[(i * 7) % 256 for i in range(35)]], 7, 5)
for name, im_ in (("rgb", rgb), ("gray", gray)):
    for ext in ("png", "bmp", "ppm" if name == "rgb" else "pgm"):
        path = os.path.join(d, name + "." + ext)
        image_io.save_image(im_, path)
        back = image_io.load_image(path)
        check("round trip %s.%s" % (name, ext), back.data == im_.data and back.channels == im_.channels)

# --- persistent custom filters
path = os.path.join(d, "f.json")
s = FilterStore(path)
s.add("My blur", "1/9 1/9 1/9\n1/9 1/9 1/9\n1/9 1/9 1/9")
s2 = FilterStore(path)
check("custom filter survives restart", "My blur" in s2.names() and
      abs(s2.filters["My blur"]["matrix"][1][1] - 1 / 9.0) < 1e-12 and s2.matrix_text("My blur").startswith("1/9"))

print("\nAll %d checks passed." % ok)
