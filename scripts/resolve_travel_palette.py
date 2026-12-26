#!/usr/bin/env python3
"""Pick the committed travel-map asset for the homepage workflow.

The map holiday follows the same days as contrib-tetris so the travel
map and the brickfall graph change together. Days are UTC unless
``--timezone`` names another IANA timezone, such as America/Chicago:

* lunarnewyear: contrib-tetris's three-day UTC window (tabulated Lunar New
  Year plus the next two days, 2026-2035). Uses the Lucky Envelope assets,
  including the New Year firecracker bursts on the SVG (the PNG is static).
* midautumn: the same Mid-Autumn three-day UTC windows as contrib-tetris.
* valentine: 14 February (UTC).
* newyear: 1 January (UTC). Lucky Envelope assets, same ink and firecracker
  SVG as lunarnewyear.
* halloween: 31 October (UTC).
* christmas: 24-25 December.

Chinese festivals are checked first. On a dual-holiday day such as
2029-02-14 (Lunar New Year overlapping Valentine), the static map uses
lunarnewyear, matching contrib-tetris's Chinese-first rule.

A concrete workflow_dispatch palette uses ``assets/travel-map-<name>``
when those files exist, otherwise default.

Usage:
  resolve_travel_palette.py [REQUESTED] [DATE] [--timezone NAME] [--date DAY] [--now INSTANT]

REQUESTED defaults to $REQUESTED or auto. An explicit day (--date, $TRAVEL_DATE,
or the second positional argument) is used as written. Otherwise today is the
calendar day of --now (an ISO 8601 instant, for tests) or of the current time,
in --timezone (default UTC).

Prints shell assignments for the staging step:
  PALETTE, DATE_UTC, DATE_LOCAL, TIMEZONE, SVG, PNG
DATE_UTC is kept for older callers and holds the palette day, which is the
day in TIMEZONE when no explicit day was given.
"""

from __future__ import annotations

import os
import sys
import argparse
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ASSETS = REPO / "assets"


def _holiday_window(anchors: tuple[date, ...], days: int = 3) -> frozenset[date]:
    out: list[date] = []
    for anchor in anchors:
        for offset in range(days):
            out.append(anchor + timedelta(days=offset))
    return frozenset(out)


# Same anchors as contrib-tetris (tabulated festival day plus the next two UTC days).
LUNAR_NEW_YEAR_DATES = _holiday_window(
    (
        date(2026, 2, 17),
        date(2027, 2, 6),
        date(2028, 1, 26),
        date(2029, 2, 13),
        date(2030, 2, 3),
        date(2031, 1, 23),
        date(2032, 2, 11),
        date(2033, 1, 31),
        date(2034, 2, 19),
        date(2035, 2, 8),
    )
)
MIDAUTUMN_DATES = _holiday_window(
    (
        date(2026, 9, 25),
        date(2027, 9, 15),
        date(2028, 10, 3),
        date(2029, 9, 22),
        date(2030, 9, 12),
        date(2031, 10, 1),
        date(2032, 9, 19),
        date(2033, 9, 8),
        date(2034, 9, 27),
        date(2035, 9, 16),
    )
)

# Recurring Western / fixed-day holidays. Chinese windows above take priority.
AUTO_DAYS: tuple[tuple[str, tuple[tuple[int, int], ...]], ...] = (
    ("valentine", ((2, 14),)),
    ("newyear", ((1, 1),)),
    ("halloween", ((10, 31),)),
    ("christmas", ((12, 24), (12, 25))),
)


DEFAULT_TIMEZONE = "UTC"


def load_timezone(name: str | None) -> ZoneInfo:
    """Return the ZoneInfo for an IANA name, or raise ValueError with a clear message."""
    hint = "Use an IANA timezone name such as UTC or America/Chicago."
    if name is None or name.strip() == "":
        return ZoneInfo(DEFAULT_TIMEZONE)
    try:
        return ZoneInfo(name.strip())
    except (ZoneInfoNotFoundError, ValueError, OSError):
        raise ValueError(f"timezone is {name!r}, which is not a known IANA timezone. {hint}") from None


def parse_instant(raw: str | None) -> datetime:
    if raw is None or raw.strip() == "":
        return datetime.now(timezone.utc)
    text = raw.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    moment = datetime.fromisoformat(text)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment


def today_in_timezone(name: str | None = DEFAULT_TIMEZONE, now: datetime | None = None) -> date:
    zone = load_timezone(name)
    moment = datetime.now(timezone.utc) if now is None else now
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(zone).date()


def parse_day(raw: str | None, tz_name: str | None = DEFAULT_TIMEZONE, now: str | None = None) -> date:
    if raw is None or raw.strip() == "":
        return today_in_timezone(tz_name, parse_instant(now))
    return date.fromisoformat(raw.strip())


def auto_palette(day: date) -> str:
    # Chinese festivals first so a dual-holiday day uses that map.
    if day in LUNAR_NEW_YEAR_DATES:
        return "lunarnewyear"
    if day in MIDAUTUMN_DATES:
        return "midautumn"
    key = (day.month, day.day)
    for name, days in AUTO_DAYS:
        if key in days:
            return name
    return "default"


