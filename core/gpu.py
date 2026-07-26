# -*- coding: utf-8 -*-
"""Graphics hardware detection for Windows, Linux and macOS.

Reports facts only — which card is present and, for AMD, which LLVM target it
maps to. Turning that into an install recipe is :mod:`core.backends`' job.
"""
from __future__ import annotations

import json
import platform
import re
import subprocess
from pathlib import Path

# Keep a spawned console window from flashing on Windows.
_NO_WINDOW = 0x08000000 if platform.system() == "Windows" else 0

#: Marketing model number -> LLVM target. Workstation parts carry the same
#: number as their consumer sibling (PRO W7900 -> 7900), so one table does both.
#: Only architectures that current ROCm builds actually support are listed;
#: anything older resolves to no target and falls back to the CPU backend.
_RADEON_GFX = {
    "9070": "gfx1201",
    "9060": "gfx1200",
    "7900": "gfx1100",
    "7800": "gfx1101",
    "7700": "gfx1101",
    "7650": "gfx1102",
    "7600": "gfx1102",
    "8060": "gfx1151",  # Radeon 8060S / Ryzen AI Max APUs
}

_GFX_ARCH_LABEL = {
    "gfx1100": "RDNA 3",
    "gfx1101": "RDNA 3",
    "gfx1102": "RDNA 3",
    "gfx1151": "RDNA 3.5",
    "gfx1200": "RDNA 4",
    "gfx1201": "RDNA 4",
}

_DISCRETE_HINTS = (
    "radeon rx", "rx ", "geforce", "rtx", "gtx", "nvidia", "quadro", "tesla",
    "titan", "radeon pro", "arc ",
)

_AMD_HINTS = ("radeon", "amd ", "firepro")
_NVIDIA_HINTS = ("nvidia", "geforce", "rtx", "gtx", "quadro", "tesla", "titan")
_INTEL_HINTS = ("intel", "arc ", "iris", "uhd graphics", "hd graphics")


def _run(args: list[str], timeout: int = 20) -> str:
    try:
        result = subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=_NO_WINDOW,
        )
        return result.stdout or ""
    except (OSError, subprocess.SubprocessError):
        return ""


def _windows_names() -> list[str]:
    out = _run([
        "powershell", "-NoProfile", "-NonInteractive", "-Command",
        "Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name",
    ])
    return [line.strip() for line in out.splitlines() if line.strip()]


def _linux_names() -> list[str]:
    names: list[str] = []
    # -mm gives machine-readable quoted fields: class, vendor, device, ...
    for line in _run(["lspci", "-mm"], timeout=10).splitlines():
        fields = re.findall(r'"([^"]*)"', line)
        if len(fields) >= 3 and fields[0] in (
            "VGA compatible controller", "3D controller", "Display controller"
        ):
            names.append(f"{fields[1]} {fields[2]}".strip())
    if names:
        return names

    # No pciutils installed: fall back to sysfs vendor IDs.
    vendors = {"0x1002": "AMD Radeon", "0x10de": "NVIDIA", "0x8086": "Intel"}
    for path in sorted(Path("/sys/class/drm").glob("card[0-9]*/device/vendor")):
        try:
            vendor_id = path.read_text().strip().lower()
        except OSError:
            continue
        if vendor_id in vendors:
            names.append(f"{vendors[vendor_id]} GPU")
    return names


def _macos_names() -> list[str]:
    out = _run(["system_profiler", "-json", "SPDisplaysDataType"], timeout=30)
    try:
        data = json.loads(out)
    except ValueError:
        return []
    names = []
    for entry in data.get("SPDisplaysDataType", []) or []:
        name = entry.get("sppci_model") or entry.get("_name")
        if name:
            names.append(str(name).strip())
    return names


def _gpu_names() -> list[str]:
    system = platform.system()
    if system == "Windows":
        return _windows_names()
    if system == "Linux":
        return _linux_names()
    if system == "Darwin":
        return _macos_names()
    return []


def _vendor_of(name: str) -> str:
    lowered = name.lower()
    if any(hint in lowered for hint in _NVIDIA_HINTS):
        return "NVIDIA"
    if any(hint in lowered for hint in _AMD_HINTS):
        return "AMD"
    if any(hint in lowered for hint in _INTEL_HINTS):
        return "Intel"
    if "apple" in lowered:
        return "Apple"
    return "Unknown"


def _amd_gfx(name: str) -> str | None:
    """Map an AMD marketing name to its LLVM target, if we know it."""
    # Match a bare 4-digit model number so "RX 7800 XT", "PRO W7800" and
    # "Radeon(TM) RX 7800XT" all land on the same entry.
    for match in re.finditer(r"(?<!\d)(\d{4})(?!\d)", name):
        target = _RADEON_GFX.get(match.group(1))
        if target:
            return target
    return None


def _nvidia_is_legacy(name: str) -> bool:
    """True for cards dropped by CUDA 13 (Maxwell, Pascal, Volta)."""
    lowered = name.lower()
    if "titan v" in lowered:
        return True
    match = re.search(r"(?:gtx|rtx)\s*(\d{3,4})", lowered)
    if not match:
        return False
    model = int(match.group(1))
    # GTX 9xx and GTX 10xx are pre-Turing. RTX cards are all Turing or newer.
    if "gtx" in lowered:
        return 900 <= model <= 1999
    return False


def detect() -> dict:
    """Describe the GPU we should target.

    Returns a dict with ``name``, ``vendor``, ``gfx`` (AMD LLVM target or
    ``None``), ``arch`` (human label or ``None``), ``legacy`` (NVIDIA cards
    that need the older CUDA build) and ``all_names``.
    """
    names = _gpu_names()
    system = platform.system()

    # Apple Silicon reports as "Apple M-series"; treat the SoC as the GPU.
    if system == "Darwin" and platform.machine() in ("arm64", "aarch64"):
        return {
            "name": names[0] if names else f"Apple {platform.machine()}",
            "vendor": "Apple",
            "gfx": None,
            "arch": "Apple Silicon",
            "legacy": False,
            "all_names": names,
        }

    # Prefer a discrete card when an integrated one is also present.
    chosen = next(
        (n for n in names if any(h in n.lower() for h in _DISCRETE_HINTS)),
        names[0] if names else "",
    )

    vendor = _vendor_of(chosen) if chosen else "Unknown"
    gfx = _amd_gfx(chosen) if vendor == "AMD" else None
    return {
        "name": chosen or "",
        "vendor": vendor,
        "gfx": gfx,
        "arch": _GFX_ARCH_LABEL.get(gfx or ""),
        "legacy": vendor == "NVIDIA" and _nvidia_is_legacy(chosen),
        "all_names": names,
    }


if __name__ == "__main__":  # manual check: python -m core.gpu
    for key, value in detect().items():
        print(f"{key:10s} {value}")
