"""What the phone writes must be what the pipeline reads.

The field log is a web app, and its tests cannot be: there is no JavaScript
runtime in this repository's CI. What *can* be tested, and is the part that
would hurt, is the contract between the app and everything downstream of it:

* the file it writes opens as a ``SurveyPlan`` and validates clean;
* the extra keys it carries -- positions, targets, notes, the flight's own
  metadata -- are ignored by ``survey.py`` rather than breaking it, which is
  the whole reason they can live in the same file;
* the name it writes is the name the flight folder has to hold;
* its TC-25 is the desktop program's TC-25, frame for frame;
* its checklists are the printed field log's checklists, so the paper and
  the phone cannot quietly diverge;
* and the anchor position it records reads the same in decimal degrees and in
  the degrees and minutes a chartplotter shows.

Run it with pytest, or on its own:

    python field_log/test_field_log.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
APP = HERE / "index.html"
EXAMPLE = HERE / "example_surveys.json"
FIELD_LOG_TEX = ROOT / "field_checklist" / "CCR_ROV_field_log.tex"

# The two programs are installed separately, so the tests reach them by path
# rather than assuming either is on sys.path.
sys.path.insert(0, str(ROOT / "rov_imagery_processing"))
sys.path.insert(0, str(ROOT / "rov_flight_ops"))

from rov_flight_ops.tc25 import tc25                                 # noqa: E402
from rov_imagery_processing.survey import (                          # noqa: E402
    PLAN_FILENAME,
    SurveyPlan,
    parse_hhmmss,
)


def app_source() -> str:
    return APP.read_text(encoding="utf-8")


# ---------------------------------------------------------------- the file


def example_plan() -> dict:
    """The fixture as the app wrote it, extra keys and all.

    SurveyPlan drops everything it does not use, so the ids, the site codes
    and the pause reasons are only visible in the raw file.
    """
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def test_example_opens_as_a_plan():
    plan = SurveyPlan.load(EXAMPLE)
    assert [s.name for s in plan.sites] == [
        "Centennial Park",
        "Elliott Bay Marina breakwater",
    ]
    assert plan.timezone == "America/Los_Angeles"


def test_example_validates_clean():
    """Nothing the app writes may need fixing before the pipeline will take it."""
    assert SurveyPlan.load(EXAMPLE).validate() == []


def test_times_survive_the_round_trip():
    t = SurveyPlan.load(EXAMPLE).sites[0].transects[0]
    assert t.start_tc == "09:41:12"
    assert t.end_tc == "09:56:48"
    assert t.duration_s() == parse_hhmmss("09:56:48") - parse_hhmmss("09:41:12")


def test_pauses_survive_the_round_trip():
    t = SurveyPlan.load(EXAMPLE).sites[0].transects[1]
    assert [(p.start_tc, p.end_tc) for p in t.pauses] == [("10:14:11", "10:16:40")]
    assert t.paused_s() == 149            # 10:14:11 -> 10:16:40
    assert t.active_s() == t.duration_s() - 149


def test_the_extra_keys_are_carried_but_ignored():
    """Positions, targets and notes ride along in the same file.

    ``SurveyPlan.from_json`` and ``_transect_from`` ignore keys they do not
    know, which is what lets one file be both the pipeline's input and the
    day's full record. If that ever stopped being true the app would have to
    write two files and keep them in step, so it is worth a test.
    """
    raw = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    assert raw["field_log"]["vehicle"] == "Nereo"
    assert raw["sites"][0]["transects"][0]["start_position"]["lat"]
    assert raw["sites"][0]["transects"][0]["targets"]["mode"] == "alt-hold"
    SurveyPlan.from_json(json.dumps(raw)).validate()   # must not raise


def test_a_transect_with_no_position_still_opens():
    """A fix is not always there; a transect time always is.

    T2's end was pressed with no usable fix. That must cost the position and
    nothing else -- the time is the part the pipeline needs.
    """
    raw = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    t2 = raw["sites"][0]["transects"][1]
    assert t2["end_position"] is None
    assert SurveyPlan.load(EXAMPLE).sites[0].transects[1].end_tc == "10:25:02"


def test_the_app_shares_the_name_the_flight_folder_needs():
    """Share hands the file to a destination somebody picks — OneDrive,
    AirDrop, Teams — so it goes out under the name the flight folder has to
    hold, and there is no rename at the other end to forget.
    """
    assert PLAN_FILENAME == "surveys.json"
    src = app_source()
    assert f"const planName = () => '{PLAN_FILENAME}';" in src, (
        f"the shared file must be named {PLAN_FILENAME}: that is the name "
        f"rov_imagery_processing looks for at the top of a flight folder")

    # The name that matters is the one the File is built with, not the title
    # on the share sheet, and not whatever else in here mentions a name.
    share = block_after(src, "async function shareFile() {")
    built = re.search(r"new File\(\[text\], (\w+)\(\)", share)
    assert built and built.group(1) == "planName", (
        "the shared file is not built with planName(); the share sheet's title "
        "is not what lands on the other machine")

    # A phone that cannot share files falls back to a download, and that is a
    # download like any other -- it piles up in the same folder.
    fallback = re.search(r"downloadFile\([^;]*;", share)
    assert fallback and "downloadName()" in fallback.group(0),         "the fallback download is not dated"


def test_a_download_is_dated_so_two_days_cannot_be_confused():
    """A download has no destination to be picked, so it piles up.

    Every day's file is called surveys.json, and a Downloads folder holding
    three of them holds surveys.json, surveys (1).json and surveys (2).json.
    Telling Tuesday from Wednesday then means opening them, and the failure
    it invites — the wrong day dropped into a flight folder — is one nothing
    downstream would ever catch: the times are all plausible. So the date
    goes in the name, and the day's site codes after it, and the file is
    recognisable without being opened.
    """
    src = app_source()
    body = block_after(src, "function downloadName() {")
    assert "S.date" in body, "the download name carries no date"
    assert "siteCode" in body, "the download name carries no site code"
    assert ".json" in body, "the download stopped being a .json"

    wiring = re.search(r"\$\('#btn-download'\)\.addEventListener\([^;]*;", src).group(0)
    assert "downloadName()" in wiring and "planName()" not in wiring,         "the Download button still writes the undated name"

    ex = block_after(src, "function renderExport() {")
    assert "downloadName()" in ex,         "the button does not say which file it is about to write"

    # The cost of dating it is a rename on the way in, and that is exactly the
    # step somebody standing on a dock forgets.
    assert "Rename a dated one back to" in src,         "nothing on the page says the dated file has to be renamed in the end"


def test_transect_names_are_unique_across_the_day():
    """Two sites in a day must not both produce a T1.

    Imagery is filed by transect name alone, so a repeat silently merges two
    transects into one folder, and survey.py refuses the day outright. The
    numbers now restart at each site, which is how the programme writes them
    -- so it is the site code, and only the site code, keeping CNL_T1 apart
    from EBM_T1.
    """
    names = [t.name for s in SurveyPlan.load(EXAMPLE).sites for t in s.transects]
    assert names == ["CNL_T1", "CNL_T2", "EBM_T1"]
    assert len(set(names)) == len(names)

    # strip the codes off and the day collapses: that is what they are for
    bare = [n.split("_", 1)[1] for n in names]
    assert len(set(bare)) < len(bare)


# ------------------------------------------------------------ the anchor


def degrees_decimal_minutes(lat: float, lon: float) -> str:
    """The app's fmtDM, transcribed, so the two can be compared.

    Degrees and decimal minutes is what a chartplotter shows and what gets
    read aloud on a boat, so it is the form that has to be right. Written out
    here rather than imported because the app's copy is JavaScript.
    """
    def one(v: float, pos: str, neg: str) -> str:
        hemisphere = neg if v < 0 else pos
        a = abs(v)
        d = int(a)
        m = (a - d) * 60
        return f"{d}° {f'{m:.3f}'.rjust(6, '0')}′ {hemisphere}"

    return f"{one(lat, 'N', 'S')}, {one(lon, 'E', 'W')}"


def example_anchors() -> list[dict]:
    raw = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    return [s["anchor"] for s in raw["sites"]]


def test_an_anchor_does_not_disturb_the_plan():
    """The anchor is extra too.

    ``Site`` is built from name, project and date; anything else on the site
    is ignored. So the vessel's position for the day rides in the same file
    as the transect times.
    """
    assert len(example_anchors()) == 2
    assert SurveyPlan.load(EXAMPLE).validate() == []


def test_the_degrees_and_minutes_agree_with_the_decimal_degrees():
    """The two forms in the file are one position written twice.

    They are both written by the app, from the same number, and the one a
    person reads off the page is the minutes. If the conversion were wrong,
    the file would disagree with itself and the wrong one would be believed.
    """
    for a in example_anchors():
        assert a["dm"] == degrees_decimal_minutes(a["lat"], a["lon"]), a


def test_minutes_are_zero_padded():
    """Single-digit minutes get a leading zero.

    A plotter writes 47 05.120 N, never 47 5.120 N, and a log that drops the
    zero is a log somebody has to squint at.
    """
    assert degrees_decimal_minutes(47.0853, -122.0853).startswith(
        "47° 05.118′ N")


def test_an_anchor_says_where_it_came_from():
    """Typed and measured positions are not the same evidence.

    One came off the phone's GNSS with an accuracy figure; the other was read
    off the vessel's plotter and copied by hand. Which is which has to survive
    into the file, because only one of them can be checked afterwards.
    """
    sources = {a["source"] for a in example_anchors()}
    assert sources == {"typed", "phone-gnss"}
    for a in example_anchors():
        if a["source"] == "phone-gnss":
            assert a["accuracy_m"] is not None, "a measured fix should carry its accuracy"


def block_after(src: str, opener: str) -> str:
    """The braced block that `opener` starts, by counting braces."""
    at = src.index(opener)
    depth = 0
    for i in range(at, len(src)):
        if src[i] == "{":
            depth += 1
        elif src[i] == "}":
            depth -= 1
            if depth == 0:
                return src[at:i + 1]
    raise AssertionError(f"{opener!r} is never closed")


def test_the_basemap_is_off_until_someone_turns_it_on():
    """Opt-in, and off by default.

    Asking for the tile that covers a place tells the server serving it
    roughly where the boat is, and that server is not ours. So no tile URL may
    be built anywhere except inside the check that the operator said yes --
    which is verified here by matching braces rather than by hoping an
    indented regex lands in the right place.
    """
    src = app_source()
    assert "const basemapOn = () => store.get(BASEMAP_KEY) === 'on';" in src, (
        "the basemap must be off unless storage says 'on'"
    )
    assert src.count("${TILE_HOST}") == 1, "a tile URL is built in more than one place"

    drawing = block_after(src, "function drawMap(")
    guarded = block_after(drawing, "if (basemapOn()) {")
    assert "${TILE_HOST}" in guarded, (
        "the tile URL is built outside `if (basemapOn())`, so tiles would be "
        "fetched before anyone opted in"
    )


def test_turning_the_basemap_on_asks_first():
    """And the asking says what the trade is, not just 'are you sure'."""
    m = re.search(r"^function toggleBasemap\(\) \{(.*?)^\}", app_source(), re.S | re.M)
    assert m, "toggleBasemap not found"
    body = m.group(1)
    on = body.index("'on'")
    assert "confirm(" in body and body.index("confirm(") < on, (
        "the basemap is switched on before anything is asked"
    )
    assert "openstreetmap.org" in body, "the prompt should name who is being asked for tiles"


def test_the_tiles_are_credited_when_they_are_drawn():
    """Required by the tiles' licence whenever one is on screen."""
    src = app_source()
    assert "© OpenStreetMap contributors" in src or "OpenStreetMap contributors" in src
    assert "if (drawn) {" in src, "the credit should be drawn only when a tile was"
    assert "g.fillText(OSM_CREDIT" in src


