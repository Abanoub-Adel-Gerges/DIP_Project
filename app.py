# """
# app.py - the GUI.   Run:  python app.py
#
# Left   : lecture topics (tree), the parameters of the chosen topic, border
#          handling options, Apply / chain / undo buttons.
# Right  : INPUT (before)  |  OUTPUT (after).
# Button : "Histograms & transformation function" opens a window with the
#          input/output histograms (normalized switch) and the transformation
#          curve s = T(r) for point operations.
#
# No imaging library is used: loading/saving (image_io.py), processing
# (engine.py) and drawing (Tk canvas) are all done by this project's own code.
# """
# import math
# import threading
# import time
# import tkinter as tk
# from tkinter import filedialog, messagebox, ttk
#
# import engine as E
# import image_io
# import operations as O
# from filter_store import FilterStore
#
# BG = "#f4f4f6"
#
#
# # =============================================================== widgets ====
#
# class ScrollFrame(ttk.Frame):
#     """A vertically scrollable frame (the left control panel)."""
#
#     def __init__(self, master):
#         super().__init__(master)
#         self.canvas = tk.Canvas(self, highlightthickness=0, bg=BG)
#         sb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
#         self.inner = ttk.Frame(self.canvas)
#         self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
#         self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
#         self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
#         self.canvas.configure(yscrollcommand=sb.set)
#         self.canvas.pack(side="left", fill="both", expand=True)
#         sb.pack(side="right", fill="y")
#         self.canvas.bind("<Enter>", lambda e: self.canvas.bind_all("<MouseWheel>", self._wheel))
#         self.canvas.bind("<Leave>", lambda e: self.canvas.unbind_all("<MouseWheel>"))
#
#     def _wheel(self, e):
#         self.canvas.yview_scroll(int(-e.delta / 120), "units")
#
#
# class ImagePanel(ttk.LabelFrame):
#     """Shows an engine.Image scaled (nearest neighbour) to fit the panel."""
#
#     def __init__(self, master, title):
#         super().__init__(master, text=title)
#         self.canvas = tk.Canvas(self, bg="#202024", highlightthickness=0)
#         self.canvas.pack(fill="both", expand=True)
#         self.caption = ttk.Label(self, text="-")
#         self.caption.pack(fill="x")
#         self.image, self._photo, self._after = None, None, None
#         self.canvas.bind("<Configure>", lambda e: self._schedule())
#
#     def set_image(self, img, caption=""):
#         self.image = img
#         self.caption.config(text=caption or ("%d x %d, %s" % (img.width, img.height, "RGB" if img.channels == 3 else "gray")
#                                               if img else "-"))
#         self.render()
#
#     def _schedule(self):
#         if self._after:
#             self.after_cancel(self._after)
#         self._after = self.after(120, self.render)
#
#     def render(self):
#         self._after = None
#         self.canvas.delete("all")
#         img = self.image
#         if img is None:
#             return
#         cw, ch = max(10, self.canvas.winfo_width()), max(10, self.canvas.winfo_height())
#         s = min(cw / float(img.width), ch / float(img.height))
#         s = min(s, 8.0)
#         nw, nh = max(1, int(img.width * s)), max(1, int(img.height * s))
#         shown = img if (nw, nh) == (img.width, img.height) else E.resize_nearest(img, nw, nh)
#         self._photo = tk.PhotoImage(data=image_io.to_pnm_bytes(shown))
#         self.canvas.create_image(cw // 2, ch // 2, image=self._photo)
#
#
# class MatrixEditor(ttk.Frame):
#     """Editable filter matrix (any size) + presets + saving of your own filters."""
#
#     BUILTIN_EXTRA = {
#         "Average 3x3 (all 1/9)": "1/9 1/9 1/9\n1/9 1/9 1/9\n1/9 1/9 1/9",
#         "Average 5x5 (all 1/25)": "\n".join([" ".join(["1/25"] * 5)] * 5),
#     }
#
#     def __init__(self, master, store, initial):
#         super().__init__(master)
#         self.store, self.entries = store, []
#         self.rows_var, self.cols_var = tk.IntVar(value=3), tk.IntVar(value=3)
#
#         r0 = ttk.Frame(self)
#         r0.pack(fill="x")
#         ttk.Label(r0, text="Preset:").pack(side="left")
#         self.preset = ttk.Combobox(r0, state="readonly", width=28)
#         self.preset.pack(side="left", padx=3, fill="x", expand=True)
#         self.preset.bind("<<ComboboxSelected>>", self._load_preset)
#
#         r1 = ttk.Frame(self)
#         r1.pack(fill="x", pady=3)
#         ttk.Label(r1, text="Rows").pack(side="left")
#         ttk.Spinbox(r1, from_=1, to=15, width=3, textvariable=self.rows_var, command=self._resize).pack(side="left", padx=2)
#         ttk.Label(r1, text="Cols").pack(side="left")
#         ttk.Spinbox(r1, from_=1, to=15, width=3, textvariable=self.cols_var, command=self._resize).pack(side="left", padx=2)
#         ttk.Button(r1, text="/ sum", width=6, command=self.normalize).pack(side="left", padx=(8, 2))
#         ttk.Button(r1, text="Clear", width=6, command=lambda: self._fill([["0"] * self.cols_var.get()] * self.rows_var.get())).pack(side="left")
#
#         self.grid_frame = ttk.Frame(self)
#         self.grid_frame.pack(pady=2)
#
#         r2 = ttk.Frame(self)
#         r2.pack(fill="x", pady=(4, 0))
#         ttk.Label(r2, text="Name:").pack(side="left")
#         self.name_var = tk.StringVar()
#         ttk.Entry(r2, textvariable=self.name_var, width=16).pack(side="left", padx=3, fill="x", expand=True)
#         ttk.Button(r2, text="Save", width=6, command=self.save_filter).pack(side="left")
#         ttk.Button(r2, text="Delete", width=6, command=self.delete_filter).pack(side="left", padx=2)
#         ttk.Label(self, text="Fractions like 1/16 are fine. Saved filters are kept in custom_filters.json.",
#                   wraplength=300, foreground="#666").pack(fill="x")
#
#         self.refresh_presets()
#         self.set_text(initial)
#
#     # -- preset list
#     def _all_presets(self):
#         d = {}
#         d.update(self.BUILTIN_EXTRA)
#         d.update(O.PRESET_KERNELS)
#         return d
#
#     def refresh_presets(self):
#         names = list(self._all_presets()) + ["* " + n for n in self.store.names()]
#         self.preset["values"] = names
#
#     def _load_preset(self, _=None):
#         name = self.preset.get()
#         if name.startswith("* "):
#             real = name[2:]
#             self.set_text(self.store.matrix_text(real))
#             self.name_var.set(real)
#         else:
#             self.set_text(self._all_presets()[name])
#             self.name_var.set("")
#
#     # -- grid handling
#     def _fill(self, rows):
#         for w in self.grid_frame.winfo_children():
#             w.destroy()
#         self.entries = []
#         for y, row in enumerate(rows):
#             line = []
#             for x, val in enumerate(row):
#                 e = ttk.Entry(self.grid_frame, width=6, justify="center")
#                 e.insert(0, val)
#                 e.grid(row=y, column=x, padx=1, pady=1)
#                 line.append(e)
#             self.entries.append(line)
#         self.rows_var.set(len(rows))
#         self.cols_var.set(len(rows[0]))
#
#     def _resize(self):
#         try:
#             r, c = int(self.rows_var.get()), int(self.cols_var.get())
#         except (ValueError, tk.TclError):
#             return
#         old = [[e.get() for e in line] for line in self.entries]
#         self._fill([[old[y][x] if y < len(old) and x < len(old[0]) else "0" for x in range(c)] for y in range(r)])
#
#     def set_text(self, text):
#         rows = [[t for t in line.replace(",", " ").split()] for line in text.replace(";", "\n").splitlines() if line.strip()]
#         self._fill(rows or [["1"]])
#
#     def get_text(self):
#         return "\n".join(" ".join(e.get().strip() or "0" for e in line) for line in self.entries)
#
#     def normalize(self):
#         try:
#             m = E.normalize_kernel(E.parse_matrix(self.get_text()))
#         except ValueError as ex:
#             messagebox.showerror("Matrix", str(ex))
#             return
#         self._fill([["%.6g" % v for v in row] for row in m])
#
#     # -- persistence
#     def save_filter(self):
#         try:
#             self.store.add(self.name_var.get(), self.get_text())
#         except ValueError as ex:
#             messagebox.showerror("Cannot save filter", str(ex))
#             return
#         self.refresh_presets()
#         messagebox.showinfo("Saved", "Filter '%s' saved.\nIt will be here next time you open the app."
#                             % self.name_var.get().strip())
#
#     def delete_filter(self):
#         name = self.name_var.get().strip()
#         if name in self.store.filters and messagebox.askyesno("Delete", "Delete saved filter '%s'?" % name):
#             self.store.remove(name)
#             self.refresh_presets()
#             self.preset.set("")
#
#
# class HistogramWindow(tk.Toplevel):
#     """Input / output histograms (+ normalized switch) and transformation function."""
#     W, H = 330, 210
#
#     def __init__(self, app):
#         super().__init__(app.root)
#         self.app = app
#         self.title("Histograms & transformation function")
#         self.protocol("WM_DELETE_WINDOW", self._close)
#         self.norm = tk.BooleanVar(value=False)
#         ttk.Checkbutton(self, text="Normalized histogram  p(r) = n_r / n", variable=self.norm,
#                         command=self.refresh).grid(row=0, column=0, columnspan=2, sticky="w", padx=8, pady=4)
#         self.cv = {}
#         for i, (key, title) in enumerate((("in", "Input histogram"), ("out", "Output histogram"),
#                                           ("t", "Transformation function  s = T(r)"))):
#             f = ttk.LabelFrame(self, text=title)
#             f.grid(row=1 + i // 2, column=i % 2, padx=6, pady=4)
#             c = tk.Canvas(f, width=self.W, height=self.H, bg="white", highlightthickness=0)
#             c.pack()
#             self.cv[key] = c
#         self.refresh()
#
#     def _close(self):
#         self.app.hist_win = None
#         self.destroy()
#
#     # ---- drawing
#     def _axes(self, c):
#         l, t, r, b = 42, 12, 10, 24
#         pw, ph = self.W - l - r, self.H - t - b
#         c.create_line(l, t, l, t + ph, fill="#888")
#         c.create_line(l, t + ph, l + pw, t + ph, fill="#888")
#         c.create_text(l, t + ph + 11, text="0", fill="#444")
#         c.create_text(l + pw, t + ph + 11, text="255", fill="#444", anchor="e")
#         return l, t, pw, ph
#
#     def _hist(self, c, img):
#         c.delete("all")
#         if img is None:
#             c.create_text(self.W // 2, self.H // 2, text="(no image)", fill="#888")
#             return
#         l, t, pw, ph = self._axes(c)
#         planes = E.split_planes(img)
#         series = [E.histogram(p) for p in planes]
#         if self.norm.get():
#             series = [E.normalized_histogram(s) for s in series]
#         top = max(max(s) for s in series) or 1
#         c.create_text(l - 4, t + 4, text=("%.4f" % top) if self.norm.get() else str(int(top)), anchor="e", fill="#444")
#         if len(series) == 1:
#             for i, v in enumerate(series[0]):
#                 x = l + i * pw / 255.0
#                 c.create_line(x, t + ph, x, t + ph - ph * v / top, fill="#555")
#         else:
#             for s, col in zip(series, ("#d33", "#2a2", "#33d")):
#                 pts = []
#                 for i, v in enumerate(s):
#                     pts += [l + i * pw / 255.0, t + ph - ph * v / top]
#                 c.create_line(*pts, fill=col)
#
#     def _transform(self, c, lut):
#         c.delete("all")
#         l, t, pw, ph = self._axes(c)
#         if lut is None:
#             c.create_text(l + pw / 2, t + ph / 2, fill="#888", justify="center",
#                           text="No point transformation\nfor this operation\n(a filter looks at neighbours)")
#             return
#         c.create_line(l, t + ph, l + pw, t, fill="#bbb", dash=(3, 3))      # s = r
#         pts = []
#         for r in range(256):
#             pts += [l + r * pw / 255.0, t + ph - ph * lut[r] / 255.0]
#         c.create_line(*pts, fill="#c22", width=2)
#         c.create_text(l - 4, t + 4, text="255", anchor="e", fill="#444")
#         c.create_text(self.W - 14, t + ph - 8, text="r", fill="#444")
#
#     def refresh(self):
#         a = self.app
#         self._hist(self.cv["in"], a.current)
#         self._hist(self.cv["out"], a.output.image if a.output else None)
#         self._transform(self.cv["t"], a.output.transform if a.output else None)
#
#
# # ================================================================== app ====
#
# class App:
#     def __init__(self, root):
#         self.root = root
#         root.title("DIP Studio - Digital Image Processing")
#         root.geometry("1240x780")
#         root.minsize(980, 600)
#         self.store = FilterStore()
#         self.original = self.current = None
#         self.output = None
#         self.history = []
#         self.hist_win = None
#         self.sel_op = None
#         self.pvars = {}                 # param name -> (var, spec)
#         self.prows = {}                 # param name -> widget (for show/hide)
#         self.matrix_editor = None
#         self.queue, self.running, self.prog = [], False, 0.0
#         self.max_side = tk.IntVar(value=512)
#
#         self._style()
#         self._menu()
#         self._layout()
#         self.generate_sample()
#
#     # ------------------------------------------------------------ setup ----
#     def _style(self):
#         st = ttk.Style()
#         try:
#             st.theme_use("clam")
#         except tk.TclError:
#             pass
#         self.root.configure(bg=BG)
#         st.configure("TFrame", background=BG)
#         st.configure("TLabel", background=BG)
#         st.configure("TLabelframe", background=BG)
#         st.configure("TLabelframe.Label", background=BG, font=("Segoe UI", 9, "bold"))
#         st.configure("TCheckbutton", background=BG)
#         st.configure("TRadiobutton", background=BG)
#         st.configure("Accent.TButton", font=("Segoe UI", 10, "bold"))
#
#     def _menu(self):
#         m = tk.Menu(self.root)
#         f = tk.Menu(m, tearoff=0)
#         f.add_command(label="Open image...", command=self.open_image, accelerator="Ctrl+O")
#         f.add_command(label="Generate sample image", command=self.generate_sample)
#         f.add_command(label="Save output as...", command=self.save_output, accelerator="Ctrl+S")
#         f.add_separator()
#         f.add_command(label="Quit", command=self.root.destroy)
#         m.add_cascade(label="File", menu=f)
#         e = tk.Menu(m, tearoff=0)
#         e.add_command(label="Use output as new input", command=self.chain, accelerator="Ctrl+Enter")
#         e.add_command(label="Undo", command=self.undo, accelerator="Ctrl+Z")
#         e.add_command(label="Reset to original", command=self.reset)
#         e.add_command(label="Convert input to grayscale", command=self.to_gray)
#         m.add_cascade(label="Edit", menu=e)
#         v = tk.Menu(m, tearoff=0)
#         v.add_command(label="Histograms & transformation function", command=self.show_hist)
#         m.add_cascade(label="View", menu=v)
#         h = tk.Menu(m, tearoff=0)
#         h.add_command(label="How to use", command=self.show_help)
#         m.add_cascade(label="Help", menu=h)
#         self.root.config(menu=m)
#         self.root.bind("<Control-o>", lambda e: self.open_image())
#         self.root.bind("<Control-s>", lambda e: self.save_output())
#         self.root.bind("<Control-z>", lambda e: self.undo())
#         self.root.bind("<Control-Return>", lambda e: self.chain())
#
#     def _layout(self):
#         pw = ttk.PanedWindow(self.root, orient="horizontal")
#         pw.pack(fill="both", expand=True)
#
#         # ---- left: tree + params
#         left = ttk.Frame(pw, width=370)
#         pw.add(left, weight=0)
#         top = ttk.Frame(left)
#         top.pack(fill="x", padx=6, pady=(6, 2))
#         ttk.Button(top, text="Open image...", command=self.open_image).pack(side="left")
#         ttk.Button(top, text="To gray", command=self.to_gray).pack(side="left", padx=4)
#         ttk.Label(top, text="max side").pack(side="left", padx=(6, 1))
#         ttk.Spinbox(top, from_=0, to=4000, increment=64, width=5, textvariable=self.max_side).pack(side="left")
#
#         tf = ttk.Frame(left)
#         tf.pack(fill="x", padx=6, pady=4)
#         self.tree = ttk.Treeview(tf, show="tree", height=10, selectmode="browse")
#         tsb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
#         self.tree.configure(yscrollcommand=tsb.set)
#         self.tree.pack(side="left", fill="x", expand=True)
#         tsb.pack(side="right", fill="y")
#         for n, title in O.LECTURES.items():
#             parent = self.tree.insert("", "end", iid="lec%d" % n, text=title, open=(n == 4))
#             for op in O.operations_for_lecture(n):
#                 self.tree.insert(parent, "end", iid="op:%s:%d" % (op.key, n), text=op.title)
#         self.tree.bind("<<TreeviewSelect>>", self._on_select)
#
#         self.scroll = ScrollFrame(left)
#         self.scroll.pack(fill="both", expand=True, padx=6)
#         self.form = self.scroll.inner
#
#         bar = ttk.Frame(left)
#         bar.pack(fill="x", padx=6, pady=4)
#         self.btn_apply = ttk.Button(bar, text="Apply", style="Accent.TButton", command=self.apply)
#         self.btn_apply.pack(side="left", fill="x", expand=True)
#         ttk.Button(bar, text="Output \u2192 input", command=self.chain).pack(side="left", padx=3)
#         ttk.Button(bar, text="Undo", width=6, command=self.undo).pack(side="left")
#         ttk.Button(left, text="Histograms & transformation function", command=self.show_hist).pack(fill="x", padx=6)
#         self.progress = ttk.Progressbar(left, maximum=1.0)
#         self.progress.pack(fill="x", padx=6, pady=(6, 2))
#         self.status = ttk.Label(left, text="Ready", wraplength=350, foreground="#335")
#         self.status.pack(fill="x", padx=6, pady=(0, 6))
#
#         # ---- right: before / after
#         right = ttk.Frame(pw)
#         pw.add(right, weight=1)
#         right.columnconfigure(0, weight=1, uniform="p")
#         right.columnconfigure(1, weight=1, uniform="p")
#         right.rowconfigure(0, weight=1)
#         self.p_in = ImagePanel(right, "INPUT  (before)")
#         self.p_out = ImagePanel(right, "OUTPUT  (after)")
#         self.p_in.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
#         self.p_out.grid(row=0, column=1, sticky="nsew", padx=4, pady=4)
#
#         # border options (built once, shown only for filter operations)
#         self.edge_var = tk.StringVar(value="extend")
#         self.padv_var = tk.IntVar(value=0)
#         self.conv_var = tk.StringVar(value="correlation")
#         self.post_var = tk.StringVar(value="clip")
#
#     # ------------------------------------------------------ parameter form --
#     def _on_select(self, _=None):
#         sel = self.tree.selection()
#         if not sel or not sel[0].startswith("op:"):
#             return
#         key = sel[0].split(":")[1]
#         self.sel_op = next(o for o in O.OPERATIONS if o.key == key)
#         self.build_form(self.sel_op)
#
#     def build_form(self, op):
#         for w in self.form.winfo_children():
#             w.destroy()
#         self.pvars, self.prows, self.matrix_editor = {}, {}, None
#         ttk.Label(self.form, text=op.title, font=("Segoe UI", 11, "bold"), wraplength=330).pack(anchor="w", pady=(4, 0))
#         if op.desc:
#             ttk.Label(self.form, text=op.desc, wraplength=330, foreground="#555").pack(anchor="w", pady=(0, 4))
#         if op.kernel_text:
#             ttk.Label(self.form, text="Kernel:\n" + op.kernel_text.replace(" ", "   "), font=("Consolas", 10),
#                       justify="left").pack(anchor="w", pady=2)
#
#         pf = ttk.Frame(self.form)
#         pf.pack(fill="x")
#         pf.columnconfigure(1, weight=1)
#         for i, sp in enumerate(op.params):
#             kind, name = sp["kind"], sp["name"]
#             if kind == "matrix":
#                 self.matrix_editor = MatrixEditor(pf, self.store, sp["default"])
#                 self.matrix_editor.grid(row=i, column=0, columnspan=2, sticky="ew", pady=3)
#                 self.prows[name] = [self.matrix_editor]
#                 continue
#             lab = ttk.Label(pf, text=sp["label"], wraplength=170)
#             lab.grid(row=i, column=0, sticky="w", pady=2)
#             if kind == "int":
#                 var = tk.StringVar(value=str(sp["default"]))
#                 w = ttk.Spinbox(pf, from_=sp.get("min", 0), to=sp.get("max", 255), width=8, textvariable=var)
#             elif kind == "float":
#                 var = tk.StringVar(value=str(sp["default"]))
#                 w = ttk.Spinbox(pf, from_=sp.get("min", 0), to=sp.get("max", 1e6), increment=sp.get("step", 0.1),
#                                 width=8, textvariable=var)
#             elif kind == "choice":
#                 var = tk.StringVar(value=sp["default"])
#                 w = ttk.Combobox(pf, values=sp["choices"], textvariable=var, state="readonly", width=22)
#                 w.bind("<<ComboboxSelected>>", lambda e: self._visibility(op))
#             elif kind == "bool":
#                 var = tk.BooleanVar(value=sp["default"])
#                 w = ttk.Checkbutton(pf, variable=var, command=lambda: self._visibility(op))
#             else:                                                     # text
#                 var = tk.StringVar(value=sp["default"])
#                 w = ttk.Entry(pf, textvariable=var, width=14)
#             w.grid(row=i, column=1, sticky="w", pady=2)
#             self.pvars[name] = (var, sp)
#             self.prows[name] = [lab, w]
#         self._visibility(op)
#
#         if op.uses_border:
#             self._border_box(op)
#
#     def _visibility(self, op):
#         for sp in op.params:
#             if "when" not in sp:
#                 continue
#             dep, allowed = sp["when"]
#             show = self.pvars[dep][0].get() in allowed
#             for w in self.prows[sp["name"]]:
#                 w.grid() if show else w.grid_remove()
#
#     def _border_box(self, op):
#         box = ttk.LabelFrame(self.form, text="Filter options (same for every filter)")
#         box.pack(fill="x", pady=8)
#         box.columnconfigure(1, weight=1)
#         ttk.Label(box, text="Edge handling").grid(row=0, column=0, sticky="w", padx=4, pady=2)
#         cb = ttk.Combobox(box, values=list(E.EDGE_MODES), textvariable=self.edge_var, state="readonly", width=12)
#         cb.grid(row=0, column=1, sticky="w")
#         hint = ttk.Label(box, text=E.EDGE_HELP[self.edge_var.get()], wraplength=320, foreground="#555")
#         hint.grid(row=1, column=0, columnspan=2, sticky="w", padx=4)
#         cb.bind("<<ComboboxSelected>>", lambda e: hint.config(text=E.EDGE_HELP[self.edge_var.get()]))
#         ttk.Label(box, text="Pad value (pad mode)").grid(row=2, column=0, sticky="w", padx=4, pady=2)
#         ttk.Spinbox(box, from_=0, to=255, width=6, textvariable=self.padv_var).grid(row=2, column=1, sticky="w")
#         ttk.Label(box, text="Operation").grid(row=3, column=0, sticky="w", padx=4)
#         rb = ttk.Frame(box)
#         rb.grid(row=3, column=1, sticky="w")
#         ttk.Radiobutton(rb, text="correlation", value="correlation", variable=self.conv_var).pack(side="left")
#         ttk.Radiobutton(rb, text="convolution", value="convolution", variable=self.conv_var).pack(side="left")
#         ttk.Label(box, text="Result values").grid(row=4, column=0, sticky="w", padx=4, pady=2)
#         self.post_var.set(op.post_default)
#         ttk.Combobox(box, values=list(E.POST_MODES), textvariable=self.post_var, state="readonly",
#                      width=12).grid(row=4, column=1, sticky="w")
#         ttk.Label(box, text="clip: clamp to 0-255   abs: |value| (edges)   normalize: stretch to 0-255",
#                   wraplength=320, foreground="#777").grid(row=5, column=0, columnspan=2, sticky="w", padx=4, pady=(0, 3))
#
#     def collect(self, op):
#         p = {}
#         for name, (var, sp) in self.pvars.items():
#             kind, label = sp["kind"], sp["label"]
#             raw = var.get()
#             if kind in ("int", "float"):
#                 try:
#                     val = int(float(raw)) if kind == "int" else float(raw)
#                 except (ValueError, tk.TclError):
#                     raise ValueError("'%s' must be a number." % label)
#                 lo, hi = sp.get("min"), sp.get("max")
#                 if (lo is not None and val < lo) or (hi is not None and val > hi):
#                     raise ValueError("'%s' must be between %s and %s." % (label, lo, hi))
#                 p[name] = val
#             else:
#                 p[name] = raw
#         if self.matrix_editor:
#             text = self.matrix_editor.get_text()
#             E.parse_matrix(text)                       # validates, raises ValueError
#             p["matrix"] = text
#         if op.uses_border:
#             try:
#                 pad = int(self.padv_var.get())
#             except (ValueError, tk.TclError):
#                 raise ValueError("Pad value must be a whole number 0-255.")
#             p.update(edge=self.edge_var.get(), pad_value=pad, conv_mode=self.conv_var.get(),
#                      post=self.post_var.get())
#         return p
#
#     # ------------------------------------------------------------- running --
#     def apply(self):
#         if self.current is None:
#             messagebox.showinfo("No image", "Open an image first (File > Open image...).")
#             return
#         if self.sel_op is None:
#             messagebox.showinfo("Pick a topic", "Choose a topic from the list first.")
#             return
#         if self.running:
#             return
#         op = self.sel_op
#         try:
#             p = self.collect(op)
#         except ValueError as ex:
#             messagebox.showerror("Check the parameters", str(ex))
#             return
#         p["_progress"] = lambda f: setattr(self, "prog", f)
#         self.running, self.prog, self.result_box = True, 0.0, {}
#         self.btn_apply.state(["disabled"])
#         self.status.config(text="Working...")
#         img, t0 = self.current, time.time()
#
#         def work():
#             try:
#                 self.result_box["res"] = op.run(img, p)
#             except Exception as ex:                               # shown in the UI thread
#                 self.result_box["err"] = ex
#             self.result_box["dt"] = time.time() - t0
#         threading.Thread(target=work, daemon=True).start()
#         self.root.after(80, self._poll)
#
#     def _poll(self):
#         self.progress["value"] = self.prog
#         if "dt" not in self.result_box:
#             self.root.after(80, self._poll)
#             return
#         self.running = False
#         self.btn_apply.state(["!disabled"])
#         self.progress["value"] = 0
#         if "err" in self.result_box:
#             self.status.config(text="Error")
#             messagebox.showerror("Operation failed", str(self.result_box["err"]))
#             return
#         self.output = self.result_box["res"]
#         self.p_out.set_image(self.output.image)
#         self.status.config(text="%s - done in %.2fs.  %s" % (self.sel_op.title, self.result_box["dt"], self.output.info))
#         if self.hist_win:
#             self.hist_win.refresh()
#
#     # ------------------------------------------------------- image handling --
#     def _set_input(self, img, keep_history=True):
#         if keep_history and self.current is not None:
#             self.history.append(self.current)
#             self.history = self.history[-20:]
#         self.current = img
#         self.output = None
#         self.p_in.set_image(img)
#         self.p_out.set_image(None, "run an operation")
#         self.p_out.canvas.delete("all")
#         if self.hist_win:
#             self.hist_win.refresh()
#
#     def open_image(self):
#         path = filedialog.askopenfilename(title="Open image", filetypes=[
#             ("Images", "*.png *.bmp *.pgm *.ppm *.pnm *.jpg *.jpeg *.tif *.tiff"), ("All files", "*.*")])
#         if not path:
#             return
#         try:
#             img = image_io.load_image(path)
#         except Exception as ex:
#             messagebox.showerror("Cannot open image", str(ex))
#             return
#         m = self.max_side.get()
#         if m and max(img.width, img.height) > m:
#             s = m / float(max(img.width, img.height))
#             img = E.resize_nearest(img, img.width * s, img.height * s)
#             self.status.config(text="Large image shrunk to fit %d px (pure-Python processing; change 'max side' to alter)." % m)
#         self.original = img
#         self.history = []
#         self._set_input(img, keep_history=False)
#
#     def generate_sample(self):
#         w = h = 256
#         px = []
#         for y in range(h):
#             for x in range(w):
#                 v = 40 + 0.35 * x                                  # low-contrast gradient
#                 if (x - 90) ** 2 + (y - 100) ** 2 < 55 ** 2:
#                     v = 120 + 40 * math.sin(x / 6.0)
#                 if 150 < x < 230 and 140 < y < 220:
#                     v = 90 if (x // 8 + y // 8) % 2 else 150
#                 if abs(x - y) < 2:
#                     v = 200
#                 px.append(int(v))
#         self.original = E.merge_planes([px], w, h)
#         self.history = []
#         self._set_input(self.original, keep_history=False)
#
#     def save_output(self):
#         img = self.output.image if self.output else self.current
#         if img is None:
#             return
#         path = filedialog.asksaveasfilename(title="Save image", defaultextension=".png",
#                                             filetypes=[("PNG", "*.png"), ("BMP", "*.bmp"),
#                                                        ("PGM/PPM", "*.pgm *.ppm")])
#         if path:
#             try:
#                 image_io.save_image(img, path)
#                 self.status.config(text="Saved " + path)
#             except Exception as ex:
#                 messagebox.showerror("Cannot save", str(ex))
#
#     def chain(self):
#         if self.output is None:
#             self.status.config(text="Nothing to chain yet - apply an operation first.")
#             return
#         self._set_input(self.output.image)
#         self.status.config(text="Output is now the input - you can stack operations.")
#
#     def undo(self):
#         if self.history:
#             self._set_input(self.history.pop(), keep_history=False)
#
#     def reset(self):
#         if self.original is not None:
#             self.history = []
#             self._set_input(self.original, keep_history=False)
#
#     def to_gray(self):
#         if self.current is not None and self.current.channels == 3:
#             self._set_input(E.to_gray(self.current))
#
#     # --------------------------------------------------------------- misc ----
#     def show_hist(self):
#         if self.hist_win:
#             self.hist_win.lift()
#             self.hist_win.refresh()
#         else:
#             self.hist_win = HistogramWindow(self)
#
#     def show_help(self):
#         messagebox.showinfo("How to use", (
#             "1. Open an image (or use the generated sample).\n"
#             "2. Pick a topic in the tree, set its parameters, press Apply.\n"
#             "3. INPUT (before) and OUTPUT (after) are shown side by side.\n"
#             "4. 'Output -> input' lets you stack operations (e.g. add noise, then median).\n"
#             "5. 'Histograms & transformation function' shows histograms (normalized switch)\n"
#             "   and the curve s = T(r) for point operations such as equalization.\n\n"
#             "General spatial filter: type any matrix (3x3, 4x4, 5x5, ...), choose the\n"
#             "edge handling and save it with a name - saved filters survive restarts.\n"
#             "All lecture filters use this same engine function with a different matrix."))
#
#
# def main():
#     root = tk.Tk()
#     App(root)
#     root.mainloop()
#
#
# if __name__ == "__main__":
#     main()
