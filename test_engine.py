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

# --- lecture 8: global thresholding finds the valley between two clusters
bimodal = [50] * 100 + [200] * 100
t, path = E.global_threshold(E.histogram(bimodal))
check("global threshold on 50/200 -> T = 125", abs(t - 125) < 1e-9 and len(path) >= 2)
t2, _ = E.global_threshold(E.histogram(bimodal), t0=70)
check("global threshold is independent of the start (T0=70)", abs(t2 - 125) < 1e-9)
check("global threshold on a flat image stops", E.global_threshold(E.histogram([80] * 50))[0] == 80)

# --- lecture 9: morphology on a 0/1 image
def grid(rows):
    return [int(c) for r in rows for c in r], len(rows[0]), len(rows)
SQ = [[1] * 3] * 3
CROSS = [[0, 1, 0], [1, 1, 1], [0, 1, 0]]
blk, w9, h9 = grid(["0000000", "0111110", "0111110", "0111110", "0111110", "0111110", "0000000"])
er = E.morph(blk, w9, h9, SQ, "erode")
check("erosion 5x5 block / 3x3 square -> 3x3 block", sum(er) == 9 and er[3 * 7 + 3] == 1 and er[1 * 7 + 1] == 0)
dot, _, _ = grid(["00000", "00000", "00100", "00000", "00000"])
dl = E.morph(dot, 5, 5, CROSS, "dilate")
check("dilation of one pixel by a cross -> a cross", dl == [int(v) for v in "0000000100011100010000000"])
spec, _, _ = grid(["000000000", "011100000", "011100000", "011100010", "000000000"])
op_ = E.morph_open(spec, 9, 4 + 1, SQ)
check("opening removes the isolated pixel, keeps the block", op_[3 * 9 + 7] == 0 and sum(op_) == 9)
hole, _, _ = grid(["0000000", "0111110", "0111110", "0110110", "0111110", "0111110", "0000000"])
cl = E.morph_close(hole, 7, 7, SQ)
check("closing fills the 1-pixel hole", cl[3 * 7 + 3] == 1 and cl[3 * 7 + 2] == 1)
bd = E.mask_difference(blk, E.morph(blk, 7, 7, SQ, "erode"))
check("boundary = 5x5 block minus its 3x3 core = 16 pixels", sum(bd) == 16 and bd[3 * 7 + 3] == 0)
try:
    E.morph(blk, 7, 7, [[0]], "erode")
    check("empty SE is rejected", False)
except ValueError:
    check("empty SE is rejected", True)
# opening/closing on the operations layer (gray image in, binary out)
gimg = E.merge_planes([[255 if v else 0 for v in blk]], 7, 7)
res = [o for o in O.OPERATIONS if o.key == "opening"][0].run(
    gimg, {"se": "1 1 1\n1 1 1\n1 1 1", "object": "White (bright pixels)", "thr": -1})
check("opening operation keeps a 5x5 block intact", list(res.image.data) == [255 if v else 0 for v in blk])
big = [255 if 6 <= x <= 8 and 6 <= y <= 8 else 0 for y in range(15) for x in range(15)]
res = [o for o in O.OPERATIONS if o.key == "erosion"][0].run(
    E.merge_planes([big], 15, 15), {"se": "1 1 1\n1 1 1\n1 1 1", "object": "Black (dark pixels)", "thr": -1})
d = res.image.data
check("black-object mode: dark background erodes at the border and around the block, stays black-on-white",
      d[0] == 255 and d[3 * 15 + 3] == 0 and d[7 * 15 + 7] == 255)

# --- lecture 8: basic adaptive thresholding = global algorithm applied to each sub-image
# left half: background 10 / object 60 ; right half (brighter light): background 110 / object 160
W8, H8 = 64, 32
truth = [1 if 8 <= (x % 32) <= 23 and 8 <= y <= 23 else 0 for y in range(H8) for x in range(W8)]
lit = [(10 if x < 32 else 110) + 50 * truth[y * W8 + x] for y in range(H8) for x in range(W8)]
gt_, _ = E.global_threshold(E.histogram(lit))
glob = [1 if v > gt_ else 0 for v in lit]
ada, ts = E.adaptive_threshold(lit, W8, H8, rows=1, cols=2)
acc = lambda m: sum(1 for a_, b_ in zip(m, truth) if a_ == b_) / float(len(truth))
check("adaptive (1x2 sub-images) is perfect where one global T fails (%.2f vs %.2f)"
      % (acc([v // 255 for v in ada]), acc(glob)), acc([v // 255 for v in ada]) == 1.0 and acc(glob) < 0.8)
check("each sub-image gets its own T (35 and 135)", len(ts) == 1 and len(ts[0]) == 2
      and abs(ts[0][0] - 35) < 1 and abs(ts[0][1] - 135) < 1)
ada4, ts4 = E.adaptive_threshold(lit, W8, H8, rows=4, cols=4)
check("4x4 sub-images -> 4x4 thresholds, output has the image size", len(ts4) == 4 and len(ts4[0]) == 4 and len(ada4) == W8 * H8)
flat_, tf = E.adaptive_threshold([90] * 64, 8, 8, rows=2, cols=2)
check("a uniform sub-image (nothing to split) comes out all 0", set(flat_) == {0})

print("\nAll %d checks passed." % ok)
