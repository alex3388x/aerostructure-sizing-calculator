import csv
import json
import os
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime
import valkyrie_sizing as vs

BG_GRAY = "#D4D0C8"
FIELD_BG = "#FFFFFF"
LOCKED_BG = "#E4E1DA"
LOCKED_FG = "#555555"
TAPE_BG = "#F4F3EE"
STATUS_BG = "#D4D0C8"

UI_FONT = ("Sans", 11)
UI_FONT_BOLD = ("Sans", 11, "bold")
MONO_FONT = ("Courier New", 11)
MONO_FONT_BOLD = ("Courier New", 11, "bold")

INT_KEYS = {"N_fins", "N_pins", "N_ports"}

LOCKED_DEFAULTS = {
    "Cd": "0.75",
    "gamma": "0.30",
    "nu": "0.30",
    "K": "1.0",
    "sf_ejection": "1.75",
    "k_vent": "0.07874",
}

CONFIG_DIR = "configs"
LAST_SESSION_FILE = os.path.join(CONFIG_DIR, "last_session.json")


class AerostructureSizingApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Aerostructure Sizing Calculator")
        self.geometry("1240x830")
        self.minsize(1040, 680)
        self.configure(bg=BG_GRAY)

        self.entries: dict[str, tk.Entry] = {}
        self.lock_states: dict[str, bool] = {}
        self.lock_buttons: dict[str, tk.Button] = {}
        self.last_results: dict | None = None
        self.last_params: dict | None = None

        self._vcmd_int = (self.register(self._validate_int), "%P")
        self._vcmd_float = (self.register(self._validate_float), "%P")

        self._configure_classic_style()
        self._build_toolbar()
        self._build_main_panes()
        self._build_statusbar()

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._restore_last_session()

    @staticmethod
    def _validate_int(proposed: str) -> bool:
        return proposed == "" or proposed.isdigit()

    @staticmethod
    def _validate_float(proposed: str) -> bool:
        if proposed in ("", "-", ".", "-."):
            return True
        try:
            float(proposed)
            return True
        except ValueError:
            return False

    def _format_entry(self, key: str):
        ent = self.entries[key]
        was_locked = self.lock_states.get(key, False)
        if was_locked:
            ent.configure(state="normal")

        raw = ent.get().strip()
        if raw:
            if key in INT_KEYS:
                try:
                    ent.delete(0, "end")
                    ent.insert(0, str(int(raw)))
                except ValueError:
                    pass
            else:
                try:
                    val = float(raw)
                    if "." not in raw:
                        formatted = f"{int(val)}.0"
                    elif raw.endswith("."):
                        formatted = f"{raw}0"
                    else:
                        formatted = raw
                    ent.delete(0, "end")
                    ent.insert(0, formatted)
                except ValueError:
                    pass

        if was_locked:
            ent.configure(state="disabled")

    def _format_all_entries(self):
        for key in self.entries:
            self._format_entry(key)

    def _set_lock(self, key: str, locked: bool):
        self.lock_states[key] = locked
        ent = self.entries[key]
        btn = self.lock_buttons[key]
        if locked:
            ent.configure(state="disabled", disabledbackground=LOCKED_BG, disabledforeground=LOCKED_FG)
            btn.configure(text="🔒", relief="sunken", bg="#C6C3BB")
        else:
            ent.configure(state="normal", bg=FIELD_BG, fg="#000000")
            btn.configure(text="🔓", relief="raised", bg=BG_GRAY)

    def _toggle_lock(self, key: str):
        self._set_lock(key, not self.lock_states.get(key, True))

    def _configure_classic_style(self):
        style = ttk.Style(self)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure(
            "Classic.TCombobox",
            fieldbackground=FIELD_BG,
            background=BG_GRAY,
            foreground="#000000",
            borderwidth=2,
            relief="sunken",
            font=UI_FONT,
        )
        self.option_add("*TCombobox*Listbox.font", UI_FONT)

    def _build_toolbar(self):
        toolbar = tk.Frame(self, bg=BG_GRAY, bd=1, relief="raised", padx=8, pady=6)
        toolbar.pack(fill="x", side="top")

        tk.Button(
            toolbar,
            text="Calculate",
            width=12,
            bg=BG_GRAY,
            fg="#000000",
            relief="raised",
            bd=2,
            font=UI_FONT_BOLD,
            command=self.calculate,
        ).pack(side="left", padx=(2, 6))

        tk.Button(
            toolbar,
            text="Save Inputs",
            width=12,
            bg=BG_GRAY,
            fg="#000000",
            relief="raised",
            bd=2,
            font=UI_FONT,
            command=self.save_inputs,
        ).pack(side="left", padx=5)

        tk.Button(
            toolbar,
            text="Load Inputs",
            width=12,
            bg=BG_GRAY,
            fg="#000000",
            relief="raised",
            bd=2,
            font=UI_FONT,
            command=self.load_inputs,
        ).pack(side="left", padx=5)

        tk.Button(
            toolbar,
            text="Export CSV",
            width=12,
            bg=BG_GRAY,
            fg="#000000",
            relief="raised",
            bd=2,
            font=UI_FONT,
            command=self.export_csv,
        ).pack(side="left", padx=5)

        tk.Button(
            toolbar,
            text="Clear",
            width=10,
            bg=BG_GRAY,
            fg="#000000",
            relief="raised",
            bd=2,
            font=UI_FONT,
            command=self._clear_all,
        ).pack(side="right", padx=5)

    def _build_main_panes(self):
        container = tk.Frame(self, bg=BG_GRAY, padx=8, pady=8)
        container.pack(fill="both", expand=True)
        container.grid_columnconfigure(0, weight=4, minsize=490)
        container.grid_columnconfigure(1, weight=6, minsize=540)
        container.grid_rowconfigure(0, weight=1)

        left_group = tk.LabelFrame(
            container,
            text=" Geometry, Materials & Loads ",
            bg=BG_GRAY,
            fg="#000000",
            font=UI_FONT_BOLD,
            bd=2,
            relief="groove",
        )
        left_group.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        left_group.grid_rowconfigure(0, weight=1)
        left_group.grid_columnconfigure(0, weight=1)

        self.canvas = tk.Canvas(left_group, bg=BG_GRAY, highlightthickness=0, bd=0)
        scrollbar = tk.Scrollbar(left_group, orient="vertical", command=self.canvas.yview, bg=BG_GRAY, relief="raised")
        self.canvas.configure(yscrollcommand=scrollbar.set)

        self.canvas.grid(row=0, column=0, sticky="nsew", padx=(4, 0), pady=4)
        scrollbar.grid(row=0, column=1, sticky="ns", pady=4, padx=(0, 2))

        self.input_frame = tk.Frame(self.canvas, bg=BG_GRAY)
        self.canvas_window = self.canvas.create_window((0, 0), window=self.input_frame, anchor="nw")

        self.input_frame.bind(
            "<Configure>", lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        )
        self.canvas.bind(
            "<Configure>", lambda e: self.canvas.itemconfig(self.canvas_window, width=e.width)
        )

        self._bind_scroll_recursive(left_group)
        self._build_input_fields()

        right_group = tk.LabelFrame(
            container,
            text=" Calculation Output & Safe Engineering Ranges ",
            bg=BG_GRAY,
            fg="#000000",
            font=UI_FONT_BOLD,
            bd=2,
            relief="groove",
        )
        right_group.grid(row=0, column=1, sticky="nsew")
        right_group.grid_rowconfigure(0, weight=1)
        right_group.grid_columnconfigure(0, weight=1)

        tape_frame = tk.Frame(right_group, bg=BG_GRAY, padx=6, pady=6)
        tape_frame.grid(row=0, column=0, sticky="nsew")
        tape_frame.grid_rowconfigure(0, weight=1)
        tape_frame.grid_columnconfigure(0, weight=1)

        self.output_text = tk.Text(
            tape_frame,
            bg=TAPE_BG,
            fg="#000000",
            font=MONO_FONT,
            bd=2,
            relief="sunken",
            wrap="none",
            padx=12,
            pady=10,
            state="disabled",
        )
        y_scroll = tk.Scrollbar(tape_frame, orient="vertical", command=self.output_text.yview, bg=BG_GRAY)
        x_scroll = tk.Scrollbar(tape_frame, orient="horizontal", command=self.output_text.xview, bg=BG_GRAY)
        self.output_text.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)

        self.output_text.grid(row=0, column=0, sticky="nsew")
        y_scroll.grid(row=0, column=1, sticky="ns")
        x_scroll.grid(row=1, column=0, sticky="ew")

        self.output_text.tag_configure("header", font=MONO_FONT_BOLD, foreground="#000080")
        self.output_text.tag_configure("pass", font=MONO_FONT_BOLD, foreground="#006400")
        self.output_text.tag_configure("fail", font=MONO_FONT_BOLD, foreground="#B22222")
        self.output_text.tag_configure("val", font=MONO_FONT_BOLD, foreground="#000000")
        self.output_text.tag_configure("muted", font=MONO_FONT, foreground="#333333")

    def _build_statusbar(self):
        status = tk.Frame(self, bg=STATUS_BG, bd=1, relief="sunken")
        status.pack(fill="x", side="bottom")

        self.status_left = tk.Label(
            status, text="Ready", bg=STATUS_BG, fg="#000000", anchor="w", font=("Sans", 9), bd=1, relief="sunken", padx=8
        )
        self.status_left.pack(side="left", fill="x", expand=True)

        self.status_mid = tk.Label(
            status, text="6 Modules", bg=STATUS_BG, fg="#000000", font=("Sans", 9), bd=1, relief="sunken", padx=12
        )
        self.status_mid.pack(side="left")

        self.status_right = tk.Label(
            status,
            text=datetime.now().strftime("%Y-%m-%d"),
            bg=STATUS_BG,
            fg="#000000",
            font=("Sans", 9),
            bd=1,
            relief="sunken",
            padx=12,
        )
        self.status_right.pack(side="right")

    def _on_mousewheel(self, event):
        if getattr(event, "num", None) == 4:
            self.canvas.yview_scroll(-2, "units")
        elif getattr(event, "num", None) == 5:
            self.canvas.yview_scroll(2, "units")
        elif getattr(event, "delta", 0):
            step = -1 if event.delta > 0 else 1
            self.canvas.yview_scroll(step * 2, "units")

    def _bind_scroll_recursive(self, widget):
        widget.bind("<MouseWheel>", self._on_mousewheel, add="+")
        widget.bind("<Button-4>", self._on_mousewheel, add="+")
        widget.bind("<Button-5>", self._on_mousewheel, add="+")
        for child in widget.winfo_children():
            self._bind_scroll_recursive(child)

    def _build_input_fields(self):
        sections = [
            ("1. Airframe & Nosecone", False, [
                ("D_mm", "Outer Diameter D [mm]"),
                ("L_total_mm", "Total Rocket Length L [mm]"),
                ("t_wall_mm", "Tube Wall Thickness t [mm]"),
                ("L_bay_mm", "Max Unsupported Bay L_bay [mm]"),
                ("L_nose_mm", "Nosecone Length L_N [mm]"),
                ("x_cg_mm", "Loaded Liftoff X_CG (from nose) [mm]"),
            ]),
            ("2. Trapezoidal Fins", False, [
                ("N_fins", "Number of Fins N [-]"),
                ("c_root_mm", "Root Chord c_r [mm]"),
                ("c_tip_mm", "Tip Chord c_t [mm]"),
                ("b_span_mm", "Semi-Span b [mm]"),
                ("x_sweep_mm", "Sweep Length X_R [mm]"),
                ("x_fin_le_mm", "Fin Root LE Pos X_B (from nose) [mm]"),
                ("t_fin_mm", "Fin Thickness t_fin [mm]"),
            ]),
            ("3. Materials & Safety Targets", False, [
                ("E_tube_gpa", "Tube Young's Modulus E [GPa]"),
                ("G_fin_gpa", "Fin Effective Shear Modulus G [GPa]"),
                ("sf_flutter", "Target SF — Fin Flutter [-]"),
                ("sf_buckling", "Target SF — Tube Buckling [-]"),
            ]),
            ("4. Flight Envelope & Launch Rail", False, [
                ("m_wet_kg", "Loaded Liftoff Mass m_wet [kg]"),
                ("m_dry_kg", "Dry Recovery Mass m_dry [kg]"),
                ("v_max_ms", "Max Flight Velocity v_max [m/s]"),
                ("h_vmax_m", "Altitude at v_max [m]"),
                ("F_thrust_peak_n", "Peak Motor Thrust F_peak [N]"),
                ("F_thrust_avg_n", "Avg Rail-Phase Thrust F_avg [N]"),
                ("L_rail_m", "Effective Rail Travel L_rail [m]"),
            ]),
            ("5. Recovery, Shear Pins & Vents", False, [
                ("n_shock_g", "Opening Shock Load Factor n [g]"),
                ("d_pin_mm", "Shear Pin Diameter d_pin [mm]"),
                ("N_pins", "Number of Shear Pins N_pins [-]"),
                ("tau_pin_mpa", "Pin Shear Strength tau_pin [MPa]"),
                ("L_av_bay_mm", "Avionics Bay Length L_av [mm]"),
                ("N_ports", "Number of Static Ports N_ports [-]"),
            ]),
            ("6. Structural & Hardware Constants", True, [
                ("Cd", "Peak Drag Coefficient C_D [-]"),
                ("gamma", "Shell Knockdown Factor gamma [-]"),
                ("nu", "Tube Poisson's Ratio nu [-]"),
                ("K", "Column End-Condition Factor K [-]"),
                ("sf_ejection", "Ejection Pressure SF_ej [-]"),
                ("k_vent", "Static Vent Factor k_vent [1/m]"),
            ]),
        ]

        row_idx = 0
        self.input_frame.grid_columnconfigure(0, weight=1)
        self.input_frame.grid_columnconfigure(1, weight=0)

        for sec_title, is_lockable, fields in sections:
            hdr = tk.Label(
                self.input_frame,
                text=sec_title,
                bg="#C0BDB5",
                fg="#000000",
                font=UI_FONT_BOLD,
                anchor="w",
                padx=8,
                pady=3,
                bd=1,
                relief="raised",
            )
            hdr.grid(row=row_idx, column=0, columnspan=2, sticky="ew", padx=4, pady=(10, 4))
            row_idx += 1

            if sec_title.startswith("1."):
                tk.Label(
                    self.input_frame, text="Nosecone Profile", bg=BG_GRAY, fg="#000000", font=UI_FONT
                ).grid(row=row_idx, column=0, sticky="w", padx=10, pady=3)
                self.nose_var = tk.StringVar(value="vonKarman")
                nose_cb = ttk.Combobox(
                    self.input_frame,
                    textvariable=self.nose_var,
                    values=["vonKarman", "ogive", "cone"],
                    state="readonly",
                    width=13,
                    font=UI_FONT,
                    style="Classic.TCombobox",
                )
                nose_cb.grid(row=row_idx, column=1, sticky="e", padx=8, pady=3)
                row_idx += 1

            for key, label_text in fields:
                tk.Label(
                    self.input_frame, text=label_text, bg=BG_GRAY, fg="#000000", font=UI_FONT
                ).grid(row=row_idx, column=0, sticky="w", padx=10, pady=3)

                vcmd = self._vcmd_int if key in INT_KEYS else self._vcmd_float

                if is_lockable:
                    cell = tk.Frame(self.input_frame, bg=BG_GRAY)
                    cell.grid(row=row_idx, column=1, sticky="e", padx=8, pady=3)

                    ent = tk.Entry(
                        cell,
                        width=10,
                        bg=FIELD_BG,
                        fg="#000000",
                        font=MONO_FONT,
                        justify="right",
                        bd=2,
                        relief="sunken",
                        validate="key",
                        validatecommand=vcmd,
                    )
                    ent.insert(0, LOCKED_DEFAULTS[key])
                    ent.pack(side="left")

                    lock_btn = tk.Button(
                        cell,
                        text="🔒",
                        width=2,
                        bg="#C6C3BB",
                        fg="#000000",
                        font=("Sans", 9),
                        bd=1,
                        relief="sunken",
                        command=lambda k=key: self._toggle_lock(k),
                    )
                    lock_btn.pack(side="left", padx=(3, 0))

                    self.entries[key] = ent
                    self.lock_buttons[key] = lock_btn
                    self._set_lock(key, True)
                else:
                    ent = tk.Entry(
                        self.input_frame,
                        width=13,
                        bg=FIELD_BG,
                        fg="#000000",
                        font=MONO_FONT,
                        justify="right",
                        bd=2,
                        relief="sunken",
                        validate="key",
                        validatecommand=vcmd,
                    )
                    ent.grid(row=row_idx, column=1, sticky="e", padx=8, pady=3)
                    self.entries[key] = ent

                ent.bind("<FocusOut>", lambda _e, k=key: self._format_entry(k))
                ent.bind("<Return>", lambda _e, k=key: (self._format_entry(k), self.calculate()))
                row_idx += 1

        self._bind_scroll_recursive(self.input_frame)

    def _get_entry_text(self, key: str) -> str:
        ent = self.entries[key]
        was_locked = self.lock_states.get(key, False)
        if was_locked:
            ent.configure(state="normal")
        txt = ent.get().strip()
        if was_locked:
            ent.configure(state="disabled")
        return txt

    def _collect_raw_inputs(self) -> dict:
        self._format_all_entries()
        return {
            "nose_type": self.nose_var.get(),
            "locks": dict(self.lock_states),
            "fields": {k: self._get_entry_text(k) for k in self.entries},
        }

    def _apply_raw_inputs(self, data: dict):
        if "nose_type" in data and data["nose_type"] in ("vonKarman", "ogive", "cone"):
            self.nose_var.set(data["nose_type"])
        fields = data.get("fields", {})
        locks = data.get("locks", {})
        for k, ent in self.entries.items():
            if k in LOCKED_DEFAULTS:
                self._set_lock(k, False)
                ent.delete(0, "end")
                val = fields.get(k, "")
                ent.insert(0, str(val) if val != "" else LOCKED_DEFAULTS[k])
                self._set_lock(k, locks.get(k, True))
            else:
                ent.delete(0, "end")
                if k in fields and fields[k] != "":
                    ent.insert(0, str(fields[k]))
        self._format_all_entries()

    def save_inputs(self):
        os.makedirs(CONFIG_DIR, exist_ok=True)
        filepath = filedialog.asksaveasfilename(
            title="Save Rocket Inputs",
            initialdir=CONFIG_DIR,
            initialfile="valkyrie_inputs.json",
            defaultextension=".json",
            filetypes=[("JSON Input Config", "*.json"), ("All Files", "*.*")],
        )
        if not filepath:
            return
        payload = self._collect_raw_inputs()
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
        self.status_left.configure(text=f"Saved inputs to {os.path.basename(filepath)}")

    def load_inputs(self):
        os.makedirs(CONFIG_DIR, exist_ok=True)
        filepath = filedialog.askopenfilename(
            title="Load Rocket Inputs",
            initialdir=CONFIG_DIR,
            filetypes=[("JSON Input Config", "*.json"), ("All Files", "*.*")],
        )
        if not filepath:
            return
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
            self._apply_raw_inputs(data)
            self.status_left.configure(text=f"Loaded inputs from {os.path.basename(filepath)}")
            if all(self._get_entry_text(k) for k in self.entries):
                self.calculate()
        except Exception as exc:
            messagebox.showerror("Load Error", f"Could not load input file:\n{exc}")

    def _restore_last_session(self):
        if not os.path.exists(LAST_SESSION_FILE):
            return
        try:
            with open(LAST_SESSION_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            fields = data.get("fields", {})
            if any(k not in LOCKED_DEFAULTS and v != "" for k, v in fields.items()):
                self._apply_raw_inputs(data)
                self.status_left.configure(text="Restored previous session inputs")
                if all(self._get_entry_text(k) for k in self.entries):
                    self.calculate()
        except Exception:
            pass

    def _on_close(self):
        try:
            os.makedirs(CONFIG_DIR, exist_ok=True)
            payload = self._collect_raw_inputs()
            with open(LAST_SESSION_FILE, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
        except Exception:
            pass
        self.destroy()

    def _read_params(self) -> dict:
        self._format_all_entries()
        missing = [k for k in self.entries if not self._get_entry_text(k)]
        if missing:
            raise ValueError(f"Missing required input(s): {', '.join(missing)}")

        g = lambda k: float(self._get_entry_text(k))
        return {
            "D": g("D_mm") / 1000.0,
            "L_total": g("L_total_mm") / 1000.0,
            "t_wall": g("t_wall_mm") / 1000.0,
            "L_bay": g("L_bay_mm") / 1000.0,
            "L_nose": g("L_nose_mm") / 1000.0,
            "nose_type": self.nose_var.get(),
            "x_cg": g("x_cg_mm") / 1000.0,
            "N_fins": int(self._get_entry_text("N_fins")),
            "c_root": g("c_root_mm") / 1000.0,
            "c_tip": g("c_tip_mm") / 1000.0,
            "b_span": g("b_span_mm") / 1000.0,
            "x_sweep": g("x_sweep_mm") / 1000.0,
            "x_fin_le": g("x_fin_le_mm") / 1000.0,
            "t_fin": g("t_fin_mm") / 1000.0,
            "E_tube": g("E_tube_gpa") * 1e9,
            "G_fin": g("G_fin_gpa") * 1e9,
            "sf_flutter": g("sf_flutter"),
            "sf_buckling": g("sf_buckling"),
            "m_wet": g("m_wet_kg"),
            "m_dry": g("m_dry_kg"),
            "v_max": g("v_max_ms"),
            "h_vmax": g("h_vmax_m"),
            "F_thrust_peak": g("F_thrust_peak_n"),
            "F_thrust_avg": g("F_thrust_avg_n"),
            "L_rail": g("L_rail_m"),
            "n_shock": g("n_shock_g"),
            "d_pin": g("d_pin_mm") / 1000.0,
            "N_pins": int(self._get_entry_text("N_pins")),
            "tau_pin": g("tau_pin_mpa") * 1e6,
            "L_av_bay": g("L_av_bay_mm") / 1000.0,
            "N_ports": int(self._get_entry_text("N_ports")),
            "Cd": g("Cd"),
            "gamma": g("gamma"),
            "nu": g("nu"),
            "K": g("K"),
            "sf_ejection": g("sf_ejection"),
            "k_vent": g("k_vent"),
        }

    def _clear_all(self):
        for k, ent in self.entries.items():
            if k in LOCKED_DEFAULTS:
                self._set_lock(k, False)
                ent.delete(0, "end")
                ent.insert(0, LOCKED_DEFAULTS[k])
                self._set_lock(k, True)
            else:
                ent.delete(0, "end")
        self.output_text.configure(state="normal")
        self.output_text.delete("1.0", "end")
        self.output_text.configure(state="disabled")
        self.last_results = None
        self.last_params = None
        if os.path.exists(LAST_SESSION_FILE):
            try:
                os.remove(LAST_SESSION_FILE)
            except OSError:
                pass
        self.status_left.configure(text="Cleared")

    def calculate(self):
        t0 = time.perf_counter()
        try:
            params = self._read_params()
            res = vs.run_full_analysis(params)
        except ValueError as exc:
            messagebox.showerror("Input Error", f"Please check your inputs:\n{exc}")
            return

        elapsed = time.perf_counter() - t0
        self.last_params = params
        self.last_results = res
        self._write_tape(params, res)
        self.status_left.configure(text=f"Elapsed Time: {elapsed:.4f} secs")

    def _write_tape(self, p: dict, r: dict):
        t = self.output_text
        t.configure(state="normal")
        t.delete("1.0", "end")

        def line(label: str, value: str, status: str = "", tag: str = "val"):
            t.insert("end", f"  {label:<34}", "muted")
            t.insert("end", f"{value:>22}", tag)
            if status:
                st_tag = "pass" if "PASS" in status or "OK" in status else "fail"
                t.insert("end", f"   [{status}]", st_tag)
            t.insert("end", "\n")

        def section(title: str):
            t.insert("end", f"\n{title}\n", "header")
            t.insert("end", "-" * 72 + "\n", "muted")

        t.insert("end", "AEROSTRUCTURE SIZING REPORT\n", "header")
        t.insert("end", "=" * 72 + "\n", "muted")

        b = r["barrowman"]
        n = r["nose"]
        ae = r["aero"]
        section("1. BARROWMAN STABILITY & GEOMETRY")
        line("Loaded Liftoff X_CG:", f"{p['x_cg']*1000:.2f} mm")
        line("Subsonic X_CP (M < 0.8):", f"{b['x_cp_m']*1000:.2f} mm")
        line(
            "Subsonic Static Margin:",
            f"{b['static_margin_cal']:.2f} cal",
            "PASS (1.5-2.5)" if 1.5 <= b["static_margin_cal"] <= 2.5 else "CHECK MARGIN",
        )
        if b["is_supersonic"]:
            line(f"Supersonic X_CP (M {ae['mach_max']:.2f}):", f"{b['x_cp_sup_m']*1000:.2f} mm")
            line(
                "Supersonic Static Margin:",
                f"{b['static_margin_sup_cal']:.2f} cal",
                "PASS (1.5-2.5)" if b["passed"] else "CHECK MARGIN",
            )
        line("Total Fineness Ratio (L/D):", f"{r['fineness_total']:.2f}")
        line("Nose Fineness / Volume:", f"{n['nose_fineness']:.2f}  |  {n['volume_liters']:.2f} L")

        f = r["flutter"]
        section("2. FIN FLUTTER (NACA TN 4197)")
        line("Critical Flutter Speed V_f:", f"{f['v_flutter_ms']:.2f} m/s (M {f['mach_flutter']:.2f})")
        line(
            "Flutter Safety Factor (V_f/v_max):",
            f"{f['safety_factor']:.2f}",
            "PASS" if f["passed"] else f"FAIL (<{p['sf_flutter']:.2f})",
        )
        line("Minimum Required Thickness t_min:", f"{f['t_min_mm']:.2f} mm")
        line("Recommended Fin Thickness Range:", f"{f['t_rec_range_mm']} mm")

        bk = r["buckling"]
        section("3. AIRFRAME BUCKLING & AXIAL LOADS")
        line("Peak Applied Axial Load P_app:", f"{bk['P_applied_N']:.1f} N")
        line("Thin-Shell Buckling Limit P_cr:", f"{bk['P_cr_shell_kN']:.2f} kN")
        line("Euler Column Buckling Limit:", f"{bk['P_cr_column_kN']:.2f} kN")
        line("Axial Wall Compressive Stress:", f"{bk['sigma_axial_mpa']:.2f} MPa")
        line(
            "Buckling Safety Factor:",
            f"{bk['safety_factor']:.2f}",
            "PASS" if bk["passed"] else f"FAIL (<{p['sf_buckling']:.2f})",
        )
        line("Min Structural Wall t_min:", f"{bk['t_min_mm']:.2f} mm (Rec: 1.5-2.0 mm)")

        section("4. LASTENHEFT AERO LOADS & LAUNCH RAIL")
        line("Peak Dynamic Pressure q_max:", f"{ae['q_max_kpa']:.2f} kPa (M {ae['mach_max']:.2f})")
        line(
            "Rail-Exit Velocity v_rail:",
            f"{ae['v_rail_ms']:.2f} m/s",
            "PASS (>=18 m/s)" if ae["v_rail_ms"] >= 18.0 else "LOW RAIL EXIT",
        )
        line(
            "Launch Thrust-to-Weight (TWR):",
            f"{ae['twr']:.2f}",
            "PASS (>=5.0)" if ae["twr"] >= 5.0 else "LOW TWR",
        )

        rc = r["recovery"]
        section("5. RECOVERY, SHEAR PINS & STATIC PORTS")
        line("Parachute Snatch Load F_snatch:", f"{rc['F_snatch_N']:.1f} N (at {p['n_shock']:.0f} g)")
        line("Total Shear Pin Force:", f"{rc['F_shear_total_N']:.1f} N ({p['N_pins']}x {p['d_pin']*1000:.1f} mm)")
        line("Required Ejection Pressure:", f"{rc['P_ejection_kpa']:.2f} kPa ({rc['P_ejection_psi']:.1f} psi)")
        line("Static Vent Port Diameter:", f"{p['N_ports']}x {rc['d_port_mm']:.2f} mm (Bay: {rc['V_bay_cm3']:.0f} cm^3)")

        t.configure(state="disabled")

    def export_csv(self):
        if not self.last_results or not self.last_params:
            messagebox.showwarning("Nothing to Export", "Run a calculation before exporting a CSV report.")
            return
        os.makedirs("exports", exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filepath = os.path.join("exports", f"aerostructure_sizing_{stamp}.csv")

        r = self.last_results
        rows = [
            ["Category", "Metric", "Value", "Units"],
            ["Stability", "Subsonic X_CP", f"{r['barrowman']['x_cp_m']*1000:.2f}", "mm"],
            ["Stability", "Subsonic Static Margin", f"{r['barrowman']['static_margin_cal']:.2f}", "calibers"],
            ["Stability", "Supersonic X_CP", f"{r['barrowman']['x_cp_sup_m']*1000:.2f}", "mm"],
            ["Stability", "Supersonic Static Margin", f"{r['barrowman']['static_margin_sup_cal']:.2f}", "calibers"],
            ["Fin Flutter", "Flutter Speed V_f", f"{r['flutter']['v_flutter_ms']:.2f}", "m/s"],
            ["Fin Flutter", "Safety Factor", f"{r['flutter']['safety_factor']:.2f}", "-"],
            ["Fin Flutter", "Min Fin Thickness", f"{r['flutter']['t_min_mm']:.2f}", "mm"],
            ["Fin Flutter", "Recommended Fin Range", r["flutter"]["t_rec_range_mm"], "mm"],
            ["Buckling", "Peak Axial Load", f"{r['buckling']['P_applied_N']:.1f}", "N"],
            ["Buckling", "Shell Buckling Limit", f"{r['buckling']['P_cr_shell_kN']:.2f}", "kN"],
            ["Buckling", "Min Structural Wall", f"{r['buckling']['t_min_mm']:.2f}", "mm"],
            ["Aero/Pad", "Max Dynamic Pressure q_max", f"{r['aero']['q_max_kpa']:.2f}", "kPa"],
            ["Aero/Pad", "Rail Exit Velocity", f"{r['aero']['v_rail_ms']:.2f}", "m/s"],
            ["Aero/Pad", "Launch TWR", f"{r['aero']['twr']:.2f}", "-"],
            ["Recovery", "Parachute Snatch Force", f"{r['recovery']['F_snatch_N']:.1f}", "N"],
            ["Recovery", "Ejection Pressure", f"{r['recovery']['P_ejection_kpa']:.2f}", "kPa"],
            ["Avionics", "Static Port Diameter", f"{r['recovery']['d_port_mm']:.2f}", "mm"],
        ]

        with open(filepath, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerows(rows)

        self.status_left.configure(text=f"Saved CSV report to {filepath}")
        messagebox.showinfo("Export Complete", f"Saved sizing report to:\n{filepath}")


if __name__ == "__main__":
    app = AerostructureSizingApp()
    app.mainloop()
