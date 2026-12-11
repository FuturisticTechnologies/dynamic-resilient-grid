"""Equipment profile: the charger, plug-in and heat-pump assumptions in one file (DRG-150).

The profile file holds the values that describe the equipment in a scenario:
charger rating, plug-in window and frequency, and the heat-pump rating and
coefficient-of-performance (COP) curve. ``load_config`` reads it, checks every
value, and merges it over ``electrification.ev`` / ``electrification.heat_pump``
so the rest of the code keeps reading the same keys. Each output carries a
``stamp`` (profile name, file hash and effective values) so a result can be
traced to the equipment that produced it.
"""

from __future__ import annotations

import copy
import hashlib
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

EV_FIELDS: dict[str, tuple[float, float]] = {
    # field -> (lowest allowed, highest allowed); a field is required
    "charger_kw": (0.1, 50.0),
    "window_start_hour": (0.0, 24.0),
    "window_end_hour": (0.0, 24.0),
    "weekday_charge_probability": (0.0, 1.0),
    "weekend_charge_probability": (0.0, 1.0),
}
HEAT_PUMP_FIELDS: dict[str, tuple[float, float]] = {
    "rated_kw": (0.1, 50.0),
    "cop_reference": (0.5, 8.0),
}
COP_RANGE = (0.5, 8.0)
TOP_LEVEL = {"name", "ev", "heat_pump"}


class EquipmentProfileError(ValueError):
    """An equipment profile value is missing, out of range or inconsistent."""


@dataclass(frozen=True)
class EquipmentProfile:
    name: str
    source: str
    sha256: str
    ev: dict[str, float]
    heat_pump: dict[str, Any]

    def apply(self, electrification: dict[str, Any]) -> dict[str, Any]:
        """Return a copy of the electrification section with the profile merged in."""
        merged = copy.deepcopy(electrification)
        merged.setdefault("ev", {}).update(self.ev)
        merged.setdefault("heat_pump", {}).update(
            {k: v for k, v in self.heat_pump.items() if k != "cop_curve"}
        )
        merged["heat_pump"]["cop_curve"] = [list(p) for p in self.heat_pump["cop_curve"]]
        return merged

    def stamp(self) -> dict[str, Any]:
        """What an output records about the equipment that produced it."""
        return {
            "name": self.name,
            "source": self.source,
            "sha256": self.sha256,
            "values": {
                "ev": dict(self.ev),
                "heat_pump": {
                    **{k: v for k, v in self.heat_pump.items() if k != "cop_curve"},
                    "cop_curve": [list(p) for p in self.heat_pump["cop_curve"]],
                },
            },
        }


def _number(section: str, key: str, value: Any, bounds: tuple[float, float], path: Path) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise EquipmentProfileError(f"{path.name}: {section}.{key} must be a number (got {value!r})")
    low, high = bounds
    if not low <= float(value) <= high:
        raise EquipmentProfileError(
            f"{path.name}: {section}.{key} must be between {low:g} and {high:g} (got {value:g})"
        )
    return float(value)


def _section(data: dict[str, Any], name: str, path: Path) -> dict[str, Any]:
    section = data.get(name)
    if not isinstance(section, dict):
        raise EquipmentProfileError(f"{path.name}: missing section '{name}'")
    return section


def _cop_curve(raw: Any, path: Path) -> list[tuple[float, float]]:
    if not isinstance(raw, list) or len(raw) < 2:
        raise EquipmentProfileError(f"{path.name}: heat_pump.cop_curve needs at least two [temp_c, cop] points")
    points: list[tuple[float, float]] = []
    for pair in raw:
        if not isinstance(pair, list) or len(pair) != 2:
            raise EquipmentProfileError(f"{path.name}: heat_pump.cop_curve point {pair!r} is not [temp_c, cop]")
        temp = _number("heat_pump.cop_curve", "temp_c", pair[0], (-60.0, 50.0), path)
        cop = _number("heat_pump.cop_curve", "cop", pair[1], COP_RANGE, path)
        points.append((temp, cop))
    temps = [t for t, _ in points]
    if any(b <= a for a, b in zip(temps, temps[1:], strict=False)):
        raise EquipmentProfileError(f"{path.name}: heat_pump.cop_curve temperatures must strictly increase")
    return points


def load_equipment_profile(path: str | Path) -> EquipmentProfile:
    """Read and validate a profile file. Raises ``EquipmentProfileError`` on any bad value."""
    path = Path(path)
    try:
        raw_bytes = path.read_bytes()
    except OSError as exc:
        raise EquipmentProfileError(f"cannot read equipment profile {path}: {exc}") from exc
    data = yaml.safe_load(raw_bytes.decode("utf-8"))
    if not isinstance(data, dict):
        raise EquipmentProfileError(f"{path.name}: the file must hold a mapping")
    unknown = set(data) - TOP_LEVEL
    if unknown:
        raise EquipmentProfileError(f"{path.name}: unknown key(s) {sorted(unknown)}")
    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        raise EquipmentProfileError(f"{path.name}: 'name' must be a non-empty string")

    ev_raw = _section(data, "ev", path)
    ev = {k: _number("ev", k, ev_raw.get(k), bounds, path) for k, bounds in EV_FIELDS.items() if k in ev_raw}
    missing = set(EV_FIELDS) - set(ev)
    if missing:
        raise EquipmentProfileError(f"{path.name}: ev is missing {sorted(missing)}")
    if ev["window_end_hour"] <= ev["window_start_hour"]:
        raise EquipmentProfileError(f"{path.name}: ev.window_end_hour must be after window_start_hour")

    hp_raw = _section(data, "heat_pump", path)
    heat_pump: dict[str, Any] = {
        k: _number("heat_pump", k, hp_raw.get(k), bounds, path)
        for k, bounds in HEAT_PUMP_FIELDS.items()
        if k in hp_raw
    }
    missing = set(HEAT_PUMP_FIELDS) - set(heat_pump)
    if missing:
        raise EquipmentProfileError(f"{path.name}: heat_pump is missing {sorted(missing)}")
    heat_pump["cop_curve"] = _cop_curve(hp_raw.get("cop_curve"), path)

    return EquipmentProfile(
        name=name.strip(),
        source=path.name,
        sha256=hashlib.sha256(raw_bytes).hexdigest(),
        ev=ev,
        heat_pump=heat_pump,
    )