def test_no_mapping_library_came_with_it():
    """The tiles are drawn onto the same canvas as everything else.

    A mapping library would be a CDN dependency, which is the one thing a
    boat cannot afford, and the app would stop being one file.
    """
    low = app_source().lower()
    for giveaway in ("leaflet", "mapbox", "maplibre", "openlayers", "google.com/maps"):
        assert giveaway not in low, f"{giveaway!r} crept in"


def test_the_tile_server_is_the_only_outside_host():
    """Everything else the app touches is its own.

    The GoPro Labs page is a link the operator taps, not something fetched.
    """
    allowed = {"tile.openstreetmap.org", "gopro.github.io"}
    hosts = set(re.findall(r"https?://([A-Za-z0-9.-]+)", app_source()))
    assert hosts <= allowed, f"unexpected hosts: {sorted(hosts - allowed)}"

    fetched = re.findall(r"fetch\(\s*[`'\"]([^`'\"]*)", app_source())
    for url in fetched:
        assert url.startswith("./"), f"fetch({url!r}) leaves this origin"


def test_the_map_still_draws_with_no_basemap():
    """It is an overlay on the real map, not the map itself.

    The fixes, the grid, the scale bar and the distances are what answer the
    question; the tiles are a convenience that is absent exactly where the
    surveys are.
    """
    src = app_source()
    assert "there is no coastline on this" in src
    assert "they need signal the first time at a site" in src, (
        "a half-loaded basemap has to say so rather than looking broken"
    )


def test_the_shell_update_does_not_throw_the_tiles_away():
    """Tiles are expensive to get and cheap to keep.

    A site loaded with signal has to still draw months later, so publishing a
    new version of the app must not clear them.
    """
    sw = (HERE / "sw.js").read_text(encoding="utf-8")
    sweep = re.search(r"\.filter\(\(k\) => ([^)]*)\)", sw, re.S)
    m = sweep
    assert m, "the activate handler's cache sweep was not found"
    assert "TILES" in m.group(1), "the sweep would delete the tile cache"


def test_the_tile_cache_is_separate_from_the_shell():
    sw = (HERE / "sw.js").read_text(encoding="utf-8")
    assert re.search(r"const CACHE = '[^']+'", sw)
    assert re.search(r"const TILES = '[^']+'", sw)
    shell = re.search(r"const CACHE = '([^']+)'", sw).group(1)
    tiles = re.search(r"const TILES = '([^']+)'", sw).group(1)
    assert shell != tiles


# ---------------------------------------------------------------- notes


def app_note_tags() -> dict[str, bool]:
    """The app's tag table: id -> whether it means surveying stopped."""
    m = re.search(r"^const NOTE_TAGS = \[(.*?)^\];", app_source(), re.S | re.M)
    assert m, "NOTE_TAGS not found in index.html"
    tags = {}
    for line in m.group(1).splitlines():
        got = re.search(r"id: '([^']+)'", line)
        if got:
            tags[got.group(1)] = "pause: true" in line
    assert tags, "no tags parsed out of NOTE_TAGS"
    return tags


def example_notes() -> list[dict]:
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))["field_log"]["notes"]


def test_notes_ride_along_without_breaking_the_plan():
    """A timestamped note is extra, like the positions and the targets.

    They live under ``field_log`` rather than inside a transect because the
    useful ones happen *between* transects -- the ROV disarms on the way back
    up. survey.py never sees them, and must not care that they are there.
    """
    assert len(example_notes()) == 4
    assert SurveyPlan.load(EXAMPLE).validate() == []


