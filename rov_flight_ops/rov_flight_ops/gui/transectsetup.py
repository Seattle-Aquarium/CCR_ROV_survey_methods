"""
Transects: the times, saved, and checked against the dive.

The tab opened the moment the vehicle is back on deck and disarmed. The times
come off the dive slate, go in here, and are saved into the flight folder as
the survey plan every later step reads. Then the preview draws the dive
profile with those windows on it -- the gut check that the transects were
flown and recorded where they were written down, before anyone moves on to
the logs.

The preview does not need the logs downloaded. It reads the flight folder when
the recordings are already there, and otherwise the autopilot's own log
straight off the vehicle (see `previewsource`).
"""

from __future__ import annotations

from tkinter import messagebox

import customtkinter as ctk
from PIL import Image, ImageTk

from .. import previewsource as P
from ..survey import PLAN_FILENAME
from . import theme as T
from .widgets import Card, Label, button, fit_wrap

SOURCES = {"Automatic": P.AUTO, "Flight folder": P.FOLDER, "Vehicle": P.VEHICLE}


class TransectSetup(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.grid(row=0, column=0, sticky="nsew")
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._profile_img = None

        body = ctk.CTkScrollableFrame(self, fg_color=T.BG)
        body.grid(row=0, column=0, sticky="nsew")
        body.grid_columnconfigure(0, weight=1)

        # ---- 1. sites & transects ------------------------------------
        c1 = Card(body, "1.  Sites and transects",
                  "Times are TC-25, the GoPro clock after a Labs time sync. "
                  f"Save writes {PLAN_FILENAME} into the flight folder.")
        c1.grid(row=0, column=0, sticky="ew", pady=(0, T.GAP))
        self.folder_note = Label(c1.body, text="", font=T.FONT_SMALL,
                                        text_color=T.TEXT_MUTED, anchor="w")
        self.folder_note.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        app.sites_holder = ctk.CTkFrame(c1.body, fg_color="transparent")
        app.sites_holder.grid(row=1, column=0, sticky="ew")
        app.sites_holder.grid_columnconfigure(0, weight=1)

        srow = ctk.CTkFrame(c1.body, fg_color="transparent")
        srow.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        button(srow, "+ Add site", app.add_site, "primary", width=120
               ).grid(row=0, column=0, sticky="w")
        button(srow, "Load…", app._load_plan, "ghost", width=90
               ).grid(row=0, column=1, padx=(8, 0))
        button(srow, "Save", app._save_plan, "primary", width=90
               ).grid(row=0, column=2, padx=(8, 0))
        button(srow, "Import phone log…", app._import_phone_log, "ghost", width=160
               ).grid(row=0, column=3, padx=(8, 0))

        # ---- 2. preview -----------------------------------------------
        c2 = Card(body, "2.  Preview the transects",
                  "The dive profile with your transects marked, from the "
                  "recordings or, before they are downloaded, the autopilot's "
                  "log on the vehicle.")
        c2.grid(row=1, column=0, sticky="ew", pady=(0, T.GAP))
        c2.body.grid_columnconfigure(0, weight=1)
        prow = ctk.CTkFrame(c2.body, fg_color="transparent")
        prow.grid(row=0, column=0, sticky="w")
        button(prow, "Preview transects", self._preview, "primary", width=170
               ).grid(row=0, column=0)
        Label(prow, text="read from", font=T.FONT_SMALL,
                     text_color=T.TEXT_MUTED).grid(row=0, column=1, padx=(18, 8))
        self.source = ctk.CTkSegmentedButton(
            prow, values=list(SOURCES), font=T.FONT_SMALL,
            fg_color=T.SURFACE_ALT, selected_color=T.SEGMENT_SELECTED,
            selected_hover_color=T.SEGMENT_SELECTED_HOVER, unselected_color=T.SURFACE_ALT,
            unselected_hover_color=T.BORDER, text_color=T.TEXT)
        self.source.set("Automatic")
        self.source.grid(row=0, column=2)

        self.preview_note = Label(
            c2.body, text="", font=T.FONT_SMALL, text_color=T.TEXT_MUTED,
            anchor="w", justify="left", wraplength=900)
        self.preview_note.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        fit_wrap(c2.body, self.preview_note)
        self.preview_img = Label(c2.body, text="")
        self.preview_img.grid(row=2, column=0, sticky="w", pady=(8, 0))
        self.preview_img.grid_remove()          # takes no room until drawn

        app.add_site()
        self.refresh()

    def refresh(self) -> None:
        flight = self.app.flight_dir
        self.folder_note.configure(
            text=f"Flight folder: {flight}" if flight else
            "No flight folder yet — choose one on Monitoring so Save has "
            "somewhere to write.")

    # ------------------------------------------------------------------

    def _preview(self) -> None:
        from .. import depthplot
        from ..survey import utc_offset_hours
        from ..telemetry_cache import plan_windows

        plan = self.app._plan()
        errs = plan.validate()
        if errs:
            messagebox.showerror(self.app.APP_NAME, "Please fix these first:\n\n• "
                                 + "\n• ".join(errs[:10]))
            return
        windows = plan_windows(plan)
        try:
            off = utc_offset_hours(plan.sites[0].date_obj(), plan.timezone)
        except Exception:
            off = -7.0
        flight, cfg, mode = self.app.flight_dir, self.app.cfg, self.app.mode
        source = SOURCES[self.source.get()]
        host = self.app.vehicle_host()
        self.preview_note.configure(text="Reading…", text_color=T.TEXT_MUTED)
        sim = getattr(self.app, "simulator", None)
        trace = (sim.recorder.depth_trace()
                 if sim is not None and sim.active and sim.recorder else None)

        def work(progress, cancel):
            if trace is not None:
                store, notes, where = _simulated_store(trace)
            else:
                store, notes, where = P.preview_store(
                    flight, windows, cfg=cfg, host=host, source=source,
                    progress=progress, cancel=cancel)
            style = (depthplot.PlotStyle() if mode == "dark"
                     else depthplot.PlotStyle.light())
            img = depthplot.render_profile(store, windows, width=980, height=300,
                                           style=style, tz_offset_hours=off)
            return _Preview(img, depthplot.transect_stats(store, windows),
                            notes, where)

        self.app.submit(work, "Reading telemetry for the transect preview…",
                        on_done=self._show)

    def _show(self, res) -> None:
        if not isinstance(res, _Preview):
            self.preview_note.configure(
                text=f"No preview: {res}", text_color=T.WARN)
            return
        img = res.img
        # Our Label is a plain Tk label, which cannot show a CTkImage: it is
        # given a Tk photo, enlarged here for the display's scaling.
        scale = ctk.ScalingTracker.get_widget_scaling(self.preview_img)
        if scale != 1:
            img = img.resize((round(img.width * scale), round(img.height * scale)),
                             Image.Resampling.LANCZOS)
        self._profile_img = ImageTk.PhotoImage(img, master=self.preview_img)
        self.preview_img.configure(image=self._profile_img, text="")
        self.preview_img.grid()
        bits = []
        for r in res.stats:
            d = (f"  {r['depth_min']:.1f}–{r['depth_max']:.1f} m"
                 if "depth_min" in r else "  no depth data")
            bits.append(f"{r['name']}: {r['seconds'] / 60:.1f} min{d}")
        lines = [f"From {res.where}.", "     ".join(bits)]
        lines += [f"note: {n}" for n in res.notes]
        self.preview_note.configure(text="\n".join(lines), text_color=T.TEXT)
        self.app.status.configure(text="Preview drawn — check the transects.")


def _simulated_store(trace):
    """The ROV flight simulator's dive so far, as the preview reads telemetry.

    `trace` is (wall time, depth m, altitude m) once a second, from the
    simulated recorder; depth goes in as the autopilot's relative altitude, in
    millimetres and negative below the surface, which is what the preview
    draws from a real recording.
    """
    import numpy as np

    from ..depthplot import DEPTH_FIELD
    from ..telemetry import Series, TelemetryStore

    store = TelemetryStore()
    t = np.asarray([x[0] for x in trace], dtype=float)
    store.series[DEPTH_FIELD] = Series(
        t=t, v=np.asarray([-x[1] * 1000.0 for x in trace], dtype=float))
    if len(t):
        store.t_start, store.t_end = float(t[0]), float(t[-1])
    return store, ["simulated — the ROV flight simulator's dive so far"], \
        "the ROV flight simulator"


class _Preview:
    """What the preview job hands back. Its summary goes to the shared log."""

    def __init__(self, img, stats, notes, where):
        self.img, self.stats, self.notes, self.where = img, stats, notes, where
        self.warnings: list[str] = []

    def summary(self) -> str:
        return f"Transect preview drawn from {self.where}."
