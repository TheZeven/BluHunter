"""
BluHunter companion app.

Reads:
  app/data/spells.json        (built by build_data.py from BG-Wiki + Windower resources)
  ../data/<Character>.json    (written live by the BluHunter Windower addon)

Run with:  pythonw bluhunter.pyw     (or  //bh open  in game)
Requires:  Python 3.9+, Pillow  (pip install pillow)
"""
import hashlib
import json
import os
import queue
import re
import sys
import threading
import time
import tkinter as tk
import urllib.request
import webbrowser
from tkinter import filedialog, messagebox, ttk

try:
    from PIL import Image, ImageTk
except ImportError:  # pragma: no cover
    Image = ImageTk = None

FROZEN = getattr(sys, "frozen", False)
if FROZEN:                                 # packaged as BluHunter.exe
    HERE = os.path.dirname(os.path.abspath(sys.executable))
else:
    HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_data  # noqa: E402

BUNDLED_DB = os.path.join(getattr(sys, "_MEIPASS", HERE), "spells.json")   # copy shipped inside the exe

# Ready-made hunt lists: the spell sets from "The Beast Within -- A Guide to Blue Mage"
# (https://www.ffxiah.com/node/25).  Names use the game's short forms, as in spells.json.
HUNT_PRESETS = [
    ("Basic DD Spec", "55 set points", [
        "Quad. Continuum", "Delta Thrust", "Barbed Crescent", "Empty Thrash", "Heavy Strike", "Thrashing Assault",
        "Sudden Lunge", "Nat. Meditation", "Erratic Flutter", "Battery Charge", "Winds of Promy.",
        "Molting Plumage", "Blazing Bound", "Fantod"]),
    ("Intermediate DD Spec", "65 set points", [
        "Quad. Continuum", "Delta Thrust", "Barbed Crescent", "Empty Thrash", "Heavy Strike", "Thrashing Assault",
        "Sudden Lunge", "Glutinous Dart", "Sweeping Gouge", "Nat. Meditation", "Erratic Flutter",
        "Winds of Promy.", "White Wind", "Cocoon", "Molting Plumage", "Blazing Bound", "Fantod"]),
    ("Advanced DD Spec", "70 set points + 100 JP gift, every flex-slot option included", [
        "Quad. Continuum", "Delta Thrust", "Barbed Crescent", "Empty Thrash", "Heavy Strike", "Thrashing Assault",
        "Sudden Lunge", "Glutinous Dart", "Sinker Drill", "Sweeping Gouge", "Paralyzing Triad", "Nat. Meditation",
        "Erratic Flutter", "Barrier Tusk", "Magic Fruit", "Occultation", "Saline Coat", "Battery Charge",
        "Magic Barrier", "Dream Flower", "Diffusion Ray", "Molting Plumage", "Blazing Bound", "Fantod"]),
    ("Zahak Reborn (Expert DD Spec)", "80 set points + 1200 JP gift", [
        "Delta Thrust", "Barbed Crescent", "Empty Thrash", "Heavy Strike", "Thrashing Assault", "Sudden Lunge",
        "Sickle Slash", "Tail Slap", "Sinker Drill", "Paralyzing Triad", "Fantod", "Diffusion Ray",
        "Nat. Meditation", "Anvil Lightning", "Erratic Flutter", "Magic Fruit", "Tenebral Crush"]),
    ("Dynamis Spec", "60 set points", [
        "Quad. Continuum", "Delta Thrust", "Barbed Crescent", "Empty Thrash", "Heavy Strike", "Sudden Lunge",
        "Glutinous Dart", "Whirl of Rage", "Erratic Flutter", "Battery Charge", "Winds of Promy.",
        "Animating Wail", "Mortal Ray", "Blazing Bound", "Fantod", "Charged Whisker", "Evryone. Grudge",
        "Amorphic Spikes"]),
    ("AoE Spec", "59 set points", [
        "Delta Thrust", "Barbed Crescent", "Glutinous Dart", "Spectral Floe", "Subduction", "Entomb",
        "Tenebral Crush", "Cocoon", "Barrier Tusk", "Occultation", "Diamondhide", "Dream Flower", "Magic Fruit",
        "Magic Hammer", "Battery Charge"]),
    ("Omen AoE Spec", "80 set points, 1200 JP gift very helpful", [
        "Barbed Crescent", "Delta Thrust", "Empty Thrash", "Heavy Strike", "Thrashing Assault", "Sudden Lunge",
        "Fantod", "Screwdriver", "Silent Storm", "Tem. Upheaval", "Occultation", "Dream Flower",
        "Sheep Song", "Nat. Meditation", "Cocoon", "Erratic Flutter", "Magic Fruit", "Regeneration", "Entomb",
        "Spectral Floe"]),
    # Not from the guide: Phoenix.Oyama's RUN/BLU turtle set from the same FFXIAH thread (page 400, 2020-12-05),
    # plus Soporific, which Asura.Madotsukii listed with the other go-to enmity spells (2020-12-04).
    ("Sub BLU Tanking (RUN/BLU, PLD/BLU)", "30 set points, all level 48 or lower; Soporific is a flex pick", [
        "Cocoon", "Jettatura", "Helldive", "Grand Slam", "Geist Wall", "Sheep Song", "Wild Oats", "Refueling",
        "Blank Gaze", "Healing Breeze", "Wild Carrot", "Soporific"]),
]


def _parents(path, depth):
    out = [path]
    for _ in range(depth):
        parent = os.path.dirname(out[-1])
        if parent == out[-1]:
            break
        out.append(parent)
    return out


def find_addon_root(start):
    """The folder holding BluHunter.lua, wherever the exe was dropped (app/, the addon folder, addons/...)."""
    for d in _parents(start, 3):
        if os.path.isfile(os.path.join(d, "BluHunter.lua")):
            return d
        if os.path.isfile(os.path.join(d, "BluHunter", "BluHunter.lua")):
            return os.path.join(d, "BluHunter")
    return os.path.dirname(start) if os.path.basename(start).lower() == "app" else start


def find_windower_root(addon_root, saved=None):
    for d in ([saved] if saved else []) + _parents(addon_root, 6):
        if d and os.path.isfile(os.path.join(d, "res", "spells.lua")):
            return d
    return None


