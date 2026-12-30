"""
ROV Flight Operations (working title) -- the desktop application.

Everything to do with the vehicle and what it recorded, in the order a survey
day uses it:

1. **Monitoring** -- where the operator sits before a flight: what is
   connected, go or no-go, and the flight folder, chosen here first because it
   is where everything the program writes is filed.
2. **Parameters** -- the vehicle's ArduSub parameters against its reference
   file, and setting one back to it with the vehicle disarmed.
3. **Navigation** -- where the operator sits *during* a flight: the map, the
   flight and power numbers, and the navigation suite. Cockpit is on the
   monitor above and has the camera; this has everything else.
4. **DVL** -- the Water Linked DVL beam by beam, everything it sends captured
   to the flight folder from the moment one is chosen, and whether what it
   sends reaches the autopilot.
5. **Transects** -- straight after the flight, with the vehicle disarmed on
   deck: type the transect times, save them, and check them against the dive
   profile.
6. **BlueOS logs** -- see what is on the Pi, download it into the flight
   folder (with the 1 Hz transect CSVs and C3 imagery sorted by transect if
   asked), read the day back as a flight report, and clear old files off it.

*Flight summary* and *Analyze transects* were tabs 7 and 8. They are on the
shelf (`shelf.py`): built, tested, and back with one line in the settings
file.

Imagery -- photos and video -- is ROV Imagery Processing, a separate program.
"""

from __future__ import annotations

import logging
import re
import sys
import threading
import time
from datetime import date as _date
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from .. import diagnostics, discovery, logprofile, phonelog, settings, shelf
from ..config import AppConfig
from ..survey import PLAN_FILENAME, Site, SurveyPlan, plan_path
from . import theme as T
from .shell import Shell
from .widgets import SiteFrame, button, entry

APP_NAME = "ROV Flight Operations"

log = logging.getLogger(__name__)


