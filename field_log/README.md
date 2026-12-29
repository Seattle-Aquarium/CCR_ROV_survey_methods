# CCR ROV field log

The day-of flight record, kept on a phone on deck instead of on paper, written
out as the `surveys.json` the rest of the pipeline already reads.

It is the digital twin of [`field_checklist/CCR_ROV_field_log.tex`](../field_checklist/CCR_ROV_field_log.tex) —
the same header, the same two checklists, the same transect columns — and a
test keeps the two from drifting apart.

**Status: a working first version, not yet flown.** It has been exercised end
to end (a logged transect with a pause opens as a `SurveyPlan` and validates
clean) but it has not been on a boat. The paper log should stay in the dry bag
until it has.

---

## The gap it fills

Transect start and end times are the hinge of everything downstream. Imagery is
filed by them, video is trimmed to them, telemetry is cut to them. Today they
travel like this:

```
GoPro Labs page on the laptop  ->  read off the screen  ->  written on a slate
                               ->  typed into ROV Flight Operations after the flight
                               ->  surveys.json
```

Two of those arrows are a person. The handwriting step and the typing step are
each a chance to lose a digit, and neither is visible afterwards: a transect
whose start is a minute out produces footage that looks fine and is cut wrong.
There is evidence of the cost scattered through this repository — `parse_hhmmss`
accepts `.` as a separator "because field notes are handwritten and get
transcribed inconsistently", and the duplicate-transect-name check exists
because on 2026-08-31 two sites both produced a T1 and it was only caught by a
folder having more frames in it than it could account for.

Pressing a button at the moment the transect starts removes both arrows:

```
phone  ->  surveys.json
```

And since the phone is already in someone's hand, the other things the paper log
collects — project, site, vehicle, personnel, software versions, target depth and
altitude and speed and light, per-transect notes, the two gate checklists — can be
collected at the same time and ride along in the same file.

The same button that stamps a transect boundary can stamp anything else worth
a timestamp, which is the one thing paper is worst at.

## The clock, which is the only part that really matters

The app's accuracy is not a software problem. It is this chain:

```
some device's clock  --(Labs QR)-->  GoPro clock  -->  timecode in the MP4
some device's clock  ------------->  the logged transect time
```

The GoPro Labs precision-time page **does not fetch the time from the internet**.
It reads `new Date()` on whatever device is showing the page and sets the camera
to that. So the camera's timecode is only as good as the clock of whatever
synced it — and a time logged on a *second* device is only comparable to it if
the two devices agree. Two phones in two pockets can easily be several seconds
apart, and nothing downstream could tell you.

So the app does not try to be clever:

* **It computes TC-25 by exactly the formula in
  [`rov_flight_ops/rov_flight_ops/tc25.py`](../rov_flight_ops/rov_flight_ops/tc25.py)** —
  local time, `HH:MM:SS:FF`, `FF = trunc(ms × 25 / 1000)`, truncated and not
  rounded. A test walks every millisecond of a second against that module.
* **It asks that the cameras be synced from this same phone.** The Setup view
  has a button that opens the Labs page, and a **Cameras synced** button that
  records when it happened. One clock in the chain, by construction.
* **It never corrects the logged times.** The clock check, when there is
  service, compares the phone to this app's own origin via the HTTP `Date`
  header (±1 s or so — enough to catch a phone half a minute out, not enough to
  tune anything). It is shown and recorded; it is never applied. The cameras
  were set from the uncorrected clock, so a "corrected" time would no longer
  match the footage. The desktop program makes the same promise for the same
  reason.
* **It shows how long ago the cameras were synced**, because GoPro clocks drift
  and an eight-hour-old sync is worth knowing about before the boat comes in.

If the cameras were synced from the laptop instead, the phone's times are the
*phone's* times and the difference between the two devices is unmeasured. The
export says so: `cameras_synced_from_this_device` is `null` rather than `true`,
and the checks list flags it.

### GPS time, and why it is not used

The phone's GNSS receiver knows the time to a handful of nanoseconds. A browser
cannot get at it: `Geolocation.timestamp` is the *device clock* reading of when
the fix arrived, not GPS time, and there is no web API that exposes the latter.
A native app could read it on Android (`LocationManager`, `getTime()` on a GNSS
fix) and could not on iOS. That is a real argument for going native later — see
the end of this file — but it is not available here, and it does not matter as
long as one device both syncs the cameras and logs the times.

