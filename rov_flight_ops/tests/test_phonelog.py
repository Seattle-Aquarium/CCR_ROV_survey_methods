"""The field log app's file, imported: kept whole, checked, and saved as times."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from rov_flight_ops import phonelog as PL
from rov_flight_ops.survey import SurveyPlan, plan_path

EXAMPLE = Path(__file__).resolve().parents[2] / "field_log" / "example_surveys.json"
NAMES = ["CNL_T1", "CNL_T2", "EBM_T1"]


def phone_file(folder: Path, change=None, name="surveys_2026-09-18_CNL.json") -> Path:
    raw = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    if change:
        change(raw)
    out = folder / name
    out.write_text(json.dumps(raw), encoding="utf-8")
    return out


def never_ended(raw):
    raw["sites"][-1]["transects"][-1]["end_tc"] = ""


# --------------------------------------------------------------------------
#  reading
# --------------------------------------------------------------------------


def test_the_apps_own_example_is_ready_to_use():
    log = PL.read(EXAMPLE)
    assert log.transects == NAMES
    assert log.problems == [] and log.dates == ["2026-09-18"]


def test_an_unfinished_transect_is_a_problem_that_names_it(tmp_path):
    problems = PL.read(phone_file(tmp_path, never_ended)).problems
    assert len(problems) == 1 and "EBM_T1 end" in problems[0]


def test_a_site_never_dived_does_not_spoil_the_rest(tmp_path):
    def anchored_only(raw):
        raw["sites"].append({"name": "Magnolia", "project": "p",
                             "date": "2026-09-18", "transects": []})
    log = PL.read(phone_file(tmp_path, anchored_only))
    assert log.problems == [] and log.transects == NAMES
    assert "Magnolia" in log.notes[0]


@pytest.mark.parametrize("text", [
    "", "not json", "[]", '{"sites": []}', '{"field_log": {}, "sites": []}',
    '{"field_log": {}, "sites": [{"name": "X"}]}', '{"field_log": {}, "sites": 3}'])
def test_anything_else_is_refused_in_words(tmp_path, text):
    p = tmp_path / "x.json"
    p.write_text(text, encoding="utf-8")
    with pytest.raises(PL.PhoneLogError):
        PL.read(p)


def test_a_zone_that_would_shift_the_times_is_refused(tmp_path):
    def zone(name):
        return lambda raw: raw.update(timezone=name)
    with pytest.raises(PL.PhoneLogError, match="Anchorage"):
        PL.read(phone_file(tmp_path, zone("America/Anchorage")))
    with pytest.raises(PL.PhoneLogError, match="Mars"):
        PL.read(phone_file(tmp_path, zone("Mars/Base")))
    assert PL.read(phone_file(tmp_path, zone("America/Vancouver"))).problems == []


# --------------------------------------------------------------------------
#  keeping
# --------------------------------------------------------------------------


def test_the_original_is_never_overwritten(tmp_path):
    assert PL.keep(b"one", tmp_path).name == "field_log.json"
    assert PL.keep(b"one", tmp_path).name == "field_log.json"
    assert PL.keep(b"two", tmp_path).name == "field_log_2.json"
    assert PL.keep(b"two", tmp_path).name == "field_log_2.json"
    assert (tmp_path / "field_log.json").read_bytes() == b"one"


# --------------------------------------------------------------------------
#  the button
# --------------------------------------------------------------------------


@pytest.fixture
def desk(app, tmp_path, monkeypatch):
    """The window on an empty flight folder, with its dialogs answered."""
    flight = tmp_path / "2026_09_18_Centennial"
    flight.mkdir()
    said = {"ask": [], "warn": [], "error": [], "answer": True, "pick": ""}

    def ask(_title, text, **_k):
        said["ask"].append(text)
        return said["answer"]

    box = "rov_flight_ops.gui.app.messagebox."
    monkeypatch.setattr(app, "_arm_monitor", lambda: None)
    monkeypatch.setattr(box + "askyesno", ask)
    monkeypatch.setattr(box + "showwarning", lambda _t, m: said["warn"].append(m))
    monkeypatch.setattr(box + "showerror", lambda _t, m: said["error"].append(m))
    monkeypatch.setattr("rov_flight_ops.gui.app.filedialog.askopenfilename",
                        lambda **_k: str(said["pick"]))
    app._apply_plan(SurveyPlan([]))
    app.use_flight(flight)
    said["ask"].clear()
    yield app, flight, said
    app.flight_dir = None
    app._apply_plan(SurveyPlan([]))


def names(plan):
    return [t.name for s in plan.sites for t in s.transects]


def test_import_keeps_the_file_saves_the_times_and_selects_logs(desk, tmp_path):
    app, flight, said = desk
    said["pick"] = phone_file(tmp_path)
    app._import_phone_log()
    assert said["ask"] == said["warn"] == said["error"] == []
    assert (flight / "field_log.json").read_bytes() == said["pick"].read_bytes()
    saved = SurveyPlan.load(plan_path(flight))
    assert names(saved) == NAMES
    assert len(saved.sites[0].transects[1].pauses) == 1
    logs = next(p for p in app.pages.values() if hasattr(p, "_windows"))
    assert [w[0] for w in logs._windows()] == NAMES


def test_an_incomplete_log_is_loaded_but_not_saved(desk, tmp_path):
    app, flight, said = desk
    said["pick"] = phone_file(tmp_path, never_ended)
    app._import_phone_log()
    assert "EBM_T1 end" in said["warn"][0]
    assert (flight / "field_log.json").is_file()
    assert not plan_path(flight).exists()
    assert names(app._plan()) == NAMES


def test_the_wrong_day_is_asked_about_and_no_changes_nothing(desk, tmp_path):
    app, flight, said = desk

    def another_day(raw):
        for s in raw["sites"]:
            s["date"] = "2026-09-17"
    said["pick"], said["answer"] = phone_file(tmp_path, another_day), False
    app._import_phone_log()
    assert "2026-09-17" in said["ask"][0] and "2026-09-18" in said["ask"][0]
    assert list(flight.iterdir()) == []
    assert not any(t.start_tc for s in app._plan().sites for t in s.transects)


def test_replacing_transects_is_asked_about(desk, tmp_path):
    app, flight, said = desk
    said["pick"] = phone_file(tmp_path)
    app._import_phone_log()
    before = plan_path(flight).read_bytes()
    said["answer"] = False
    app._import_phone_log()
    assert "replaces" in said["ask"][0]
    assert plan_path(flight).read_bytes() == before


def test_save_does_not_throw_away_a_phone_file_dropped_in_by_hand(desk):
    app, flight, _said = desk
    raw = EXAMPLE.read_bytes()
    (flight / "surveys.json").write_bytes(raw)
    app.use_flight(flight)
    app._save_plan()
    assert (flight / "field_log.json").read_bytes() == raw
    app._save_plan()
    assert not (flight / "field_log_2.json").exists()
