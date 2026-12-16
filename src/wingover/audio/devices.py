"""Audio device discovery. Prefers the WASAPI host API on Windows."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import sounddevice as sd

Kind = Literal["input", "output"]
PREFERRED_HOSTAPIS = ("Windows WASAPI", "Windows DirectSound", "MME")


@dataclass(frozen=True)
class AudioDevice:
    index: int
    name: str
    hostapi: str
    max_input_channels: int
    max_output_channels: int
    default_samplerate: float
    is_default: bool = False

    @property
    def is_wasapi(self) -> bool:
        return self.hostapi == "Windows WASAPI"

    @property
    def label(self) -> str:
        return f"{self.name} ({self.hostapi})"


def _hostapi_names() -> list[str]:
    return [h["name"] for h in sd.query_hostapis()]


def preferred_hostapi() -> int | None:
    names = _hostapi_names()
    for pref in PREFERRED_HOSTAPIS:
        if pref in names:
            return names.index(pref)
    return 0 if names else None


def _default_index(kind: Kind, hostapi: int | None) -> int | None:
    if hostapi is not None:
        idx = sd.query_hostapis(hostapi)[f"default_{kind}_device"]
        if idx is not None and idx >= 0:
            return int(idx)
    d = sd.default.device[0 if kind == "input" else 1]
    return int(d) if d is not None and d >= 0 else None


def list_devices(kind: Kind | None = None, all_hostapis: bool = False) -> list[AudioDevice]:
    names = _hostapi_names()
    host = preferred_hostapi()
    defaults = {k: _default_index(k, host) for k in ("input", "output")}
    out: list[AudioDevice] = []
    for i, d in enumerate(sd.query_devices()):
        if not all_hostapis and host is not None and d["hostapi"] != host:
            continue
        if kind == "input" and d["max_input_channels"] < 1:
            continue
        if kind == "output" and d["max_output_channels"] < 1:
            continue
        is_default = (kind is not None and defaults.get(kind) == i) or (
            kind is None and i in defaults.values()
        )
        out.append(
            AudioDevice(
                index=i,
                name=str(d["name"]),
                hostapi=names[d["hostapi"]],
                max_input_channels=int(d["max_input_channels"]),
                max_output_channels=int(d["max_output_channels"]),
                default_samplerate=float(d["default_samplerate"]),
                is_default=is_default,
            )
        )
    return out


def resolve_device(spec: str | int | None, kind: Kind) -> AudioDevice:
    """Resolve ``None`` (system default), an index, or a case-insensitive name substring."""
    devices = list_devices(kind)
    if spec is None or (isinstance(spec, str) and spec.strip().lower() in {"", "default", "auto"}):
        for d in devices:
            if d.is_default:
                return d
        if devices:
            return devices[0]
        raise LookupError(f"no {kind} audio device found")
    if isinstance(spec, int) or (isinstance(spec, str) and spec.isdigit()):
        idx = int(spec)
        for d in list_devices(kind, all_hostapis=True):
            if d.index == idx:
                return d
        raise LookupError(f"no {kind} audio device with index {idx}")
    needle = spec.lower()
    for pool in (devices, list_devices(kind, all_hostapis=True)):
        for d in pool:
            if needle in d.name.lower():
                return d
    raise LookupError(f"no {kind} audio device matching {spec!r}")