## Getting it onto a phone

It is a progressive web app: one HTML file, a manifest and a service worker,
no build step and nothing fetched from a CDN (there is a test for that).

Geolocation and the offline cache both require a secure context, so it has to be
served over HTTPS. Opening `index.html` off the filesystem will render, but
without position, without offline caching, and on some browsers without storage.

**GitHub Pages is the intended home.** It is not yet switched on for this
repository. Once it is (Settings → Pages → deploy from `main`), the app is at:

```
https://seattle-aquarium.github.io/CCR_ROV_survey_methods/field_log/
```

Then, on each field phone, once, with signal:

1. Open that URL.
2. Add it to the home screen — iOS: Share → *Add to Home Screen*; Android:
   the ⋮ menu → *Install app* / *Add to Home screen*.
3. Open it once from the home-screen icon so the service worker caches the shell.
4. Allow location when asked. "While using the app" is enough.

After that it launches and runs with the phone in airplane mode, which is what
Neah Bay and the San Juans require.

To try it without Pages, serve the repository root over HTTPS, or over plain
HTTP on `localhost` — browsers treat `localhost` as secure, so geolocation and
the service worker both work there, which is how it was developed.

### Testing on a real phone before that

Three ways, in order of how much of the app you get.

**Over the LAN — no setup, most of the app.** From inside `field_log/`, serve
it bound to the network instead of to localhost:

```powershell
python -m http.server 8723 --bind 0.0.0.0
```

then open `http://<the-laptop's-ip>:8723/` on the phone, both on the same
Wi-Fi (`ipconfig` gives you the address). Windows asks once whether to let Python through the firewall:
private networks only is enough. You get the clock, the forms, the transect
flow, the maps and the export — but **no position** and **no offline install**,
because plain HTTP to an IP address is not a secure context, so geolocation is
blocked and the service worker refuses to register.

**Over USB — the whole app, Android only.** Chrome's port forwarding makes the
phone see the laptop's `localhost`, and `localhost` counts as secure wherever
it appears, so position and the offline cache both work:

1. Phone: Settings → Developer options → USB debugging on, then plug it in.
2. Laptop Chrome: `chrome://inspect` → *Port forwarding…* → add `8723` →
   `localhost:8723`, tick *Enable port forwarding*.
3. Phone: open `http://localhost:8723/`.

The localhost-bound server is enough for this; no firewall change.

**Over a tunnel — the whole app, any phone.** An HTTPS URL in one command,
no account:

```powershell
cloudflared tunnel --url http://localhost:8723
```

It prints a `https://….trycloudflare.com` address the phone can open from
anywhere, which is also the only one of the three that lets you test *adding to
the home screen*. The URL is public while the tunnel runs — there is no data in
the app, but it is the app on the open internet, so stop it when you are done.

## The four views

**Sites**, **Setup**, **Transects**, **Export** — widest thing to narrowest:
where you are, then what the day is, then the transects themselves, then the
file.

The app still *opens* on Transects, which is third along. The nav's order is for
finding things; what opens is about the critical path, and the one button that
has to be under a thumb the moment the app comes up is **START** — the transect
begins whether or not the phone is ready. A day with nothing in it yet opens on
Setup instead, there being nothing to start.

### What belongs to the day, and what belongs to a site

There is one active site at a time, and the views each come at it from a
different side. **Sites** owns *which* site that is — **Log here** switches it,
**Add another site** appends one — and it is the only place that can.
**Transects** logs into whichever site is active, and takes that site's code
when it names the next transect. Between them sits **Setup**, which is really
two scopes on one page:

* the **day's** fields, shared by every site in it: date, project, vessel, lead,
  personnel, vehicle, software versions, timezone, the clock sync and the two
  checklists;
* and three fields belonging to the **active site** — its name, its code and
  its anchor.

So the Site and Site code boxes on Setup are not the day's site, they are the
selected site's, and they change under you when you switch sites. On a one-site
day — most days — that is invisible: naming the site on Setup is what brings
it into being, and you never open Sites at all. On a two-site day the sequence is **Sites → Add
another site**, then **Setup** to name and code and anchor it, then back to
**Transects**.