def test_every_note_tag_is_one_the_app_offers():
    offered = app_note_tags()
    for n in example_notes():
        if n["tag"] is not None:
            assert n["tag"] in offered, f"{n['tag']} is not in NOTE_TAGS"


def test_a_note_is_placed_in_the_transect_that_contains_it():
    """``in_transect`` is resolved when the file is written; check the arithmetic.

    Recomputed here from survey.py's own view of each transect rather than
    trusting what the app wrote, so a drift between the two shows up as a
    failure instead of as a note filed against the wrong transect.
    """
    plan = SurveyPlan.load(EXAMPLE)
    by_name = {t.name: t for s in plan.sites for t in s.transects}

    for n in example_notes():
        at = parse_hhmmss(n["tc"])
        holding = [
            name for name, t in by_name.items()
            if t.start_s() <= (at + 86400 if at < t.start_s() else at) <= t.end_s()
        ]
        assert holding == ([n["in_transect"]] if n["in_transect"] else []), (
            f"the note at {n['tc']} says in_transect={n['in_transect']!r}, "
            f"but survey.py puts it in {holding}"
        )


def test_a_note_saying_surveying_stopped_sits_inside_a_pause():
    """The two features have to agree.

    A note reading "Cockpit disarmed" inside a transect whose pauses do not
    cover that moment means the minute is still filed as survey imagery --
    the contradiction the app offers to resolve at the moment it is logged,
    and warns about on the export screen if the offer was declined.
    """
    stops = {k for k, pauses in app_note_tags().items() if pauses}
    assert stops, "no tag is marked as stopping the surveying"
    by_name = {t.name: t for s in SurveyPlan.load(EXAMPLE).sites for t in s.transects}

    checked = 0
    for n in example_notes():
        if n["tag"] not in stops or not n["in_transect"]:
            continue
        t = by_name[n["in_transect"]]
        at = parse_hhmmss(n["tc"])
        at = at + 86400 if at < t.start_s() else at
        assert any(a <= at <= b for a, b in t.pause_spans()), (
            f"{t.name} has a {n['tag']} note at {n['tc']} that no pause covers"
        )
        checked += 1
    assert checked, "the example should exercise at least one of these"


def test_the_time_is_stamped_before_the_text_is_typed():
    """The invariant the whole feature rests on.

    Stamping when the note is *saved* would fold however long it took to find
    the words into the timestamp -- which is the error this app exists to
    remove. ``addNote`` must take the instant first and open the dialog after.
    """
    m = re.search(r"^function addNote\(\) \{(.*?)^\}", app_source(), re.S | re.M)
    assert m, "addNote not found in index.html"
    body = m.group(1)
    assert "stamp(Date.now())" in body
    assert body.index("stamp(Date.now())") < body.index("openNote(")


# ---------------------------------------------------------------- the clock


def frame_of(ms: int) -> int:
    """The app's formula, transcribed: Math.floor(ms * 25 / 1000)."""
    return int(ms * 25 // 1000)


def test_frames_match_the_desktop_program():
    """Every millisecond of a second, against rov_flight_ops.tc25.

    The phone and the laptop show the operator the same clock or they are
    worse than useless -- a half-second disagreement at the boundary is
    exactly the kind of thing nobody notices until a transect is cut wrong.
    """
    from datetime import datetime

    for ms in range(1000):
        when = datetime(2026, 9, 18, 13, 37, 31, ms * 1000)
        assert tc25(when) == f"13:37:31:{frame_of(ms):02d}", ms


def test_frames_truncate_rather_than_round():
    """39 ms is still frame 0; 40 ms is frame 1.

    Rounding would put the display half a frame ahead of the camera's.
    """
    assert frame_of(0) == 0
    assert frame_of(39) == 0
    assert frame_of(40) == 1
    assert frame_of(999) == 24


def test_the_app_still_uses_that_formula():
    """A regression guard on the one line that must not be 'simplified'.

    ``Math.round`` here would look harmless in review and would be wrong.
    """
    src = app_source()
    assert "Math.floor(ms * 25 / 1000)" in src, (
        "frameOf must truncate at 25 fps, exactly as rov_flight_ops/tc25.py does"
    )
    assert "Math.round(ms * 25" not in src


def test_the_app_does_not_correct_the_logged_times():
    """The clock check informs; it never adjusts.

    The cameras were set from the uncorrected clock, so a time 'corrected'
    against a time server would no longer match the footage. The desktop
    program makes the same promise in tc25.py.
    """
    src = app_source()
    assert "NOT corrected by it" in src


# ----------------------------------------------------- paper and phone agree


def tex_checklists() -> tuple[list[str], list[str]]:
    """The printed field log's two gates, in order."""
    tex = FIELD_LOG_TEX.read_text(encoding="utf-8")
    pre_at = tex.index(r"\checklist{Algae}{PRE-FLIGHT}")
    post_at = tex.index(r"\checklist{Coral}{POST-FLIGHT}")
    item = re.compile(r"\\inum\{(\d+)\}([^\\]+?)\\hfill")

    def items(chunk: str) -> list[str]:
        found = item.findall(chunk)
        assert [int(n) for n, _ in found] == list(range(1, len(found) + 1))
        return [text.strip() for _, text in found]

    return items(tex[pre_at:post_at]), items(tex[post_at:])


def app_checklists() -> tuple[list[str], list[str]]:
    """The app's two gates, read out of its PRE and POST arrays."""
    src = app_source()

    def items(name: str) -> list[str]:
        m = re.search(rf"^const {name} = \[(.*?)^\];", src, re.S | re.M)
        assert m, f"{name} not found in index.html"
        return re.findall(r"'([^']+)'", m.group(1))

    return items("PRE"), items("POST")


def test_the_phone_lists_the_same_pre_flight_steps_as_the_paper():
    assert app_checklists()[0] == tex_checklists()[0]


def test_the_phone_lists_the_same_post_flight_steps_as_the_paper():
    assert app_checklists()[1] == tex_checklists()[1]


# ------------------------------------------------------------------ offline


def test_the_shell_caches_every_file_the_app_needs():
    """A boat has no signal. Anything missing from the shell is a blank screen."""
    sw = (HERE / "sw.js").read_text(encoding="utf-8")
    cached = set(re.findall(r"'\./([^']*)'", sw))
    for name in ("index.html", "manifest.webmanifest", "icon.svg"):
        assert name in cached, f"{name} is not in the service worker's shell"
    for f in HERE.glob("*"):
        if f.suffix in (".html", ".webmanifest", ".svg") and f.name not in cached:
            raise AssertionError(f"{f.name} is served but not cached: it would be "
                                 f"missing offline. Add it to SHELL in sw.js.")


def test_the_app_is_one_file_with_no_outside_dependencies():
    """Nothing is fetched from a CDN: on deck there is nothing to fetch from."""
    src = app_source()
    outside = re.findall(r'(?:src|href)="(https?://[^"]+)"', src)
    assert outside == [], f"the app would try to load {outside} with no network"


# ------------------------------------------------- the way out of a sheet


def test_the_transect_sheet_has_a_way_out_that_is_not_delete():
    """It once had only Delete, and that is a trap.

    The sheet's header carried the only Done button, and in dark mode it was
    white text on a bar that was also white, so the whole header read as a
    blank strip. What was left on screen was Delete -- the one control that
    destroys the times. A way to keep the edits and a way to abandon them both
    belong in the body, where the thumb already is.
    """
    body = block_after(app_source(), "function openSheet(row) {")
    assert 'id="s-save"' in body, "no Save in the transect sheet"
    assert 'id="s-cancel"' in body, "no way to leave without saving"
    assert "Save and close" in body
    assert "Close without saving" in body
    # and Delete is not the first thing the thumb meets
    assert body.index('id="s-save"') < body.index('id="s-delete"')


def test_leaving_the_transect_sheet_without_saving_puts_it_back():
    """Fields in there write through as they are typed.

    That is deliberate -- the row behind the sheet stays in step -- but it
    means 'close without saving' cannot just close: it has to restore. The
    copy is taken on open, and everything that closes the sheet other than
    Save or Delete runs it.
    """
    src = app_source()
    body = block_after(src, "function openSheet(row) {")
    assert "JSON.parse(JSON.stringify(t))" in body, "the sheet keeps no copy to restore"
    assert "sheetRevert = () =>" in body

    saver = block_after(body, "$('#s-save').addEventListener('click', () => {")
    assert "sheetRevert = null" in saver, "Save must not undo itself on the way out"

    deleter = block_after(body, "$('#s-delete').addEventListener('click', () => {")
    assert "sheetRevert = null" in deleter, "a deleted transect must not come back"

    assert "$('#sheet').addEventListener('close'" in src,         "Escape and the back gesture would then keep half-made edits"


def test_a_tag_does_not_close_the_note_sheet():
    """Tapping Observation used to save the note and shut the sheet.

    Two taps and no keyboard, which was the point -- but it shut the sheet on
    everyone who tapped Observation meaning to then write down what they had
    observed, and that is most of the times anyone reaches for it. The tag
    selects; Save note is the one way out.
    """
    chips = block_after(app_source(), "function paintChips() {")
    handler = block_after(chips, "b.addEventListener('click', () => {")
    assert "saveNote()" not in handler,         "picking a tag closes the sheet before the note can be written"
    assert "paintChips()" in handler, "the tag must at least show as picked"


# --------------------------------------------------------------- the theme


def css_palettes():
    """The light and dark variable maps, with var() references resolved."""
    css = app_source()
    blocks = re.findall(r":root\s*\{([^}]*)\}", css)
    assert len(blocks) == 2, f"expected a light and a dark :root, found {len(blocks)}"

    def parse(text):
        return dict(re.findall(r"(--[a-z-]+)\s*:\s*([^;]+);", text))

    light = parse(blocks[0])
    dark = {**light, **parse(blocks[1])}

    def resolved(m):
        out = {}
        for k, v in m.items():
            seen = 0
            while v.startswith("var(") and seen < 5:
                v = m[v[4:v.index(")")]].strip()
                seen += 1
            out[k] = v.strip()
        return out

    return resolved(light), resolved(dark)


def contrast(hex_a: str, hex_b: str) -> float:
    """WCAG contrast ratio between two #rrggbb colours."""
    def lum(h):
        h = h.lstrip("#")
        ch = []
        for i in (0, 2, 4):
            c = int(h[i:i + 2], 16) / 255
            ch.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
        return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]
    a, b = lum(hex_a), lum(hex_b)
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def test_white_ink_never_sits_on_a_white_bar():
    """The bug that stranded someone in the transect sheet.

    One variable, --head, was doing two jobs: ink for headings on the page,
    and the fill of bars that white text sits on. In dark mode headings go
    white -- correct for ink, fatal for a bar, and the sheet's header and its
    only exit vanished. The jobs are now --head and --headbg, and --headbg has
    to stay dark enough for white text in both palettes.
    """
    css = app_source()
    assert "background: var(--head);" not in css,         "--head is ink; a bar that white text sits on must use --headbg"

    for name, palette in zip(("light", "dark"), css_palettes()):
        bar = palette["--headbg"]
        assert re.fullmatch(r"#[0-9A-Fa-f]{6}", bar), f"--headbg is {bar!r} in {name}"
        ratio = contrast(bar, "#FFFFFF")
        assert ratio >= 4.5,             f"white on --headbg is {ratio:.1f}:1 in {name} mode; 4.5:1 is the floor"