def writable(folder):
    try:
        os.makedirs(folder, exist_ok=True)
        probe = os.path.join(folder, ".bluhunter_write_test")
        with open(probe, "w") as f:
            f.write("ok")
        os.remove(probe)
        return True
    except OSError:
        return False


ADDON_ROOT = find_addon_root(HERE)
APP_DIR = os.path.join(ADDON_ROOT, "app")
ADDON_DATA = os.path.join(ADDON_ROOT, "data")
# Windower often lives under Program Files, where a non-admin app can't write: fall back to LocalAppData.
USER_DIR = APP_DIR if writable(os.path.join(APP_DIR, "cache")) else \
    os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "BluHunter")
MAP_CACHE = os.path.join(USER_DIR, "cache", "maps")
PREFS = os.path.join(USER_DIR, "cache", "prefs.json")
UA = "BluHunter/1.0 (Windower companion app)"


def spell_db_candidates():
    """Newest-first places a spells.json may live: user rebuild, addon folder, copy inside the exe."""
    paths = [os.path.join(USER_DIR, "data", "spells.json"), os.path.join(APP_DIR, "data", "spells.json")]
    found = [p for p in dict.fromkeys(paths) if os.path.isfile(p)]
    found.sort(key=os.path.getmtime, reverse=True)
    return found + ([BUNDLED_DB] if os.path.isfile(BUNDLED_DB) else [])

# ---------------------------------------------------------------- palette
BG, PANEL, FG, MUTED = "#14161c", "#1d2029", "#e6e8ef", "#8a90a2"
ACCENT, GOOD, WARN, BAD, LEARNED = "#4aa3ff", "#4cd07d", "#f0b84a", "#ef5f5f", "#6f8f7a"


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return default


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)


def ago(ts):
    if not ts:
        return "never"
    s = int(time.time() - ts)
    if s < 60:
        return f"{s}s ago"
    if s < 3600:
        return f"{s // 60}m ago"
    if s < 86400:
        return f"{s // 3600}h ago"
    return f"{s // 86400}d ago"


def level_key(src):
    """'5-8' -> (5, 8), '135' -> (135, 135), '' -> UNKNOWN_LEVEL (sorts last)."""
    nums = [int(n) for n in re.findall(r"\d+", src.get("level") or "")]
    if not nums:
        return UNKNOWN_LEVEL
    return (min(nums), max(nums))


UNKNOWN_LEVEL = (10**6, 10**6)


def norm_zone(z):
    return re.sub(r"[^a-z0-9]", "", (z or "").lower())