Rather than move those three fields onto the Sites page, the sequence they sit
in is made explicit. **Add another site** lands you at the top of Setup with the
picker focused, and **Log transects at …** at the very foot of the page takes
you on, so the path through a new site is a path rather than something you have
to know. The button is always there, which means the day's *first* site works
the same way: the app opens on Setup, you fill it in, the same button leads out.

It sits at the *end* of Setup rather than at the end of the site's own fields,
which is where it started. A new site does only need naming, coding and
anchoring — but that is not the order the day runs in. The vehicle, the crew,
the software versions, the camera sync and the pre-flight list all have to be
so before a transect starts, and a way out placed above them is an invitation
to start without them. Everything above the button is what pressing it asserts.

Moving the fields themselves is still the more thorough answer — it would put
the site code on the row that is already showing you a bare `T1` — and it has
not been done.

### Setup

Everything that has to be true before a transect starts, in the order it
happens: date, project, site and site code, the anchor position, vehicle,
vessel, crew, software versions, the camera sync — tap **Cameras synced** after
syncing them from this phone — and the pre-flight checklist. **Log transects
at …** at the foot of the page is the way on.

Post-flight is *not* here. It is the last thing done on a dive, so it is on
**Export**, with the rest of the end of the day.

#### The anchor

Where the vessel is sitting is the site's position for the day, so it is taken
here rather than guessed from a transect later. **Anchor here** uses the
phone's current fix; if there is none, or the last one is over a minute old, it
asks the phone for a fresh one on the spot rather than recording a position
from before the vessel moved.

Asking on the tap is also the only dependable way to get the permission prompt.
The app starts watching position on load, which is the moment a browser is
least willing to prompt, and a phone that dismissed that prompt once is never
asked again -- leaving a permanent "no fix" with nothing to act on. The tap is
a gesture, and a gesture earns the prompt.

When there is still no position, the app says *which* kind of no, because the
remedies are opposites: a blocked permission needs a setting changed, a phone
below a steel deck needs to go outside, and a cold start just needs a minute.
The strip at the top of every page carries the short form -- `location
blocked`, `cannot place itself`, `not on https`, `searching...` -- and the
anchor box carries the whole sentence.

Two ways in, because both happen. A phone in a wheelhouse, under a flybridge,
or cold-started with no assistance data because there is no signal at Neah Bay
can sit there with no fix while the vessel's plotter has had one for an hour.
So the position can also be **typed**, in whatever the plotter shows:

| Typed | Read as |
|---|---|
| `47 37.526 N 122 22.573 W` | degrees and decimal minutes — what a plotter shows |
| `47° 37.526′ N, 122° 22.573′ W` | the same, with symbols |
| `47.625433, -122.376217` | decimal degrees |
| `47 37 31.6 N 122 22 34.4 W` | degrees, minutes, seconds |

Both forms are then shown, because the minutes are what gets read aloud and the
decimal degrees are what goes downstream. A latitude past 90° is refused — that
is longitude typed first. Minutes of 60 or more are refused. And a position
typed with **no N/S/E/W** is reported back in full, because `122 22.573` without
the `W` is a longitude in China and the parser will not guess which you meant.

Each anchor is remembered on the phone against its site name, so the next visit
says **"32 m from where this site was anchored on 2026-06-04."** There is no
gazetteer of these sites anywhere to check against, so the app builds one out of
its own use — and for the question actually being asked at the anchor, that
answer is worth more than a chart would be.

### Transects

One button:

* **START T1** at the transect's first frame. The time is stamped the instant
  the button is pressed and never waits on the GPS — a fix that takes two
  seconds must not put two seconds into the transect time. The position is
  attached from a fix already in hand; if there is none, the transect is logged
  without one and the next fix within thirty seconds is attached with its true
  lag recorded (`"late": true`).
* **Pause** / **Resume** when the vehicle is on transect but not surveying —
  Cockpit disarms, the video glitches, a minute goes on getting back on line.
  The same idea as the desktop program's pauses, and it writes the same
  structure.
* **END T1**, which becomes **START T2**.
* **+ Note** at any moment, whether or not a transect is running.

The button is locked for 1.2 seconds after a press, with a sweep across the
bottom so nothing looks broken. It changes meaning the instant it is tapped, so
without the lock a double tap on a moving deck would open a transect and
immediately close it.

### Notes