def asset_paths(palette: str) -> tuple[Path, Path]:
    if palette == "default":
        return ASSETS / "travel-map.svg", ASSETS / "travel-map.png"
    return ASSETS / f"travel-map-{palette}.svg", ASSETS / f"travel-map-{palette}.png"


def resolve(requested: str, day: date) -> str:
    name = (requested or "auto").strip().lower() or "auto"
    if name == "auto":
        name = auto_palette(day)
    svg, png = asset_paths(name)
    if not svg.is_file() or not png.is_file():
        name = "default"
    return name


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Pick the committed travel-map asset for the homepage workflow.")
    parser.add_argument("requested_pos", nargs="?", default=None, help="requested palette (default $REQUESTED or auto)")
    parser.add_argument("date_pos", nargs="?", default=None, help="explicit palette day, YYYY-MM-DD")
    parser.add_argument("--timezone", default=None, help="IANA timezone for today, for example America/Chicago (default UTC)")
    parser.add_argument("--date", default=None, help="explicit palette day, YYYY-MM-DD, used as written")
    parser.add_argument("--now", default=None, help="ISO 8601 instant to treat as now, for tests")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else list(argv)
    if args and args[0] in {"--self-test", "--test"}:
        return self_test()
    opts = build_parser().parse_args(args)
    requested = opts.requested_pos if opts.requested_pos is not None else os.environ.get("REQUESTED", "auto")
    explicit = opts.date or os.environ.get("TRAVEL_DATE") or opts.date_pos
    tz_name = opts.timezone if opts.timezone is not None else os.environ.get("TRAVEL_TIMEZONE")
    try:
        zone = load_timezone(tz_name)
        day = parse_day(explicit, tz_name, opts.now)
    except ValueError as exc:
        message = str(exc)
        if "timezone" not in message:
            if explicit is None or explicit.strip() == "":
                message = f"--now is {opts.now!r}, which is not an ISO 8601 instant ({message})"
            else:
                message = f"date is {explicit!r}, which is not a YYYY-MM-DD day ({message})"
        print(f"error: {message}", file=sys.stderr)
        return 1
    palette = resolve(requested, day)
    svg, png = asset_paths(palette)
    if not svg.is_file() or not png.is_file():
        print(f"error: missing travel map assets for {palette}", file=sys.stderr)
        return 1
    try:
        svg_s = str(svg.relative_to(Path.cwd()))
        png_s = str(png.relative_to(Path.cwd()))
    except ValueError:
        svg_s, png_s = str(svg), str(png)
    print(f"PALETTE={palette}")
    print(f"DATE_UTC={day.isoformat()}")
    print(f"DATE_LOCAL={day.isoformat()}")
    print(f"TIMEZONE={zone.key}")
    print(f"SVG={svg_s}")
    print(f"PNG={png_s}")
    return 0


