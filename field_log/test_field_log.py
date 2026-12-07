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


def test_example_opens_as_a_plan():
    plan = SurveyPlan.load(EXAMPLE)
    assert [s.name for s in plan.sites] == [
        "Centennial Park - Sirens of Spring monument",
        "Elliott Bay Marina - pocket beach",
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


def test_the_app_writes_the_name_the_flight_folder_needs():
    assert PLAN_FILENAME == "surveys.json"
    assert f"'{PLAN_FILENAME}'" in app_source(), (
        f"the app must download the plan as {PLAN_FILENAME}: that is the name "
        f"rov_imagery_processing looks for in a flight folder"
    )


def test_transect_names_are_unique_across_the_day():
    """Two sites in a day must not both produce a T1.

    Imagery is filed by transect name alone, so a repeat silently merges two
    transects into one folder. The app numbers across sites to avoid it; the
    example exercises that, and survey.py enforces it.
    """
    names = [t.name for s in SurveyPlan.load(EXAMPLE).sites for t in s.transects]
    assert names == ["T1", "T2", "T3"]
    assert len(set(names)) == len(names)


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