A note is a moment, not a paragraph. "The feed cut out" is only useful if it
carries the second it happened: on the same TC-25 clock as the transect times,
it lands at a frame in the footage and a row in the telemetry, and whoever is
cutting the video a month later can go straight to it.

So **+ Note** stamps the time the instant it is pressed and the typing happens
afterwards, in a dialog that can stay open as long as it likes. Stamping when
the note is *saved* would fold however long it took to find the words into the
timestamp — which is the error this app exists to remove. There is a test for
it.

Eight tags cover what actually recurs, each with the reason it matters written
under it:

| Tag | | Tag | |
|---|---|---|---|
| Observation | worth coming back to | DVL lost bottom | altitude unreliable |
| Camera cut out | not survey imagery | Tether | snag or tension |
| ROV disarmed | not survey imagery | Visibility | conditions changed |
| Off transect | not survey imagery | Other | write it below |

Tapping a tag selects it and leaves the sheet open, so the thing you tagged
*Observation* can still be described while you remember it. **Save note** is the
one way out. Free text stays optional — a tag on its own is a whole note, which
matters because typing on a wet phone in a swell is the reason notes do not get
written down at all.

### Pauses say why

Tapping **Pause** stamps the pause and then asks why, in the same sheet the
`+ Note` button uses. The time is taken and saved first, so the sheet can be
cancelled, dawdled over or never saved and the pause still stands — the same
rule the transect times run on.

The reason is written onto the pause itself as well as into the notes:

```json
"pauses": [{"start_tc": "10:14:11", "end_tc": "10:16:40",
            "reason": "ROV disarmed — Cockpit disarmed.",
            "note_id": "n1789751651280"}]
```

A pause is a hole in the imagery. Whether it was a disarm, a dead camera, a
tether snag or the vehicle off line is not recoverable from the file
afterwards, and those are not the same thing to whoever reads the data later.
Putting the reason on the pause means nothing downstream has to re-join notes
to pauses by timestamp, which is the join everybody gets wrong. It works from
the other side too: a note tagged *ROV disarmed* still offers to pause from
that moment, and the pause it makes carries that note as its reason.

A pause with no reason is flagged on the Export screen, and can be filled in
later from the transect's own Edit sheet.

Notes belong to the day rather than to a transect, because the useful ones
happen *between* transects: the ROV disarms on the way back up, something swims
past while the vehicle is being repositioned. Which transect a note fell inside
is worked out from its time when the file is written, so retiming a transect
afterwards can never leave a note stranded against one it is no longer in.

**Notes and pauses are the same observation twice.** The three tags marked *not
survey imagery* are the three reasons `survey.py` gives for a pause existing at
all — Cockpit disarmed, the video glitched, a minute spent getting the ROV back
where it was. Tagging one of those during a transect offers, in the toast, to
open a pause from that exact moment; take it or ignore it, since only the
operator knows whether the vehicle stayed on line. If the offer is declined, the
export screen says so: *"T2: the note at 10:14:11 says camera cut out, but no
pause covers that moment, so the minute will be filed as survey imagery."* A
note claiming the feed died and a transect still claiming the minute as surveyed
is a contradiction nobody downstream can resolve.

**Undo last** puts back the last press. Everything is saved the moment it
changes, so a flat battery or a browser crash costs nothing. If the browser
refuses to let the app store anything — Safari private browsing does — it says
so at startup and keeps the day in memory instead.

### Site codes and transect ids

Project and site are pickers, not free text boxes. The sites live in
[`sites.csv`](sites.csv) next to the app, and the list in there came from
`survey_log/ROV_survey_flights.csv` — 325 flights, so these are the names that
have really been used. That log holds "Centennial Park", "Centennial Park -
Sirens of Spring monument" and "Centennial Park - Pocket Beach" as three
separate sites, and its transect column holds `1`, `T1`, `deep 1`, `shallow 1`,
`NA` and `error`. Anything off the roster is still one tap away.

Each site carries a code, and the transect id is `CODE_T<n>` — `CNL_T1`.
**The numbers restart at each site**, which is how the programme writes them;
the code is the only thing keeping `CNL_T1` apart from the next site's `T1`.
With no code the numbering has to run across the whole day instead, because
survey.py rejects a day where two sites both hold a `T1`.