def self_test() -> int:
    cases: list[tuple[str, date, str]] = [
        ("auto", date(2026, 2, 14), "valentine"),
        ("auto", date(2026, 2, 13), "default"),
        ("auto", date(2026, 2, 15), "default"),
        ("auto", date(2027, 2, 6), "lunarnewyear"),
        ("auto", date(2027, 2, 7), "lunarnewyear"),
        ("auto", date(2027, 2, 8), "lunarnewyear"),
        ("auto", date(2027, 2, 9), "default"),
        ("auto", date(2027, 9, 15), "midautumn"),
        ("auto", date(2027, 9, 16), "midautumn"),
        ("auto", date(2027, 9, 17), "midautumn"),
        ("auto", date(2027, 9, 14), "default"),
        ("auto", date(2027, 9, 18), "default"),
        ("auto", date(2026, 9, 25), "midautumn"),
        ("auto", date(2026, 10, 31), "halloween"),
        ("auto", date(2026, 12, 24), "christmas"),
        ("auto", date(2026, 12, 25), "christmas"),
        ("auto", date(2026, 12, 26), "default"),
        ("auto", date(2026, 7, 1), "default"),
        ("auto", date(2027, 1, 1), "newyear"),
        ("auto", date(2026, 12, 31), "default"),
        # Dual-holiday: Lunar New Year 2029 overlaps Valentine. Chinese first.
        ("auto", date(2029, 2, 13), "lunarnewyear"),
        ("auto", date(2029, 2, 14), "lunarnewyear"),
        ("auto", date(2029, 2, 15), "lunarnewyear"),
        ("halloween", date(2026, 7, 1), "halloween"),
        ("christmas", date(2026, 7, 1), "christmas"),
        ("valentine", date(2026, 7, 1), "valentine"),
        ("lunarnewyear", date(2026, 7, 1), "lunarnewyear"),
        ("newyear", date(2026, 7, 1), "newyear"),
        ("midautumn", date(2026, 7, 1), "midautumn"),
        ("not-a-palette", date(2026, 7, 1), "default"),
    ]
    failed = 0
    for req, day, exp in cases:
        got = resolve(req, day)
        if got != exp:
            print(f"FAIL {req} {day} got {got} expected {exp}", file=sys.stderr)
            failed += 1
    # Assets for every concrete holiday exist.
    holiday_names = ("valentine", "lunarnewyear", "newyear", "midautumn", "halloween", "christmas")
    for name in holiday_names:
        svg, png = asset_paths(name)
        if not svg.is_file() or not png.is_file():
            print(f"FAIL missing assets for {name}", file=sys.stderr)
            failed += 1
    # New Year / Lunar New Year SVGs carry the firecracker bursts; others do not.
    firecracker_names = ("newyear", "lunarnewyear")
    for name in holiday_names + ("default",):
        svg, _png = asset_paths(name)
        raw = svg.read_text(encoding="utf-8") if svg.is_file() else ""
        has = 'id="firecrackers"' in raw and "prefers-reduced-motion" in raw
        expect = name in firecracker_names
        if has != expect:
            print(
                f"FAIL {name} firecracker markers {'present' if has else 'missing'}, "
                f"expected {'present' if expect else 'absent'}",
                file=sys.stderr,
            )
            failed += 1
    # Timezone boundaries. Each instant is resolved in UTC and in America/Chicago.
    # (instant, UTC day, UTC palette, Chicago day, Chicago palette)
    zone_cases: list[tuple[str, date, str, date, str]] = [
        # 03:00 UTC on 24 Dec is 21:00 CST on 23 Dec.
        ("2026-12-24T03:00:00Z", date(2026, 12, 24), "christmas", date(2026, 12, 23), "default"),
        ("2026-12-24T05:59:00Z", date(2026, 12, 24), "christmas", date(2026, 12, 23), "default"),
        # Chicago midnight at the start of 24 Dec is 06:00 UTC.
        ("2026-12-24T06:00:00Z", date(2026, 12, 24), "christmas", date(2026, 12, 24), "christmas"),
        # 03:00 UTC on 26 Dec is 21:00 CST on 25 Dec, still Christmas in Chicago.
        ("2026-12-26T03:00:00Z", date(2026, 12, 26), "default", date(2026, 12, 25), "christmas"),
        ("2026-12-26T05:59:00Z", date(2026, 12, 26), "default", date(2026, 12, 25), "christmas"),
        # Chicago midnight at the start of 26 Dec ends Christmas.
        ("2026-12-26T06:00:00Z", date(2026, 12, 26), "default", date(2026, 12, 26), "default"),
        # 03:00 UTC on 27 Dec is 21:00 CST on 26 Dec.
        ("2026-12-27T03:00:00Z", date(2026, 12, 27), "default", date(2026, 12, 26), "default"),
        # 03:00 UTC on 1 Jan is 21:00 CST on 31 Dec.
        ("2027-01-01T03:00:00Z", date(2027, 1, 1), "newyear", date(2026, 12, 31), "default"),
        ("2027-01-01T06:00:00Z", date(2027, 1, 1), "newyear", date(2027, 1, 1), "newyear"),
        # Daylight time: Chicago is UTC-5, so the local day changes at 05:00 UTC.
        ("2026-07-02T04:59:00Z", date(2026, 7, 2), "default", date(2026, 7, 1), "default"),
    ]
    zone_total = 0
    for instant, utc_day, utc_palette, chi_day, chi_palette in zone_cases:
        for tz_name, exp_day, exp_palette in (
            ("UTC", utc_day, utc_palette),
            (None, utc_day, utc_palette),
            ("America/Chicago", chi_day, chi_palette),
        ):
            zone_total += 1
            got_day = parse_day(None, tz_name, instant)
            got_palette = resolve("auto", got_day)
            if got_day != exp_day or got_palette != exp_palette:
                print(
                    f"FAIL {instant} {tz_name or 'default'} got {got_day} {got_palette} "
                    f"expected {exp_day} {exp_palette}",
                    file=sys.stderr,
                )
                failed += 1
    # An explicit day is used as written, whatever the timezone.
    zone_total += 1
    if parse_day("2026-12-26", "America/Chicago", "2026-12-24T03:00:00Z") != date(2026, 12, 26):
        print("FAIL explicit day was shifted by the timezone", file=sys.stderr)
        failed += 1
    # Invalid timezone names are rejected with a message that names the timezone.
    for bad in ("Mars/Base", "America/Chcago"):
        zone_total += 1
        try:
            load_timezone(bad)
        except ValueError as exc:
            if "timezone" not in str(exc) or "America/Chicago" not in str(exc):
                print(f"FAIL unclear timezone error for {bad}: {exc}", file=sys.stderr)
                failed += 1
        else:
            print(f"FAIL invalid timezone {bad} was accepted", file=sys.stderr)
            failed += 1
    total = len(cases) + 6 + len(holiday_names) + 1 + zone_total
    passed = total - failed
    print(f"{passed}/{total} resolver cases passed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
