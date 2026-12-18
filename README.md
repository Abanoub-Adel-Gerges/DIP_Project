# DIP Studio

An interactive **Digital Image Processing** workbench that runs in your browser, built for a university DIP course.
Every operation from the lectures (histograms, intensity transforms, spatial filtering, noise, edge detection,
thresholding, morphology) is implemented **from scratch in pure Python** – no NumPy, OpenCV, SciPy or Pillow does
any of the processing. The interface is a [Streamlit](https://streamlit.io) web app that runs locally and works
**fully offline**.

![Before / after view](docs/screenshot-before-after.png)

## Highlights

- **From scratch, byte by byte.** Images are plain `bytearray`s. File reading/writing (PNG, BMP, PGM/PPM) is also
  hand-written (only `zlib` from the standard library is used for PNG compression).
- **One general filter function.** `spatial_filter()` takes *any* kernel size (3×3, 4×4, 5×5, …), an edge-handling
  mode and an optional non-linear reducer. Mean, Laplacian, Sobel, median, min/max, noise filters… are all just
  different calls of that one function.
- **Six edge-handling modes** for missing pixels at the border: `pad`, `extend`, `wrap`, `mirror`, `crop`, `omit`.
- **Your own filters are saved.** Type a matrix (fractions like `1/16` work), give it a name, and it is still there
  the next time you open the app (`custom_filters.json`).
- **Before / after view with histograms.** A second tab shows input and output histograms (with a normalized
  switch) and the transformation curve `s = T(r)` for point operations such as histogram equalization.
- **Chain operations.** Send the output back in as the new input (e.g. add noise → median filter), with undo.
- **Modern, responsive UI** with an indigo theme; the layout adapts to phones and tablets.

| Before / after | Histograms & transformation function |
|---|---|
| ![Before and after](docs/screenshot-before-after.png) | ![Histograms](docs/screenshot-histograms.png) |

![Spatial filter editor](docs/screenshot-filter.png)

## What is implemented

| Lecture | Topics |
|---|---|
| **2 – Histograms & contrast** | Histogram and normalized histogram, contrast stretching (full-scale and specific range), histogram equalization with its transformation function |
| **3 – Intensity transformations** | Identity, negative, thresholding, log transform, power law (gamma), grey-level slicing, bit-plane slicing |
| **4 – Spatial filtering** | General x×y matrix filter (your own matrix), average, weighted average (÷16), median, min, max, midpoint |
| **5 – Derivatives & sharpening** | 1st and 2nd derivatives, Laplacian (simple and 8-neighbour), Laplacian enhancement (as one kernel and as `f − ∇²f`), Sobel X / Y |
| **6 – Noise & restoration** | Salt & pepper, Gaussian, speckle and periodic noise; arithmetic, geometric, harmonic and contraharmonic mean filters; median, min, max, midpoint, alpha-trimmed and adaptive median filters |
| **7 – Detection** | Point detection, line detection (horizontal, +45°, vertical, −45°), Prewitt X / Y, Sobel X / Y |
| **8 – Thresholding** | Single-value thresholding, basic global thresholding (iterative algorithm), basic adaptive thresholding (sub-images) |
| **9 – Morphology** | Erosion, dilation, opening, closing, boundary extraction, edge detection (eroded / dilated / both) |

49 operations in total. Operations that belong to more than one lecture (for example Sobel in lectures 5 and 7)
appear under each.

### JPEG and other formats

PNG, BMP and PGM/PPM are read and written by this project's own code. To open JPEG/TIFF files, Pillow is used
**only to decode the file** (`pip install pillow`); all processing is still done by `engine.py`. Without Pillow, just
convert such files to PNG first.

## Using the app

1. **Upload an image** in the sidebar (or press *Use sample*). Large images are shrunk to 512 px by default,
   because pure-Python processing is slow on big pictures – change this in the sidebar.
2. **Pick a lecture and a topic**, set the parameters, and press **Apply**.
3. Compare **Input** and **Output** side by side, open the **Histograms & transformation** tab, download the result as
   a PNG, or press **Use output as input** to chain another operation. **Undo** and **Reset** are in the sidebar.

### Filters and your own matrices

Under *Lecture 4 → General spatial filter* you can edit any matrix, pick a preset, choose the function (weighted
sum, median, min, max, midpoint, mean) and save the filter under a name. For median/min/max/midpoint the non-zero
entries of the matrix define the *shape* of the window.

The **Filter options** panel is shared by all filters:

| Option | Meaning |
|---|---|
| Edge handling | `pad` constant · `extend` replicate border · `wrap` around · `mirror` reflect · `crop` smaller output · `omit` ignore missing neighbours |
| Pad value | constant used by `pad` |
| Operation | correlation (as taught) or convolution (kernel flipped 180°) |
| Result values | `clip` to 0–255 · `abs` (for edge filters) · `normalize` (stretch to 0–255) |

Saved filters are written to `custom_filters.json` next to the scripts:

```json
{
  "filters": [
    { "name": "My blur",
      "matrix": [[0.111, 0.111, 0.111], [0.111, 0.111, 0.111], [0.111, 0.111, 0.111]],
      "cells":  [["1/9", "1/9", "1/9"], ["1/9", "1/9", "1/9"], ["1/9", "1/9", "1/9"]] }
  ]
}
```

### Morphology

Erosion, dilation, opening, closing, boundary extraction and edge detection work on binary images, so the input is
segmented first: by default with the automatic threshold from the lecture 8 algorithm (or a value you choose).
Choose whether the **objects are white or black**. The structuring element is edited in the same matrix editor
(non-zero = part of the SE, origin at the centre); presets include the square, cross, disc and line SEs from the
slides.

## How it works

```
 streamlit_app.py ──▶ operations.py ──▶ engine.py
   (web UI)            (lecture topics)   (the DIP engine)
        │                                      ▲
        ├──────────▶ image_io.py ──────────────┘   (read / write image files)
        └──────────▶ filter_store.py               (custom filters ↔ JSON)
```

The heart of the project is a single function in `engine.py`:

```python
spatial_filter(plane, w, h, kernel, edge="pad", pad_value=0,
               mode="correlation", reducer=None)  ->  (out_plane, out_w, out_h)
```

- `reducer=None` → linear filter: `e' = Σ weight × pixel`
- `reducer=callable` → non-linear filter (median, min, max, midpoint, geometric/harmonic/contraharmonic mean,
  alpha-trimmed mean, …)

For example, Sobel X and the median filter are just:

```python
spatial_filter(plane, w, h, [[-1, 0, 1], [-2, 0, 2], [-1, 0, 1]], edge="extend")
spatial_filter(plane, w, h, [[1]*5]*5, edge="extend", reducer=E.r_median)   # 5x5 median
```

Point operations (negative, log, gamma, stretching, equalization, thresholding…) are built as 256-entry
look-up tables and applied to every byte.

### Adding a new topic

Add one entry to `operations.py`; the sidebar menu and the parameter form are generated automatically:

```python
def run_my_filter(img, p):
    return _linear(img, p, E.parse_matrix("0 1 0\n1 -4 1\n0 1 0"))

add(Operation("my_filter", "My filter", (4,), [], run_my_filter,
              "What it does", uses_border=True))
```

## Project structure

```
├── streamlit_app.py      Web interface (Streamlit)
├── operations.py         Every lecture topic: parameters + run() built on the engine
├── engine.py             Image type, histograms, LUTs, spatial_filter, noise, thresholding, morphology
├── image_io.py           PNG / BMP / PGM / PPM reader and writer (JPEG via optional Pillow)
├── filter_store.py       Saves your own filters to custom_filters.json
├── test_engine.py        Checks against the lecture slides and hand-computed examples
├── requirements.txt
├── .streamlit/config.toml  Theme and offline-friendly settings
└── docs/                 Screenshots used in this README
```

## Tests

```bash
python test_engine.py
```

The checks reproduce examples printed in the slides (the 3×3 average of 98.33, min/max/median of a window,
the padded / extended / wrapped 5×5 arrays, convolution as a flipped correlation), plus morphology on small
hand-checkable images, global and adaptive thresholding, file round-trips for every format, and saved-filter
persistence.

## Notes and limitations

- **Speed.** Everything is plain Python, so large images and large kernels are slow (a 256×256 image with a 3×3
  filter takes well under a second; a 35×35 mean on 512×512 takes tens of seconds).
- **Line-detection kernels.** The lecture lists placeholders, so the standard kernels are used:
  horizontal `[-1 -1 -1; 2 2 2; -1 -1 -1]`, +45° `[-1 -1 2; -1 2 -1; 2 -1 -1]`, vertical `[-1 2 -1; -1 2 -1; -1 2 -1]`,
  −45° `[2 -1 -1; -1 2 -1; -1 -1 2]`.
- **Morphology** follows the lecture's simple *fit* / *hit* rules: the structuring element is not mirrored for
  dilation (identical for symmetric SEs), and pixels outside the image count as background.
- **Basic adaptive thresholding** follows the lecture literally: the image is divided into sub-images and each is
  thresholded with the global algorithm. A sub-image containing only background or only object has nothing to
  split, which is the "mixed success" the slides mention.
- **Colour images.** Filters and point operations are applied to each channel; thresholding and morphology convert
  to gray first. Interlaced PNG files are not supported.