class App(Shell):
    APP_NAME = APP_NAME
    #: A working title, like the program's name; the folder is rov_flight_ops.
    DISPLAY_TITLE = "ROV Flight Operations"
    SLUG = "rov_flight_ops"

    def __init__(self) -> None:
        self.cfg = AppConfig()
        self.settings = settings.load()
        self.flight_dir: Path | None = None
        #: The laptop/tether recorder. Held here so it goes on recording
        #: whichever tab is open -- the operator is busy flying.
        self.recorder = None
        #: The DVL capture. Like the recorder, held here so it records
        #: whichever tab is open; made on first use.
        self.dvl = None
        #: The UGPS G2 reader. Read directly from the laptop -- the G2 topside
        #: is on this side of the tether -- and held here, like the DVL
        #: capture, so it records whichever tab is open; made on first use.
        self.ugps = None
        self._dvl_closing: threading.Event | None = None
        self._dvl_close_began = 0.0
        self.discovery: discovery.Discovery | None = None
        self._sites: list[SiteFrame] = []
        #: The recorder's "close" request while the window waits on it.
        self._close_request = None
        self._close_began = 0.0
        self._close_asked_at = 0.0
        #: The ROV flight simulator. Off until its switch in the banner is
        #: turned on, and only ever on with no vehicle connected.
        from ..sim.controller import Simulator
        self.simulator = Simulator(self)
        self.sim_controls = None
        super().__init__()

    def save_settings(self) -> None:
        settings.save(self.settings)

    # ------------------------------------------------------------------
    #  how much to log: Standard or Intensive (logprofile)
    # ------------------------------------------------------------------

    def logging_profile(self) -> logprofile.Profile:
        return logprofile.from_settings(self.settings)

    def dvl_snapshot_hz(self) -> float:
        """Acoustic snapshots per second under the current profile: off on
        Standard, the DVL tab's own choice on Intensive."""
        p = self.logging_profile()
        if p.dvl_snapshot_hz is not None:
            return float(p.dvl_snapshot_hz)
        from ..dvl.capture import DEFAULT_SNAPSHOT_HZ
        try:
            hz = float(self.settings.get("dvl_snapshot_hz", DEFAULT_SNAPSHOT_HZ))
        except (TypeError, ValueError):
            hz = DEFAULT_SNAPSHOT_HZ
        return hz or DEFAULT_SNAPSHOT_HZ

    def set_logging_profile(self, key: str) -> None:
        """Switch every recorder to a logging profile, now or at its next flight."""
        p = logprofile.get(key)
        if self.settings.get("logging_profile") == p.key:
            return
        self.settings["logging_profile"] = p.key
        self.save_settings()
        self.apply_logging_profile()
        self._log(f"Logging: {p.label} — {p.blurb}. The DVL and UGPS captures "
                  f"start fresh files now; the flight recorder and network trace "
                  f"change at the next flight.")

    def apply_logging_profile(self) -> None:
        p = self.logging_profile()
        if self.recorder is not None:
            self.recorder.profile = p
        if self.dvl is not None:
            self.dvl.set_profile(p, snapshot_hz=self.dvl_snapshot_hz())
        if self.ugps is not None:
            self.ugps.set_profile(p)
        nav = self.pages.get("navigation") if hasattr(self, "pages") else None
        col = getattr(nav, "collector", None)
        if col is not None:
            col.param_period_s = p.nav_params_s
        dvl_page = self.pages.get("dvl") if hasattr(self, "pages") else None
        sync = getattr(dvl_page, "sync_snapshots", None)
        if callable(sync):
            sync()

    # ------------------------------------------------------------------
    #  the ROV flight simulator's switch, in the banner
    # ------------------------------------------------------------------

    def build_banner_extras(self, parent) -> list[tuple]:
        from .simbanner import SimControls
        self.sim_controls = SimControls(self, parent)
        return self.sim_controls.pairs()

    def banner_tick(self, connected: bool) -> None:
        if self.sim_controls is not None:
            self.sim_controls.tick(connected)

    @property
    def simulating(self) -> bool:
        sim = getattr(self, "simulator", None)
        return bool(sim is not None and sim.active)

    def _tab_shown(self, name: str) -> None:
        super()._tab_shown(name)
        if self.sim_controls is not None and self.simulating:
            self.sim_controls.tick(False)

    def _maybe_read_versions(self, connected: bool) -> None:
        # The simulated vehicle's versions are the simulator's; the real one
        # is not asked while it runs.
        if not self.simulating:
            super()._maybe_read_versions(connected)

    # ------------------------------------------------------------------
    #  what the banner's lamps and versions read
    # ------------------------------------------------------------------

    def version_host(self) -> str | None:
        """The vehicle the banner asks for its software versions.

        The committed address, not whatever is half-typed in the box, and
        read straight out of the settings rather than through
        `vehicle_host()`: this runs once a second, and that one commits the
        box as a side effect. A poll must not be able to change anything.
        """
        return self.settings.get("vehicle_host", "") or "192.168.2.2"

    def vehicle_status(self) -> tuple[bool, str]:
        """(is the vehicle answering, what the logging lamp shows).

        "Logging" covers both halves of what the recorder does, because they
        are not the same thing and the difference is worth seeing: it watches
        for the ROV to arm ("waiting"), and it writes rows once it has ("on").
        Between two transects the first is true and the second is not, which
        is exactly the state an operator glancing at the banner wants to be
        able to tell from a recorder that has stopped.
        """
        rec = self.recorder
        if rec is None:
            return False, "off"
        st = rec.status
        connected = bool(st.reachable)
        if st.state in ("starting", "recording", "closing"):
            return connected, "on"
        return connected, "waiting" if rec.watching else "off"

    def vehicle_host(self) -> str | None:
        """The committed vehicle address, or None to search for the vehicle.

        Committed, not whatever is half-typed in the box: the address is
        applied -- to the recorder, the logs tab and the preview together --
        when the box is left or Enter is pressed, so nothing reads a value the
        recorder is not also using.
        """
        page = self.pages.get("monitor")
        commit = getattr(page, "_remember_host", None)
        if callable(commit):
            # Clicking a button does not take focus from the box, so a typed
            # address is committed here too, before anything reads it.
            try:
                commit()
            except Exception:
                pass
        return self.settings.get("vehicle_host", "") or None

    def set_vehicle_host(self, typed: str) -> None:
        """Commit a new vehicle address everywhere at once."""
        typed = (typed or "").strip()
        if typed == self.settings.get("vehicle_host", ""):
            return
        self.settings["vehicle_host"] = typed
        self.save_settings()
        shown = typed or "192.168.2.2"
        rec = self.recorder
        if rec is not None and not rec.retarget(shown):
            self._log(f"Vehicle address set to {shown}. The flight being recorded "
                      f"keeps using {rec.host} until it closes.")
        else:
            self._log(f"Vehicle address set to {shown}.")
        logs = self.pages.get("logs")
        if logs is not None:
            logs.forget_vehicle()
        if self.dvl is not None:
            self.dvl.set_vehicle_host(shown)

    # ------------------------------------------------------------------
    #  the DVL capture
    # ------------------------------------------------------------------

    def dvl_recorder(self):
        """The application's DVL capture, made on first use.

        The simulated one while the simulator runs; the real one keeps running
        underneath it, unseen, and is shown again when it stops.
        """
        if self.simulating and self.simulator.dvl is not None:
            return self.simulator.dvl
        if self.dvl is None:
            from ..dvl.recorder import DvlRecorder
            self.dvl = DvlRecorder(vehicle_host=self.version_host(),
                                   dvl_host=self.settings.get("dvl_host", ""),
                                   snapshot_hz=self.dvl_snapshot_hz(),
                                   flight_id=self._flight_for_dvl,
                                   profile=self.logging_profile())
        return self.dvl

    def dvl_address(self) -> str:
        """The DVL's host, for the network trace's witness echo. Read off-thread.

        The running capture's address wins -- it is the one the BlueOS
        extension reported, or the one typed on the DVL tab -- then whatever
        was typed there, then "" for the trace's own default.
        """
        cap = self.dvl.capture if self.dvl is not None else None
        addr = getattr(cap, "address", None)
        if addr is not None and getattr(addr, "host", ""):
            return addr.host
        try:
            from ..dvl.webapi import Address
            typed = Address.parse(self.settings.get("dvl_host", ""))
        except Exception:
            typed = None
        return typed.host if typed is not None else ""

    def _flight_for_dvl(self) -> str:
        """The flight being recorded now, for each DVL row. Read off-thread."""
        rec = self.recorder
        if rec is None:
            return ""
        st = rec.status
        return st.flight_id if st.state in ("starting", "recording", "closing") else ""

    def _arm_dvl(self) -> None:
        """Capture the DVL into the chosen folder, from now until it changes.

        Started with the folder, as the recorder's watch is, and not waiting
        for arming: the DVL streams whether or not the vehicle is armed, and
        a fault before the dive is as worth having as one during it.
        """
        if not self.flight_dir:
            return
        try:
            from ..dvl.recorder import dvl_folder
            self.dvl_recorder().use_folder(dvl_folder(self.flight_dir))
            self._log(f"DVL: capturing everything it sends into "
                      f"{dvl_folder(self.flight_dir)}.")
        except Exception as ex:
            diagnostics.log_exception("starting the DVL capture", *sys.exc_info())
            self._log(f"The DVL capture could not start: {ex}")

    # ------------------------------------------------------------------
    #  the UGPS G2
    # ------------------------------------------------------------------

    def ensure_vehicle_readers(self) -> None:
        """Start what the Monitoring board reads, if it is not running yet:
        the Navigation tab's collector, the DVL view and the G2 reader. Each
        is read-only, and each would start anyway when its own tab opened."""
        nav = self.pages.get("navigation")
        if nav is not None:
            nav.ensure_live()
        # Once: a capture stopped on the DVL tab stays stopped. The
        # simulator's runs by itself.
        if not self.simulating and not getattr(self, "_dvl_view_started", False):
            self._dvl_view_started = True
            from ..dvl.recorder import dvl_folder
            self.dvl_recorder().ensure_running(dvl_folder(self.flight_dir))
        self.ugps_capture()

    def ugps_capture(self):
        """The application's G2 reader, started on first use.

        Polled whether or not a flight folder is chosen, so the Navigation
        tab's receiver row works on the bench; written to disk only once a
        folder is. The address is the settings file's `ugps_host`.
        """
        if self.simulating and self.simulator.ugps is not None:
            return self.simulator.ugps
        if self.ugps is None:
            from ..ugps import DEFAULT_HOST, UgpsCapture
            self.ugps = UgpsCapture(self.settings.get("ugps_host") or DEFAULT_HOST,
                                    flight_id=self._flight_for_dvl,
                                    profile=self.logging_profile())
        self.ugps.ensure_running()
        return self.ugps

    def _arm_ugps(self) -> None:
        """Log the G2's acoustic solution, receiver by receiver, into the folder."""
        if not self.flight_dir:
            return
        try:
            from ..ugps import ugps_folder
            cap = self.ugps_capture()
            cap.use_folder(ugps_folder(self.flight_dir))
            self._log(f"UGPS: logging each receiver's signal and noise from the G2 "
                      f"at {cap.host} into {ugps_folder(self.flight_dir)}.")
        except Exception as ex:
            diagnostics.log_exception("starting the UGPS capture", *sys.exc_info())
            self._log(f"The UGPS capture could not start: {ex}")

    # ------------------------------------------------------------------
    #  tabs
    # ------------------------------------------------------------------

    def shelved(self, key: str) -> bool:
        """Is this part of the program on the shelf (built, not shown)?"""
        return not shelf.enabled(self.settings, key)

    def build_tabs(self) -> None:
        from .dvlpage import DvlPage
        from .logspage import LogsPage
        from .monitorpage import MonitorPage
        from .navpage import NavigationPage
        from .paramspage import ParamsPage
        from .transectsetup import TransectSetup

        # 1. Monitoring: the system at a glance on the left, the flight --
        #    folder, recording, vehicle -- on the right, the live charts
        #    beneath both.
        tab = self.add_tab("Monitoring", "monitoring")
        body = self.scroll_body(tab)
        left, right = self.pair(body, row=0, split_key="monitor_pair_share")
        charts = ctk.CTkFrame(body, fg_color="transparent")
        charts.grid(row=1, column=0, sticky="ew")
        charts.grid_columnconfigure(0, weight=1)
        monitor = MonitorPage(tab, self, parents=(left, right, charts))
        self.mount("Monitoring", "monitor", monitor)

        # 2. Parameters: the vehicle against its reference file.
        tab = self.add_tab("Parameters", "parameters")
        params = ParamsPage(tab, self)
        params.grid(row=0, column=0, sticky="nsew")
        self.mount("Parameters", "parameters", params)

        # 3. Navigation. Deliberately *not* inside a scrolling body: this is
        #    an instrument panel, and an instrument that can be scrolled off
        #    the screen is an instrument that will be, at the worst moment.
        tab = self.add_tab("Navigation", "navigation")
        nav = NavigationPage(tab, self)
        nav.grid(row=0, column=0, sticky="nsew")
        self.mount("Navigation", "navigation", nav)

        # 4. DVL: the beams, the stream's health, and what reached MAVLink.
        tab = self.add_tab("DVL", "dvl")
        dvl = DvlPage(tab, self)
        dvl.grid(row=0, column=0, sticky="nsew")
        self.mount("DVL", "dvl", dvl)

        # 5. Transects.
        tab = self.add_tab("Transects", "transects")
        self.mount("Transects", "transects", TransectSetup(tab, self))

        # 6. BlueOS logs.
        tab = self.add_tab("BlueOS logs", "blueos_logs")
        logs = LogsPage(tab, self)
        logs.grid(row=0, column=0, sticky="nsew")
        self.mount("BlueOS logs", "logs", logs)

        # On the shelf unless the settings file asks for them back
        # (shelf.py): the flight report is built from BlueOS logs now, and
        # the 1 Hz transect CSVs come with a download.
        if not self.shelved("flight_summary"):
            from .healthpage import HealthPage
            from .summarypage import SummaryPage
            tab = self.add_tab("Flight summary", "flight_summary")
            body = self.scroll_body(tab)
            summary = SummaryPage(body, self, scroll=False)
            summary.grid(row=0, column=0, sticky="ew")
            health = HealthPage(body, self, scroll=False)
            health.grid(row=1, column=0, sticky="ew")
            self.mount("Flight summary", "summary", summary)
            self.mount("Flight summary", "health", health)

        if not self.shelved("analyze_transects"):
            from .transectpage import TransectPage
            tab = self.add_tab("Analyze transects", "analyze_transects")
            analyze = TransectPage(tab, self)
            analyze.grid(row=0, column=0, sticky="nsew")
            self.mount("Analyze transects", "analyze", analyze)

        monitor.refresh()

        # The recorder's state, on every tab. A recording that fails while the
        # operator is on BlueOS logs must not wait to be noticed until someone
        # opens Monitoring again. It sits on the footer's status row, beside
        # Stop: at the end of the tab row it ran into the tabs on the field
        # laptop's screen.
        self.recorder_badge = self.footer_note
        self.after(1000, self._update_badge)

    def _update_badge(self) -> None:
        try:
            rec = self.recorder
            st = rec.status if rec is not None else None
            if rec is None:
                text, color = "Not watching for the ROV", T.TEXT_MUTED
            elif st.problem:
                short = st.problem if len(st.problem) < 90 else st.problem[:87] + "…"
                text, color = f"⚠  {short}", T.WARN
            elif st.state == "recording":
                text, color = (f"●  Recording {st.flight_id}  ·  {st.rows:,} rows  ·  "
                                f"{rec.host}"), T.OK
            elif st.state == "starting":
                text, color = f"Starting {st.flight_id}…", T.TEXT
            elif st.state == "closing":
                text, color = f"Closing {st.flight_id}…", T.TEXT
            elif st.transition:
                text, color = f"{st.transition}…", T.TEXT
            elif not rec.watching:
                text, color = "Not watching for the ROV", T.TEXT_MUTED
            else:
                text, color = f"Watching {rec.host} for arming", T.TEXT_MUTED
            if st is not None and st.degraded and not st.problem:
                text, color = f"{text}  ·  ⚠ a recorder worker is stuck", T.WARN
            # The DVL capture fails separately from the flight recorder, and
            # a failure in it must be seen from every tab just the same.
            shown_dvl = self.dvl_recorder() if self.simulating else self.dvl
            dvl_problem = shown_dvl.problem if shown_dvl is not None else ""
            if dvl_problem:
                short = dvl_problem if len(dvl_problem) < 70 else dvl_problem[:67] + "…"
                text, color = f"{text}  ·  ⚠ DVL: {short}", T.WARN
            self.recorder_badge.configure(text=text, text_color=color)
        except Exception:
            diagnostics.log_exception("recorder badge", *sys.exc_info(),
                                      level=logging.WARNING)
        self.after(1000, self._update_badge)

    # ------------------------------------------------------------------
    #  the flight folder
    # ------------------------------------------------------------------

    def build_folder_row(self, body, row: int, column: int) -> None:
        """The flight folder: its path, Browse and Open, on one line. What is
        in it is said in the log."""
        r = ctk.CTkFrame(body, fg_color="transparent")
        r.grid(row=row, column=column, sticky="ew", pady=3)
        r.grid_columnconfigure(0, weight=1)
        self.folder_entry = entry(r, "No folder selected — choose it first",
                                  width=200)
        self.folder_entry.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        button(r, "Browse…", self._pick_folder, "primary", width=100
               ).grid(row=0, column=1)
        button(r, "Open", self._open_folder, "ghost", width=60
               ).grid(row=0, column=2, padx=(6, 0))

    def _pick_folder(self) -> None:
        if self.simulating:
            messagebox.showinfo(APP_NAME, "The ROV flight simulator is running "
                                          "in its own flight folder. Switch it "
                                          "off in the banner to choose one.")
            return
        d = filedialog.askdirectory(title="Select the flight folder")
        if d:
            self.use_flight(Path(d))

    def _open_folder(self) -> None:
        if self.flight_dir:
            self._reveal(self.flight_dir)

    def use_flight(self, path: Path) -> None:
        """Adopt a flight folder as the current one, resetting what belonged
        to the last one.

        A flight being recorded is not moved: it finishes in the folder it
        started in, and only the next flight goes to the new one -- the
        operator is told so and asked first. Transects typed for the previous
        flight are not silently carried over when the new folder has none.
        """
        if self.simulating:
            self.simulator.disengage("a flight folder was chosen")
        new = Path(path)
        old = self.flight_dir
        rec = self.recorder
        if (rec is not None and rec.status.state in ("starting", "recording", "closing")
                and old is not None and new != old):
            if not messagebox.askyesno(
                APP_NAME,
                f"{rec.status.flight_id} is being recorded into\n{old}\n\n"
                f"It will finish there. Flights after it will be recorded "
                f"into\n{new}\n\nSwitch the flight folder?"):
                return
        self.flight_dir = new
        self.folder_entry.delete(0, "end")
        self.folder_entry.insert(0, str(self.flight_dir))
        self._scan(previous=old)

    def refresh_files(self) -> None:
        """Look at the flight folder again after files have arrived in it.

        Only what is on disk -- not the plan, which may hold unsaved edits.
        """
        self._discover()

    def _discover(self) -> None:
        """Walk the flight folder off the window's thread.

        A flight folder on a synchronized or external drive can take seconds
        to walk, and used to hold the window for all of them. The result is
        shown only if the folder is still the one chosen: switching flights
        while a walk is under way drops the old walk's result.
        """
        flight = self.flight_dir
        if not flight:
            return
        def shown(disc) -> None:
            if flight != self.flight_dir:
                return
            if isinstance(disc, Exception):
                self._log(f"Could not read {flight}: {disc}")
                return
            self.discovery = disc
            self._log(f"Flight folder {flight}:\n{disc.summary()}")
            for key in ("analyze", "health", "summary"):
                page = self.pages.get(key)
                if page is not None and hasattr(page, "refresh"):
                    try:
                        page.refresh()
                    except Exception as ex:
                        diagnostics.log_exception(f"{type(page).__name__}.refresh",
                                                  *sys.exc_info())
                        self._log(f"{type(page).__name__}.refresh failed: {ex}")

        self.background("flight-folder", lambda: discovery.discover(flight), shown)

    def _scan(self, previous: Path | None = None) -> None:
        if not self.flight_dir:
            return
        # The last flight's file list is not this one's, even for the moment
        # before the new walk finishes.
        self.discovery = None
        self._discover()

        saved = plan_path(self.flight_dir)
        if not saved.is_file() and previous is not None and previous != self.flight_dir:
            typed = [t for sf in self._sites for t in sf.to_site().transects
                     if t.start_tc or t.end_tc]
            if not typed or messagebox.askyesno(
                APP_NAME,
                f"{self.flight_dir.name} has no saved transects.\n\n"
                f"Clear the {len(typed)} transect(s) entered for "
                f"{previous.name}?\n\n(No keeps them, to save into the new "
                f"folder.)"):
                self._apply_plan(SurveyPlan([]))

        guess_project, guess_date = _guess_from_path(self.flight_dir)
        for sf in self._sites:
            if not sf.project.get().strip() and guess_project:
                sf.project.insert(0, guess_project)
            if guess_date and sf.date.get().strip() == _date.today().isoformat():
                sf.date.delete(0, "end")
                sf.date.insert(0, guess_date)

        saved = plan_path(self.flight_dir)
        if saved.is_file():
            try:
                self._apply_plan(SurveyPlan.load(saved))
                self._log(f"Loaded saved transects from {saved.name}")
            except Exception as ex:
                self._log(f"Could not read {saved.name}: {ex}")

        self._arm_monitor()
        for pages in self._tab_pages.values():
            for page in pages:
                if hasattr(page, "refresh"):
                    try:
                        page.refresh()
                    except Exception as ex:
                        self._log(f"{type(page).__name__}.refresh failed: {ex}")

    def _arm_monitor(self) -> None:
        """Start watching for arming as soon as there is somewhere to write.

        Choosing the flight folder is the one step that always happens, and
        the monitor needs nothing else. Read-only: one small GET every two
        seconds, and nothing is recorded until the ROV is armed.
        """
        if not self.flight_dir:
            return
        try:
            from ..flightlog import FlightRecorder
            host = self.vehicle_host() or "192.168.2.2"
            if self.recorder is None:
                self.recorder = FlightRecorder(host=host, flight_dir=self.flight_dir)
            self.recorder.flight_dir = self.flight_dir
            self.recorder.dvl_host = self.dvl_address
            self.recorder.profile = self.logging_profile()
            if not self.recorder.watching:
                self.recorder.retarget(host)
                # Queued, not done here: opening the performance counters and
                # asking WMI about the battery is slow on a busy laptop.
                self.recorder.request("watch")
                self._log("Monitoring: watching for the ROV to arm. The laptop "
                          "and tether will be recorded to logs/ for the length "
                          "of each flight.")
        except Exception as ex:
            diagnostics.log_exception("starting monitoring", *sys.exc_info())
            self._log(f"Monitoring could not start: {ex}")
        self._arm_dvl()
        self._arm_ugps()

    # ------------------------------------------------------------------
    #  the survey plan -- edited on Transects, read everywhere
    # ------------------------------------------------------------------

    def add_site(self, site: Site | None = None) -> None:
        gp, gd = _guess_from_path(self.flight_dir) if self.flight_dir else ("", "")
        sf = SiteFrame(self.sites_holder, self._remove_site,
                       index=len(self._sites) + 1, site=site,
                       default_project=gp, default_date=gd)
        sf.grid(row=len(self._sites), column=0, sticky="ew", pady=5)
        self._sites.append(sf)

    def _remove_site(self, sf: SiteFrame) -> None:
        if len(self._sites) == 1:
            messagebox.showinfo(APP_NAME, "At least one site is needed.")
            return
        self._sites.remove(sf)
        sf.destroy()
        for i, s in enumerate(self._sites):
            s.grid(row=i, column=0, sticky="ew", pady=5)

    def _plan(self) -> SurveyPlan:
        return SurveyPlan([sf.to_site() for sf in self._sites])

    def _apply_plan(self, plan: SurveyPlan) -> None:
        for sf in self._sites:
            sf.destroy()
        self._sites.clear()
        for s in plan.sites:
            self.add_site(s)
        if not self._sites:
            self.add_site()

    def _save_plan(self) -> None:
        if not self.flight_dir:
            messagebox.showinfo(APP_NAME, "Choose a flight folder on Monitoring "
                                          "first — the transects are saved into it.")
            return
        try:
            out = plan_path(self.flight_dir, for_writing=True)
            kept = phonelog.keep_before_overwriting(self.flight_dir)
            if kept is not None:
                self._log(f"Kept the phone's log as {kept.name}")
            self._plan().save(out)
            self._log(f"Saved transects to {out}")
            self.status.configure(text=f"Transects saved to {PLAN_FILENAME}.")
        except Exception as ex:
            messagebox.showerror(APP_NAME, f"Could not save: {ex}")

    def _load_plan(self) -> None:
        start = str(self.flight_dir) if self.flight_dir else None
        p = filedialog.askopenfilename(title="Load transects", initialdir=start,
                                       filetypes=[("JSON", "*.json")])
        if not p:
            return
        try:
            self._apply_plan(SurveyPlan.load(p))
            self._log(f"Loaded transects from {Path(p).name}")
        except Exception as ex:
            messagebox.showerror(APP_NAME, f"Could not load: {ex}")

    def _import_phone_log(self) -> None:
        """The field log app's file: kept whole, and its times saved."""
        flight = self.flight_dir
        if not flight:
            messagebox.showinfo(APP_NAME, "Choose a flight folder on Monitoring "
                                          "first — the phone log is saved into it.")
            return
        downloads = Path.home() / "Downloads"
        p = filedialog.askopenfilename(
            title="Import phone log",
            initialdir=str(downloads if downloads.is_dir() else flight),
            filetypes=[("Phone log", "*.json")])
        if not p:
            return
        try:
            phone = phonelog.read(p)
        except phonelog.PhoneLogError as ex:
            messagebox.showerror(APP_NAME, str(ex))
            return

        # Said before anything is replaced: a wrong day's log has perfectly
        # plausible times in it, and nothing later would notice.
        asks = []
        _, folder_date = _guess_from_path(flight)
        if folder_date and phone.dates != [folder_date]:
            asks.append(f"The phone log is for {', '.join(phone.dates)}, but "
                        f"this flight folder is dated {folder_date}.")
        there = [t for s in self._plan().sites for t in s.transects
                 if t.start_tc or t.end_tc]
        if there or plan_path(flight).is_file():
            asks.append("This replaces the transects already entered or saved "
                        "for this flight.")
        if asks and not messagebox.askyesno(
                APP_NAME, "\n\n".join(asks) + "\n\nImport "
                + ", ".join(phone.transects) + "?", icon="warning", default="no"):
            return

        try:
            kept = phonelog.keep(phone.raw, flight)
            self._apply_plan(phone.plan)
            self._log(f"Imported {Path(p).name}; the original is kept as "
                      f"{kept.name}")
            for note in phone.notes:
                self._log(f"Phone log: {note}")
            if not phone.problems:
                self._save_plan()
                return
        except Exception as ex:
            messagebox.showerror(APP_NAME, f"Could not import: {ex}")
            return
        self.status.configure(text="Phone log imported, not saved: it needs fixing.")
        messagebox.showwarning(
            APP_NAME,
            "The phone log is in, but these need fixing before the times can "
            "be used:\n\n• " + "\n• ".join(phone.problems[:10])
            + "\n\nFix them on the Transects tab, then press Save.")

    # ------------------------------------------------------------------

    def before_close(self) -> bool:
        """Close the recorder properly, with the window still running.

        Closing a flight reads every parameter off the vehicle, which can take
        a minute and a half against one that has stopped answering. That used
        to happen inside this callback, and the window froze -- "not
        responding" -- until it was done or somebody ended the program. Now
        the recorder closes on its own thread, the window shows how it is
        going, and it closes when the recorder is finished.
        """
        # The simulator first: what is closed below is the real program.
        if self.simulating:
            try:
                self.simulator.disengage("the program is closing")
            except Exception:
                diagnostics.log_exception("stopping the simulator", *sys.exc_info(),
                                          level=logging.WARNING)
        # The Navigation collector, the tile fetcher and the navigation log
        # first, and unconditionally: they are cheap to stop, none of them can
        # block, and doing it here means they are stopped even on the paths
        # below that return False and come back round again. Stopping twice is
        # harmless; leaving a collector polling a vehicle after the window has
        # gone is not.
        nav = self.pages.get("navigation")
        if nav is not None and not getattr(self, "_nav_stopped", False):
            self._nav_stopped = True
            try:
                nav.shutdown()
            except Exception:
                diagnostics.log_exception("stopping Navigation", *sys.exc_info(),
                                          level=logging.WARNING)
        # The DVL capture too, on its own thread: it only has to close files
        # and join its readers, and it can do that while the flight closes.
        self._begin_dvl_shutdown()
        # The UGPS reader: one thread, five files, closed the same way.
        if self.ugps is not None and not getattr(self, "_ugps_stopped", False):
            self._ugps_stopped = True
            ugps = self.ugps
            threading.Thread(target=lambda: ugps.shutdown(wait=4.0), daemon=True,
                             name="ugps-close").start()

        rec = self.recorder
        waiting = self._close_request
        if waiting is not None and not waiting.is_set():
            if messagebox.askyesno(
                APP_NAME,
                f"Still closing the recorder: {rec.status.line()}\n\n"
                f"Close now without waiting? Rows already written are on the "
                f"disk, but this flight's record may be missing or "
                f"incomplete.", icon="warning", default="no"):
                log.warning("window closed by the operator before the recorder "
                            "finished closing: %s", rec.status.line())
                self.close_now()
            return False
        if rec is None:
            self._close_after_dvl()
            return False
        if rec.status.state in ("starting", "recording", "closing"):
            if not messagebox.askyesno(
                APP_NAME,
                f"{rec.status.flight_id} is still being recorded.\n\n"
                f"Quitting will close it out — the parameters, versions and "
                f"deltas will be written now rather than when the ROV "
                f"disarms.\n\nQuit anyway?"
            ):
                return False
        self._close_request = rec.request("close")
        self._close_began = time.monotonic()
        self._close_asked_at = 0.0
        self._log("Closing the recorder before the window closes…")
        self._await_close()
        return False

    #: How long the window waits on the recorder before asking whether to
    #: stop waiting. Longer than a closing snapshot that gets no answer.
    CLOSE_ASK_AFTER_S = 150.0

    def _await_close(self) -> None:
        req, rec = self._close_request, self.recorder
        if req is None or self._closing:
            return
        waited = time.monotonic() - self._close_began
        if req.is_set():
            st = rec.status
            if req.result is True:
                log.info("recorder closed cleanly in %.1f s; closing the window",
                         waited)
                self._close_after_dvl()
                return
            detail = st.degraded or st.problem or st.outcome or st.line()
            log.warning("recorder did not close cleanly after %.1f s: %s",
                        waited, detail)
            messagebox.showwarning(
                APP_NAME,
                f"The recorder did not finish closing cleanly:\n\n{detail}\n\n"
                f"Rows already written are on the disk. Check the flight's "
                f"logs folder; the diagnostics log has the details.")
            self.close_now()
            return
        self.status.configure(text=f"Closing: {rec.status.line()} "
                                   f"({waited:.0f} s)")
        if waited > self.CLOSE_ASK_AFTER_S and (
                time.monotonic() - self._close_asked_at > self.CLOSE_ASK_AFTER_S):
            self._close_asked_at = time.monotonic()
            if messagebox.askyesno(
                APP_NAME,
                f"The recorder has been closing for {waited:.0f} s and has not "
                f"finished: {rec.status.line()}\n\nClose the window anyway? "
                f"Rows already written are on the disk, but this flight's "
                f"record may be missing or incomplete.",
                icon="warning", default="no"):
                log.warning("window closed after waiting %.0f s for the "
                            "recorder: %s", waited, rec.status.line())
                self.close_now()
                return
        self.after(200, self._await_close)

    #: How long closing the window waits for the DVL capture to close its
    #: files. Longer than its own stop timeout, so a clean stop is seen.
    DVL_CLOSE_WAIT_S = 12.0

    def _begin_dvl_shutdown(self) -> None:
        if self.dvl is None or self._dvl_closing is not None:
            return
        done = threading.Event()
        self._dvl_closing = done
        self._dvl_close_began = time.monotonic()
        dvl = self.dvl

        def run() -> None:
            try:
                if not dvl.shutdown():
                    log.warning("the DVL capture did not stop cleanly: %s",
                                dvl.stuck or "timed out")
            except Exception:
                diagnostics.log_exception("closing the DVL capture", *sys.exc_info())
            finally:
                done.set()

        threading.Thread(target=run, daemon=True, name="dvl-close").start()

    def _close_after_dvl(self) -> None:
        """Close the window once the DVL capture has closed its files.

        Waits on the window's own loop, so it keeps redrawing, and gives up
        after `DVL_CLOSE_WAIT_S`: its files are flushed every second, so the
        most a capture that will not stop can lose is the last of that.
        """
        done = self._dvl_closing
        if (done is None or done.is_set()
                or time.monotonic() - self._dvl_close_began > self.DVL_CLOSE_WAIT_S):
            if done is not None and not done.is_set():
                log.warning("window closed before the DVL capture finished closing")
            self.close_now()
            return
        self.status.configure(text="Closing the DVL capture…")
        self.after(150, self._close_after_dvl)


def _guess_from_path(p: Path | None) -> tuple[str, str]:
    """Infer project and date from a path like .../HSIL/2025/2025_09_27_Shaw_Island."""
    if p is None:
        return "", ""
    m = re.match(r"(\d{4})[_-](\d{2})[_-](\d{2})", p.name)
    date_s = f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else ""
    project = ""
    for parent in list(p.parents)[:3]:
        if parent.name.lower() == "flights":
            break
        if not re.fullmatch(r"\d{4}", parent.name):
            project = parent.name
    return project, date_s


def main() -> None:
    # First, so that anything that goes wrong from here on leaves a record.
    diagnostics.setup()
    ctk.set_default_color_theme("blue")
    try:
        app = App()
        app.mainloop()
    except BaseException:
        diagnostics.log_exception("the window", *sys.exc_info(),
                                  level=logging.CRITICAL)
        raise
    finally:
        log.info("---- %s exited ----", APP_NAME)


if __name__ == "__main__":
    main()