def test_a_time_is_never_cut_off_on_a_phone():
    """hh:mm:ss at arm's length is the point of the whole app.

    Two time fields side by side in a dialog on a 375 px screen leave about
    90 px for eight monospaced digits, and the start time renders as '12:3'.
    Every grid holding a pair of time fields stacks below 520 px instead.
    """
    src = app_source()
    assert "@media (max-width: 520px) { .grid2.times" in src,         "nothing stacks the time pairs on a narrow screen"

    for m in re.finditer(r'class="(grid2[^"]*)"', src):
        block = src[m.end():m.end() + 400]
        pair = block[:block.index("</div>")] if "</div>" in block else block
        if "timeField(" in pair:
            assert "times" in m.group(1),                 f'a grid of time fields is missing the "times" class: {m.group(1)!r}'


# ------------------------------------------------------- site and transect ids


def test_transect_numbers_restart_at_each_site():
    """What the site code is for.

    The programme writes CNL_T1 for Centennial Park transect 1 and starts
    again at T1 at the next site. Without the code that is a duplicate name
    and survey.py refuses the day -- which is why the numbering used to run
    straight through, and why the ids did not match the ones the analysis
    side uses.
    """
    plan = example_plan()
    seen = []
    for site in plan["sites"]:
        numbers = [t["transect_number"] for t in site["transects"]]
        assert numbers == list(range(1, len(numbers) + 1)), \
            f"{site['name']} numbers {numbers}, not 1..n"
        seen.append(site["site_code"])
    assert len(set(seen)) == len(seen), "two sites share a code; their ids would collide"


def test_the_ids_parse_the_way_kelpquest_parses_them():
    r"""KelpQuest reads the id, not our intentions about it.

    `telemetry.py` takes the site code off the front with
    ``transect_id.split("_")[0]`` and the number off the back with
    ``_T(\d+)$``. An id this app writes has to survive both, or the site
    silently becomes whatever the first underscore-separated word happens
    to be.
    """
    tail = re.compile(r"_T(\d+)$", re.IGNORECASE)
    for site in example_plan()["sites"]:
        for t in site["transects"]:
            tid = t["transect_id"]
            assert tid == t["name"], "the id and the name must not drift apart"
            m = tail.search(tid)
            assert m, f"{tid!r} has no _T<n> tail; KelpQuest reads no number from it"
            assert int(m.group(1)) == t["transect_number"]
            assert tid.split("_")[0] == t["site_code"] == site["site_code"], \
                f"{tid!r} would be filed under site {tid.split('_')[0]!r}"


def test_a_site_with_no_code_keeps_numbering_across_the_day():
    """The fallback has to stay, and has to stay the safe one.

    Numbers may only restart when something else keeps them apart. With no
    code there is nothing, and two sites both holding a T1 is the one thing
    survey.py rejects outright -- it rejects it because that day happened.
    """
    body = block_after(app_source(), "function nextName() {")
    assert "if (code) {" in body, "nextName no longer branches on the site code"
    coded, fallback = body.split("if (code) {", 1)[1].split('\n  }\n', 1)

    assert "s.transects" in coded, "the coded branch should count within this site"
    assert "return transectId(code," in coded, \
        "a coded site must get a code-prefixed id, or nothing keeps the sites apart"

    assert "allTransects()" in fallback, "the fallback must still count across the day"
    assert "transectId(code" not in fallback, "the fallback has no code to use"


SITES_CSV = HERE / "sites.csv"


def roster_rows() -> list[dict]:
    """sites.csv as Python's csv module reads it.

    Which is also how Excel, and R's ``read.csv``, and the app's own reader
    read it -- that agreement is the whole reason the roster is a CSV. If
    this helper raises, the file is malformed and none of them would agree.
    """
    import csv
    with SITES_CSV.open(encoding="utf-8-sig", newline="") as fh:
        rows = [r for r in csv.reader(fh) if r and not r[0].lstrip().startswith("#")]
    head, *body = rows
    assert [c.strip() for c in head[:3]] == ["region", "site", "code"], \
        f"sites.csv header should be region,site,code; found {head}"
    return [
        {"region": r[0].strip(), "site": r[1].strip(),
         "code": (r[2].strip() if len(r) > 2 else "")}
        for r in body if len(r) > 1 and r[1].strip()
    ]


