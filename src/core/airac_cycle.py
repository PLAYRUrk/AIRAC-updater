"""AIRAC cycle calculation and parsing utilities."""

from datetime import date, timedelta
import re
from typing import Optional


# Known reference point: cycle 1801 was effective on 2018-01-04
EPOCH_DATE = date(2018, 1, 4)
EPOCH_YEAR = 2018
EPOCH_CYCLE = 1
CYCLE_DAYS = 28


def cycle_from_date(d: date = None) -> str:
    """Return the AIRAC cycle identifier (YYNN) for a given date."""
    if d is None:
        d = date.today()

    if d < EPOCH_DATE:
        raise ValueError("Date is before the AIRAC epoch")

    delta_days = (d - EPOCH_DATE).days
    total_cycles = delta_days // CYCLE_DAYS

    # Walk from epoch to find year and cycle number
    current_date = EPOCH_DATE + timedelta(days=total_cycles * CYCLE_DAYS)
    year = current_date.year
    # Find the first cycle of this year
    first_of_year = date(year, 1, 1)
    if first_of_year < EPOCH_DATE:
        first_of_year = EPOCH_DATE

    # Count cycles from epoch to start of this year
    days_to_year_start = (first_of_year - EPOCH_DATE).days
    cycles_before_year = days_to_year_start // CYCLE_DAYS
    first_cycle_date = EPOCH_DATE + timedelta(days=cycles_before_year * CYCLE_DAYS)

    # If first_cycle_date is in previous year, advance one cycle
    if first_cycle_date.year < year:
        first_cycle_date += timedelta(days=CYCLE_DAYS)
        cycles_before_year += 1

    cycle_in_year = total_cycles - cycles_before_year + 1

    yy = str(year)[-2:]
    return f"{yy}{cycle_in_year:02d}"


def cycle_effective_date(cycle_id: str) -> date:
    """Return the effective date of a given AIRAC cycle (YYNN format)."""
    if len(cycle_id) != 4 or not cycle_id.isdigit():
        raise ValueError(f"Invalid cycle ID: {cycle_id}")

    yy = int(cycle_id[:2])
    nn = int(cycle_id[2:])
    year = 2000 + yy if yy >= 18 else 2100 + yy  # handle wrap around 2100

    # Find the first cycle of the target year
    first_of_year = date(year, 1, 1)
    days_to_year = (first_of_year - EPOCH_DATE).days
    cycles_before = days_to_year // CYCLE_DAYS
    first_cycle_date = EPOCH_DATE + timedelta(days=cycles_before * CYCLE_DAYS)

    if first_cycle_date.year < year:
        first_cycle_date += timedelta(days=CYCLE_DAYS)

    return first_cycle_date + timedelta(days=(nn - 1) * CYCLE_DAYS)


def cycle_expiry_date(cycle_id: str) -> date:
    """Return the last valid date of a cycle."""
    return cycle_effective_date(cycle_id) + timedelta(days=CYCLE_DAYS - 1)


def is_cycle_current(cycle_id: str) -> bool:
    """Check if a cycle is the current active one."""
    return cycle_id == cycle_from_date(date.today())


def is_cycle_expired(cycle_id: str) -> bool:
    """Check if a cycle has expired."""
    return date.today() > cycle_expiry_date(cycle_id)


def parse_cycle_from_header(text: str) -> Optional[str]:
    """Extract AIRAC cycle ID from X-Plane navdata file header.

    Looks for patterns like 'data cycle XXYY' or 'AIRAC cycle XXYY'.
    """
    match = re.search(r'(?:data|airac)\s+cycle\s+(\d{4})', text, re.IGNORECASE)
    if match:
        return match.group(1)
    # Also try just a standalone 4-digit cycle pattern after 'cycle'
    match = re.search(r'cycle[:\s]+(\d{4})', text, re.IGNORECASE)
    if match:
        return match.group(1)
    return None


def parse_cycle_from_cycle_info(text: str) -> Optional[str]:
    """Extract AIRAC cycle from cycle_info.txt content.

    These files typically contain lines like:
    AIRAC_CYCLE=2503
    or
    cycle: 2503
    """
    match = re.search(r'(?:AIRAC_CYCLE|cycle)\s*[=:]\s*(\d{4})', text, re.IGNORECASE)
    if match:
        return match.group(1)
    # Fallback: just find any 4-digit number that looks like a cycle
    match = re.search(r'\b(1[89]\d{2}|2[0-9]\d{2})\b', text)
    if match:
        return match.group(1)
    return None