class BluHunter(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("BluHunter")
        self.geometry("1280x820")
        self.minsize(980, 640)
        self.configure(bg=BG)
        ico = os.path.join(getattr(sys, "_MEIPASS", HERE), "bluhunter.ico")
        if os.path.exists(ico):
            try:
                self.iconbitmap(default=ico)
            except tk.TclError:
                pass

        self.prefs = load_json(PREFS, {}) or {}
        self.db = None
        self.spells = []
        self.by_id = {}
        self.chars = {}          # name -> (mtime, data)
        self.char = None         # current character data
        self.sel_spell = None
        self.sel_source = None
        self.map_img = None
        self.map_src_img = None
        self.map_jobs = queue.Queue()
        self.map_loading = None
        # Hunt list: spell ids picked to hunt, kept in prefs.json so it survives closing the app.
        self.hunt = [int(i) for i in dict.fromkeys(self.prefs.get("hunt_list", [])) if str(i).isdigit()]
        self.hunt_win = None

        self._style()
        self._build()
        self.load_db()
        self.poll_addon()
        if self.prefs.get("hunt_open"):
            self.after(300, self.open_hunt)
        self.after(100, self._drain_map_queue)
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    # ------------------------------------------------------------ setup
    def _style(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure(".", background=BG, foreground=FG, fieldbackground=PANEL, bordercolor="#2a2e3a",
                    lightcolor=PANEL, darkcolor=PANEL, font=("Segoe UI", 10))
        s.configure("TFrame", background=BG)
        s.configure("Panel.TFrame", background=PANEL)
        s.configure("TLabel", background=BG, foreground=FG)
        s.configure("Panel.TLabel", background=PANEL)
        s.configure("Muted.TLabel", foreground=MUTED)
        s.configure("PanelMuted.TLabel", background=PANEL, foreground=MUTED)
        s.configure("Title.TLabel", background=PANEL, font=("Segoe UI Semibold", 18))
        s.configure("Verdict.TLabel", background=PANEL, font=("Segoe UI Semibold", 12))
        s.configure("Head.TLabel", font=("Segoe UI Semibold", 11))
        s.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=FG, rowheight=24,
                    borderwidth=0)
        s.map("Treeview", background=[("selected", "#2d4b73")], foreground=[("selected", "#ffffff")])
        s.configure("Treeview.Heading", background="#232733", foreground=MUTED, relief="flat",
                    font=("Segoe UI Semibold", 9))
        s.map("Treeview.Heading", background=[("active", "#2a2f3d")])
        s.configure("TButton", background="#262b38", foreground=FG, borderwidth=0, padding=(10, 4))
        s.map("TButton", background=[("active", "#323949")])
        s.configure("Accent.TButton", background="#1f5fa8")
        s.map("Accent.TButton", background=[("active", "#2a73c6")])
        s.configure("TEntry", fieldbackground=PANEL, foreground=FG, insertcolor=FG)
        s.configure("TCombobox", fieldbackground=PANEL, background="#262b38", foreground=FG, arrowcolor=FG)
        s.map("TCombobox", fieldbackground=[("readonly", PANEL)], foreground=[("readonly", FG)])
        s.configure("TSpinbox", fieldbackground=PANEL, foreground=FG, arrowcolor=FG, background="#262b38")
        self.option_add("*TCombobox*Listbox.background", PANEL)
        self.option_add("*TCombobox*Listbox.foreground", FG)

    def _build(self):
        # ---------- header
        head = ttk.Frame(self, padding=(14, 10))
        head.pack(fill="x")
        ttk.Label(head, text="BluHunter", font=("Segoe UI Semibold", 16), foreground=ACCENT).pack(side="left")

        self.char_var = tk.StringVar()
        self.char_box = ttk.Combobox(head, textvariable=self.char_var, state="readonly", width=16)
        self.char_box.pack(side="left", padx=(18, 6))
        self.char_box.bind("<<ComboboxSelected>>", lambda e: self.select_char(self.char_var.get()))

        self.stat_var = tk.StringVar(value="Waiting for addon data...")
        ttk.Label(head, textvariable=self.stat_var).pack(side="left", padx=8)

        ttk.Button(head, text="Update wiki data", command=self.rebuild_db).pack(side="right")
        self.hunt_btn_var = tk.StringVar()
        ttk.Button(head, textvariable=self.hunt_btn_var, style="Accent.TButton",
                   command=self.open_hunt).pack(side="right", padx=(0, 8))
        self.extra_var = tk.IntVar(value=int(self.prefs.get("extra_skill", 0)))
        sp = ttk.Spinbox(head, from_=-100, to=200, width=5, textvariable=self.extra_var,
                         command=self.refresh_all)
        sp.pack(side="right", padx=(4, 14))
        sp.bind("<KeyRelease>", lambda e: self.refresh_all())
        ttk.Label(head, text="Extra skill (gear swap):", style="Muted.TLabel").pack(side="right")

        self.zone_var = tk.StringVar()
        zl = ttk.Label(self, textvariable=self.zone_var, style="Muted.TLabel", padding=(14, 0, 14, 6))
        zl.pack(fill="x")

        # ---------- body
        body = ttk.PanedWindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        # left: list
        left = ttk.Frame(body, style="Panel.TFrame", padding=8)
        body.add(left, weight=2)
        bar = ttk.Frame(left, style="Panel.TFrame")
        bar.pack(fill="x", pady=(0, 6))
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *a: self.fill_list())
        e = ttk.Entry(bar, textvariable=self.search_var)
        e.pack(side="left", fill="x", expand=True)
        e.insert(0, "")
        self.filter_var = tk.StringVar(value=self.prefs.get("filter", "Missing"))
        fb = ttk.Combobox(bar, textvariable=self.filter_var, state="readonly", width=20,
                          values=["All", "Missing", "Learnable now", "Missing - this zone", "Learned", "Hunt list"])
        fb.pack(side="left", padx=(6, 0))
        fb.bind("<<ComboboxSelected>>", lambda e: self.fill_list())
        ttk.Label(left, text="Search spell, trait, monster, family or zone.  Double-click or Space: add/remove ★ hunt list",
                  style="PanelMuted.TLabel", font=("Segoe UI", 8)).pack(anchor="w")

        cols = ("lv", "req", "trait", "status")
        self.tree = ttk.Treeview(left, columns=cols, show="tree headings", selectmode="browse")
        self.tree.heading("#0", text="Spell", command=lambda: self.sort_by("name"))
        self.tree.heading("lv", text="Lv", command=lambda: self.sort_by("level"))
        self.tree.heading("req", text="Skill", command=lambda: self.sort_by("req_skill"))
        self.tree.heading("trait", text="Trait", command=lambda: self.sort_by("trait"))
        self.tree.heading("status", text="Status", command=lambda: self.sort_by("status"))
        self.tree.column("#0", width=190, stretch=True)
        self.tree.column("lv", width=40, anchor="center", stretch=False)
        self.tree.column("req", width=54, anchor="center", stretch=False)
        self.tree.column("trait", width=130, anchor="w", stretch=False)
        self.tree.column("status", width=110, anchor="w", stretch=False)
        self.tree.tag_configure("learned", foreground=LEARNED)
        self.tree.tag_configure("can", foreground=GOOD)
        self.tree.tag_configure("cannot", foreground=BAD)
        self.tree.tag_configure("unknown", foreground=WARN)
        ysb = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=ysb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        ysb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self.on_select_spell)
        self.tree.bind("<Double-Button-1>", self._tree_toggle_hunt)
        self.tree.bind("<space>", self._tree_toggle_hunt)
        self.tree.bind("<Button-3>", self._tree_menu)
        self.sort_key, self.sort_rev = "level", False
        self.count_var = tk.StringVar()

        # right: detail
        right = ttk.Frame(body, style="Panel.TFrame", padding=14)
        body.add(right, weight=5)
        top = ttk.Frame(right, style="Panel.TFrame")
        top.pack(fill="x")
        self.title_var = tk.StringVar(value="Select a spell")
        ttk.Label(top, textvariable=self.title_var, style="Title.TLabel").pack(side="left")
        self.wiki_btn = ttk.Button(top, text="Open on BG-Wiki", command=self.open_wiki)
        self.wiki_btn.pack(side="right")
        self.mark_var = tk.StringVar(value="☆ Add to hunt list")
        ttk.Button(top, textvariable=self.mark_var, command=lambda: self.sel_spell and self.toggle_hunt(self.sel_spell["id"])
                   ).pack(side="right", padx=(0, 8))
        self.meta_var = tk.StringVar()
        ttk.Label(right, textvariable=self.meta_var, style="PanelMuted.TLabel").pack(anchor="w")
        self.desc_var = tk.StringVar()
        ttk.Label(right, textvariable=self.desc_var, style="Panel.TLabel", wraplength=760,
                  justify="left").pack(anchor="w", pady=(4, 6))
        self.verdict = ttk.Label(right, text="", style="Verdict.TLabel", wraplength=760, justify="left")
        self.verdict.pack(anchor="w", pady=(0, 10))

        hunt_bar = ttk.Frame(right, style="Panel.TFrame")
        hunt_bar.pack(fill="x")
        ttk.Label(hunt_bar, text="WHERE TO HUNT  (sorted by monster level)", style="PanelMuted.TLabel",
                  font=("Segoe UI Semibold", 9)).pack(side="left")
        ttk.Button(hunt_bar, text="▲ Higher level", style="Accent.TButton",
                   command=lambda: self.step_level(+1)).pack(side="right")
        ttk.Button(hunt_bar, text="▼ Lower level",
                   command=lambda: self.step_level(-1)).pack(side="right", padx=(0, 6))
        self.step_note = tk.StringVar()
        ttk.Label(hunt_bar, textvariable=self.step_note, style="PanelMuted.TLabel").pack(side="right", padx=10)
        scols = ("lv", "zone", "where")
        src_frame = ttk.Frame(right, style="Panel.TFrame")
        src_frame.pack(fill="x", pady=(2, 8))
        self.src = ttk.Treeview(src_frame, columns=scols, show="tree headings", height=6, selectmode="browse")
        self.src.heading("#0", text="Monster")
        self.src.heading("lv", text="Lv")
        self.src.heading("zone", text="Zone")
        self.src.heading("where", text="Spawn / notes")
        self.src.column("#0", width=170)
        self.src.column("lv", width=60, anchor="center", stretch=False)
        self.src.column("zone", width=190)
        self.src.column("where", width=330)
        self.src.tag_configure("here", foreground=GOOD)
        ssb = ttk.Scrollbar(src_frame, orient="vertical", command=self.src.yview)
        self.src.configure(yscrollcommand=ssb.set)
        self.src.pack(side="left", fill="x", expand=True)
        ssb.pack(side="right", fill="y")
        self.src.bind("<<TreeviewSelect>>", self.on_select_source)

        self.map_caption = tk.StringVar()
        cap = ttk.Frame(right, style="Panel.TFrame")
        cap.pack(fill="x")
        ttk.Label(cap, textvariable=self.map_caption, style="PanelMuted.TLabel").pack(side="left")
        ttk.Button(cap, text="Full size", command=self.open_map_full).pack(side="right")
        self.canvas = tk.Canvas(right, bg="#0f1116", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, pady=(4, 0))
        self.canvas.bind("<Configure>", lambda e: self.render_map())
        self.canvas.bind("<Double-Button-1>", lambda e: self.open_map_full())

    # ------------------------------------------------------------ data
    def load_db(self):
        self.db = None
        for path in spell_db_candidates():
            self.db = load_json(path)
            if self.db:
                break
        if not self.db:
            if messagebox.askyesno("BluHunter", "Spell database not found.\n\nDownload it from BG-Wiki now?"
                                                " (takes about a minute)"):
                self.rebuild_db()
            return
        self.spells = self.db["spells"]
        self.by_id = {s["id"]: s for s in self.spells}
        self.refresh_all()

    def rebuild_db(self):
        windower = find_windower_root(ADDON_ROOT, self.prefs.get("windower"))
        if not windower:
            messagebox.showinfo("BluHunter", "Couldn't find your Windower folder automatically.\n\n"
                                             "Please pick the folder that contains Windower.exe.")
            picked = filedialog.askdirectory(title="Select your Windower folder")
            windower = find_windower_root(picked, picked) if picked else None
            if not windower:
                messagebox.showerror("BluHunter", "That folder doesn't contain res\\spells.lua.")
                return
            self.prefs["windower"] = windower
            save_json(PREFS, self.prefs)
        win = tk.Toplevel(self)
        win.title("Updating wiki data")
        win.configure(bg=BG)
        win.geometry("520x300")
        txt = tk.Text(win, bg=PANEL, fg=FG, relief="flat", font=("Consolas", 9))
        txt.pack(fill="both", expand=True, padx=8, pady=8)
        q = queue.Queue()

        def run():
            build_data.LOG = lambda m: q.put(str(m) + "\n")
            try:
                out_dir = os.path.join(APP_DIR, "data")
                if not writable(out_dir):
                    out_dir = os.path.join(USER_DIR, "data")
                build_data.build(res_path=os.path.join(windower, "res", "spells.lua"),
                                 out_json=os.path.join(out_dir, "spells.json"),
                                 out_lua=os.path.join(APP_DIR, "data", "mobs.lua"))
                q.put(("done", 0))
            except Exception as e:  # noqa: BLE001
                q.put(f"Build failed: {e}\n")
                q.put(("done", 1))

        def pump():
            try:
                while True:
                    item = q.get_nowait()
                    if isinstance(item, tuple):
                        txt.insert("end", "\nDone.\n" if item[1] == 0 else "\nFAILED - see above.\n")
                        if item[1] == 0:
                            self.load_db()
                            win.after(1200, win.destroy)
                        return
                    txt.insert("end", item)
                    txt.see("end")
            except queue.Empty:
                pass
            win.after(150, pump)

        threading.Thread(target=run, daemon=True).start()
        pump()

    def poll_addon(self):
        changed = False
        try:
            for fn in os.listdir(ADDON_DATA):
                if not fn.lower().endswith(".json"):
                    continue
                path = os.path.join(ADDON_DATA, fn)
                mt = os.path.getmtime(path)
                name = fn[:-5]
                if name not in self.chars or self.chars[name][0] != mt:
                    data = load_json(path)
                    if data:  # partial write -> retry next tick
                        self.chars[name] = (mt, data)
                        changed = True
        except FileNotFoundError:
            pass
        if changed:
            names = sorted(self.chars, key=lambda n: -self.chars[n][0])
            self.char_box["values"] = names
            want = self.char_var.get() or self.prefs.get("char") or names[0]
            if want not in self.chars:
                want = names[0]
            self.select_char(want, refresh=True)
        else:
            self.update_header()
        self.after(1500, self.poll_addon)

    def select_char(self, name, refresh=True):
        self.char_var.set(name)
        self.char = self.chars.get(name, (0, None))[1]
        self.prefs["char"] = name
        if refresh:
            self.refresh_all()

    # ------------------------------------------------------------ logic
    def extra(self):
        try:
            return int(self.extra_var.get())
        except (tk.TclError, ValueError):
            return 0

    def effective_skill(self):
        if not self.char or self.char.get("skill") is None:
            return None
        return int(self.char["skill"]) + int(self.char.get("gear_bonus") or 0) + self.extra()

    def learned_ids(self):
        return set(self.char.get("learned", [])) if self.char else set()

    def status(self, spell):
        """-> (tag, short text)"""
        if spell["id"] in self.learned_ids():
            return "learned", "Learned"
        eff, req = self.effective_skill(), spell.get("req_skill")
        if eff is None or req is None:
            return "unknown", "Not learned"
        if eff >= req:
            return "can", "Can learn"
        return "cannot", f"Need +{req - eff}"

    def in_zone(self, spell):
        z = norm_zone(self.char.get("zone")) if self.char else ""
        return bool(z) and any(norm_zone(s["zone"]) == z for s in spell["sources"])

    def update_header(self):
        c = self.char
        if not c:
            if os.path.isfile(os.path.join(ADDON_ROOT, "BluHunter.lua")):
                self.stat_var.set("No addon data yet: in game, run  //lua load bluhunter")
                self.zone_var.set(f"Watching {ADDON_DATA}")
            else:
                self.stat_var.set("Can't find the BluHunter addon folder")
                self.zone_var.set("Put BluHunter.exe in  Windower\\addons\\BluHunter\\app\\  "
                                  "(next to the addon's BluHunter.lua folder) and reopen it.")
            return
        eff = self.effective_skill()
        gear = int(c.get("gear_bonus") or 0)
        sk = "?" if c.get("skill") is None else c["skill"]
        parts = [f"{c.get('main_job', '?')}{c.get('main_job_level', '')}/{c.get('sub_job') or '-'}",
                 f"Learned {c.get('learned_count', 0)}/{c.get('total_spells', len(self.spells))}",
                 f"Blue magic skill {sk} + {gear} gear" + (f" + {self.extra()} extra" if self.extra() else "")
                 + (f" = {eff}" if eff is not None else ""),
                 f"updated {ago(c.get('updated'))}"]
        self.stat_var.set("   •   ".join(parts))
        note = "" if c.get("is_blu") else "   (not BLU right now - using last skill seen while BLU; " \
                                          "you must be BLU main to learn spells)"
        here = ""
        if c.get("zone") and self.spells:
            n = sum(1 for s in self.spells if self.in_zone(s) and s["id"] not in self.learned_ids())
            here = f"   •   {n} missing spell(s) learnable from mobs here"
        self.zone_var.set(f"Current zone: {c.get('zone') or '?'}{here}{note}")

    def refresh_all(self):
        self.prefs["extra_skill"] = self.extra()
        self.update_header()
        self.fill_list()
        if self.sel_spell:
            self.show_spell(self.sel_spell, keep_source=True)
        self.fill_hunt()

    def sort_by(self, key):
        self.sort_rev = (not self.sort_rev) if self.sort_key == key else False
        self.sort_key = key
        self.fill_list()

    def fill_list(self):
        if not self.spells:
            return
        q = self.search_var.get().strip().lower()
        flt = self.filter_var.get()
        self.prefs["filter"] = flt
        rows = []
        for s in self.spells:
            tag, txt = self.status(s)
            if flt == "Missing" and tag == "learned":
                continue
            if flt == "Learnable now" and tag != "can":
                continue
            if flt == "Learned" and tag != "learned":
                continue
            if flt == "Missing - this zone" and (tag == "learned" or not self.in_zone(s)):
                continue
            if flt == "Hunt list" and s["id"] not in self.hunt:
                continue
            if q:
                hay = " ".join([s["name"], s.get("trait") or "", s.get("family", ""), s.get("mtype", "")] +
                               [x["monster"] + " " + x["zone"] for x in s["sources"]]).lower()
                if q not in hay:
                    continue
            rows.append((s, tag, txt))
        order = {"can": 0, "unknown": 1, "cannot": 2, "learned": 3}
        keyf = {
            "name": lambda r: r[0]["name"].lower(),
            "level": lambda r: (r[0]["level"] or 0, r[0]["name"]),
            "req_skill": lambda r: (r[0].get("req_skill") or 0, r[0]["name"]),
            "status": lambda r: (order[r[1]], r[0]["level"] or 0),
            "trait": lambda r: ((r[0].get("trait") or "").lower(), r[0]["level"] or 0, r[0]["name"]),
        }[self.sort_key]
        rows.sort(key=keyf, reverse=self.sort_rev)
        if self.sort_key == "trait":
            # Spells that give no job trait go to the bottom in either direction.
            rows = [r for r in rows if r[0].get("trait")] + [r for r in rows if not r[0].get("trait")]

        sel = self.sel_spell["id"] if self.sel_spell else None
        self.tree.delete(*self.tree.get_children())
        for s, tag, txt in rows:
            icon = {"learned": "✓ ", "can": "● ", "cannot": "✗ ", "unknown": "○ "}[tag]
            self.tree.insert("", "end", iid=str(s["id"]), text=("★ " if s["id"] in self.hunt else "") + s["name"],
                             values=(s["level"], "" if s.get("req_skill") is None else s["req_skill"], s.get("trait") or "", icon + txt), tags=(tag,))
        if sel and self.tree.exists(str(sel)):
            self.tree.selection_set(str(sel))
            self.tree.see(str(sel))
        self.title(f"BluHunter — {len(rows)} spells shown")
        self.hunt_btn_var.set(f"★ Hunt list ({len(self.hunt)})")

    # ------------------------------------------------------------ detail
    def on_select_spell(self, _e=None):
        sel = self.tree.selection()
        if sel:
            spell = self.by_id.get(int(sel[0]))
            if spell is not self.sel_spell:
                self.show_spell(spell)

    def show_spell(self, s, keep_source=False):
        self.sel_spell = s
        self.title_var.set(s["name"])
        self.mark_var.set("★ On hunt list (remove)" if s["id"] in self.hunt else "☆ Add to hunt list")
        meta = [f"Level {s['level']}",
                f"{s['points']} set points" if s.get("points") is not None
                else "Unbridled Learning spell (not settable)",
                f"{s.get('mp')} MP"]
        if s.get("family"):
            meta.append(f"Learned from: {s['family']}" + (f" ({s['mtype']})" if s.get("mtype") else ""))
        if s.get("trait"):
            meta.append(f"Trait: {s['trait']}")
        self.meta_var.set("   •   ".join(meta))
        self.desc_var.set(s.get("desc", ""))

        tag, _ = self.status(s)
        req, eff = s.get("req_skill"), self.effective_skill()
        if tag == "learned":
            msg, col = "✓ You already know this spell.", LEARNED
        elif eff is None:
            msg, col = (f"Requires blue magic skill {req}. Log in on BLU with the addon loaded "
                        f"so BluHunter can read your skill."), WARN
        elif tag == "can":
            msg, col = (f"● You can learn this now. Requires skill {req}; you have {eff}"
                        f" ({eff - req} to spare)."), GOOD
        else:
            msg, col = (f"✗ Not yet. Requires skill {req}; you have {eff}, which is {req - eff} short. "
                        f"Blue magic skill+ gear and merits count, so swap them on before the kill."), BAD
        if tag != "learned" and self.char and not self.char.get("is_blu"):
            msg += "  You must be BLU main to learn it."
        self.verdict.configure(text=msg, foreground=col)

        prev = self.sel_source
        self.src.delete(*self.src.get_children())
        here = norm_zone(self.char.get("zone")) if self.char else ""
        first_here = None
        self.step_note.set("")
        self.src_order = sorted(range(len(s["sources"])), key=lambda j: level_key(s["sources"][j]))
        for i in self.src_order:
            x = s["sources"][i]
            is_here = here and norm_zone(x["zone"]) == here
            self.src.insert("", "end", iid=str(i), text=x["monster"],
                            values=(x["level"], x["zone"] + ("  ← you are here" if is_here else ""),
                                    x["spawn"]), tags=("here",) if is_here else ())
            if is_here and first_here is None:
                first_here = i
        if not s["sources"] and s.get("notes"):
            self.src.insert("", "end", iid="note", text="(special)", values=("", "", s["notes"]))

        if s["sources"]:
            idx = first_here if first_here is not None else self.src_order[0]
            if keep_source and prev in s["sources"]:
                idx = s["sources"].index(prev)
            self.src.selection_set(str(idx))
            self.src.see(str(idx))
            self.show_source(s["sources"][idx])
        else:
            self.show_source(None)

    def on_select_source(self, _e=None):
        sel = self.src.selection()
        if sel and self.sel_spell and sel[0].isdigit():
            self.show_source(self.sel_spell["sources"][int(sel[0])])

    def step_level(self, direction):
        """Jump to the next monster that teaches this spell at a higher (+1) or lower (-1) level."""
        s = self.sel_spell
        if not s or not s["sources"]:
            return
        sel = self.src.selection()
        cur = int(sel[0]) if sel and sel[0].isdigit() else self.src_order[0]
        cur_key = level_key(s["sources"][cur])  # unknown level sorts as the top of the list
        cands = [j for j in self.src_order if level_key(s["sources"][j]) != UNKNOWN_LEVEL]
        if direction > 0:
            nxt = next((j for j in cands if level_key(s["sources"][j]) > cur_key), None)
        else:
            nxt = next((j for j in reversed(cands) if level_key(s["sources"][j]) < cur_key), None)
        if nxt is None:
            self.step_note.set("Already the highest level listed" if direction > 0
                               else "Already the lowest level listed")
            return
        self.step_note.set("")
        self.src.selection_set(str(nxt))
        self.src.see(str(nxt))

    def show_source(self, src):
        if src is self.sel_source and self.map_src_img is not None:
            return
        self.sel_source = src
        self.map_src_img = None
        if not src:
            self.map_caption.set("")
            self.render_map("No monster source for this spell.")
            return
        where = f" — {src['spawn']}" if src["spawn"] else ""
        self.map_caption.set(f"{src['monster']} (Lv {src['level'] or '?'}) in {src['zone']}{where}")
        if not src.get("map_url"):
            self.render_map("BG-Wiki has no map for this location.")
            return
        path = self.map_path(src["map_url"])
        if os.path.exists(path):
            self._open_map(path)
        else:
            self.render_map("Downloading map…")
            self.map_loading = src["map_url"]
            threading.Thread(target=self._download_map, args=(src["map_url"], path), daemon=True).start()

    # ------------------------------------------------------------ hunt list
    def save_hunt(self):
        self.prefs["hunt_list"] = list(self.hunt)
        try:
            save_json(PREFS, self.prefs)
        except OSError:
            pass

    def toggle_hunt(self, spell_id, on=None):
        here = spell_id in self.hunt
        if on is None:
            on = not here
        if on and not here:
            self.hunt.append(spell_id)
        elif not on and here:
            self.hunt.remove(spell_id)
        else:
            return
        self.save_hunt()
        self.fill_list()
        if self.sel_spell and self.sel_spell["id"] == spell_id:
            self.mark_var.set("★ On hunt list (remove)" if on else "☆ Add to hunt list")
        self.fill_hunt()

    def _tree_toggle_hunt(self, event):
        iid = self.tree.identify_row(event.y) if event.type == tk.EventType.ButtonPress else self.tree.focus()
        if iid and iid.isdigit():
            self.toggle_hunt(int(iid))
        return "break"

    def _tree_menu(self, event):
        iid = self.tree.identify_row(event.y)
        if not (iid and iid.isdigit()):
            return
        self.tree.selection_set(iid)
        sid = int(iid)
        m = tk.Menu(self, tearoff=0, bg=PANEL, fg=FG, activebackground="#2d4b73")
        m.add_command(label="Remove from hunt list" if sid in self.hunt else "Add to hunt list",
                      command=lambda: self.toggle_hunt(sid))
        m.add_command(label="Open hunt list", command=self.open_hunt)
        m.tk_popup(event.x_root, event.y_root)

    def open_hunt(self):
        if self.hunt_win and self.hunt_win.winfo_exists():
            self.hunt_win.deiconify()
            self.hunt_win.lift()
            return
        w = self.hunt_win = tk.Toplevel(self)
        w.title("BluHunter — Hunt list")
        w.configure(bg=BG)
        w.geometry(self.prefs.get("hunt_geom") or "900x560")
        w.minsize(640, 360)
        w.protocol("WM_DELETE_WINDOW", self.close_hunt)

        bar = ttk.Frame(w, padding=(10, 8))
        bar.pack(fill="x")
        ttk.Label(bar, text="Group by", style="Muted.TLabel").pack(side="left")
        self.hunt_group = tk.StringVar(value=self.prefs.get("hunt_group", "Spell"))
        g = ttk.Combobox(bar, textvariable=self.hunt_group, state="readonly", width=8, values=["Spell", "Zone"])
        g.pack(side="left", padx=(4, 12))
        g.bind("<<ComboboxSelected>>", lambda e: self.fill_hunt())
        self.hunt_hide = tk.BooleanVar(value=bool(self.prefs.get("hunt_hide_learned", False)))
        ttk.Checkbutton(bar, text="Hide learned", variable=self.hunt_hide, command=self.fill_hunt).pack(side="left")
        pm = ttk.Menubutton(bar, text="Load preset ▾")
        menu = tk.Menu(pm, tearoff=0, bg=PANEL, fg=FG, activebackground="#2d4b73")
        for name, note, names in HUNT_PRESETS:
            menu.add_command(label=f"{name}  ({len(names)} spells, {note})",
                             command=lambda p=(name, names): self.load_preset(*p))
        pm["menu"] = menu
        pm.pack(side="left", padx=(12, 0))
        ttk.Button(bar, text="Clear all", command=self.clear_hunt).pack(side="right")
        ttk.Button(bar, text="Remove learned", command=self.remove_learned_hunt).pack(side="right", padx=6)
        ttk.Button(bar, text="Remove selected", command=self.remove_selected_hunt).pack(side="right")
        self.hunt_sum = tk.StringVar()
        ttk.Label(w, textvariable=self.hunt_sum, style="Muted.TLabel", padding=(10, 0, 10, 4)).pack(fill="x")

        frame = ttk.Frame(w, style="Panel.TFrame", padding=6)
        frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        cols = ("lv", "where", "spawn")
        t = self.hunt_tree = ttk.Treeview(frame, columns=cols, show="tree headings", selectmode="browse")
        t.heading("#0", text="Spell / monster")
        t.heading("lv", text="Lv")
        t.heading("where", text="Zone / status")
        t.heading("spawn", text="Spawn / notes")
        t.column("#0", width=230)
        t.column("lv", width=60, anchor="center", stretch=False)
        t.column("where", width=210)
        t.column("spawn", width=330)
        for tag, col in (("learned", LEARNED), ("can", GOOD), ("cannot", BAD), ("unknown", WARN), ("here", GOOD)):
            t.tag_configure(tag, foreground=col)
        t.tag_configure("group", font=("Segoe UI Semibold", 10))
        sb = ttk.Scrollbar(frame, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=sb.set)
        t.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        t.bind("<<TreeviewSelect>>", self._hunt_select)
        t.bind("<Delete>", lambda e: self.remove_selected_hunt())
        ttk.Label(w, text="Add spells with ★ in the main list (double-click, Space or right-click).  "
                          "Click a monster here to show it and its map in the main window.  Delete removes a spell.",
                  style="Muted.TLabel", font=("Segoe UI", 8), padding=(10, 0, 10, 8)).pack(fill="x")
        self.prefs["hunt_open"] = True
        self.save_hunt()
        self.fill_hunt()

    def close_hunt(self):
        if self.hunt_win and self.hunt_win.winfo_exists():
            self.prefs["hunt_geom"] = self.hunt_win.geometry()
            self.hunt_win.destroy()
        self.hunt_win = None
        self.prefs["hunt_open"] = False
        self.save_hunt()

    def fill_hunt(self):
        if not (self.hunt_win and self.hunt_win.winfo_exists()) or not self.spells:
            return
        self.prefs["hunt_group"] = self.hunt_group.get()
        self.prefs["hunt_hide_learned"] = bool(self.hunt_hide.get())
        t = self.hunt_tree
        prev_ids = set(t.get_children())
        open_ids = {i for i in prev_ids if t.item(i, "open")}
        is_open = lambda gid: gid in open_ids or gid not in prev_ids  # new groups start expanded
        sel = t.selection()
        t.delete(*t.get_children())
        here = norm_zone(self.char.get("zone")) if self.char else ""
        spells = [self.by_id[i] for i in self.hunt if i in self.by_id]
        counts = {"learned": 0, "can": 0, "cannot": 0, "unknown": 0}
        for s in spells:
            counts[self.status(s)[0]] += 1
        if self.hunt_hide.get():
            spells = [s for s in spells if self.status(s)[0] != "learned"]
        n_here = sum(1 for s in spells if self.in_zone(s) and self.status(s)[0] != "learned")
        self.hunt_sum.set(f"{len(self.hunt)} spells on the list   •   {counts['can']} learnable now   •   "
                          f"{counts['cannot']} need more skill   •   {counts['learned']} learned"
                          + (f"   •   {n_here} to hunt in this zone" if here else ""))
        if not self.hunt:
            t.insert("", "end", iid="empty", text="Nothing on the hunt list yet",
                     values=("", "Double-click a spell in the main list to add it", ""))
            return

        if self.hunt_group.get() == "Zone":
            zones = {}
            for s in spells:
                for i, x in enumerate(s["sources"]):
                    zones.setdefault(norm_zone(x["zone"]), (x["zone"], []))[1].append((s, i, x))
            order = sorted(zones, key=lambda z: (z != here, -len({s["id"] for s, _, _ in zones[z][1]}), zones[z][0]))
            for z in order:
                name, rows = zones[z]
                n = len({s["id"] for s, _, _ in rows})
                gid = "z:" + z
                t.insert("", "end", iid=gid, text=name, open=is_open(gid),
                         values=("", f"{n} spell{'s' if n != 1 else ''}" + ("   ← you are here" if z == here else ""), ""),
                         tags=("group", "here") if z == here else ("group",))
                for s, i, x in sorted(rows, key=lambda r: (r[0]["name"], level_key(r[2]))):
                    tag, txt = self.status(s)
                    t.insert(gid, "end", iid=f"{gid}|{s['id']}|{i}", text=f"{s['name']} — {x['monster']}",
                             values=(x["level"], txt, x["spawn"]), tags=(tag,))
            nosrc = [s for s in spells if not s["sources"]]
            if nosrc:
                t.insert("", "end", iid="z:-", text="(no monster source)", open=True, values=("", "", ""), tags=("group",))
                for s in nosrc:
                    tag, txt = self.status(s)
                    t.insert("z:-", "end", iid=f"z:-|{s['id']}|", text=s["name"], values=("", txt, s.get("notes", "")), tags=(tag,))
        else:
            for s in spells:
                tag, txt = self.status(s)
                gid = f"s:{s['id']}"
                zone_note = "   ← in this zone" if self.in_zone(s) and tag != "learned" else ""
                t.insert("", "end", iid=gid, text=s["name"], open=is_open(gid),
                         values=(s["level"], txt + zone_note, s.get("trait") or ""), tags=("group", tag))
                order = sorted(range(len(s["sources"])), key=lambda j: level_key(s["sources"][j]))
                for i in order:
                    x = s["sources"][i]
                    is_here = here and norm_zone(x["zone"]) == here
                    t.insert(gid, "end", iid=f"{gid}|{s['id']}|{i}", text=x["monster"],
                             values=(x["level"], x["zone"] + ("  ← you are here" if is_here else ""), x["spawn"]),
                             tags=("here",) if is_here else ())
                if not s["sources"]:
                    t.insert(gid, "end", iid=f"{gid}|{s['id']}|", text="(special)", values=("", "", s.get("notes", "")))
        if sel and t.exists(sel[0]):
            t.selection_set(sel[0])
            t.see(sel[0])

    def _hunt_ids(self, iid):
        """-> (spell id, source index or None) for a hunt-window row."""
        if iid.startswith("s:") and "|" not in iid:
            return int(iid[2:]), None
        if "|" in iid:
            _, sid, idx = iid.split("|")
            return int(sid), int(idx) if idx else None
        return None, None

    def _hunt_select(self, _e=None):
        sel = self.hunt_tree.selection()
        if not sel:
            return
        sid, idx = self._hunt_ids(sel[0])
        spell = self.by_id.get(sid) if sid is not None else None
        if not spell:
            return
        if spell is not self.sel_spell:
            if self.tree.exists(str(sid)):
                self.tree.selection_set(str(sid))
                self.tree.see(str(sid))
            self.show_spell(spell)
        if idx is not None and self.src.exists(str(idx)):
            self.src.selection_set(str(idx))
            self.src.see(str(idx))
            self.show_source(spell["sources"][idx])

    def remove_selected_hunt(self):
        sel = self.hunt_tree.selection() if self.hunt_win else ()
        sid = self._hunt_ids(sel[0])[0] if sel else None
        if sid is not None:
            self.toggle_hunt(sid, on=False)

    def remove_learned_hunt(self):
        learned = self.learned_ids()
        keep = [i for i in self.hunt if i not in learned]
        if len(keep) != len(self.hunt):
            self.hunt = keep
            self.save_hunt()
            self.fill_list()
            self.fill_hunt()

    def load_preset(self, name, names):
        by_name = {s["name"].lower(): s["id"] for s in self.spells}
        ids = list(dict.fromkeys(by_name[n.lower()] for n in names if n.lower() in by_name))
        if not ids:
            return
        if self.hunt:
            ans = messagebox.askyesnocancel(
                "BluHunter", f"Load \"{name}\" ({len(ids)} spells).\n\n"
                             f"Yes = replace your current hunt list ({len(self.hunt)} spells)\n"
                             f"No = add to your current hunt list", parent=self.hunt_win)
            if ans is None:
                return
            if not ans:
                ids = self.hunt + [i for i in ids if i not in self.hunt]
        self.hunt = ids
        self.save_hunt()
        self.fill_list()
        self.fill_hunt()
        if self.sel_spell:
            self.mark_var.set("★ On hunt list (remove)" if self.sel_spell["id"] in self.hunt else "☆ Add to hunt list")

    def clear_hunt(self):
        if self.hunt and messagebox.askyesno("BluHunter", f"Remove all {len(self.hunt)} spells from the hunt list?",
                                             parent=self.hunt_win):
            self.hunt = []
            self.save_hunt()
            self.fill_list()
            self.fill_hunt()
            if self.sel_spell:
                self.mark_var.set("☆ Add to hunt list")

    # ------------------------------------------------------------ maps
    @staticmethod
    def map_path(url):
        ext = os.path.splitext(url.split("?")[0])[1] or ".jpg"
        return os.path.join(MAP_CACHE, hashlib.md5(url.encode()).hexdigest()[:16] + ext.lower())

    def _download_map(self, url, path):
        try:
            os.makedirs(MAP_CACHE, exist_ok=True)
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                data = r.read()
            tmp = path + ".part"
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, path)
            self.map_jobs.put((url, path, None))
        except Exception as e:  # noqa: BLE001
            self.map_jobs.put((url, path, str(e)))

    def _drain_map_queue(self):
        try:
            while True:
                url, path, err = self.map_jobs.get_nowait()
                if self.sel_source and self.sel_source.get("map_url") == url:
                    if err:
                        self.render_map(f"Couldn't download map: {err}")
                    else:
                        self._open_map(path)
        except queue.Empty:
            pass
        self.after(150, self._drain_map_queue)

    def _open_map(self, path):
        if Image is None:
            self.render_map("Install Pillow to show maps:  pip install pillow")
            return
        try:
            self.map_src_img = Image.open(path).convert("RGB")
        except Exception as e:  # noqa: BLE001
            self.map_src_img = None
            self.render_map(f"Couldn't open map image: {e}")
            return
        self.render_map()

    def render_map(self, message=None):
        c = self.canvas
        c.delete("all")
        w, h = max(c.winfo_width(), 50), max(c.winfo_height(), 50)
        if message or self.map_src_img is None:
            c.create_text(w // 2, h // 2, text=message or "", fill=MUTED, font=("Segoe UI", 11))
            return
        img = self.map_src_img
        scale = min(w / img.width, h / img.height)
        size = (max(1, int(img.width * scale)), max(1, int(img.height * scale)))
        self.map_img = ImageTk.PhotoImage(img.resize(size, Image.LANCZOS))
        c.create_image(w // 2, h // 2, image=self.map_img)
        c.create_text(w - 8, h - 6, text="double-click for full size", anchor="se", fill=MUTED,
                      font=("Segoe UI", 8))

    def open_map_full(self):
        src = self.sel_source
        if not src or not src.get("map_url"):
            return
        path = self.map_path(src["map_url"])
        if os.path.exists(path) and hasattr(os, "startfile"):
            os.startfile(path)  # noqa: S606 - opens in the default image viewer
        else:
            webbrowser.open(src["map_url"])

    def open_wiki(self):
        if self.sel_spell:
            webbrowser.open(self.sel_spell["wiki"])

    def on_close(self):
        try:
            self.prefs["hunt_open"] = bool(self.hunt_win and self.hunt_win.winfo_exists())
            if self.prefs["hunt_open"]:
                self.prefs["hunt_geom"] = self.hunt_win.geometry()
            save_json(PREFS, self.prefs)
        finally:
            self.destroy()


if __name__ == "__main__":
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:  # noqa: BLE001
            pass
    BluHunter().mainloop()