def app_code() -> str:
    """index.html with its comments stripped out.

    For the tests that must not match prose. Crude -- it cannot tell a ``//``
    inside a string from a comment -- but all that is asked of it is that the
    site names inside the roster's own explanation do not read as a second
    roster.
    """
    src = re.sub(r"/\*.*?\*/", " ", app_source(), flags=re.S)
    return re.sub(r"^\s*//.*$", " ", src, flags=re.M)


def test_the_roster_is_a_file_and_not_the_app():
    """Adding a site must not mean editing 130 kB of HTML.

    The roster is the one part of this app that somebody who is not editing
    the app has to change: a season adds sites, a site finally earns a code.
    So it is a spreadsheet sitting next to index.html.

    And there is deliberately no copy of it left inside index.html. A
    baked-in fallback list would be tempting -- it would keep the picker full
    on a file:// page -- but it would also be the copy that is quietly a
    season out of date, and it would be the one in use on exactly the day
    somebody opened the app the wrong way.
    """
    assert SITES_CSV.exists(), "sites.csv is gone"
    rows = roster_rows()
    assert len(rows) > 20, f"the roster lost its sites; {len(rows)} left"

    src = app_code()
    assert "SITE_ROSTER = []" in src, \
        "the roster is no longer read from the file at startup"
    planted = sorted({r["site"] for r in rows if r["site"] in src})
    assert not planted, f"index.html still carries its own copy of {planted}"


def test_the_roster_codes_are_usable_as_ids():
    """What the spreadsheet holds has to survive becoming an id.

    This test used to assert the exact set of codes, which was right while
    the roster was source that only this repository edited, and is wrong now
    the file exists precisely so that somebody can go and fill those codes
    in. So what is checked is no longer *which* codes are there but that
    every one of them can be an id.

    Upper case and punctuation-free, because ``cleanCode`` strips anything
    else and a code that gets silently rewritten is a code that no longer
    matches the one in the telemetry. Unique, because the numbering restarts
    at each site: two sites sharing a code both produce a T1, and
    ``survey.py`` rejects the day for a duplicate transect name.
    """
    rows = roster_rows()

    for r in rows:
        if not r["code"]:
            continue
        assert re.fullmatch(r"[A-Z0-9]+(_[A-Z0-9]+)*", r["code"]), (
            f"{r['site']} has code {r['code']!r}; a code has to survive "
            f"cleanCode unchanged -- upper case, digits and _ only")

    codes = [r["code"] for r in rows if r["code"]]
    dupes = sorted({c for c in codes if codes.count(c) > 1})
    assert not dupes, (
        f"two sites share the code {dupes}; numbering restarts per site, so "
        f"both would claim the same _T1 and the day would be rejected")

    names = [r["site"] for r in rows]
    twice = sorted({n for n in names if names.count(n) > 1})
    assert not twice, f"{twice} is on the roster twice"


def test_centennial_park_keeps_the_code_kelpquest_knows_it_by():
    """The one code with evidence behind it must not drift.

    CNL is not a choice this repository gets to make: KelpQuest's own ids
    already read CNL_S24_T3, and anything logged under another code for
    Centennial Park joins to nothing. Every other code in the file is blank
    until somebody who knows fills it in -- a guessed code is worse than no
    code, because it travels into the telemetry and into the image
    classification and nothing downstream ever questions it.
    """
    codes = {r["site"]: r["code"] for r in roster_rows()}
    assert codes.get("Centennial Park") == "CNL", \
        f"Centennial Park is CNL in KelpQuest's ids; sites.csv says " \
        f"{codes.get('Centennial Park')!r}"


def test_the_roster_stays_grounded_in_the_flight_record():
    """The roster came out of the flight log and should still mostly be it.

    Not all of it. sites.csv exists to be edited, and a season's first visit
    to a new place is a legitimate row that no flight record can yet contain.
    What this catches is the other thing: a wish list pasted in wholesale, or
    a name misspelt so that it joins to nothing downstream. Hence a
    proportion rather than a rule, and a failure that names the strangers so
    a typo is obvious on sight.
    """
    log = ROOT / "survey_log" / "ROV_survey_flights.csv"
    if not log.exists():                       # not every checkout has it
        return
    import csv
    with log.open(encoding="utf-8-sig") as fh:
        flown = {(r["location"] or "").strip() for r in csv.DictReader(fh)}
    rows = roster_rows()
    strangers = sorted(r["site"] for r in rows if r["site"] not in flown)
    assert len(strangers) <= len(rows) // 5, (
        f"{len(strangers)} of {len(rows)} roster sites appear in no flight "
        f"record: {strangers}")


def test_the_roster_reader_is_a_csv_reader():
    """A spreadsheet quotes, so the reader has to unquote.

    The file is meant to be opened in Excel, and the moment a site is called
    ``Anacortes, Burrows Island`` Excel writes that field back wrapped in
    quotes. A split on commas turns it into two half-sites and drops the
    code, and does so silently, in the one list the operator is trusting to
    be the easy path.
    """
    body = block_after(app_source(), "function parseSiteCsv(text) {")
    for naive in (".split(',')", '.split(",")', ".split(/,/"):
        assert naive not in body, \
            f"{naive} in the reader loses any site name with a comma in it"
    assert "quoted" in body, "nothing in the reader tracks a quoted field"


def test_the_roster_is_there_when_the_network_is_not():
    """Moving the roster out of index.html moved it out of the app's reach.

    index.html survives a day with no signal because the worker precaches
    it. sites.csv now has to be precached too, or the first launch on a boat
    comes up with an empty site picker having worked perfectly on the dock --
    the worst version of this failure, because it passes every test on land.

    The cache name has to move with it: that is what makes a phone already
    holding the old shell throw it away and fetch the new file.
    """
    sw = (HERE / "sw.js").read_text(encoding="utf-8")
    shell = sw.split("const SHELL = [", 1)[1].split("]", 1)[0]
    assert "'./sites.csv'" in shell, "sites.csv is not precached for offline"

    ver = re.search(r"const CACHE = 'ccr-field-log-v(\d+)'", sw)
    assert ver and int(ver.group(1)) >= 3, (
        "the cache name must be bumped when a shell file is added, or a phone "
        "holding the old shell never goes looking for sites.csv")


def test_a_roster_that_does_not_arrive_says_so():
    """An empty picker must not read as a short picker.

    The roster is fetched now, so it can fail: a file:// page makes no fetch
    at all, and a deploy can drop the file. Both leave the site list empty,
    and an empty list still headed "Choose a site" reads as the app being
    broken rather than one file being absent. So the prompt carries the
    state, and the way round it -- typing the site -- stays one tap away.
    """
    body = block_after(app_source(), "function paintChoices() {")
    assert "No sites.csv" in body, "a missing roster is never named to the operator"
    assert "Another site" in body, "the way round a missing roster is not offered"

    # Not just "the words are in the function somewhere": the prompt has to be
    # chosen from the state and then actually handed to the picker. Checking
    # for the strings alone passes happily on a prompt computed and dropped.
    stmt = body.split("const sitePrompt =", 1)[1].split(";", 1)[0]
    assert "rosterState" in stmt,         "the site prompt is a constant; nothing makes it follow the roster"
    assert "opt('', sitePrompt)" in body,         "the prompt is worked out and then not given to the picker"

    load = block_after(app_source(), "async function loadRoster() {")
    assert "rosterState = 'missing'" in load, "a failed fetch leaves no state behind"
    assert "rosterState = 'ok'" in load, "a good fetch leaves no state behind"
    assert "paintChoices()" in load, "the roster arrives and nothing repaints"


