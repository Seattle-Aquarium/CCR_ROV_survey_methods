"""
The phone field log, brought into a flight folder.

The field log app (``field_log/`` in this repository) writes the day as a
survey plan with a good deal more in it: positions, the anchor, timestamped
notes, why each pause happened, targets, the checklists. This program reads
the times and ignores the rest, and its Save writes only what it read -- so
saving over the phone's file would throw the rest away.

So the phone's file is kept first, byte for byte, as ``field_log.json``, and
``surveys.json`` is written beside it from the times. A second, different
export is kept as ``field_log_2.json`` rather than replacing the first.

Nothing here opens a window; the button is on the Transects tab.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .survey import PLAN_FILENAME, SurveyPlan, utc_offset_hours

KEPT_STEM = "field_log"


class PhoneLogError(ValueError):
    """This file cannot be imported; the message says why, for the operator."""


@dataclass
class PhoneLog:
    raw: bytes
    plan: SurveyPlan
    #: What has to be fixed before the times can be used. Empty when ready.
    problems: list[str] = field(default_factory=list)
    #: Worth saying, but nothing to fix.
    notes: list[str] = field(default_factory=list)

    @property
    def dates(self) -> list[str]:
        return sorted({s.date for s in self.plan.sites})

    @property
    def transects(self) -> list[str]:
        return [t.name for s in self.plan.sites for t in s.transects]


def is_phone_log(raw: bytes) -> bool:
    """Did the field log app write this? Its own block says so."""
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except ValueError:
        return False
    return isinstance(data, dict) and isinstance(data.get("field_log"), dict)


def read(path: str | Path) -> PhoneLog:
    """Read and check a phone log. Raises PhoneLogError if it is not one."""
    path = Path(path)
    try:
        raw = path.read_bytes()
    except OSError as ex:
        raise PhoneLogError(f"Could not read {path.name}: {ex}") from ex
    if not is_phone_log(raw):
        raise PhoneLogError(
            f"{path.name} was not written by the field log app, or did not "
            f"arrive whole. Share it from the phone again. For a plan saved "
            f"by this program, use Load… instead.")
    try:
        plan = SurveyPlan.from_json(raw.decode("utf-8-sig"))
    except (KeyError, TypeError, AttributeError, ValueError) as ex:
        raise PhoneLogError(
            f"{path.name} is from the field log app but its sites could not "
            f"be read ({type(ex).__name__}: {ex}).") from ex

    # A site anchored at but never dived has nothing to cut by, and one such
    # site would otherwise fail the whole plan. It is still in the kept file.
    empty = [s.name for s in plan.sites if not s.transects]
    plan.sites = [s for s in plan.sites if s.transects]
    if not plan.sites:
        raise PhoneLogError(f"{path.name} has no transects in it.")
    log = PhoneLog(raw, plan)
    if empty:
        log.notes.append("left out, no transects: " + ", ".join(empty))
    _check_timezone(plan)
    log.problems = plan.validate()
    return log


def _check_timezone(plan: SurveyPlan) -> None:
    """Refuse times written in a zone this program would misread.

    The Transects tab has no timezone: its times are always read as the
    default one. Compared by offset on the day, so Vancouver is fine.
    """
    ours = SurveyPlan().timezone
    if plan.timezone == ours:
        return
    for site in plan.sites:
        try:
            day = site.date_obj()
        except ValueError:
            continue                          # validate() reports the date
        try:
            same = utc_offset_hours(day, plan.timezone) == utc_offset_hours(day, ours)
        except Exception as ex:
            raise PhoneLogError(
                f"The phone's timezone, {plan.timezone!r}, is not one this "
                f"laptop knows. Correct it on the app's Setup page and share "
                f"the file again.") from ex
        if not same:
            raise PhoneLogError(
                f"The phone's timezone is {plan.timezone}, but this program "
                f"reads every time as {ours}, so the wrong logs would be "
                f"picked. If the times really are Pacific, correct the "
                f"timezone on the app's Setup page and share the file again.")


def keep(raw: bytes, flight_dir: str | Path) -> Path:
    """Put the phone's file in the flight folder untouched; return where.

    Never overwrites: the same bytes are not written twice, and different
    ones get the next free number.
    """
    n = 1
    while True:
        out = Path(flight_dir) / (f"{KEPT_STEM}.json" if n == 1
                                  else f"{KEPT_STEM}_{n}.json")
        try:
            with out.open("xb") as fh:
                fh.write(raw)
            return out
        except FileExistsError:
            if out.is_file() and out.read_bytes() == raw:
                return out
            n += 1


def keep_before_overwriting(flight_dir: str | Path) -> Path | None:
    """If surveys.json is itself the phone's file, keep it; else None.

    Called before anything writes surveys.json: a phone log dropped straight
    into the folder under that name is the only copy the laptop has.
    """
    saved = Path(flight_dir) / PLAN_FILENAME
    if not saved.is_file():
        return None
    raw = saved.read_bytes()
    return keep(raw, flight_dir) if is_phone_log(raw) else None
