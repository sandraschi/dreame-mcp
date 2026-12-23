"""Decode raw Dreame property values into readable telemetry.

Codes follow custom_components/dreame_vacuum/dreame/types.py in the Tasshack
reference (DreameVacuumState, DreameVacuumChargingStatus,
DreameVacuumSuctionLevel, DreameVacuumErrorCode). Units were checked against a
live r2566a on 2026-12-23: 4.2 counts minutes and 4.3 counts whole m2.
"""

from __future__ import annotations

import sys

STATE_NAMES = {
    1: "sweeping",
    2: "idle",
    3: "paused",
    4: "error",
    5: "returning",
    6: "charging",
    7: "mopping",
    8: "drying",
    9: "washing",
    10: "returning_to_wash",
    11: "building",
    12: "sweeping_and_mopping",
    13: "charging_completed",
    14: "upgrading",
    15: "clean_summon",
    16: "station_reset",
    17: "returning_install_mop",
    18: "returning_remove_mop",
    19: "water_check",
    20: "clean_add_water",
    21: "washing_paused",
    22: "auto_emptying",
    23: "remote_control",
    24: "smart_charging",
    25: "second_cleaning",
    26: "human_following",
    27: "spot_cleaning",
    28: "returning_auto_empty",
    29: "waiting_for_task",
    30: "station_cleaning",
    31: "returning_to_drain",
    32: "draining",
    33: "auto_water_draining",
    34: "emptying",
    35: "dust_bag_drying",
    36: "dust_bag_drying_paused",
    37: "heading_to_extra_cleaning",
    38: "extra_cleaning",
    95: "finding_pet_paused",
    96: "finding_pet",
    97: "shortcut",
    98: "monitoring",
    99: "monitoring_paused",
    101: "initial_deep_cleaning",
    102: "initial_deep_cleaning_paused",
    103: "sanitizing",
    104: "sanitizing_with_dry",
    105: "changing_mop",
    106: "changing_mop_paused",
    107: "floor_maintaining",
    108: "floor_maintaining_paused",
}

# Working on the floor. CHARGING(6) and BUILDING(11) are not cleaning.
CLEANING_STATES = frozenset({1, 7, 12, 25, 27, 38, 101})
# Driving around, so the map and the position change.
MOVING_STATES = CLEANING_STATES | {5, 10, 11, 15, 17, 18, 23, 26, 28, 31, 37, 96, 97, 98, 107}

SUCTION_NAMES = {0: "quiet", 1: "standard", 2: "strong", 3: "turbo"}

# DreameVacuumChargingStatus: 1 charging, 2 NOT charging, 3 completed, 5 returning to charge.
_CHARGING = 1


def state_name(code: int) -> str:
    return STATE_NAMES.get(code, f"state_{code}")


def suction_name(code: int | None) -> str:
    if code is None:
        return "unknown"
    return SUCTION_NAMES.get(code, f"level_{code}")


def error_name(code: int | None) -> str | None:
    """Name of the fault the robot reports, or None when it reports none."""
    if not code or code < 0:
        return None
    types = sys.modules.get("custom_components.dreame_vacuum.dreame.types")
    try:
        return types.DreameVacuumErrorCode(code).name.lower()  # type: ignore[union-attr]
    except (AttributeError, ValueError):
        return f"error_{code}"


def decode_status(raw: dict) -> dict:
    """Turn {"siid.piid": value} into the fields of DreameStatus."""
    state = raw.get("2.1") or 0
    return {
        "state": state_name(state),
        "battery": int(raw.get("3.1") or 0),
        "fan_speed": suction_name(raw.get("4.4")),
        "is_charging": raw.get("3.2") == _CHARGING,
        "is_cleaning": state in CLEANING_STATES,
        "cleaned_area": float(raw.get("4.3") or 0),
        "cleaning_time": int(raw.get("4.2") or 0) * 60,
        "robot_error": error_name(raw.get("2.2")),
    }
