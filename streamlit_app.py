"""
streamlit_app.py - DIP Studio, the web front end.

Run:   streamlit run streamlit_app.py

Works fully offline once Streamlit is installed: no CDN, no web fonts, no
external images.  All image processing is still done by engine.py (pure
Python); this file only draws the interface (charts are hand-made SVG).
"""
import base64
import inspect
import math
import os
import tempfile

import pandas as pd            # only used by Streamlit's table editor (UI), not for processing
import streamlit as st

import engine as E
import image_io
import operations as O
from filter_store import FilterStore

st.set_page_config(page_title="DIP Studio", page_icon="\U0001F39B\uFE0F", layout="wide",
                   initial_sidebar_state="auto")

# Streamlit renamed use_container_width -> width="stretch"; support both.
STRETCH = {"width": "stretch"} if "width" in inspect.signature(st.button).parameters \
    else {"use_container_width": True}

PRIMARY, PRIMARY_DARK, ACCENT, WARM = "#3D36B0", "#2A2578", "#14B8A6", "#FF8A5B"
MUTED, LINE = "#7A77A3", "#E4E2F5"

# =============================================================== styling ====

CSS = """
<style>
:root{--p:#3D36B0;--pd:#2A2578;--soft:#EEEDFB;--line:#E4E2F5;--muted:#6F6C99;--ink:#1B1A3D;--accent:#14B8A6;--warm:#FF8A5B}
html, body, [class*="css"], .stApp{font-family:Inter,"Segoe UI Variable","Segoe UI",system-ui,-apple-system,Roboto,"Helvetica Neue",Arial,sans-serif}
.stApp{background:
  radial-gradient(900px 420px at 100% -10%, rgba(61,54,176,.10), transparent 60%),
  radial-gradient(700px 380px at -10% 10%, rgba(20,184,166,.08), transparent 60%), #F6F5FD}
.block-container{padding-top:1.2rem;padding-bottom:3rem;max-width:1320px}
header[data-testid="stHeader"]{background:transparent}
[data-testid="stSidebar"]{background:#fff;border-right:1px solid var(--line)}
[data-testid="stSidebar"] .block-container{padding-top:1rem}
h1,h2,h3{letter-spacing:-.02em;color:var(--ink)}

/* hero */
.hero{background:linear-gradient(125deg,#2A2578 0%,#373199 48%,#5B50DB 100%);color:#fff;border-radius:22px;
  padding:26px 30px;margin-bottom:18px;position:relative;overflow:hidden;box-shadow:0 18px 40px -18px rgba(55,49,153,.55)}
.hero:after{content:"";position:absolute;right:-60px;top:-80px;width:280px;height:280px;border-radius:50%;
  background:radial-gradient(circle at 30% 30%,rgba(255,255,255,.28),rgba(255,255,255,0) 70%)}
.hero h1{color:#fff;margin:0;font-size:1.9rem;font-weight:750;padding:0}
.hero p{margin:.35rem 0 0;color:rgba(255,255,255,.80);font-size:.98rem;max-width:62ch}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-top:14px}
.chip{background:rgba(255,255,255,.16);border:1px solid rgba(255,255,255,.22);color:#fff;border-radius:999px;
  padding:4px 12px;font-size:.78rem;backdrop-filter:blur(4px)}

/* section label */
.eyebrow{font-size:.72rem;font-weight:700;letter-spacing:.09em;text-transform:uppercase;color:var(--p);margin:2px 0 4px}
.optitle{font-size:1.35rem;font-weight:720;color:var(--ink);margin:0}
.opdesc{color:var(--muted);margin:.15rem 0 .6rem;font-size:.95rem}

/* image cards */
.imgcard{background:#fff;border:1px solid var(--line);border-radius:18px;padding:12px;margin:0;
  box-shadow:0 10px 30px -18px rgba(55,49,153,.45)}
.imgcard .frame{background:#F3F2FC;border-radius:12px;
  display:flex;justify-content:center;align-items:center;overflow:hidden}
.imgcard img{max-width:100%;max-height:520px;height:auto;display:block}
.imgcard .cap{display:flex;justify-content:space-between;align-items:center;margin-top:10px;gap:8px;flex-wrap:wrap}
.tag{display:inline-flex;align-items:center;gap:7px;font-weight:700;font-size:.82rem;color:var(--ink)}
.tag i{width:9px;height:9px;border-radius:50%;display:inline-block}
.meta{color:var(--muted);font-size:.78rem}
.empty{background:#fff;border:2px dashed #CFCBF0;border-radius:18px;min-height:260px;display:flex;align-items:center;
  justify-content:center;color:var(--muted);text-align:center;padding:20px}

/* charts + kernels */
.chartcard{background:#fff;border:1px solid var(--line);border-radius:18px;padding:12px 14px 6px;
  box-shadow:0 10px 30px -20px rgba(55,49,153,.45)}
.chartcard h4{margin:0 0 4px;font-size:.88rem;color:var(--ink)}
svg.chart{width:100%;height:auto;display:block}
svg.chart text{font-family:inherit;font-size:11.5px;fill:#7A77A3}
table.kernel{border-collapse:separate;border-spacing:5px;margin:4px 0 10px}
table.kernel td{background:var(--soft);color:var(--pd);border-radius:9px;min-width:44px;text-align:center;padding:8px 10px;
  font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-weight:650;font-size:.9rem}

/* widgets */
.stButton>button,.stDownloadButton>button{border-radius:12px;font-weight:650;border:1px solid #D8D5F1;background:#fff;
  color:var(--pd);transition:all .15s ease;min-height:2.6rem}
.stButton>button:hover,.stDownloadButton>button:hover{border-color:var(--p);color:var(--p);transform:translateY(-1px);
  box-shadow:0 8px 18px -12px rgba(55,49,153,.7)}
.stButton>button[kind="primary"],button[data-testid="stBaseButton-primary"]{
  background:linear-gradient(135deg,#4B42CC,#352E9B)!important;color:#fff!important;border:0!important;
  box-shadow:0 10px 22px -10px rgba(55,49,153,.8)}
.stButton>button[kind="primary"]:hover,button[data-testid="stBaseButton-primary"]:hover{filter:brightness(1.08);color:#fff!important}
[data-testid="stExpander"]{border:1px solid var(--line);border-radius:14px;background:#fff}
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"] .opcard){border-radius:20px}
div[data-baseweb="tab-list"]{gap:6px}
button[data-baseweb="tab"]{border-radius:10px 10px 0 0;font-weight:650}
[data-testid="stFileUploader"] section{border-radius:14px;border:1.5px dashed #BDB8EC;background:#FAF9FF}
.brand{display:flex;align-items:center;gap:10px;margin-bottom:4px}
.brand b{font-size:1.15rem;color:var(--ink);letter-spacing:-.02em}
.logo{width:34px;height:34px;border-radius:10px;background:linear-gradient(135deg,#5B50DB,#2A2578);display:grid;place-items:center;
  color:#fff;font-weight:800;box-shadow:0 8px 16px -8px rgba(55,49,153,.8)}
.side-h{font-size:.72rem;font-weight:700;letter-spacing:.09em;text-transform:uppercase;color:var(--muted);margin:14px 0 4px}

@media (max-width:680px){
  .block-container{padding:.7rem .8rem 2rem}
  .hero{padding:18px 18px;border-radius:18px}.hero h1{font-size:1.45rem}
  .optitle{font-size:1.15rem}
}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

# ================================================================== state ===

ss = st.session_state


@st.cache_resource
def get_store():
    return FilterStore()


def sample_image():
    """Built-in low-contrast test picture (so the app is never empty)."""
    w = h = 256
    px = []
    for y in range(h):
        for x in range(w):
            v = 40 + 0.35 * x
            if (x - 90) ** 2 + (y - 100) ** 2 < 55 ** 2:
                v = 120 + 40 * math.sin(x / 6.0)
            if 150 < x < 230 and 140 < y < 220:
                v = 90 if (x // 8 + y // 8) % 2 else 150
            if abs(x - y) < 2:
                v = 200
            px.append(int(v))
    return E.merge_planes([px], w, h)


def set_input(img, push=True, new_source=False):
    if push and ss.get("current") is not None:
        ss.history.append(ss.current)
        ss.history = ss.history[-20:]
    ss.current = img
    ss.output = None
    if new_source:
        ss.original, ss.history = img, []


def init():
    if "current" not in ss:
        ss.update(current=None, original=None, history=[], output=None, out_title="", last_upload=None,
                  memo={}, mat_ver=0)
        set_input(sample_image(), push=False, new_source=True)


def cb_sample():
    set_input(sample_image(), push=False, new_source=True)
    ss.last_upload = None


def cb_undo():
    if ss.history:
        set_input(ss.history.pop(), push=False)


def cb_reset():
    if ss.original is not None:
        set_input(ss.original, push=False)
        ss.history = []


def cb_gray():
    if ss.current.channels == 3:
        set_input(E.to_gray(ss.current))


def cb_chain():
    if ss.output is not None:
        set_input(ss.output.image)


def memo(img, tag, fn):
    """Tiny cache keyed on the image object (images are never mutated)."""
    k = (id(img), tag)
    hit = ss.memo.get(k)
    if hit and hit[0] is img:
        return hit[1]
    val = fn()
    if len(ss.memo) > 40:
        ss.memo.clear()
    ss.memo[k] = (img, val)
    return val


# ============================================================ html helpers ===

def img_card(img, label, color, note=""):
    b64 = memo(img, "b64", lambda: base64.b64encode(image_io.png_bytes(img)).decode())
    pix = "pixelated" if max(img.width, img.height) < 420 else "auto"
    mode = "RGB" if img.channels == 3 else "Gray"
    return ('<div class="imgcard"><div class="frame"><img alt="%s" style="image-rendering:%s" '
            'src="data:image/png;base64,%s"/></div><div class="cap"><span class="tag"><i style="background:%s"></i>%s</span>'
            '<span class="meta">%d \u00d7 %d \u00b7 %s%s</span></div></div>'
            % (label, pix, b64, color, label, img.width, img.height, mode, (" \u00b7 " + note) if note else ""))


def empty_card(text):
    return '<div class="empty">%s</div>' % text


def kernel_html(text):
    rows = [r for r in text.splitlines() if r.strip()]
    body = "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % c for c in r.split()) for r in rows)
    return '<table class="kernel">%s</table>' % body


def _fmt(v, normalized):
    if normalized:
        return "%.3f" % v if v >= 0.001 else "%.1e" % v
    return ("%.1fk" % (v / 1000.0)) if v >= 10000 else str(int(round(v)))


def _frame(W, H, L, T, pw, ph, top, normalized, xlabel="", ylabel=""):
    parts = []
    for i in range(5):
        y = T + ph * i / 4.0
        parts.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="#ECEAF8"/>' % (L, L + pw, y, y))
        parts.append('<text x="%d" y="%.1f" text-anchor="end">%s</text>' % (L - 6, y + 3, _fmt(top * (1 - i / 4.0), normalized)))
    for v in (0, 64, 128, 192, 255):
        x = L + pw * v / 255.0
        parts.append('<text x="%.1f" y="%d" text-anchor="middle">%d</text>' % (x, T + ph + 16, v))
    if xlabel:
        parts.append('<text x="%d" y="%d" text-anchor="end">%s</text>' % (L + pw, H - 2, xlabel))
    return "".join(parts)


def hist_svg(img, normalized):
    W, H, L, R, T, B = 460, 240, 48, 12, 12, 30
    pw, ph = W - L - R, H - T - B
    series = [E.histogram(p) for p in E.split_planes(img)]
    if normalized:
        series = [E.normalized_histogram(s) for s in series]
    top = max(max(s) for s in series) or 1
    gray = len(series) == 1
    colors = [PRIMARY] if gray else ["#E5484D", "#2FB67C", "#3E63DD"]
    base = T + ph
    out = ['<svg class="chart" viewBox="0 0 %d %d" xmlns="http://www.w3.org/2000/svg" role="img">' % (W, H),
           '<defs><linearGradient id="g%d" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="%s" stop-opacity=".95"/>'
           '<stop offset="1" stop-color="%s" stop-opacity=".45"/></linearGradient></defs>' % (id(img) % 9999, PRIMARY, PRIMARY),
           _frame(W, H, L, T, pw, ph, top, normalized, "intensity r")]
    for s, col in zip(series, colors):
        d = "M%d,%d" % (L, base)
        for i, v in enumerate(s):
            y = base - ph * v / top
            d += " L%.1f,%.1f L%.1f,%.1f" % (L + pw * i / 256.0, y, L + pw * (i + 1) / 256.0, y)
        d += " L%d,%d Z" % (L + pw, base)
        if gray:
            out.append('<path d="%s" fill="url(#g%d)"/>' % (d, id(img) % 9999))
        else:
            out.append('<path d="%s" fill="%s" fill-opacity=".22" stroke="%s" stroke-width="1"/>' % (d, col, col))
    out.append("</svg>")
    return "".join(out)


def transform_svg(lut):
    W, H, L, R, T, B = 460, 300, 48, 12, 12, 30
    pw, ph = W - L - R, H - T - B
    base = T + ph
    out = ['<svg class="chart" viewBox="0 0 %d %d" xmlns="http://www.w3.org/2000/svg" role="img">' % (W, H),
           _frame(W, H, L, T, pw, ph, 255, False, "input r")]
    out.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#B9B5E3" stroke-dasharray="5 5"/>' % (L, base, L + pw, T))
    pts = " ".join("%.1f,%.1f" % (L + pw * r / 255.0, base - ph * lut[r] / 255.0) for r in range(256))
    out.append('<polygon points="%d,%d %s %d,%d" fill="%s" fill-opacity=".10"/>' % (L, base, pts, L + pw, base, WARM))
    out.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="2.6" stroke-linejoin="round"/>' % (pts, WARM))
    out.append('<text x="%d" y="%d">output s</text></svg>' % (L + 6, T + 10))
    return "".join(out)


def chart_card(title, svg):
    return '<div class="chartcard"><h4>%s</h4>%s</div>' % (title, svg)


# ============================================================== sidebar =====

def sidebar():
    with st.sidebar:
        st.markdown('<div class="brand"><div class="logo">D</div><b>DIP Studio</b></div>', unsafe_allow_html=True)
        st.caption("Digital image processing \u00b7 runs 100% locally")

        st.markdown('<div class="side-h">Image</div>', unsafe_allow_html=True)
        up = st.file_uploader("Upload an image", type=["png", "bmp", "pgm", "ppm", "jpg", "jpeg", "tif", "tiff"],
                              label_visibility="collapsed")
        max_side = st.number_input("Shrink large images to (px, 0 = off)", 0, 4000, 512, 64,
                                   help="Processing is pure Python, so big pictures are slow. Applies when loading.")
        if up is not None:
            fid = getattr(up, "file_id", None) or (up.name + str(up.size))
            if ss.last_upload != fid:
                ss.last_upload = fid
                load_upload(up, max_side)
        c1, c2 = st.columns(2)
        c1.button("Use sample", on_click=cb_sample, **STRETCH)
        c2.button("To gray", on_click=cb_gray, disabled=ss.current.channels == 1, **STRETCH)
        c3, c4 = st.columns(2)
        c3.button("Undo", on_click=cb_undo, disabled=not ss.history, **STRETCH)
        c4.button("Reset", on_click=cb_reset, **STRETCH)

        st.markdown('<div class="side-h">Topic</div>', unsafe_allow_html=True)
        lec = st.selectbox("Lecture", list(O.LECTURES), index=2, format_func=lambda n: O.LECTURES[n],
                           label_visibility="collapsed")
        ops = O.operations_for_lecture(lec)
        titles = {o.key: o.title for o in ops}
        key = st.radio("Operation", list(titles), format_func=lambda k: titles[k], key="op_%d" % lec,
                       label_visibility="collapsed")
        return next(o for o in ops if o.key == key)


def load_upload(up, max_side):
    ext = os.path.splitext(up.name)[1].lower()
    with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as f:
        f.write(up.getvalue())
        path = f.name
    try:
        img = image_io.load_image(path)
    except Exception as ex:                                  # shown to the person
        st.sidebar.error("Cannot open this file: %s" % ex)
        return
    finally:
        os.remove(path)
    if max_side and max(img.width, img.height) > max_side:
        s = max_side / float(max(img.width, img.height))
        img = E.resize_nearest(img, img.width * s, img.height * s)
        st.sidebar.info("Shrunk to %d px on its longest side." % max_side)
    set_input(img, push=False, new_source=True)


# ======================================================= parameter forms ====

def matrix_editor(op_key, default_text):
    """Editable matrix (any size) + presets + saving of your own filters."""
    store = get_store()
    S = ss.setdefault("mat_" + op_key, {"cells": None, "ver": 0, "last": None})
    if S["cells"] is None:
        S["cells"] = [r.split() for r in default_text.splitlines()]

    presets = {"Average 3x3 (all 1/9)": "\n".join([" ".join(["1/9"] * 3)] * 3),
               "Average 5x5 (all 1/25)": "\n".join([" ".join(["1/25"] * 5)] * 5)}
    presets.update(O.PRESET_KERNELS)
    custom = {"\u2605 " + n: store.matrix_text(n) for n in store.names()}
    choices = ["\u2014 pick a preset \u2014"] + list(presets) + list(custom)

    top = st.columns([3, 1, 1])
    pick = top[0].selectbox("Preset or saved filter", choices, key="pre_" + op_key)
    if pick != S["last"]:
        S["last"] = pick
        if pick in presets or pick in custom:
            txt = presets.get(pick) or custom[pick]
            S["cells"] = [r.replace(",", " ").split() for r in txt.splitlines() if r.strip()]
            S["ver"] += 1
            ss["name_" + op_key] = pick[2:] if pick in custom else ""
    rows = top[1].number_input("Rows", 1, 15, len(S["cells"]), key="rows_%s_%d" % (op_key, S["ver"]))
    cols = top[2].number_input("Cols", 1, 15, len(S["cells"][0]), key="cols_%s_%d" % (op_key, S["ver"]))
    if rows != len(S["cells"]) or cols != len(S["cells"][0]):
        old = S["cells"]
        S["cells"] = [[old[y][x] if y < len(old) and x < len(old[0]) else "0" for x in range(cols)] for y in range(rows)]
        S["ver"] += 1
        st.rerun()

    df = pd.DataFrame(S["cells"], columns=[str(i + 1) for i in range(len(S["cells"][0]))]).astype(str)
    edited = st.data_editor(df, key="ed_%s_%d" % (op_key, S["ver"]), hide_index=True, num_rows="fixed",
                            column_config={c: st.column_config.TextColumn(c, width="small") for c in df.columns},
                            **{k: v for k, v in STRETCH.items()})
    S["cells"] = [[(str(v).strip() or "0") for v in row] for row in edited.values.tolist()]
    text = "\n".join(" ".join(r) for r in S["cells"])

    st.caption("Fractions like 1/16 work. Saved filters are stored in custom_filters.json and come back next time.")
    n1, n2, n3 = st.columns([3, 1, 1])
    name = n1.text_input("Name", key="name_" + op_key, placeholder="My filter", label_visibility="collapsed")
    if n2.button("Save", key="save_" + op_key, **STRETCH):
        try:
            store.add(name, text)
            st.toast("Saved filter \u2018%s\u2019" % name.strip(), icon="\u2705")
            st.rerun()
        except ValueError as ex:
            st.error(str(ex))
    if n3.button("Delete", key="del_" + op_key, disabled=name.strip() not in store.filters, **STRETCH):
        store.remove(name.strip())
        st.toast("Deleted \u2018%s\u2019" % name.strip())
        st.rerun()
    return text


def render_params(op):
    vals = {sp["name"]: sp["default"] for sp in op.params}
    cols = st.columns(2) if sum(1 for s in op.params if s["kind"] != "matrix") > 1 else [st.container(), st.container()]
    i = 0
    for sp in op.params:
        if "when" in sp:
            dep, allowed = sp["when"]
            if vals[dep] not in allowed:
                continue
        key, kind, label = "p_%s_%s" % (op.key, sp["name"]), sp["kind"], sp["label"]
        if kind == "matrix":
            vals[sp["name"]] = matrix_editor(op.key, sp["default"])
            continue
        with cols[i % 2]:
            i += 1
            if kind == "int":
                vals[sp["name"]] = st.slider(label, sp.get("min", 0), sp.get("max", 255), int(sp["default"]), key=key)
            elif kind == "float":
                vals[sp["name"]] = st.slider(label, float(sp.get("min", 0)), float(sp.get("max", 100)),
                                             float(sp["default"]), float(sp.get("step", 0.1)), key=key)
            elif kind == "bool":
                vals[sp["name"]] = st.toggle(label, sp["default"], key=key)
            elif kind == "choice":
                vals[sp["name"]] = st.selectbox(label, sp["choices"], sp["choices"].index(sp["default"]), key=key)
            else:
                vals[sp["name"]] = st.text_input(label, sp["default"], key=key)
    return vals


def render_border(op):
    with st.expander("Filter options \u2014 edge handling, correlation/convolution, result values"):
        a, b = st.columns(2)
        edge = a.selectbox("Edge handling (missing pixels at the border)", list(E.EDGE_MODES), index=1,
                           format_func=lambda m: "%s \u2014 %s" % (m, E.EDGE_HELP[m]), key="edge_" + op.key)
        pad = b.slider("Pad value (used by \u2018pad\u2019)", 0, 255, 0, key="padv_" + op.key)
        c, d = st.columns(2)
        conv = c.radio("Operation", ["correlation", "convolution"], horizontal=True, key="conv_" + op.key,
                       help="Convolution flips the kernel by 180\u00b0 first.")
        post = d.selectbox("Result values", list(E.POST_MODES), list(E.POST_MODES).index(op.post_default),
                           key="post_" + op.key,
                           help="clip: clamp to 0-255 \u00b7 abs: |value| (edges) \u00b7 normalize: stretch to 0-255")
    return dict(edge=edge, pad_value=pad, conv_mode=conv, post=post)


# ================================================================ main ======

def run_operation(op, params):
    bar = st.progress(0.0, text="Working\u2026")
    params["_progress"] = lambda f: bar.progress(min(1.0, max(0.0, float(f))), text="Working\u2026")
    try:
        res = op.run(ss.current, params)
    except Exception as ex:
        bar.empty()
        st.error("Could not run this operation: %s" % ex)
        return
    bar.empty()
    ss.output, ss.out_title = res, op.title
    ss.out_params_info = res.info


def hero():
    img = ss.current
    chips = ["%d \u00d7 %d px" % (img.width, img.height), "RGB" if img.channels == 3 else "Grayscale",
             "%d step%s in history" % (len(ss.history), "" if len(ss.history) == 1 else "s"), "offline \u00b7 pure Python engine"]
    st.markdown('<div class="hero"><h1>DIP Studio</h1><p>Histograms, intensity transforms, spatial filters, edge detection '
                'and noise removal \u2014 every filter runs through one general engine function.</p>'
                '<div class="chips">%s</div></div>' % "".join('<span class="chip">%s</span>' % c for c in chips),
                unsafe_allow_html=True)


def results(op):
    out = ss.output
    tab_cmp, tab_hist = st.tabs(["Before / After", "Histograms & transformation"])

    with tab_cmp:
        a, b = st.columns(2, gap="medium")
        a.markdown(img_card(ss.current, "Input", PRIMARY), unsafe_allow_html=True)
        if out:
            b.markdown(img_card(out.image, "Output \u00b7 " + ss.out_title, ACCENT, out.info), unsafe_allow_html=True)
        else:
            b.markdown(empty_card("Pick a topic, adjust the parameters<br>and press <b>Apply</b> to see the result here."),
                       unsafe_allow_html=True)
        if out:
            x, y, _ = st.columns([1, 1, 2])
            x.button("Use output as input", on_click=cb_chain, type="primary", **STRETCH)
            y.download_button("Download PNG", image_io.png_bytes(out.image), "output.png", "image/png", **STRETCH)

    with tab_hist:
        norm = st.toggle("Normalized histogram  p(r) = n\u1d63 / n", False)
        a, b = st.columns(2, gap="medium")
        a.markdown(chart_card("Input histogram", memo(ss.current, ("h", norm), lambda: hist_svg(ss.current, norm))),
                   unsafe_allow_html=True)
        if out:
            b.markdown(chart_card("Output histogram", memo(out.image, ("h", norm), lambda: hist_svg(out.image, norm))),
                       unsafe_allow_html=True)
        else:
            b.markdown(empty_card("Apply an operation to compare histograms."), unsafe_allow_html=True)
        st.write("")
        c, d = st.columns(2, gap="medium")
        if out and out.transform is not None:
            c.markdown(chart_card("Transformation function  s = T(r)  \u2014  " + ss.out_title, transform_svg(out.transform)),
                       unsafe_allow_html=True)
            d.markdown('<div class="chartcard"><h4>How to read it</h4><p style="color:#6F6C99;font-size:.9rem">'
                       'The dashed line is the identity <i>s = r</i>. Where the curve is steeper than the dashed '
                       'line, contrast is increased; where it is flatter, contrast is reduced.</p></div>',
                       unsafe_allow_html=True)
        elif out:
            c.info("This operation looks at neighbouring pixels, so it has no single transformation function s = T(r).")


def main():
    init()
    op = sidebar()
    hero()

    with st.container(border=True):
        st.markdown('<div class="opcard"></div><div class="eyebrow">%s</div><p class="optitle">%s</p><p class="opdesc">%s</p>'
                    % (O.LECTURES[op.lectures[0]].split(" - ")[0], op.title,
                       (op.desc or "").replace("open the histogram window to see", "see the Histograms tab for")),
                    unsafe_allow_html=True)
        if op.kernel_text:
            st.markdown(kernel_html(op.kernel_text), unsafe_allow_html=True)
        params = render_params(op)
        if op.uses_border:
            params.update(render_border(op))
        go = st.button("Apply  \u2192", type="primary", key="apply")
    if go:
        run_operation(op, params)

    results(op)


main()