That id is what the analysis side reads. KelpQuest takes the site code off the
front of it (`transect_id.split("_")[0]`) and the number off the back
(`_T(\d+)$`), so `CNL_T1` and `CNL_S24_T1` both parse and a season can live in
the code field if you want one. The `_T<n>` tail is always appended rather than
typed, for the reason KelpQuest gives on its own copy of the field: the number
is added for you so transect 6 cannot be uploaded as transect 1 because
somebody edited half the id.

**Only codes with evidence behind them ship in the roster.** Centennial Park is
`CNL` because KelpQuest's own ids read `CNL_S24_T3`. Every other site is blank
on purpose — a guessed code travels into the telemetry and into the image
classification and nothing downstream will ever question it. Type one once on
the phone and it is remembered for that site. The Export screen says which
sites still have none.

#### The roster is a spreadsheet

`sites.csv` is three columns and a header:

```csv
region,site,code
Elliott Bay,Centennial Park,CNL
Elliott Bay,Magnolia,
```

Open it in Excel, or read it with `read.csv`, fill in the codes you know, save
it. `region` is only the group heading in the picker. A blank `code` is fine
and means the numbering runs across the whole day for that site until somebody
types one on the phone. `#` at the start of a line is a comment, the header is
skipped, and quoted fields are read properly — so a site called
`"Anacortes, Burrows Island"` survives a trip through a spreadsheet.

It is a separate file because the roster is the one part of this app that
somebody who is not editing the app needs to change: a season adds sites, a
site finally earns a code. There is deliberately **no second copy inside
`index.html`**. A baked-in fallback would keep the picker full when the file
cannot be read, and it would also be the copy that is quietly a season out of
date on the one day it got used. If the file is missing the picker says
`No sites.csv` and sends you to *Another site…*, which is honest and still
logs the day.

The file is in the service worker's precache list alongside `index.html`, so
with the network off it is exactly as available as the app itself. After you
edit it, a phone that already has the app picks it up on its second launch with
signal — the worker serves the cached copy and refreshes in the background.
Bumping `CACHE` in `sw.js` makes that the *next* launch instead, because a new
cache name throws the old shell away.

Projects are still a four-item list in `index.html`; there are four of them and
they do not change with the season.

