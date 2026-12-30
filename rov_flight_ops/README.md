# ROV Flight Operations

> **"ROV Flight Operations" is a temporary working title** and will likely
> change. The folder name, `rov_flight_ops`, is the settled one.

Everything to do with the ROV itself and what it recorded: connecting to the
vehicle, watching the laptop and the tether while it flies, recording each
flight, typing and checking the transect times, and pulling logs off the Pi —
or clearing them off it.

It is one of two programs that replaced UTC (Underwater Telemetry Compositing),
the earlier all-in-one program, which has been retired from this repository:

| program | folder | what it does |
|---|---|---|
| **ROV Flight Operations** *(working title)* | `rov_flight_ops/` | the vehicle, monitoring, logs, flight reports |
| **ROV Imagery Processing** *(working title)* | `rov_imagery_processing/` | photos and video |

The two programs are **self-contained in their code**. Neither imports
anything from the other: where both need the same file (the
theme, the survey plan, the telemetry reader…) each folder has its own copy.
Each has its own launcher and its own Python environment, so updating one can
never break another. Two things are deliberately *not* separate:

* the **transect extractor** in `../mcap_to_csv`, which makes the 1 Hz
  transect CSVs after a download on *BlueOS logs* and which the launcher
  installs from the repository, and
* the **telemetry cache** in `%LOCALAPPDATA%\utc_cache`, shared on purpose (see
  [Settings and cache](#settings-and-cache)).

Because the copies can drift, a fix to shared logic has to be made in both
folders. `gui/gradients.py`, `mcap_extract.py` and `diagnostics.py` are
currently identical in both. `gui/shell.py`, `widgets.py` and `theme.py` were
too, until November 2026, when this program's copies were reworked for the
field laptops' screens and speed (see
[Changes for the field laptops' screens](#changes-for-the-field-laptops-screens-november-2026));
ROV Imagery Processing has not had that work yet.

---

## Running it

**Set it up once**, then start it from the desktop like anything else.

1. Install **Python 3.10 or newer**, with tcl/tk. Nothing else is needed.
2. Double-click **`run_rov_flight_ops.bat`** once and let it finish. It builds
   a private Python environment in
   `%LOCALAPPDATA%\CCR_ROV\rov_flight_ops\venv` and installs what the program
   needs — a few minutes, and it needs the internet that once.
3. Double-click **`Create Desktop Shortcut.bat`**. That puts
   **ROV Flight Operations** on the desktop, with the ROV icon.

After that, start it from the desktop shortcut. Steps 1 and 2 have to happen
first: the shortcut starts the program, it does not install it. (If you make
the shortcut before installing, the first click will do the install and show
you a window while it does.)

The shortcut needs **no administrator rights**, and it works out where the
repository is from its own location — so a checkout under Dropbox, OneDrive or
anywhere else with spaces in the path is fine, and nothing is written down that
can go stale. **If you move or rename the repository, run
`Create Desktop Shortcut.bat` again**: it replaces the shortcut it made last
time rather than adding a second one, so running it twice is the same as
running it once.

The shortcut points at `launch_rov_flight_ops.vbs`, which is what keeps a
command prompt off the taskbar for the rest of the day. What that gains in
tidiness it must not lose in diagnosability, so:

| | |
| --- | --- |
| **normal start** | no console. Everything the launcher prints goes to `%LOCALAPPDATA%\CCR_ROV\rov_flight_ops\launch.log`. |
| **first start, or a rebuild** | shown in a window, because it takes minutes and is worth watching. |
| **a start that fails** | a message naming `launch.log`, and an offer to start again with the window visible so the error can be read. |
| **debugging** | `run_rov_flight_ops.bat --console` runs with the console Python and leaves the window open, whatever happens. |

Anything that goes wrong once the window is up is in the diagnostics log
either way — see [Diagnostics](#diagnostics-and-reporting-a-problem).

*BlueOS logs* also uses the transect extractor in `../mcap_to_csv`, for the
1 Hz transect CSVs; the launcher installs it, and stops with an error if that
install fails rather than leaving a program that cannot extract transects.

The launcher installs the dependency versions in **`constraints.txt`** — the set
this was last tested with — so a new laptop does not get whatever is newest that
day. Startup never upgrades anything. If an environment is ever broken, run
`run_rov_flight_ops.bat --repair` to reinstall into it.

The desktop icon is drawn by **`assets/make_rov_icon.py`** and lives in
`assets/rov_flight_ops.ico`. It is an original drawing of *our* vehicle seen
head on — the red enclosures either side of the center tube, the red tape
across the float blocks, the camera dome, and the two lights pointing down and
lit. It carries eight sizes from 16 to 256 pixels, and **each size is drawn
rather than scaled down from one bitmap**: at 16 px the icon is about ten
usable pixels of vehicle, and anything reduced to that from a detailed drawing
is a smear. Below 32 px it becomes a different, simpler drawing of the same
vehicle — one dark body, two red bars, two red blocks, the dome, two lights.

The script writes **seven options** to `assets/icon_options/`, with preview
sheets showing each at every size on a light, mid and dark desktop
(`1_at_256px.png`, `2_small_on_*.png`). To change which one the shortcut uses:

```bash
python assets/make_rov_icon.py --pick clean
```

then run `Create Desktop Shortcut.bat` again to pick up the new icon (Windows
caches icons per shortcut).

| option | |
|---|---|
| `faithful` | every part, including the thrusters |
| **`bold`** | the same with a keyline round each part — **this is the one in use** |
| `clean` | no thrusters; the calmest of the plain ones |
| `minimal` | the small drawing used at every size, so 256 and 16 are the same picture |
| `badge_blue`, `badge_teal` | on a rounded plate, which guarantees contrast on any wallpaper |
| `no_beams` | lights off, if the glow ever reads as a fault |

The keyline is what `bold` is for: flat fills that touch each other blur into
one shape when the icon is reduced, and a dark line between them survives the
reduction and holds the parts apart.

**`run_netcheck.bat`** is the stand-alone topside network check (which adapter
carries the tether, whether it is a bridge, whether Windows may power it down).
Run it once with the tether connected, before a dive.

From a terminal: `python -m rov_flight_ops` (in the environment above).

---

## The window

* **It fits the screen it opens on.** The window opens at a size the screen
  can hold, and **maximized on a small screen** — the field laptops' 1920 × 1080
  panels run at 150 %, which leaves 1280 × 672 logical pixels above the
  taskbar. Whether it was last closed maximized is remembered. On a screen
  like that it also lays itself out **compact**: the same type sizes for
  everything you read, but less padding, headings a step smaller, card
  subtitles beside their titles, and a tab row and footer one line each. A
  roomier screen gets the original, *comfortable* layout. `ui_density` in
  `settings.json` (`auto`, `compact` or `comfortable`) overrides the choice.
* **Tabs across the top** are the navigation, numbered in the order a survey
  day uses them. There is no chapter rail any more — its width goes back to the
  work.
* **The title banner folds away.** The **▲** button to the right of the
  *Dark mode* switch hides the logo, title and attribution; the gradient bar,
  the switch and the button stay and rise to the top of the window, with the
  program's name at the left when there is room for it. **▼** brings the
  banner back. On a compact screen it starts folded — open, it took a fifth of
  the field laptop's height — and after that it opens the way it was left.
* **The banner carries the three software versions** — BlueOS, ArduSub and
  Cockpit — read off the vehicle once a minute while it is connected. Open,
  they are a column beside the title; folded, a row to the left of the lamps.
  A version already read is not erased when the tether drops: the tether comes
  and goes all day and the vehicle has not changed underneath it. A dash means
  nobody has been able to read it yet. Cockpit is normally flown from the
  topside laptop rather than served off the vehicle, so it is looked for on
  this machine when the vehicle has nothing to say about it.
* **Two lamps**, *Vehicle connected* and *Logging*. Open, they sit under
  Diagnostics and the appearance switch; folded, they are in the same row. Each
  has three states rather than two, because there genuinely are three:
  **gray ○** nothing, **green ○** on and waiting, **green ●** happening now.
  *Logging* is a ring while the recorder is watching for the ROV to arm and a
  filled dot once it is writing rows — which is the difference between two
  transects and a recorder that has stopped. *Vehicle connected* goes out when
  the vehicle stops answering, which `armed` alone can never show: that holds
  its last value, so a vehicle unplugged after a disarm reads "disarmed"
  forever.
* **Output boxes start one line tall and are dragged open.** The shared log at
  the foot of the window has a handle on its top edge; every section with a
  report box has a handle on its bottom edge. Drag to resize; double-click the
  handle to jump between one line and a comfortable height. They never shrink
  below one line, and the status line under the log is never inside the part
  that shrinks. That line is the footer's one row: what the program is doing,
  a progress bar while a job runs, the recorder's state, and **Stop**.
* **Sections that sit side by side are divided by draggable handles.** On
  Navigation: the map against the right-hand column, readiness against the
  survey plan, and the plan's feature list against its inspector. On
  Monitoring, Parameters, DVL and BlueOS logs: between the two columns.
  Double-click a handle to put it back. Where each was left is kept in
  `settings.json`, so a laptop opens laid out the way it was last used. No
  section can be dragged narrower than its widest row of buttons, so nothing
  is cut off; the map stops at its own tool bar. Stacked sections have no
  divider — a scrolling tab's sections are as tall as their content, and the
  report boxes inside them have their own handles.
* **Small sections sit side by side** where they are short enough to.
* **The recorder's state is on every tab**, on the footer's row beside
  **Stop**: *Watching 192.168.2.2 for arming*, *● Recording … · rows · host*,
  or a warning in words if recording has failed — so a failure is not waiting
  to be noticed on the Monitoring tab while someone is downloading logs. (It
  used to be at the end of the tab row, where on the field laptop it ran into
  the tabs.)
* **The ROV flight simulator** is the switch left of *Diagnostics*, open or
  folded. See [below](#the-rov-flight-simulator).

### The ROV flight simulator

Turns the whole program into a simulated flight, for learning it without a
vehicle and for seeing what failures look like before they happen. It **only
starts with no vehicle connected** — it asks the vehicle's address first — and
**switches itself off if one answers** while it runs. Engaged, the switch is lit
in purple; everything else, lamps included, looks as it would on a real flight.

* **Monitoring**: a flight recording, ten minutes already charted, every Live
  monitoring reading simulated from L342-D's own logs (readings L342-D cannot
  publish are simulated too, and marked *◇ simulated*), and the go / no-go
  board judging the simulated vehicle.
* **Parameters**: the simulated vehicle is Nereo's reference file with four
  parameters changed on purpose — two key ones, two others — and the ones the
  autopilot rewrites by itself, so both lists have something in them. *Set to
  reference* is refused: the simulator sends nothing anywhere.
* **Navigation**: the vehicle flying four lanes in the slip between Piers 59
  and 60, read through the program's own collector, guidance following the
  lane it is on, the UGPS receiver row live.
* **DVL**: a simulated A50, calibrated from the 15 October 2026 dive, read
  through the program's own capture as a live view.
* **Transects** has the lanes flown as transects and draws their dive
  profile; **BlueOS logs** lists a simulated Pi (downloads are described, not
  made; deleting is refused because the simulated ROV is armed).
* **Flight summary** and **Analyze transects** are on the shelf (see
  [SHELF.md](SHELF.md)); brought back, they read recordings already on disk
  and are not simulated, and each says so.

**Faults.** Every 45 s: 30 s with one thing wrong on each live tab — and one
reading in every Monitoring group — then 15 s all green, then the next. The
banner counts down; **Show what's wrong** names the fault for the tab (and
group) on screen and writes what it is, how it shows and what to do about it
to the log. Forty-seven faults in all, from a thermally throttled laptop to a
dead DVL beam, a wet leak sensor and the Pi Ethernet outages of 15 October 2026:
[specifications/simulator.md](specifications/simulator.md).

**Nothing is written anywhere real.** While it runs, the flight folder is the
simulator's own (`%LOCALAPPDATA%\CCR_ROV\rov_flight_ops\simulator\flights\…`,
emptied each time it starts) and *Browse…* is refused; nothing reaches a
vehicle. Switching it off puts back the flight folder, the recorder (which kept
watching underneath), the transects, the survey plan and the banner's versions.

---

## What changed in late November 2026

From a day of trial and error on the field laptop with the BlueOS 1.4 vehicle:

* **tlogs are read wherever mcaps were.** BlueOS 1.5 records mcaps; the team
  stepped back to 1.4, whose MAVLink router writes `.tlog` files instead. The
  transect preview, the flight report and the 1 Hz transect CSVs now read
  either, and the `.BIN` logs — which are always there — are the backup and
  the check. See [What the vehicle records](#what-the-vehicle-records-mcap-or-tlog).
* **Monitoring says what the vehicle will record** — its BlueOS version, mcap
  or tlog, and whether the MAVLink router is one that writes tlogs — and can
  switch the router, disarmed only.
* **Logging profiles**: *Standard* while the vehicle works, *Intensive* to
  chase a fault ([below](#logging-standard-or-intensive)).
* **Logs are filed in subfolders**: `logs/laptop/`, `logs/network/`,
  `logs/navigation/`, beside the existing `dvl/` and `ugps/`.
* **Navigation**: the flight numbers are the heads-up display at the top right,
  the UGPS receivers under them, navigation readiness below.
* **Parameters**: each table's columns are headed *ROV (live)* and *GitHub
  reference*.
* **BlueOS logs**: C3 imagery can be filed by transect as it downloads; the 1 Hz
  transect CSVs are made and the flight report built and opened once the
  download is done — before the vehicle is switched off.
* **On the shelf** ([SHELF.md](SHELF.md)): the Survey plan, the Flight summary
  tab and the Analyze transects tab — kept, tested, and one settings line from
  coming back.

### What the vehicle records: mcap or tlog

| BlueOS | records | where on the Pi | needs |
|---|---|---|---|
| 1.5 | an **mcap** per armed period, with video | `/usr/blueos/userdata/recorder` | its recorder |
| 1.4 and earlier | a **tlog** per power-up, no video | `/ardupilot_logs/logs` | the **MAVLinkRouter** router (MAVProxy also writes tlogs). MAVLink-Server and MAVP2P write none; from 1.4.8 the router's *tlog mode* must not be off |
| any | the autopilot's **.BIN** dataflash logs | `/ardupilot_logs/firmware/logs` | nothing: the autopilot writes them itself |

BlueOS keeps the router setting across a change of release, so a vehicle
stepped back from 1.5 (commonly on MAVLink-Server) to 1.4 records **nothing**
until the router is changed. The first line of *System at a glance* catches
that (below), and the BlueOS logs tab ticks mcap or tlog to match the vehicle.

A tlog runs from power-up to power-down through every arming, where an mcap is
one armed period; the flight report cuts each tlog into its armed periods, so
its disarm analysis reads the same either way. A tlog that ends while still
armed — the vehicle lost power, or it was copied while still being written — is
reported as not closed, as an mcap the vehicle never closed is.

---

## 1  Monitoring

Where the operator sits *before* a flight — what is connected, the flight
folder, the path to the vehicle, and the laptop and tether while they work.
During the flight itself, see [3 Navigation](#3--navigation).

### 1. System at a glance

**First line: what this flight will be recorded as.** Read from the vehicle
every 30 s before a flight (every two minutes during one): its BlueOS version,
whether that release records mcaps or tlogs, the MAVLink router (and its tlog
mode where BlueOS has one), and the newest recording of that kind with whether
it is still growing — *Recording: BlueOS 1.4.6 → records tlogs · router
MAVLinkRouter · newest 00044-….tlog, growing*. When a 1.4 vehicle's router
writes no tlogs the line turns red and a **Switch to MAVLinkRouter** button
appears: it asks first, refuses unless a *current* heartbeat confirms the ROV
is disarmed, posts BlueOS's own *preferred router* setting (what its MAVLink
page does), and reads the router back. MAVLink drops for a few seconds while the
router restarts; Cockpit and QGC reconnect on their own. It is the third module
allowed to send the vehicle anything but a GET (`recordingsetup.py`), and the
test that holds that list names it.

Then every part that has to work, one line each in two columns, judged from what
the program already reads: the vehicle link, the Navigator, the depth sensor,
the EKF, the DVL, the topside GNSS compass, the UGPS G2 box, its four antenna
receivers (a mark for each), the U1 locator, the leak sensors, the tether, the topside
laptop and the recording. ● working, ▲ check (working, not as it should),
✖ not working, ○ not heard from yet. One line above them says the worst of
them and names it, beside the busbar's volts, amps and watts — all in the
tab's ordinary type: Live monitoring is what this tab is for, so this stays a
few lines tall.

The board starts the readers it judges — the Navigation tab's collector, the
DVL view and the G2 reader — the first time it is on screen. Each is read-only
and would start anyway when its own tab was opened. A wet leak sensor is read
from ArduSub's own *Leak Detected* text.

### 2. Flight

Three lines, one per thing done here; **every message goes to the log at the
foot of the window**, so the tab has no report boxes of its own.

**Folder** — choose it **first**, before the dive, even before the ROV is
connected. The flight recorder, the network checks, the transect plan, and
every download from the Pi are filed inside it. Choosing it also starts
watching for the ROV to arm (one small read every two seconds; nothing is
recorded until it arms), and the log says what is already in it.

**Vehicle** holds the **vehicle address** — the one place it is
typed. Blank means the tether address, `192.168.2.2`. It is **committed** when
you press Enter or leave the box (and before any button reads it), and then
applies everywhere at once: the recorder's watcher, the BlueOS logs tab and the
preview. A listing from the old address is cleared. If a flight is being
recorded when the address changes, that flight keeps its vehicle and the new
address applies as soon as it closes. *Check the network*, *Measure the link*
and *Save* are the pre-dive topside checks; their reports go to the log.

**Recording** starts itself when the ROV arms and closes when it has been
disarmed for 90 seconds, so a surface interval does not split one dive into
several files. *Record now* starts one by hand (a bench test, or a vehicle
whose arm state cannot be read). Everything lands in the flight folder's
`logs/`. Beside the buttons, one line: rows written, minutes, and how long ago
rows last reached the disk — or *NOT WRITING*. Specifically:

* **Flight IDs are to the second** (`2026-09-16_104512`), with a suffix if one
  would ever repeat, and every flight file is created exclusively — a second
  recording can never overwrite the first.
* **A failed write is shown as a failure.** If rows stop reaching the CSV (a
  full or removed drive), the status reads *RECORDING FAILED* with the reason
  and the number of rows lost, on this tab and on every tab's status line. The
  recorder keeps trying; if the disk recovers, the alarm clears and the flight
  record notes how many rows were lost. Rows are synced to disk every 10 s.
* **A flight keeps its folder.** Choosing a different flight folder while a
  flight is being recorded asks first; the open flight finishes in its own
  folder and only the next one goes to the new folder.
* **The buttons do not wait on the recorder.** *Start monitoring*, *Record now* and
  *Stop* hand the work to the recorder's own thread and return at once; the
  button reads *Starting monitoring…* or *Closing…* and is grayed out until it
  is done, so a second press cannot queue the opposite. Closing a flight reads
  every parameter off the vehicle; against a vehicle that is not answering that
  read is given **90 seconds** and then abandoned, and the flight record says
  so. The status also shows when rows were last **synced** to disk (written is
  not the same as on the drive).
* **A worker that does not stop is reported, not assumed stopped.** If the
  sampler or the network trace is still stuck inside a read when a flight
  closes, its files are closed by it when the read returns, and the Monitoring
  card and every tab's status line say *a recorder worker is stuck*. A new
  flight still records normally — it has its own workers and files — but
  restart the program when convenient.

### 3. Live monitoring

One group of readings at a time, each in its own box on its own scale, drawn
while a flight records. Every strip has its unit beside the axis on the right
— counts too (*packets*, *processes*, *requests*…), bytes in KiB/MiB/GiB,
uptime in minutes or hours, and *state* for the true/false ones. Under each
reading's name is the **rate it is meant to be refreshed at** — a target: the
rate actually achieved for the row is measured and shown in section 3. The row is written once a second, but some readings are
taken on a slower cadence and held between reads — a strip that steps every five
seconds is doing exactly what it should. A vehicle-side tether reading that has
not been refreshed for three of its polls is shown as unknown rather than held
forward:

| reading | target |
|---|---|
| everything not listed below (CPU, memory, GPU, storage, network rates, ping, Cockpit, carriers…) | **1 Hz** |
| `rov_armed`, `rov_reachable`, `rov_http_ms` | 0.5 Hz (every 2 s) |
| `pi_soc_temp_c`, `pi_eth_rx_bytes`, `pi_eth_rx_errors`, `tether_link_mbps` | 0.2 Hz (every 5 s) |
| `battery_discharge_w`, `ethernet_connected`, `ethernet_link_speed_mbps` | 0.2 Hz (every 5 s) |
| `rov_arp_ok` | 0.1 Hz (every 10 s) |

**The network trace:** while a flight records, the tether is also traced —
adapter counters (`logs/network/network_fast_*.csv`) and pings with their
status codes (`logs/network/network_pings_*.csv`) — at 1 Hz each under
*Standard* logging, 10 Hz and 5 Hz under *Intensive*. Those are written for
reading afterwards and are not drawn live.

### Logging: Standard or Intensive

The **Logging** line of the *Flight* card. Most of what this program records
was built to find specific faults — the DVL "drops", the Pi's Ethernet outages,
video that reached the laptop but not Cockpit. Logging all of it on every
flight cost disk (a 1.7-hour test on 24 November wrote 532 MB of DVL capture,
390 MB of it echo snapshots), the tether and the DVL (five echo and five
spectrum requests a second), the Pi (status polls every two seconds) and the
laptop. **Standard** (the default) keeps everything a flight's record and its
report rest on, cheaply; **Intensive** is every recorder at full rate, as it
was before.

| what | Standard | Intensive |
|---|---|---|
| laptop monitor (Live monitoring), flight record, report | 1 Hz, yes | 1 Hz, yes |
| network: pings / adapter counters | 1 Hz / 1 Hz | 5 Hz / 10 Hz |
| DVL: every velocity and dead-reckoning report, as CSV | yes | yes |
| DVL: byte-exact TCP stream and its index | no | yes |
| DVL: the web GUI's stream (orientation 10 Hz) | no | yes |
| DVL: echo and spectrum snapshots | off | 5 a second (the DVL tab's choice) |
| DVL: status / extension polls; raw HTTP replies | 10 s; no | 2 s; yes |
| UGPS: each receiver, filtered / raw acoustic and HTTP | 1 Hz / no | 4 Hz / yes |
| Pi load / video streams polled during a flight | 15 s / 2 min | 5 s / 30 s |
| Navigation's parameter re-read (a ranged GET on the tether) | 10 min | 2 min |

The DVL and UGPS captures switch at once — each closes its files and opens a
new capture under the new profile, so a capture's record names one profile.
The flight recorder and network trace switch at the next flight, so one flight
is never logged at two rates; its record notes the profile. The whole table is
in `logprofile.py`.

The chart windows are 2, 10 and 30 minutes; the history kept for drawing now
covers the full 30.

**Each reading is coloured by how it compares with a healthy flight:**
● green *normal*, ▲ amber *unusual*, ✖ red *bad*. The line takes the colour
sample by sample, a stripe down the strip's left edge and the word under the
current value say where it is now, and dashed lines mark the thresholds when
the data comes near them. The thresholds are printed under each reading's
name; point at the name for the reason. *Normal* was measured from the 27
laptop-monitor logs of September–October 2026; *unusual* and *bad* come from
the hardware's documented limits. Every band, how it is judged and how often
real flights were normal: [specifications/monitoring_bands.md](specifications/monitoring_bands.md).

The strips are drawn at the display's scale, with a value axis on each and one
time axis along the foot. (They used to be drawn unscaled, which on a 250 %
screen made them two-fifths of their size and the axis text unreadable.)

---

## 2  Parameters

The vehicle's ArduSub parameters against its reference file,
[`vehicle_parameters/nereo.params`](vehicle_parameters/README.md). The values
are the ones the Navigation collector reads from the head of the autopilot's
dataflash log, so filling the tab sends the vehicle nothing.

1. **Key parameters**, in groups — the EKF's sources, the DVL, GPS (the UGPS),
   the origin, depth and Surftrak, failsafes, lights (each light channel,
   wherever it is wired, and its step per press: (MAX − MIN) / JS_LIGHTS_STEPS)
   and pilot gain (with its step per press, as ArduSub works it out) — each with
   the vehicle's value, the file's, and whether they agree. Enumerations read as
   words (*3 EKF3*, *6 ExternalNav*). A few values are flagged whatever the file
   says: a fresh-water `BARO_SPEC_GRAV` (Puget Sound reads about 2.4 % deep on
   it), the leak failsafe off, logging while disarmed. The verdict at the top
   counts what differs.
2. **Other differences** — everything else that is not as the file has it;
   empty when the rest matches. Parameters on one side only are listed apart.
   Not compared at all, because the autopilot or Cockpit rewrites them by
   itself flight after flight: `STAT_*`, `BARO*_GND_PRESS`, `COMPASS_DEC` and
   the GCS stream rates `SR0_*` — the only ones that moved on their own across
   the 24 flights of 14 September – 15 October 2026. The origin (`ORIGIN_*`,
   `AHRS_ORIG_*`) is shown but belongs to the site, so it is never offered for
   setting from the file.
3. **Navigation profile** — the profile check that used to be in the
   Navigation details drawer: each requirement, what the vehicle has, what the
   profile wants and why.
4. **Origin** and 5. **Message health**, likewise moved here from the drawer.

**Set to reference** — per row, or all of a section at once — writes the
file's value with a PARAM_SET and reads it back, and **only with the ROV
disarmed**: the arming state is checked before the confirmation and again
before every write, and writing stops if it arms. A confirmed value is shown
at once (the dataflash log only catches up on the next flight). *Save the
vehicle's* writes the parameters as they are now into the flight folder's
`logs/`, in the reference file's own format, so the two can be diffed.

---

## 3  Navigation

Where the survey is flown: a live map, the heads-up display, and the
navigation diagnostics. This is the page the operator sits in front of for
the whole dive — Cockpit is on the monitor above it and has the forward camera,
and on a survey flown 0.8 m off the bottom in low visibility the numbers here
matter more to the pilot than the picture does.

On the map the **ROV is a large black arrow** and the **vessel a bright red
one**, each labelled, with a **black track** for the ROV and a **red track**
for the vessel — both on a white halo, so they read on the water and on the
pier alike. (Outside the brand palette on purpose: they have to be found
instantly.) What a stretch of the ROV's track rested on is in its pattern —
see NAVIGATION.md.

**The heads-up display heads the right-hand column**: plain numbers big
enough to read at a glance, in two rows — **altitude** above the bottom with
Surftrak's setpoint under it (*no lock* when the DVL has lost the bottom),
**depth**, **forward** speed along the heading and the pilot's **gain**; then
**TC-25**, the time
the transects are written in; and **volts, amps, watts**. A stale value is
drawn muted; a missing one is a dash, never a zero.

**TC-25** is computed exactly as the GoPro Labs precision-time page computes
it (https://gopro.github.io/labs/control/precisiontime/): that page does not
fetch the time from the internet — it shows *this laptop's own clock*, local
time, as `HH:MM:SS:FF` at 25 frames a second, and its QR code sets the GoPro
to that clock. So the number here matches the page, offline or not. With the
internet, the program also checks the laptop's clock against a time server
every ten minutes and says under the time how far off it is (red past one
second) — the TC-25 itself is never corrected, because the cameras were set
from the uncorrected clock. Sync Windows' clock before syncing the cameras if
it is far out. The old gauges stay in `gui/navgauges.py`, drawn by nothing.

**Its own guide is [NAVIGATION.md](NAVIGATION.md)**, which covers the origin,
the profiles, the map, the survey plan, waypoints, energy, every measurement's
source, the compatibility matrix and a bench checklist. In outline:

* a **map** with the ROV's track, the vessel when there is one, waypoints and
  the origin. **The Pier 59 basemap ships in the repository** — two MBTiles
  layers, about 600 KiB, covering 200 m around the site, so a laptop that has
  only ever pulled from Git has a chart of the pier with no network at all.
  Past a layer's top zoom the view is enlarged rather than blanked, and says
  so; with no tiles at all it falls back to a meter grid rather than to
  nothing;
* *(on the shelf — [SHELF.md](SHELF.md))* an **interactive survey plan**:
  measured lines and polylines, rotated rectangles, survey grids, circles and
  polygons in meters, with undo, snapping and GeoJSON export, and **live
  guidance** along a selected line or lane. Shelved, its card, the drawing tools
  and the strip's guidance cell are not shown;
* a **navigation readiness** panel whose sensor matrix answers four separate
  questions per source — *configured*, *receiving*, *valid* and **fused** —
  because a source can be the first three and not the fourth, which is exactly
  the state that cost this program a day of coordinates on 18 September 2026.
  The fourth column shows `?` rather than guessing, since ArduPilot publishes
  aiding mode rather than per-instance fusion;
* **navigation profiles** (DVL dead reckoning, acoustic + DVL) with parameter
  validation that explains *why* each requirement exists (in full on
  [2 Parameters](#2--parameters), with message health and the origin), and a
  deliberate
  review → apply → read-back path that is locked until the operator unlocks it
  and refused while the vehicle is armed;
* **EKF origin** setup, which is what makes a DVL-only dive have coordinates at
  all;
* a **UGPS receivers** row directly under the heads-up display: each of the G2 antenna's four
  receivers' signal-to-noise and noise floor over the last minute, with a
  sparkline, and a line saying whether any receiver stands out from the other
  three (low SNR, noisy, or dropping out). It is read straight from the G2
  topside, so it keeps working when the Pi drops off the tether. The same
  reader logs every receiver into `logs/ugps/` from the moment a flight folder
  is chosen; see [specifications/ugps_log_schema.md](specifications/ugps_log_schema.md).
  The G2's address is `ugps_host` in the settings file (default 192.168.2.94).

Everything it reads is read-only except the profile and origin writes above.
It is the only part of the program that can write to a vehicle besides
`pifiles.py`, and a test enforces that.

---

## 4  DVL

The Water Linked DVL A50, beam by beam — and **everything it sends, written
to the flight folder from the moment one is chosen until the program
closes**, armed or not, into `logs/dvl/`. Built to find out where DVL
messages are being lost: the team sees gaps in the mcaps, Cockpit and QGC,
but not on the DVL's own web page.

**1. DVL** heads the tab with every figure in words, spread across the
width: its address (click it for the DVL's own web page) and a lamp for each
of its three streams, then delivery and stream health four to a line, most
important first, and the capture's events. Under it, side by side and level
with each other, **2. The four beams**, each drawn where it points, and
**3. Echo and spectrum**, one above the other. **4. Live charts** take the
full width beneath, then **5. Water Linked diagnostic log**.

**Its own design documents are in [specifications/](specifications/README.md)**:
what the DVL exposes and what it does not, every file and column, the
guarantees and the tests that hold them, how to diagnose dropped messages
against an mcap, and a bench checklist. In outline:

* **What is captured.** The DVL's TCP JSON stream byte for byte (every
  velocity-and-transducer report, every dead-reckoning report), the web
  GUI's live stream (orientation at 10 Hz, and the three velocity fields the
  TCP stream lacks — including whether periodic cycling is under way), the
  DVL's temperature, warnings, configuration, clock, NTP state and connected
  clients every two seconds, and its two acoustic views — **each beam's echo
  strength against range, and each beam's spectral density** — as snapshots,
  5 a second by default. From the vehicle: the BlueOS DVL extension's status,
  and how many of its MAVLink messages mavlink2rest counted. Each row carries
  the flight the recorder had open.
* **As JSON and as CSV.** The raw stream is kept verbatim and indexed line
  by line; every report is also a CSV row with every field the DVL sent —
  anything this program does not know goes into an `extra_json` column
  rather than being dropped.
* **Where a gap came from.** Every report's own timestamps let a gap be put
  on one side of the link: the DVL made nothing (*quiet*), the DVL made
  reports that never arrived (*missing*), or they arrived late (*stall*).
  Invalid reports — lost bottom lock — are counted separately, because the
  stock BlueOS extension **drops every invalid report**, so from the mcap's
  side an invalid stretch is a gap.
* **Did it reach the autopilot?** what the DVL emitted, beside what
  mavlink2rest counted arriving from the extension, and how many clients are
  connected to the DVL (2 means the extension is; 1 means it is not).
* **Read-only.** It asks the DVL four questions (`get_config`,
  `get_version_info`, `get_time_status`, `get_time_ntp`) and issues GETs; a
  test fails if anything else appears. The one exception is on request:
  **Water Linked's diagnostic log**, which the DVL records for 15 s to 5 min
  for their support team, collected only with the vehicle confirmed disarmed.
* **The DVL's address** comes from the BlueOS DVL extension; *Address…*
  overrides it. Opening the tab with no flight folder shows the DVL live and
  writes nothing.

`python -m rov_flight_ops.dvl.simulator --http 8080` runs a stand-in DVL for
trying the tab without a vehicle: give `127.0.0.1:8080` as the address.

---

## 5  Transects

Straight after the flight, with the vehicle on deck and disarmed.

### 1. Sites and transects

Type the transect times (TC-25, as written on the slate — six digits, the colons
are added for you) and press **Save**. The plan is written into the flight
folder as `surveys.json`; it is what every later step — and ROV Imagery
Processing — reads.

#### Import phone log

If the day was logged on the [field log app](../field_log/README.md), press
**Import phone log…** instead of typing, and pick the file from the phone. Any
file name works. The flight folder has to be chosen first. Then:

* the phone's file is kept, unchanged, as `field_log.json`. It holds the
  positions, notes, pause reasons and checklists, which `surveys.json` does not;
  a second, different export is kept as `field_log_2.json`;
* the times go into the boxes and are saved as `surveys.json`, ready for
  *Transects only* on BlueOS logs;
* if something is incomplete — a transect never ended, a project missing — the
  message says what. The times are loaded but **not saved**: fix them, then press
  **Save**;
* sites with no transects are left out;
* it asks first if the log's date is not the folder's, or if transects are
  already there. It refuses a log whose timezone is not Pacific, because every
  time here is read as Pacific.

**Save** also keeps the phone's file as `field_log.json` if it was copied into
the folder as `surveys.json` by hand.

#### Pauses

Sometimes the vehicle is on transect and something goes wrong — Cockpit
disarms, the video glitches, a minute goes on getting the ROV back where it
was. That minute is inside the transect but was not surveyed, and its imagery
must not be filed as though it were.

**+ Add pause**, beside each transect's *Remove*, adds a start and an end
beside the transect's own times. Add as many as a transect needs. The row then
reads, for example, *10.5 min surveying · 1.5 min paused*.

A pause has to be inside its transect, has to run forwards, and cannot overlap
another; anything else is an error on the row rather than something quietly
clipped, because a pause typed against the wrong transect is the mistake most
worth catching. Times run on the transect's own clock, so a transect through
local midnight carries its pauses with it.

What a pause changes, everywhere:

| | |
| --- | --- |
| **GoPro stills** | a frame taken during a pause matches no transect, so it is handled as off-transect — kept in `off_transect/`, or left behind, by the policy on the import page |
| **GoPro video** | the trimmed 4K source and the telemetry composite skip the paused footage and join across it. The telemetry under the picture skips with it, so the overlay stays on the frame it belongs to |
| **per-transect CSV** | every row is **kept** and marked in the new `Survey_state` column (`transect` / `pause`), so an analysis can filter and a check on the recording still sees an unbroken stretch of telemetry. `Distance` counts only the surveying rows |
| **1 Hz telemetry CSV** | same, in a `survey_state` column |
| **C3 imagery** | **not** affected. It feeds the photogrammetry models, where more coverage is simply more to work with |
| **downloads, and the dive profile** | not affected: which recordings cover a transect is a question about when the flight happened, not about what was surveyed |

A transect with no pauses behaves in every respect exactly as it always did,
and a `surveys.json` written before pauses existed opens unchanged.

### 2. Preview the transects

Draws the dive profile with the transects marked: the gut check that the
transects were flown and recorded where they were written down. **It works
before anything is downloaded.** *Read from*:

* **Automatic** (default) — the flight folder if it has what is needed,
  otherwise the vehicle.
* **Flight folder** — the recordings: mcaps in `logs/mcap` (BlueOS 1.5) or
  tlogs in `logs/tlog` (1.4), or failing those an autopilot log in `logs/BIN`.
* **Vehicle** — the autopilot's own dataflash log (`.BIN`) straight off the Pi.

Why the `.BIN` and not the mcap from the vehicle: the mcaps on the Pi carry
their video inside them — gigabytes — while the depth trace needs a few
megabytes. A `.BIN` has no wall clock on a vehicle without GPS, only time since
boot, so it is **placed by its file modification time** (when it last grew — the
end of the flight). That is close, not exact, and the preview says so when it
has used it. It is only ever used for this preview, never to cut CSVs or imagery.

A `.BIN` copied into a flight folder by hand carries the time it was *copied*,
not recorded (measured on the 2 September flight: hours out), so the flight
folder fallback only reads `logs/BIN`, where this program's downloads put them
with the vehicle's own time preserved.

---

## 6  BlueOS logs

See what is on the Pi, download it into the flight folder, and clear old files
off it.

### 1. Files

Tick the file types, then **Search for files**:

The types are in the order a survey day reaches for them. Until a type is
ticked by hand, the ticks follow the vehicle: **tlog and BIN** on BlueOS 1.4,
**mcap and BIN** on 1.5 (read on Monitoring):

| type | on the vehicle (BlueOS File Browser path) | downloads to |
|---|---|---|
| **mcap** | `/system_root/usr/blueos/userdata/recorder/*.mcap` | `logs/mcap/` |
| **BIN** — the autopilot's dataflash logs | `/ardupilot_logs/firmware/logs/*.BIN` | `logs/BIN/` |
| **C3 imagery** — MarineSitu C3 via Madrona | the folder chosen in Madrona (see below) | `photos/C3/` (left/, right/, center/, calibration) |
| **video** — the forward camera, extracted | `…/recorder/<recording>/*.mp4` | `logs/mcap_video/<recording>/` |
| **tlog** — BlueOS 1.4 and earlier | `/ardupilot_logs/logs/**/*.tlog` | `logs/tlog/` |

**video** is the same stream that is also inside the mcap. It is called just
*video* here because on this page it is a file type to tick, and "mcap video"
read as though it were part of the mcap row above it. Its folder on disk keeps
the name it has always had, so flight folders already filed do not have to
move.

The list shows **totals first** — how many files of each type and how much room
they take, when they were recorded, which transects they cover, and how many are
already in the flight folder. **List individual files** opens the totals up into
the files (C3 imagery opens folder by folder, because it is thousands of files).

**Click to select** a whole type, a folder, or single files; click again to
unselect; Shift-click for a range. Selected rows are highlighted, and the count
and size of the selection is shown under the list. **The selection is the
"manual selection"** the two sections below use.

"Recorded" is judged on content, never on the file name or date — BlueOS
rewrites old recordings when it repairs them:

* **mcap** — start and end from the recording's own summary (a few hundred
  bytes read from the end of the file). A recording the vehicle never closed
  has no summary; its end is **estimated** from its size and marked **≈**.
* **BIN** — its first and last timestamps, placed by its file time.
* **tlog** — its first packet; **C3** — each image's file time.

Times are the vehicle's clock; if it disagrees with the laptop by more than two
minutes the list says so, because *Transects only* matching will be off by the
same amount.

The **In flight folder** column says **verified** only for a file this program
downloaded (every byte arrived and its SHA-256 was recorded, and the copy is
still that size), **same size (unverified)** for a same-size file with no such
record — copied by hand, say — **copied, still recording** for a log the vehicle
has gone on writing since (below), and **DIFFERENT SIZE** when the copy does
not match.

**C3 folder on the Pi.** Madrona saves "underneath the folder you select", so
there is no fixed path. Leave the box blank and the search looks for folders
holding `left/`, `right/` and `center/` under `/system_root/usr/blueos/userdata`,
`/system_root/usr/blueos/extensions` and `/system_root/root`. **Only those exact
folders are listed** — each one's `left/`, `right/`, `center/` and the
calibration file beside them, and nothing else in or near them. Several sessions
are listed separately and keep their own subfolders under `photos/C3/`. Or type
the folder as BlueOS's File Browser shows it: it must be a left/right/center
folder, hold them, or hold sessions that do; a broad folder like `userdata` is
refused rather than walked.

### 2. Download files  ·  3. Clean the Pi

Side by side, and chosen the same way: **File types**, crossed with a **Time
period**.

The two sections offer different periods, because they are used at different
moments. Downloading happens on the boat, straight after surfacing, with the
ROV still powered. Clearing happens at the *start of the next survey day*, once
the last day's files have been checked in the lab.

| Time period | on | what is used |
|---|---|---|
| *This flight* | Download | files whose recorded span falls in the **last stretch of recording on the vehicle**. Within a flight the vehicle may disarm, be re-armed, crash Cockpit, be rebooted or be power-cycled, and each of those starts a new mcap and a new BIN — but none of them takes five minutes. So recordings more than five minutes apart are different flights, and this takes the last group. Worked out from the mcaps and BINs; the C3 imagery and video of that flight come with it |
| *Today* | Download | everything recorded since local midnight |
| *Previous day* | Clean the Pi | the **last day before today that has any files on the vehicle** — not literally yesterday. Survey days are not consecutive, and offering to clear yesterday after a fortnight ashore would pick nothing and look broken |
| *All files* | both | every file of the types ticked |
| *Transects only* | Download | files whose recorded span overlaps a transect (±2 min). Recordings whose end time is only estimated (≈) are left out |
| *Manual selection*, or nothing chosen | both | only the files selected in the list above |

Anything selected in the list above is added to whatever a period chose. The
dated periods say what they worked out — *this flight: 09-16 14:02 to 15:31 —
the last of 2 on the vehicle* — under the panel, **before** the button is
pressed, because a period that landed on the wrong hour would otherwise only be
visible once the files were gone. All of them allow for the vehicle's clock
being out against the laptop's, and say so when it is.

*Transects only* is deliberately **not** offered for Clean the Pi: what is
being cleared is a day's files, not a transect's, and it would leave the
between-transect recordings behind.

The file types work **regardless of what the list above is showing** — a type
that has not been searched yet is listed first, automatically. A live line
under each section says exactly what the button will touch before it is
pressed.

**A log that is still being written.** The autopilot appends to its dataflash
log for as long as the ROV has power — and the ROV has to have power for any of
this to work at all — so a BIN is *bigger* by the time it has finished coming
down than the listing said it would be. Insisting the two match refused every
BIN outright. A copy that arrives **long** is therefore checked against the
vehicle rather than rejected: the file is listed again, and a copy that ends
inside what the vehicle now holds is kept, recorded at the size that actually
arrived, and marked. Such a file shows as **copied, still recording** next time
the vehicle is listed, and downloading it again once the vehicle has finished
with it gets the whole thing and verifies normally. Deleting one is warned
about by name. A copy that arrives **short** is still a failure — that is a
truncated download, which is the thing the check exists to catch.

**Download files** copies into the flight folder chosen on Monitoring, each type
into its own folder (table above). Each copy is written as `.part`, synced, and
renamed only once its size is accounted for; mcaps are checked to begin like an
mcap;
each file keeps the vehicle's modification time; and each completed copy is
recorded — vehicle path, size, time and SHA-256 — in
`logs/pi_downloads.jsonl`, which is what makes it *verified*. Files already
there and the same size are skipped, and a skipped file that was not verified
is reported as such. The drive is checked first (free space; a FAT32 drive
refused for files of 4 GiB or more). Nothing on the vehicle is changed. After a
download the flight folder is re-read, so the preview sees the new recordings
straight away.

**C3 imagery, by transect.** Each image is timed by the UTC stamp Madrona puts
in its name (`snapshot-2026-11-24-21-19-48-568789.jpg`), against the transects
saved on the Transects tab (pauses do not take imagery out of a transect —
photogrammetry wants the coverage). Three ways to file it:

| C3 imagery | what comes down | where |
|---|---|---|
| *All, plus a copy in each transect folder* (default) | everything | `photos/C3/` as on the Pi, and each image of a transect also in `photos/C3/transects/T1/`… |
| *Transect folders only* | only images inside a transect; the rest stay on the Pi | `photos/C3/transects/T1/`… |
| *Transect folders + off_transect* | everything | `photos/C3/transects/T1/`…, the rest in `photos/C3/off_transect/` |

Each transect folder is complete on its own: the calibration file, `left/`,
`right/`, `center/`. An image already downloaded is copied, not fetched again,
and the download record notes every copy, so the list still calls it
*verified* wherever it was filed.

**After downloading** — once every file is down and none failed, in one
background job:

* **1 Hz transect CSVs** (`transects/T1.csv`…, and a map), from the mcaps or
  tlogs, with the tide station chosen beside the box (*Skip the tide lookup*
  leaves `Depth_std` blank). The log then says, per transect, how much of it the
  recordings cover and whether a `.BIN` covers it too — a transect the
  recordings missed but a BIN has is the case the BIN exists for.
* **Flight report** — the same PDF *Read the day* built, into the flight's
  `logs/`, opened when it is done so it can be read before disconnecting. Its
  headline and worst findings go to the log. **Build the report now** builds it
  without downloading.

**Clean the Pi** deletes from the vehicle, and it cannot be undone. It is guarded:

* **Only a confirmed, current "disarmed".** The vehicle's heartbeat is read until
  mavlink2rest's message counter advances, so a stale heartbeat cached from an
  autopilot that has stopped talking cannot pass as current. Armed, no answer,
  an unchanging heartbeat, or a mavlink2rest that does not report its counter
  all refuse the whole batch. During a long batch the check is repeated every
  10 s, and the batch stops the moment it fails.
* **Fresh metadata, checked immediately before deleting.** Each target's folder
  is listed again. A file that is gone, has changed size or time since it was
  listed, has no modification time, or was modified in the last two minutes (by
  the vehicle's clock) is left alone and the reason recorded. If the vehicle's
  clock cannot be read, nothing is deleted.
* **Only what belongs to its type**, one file at a time by the exact path it was
  listed under, and only inside the exact folder its type was listed from. A
  folder is removed only once a fresh listing shows it empty, and a type's own
  root folder never is.
* **A confirmation that names the vehicle**, the count and size by type, and how
  many of the files have **no verified copy** in the current flight folder.
* **A record written before anything is deleted**:
  `logs/pi_cleanup_<date>_<time>.txt` in the flight folder (or
  `%LOCALAPPDATA%\CCR_ROV\rov_flight_ops\pi_cleanup\` with no flight folder)
  is created, and the list of approved targets written and synced, before the
  first request. Each outcome — deleted, kept (with why), failed, not tried — is
  appended and synced as it happens. If the record cannot be created, nothing is
  deleted; if it cannot be written part way, the batch stops.

The intended workflow: download every flight's logs the same day; check them in
the lab; clear them off the Pi before the next flight. BlueOS's recorder sweeps
old recordings for repair even while the vehicle flies, and large mcaps with
embedded video cost the Pi bandwidth doing it — an empty recorder folder gives it
nothing to sweep.

`pifiles.py` is the **only module that can change the vehicle**; every other
module issues read-only GETs, and a test fails if a write appears anywhere else.

---

## The flight report

Built after a download on BlueOS logs (or by **Build the report now** there),
from everything in the flight's `logs`: the vehicle's recordings — mcaps, or
tlogs cut into one recording per armed period — the topside monitor, the
network trace and the flight records. *Flight summary*, the tab that used to
hold it, is on the shelf with its recording-health tools ([SHELF.md](SHELF.md)).

How a recording's ending is described is limited to what the logs show:

* **gcs failsafe** — the autopilot's own failsafe message, in the last 30 s of
  the recording. A failsafe earlier in the dive that cleared is not taken as the
  reason the recording ended. A timeout in seconds is quoted only when the
  flight's recorded parameters include `FS_GCS_TIMEOUT`.
* **disarmed** — a properly closed recording armed to its end with no message:
  the vehicle disarmed, and nothing recorded why. (Earlier versions called this
  "operator", which claimed more than the logs show.)
* **unexplained** — anything else, including a recording the vehicle never
  closed, where an interrupted recorder and a disarm look alike.

## The 1 Hz transect CSVs

Made after a download on BlueOS logs (`transectcsv.py`): per-transect CSVs (with
tide-corrected depth) and a map via the transect extractor. *Analyze transects*,
the tab that used to make them, is on the shelf with its sensor-health report
([SHELF.md](SHELF.md)).

**Fallback: dead reckoning from the vehicle's own origin.** `DVLlat`/`DVLlon`
are normally seeded from the dive's first GPS or EKF fix. When a dive has
neither anywhere in it -- confirmed on 2026-09-17 at both Sirens of Spring and
EBM West, where `ORIGIN_LAT`/`ORIGIN_LON` were set correctly before arming
each time but the EKF never logged adopting an origin (no `ORGN` event; see
`binlog.read_origin_params`) -- this page reads whichever of the flight's own
`.BIN` logs has an origin, ORGN-confirmed or just the raw parameters, and
passes it to the extractor as `manual_origin`. The extractor uses it only when
the recording's own surface fix was not tracking -- missing, or one static
coordinate for the whole dive -- and leaves it unused, without comment, when the
fix was. The output warns when the origin was never actually confirmed by the autopilot, because the resulting
map is dead reckoning from that starting point, not a verified fix: right
relative to itself, but the whole track can sit off the true location and
rotates with any compass error. See `mcap_to_csv/ccr_m2c/transect.py`'s
`georeference_dvl` for the mechanics, and the OTS write-up from that date for
why the origin was never applied in the first place -- most likely the script
that turns those two parameters into a real EKF origin is no longer on the
vehicle's SD card.

---

## The flight folder

```
2026_09_16_Centennial/
    surveys.json                 the transect plan (Transects > Save)
    field_log.json               the phone's log, unchanged (Import phone log)
    logs/
        mcap/                    recordings downloaded from the Pi
        mcap_video/<recording>/  the forward camera, extracted by BlueOS
        BIN/                     autopilot dataflash logs
        tlog/                    telemetry logs (BlueOS 1.4 and earlier)
        flight_*.json            parameters, versions, video streams and what
                                 changed, the logging profile: each flight's index
        operator_marks.txt       what the operator noted, as it happened
        pi_downloads.jsonl       every download: source, size, time, SHA-256,
                                 and every copy into a transect folder
        pi_cleanup_*.txt         what Clean the Pi approved, deleted and kept
        flight_report_*.pdf      the flight report, built after a download
        laptop/
            laptop_monitor_*.csv the topside, 1 Hz, written during each flight
        network/
            network_fast_*.csv   adapter counters  } the network trace, during
            network_pings_*.csv  pings              } each flight (1 Hz each on
            network_events_*.txt transitions        } Standard logging; 10 Hz
            network_trace_*.json its record         } and 5 Hz on Intensive)
            network_topside_*.txt the network at arming
            network_check_*.txt  Monitoring → Check the network → Save
        navigation/
            nav_<id>.json/.jsonl the Navigation tab's session log
        dvl/
            dvl_<id>_*           one DVL capture, from folder chosen to program
                                 closed: the raw streams, a CSV per report type,
                                 status, echo and spectrum snapshots, events,
                                 and dvl_<id>.json (specifications/dvl_log_schema.md)
            dvl_diagnostic_*     Water Linked diagnostic logs, if collected
        ugps/
            ugps_<id>_*          one UGPS capture: each receiver's distance,
                                 signal, noise and validity, positions, status,
                                 events, and ugps_<id>.json
                                 (specifications/ugps_log_schema.md)
            pi/<date>/           the WL UGPS External extension's own logs,
                                 from BlueOS logs → UGPS logs
    transects/                   the 1 Hz transect CSVs and their map
    photos/
        C3/                      C3 imagery from the Pi (left/, right/, center/, calibration)
            transects/T1/ ...    the same, filed by transect (calibration, left/,
                                 right/, center/ in each)
            off_transect/        images outside every transect, if asked for
```

Before November 2026 the laptop, network and navigation files sat loose in
`logs/`; flights filed that way are read exactly as before (`logpaths.py`).

Flight files are named by flight ID — `laptop_monitor_2026-09-16_104512.csv` —
and older flights named to the minute (`…_1045.csv`) are still read and linked.
Older flights with recordings loose in `logs/` are read exactly as before.

## Settings and cache

* `%LOCALAPPDATA%\CCR_ROV\rov_flight_ops\settings.json` — the vehicle address,
  the C3 folder, the DVL address (blank: ask the extension) and the DVL
  snapshot rate, remembered between runs.
* `%LOCALAPPDATA%\utc_cache\` — extracted telemetry, per flight. This location
  is shared with ROV Imagery Processing **on purpose**: it is data, not
  code, and sharing it means a `.BIN` telemetry override chosen on Flight summary
  is honored when imagery is bannered, and gigabytes are not extracted twice.
  So that sharing is safe:
  * a cached extraction is used only when its marker records the **same source
    files — path, size and modification time — and the current cache schema**,
    and every product file is present. A recording recopied, repaired or still
    growing at the same path is re-extracted, not read from the old cache.
  * the marker is removed before extraction and written last, atomically, so an
    interrupted extraction is a cache miss rather than a half-written table.
  * one program at a time extracts a flight: an **operating-system lock** on
    `extract.lock`, held for the whole extraction and released when it ends —
    or when the program ends, however it ends. Nothing is inferred from how
    long ago progress was reported, and the lock file is never deleted.
  * *Stop* during an extraction takes effect within a few thousand messages;
    the half-built cache is left without its marker, so it is never used.
  * **An older UTC install on the same laptop takes no lock and does not check
    fingerprints.** A cache it wrote is rebuilt once by these programs — but do
    not extract the same flight in UTC while this program or ROV Imagery
    Processing is extracting it.

## Diagnostics and reporting a problem

The program keeps its own log, on this laptop's disk and never on the flight
drive, in

```
%LOCALAPPDATA%\CCR_ROV\rov_flight_ops\diagnostics\
```

The **Diagnostics** button at the top right, beside *Dark mode*, opens it.
(If that folder cannot be written, the program falls back to
`%TEMP%\CCR_ROV\rov_flight_ops\diagnostics\`, and failing that runs without
one — it never stops recording over it.)

* `app.log` — start-up facts (program version and git commit, Python,
  Windows), every job started, stopped and finished with its duration, every
  recorder transition (*starting a recording*, *closing flight …*, how it
  closed), and **every unexpected error with its traceback** — including errors
  in button callbacks and in background threads, which used to vanish because
  the program has no console. Repeats of the same error are counted rather
  than logged in full. Rotated at 1 MB; five old files kept.
* **Stalls.** If the window stops responding for 8 seconds, the stacks of
  every thread are written to `app.log` once, with what the program said it was
  doing, and the stall's length is logged when it recovers.
* `faults.log` — what Python writes if the interpreter itself crashes: the
  stack of every thread at the moment of the crash.
* Vehicle File Browser tokens, and anything else that looks like a credential,
  are replaced with `<redacted>`. Nothing is sent anywhere.

**After a freeze or a crash**, before starting the program again if you can:

1. Note the time, and what you were doing (which tab, which button, recording
   or not, was the tether up).
2. Press *Diagnostics* (or open the folder above) and send `app.log`,
   `app.log.1` and `faults.log`, with the flight's `logs/` folder if a flight was
   being recorded.
3. If Windows showed "not responding" and you ended the program, say so: that
   leaves no fault dump, only the stall report in `app.log`.

**What this cannot catch.** A power cut, a killed process, or Windows ending a
program that was "not responding" leave no fault dump. A stall that also stops
Python's own threads (deep inside a driver, say) cannot be reported by the
watchdog, and appears only as a gap in `app.log`.

---

## To confirm on Nereo (first on-site test)

These are written against BlueOS's documented behavior and a fake vehicle in
the tests; each wants one look at the real thing:

- [ ] **C3 folder** — does the search find Madrona's folder? If not, type it in
      (File Browser path) and confirm left/right/center + calibration list.
- [ ] **mcap video** — are the extracted MP4s in `recorder/<recording>/`?
- [ ] **tlog / router** — on BlueOS 1.4, Monitoring's first line should read
      *records tlogs · router MAVLinkRouter · newest …tlog, growing*. Set the
      router to MAVLink-Server in BlueOS once, disarmed, and confirm the line
      turns red and *Switch to MAVLinkRouter* puts it back (MAVLink drops for a
      few seconds); a new tlog should appear under `/ardupilot_logs/logs`.
- [ ] **After downloading** — download *This flight* with C3 imagery and the
      transects saved: `photos/C3/transects/T1/` holds calibration + left/right/
      center, `transects/T1.csv` is written, and the flight report opens.
- [ ] **Clean the Pi** — delete one old, already-downloaded file; confirm it is
      gone in BlueOS's File Browser and the record file is written. Then arm the
      vehicle and confirm the delete is refused.
- [ ] **Heartbeat freshness** — with the vehicle on and disarmed, Clean the Pi
      must *not* refuse with "does not report whether its heartbeat is current".
      If it does, this vehicle's mavlink2rest lacks the `status.time.counter`
      block and deleting will need another freshness check before it can work.
- [ ] **mcap end times** — list mcaps; closed recordings should show end times
      without ≈. One still being recorded (or never closed) should show ≈.
- [ ] **Failure cases worth one try each** (from the 13 September review):
      pull the tether while disarmed and try Clean the Pi (refused); change the
      vehicle address while watching (the Monitoring card shows the new host);
      choose a second flight folder mid-recording (asked, and the flight
      finishes in its original folder).
- [ ] **Preview from Vehicle** — after a flight, preview with *Vehicle*, then
      download the mcaps and preview with *Flight folder*; the two traces should
      sit within a few seconds of each other.
- [ ] **Rates** — arm, confirm charts fill and the Hz labels read sensibly.
- [ ] **Responsiveness** (from the 14 September review), with Cockpit and the
      cameras running: Start/Stop monitoring and Record now/Stop several times
      each — the window keeps redrawing and the buttons gray out while each
      runs; a brief disarm and re-arm (one flight); a long disarm (closes on
      its own); pull the tether mid-recording and press Stop (closes within
      about two minutes, record notes the abandoned snapshot); close the window
      mid-recording (the window stays up while it closes, then goes); open a
      large C3 listing with *List individual files*. Afterwards, open
      *Diagnostics* and check `app.log` has no stall reports or errors you did
      not expect, and read the achieved row rate on Monitoring.
- [ ] **DVL** — its own checklist:
      [specifications/dvl_bench_checklist.md](specifications/dvl_bench_checklist.md)
      (connection, whether mavlink2rest sees the extension's messages, the
      beam positions, the files, and four short experiments).

---

## Development

```
rov_flight_ops/
    run_rov_flight_ops.bat   launcher (builds its own environment on first run)
    run_netcheck.bat         topside network check
    launch.py                entry point for a packaged build
    pyproject.toml           package and dependencies
    assets/                  fonts, logos, icon
    tools/profile_window.py  measures the window on this laptop (README: field laptops)
    specifications/          design documents: the DVL capture's sources, schema,
                             invariants, diagnosis guide, provenance, bench checklist
    rov_flight_ops/          the package
        gui/
            app.py           the window and its six tabs (two more on the shelf)
            shell.py         banner fold, tabs (parked off-screen when hidden), the footer
            widgets.py       cards, one-window labels, resize grips, site/transect editors
            theme.py         colours, type, and the compact / comfortable density
            screen.py        the work area of the monitor the window is on
            ctk_tuning.py    the corrections made to CustomTkinter, all in one place
            monitorpage.py   Monitoring: recording, path to the vehicle, live charts
            goboard.py       Monitoring: the go / no-go board (judged in board.py)
            paramspage.py    Parameters tab (compared in paramcheck.py)
            flightstrip.py   the numbers under the Navigation map, TC-25 among them
            navpage.py       Navigation tab: layout and wiring
            navmap.py        the chart canvas
            navdraw.py       drawing and editing a plan on the map
            navplanpanel.py  the plan's tools, feature list and inspector
            navgauges.py     the altitude and power gauges -- built and tested, drawn by nothing (flightstrip.py has the numbers)
            navstatus.py     configured / receiving / valid / fused, testable without a screen
            navdialogs.py    diagnosis, origin, offline maps, start, and review-and-apply
            dvlpage.py       DVL tab: stream health, the beams, echo and spectrum, live charts
            transectsetup.py Transects tab
            logspage.py      BlueOS logs tab
            summarypage.py, healthpage.py   Flight summary (on the shelf)
            transectpage.py  Analyze transects (on the shelf)
        nav/                 Navigation, everything that is not a widget
            model.py         the typed reading -- unknown is never zero
            mav2rest.py      live MAVLink, and why an HTTP 200 proves nothing
            extensions.py    the DVL and both Water Linked UGPS extensions
            collector.py     one shared background reader
            geo.py           WGS-84 distance, bearing and local-NED projection
            power.py         watts, the observed peak, watt-hours
            profiles.py      the two navigation profiles and their validation
            origin.py        which mechanism owns the EKF origin
            session.py       the navigation session log
            waypoints.py     points captured at the press
            tiles.py         the basemap cache, and enlarging past a pack's detail
            bundled.py       the Pier 59 packs that ship in assets/maps/
            offline.py       what a site has cached, and fetching the rest
            plan.py          survey-plan geometry: lines, boxes, grids, lanes
            guidance.py      following a line: cross-track and along-track
            replay.py        recorded and synthetic playback
        dvl/                 the DVL capture, everything that is not a widget
            protocol.py      the DVL's formats, byte-exact framing, the read-only commands, the beams
            cadence.py       report intervals on two clocks, and where a gap came from
            websocket.py     a small WebSocket client for the DVL's web stream
            webapi.py        the DVL's address, and GETs on one kept-alive connection
            capture.py       one capture: its threads, its files, its record
            recorder.py      start, move and stop captures off the window's thread
            live.py          what the DVL tab draws
            diagnostic.py    Water Linked's diagnostic log, disarmed only
            simulator.py     a stand-in DVL for the tests and the bench
        board.py             go / no-go: each component judged, no Tk
        paramcheck.py        the vehicle's parameters against its reference file
        tc25.py              TC-25 as the GoPro Labs page shows it, and the clock check
        pifiles.py           Pi files: list, spans, choose, download, delete
        diagnostics.py       app.log, faults.log, stall watchdog (same file as imagery's copy)
        previewsource.py     where the transect preview's depth comes from
        telemetry_cache.py   the telemetry reader (the flight-ops part of UTC's pipeline)
        recordingsetup.py    what BlueOS will record (mcap or tlog), the router check and switch
        tlog_extract.py      tlogs into the same telemetry CSV as an mcap
        transectcsv.py       the 1 Hz transect CSVs, after a download
        logprofile.py        Standard and Intensive logging
        logpaths.py          laptop/, network/, navigation/ inside logs/
        shelf.py             what is built but not shown (SHELF.md)
        blueos.py, flightlog.py, laptop.py, netdiag.py, nettrace.py, ...
    tests/
```

```
python -m pytest            # hermetic tests, including a fake BlueOS vehicle
python -m pytest --runlive  # also the scripts that need real data or a display
```

`tests/test_review_fixes.py` reproduces each failure case from the 13 September
2026 independent evaluation and holds the repaired behavior;
`tests/test_resilience.py` does the same for the 14 September responsiveness
review, with event barriers rather than sleeps, and real subprocesses for the
cache lock and the crash log. The GUI tests use
a temporary `LOCALAPPDATA`, so they never touch this laptop's settings or
cache, and only skip when there is genuinely no display.

CI: `.github/workflows/rov-programs-ci.yml` lints and tests this program (on
Python 3.11 and 3.13, and again with `constraints.txt`) and ROV Imagery
Processing, on Windows, whenever either folder or the extractor changes.

**Not yet done:** a packaged `.exe` build for this program (there is a
`launch.py` entry point but no spec or build check), and a telemetry-only
extraction mode for the preview — extraction still writes the ROV video stream,
which costs disk work the preview does not need.

## Changes after the 13 September 2026 review

An independent evaluation of this program found ten defects. Each was checked
against the code, confirmed, and fixed:

| | finding | what changed |
|---|---|---|
| F01 | Clean the Pi could delete when the arm state was unknown, from a stale heartbeat, or from a stale listing | current-heartbeat confirmation, re-checked during the batch; fresh metadata per file; unreadable clock refuses |
| F02 | automatic C3 discovery could sweep in unrelated files | exact C3 folders only; broad typed folders refused; deletes re-check containment |
| F03 | two recordings in one minute overwrote each other | IDs to the second, unique per folder, files created exclusively |
| F04 | a disk-write failure left the recorder looking healthy | visible *RECORDING FAILED* with rows lost, last write time, periodic sync |
| F05 | switching flight folder mid-flight split one flight's files; old plan and Analyze folder persisted; downloads not rescanned | fixed session folder; confirm before switching; plan reset; Analyze follows; rescan after download |
| F06 | a replaced or growing mcap could be read from a stale cache | fingerprinted, schema-versioned, atomically published, locked cache |
| F07 | a changed vehicle address did not reach the running watcher | one committed address, applied to the recorder (deferred mid-flight) and the logs tab |
| F08 | mcap end times were size estimates treated as known | read from the mcap summary; estimates marked ≈ and never used to choose deletions |
| F09 | "already copied" was size only; the deletion record was written after the fact | SHA-256 download manifest and *verified* status; write-ahead, synced deletion record |
| F10 | the report called unexplained endings "operator" and matched failsafes anywhere in a recording | evidence-limited causes; failsafe must be at the ending; timeout quoted only when recorded |

Also from the review: a CI workflow for this program, a launcher that detects and
repairs a missing extractor, a tested `constraints.txt`, the `pywin32` platform
marker in `requirements.txt`, stale tether readings shown as unknown, and a
tether-diagnostics probe that is retried rather than given up on for the whole
flight. One defect the review did not flag was fixed at the same time: the split
had renamed the flight record's schema label to `rov_flight_ops.flight/1`; it is
back to `utc.flight/1`, the same as UTC's.

## Changes after the 14 September 2026 responsiveness review

A second review looked for causes of freezes and of one crash. Its seven
findings were each checked against the code and confirmed. The crash itself
was not diagnosed — nothing from the incident was available — so the work is
in two halves: remove the freezes and races that were found, and make sure the
next incident leaves evidence.

| | finding | what changed |
|---|---|---|
| R1 | Start/Stop monitoring, Record now/Stop and closing the window did hardware setup, thread joins and the closing vehicle snapshot inside the button callback, freezing the window — unbounded against a vehicle that was not answering | a recorder lifecycle thread carries out queued requests in order; buttons gray out while one runs; the closing snapshot has a 90 s budget; closing the window keeps it responsive and says truthfully if the recorder did not finish |
| R2 | a timed join was treated as a stopped thread: a restart cleared a still-running worker's stop signal, a late opening snapshot could land in the next flight, and the counters, ICMP handle and trace files could be closed beneath a worker still using them | every watch and every flight has its own stop signal, workers and files; one path closes a flight; resources are closed by the thread that uses them; a stuck worker is reported as *degraded* |
| R3 | one exception in a result handler stopped the job queue for good, and a finished job's queued result could be handed to the next job's callback | per-job ids and callbacks; a job is running until its result is delivered; the queue is serviced in a protected, time-bounded pass with progress coalesced; a Stop is reported as a stop, not an error |
| R4 | no record of callback errors, thread deaths or stalls under `pythonw` | `diagnostics.py`: rotating `app.log`, `faults.log`, a stall watchdog, credential scrubbing, and the Diagnostics button — see [Diagnostics](#diagnostics-and-reporting-a-problem) |
| R5 | Stop in Analyze transects waited for the whole site; extraction ignored Stop | Stop reaches inside extraction and the transect extractor at its next progress report; partial caches are never marked valid |
| R6 | choosing a flight folder, and every visit to BlueOS logs, walked the disk on the window's thread; the output pane re-read itself on every line and grew without limit | folder scans and copy checks run in the background, and a scan for a folder already left is dropped; large folders open in batches; the output pane keeps its last 2,000 lines (the log keeps everything) |
| R7 | the extraction lock went "stale" after two minutes without progress, so a paused extractor could lose it and then delete its successor's lock | an operating-system lock, released by the OS if the owner dies, never deleted |

Measured on this development laptop (not the field laptop) with the real
counters and an unreachable vehicle address: the worst gap between runs of a
50 ms window timer was about 80 ms while recording, and 155 ms across a
100-second Stop whose closing snapshot got no answer. That is a check on this
machine, not a guarantee for another.

## Changes after the 16 September 2026 field test

The first round of changes driven by running the program on a survey day
rather than at a desk.

| | what was wrong | what changed |
|---|---|---|
| F1 | opening the window, the report box in *The path to the vehicle* twitched back and forth — the first thing anyone saw | CustomTkinter re-decides five times a second whether a scrollbar is needed, and asks the question of the lines *on screen*. In a box one line tall that is a loop: showing the horizontal bar costs a line of height, the longest line scrolls out of view, Tk reports nothing to scroll sideways, the bar goes, the line comes back. Measured off the video at 4.8 changes a second — exactly CustomTkinter's 200 ms poll. The poll is stopped and the question asked of the *text* instead, which a scrollbar cannot change |
| F2 | a transect can be interrupted mid-survey, and the imagery from that stretch was filed as survey imagery | **pauses** — see [Sites and transects](#1-sites-and-transects) |
| F3 | *mcap video* read as part of the mcap row above it | called **video**. Its folder on disk is unchanged |
| F4 | the file types were in no useful order | mcap, BIN, C3 imagery, video, tlog — the order a survey day reaches for them |
| F5 | "(A)" and "(B)" on the two action panels | removed |
| F6 | **every BIN download failed**: *58,484,320 bytes arrived, the vehicle reported 58,479,625* | the autopilot appends to its log for as long as the ROV has power, and the ROV has to have power to download at all. A copy that arrives long is now checked against the vehicle and kept; one that arrives short is still a failure. See [Download files](#2-download-files--3-clean-the-pi) |
| F7 | choosing what to download or clear meant *All files* or picking by hand | **This flight**, **Today** and **Previous day**, each worked out from the files on the vehicle and each showing what it decided before the button is pressed. *Transects only* is gone from Clean the Pi |
| F8 | the vehicle's software versions were recorded in the flight's files but never on screen | BlueOS, ArduSub and Cockpit in the banner, in both its states |
| F9 | nothing said at a glance that the vehicle was connected and the recording was running | two lamps in the banner, with three states each |
| F10 | dragging a window edge left the interface catching up in stuttered jumps | below |
| F11 | the program started from a batch file in the repository, and left a command prompt on the taskbar all day | a desktop shortcut with its own icon — see [Running it](#running-it) |

### F10: what the resizing actually cost

Measured on this development laptop, as the time to service one resize step
(`update_idletasks` after a geometry change) with an hour of monitor history
loaded. A bare CustomTkinter window of the same widget count costs about 19 ms,
which is the floor none of this can get under.

Medians of four interleaved runs; this machine varies by 10–20% between runs,
so the ratio is the honest number rather than any single figure.

| tab | before | after |
|---|---|---|
| Monitoring | 113–146 ms | 44–55 ms |
| Transects | 116–187 ms | 40–55 ms |
| BlueOS logs | 117–161 ms | 37–45 ms |
| Flight summary | 119–131 ms | 37–50 ms |
| Analyze transects | 121–148 ms | 33–37 ms |

Four changes, in the order they mattered:

1. **Only the open tab is laid out.** The five pages shared one grid cell and
   were all still managed, so every resize measured and re-laid-out five tabs
   to show one. They are taken out of the grid now and put back when chosen.
   This was about two thirds of the whole cost.

   The price is that a tab's first appearance pays for its whole layout at
   once — 242 ms against 43 ms, measured — so at start-up the program opens
   each tab in turn, one per turn of the event loop, and comes back to the
   first. That brings the first click back to about 70 ms, and the tabs flick
   past once while the window is starting. It warms them by *opening* them,
   not by gridding and ungridding them without showing them: that shortcut
   lays a page out but never lets it finish mapping, and every widget inside a
   canvas-embedded frame — which is every card on every tab, because each tab
   scrolls — is then left believing it was never shown. The tab opened, its
   geometry was right to the pixel, and it drew nothing at all. Nothing in the
   widget tree gave it away; only a screenshot did.
2. **Repaints driven by `<Configure>` are coalesced** to one a frame, with one
   accurate pass after the last event — so the final size is drawn from the
   size it ended at, not from whichever event landed on a frame boundary. The
   live charts draw at a third of the resolution while the edge is moving and
   at full resolution the moment it stops.
3. **The banner moves instead of redrawing.** A width change moves three
   things — the ground, the gradient rule and the controls — and nothing else
   in it depends on the width. 25.7 ms per frame became 1.5 ms.
4. **CustomTkinter's scrollbars no longer flush the layout** on every redraw
   (`gui/ctk_tuning.py`, which is the one place this program reaches into
   another library's internals, and is written to do nothing at all if a
   future CustomTkinter does not look the way it expects).

The remaining cost is CustomTkinter redrawing each visible widget's rounded
rectangle as it resizes, which is inherent to the framework. Getting under
about 35 ms would mean changing framework, and that is not worth it for this
program.

(Item 1 has since been replaced by parking — see below.)

## Changes for the field laptops' screens (November 2026)

The program was built on a 4K laptop at 250 % — 1536 × 960 logical pixels —
and flown from Dell Rugged laptops whose 1920 × 1080 panels run at 150 %:
1280 × 720 logical, of which 672 is above the taskbar. A quarter less height,
and every tab ran out of height first. It was also slower there than it had
been at the desk. This round was done on the field laptop itself, profiled
with the simulator flying and the window maximized, and checked by screenshot.

### The layout

| maximized, physical pixels | before | after |
|---|---:|---:|
| banner | 198 | 65 (folded; still 198 open) |
| tab row | 72 | 47 |
| log, status and Stop | 151 | 108 |
| **left for the page** | **541** | **740** |
| the Navigation map | about 37 | about 375 |

* **The window fits the screen** and opens maximized on a small one; it used
  to ask for more than the panel has and open with its foot off the bottom.
* **A compact density** on screens under 860 logical pixels tall
  (`theme.set_density`): the same type size for everything that is read, but
  less padding, headings a step smaller, card subtitles beside their titles,
  a tab row and a footer one line each, shorter Monitoring strips (the rate
  and the thresholds share a line), and every transect one row tall with
  *+ Add pause* beside *Remove*. The original layout is *comfortable*, and a
  roomy screen still gets it.
* **The banner starts folded** on a compact screen, with the program's name
  at its left where it fits, and remembers being opened.
* **The recorder's state moved to the footer**, beside Stop: at the end of the
  tab row it ran into the tabs.
* Things that were cut off at that width are not: the row names on the
  Flight card ("Folde", "Reco"), the Navigation readiness matrix's source
  names, the UGPS verdict, the DVL figures (which ran under the next name),
  and a DVL beam tile's title. The line saying what a position rests on now
  shares the position's line, trimmed with an ellipsis.

### What made it slow, worst first

Measured with [`tools/profile_window.py`](tools/profile_window.py), which
times every Tk callback, runs a 10 ms probe timer to see how long the loop is
blocked, times Tk's own drawing of the charts, and drags and moves its own
window — run it on any laptop to see what it costs there.

1. **Wide strip-chart lines.** Tk on Windows draws a line wider than one pixel
   through GDI's geometric pens, and with rounded joins their cost grows far
   faster than the number of points: seven strips took 3 ms at 120 points,
   55 ms at 600 and 640 ms at 1,800. The DVL tab's charts took **39 ms to
   build and 249 ms to draw, once a second** — the window was blocked a
   third of the time it was open. Monitoring's took 56–63 ms a second, and
   would have reached half a second with thirty minutes of history in the
   30-minute window. Now: a point every three logical pixels (each bucket
   drawn at its most outstanding sample, so a spike keeps its height as well
   as its colour) and bevelled joins. DVL 6 + 7.5 ms; Monitoring about
   10 + 10 ms, whatever the window.
2. **The Navigation page drew itself on every tab**, four times a second: the
   map, the readiness matrix, the plan panel and the strips, 60–100 ms of
   every second whichever tab was open. Now only the guidance is kept up to
   date off screen.
3. **Text was cut to fit one character at a time**, a round trip into Tk per
   character — about five hundred measurements per refresh of the Navigation
   matrix. Now halving, and remembered (`widgets.elide`).
4. **CustomTkinter itself** (`ctk_tuning.py`): every `configure` read every
   option of the widget back from Tk; the root window's `<Configure>` ran in
   Python for every widget in the window that moved — over a thousand times
   for one tab change; the display-scaling and light/dark polls ran 10 and 33
   times a second for nothing; and a theme change laid the whole window out
   once per widget.
5. **Every label was three native windows** (a Tk frame, a canvas and a label)
   with a 28-pixel floor. On Windows each Tk widget is a real child window to
   map, move and paint — about a quarter of a millisecond each to show on this
   laptop. `widgets.Label` is one, and replaces all of them.
6. **A tab change mapped every widget on the page again.** Hidden pages are
   now parked off-screen, still mapped, at the size they last had
   (`shell.TabStrip`); a tab change moves one window and paints it.
7. **Every resize step laid the page out again.** During a drag the open page
   now follows a few times a second, then exactly at the size it ends at.
8. Smaller things that changed nothing on screen but were done once a second
   or more: the lamps, the simulator's banner, button states.

### Before and after, on the field laptop

Simulator flying, window maximized, medians unless stated; `main` at
6d57f5e against this branch.

| | before | after |
|---|---:|---:|
| window thread CPU, a quiet tab | 10–11 % | 3–4 % |
| timer work, a quiet tab | 86–90 ms/s | 16–21 ms/s |
| window thread CPU, Navigation / Monitoring / DVL | 14 / 18 / 31 % | 9 / 9 / 7 % |
| longest stall, DVL / Parameters | 207 / 390 ms | 48 / 16 ms |
| tab change, Navigation / Monitoring / DVL / Parameters | 214 / 244 / 134 / 396 ms | 121 / 150 / 68 / 100 ms |
| tab change, the other four | 70–155 ms | 48–74 ms |
| first visit after maximizing, DVL / Navigation | 956 / 567 ms | 149 / 261 ms |
| moving the window, per step (worst) | 9 ms (183 ms) | 5 ms (26 ms) |
| map redraw, 40 minutes of track | 10.5–14.8 ms | 4.2–7.3 ms |
| a 44-step resize drag, Monitoring / DVL | 19.6 / 24.0 s | 10.8 / 8.9 s |

What is left: a resize step still costs this laptop 100–150 ms however little
is re-laid out — Windows repainting the window — so a drag is smoother but not
free; Navigation's resize is slightly slower than before because it now has a
full-size map and matrix on screen rather than a sliver; the Monitoring board
judges the vehicle in about 12 ms each second it is on screen; and the
Parameters table is built in a few hundred milliseconds the first time the
vehicle's parameters arrive. Buttons, entries and coloured frames are still
CustomTkinter's, two or three native windows each.

`ROV_UI_DENSITY=compact` (or `comfortable`) in the environment overrides the
density for one run — that is how the test suite is run in both.