def test_the_pickers_other_row_can_actually_be_picked():
    """The sentinel on that row has to survive the HTML parser.

    The options are written with innerHTML, and the HTML parser replaces a
    NULL with U+FFFD. A '\u0000other' sentinel therefore came back off the
    select as something it had never been set to, every ``!== OTHER`` test was
    always true, and choosing "Another site..." did not open the box to type
    one in: it recorded U+FFFD-other as the name of a site, and the remembered
    list on the phone grew an entry that nobody could have typed.

    That row is the whole way round the roster, and the roster now lives in a
    file that can be absent, so it is not allowed to be the broken one.
    """
    src = app_source()
    found = re.search(r"const OTHER = '([^']*)';", src)
    assert found, "the sentinel is gone"
    raw = found.group(1)
    # Printable ASCII *and spelt* as printable ASCII. An escape in the literal
    # is the bug all over again: '\u0000other' reads as perfectly innocent
    # source, and the character it denotes is the one the parser rewrites.
    assert not re.search(r"[^\x20-\x7e]|\\", raw), (
        f"OTHER is {raw!r}; a sentinel written out through innerHTML has to be "
        f"literal printable ASCII, with no escape, or the HTML parser rewrites "
        f"it and the value read back off the select is not the one written")

    impl = re.search(r"const isOther = .*", src).group(0)
    for old_spelling in ("u0000", "uFFFD"):
        assert old_spelling in impl, (
            f"isOther does not match the old {old_spelling} sentinel, so a "
            f"phone that recorded one never sheds it")

    # Nothing in the handlers may compare against the sentinel directly: the
    # value coming off a select is not reliably the value that was written.
    binds = block_after(src, "function bindFields() {")
    assert "OTHER" not in binds, (
        "a picker still tests its value against the sentinel; go through "
        "isOther, which also catches the spelling an older build stored")
    assert binds.count("isOther(") >= 3, (
        "both pickers and the free-text reveal all have to go through isOther")

    seen = block_after(src, "function seenValues() {")
    assert "isOther" in seen,         "a phone that already recorded the old sentinel never sheds it"


def test_the_roster_does_not_hold_up_the_first_paint():
    """A fetch on a boat can hang for the whole timeout.

    Nothing about the roster may sit on the path to a usable screen: the
    transect that needs starting cannot wait on a site list. So the fetch is
    started and not awaited, and the first paint happens with whatever is in
    hand -- which is why paintChoices has to cope with an empty roster.
    """
    body = block_after(app_source(), "function init() {")
    assert "loadRoster();" in body, "the roster is never fetched"
    assert "await loadRoster" not in body, "the first paint waits on the network"
    assert body.index("loadRoster();") < body.index("renderAll();"), \
        "the fetch should be in flight before the first full render, not after"


# ------------------------------------------------------------- the views


VIEW_ORDER = ["sites", "setup", "transects", "export"]


def test_the_views_run_widest_to_narrowest():
    """Sites, Setup, Transects, Export.

    Where you are, then what the day is, then the transects themselves, then
    the file. The nav is read across the bottom of a phone, so its order is a
    claim about how the app is meant to be worked through -- and the sections
    in the page have to make the same claim, or tabbing through them gives a
    different sequence from the one the buttons show.
    """
    src = app_source()
    nav = src.split('<nav aria-label="Views">', 1)[1].split("</nav>", 1)[0]
    assert re.findall(r'data-view="(\w+)"', nav) == VIEW_ORDER,         "the nav buttons are not in the intended order"
    assert re.findall(r'<section class="view[^"]*" id="v-(\w+)"', src) == VIEW_ORDER,         "the sections in the page run in a different order from the nav"


def test_the_app_still_opens_on_the_transects():
    """Third in the nav, first on screen, and deliberately so.

    The nav's order is for finding things. What opens is about the critical
    path: the transect is beginning whether or not the phone is ready, so the
    button that has to be under a thumb when the app comes up is START, not a
    list of sites. A day with nothing in it yet goes to Setup instead, there
    being nothing to start.
    """
    src = app_source()
    on = re.findall(r'<section class="view on" id="v-(\w+)"', src)
    assert on == ["transects"], f"the view open on load is {on}"
    body = block_after(src, "function init() {")
    assert "showView('setup')" in body, "a blank day no longer opens on Setup"


def test_adding_a_site_lands_where_the_site_gets_named():
    """Add another site used to open a window.prompt and take the name there.

    Two things wrong with that. It was the one place left in the app where a
    site name was typed free-hand, which is the exact thing the roster exists
    to stop -- four spellings of one place is how the flight log got into the
    state it is in. And a standalone PWA is allowed to refuse to show a
    prompt at all, which on a home-screen phone means the button does
    nothing and gives no reason.

    So the add makes a blank site and goes to Setup, where the picker, the
    code box and the anchor are: the rest of what a new site needs before
    anybody starts a transect on it.
    """
    src = app_source()
    body = block_after(src, "$('#btn-addsite').addEventListener('click', () => {")
    assert "showView('setup')" in body, "adding a site no longer lands on Setup"
    assert "showView('transects')" not in body,         "adding a site must not skip straight past naming it"
    assert "S.sites.push" not in body, (
        "adding a site brings it into being before anything is known about "
        "it, so walking away from Setup leaves a nameless site behind"
    )
    assert re.search(r"S\.active = S\.sites\.length;", body), (
        "nothing marks which site Setup is now filling in"
    )
    assert "S.running" in body,         "a site can be added out from under a running transect"

    assert "prompt(" not in app_code(),         "a window.prompt is back; a standalone PWA may simply refuse to show one"


def view_block(name: str) -> str:
    """The markup of one view, its <section> to its </section>."""
    src = app_source()
    at = src.index(f'id="v-{name}"')
    opened = src.rindex("<section", 0, at)
    return src[opened:src.index("\n  </section>", opened)]


def test_setup_ends_with_the_way_out():
    """The way out is the last thing on Setup, after the pre-flight list.

    It used to sit at the end of the site's own fields, on the theory that a
    new site needs naming, coding and anchoring and nothing more. That is not
    the order the day runs in. The vehicle, the crew, the software versions,
    the camera sync and the pre-flight list all have to be so before a
    transect starts, and a way out placed above them is an invitation to
    start without them. Last, then -- and everything above it is what
    pressing it asserts.
    """
    setup = view_block("setup")
    assert 'id="btn-site-done"' in setup, "the way out has left Setup"
    assert setup.index('id="pre"') < setup.index('id="btn-site-done"'),         "the way out comes before the pre-flight list"
    assert "<h2>" not in setup[setup.index('id="btn-site-done"'):],         "a section was added below the way out; it has to be the last thing there"

    src = app_source()
    wiring = re.search(r"\$\('#btn-site-done'\)\.addEventListener\([^;]*;", src)
    assert wiring and "showView('transects')" in wiring.group(0),         "the way out does not lead to the transects"

    paint = block_after(src, "function paintCode() {")
    assert "btn-site-done" in paint and "s.name" in paint,         "the button never names the site it is about to start logging to"


def test_the_post_flight_list_is_on_the_export_page():
    """Pre-flight before, post-flight after, and the pages agree.

    Post-flight sat directly under pre-flight at the foot of Setup, which put
    the last thing done on a dive on the page you open before the first one.
    It is on Export now, under Checks, beside the app's own audit of the file
    it is the last step before: the end of the day in one place.
    """
    setup, export = view_block("setup"), view_block("export")
    assert 'id="pre"' in setup, "the pre-flight list has left Setup"
    assert 'id="post"' not in setup, "the post-flight list is still on Setup"
    assert 'id="post"' in export, "the post-flight list is not on Export"
    assert export.index("<h2>Checks</h2>") < export.index('id="post"') < export.index('id="issues"'),         "post-flight belongs under Checks, ahead of the app's own findings"

    # Each view builds the list it shows. Build one into a section that is not
    # the view's own and it is a query away from returning null one day.
    src = app_source()
    ex = block_after(src, "function renderExport() {")
    st = block_after(src, "function renderSetup() {")
    assert "POST" in ex, "Export does not build or read the post-flight list"
    assert "POST" not in st, "Setup is still reaching into the post-flight list"
    assert "PRE" in st, "Setup no longer builds the pre-flight list"

    # Moving it must not drop it out of the file.
    plan = block_after(src, "function buildPlan() {")
    assert "preflight:" in plan and "postflight:" in plan,         "a checklist stopped being written out"