**Edit** on any row opens the transect: retype a time (six digits, the colons
are added for you, the same as the desktop program's boxes), add pauses, fill in
target depth / altitude / speed / light / mode, write a note, or delete it. A
retyped time keeps the position and the epoch from the original press and is
flagged `times_edited`.

Fields there write through as you type, so the row behind the sheet stays in
step. **Save and close** keeps them. **Close without saving** — and Cancel, and
Escape, and the back gesture — put the transect back exactly as it was opened,
pauses added in the sheet included.

### Sites

The day's sites, with a map of them, each one's transects and anchor, and which
one is being logged to — **Log here** switches, **Logging here** is the current
one. Numbering restarts at each site; the site code is what keeps `CNL_T1`
apart from the next site's `T1`.

**Add another site** takes you to Setup with the site picker focused. It does
not create anything: the day holds no site until something is recorded about
one, so naming it, coding it, anchoring it or starting a transect in it is what
makes it exist, and backing out of Setup leaves nothing behind. Name it, give it a code, take its anchor, and **Log
transects at …** at the foot of that block brings you to the transects. It
used to ask for the name in a browser prompt and drop you straight at the
transects, which had two problems: the prompt was the last place in the app
where a site name was typed free-hand, bypassing the roster that exists to stop
one place being written four ways — and a standalone PWA is allowed to refuse
to show a prompt at all, in which case the button did nothing and said nothing.

### The maps

The map underneath is always the same thing: the fixes, their accuracy rings,
a metric grid, a scale bar and north, drawn on a canvas from what the app itself
knows. No library, no build step, nothing fetched to make it work.

That alone answers both questions asked of it. At the anchor — *is this the
position I think it is* — the answer is the distance to where this site was
anchored last time, drawn as hollow rings beside today's filled one. On the
Sites page — *where did the day go* — it is a scaled plot of the sites and
transect starts with the distances between them written underneath.

#### The basemap is an overlay, and it is opt-in

**Load a basemap** puts OpenStreetMap tiles under all of that. It is off until
somebody turns it on, and turning it on asks first, because two things are true
of it:

* **Asking for the tiles that cover a place tells `openstreetmap.org` roughly
  where this phone is.** That server is not ours. It is a small thing and it is
  the operator's call, not a default.
* **It needs signal the first time at each site**, which is exactly what Neah
  Bay does not have. Once a square has been fetched the service worker keeps it
  for good in a cache of its own — one that publishing a new version of the app
  does not clear — so a site loaded alongside the dock still draws months later
  with the network off.

A tile that does not arrive leaves its square empty and the grid carries on
underneath; the caption says so rather than letting a half-drawn map look
broken — *"No basemap squares yet — they need signal the first time at a
site."* Where tiles are drawn, `© OpenStreetMap contributors` is drawn with
them, as their licence requires.

The projection is Web Mercator, because the tiles are. Drawing Mercator tiles
into the flat local frame the map used before would stretch them by
1/cos(latitude) — half as tall again at 47° N — and the shoreline would sit
visibly wrong against the fixes. Over the few hundred metres a site covers
Mercator is locally isotropic, so a metre is a metre in both directions and the
scale bar stays honest.

A test matches braces to check that the one place a tile URL is built really is
inside the opt-in, so tiles cannot start being fetched by accident.

### Export

The end of the day in one place. **Checks** opens with the post-flight list —
moved here from the foot of Setup, because the last thing done on a dive does
not belong on the page you open before the first one — and then the app's own
audit of the file.

That audit lists what is wrong before it lists what to do about it — errors
(things `survey.py` will refuse, or that would file imagery wrongly) above
notes (things worth knowing). Then **Share**, which hands `surveys.json` to the
iOS/Android share sheet, or **Download**, which writes a dated copy, or **Copy
the JSON** as a last resort.
There is also a tab-separated row per transect for the team's flight-log
spreadsheet. Its note column carries what was typed on the transect's own Edit
screen followed by every timestamped note that falls inside it, each with its
time — the spreadsheet has one notes column and no way to hold a time of its
own.

## What it writes

Exactly the shape [`survey.py`](../rov_imagery_processing/rov_imagery_processing/survey.py)
reads — `sites`, each with `name` / `project` / `date` and a list of transects
carrying `start_tc`, `end_tc` and `pauses` — plus extra keys it does not read.

That is deliberate and is the nicest thing about the design. `SurveyPlan.from_json`
and `_transect_from` ignore keys they do not know ("Unknown keys are ignored, so
a file written by a newer version still opens here"), so one file can be both
the pipeline's input *and* the day's complete record. Nothing downstream has to
change, and nothing the operator collected is thrown away.

```jsonc
{
  "timezone": "America/Los_Angeles",
  "sites": [{
    "name": "...", "project": "...", "date": "2026-09-18",
    "transects": [{
      "name": "T1",                           // read by the pipeline
      "start_tc": "09:41:12",                 // read by the pipeline
      "end_tc": "09:56:48",                   // read by the pipeline
      "pauses": [{"start_tc": "...", "end_tc": "..."}],   // read by the pipeline

      "start_tc25": "09:41:12:18",            // the frame, for checking against the camera
      "start_epoch_ms": 1789749672720,        // the raw instant of the press
      "start_position": {"lat": 47.6251031, "lon": -122.3762214,
                         "accuracy_m": 4.8, "fix_age_s": 0.6, "source": "phone-gnss"},
      "end_position": null,                   // no usable fix at the press
      "targets": {"depth_m": 12.0, "altitude_m": 0.8, "speed_ms": 0.25,
                  "light_pct": 60, "mode": "alt-hold"},
      "notes": "..."                        // the paper log's notes row
    }],
    "anchor": {                             // the vessel's position for the day
      "lat": 47.6254333, "lon": -122.3762167, "accuracy_m": null,
      "dm": "47° 37.526′ N, 122° 22.573′ W",
      "source": "typed", "tc": "09:28:04"
    }
  }],
  "field_log": {
    "notes": [{                             // timestamped, day-level
      "tc": "10:14:11", "tc25": "10:14:11:07",
      "tag": "disarm", "text": "Cockpit disarmed.",
      "in_transect": "T2",                  // resolved at write time
      "position": {"lat": 47.6249604, "lon": -122.3760118, "accuracy_m": 6.4}
    }],
    "clock": { "cameras_synced_at_tc": "08:55:20",
               "cameras_synced_from_this_device": true,
               "hours_since_sync": 4.76,
               "server_offset_s": 0.3 },
    "vehicle": "Nereo", "vessel": "...", "personnel": "...",
    "versions": {"ardusub": "...", "blueos": "...", "cockpit": "..."},
    "preflight": {"Clean GoPros": true, ...},
    "postflight": {...},
    "checks_at_write": ["note: ..."]
  }
}
```

[`example_surveys.json`](example_surveys.json) is a full worked example. It is a
made-up day, kept as the fixture the tests check against `survey.py` — not a
record of any flight.

**Share** sends it as `surveys.json`, the name the flight folder has to hold.
Share goes straight to a destination you pick, so there is nothing to rename at
the other end. **Download** dates it instead —
`surveys_2026-12-08_CNL-P59.json`: the day, and the site codes it covers.

That split is deliberate rather than an inconsistency. A download has no
destination to pick. It lands in Downloads beside every other day's, and three
files called `surveys.json` become `surveys.json`, `surveys (1).json` and
`surveys (2).json` — at which point telling Tuesday from Wednesday means opening
them, and the mistake that invites, the wrong day dropped into a flight folder,
is one nothing downstream catches, because every time in it is plausible. The
cost is a rename on the way in, which the Export page says out loud under the
buttons. Codes are de-duplicated; four or more sites truncate to three and a
count.

### Getting it off the phone

There is no automatic route — nothing in the app uploads anywhere. Once a day:

* **Share** → OneDrive, AirDrop, Nearby Share, Teams, email. The best of the
  three, because the file keeps the name the flight folder needs.
* **Download** → the phone's Downloads, then off by cable or by whatever syncs
  that folder. Rename it to `surveys.json` on the way in.
* **Copy the JSON** → paste into a text editor on the laptop and save. Works
  with no connectivity at all.

Then, in ROV Flight Operations, choose the flight folder and press
**Transects → Import phone log…**. It takes the file under any name, keeps it
whole as `field_log.json`, and writes `surveys.json` from its times.

Without that button, it has to end up at the **top level of the flight folder**, named exactly
`surveys.json` — that is what `plan_path()` in `survey.py` looks for, and what
both desktop programs read when you point them at the folder. It will also read
a legacy `utc_plan.json` or `composite_plan.json` already sitting there, but it
only ever writes the current name.

## What it does not do

* **It is not a second source of truth for the camera clock.** If the cameras
  were synced from something else, so were the recordings, and the phone's times
  are only as close as the two devices happen to be.
* **It does not generate the Labs QR code.** See below.
* **It does not talk to the ROV, BlueOS, Cockpit or the DVL.** Target values are
  typed, as on paper.
* **It does not replace the paper log yet.** Until it has flown a few days,
  carry both and compare them.
* **The checks in the app are a copy of the ones in `survey.py`**, reimplemented
  in JavaScript. `survey.py` remains the authority and checks again when the
  file is opened. The copy exists because the deck is the only place where a
  wrong time can still be fixed from memory; a transect found to be wrong a week
  later is guesswork. The two can drift, and only the shared fixture catches it.

## Tests

```powershell
python field_log/test_field_log.py
```

Standard library only, a second or two, and it reads the two programs straight
off the checkout rather than installing them. It also runs in CI as the
`field-log` job of [`rov-programs-ci.yml`](../.github/workflows/rov-programs-ci.yml),
so a change to `survey.py` or `tc25.py` that breaks the phone fails there rather
than in the field. It checks that:

* the example opens as a `SurveyPlan` and validates clean;
* times and pauses survive the round trip, and the pause arithmetic agrees;
* the extra keys are carried without breaking `from_json`;
* a transect with no position still opens;
* the app downloads under `PLAN_FILENAME`;
* its TC-25 matches `rov_flight_ops.tc25.tc25` for every millisecond of a
  second, and truncates rather than rounds — with a source guard against
  someone "simplifying" `Math.floor` to `Math.round`, which would look harmless
  in review and would be wrong;
* the app never claims to correct the logged times;
* its two checklists are the printed field log's two checklists, item for item;
* every note tag in the example is one the app offers;
* each note's `in_transect` is where `survey.py` independently puts it, so the
  two cannot drift;
* a note tagged *not survey imagery* inside a transect sits inside one of that
  transect's pauses;
* `addNote` takes the instant before it opens the dialog;
* an anchor does not disturb the plan, and its degrees-and-minutes string is
  the same position as its decimal degrees, zero-padded as a plotter writes it;
* an anchor records whether it was measured or typed, and a measured one
  carries its accuracy;
* the basemap is off unless storage says otherwise, the one place a tile URL
  is built sits inside that check (verified by matching braces, not by hoping a
  regex lands right), and turning it on asks before it fetches anything;
* the tiles are credited when they are drawn;
* no mapping library came along, the tile server is the only outside host, and
  every `fetch` stays on this origin;
* a new version of the app does not throw the fetched tiles away;
* every file the app serves is in the service worker's offline shell, `sites.csv`
  included — the roster living in a separate file is only safe on a boat if the
  worker precaches it, and that failure would pass every test on land;
* the roster is read from `sites.csv` and nowhere else, so no stale copy of it
  hides in the HTML;
* every code in `sites.csv` can be an id — upper case, punctuation-free and
  unique, since two sites sharing a code would both claim a `_T1`;
* Centennial Park is still `CNL`, the one code KelpQuest's own ids pin down;
* the roster still mostly matches the flight record, so a wish list or a
  misspelling shows up, while a genuinely new site does not fail the suite;
* the roster reader handles a quoted field, because a spreadsheet writes them;
* a roster that fails to load says so in the picker rather than looking like an
  empty site list, and does not hold up the first paint;
* the picker's *Another site…* row can actually be picked — its sentinel has to
  survive the HTML parser, and once did not;
* the nav's four views and the four sections in the page are in the same order,
  so tabbing through them matches what the buttons say;
* the app opens on Transects however the nav is ordered, and a blank day opens
  on Setup;
* adding a site lands on Setup with the site unnamed, rather than asking in a
  `window.prompt` that a standalone PWA may refuse to show at all, and creates
  nothing until something is recorded about it;
* a day starts with no site at all, nothing puts the empty one back, a day
  stored by an older build loses its empty site on the way in — carrying the
  active and running indices with it — and no site holding nothing is written
  to the flight record or reported as a fault in it;
* nothing `load()` reaches on the way through is declared after
  `let S = load();`, because a `const` in its dead zone there throws, the catch
  turns it into a blank day, and the first save overwrites the real one;
* the space after a view's last control is at least a nav button tall, and the
  nav keeps a dead strip along its top — every view is a scroller whose next
  pixel down is the nav, so a thumb that overshoots a control the fold cut in
  half used to land on **Transects**;
* the way out is the last thing on Setup, below the pre-flight list rather than
  above it, leads to the transects, and names the site it is about to log to;
* the post-flight list is on Export under Checks and ahead of the app's own
  findings, Setup keeps the pre-flight one, each view builds the list it shows,
  and neither list fell out of the written file in the move;
* the *shared* file is built as `surveys.json` — the File's name, not the share
  sheet's title — while the *download* carries the date and the site codes, the
  button says which it is about to write, and the page says to rename it;
* and nothing is loaded from a CDN.

There is no JavaScript test runner in this repository, so the app's own logic —
the deck button, the editor, the renderers — is not unit-tested. That is the
main gap.

## Worth doing next

* **Fly it alongside the paper log** for a few days and compare. Nothing below
  matters until that has happened.
* **Generate the Labs QR code in the app.** This is the obvious next feature and
  would close the loop completely — the phone would set the cameras and log the
  times with no other device involved. It is not here because the payload format
  is not documented: GoPro's precision-time and QR-creator pages describe the
  form but never state the command string, and shipping a *guessed* encoder into
  field ops is exactly the failure this repository keeps warning about — a
  camera clock set wrong is invisible until the footage is cut. The format would
  have to be read out of the page's own JavaScript in
  [github.com/gopro/labs](https://github.com/gopro/labs) and verified against a
  real camera before this is worth writing. Opening the Labs page on the phone
  gets the same benefit today and risks nothing.
* **A JavaScript test runner**, so the deck logic is covered and not just the
  file contract.
* **Send the file to the laptop over Wi-Fi.** ROV Flight Operations can import
  it, but it still has to be carried there by cable or share sheet.
* **Read GPS time**, if the app ever goes native on Android. It would make the
  phone an independent time reference rather than one that has to agree with the
  cameras by construction. On iOS it is not exposed at all.