# -------------------------------------------------------- a pause says why


def test_a_pause_carries_its_own_reason():
    """The half of a pause that used to go missing.

    A pause is a hole in the imagery. Whether it was a disarm, a dead
    camera, a tether snag or the vehicle off line is not recoverable from
    the file afterwards, and those are not the same thing to anyone reading
    the data later. The reason rides on the pause itself rather than only
    in the notes, so nothing downstream has to re-join notes to pauses by
    time -- the join everybody gets wrong.
    """
    found = 0
    for site in example_plan()["sites"]:
        for t in site["transects"]:
            for i, pause in enumerate(t["pauses"], start=1):
                assert "reason" in pause, f"{t['name']} pause {i} carries no reason field"
                assert pause["reason"], f"{t['name']} pause {i} does not say why"
                found += 1
    assert found, "the fixture has no pause to check"


def test_pressing_pause_asks_why():
    """And asks *after* stamping, never before.

    The pause time is the thing that must not wait on anybody finding
    words, so onPause stamps and saves first and opens the note second.
    Cancelling the note leaves the pause standing.
    """
    body = block_after(app_source(), "function onPause() {")
    assert "openNote(" in body, "pausing no longer asks why"
    assert body.index("stamp(now)") < body.index("openNote("), \
        "the pause must be stamped before the sheet opens"

    # Measure from the push, not from the top. The resume branch above it has
    # its own stamp and its own save, and either would satisfy a whole-function
    # ordering check while the pause branch below did neither.
    after = body.split("r.pauses.push(", 1)[1]
    assert "openNote(" in after, "the sheet must open after the pause is pushed"
    lead = after.split("openNote(", 1)[0]
    assert "save();" in lead, "a cancelled note must still leave the pause saved"
    assert "if (" not in lead, \
        "asking why must not be conditional -- a pause with no reason is the bug"


def written_keys(opener: str, indent: int) -> set:
    """The keys buildPlan emits inside one of its object literals."""
    plan = block_after(app_source(), "function buildPlan() {")
    pattern = "^" + " " * indent + r"(\w+):"
    return set(re.findall(pattern, block_after(plan, opener), re.M))


def test_the_pause_reason_reaches_the_file():
    """buildPlan must carry it, or the whole thing stops at the phone."""
    emitted = written_keys(".map((p) => ({", 12)
    assert "reason" in emitted, f"pauses are written as {sorted(emitted)}, no reason"

    for site in example_plan()["sites"]:
        for t in site["transects"]:
            for i, pause in enumerate(t["pauses"], start=1):
                missing = emitted - set(pause)
                assert not missing, \
                    f"{t['name']} pause {i} lacks {sorted(missing)}, which the app writes"


def test_the_fixture_writes_the_keys_the_app_writes():
    """Stops the example drifting away from the real output.

    Every other test here reads the fixture. If the app gains a key the
    fixture never does, those tests go on passing while checking a shape
    nothing produces any more.
    """
    emitted = written_keys("transects: s.transects.map((t) => ({", 8)
    got = set(example_plan()["sites"][0]["transects"][0])
    missing = emitted - got
    assert not missing, f"the fixture is missing keys the app writes: {sorted(missing)}"


# ---------------------------------------------------------------------- #
#  Why there is no position                                              #
# ---------------------------------------------------------------------- #

def test_a_refusal_is_not_reported_as_a_bad_sky():
    """"No fix" has to say which kind of no.

    A phone that was never given permission and a phone under a steel deck
    both produce no position, and the remedy for each is the opposite of the
    other -- change a setting, or go outside. The watch's error handler took
    no argument at all, so the one thing that tells them apart was discarded
    at the only point it ever existed.
    """
    for opener in ("function startGeo() {", "function askForPosition() {"):
        body = block_after(app_code(), opener)
        assert re.search(r"\(err\)\s*=>\s*\{", body), (
            f"{opener} takes no argument in its error callback, so nothing "
            f"can tell a refusal from a cold start"
        )
        assert re.search(r"geoError\s*=\s*err\s*;", body), (
            f"{opener} is handed the reason and drops it on the floor"
        )


def test_every_way_location_can_fail_is_told_apart():
    """Each branch exists, and each is reached by testing the right thing."""
    body = block_after(app_code(), "function geoTrouble() {")
    for pattern, missing in (
        (r"if \(!window\.isSecureContext\)",
         "a page served over plain http gets no position and is never told why"),
        (r"geoError\.code === geoError\.PERMISSION_DENIED",
         "a blocked permission reads as a cold start, so nobody goes and unblocks it"),
        (r"geoError\.code === geoError\.POSITION_UNAVAILABLE",
         "a phone that cannot place itself is told to keep waiting, which will not help"),
    ):
        assert re.search(pattern, body), missing


def test_the_badge_says_which_kind_of_no():
    """The strip at the top is what gets looked at mid-transect, so the four
    outcomes must not collapse into one word there either.
    """
    body = block_after(app_code(), "function geoBadgeNote() {")
    notes = re.findall(r"return '([^']*)'", body)
    assert len(notes) >= 4, f"the badge only has {len(notes)} things to say"
    assert len(notes) == len(set(notes)), (
        f"two different failures paint the same badge: {sorted(notes)}"
    )


def test_the_anchor_button_asks_rather_than_only_listening():
    """The tap is what earns the permission prompt.

    The watch starts on page load, which is the moment a browser is least
    willing to prompt -- and a phone that dismissed that prompt once is never
    asked again. So the button cannot just read whatever the watch happened
    to catch; it has to make the request itself, during the gesture.
    """
    code = app_code()
    asking = block_after(code, "function askForPosition() {")
    assert re.search(r"navigator\.geolocation\.getCurrentPosition\(", asking), (
        "nothing in the app ever requests a position on demand"
    )
    pressed = block_after(code, "function anchorHere() {")
    assert re.search(r"\baskForPosition\(\)", pressed), (
        "the anchor button still only reads the watch, so a phone that was "
        "never prompted can never anchor"
    )


def test_a_timeout_does_not_throw_away_a_good_fix():
    """A fix a few seconds old is still where the boat is.

    A timeout is the phone still looking, not a refusal. Clearing the fix on
    one retires a position ``positionAt`` would have accepted for another two
    minutes, so the anchor button starts refusing moments after a good lock.
    """
    for opener in ("function startGeo() {", "function askForPosition() {"):
        body = block_after(app_code(), opener)
        assert "lastFix = null" in body, f"{opener} never clears the fix at all"
        assert re.search(r"if \(err\.code !== err\.TIMEOUT\) lastFix = null;", body), (
            f"{opener} clears the fix on any error, a timeout included"
        )


def test_asking_twice_only_asks_once():
    """Two taps while the phone is still thinking must not start two requests.

    The second would hand the button's label back while the first is still
    running, so the deck would be told it had finished when it had not.
    """
    asking = block_after(app_code(), "function askForPosition() {")
    assert re.search(r"if \(btn\.disabled\) return;", asking), (
        "a second tap starts a second request"
    )
    assert re.search(r"btn\.disabled = true;", asking), (
        "the button is never disabled, so the guard above can never fire"
    )


def test_granting_the_permission_brings_the_badge_back():
    """Allowing location must not need a reload to take effect.

    A watch that was refused never calls back again. So the tap can fetch one
    position and set the anchor, and the strip at the top would still read
    "no fix" for the rest of the day -- and every transect logged after it
    would be placed on a fix that was already stale, or on none at all. The
    watch has to be torn down and started again once permission arrives.
    """
    code = app_code()
    watching = block_after(code, "function startGeo() {")
    assert re.search(r"geoWatch = navigator\.geolocation\.watchPosition\(", watching), (
        "the watch is not kept, so it can never be replaced"
    )
    assert re.search(r"if \(geoWatch !== null\) navigator\.geolocation\.clearWatch\(geoWatch\);",
                     watching), "starting again would stack a second watch on the first"

    asking = block_after(code, "function askForPosition() {")
    ok_path = asking[:asking.index("(err) =>")]
    assert re.search(r"\bstartGeo\(\);", ok_path), (
        "the position arrives, the anchor is set, and the live feed stays dead"
    )


def test_a_day_starts_with_no_site():
    """An empty site is a row somebody has to explain at the other end.

    The day used to open with one already in the list, so a log written
    before Setup was touched reached the flight record as a nameless entry
    with no transects in it, sitting in front of the real sites.
    """
    blank = block_after(app_code(), "function blankDay() {")
    assert re.search(r"sites: \[\],", blank), (
        "blankDay still starts the day with a site in it"
    )


def test_nothing_quietly_puts_the_empty_site_back():
    """normalise fills in what an older day is missing, and used to treat an
    empty site list as something missing. That one line would undo the whole
    of this on the next launch.
    """
    body = block_after(app_code(), "function normalise(d) {")
    assert not re.search(r"if \(!d\.sites\.length\)", body), (
        "normalise recreates the site a day deliberately does not have"
    )


def test_a_day_from_an_older_build_loses_its_empty_site():
    """Phones already hold days that start with one, and those days have to
    open clean -- carrying the indices that point into the list with them,
    or the running transect ends up attributed to the wrong site.
    """
    code = app_code()
    assert re.search(r"dropEmptySites\(d\);", block_after(code, "function normalise(d) {")), (
        "an older day keeps its empty site for ever"
    )
    drop = block_after(code, "function dropEmptySites(d) {")
    assert "d.running" in drop, "the running transect is left pointing at the old index"
    assert "d.active" in drop, "the active site is left pointing at the old index"


def test_reading_a_site_does_not_invent_one():
    """site() fell back to sites[0], which with an empty list is undefined --
    and with a non-empty one silently reads the wrong site. It now says
    plainly that there is none, and the readers cope.
    """
    code = app_code()
    assert re.search(r"const site = \(\) => S\.sites\[S\.active\] \?\? null;", code), (
        "site() still falls back to another site rather than admitting none"
    )


def test_only_recording_something_brings_a_site_into_being():
    """The four places that write the first thing down about a site.

    If any of them reads with site() instead, it throws on a day that has no
    site yet -- which is every day, before Setup.
    """
    code = app_code()
    for opener, what in (
        ("const setSite = (v) => {", "naming a site"),
        ("$('#f-code').addEventListener('change', (e) => {", "giving a site its code"),
        ("function setAnchor(a, source) {", "anchoring"),
    ):
        body = block_after(code, opener)
        assert "siteForEdit()" in body, f"{what} does not create the site it writes to"

    started = block_after(code, "function blankDay() {")   # sanity: helper exists
    assert "siteForEdit" in code and started is not None


def test_starting_a_transect_creates_the_site_it_belongs_to():
    """Pressing start before Setup is the ordinary way a day begins."""
    deck = block_after(app_code(), "  const r = runningT();")
    assert "siteForEdit()" in deck, (
        "the deck button writes a transect into a site that may not exist"
    )


def test_a_site_holding_nothing_is_never_written_down():
    """The export and the checks must agree on which sites are real, or the
    checks report faults in a site the file does not contain.
    """
    code = app_code()
    plan = block_after(code, "function buildPlan() {")
    assert re.search(r"sites: realSites\(\)\.map", plan), (
        "the export writes every site, empty ones included"
    )
    checks = block_after(code, "function problems() {")
    assert "realSites()" in checks, (
        "the checks walk a different list from the one the export writes"
    )
    assert re.search(r"if \(!sites\.length\) err\(", checks), (
        "a day with nothing in it exports without complaint"
    )


def test_nothing_the_boot_reaches_is_declared_too_late():
    """`let S = load();` runs while the file is still being evaluated.

    So everything load() reaches on the way through has to be hoisted -- a
    function declaration. A const arrow further down the file is still in
    its dead zone at that moment: it throws, load()'s catch turns the throw
    into a blank day, and the phone opens showing nothing at all while the
    real day sits in storage, waiting for the first save to overwrite it.

    That failure is silent and it costs the whole day, so it is worth a test
    rather than a habit. Found the hard way, by walking a stored day through
    a browser and watching two sites become none.
    """
    code = app_code()
    boot = code.index("let S = load();")
    late = {m.group(1) for m in re.finditer(
        r"^(?:const|let)\s+([A-Za-z_$][\w$]*)\s*=", code[boot:], re.M)}
    bad = []
    for fn in ("load", "normalise", "dropEmptySites", "blankDay", "siteHolds"):
        body = block_after(code, f"function {fn}(")
        for name in sorted(late):
            if re.search(r"\b" + re.escape(name) + r"\b", body):
                bad.append(f"{fn}() uses {name}, declared after `let S = load();`")
    assert not bad, (
        "the app opens on a blank day for anyone who already has one: "
        + "; ".join(bad)
    )


def test_the_last_control_cannot_be_missed_into_the_nav():
    """Overshooting the last button must hit nothing, not navigation.

    Every view is a scroller whose next pixel down is the nav bar. With only
    28px of padding after it, the last control sat flush against the nav: a
    thumb aimed at the lower half of **Add another site** -- 62px tall, 44 of
    them visible -- landed on TRANSECTS instead, and the tap after that
    opened whatever transect row was under it. Reported from a real phone.

    So the space after the last control has to be at least a nav button tall.
    """
    src = app_source()
    main_rule = re.search(r"^main \{([^}]*)\}", src, re.M)
    assert main_rule, "no main rule to check"
    pad = re.search(r"padding:\s*[\d.]+px\s+[\d.]+px\s+([\d.]+)px", main_rule.group(1))
    assert pad, "main has no three-value padding to read a bottom from"
    bottom = float(pad.group(1))

    nav_rule = re.search(r"^nav button \{([^}]*)\}", src, re.M)
    assert nav_rule, "no nav button rule to compare against"
    tall = re.search(r"min-height:\s*([\d.]+)px", nav_rule.group(1))
    assert tall, "nav buttons have no min-height"

    assert bottom >= float(tall.group(1)), (
        f"main ends {bottom}px after its last control but a nav button is "
        f"{tall.group(1)}px tall, so a thumb that misses the last button "
        f"low lands on the nav and changes view"
    )

    # And a strip of the nav itself has to be dead, because the scroller can
    # rest with a control cut in half by the fold -- the nav's first pixel.
    nav_outer = re.search(r"^nav \{([^}]*)\}", src, re.M)
    assert nav_outer, "no nav rule to check"
    inset = re.search(r"padding-top:\s*([\d.]+)px", nav_outer.group(1))
    assert inset and float(inset.group(1)) >= 8, (
        "the nav's buttons begin at the scroller's very first pixel below "
        "the fold, so a thumb aiming at a half-cut control changes view"
    )


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"  ok    {t.__name__}")
        except Exception as ex:                                  # noqa: BLE001
            failed += 1
            print(f"  FAIL  {t.__name__}: {ex}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
