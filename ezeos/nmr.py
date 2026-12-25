"""J-coupling gates and published pulse timing for SpinQ's NMR desktops (0.4.11, 0.4.13).

In a liquid-state NMR processor the qubits are nuclear spins of one molecule and the two-qubit
interaction is the scalar J coupling, always on. In the rotating frame the coupling term is
``H = 2*pi*J * Iz_a * Iz_b = (pi*J/2) * Z_a Z_b`` (hbar = 1, J in Hz), so a free evolution of
``t`` seconds is exactly ``rzz(pi*J*t)`` on that pair. A CZ therefore needs a delay of
``1/(2|J|)`` (the "1/2J" free evolution of SpinQ's papers) plus two local Z rotations, and on a
molecule with more than two spins the couplings to the spectators are cancelled with a spin echo
(an X pulse on each spectator halfway through and at the end).

Published couplings (only figures with a public source):

- SpinQ Gemini / Gemini Mini: dimethyl phosphite, qubits 31P and 1H, "The J coupling between the
  1H and 31P nuclear spins is 697.4 Hz" (arXiv:2101.10017v2, 2021-02-23, Fig. 4, also EPJ Quantum
  Technology, doi:10.1140/epjqt/s40507-021-00109-8; Feng et al., arXiv:2310.09386, Fig. 49, says the
  table holds for "Gemini and Gemini Mini"; read 2026-12-20). The same paper gives "about 800 us"
  for a whole CNOT; 1/(2J) = 717 us is the free-evolution part of it.
- SpinQ Triangulum: three 19F spins of C2F3I with J12, J13, J23 = -128, 68, 49 Hz
  (SpinQ, arXiv:2202.02983, read 2026-12-18).

Published pulses and relaxation (0.4.13, :data:`SPINS`):

- SpinQ Gemini (arXiv:2101.10017v2, read 2026-12-22): "Single-qubit 90 degree rotation gates can
  be realized using square pulses of 20us and 10us for 31P and 1H, respectively" (III.2); "The 31P
  spin has a T1 and T2 of 7.2 s and 0.5 s" and "The 1H spin has a T1 and T2 of 4 s and 0.3 s"
  (III.1); "The time for a CNOT gate is about 800" us.
- SpinQ Triangulum (arXiv:2202.02983, read 2026-12-22): "The global 90 degree rotation of the
  three qubits can be realized using 10 us square pulses" (III.3); "The T1 and T2 for the 19F spins
  are about 7s and 0.2s" (III.2).
- SpinQ Gemini Mini (https://www.spinq.com/en/technical-spec/spinq-gemini-mini, read 2026-12-25):
  "~3s(T₁)；~150ms(T₂)" for the device; no pulse width is published, so its pulse fields stay None.
  (0.4.13 loaded 8 s / 200 ms from an undated older copy at spinquanta.com; corrected in 0.4.16.)

``cz_delay_s`` alone is the free evolution; :func:`cz_duration_us` adds the echo pulses where
the pulse widths are published. Pulses of other angles are scaled linearly from the 90-degree
square pulse (fixed RF amplitude, rotation angle proportional to pulse length).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from .circuit import Circuit
from .devices import get as get_device


@dataclass(frozen=True)
class JCoupling:
    """A published scalar coupling between qubits ``a`` and ``b`` of one device."""

    a: int
    b: int
    hz: float
    nuclei: str
    source: str

    def __post_init__(self) -> None:
        if self.a == self.b or self.a < 0 or self.b < 0:
            raise ValueError(f"a J coupling needs two different qubits, got {self.a}, {self.b}")
        if self.hz == 0 or not math.isfinite(self.hz):
            raise ValueError(f"J must be a finite non-zero frequency in Hz, got {self.hz}")

    @property
    def pair(self) -> Tuple[int, int]:
        return (min(self.a, self.b), max(self.a, self.b))

    def cz_delay_s(self) -> float:
        """Free evolution needed for a CZ on this pair: 1/(2|J|) seconds."""
        return cz_delay_s(self.hz)


_GEMINI_SOURCE = ("arXiv:2101.10017v2 Fig. 4 (doi:10.1140/epjqt/s40507-021-00109-8); "
                  "arXiv:2310.09386 Fig. 49 (Gemini and Gemini Mini); read 2026-12-20")
_TRIANGULUM_SOURCE = "SpinQ, arXiv:2202.02983 (read 2026-12-18)"

# Qubit 0 is 31P and qubit 1 is 1H on Gemini Mini; on Triangulum the qubits follow the paper's F1-F3.
J_COUPLINGS: Dict[str, Tuple[JCoupling, ...]] = {
    "spinq_gemini": (JCoupling(0, 1, 697.4, "31P-1H", _GEMINI_SOURCE),),
    "spinq_gemini_mini": (JCoupling(0, 1, 697.4, "31P-1H", _GEMINI_SOURCE),),
    "spinq_triangulum": (
        JCoupling(0, 1, -128.0, "19F-19F", _TRIANGULUM_SOURCE),
        JCoupling(0, 2, 68.0, "19F-19F", _TRIANGULUM_SOURCE),
        JCoupling(1, 2, 49.0, "19F-19F", _TRIANGULUM_SOURCE),
    ),
}


@dataclass(frozen=True)
class Spin:
    """Published pulse width and relaxation of one NMR qubit; None where nothing is published."""

    qubit: int
    nucleus: str
    pi2_us: Optional[float]   # 90-degree square pulse, microseconds
    t1_s: Optional[float]
    t2_s: Optional[float]
    source: str
    approximate: bool = False  # the source says "about"

    def __post_init__(self) -> None:
        for name in ("pi2_us", "t1_s", "t2_s"):
            v = getattr(self, name)
            if v is not None and (not math.isfinite(v) or v <= 0):
                raise ValueError(f"{name} must be a positive number or None, got {v}")

    def pulse_us(self, angle: float) -> float:
        """Square-pulse length for a rotation of ``angle`` radians (linear in the angle)."""
        if self.pi2_us is None:
            raise ValueError(f"no published pulse width for qubit {self.qubit} ({self.nucleus})")
        return abs(angle) / (math.pi / 2) * self.pi2_us


_GEMINI_PULSES = "arXiv:2101.10017v2 III.1-III.2 (read 2026-12-22)"
_TRIANGULUM_PULSES = "SpinQ, arXiv:2202.02983 III.2-III.3 (read 2026-12-22)"
_GEMINI_MINI_SPEC = "https://www.spinq.com/en/technical-spec/spinq-gemini-mini (read 2026-12-25)"

SPINS: Dict[str, Tuple[Spin, ...]] = {
    "spinq_gemini": (Spin(0, "31P", 20.0, 7.2, 0.5, _GEMINI_PULSES),
                     Spin(1, "1H", 10.0, 4.0, 0.3, _GEMINI_PULSES)),
    "spinq_triangulum": tuple(Spin(q, "19F", 10.0, 7.0, 0.2, _TRIANGULUM_PULSES, approximate=True)
                              for q in range(3)),
    # one device-wide T1/T2 on the spec page, repeated on both spins
    "spinq_gemini_mini": (Spin(0, "31P", None, 3.0, 0.15, _GEMINI_MINI_SPEC, approximate=True),
                          Spin(1, "1H", None, 3.0, 0.15, _GEMINI_MINI_SPEC, approximate=True)),
}

# Whole-gate durations the vendor publishes, in microseconds, to check the model against.
PUBLISHED_CNOT_US: Dict[str, float] = {"spinq_gemini": 800.0}  # "about 800", arXiv:2101.10017v2


def spins(device: str) -> Tuple[Spin, ...]:
    """Published pulse/relaxation data of each qubit of an NMR device; KeyError if none."""
    key = get_device(device).key
    if key not in SPINS:
        raise KeyError(f"no published pulse data for '{device}' (NMR devices: {', '.join(SPINS)})")
    return SPINS[key]


def cz_duration_us(device: str, a: int, b: int) -> float:
    """Wall time of :func:`cz_sequence`: the 1/(2|J|) delay plus the two echo X pulses.

    The X (180-degree) pulses on the spectators run in parallel, so each costs the longest
    spectator pi pulse; the closing Z rotations are frame changes and take no time. ValueError
    when a spectator's pulse width is not published.
    """
    j = coupling(device, a, b)
    sp = [s for s in spins(device) if s.qubit not in (a, b)]
    echo = max((s.pulse_us(math.pi) for s in sp), default=0.0)
    return j.cz_delay_s() * 1e6 + 2 * echo


def cnot_duration_us(device: str, control: int, target: int) -> float:
    """CNOT = (I x H) CZ (I x H): the CZ plus two 90-degree pulses on the target."""
    tgt = [s for s in spins(device) if s.qubit == target]
    if not tgt:
        raise KeyError(f"'{device}' has no qubit {target}")
    return cz_duration_us(device, control, target) + 2 * tgt[0].pulse_us(math.pi / 2)


def cz_dephasing(device: str, a: int, b: int) -> Dict[int, float]:
    """exp(-t/T2) on each qubit of the device during one CZ of ``a``, ``b``.

    The T2 coherence factor every qubit keeps after the CZ's wall time; ValueError if a pulse
    width or a T2 needed for it is not published.
    """
    t_s = cz_duration_us(device, a, b) * 1e-6
    out: Dict[int, float] = {}
    for s in spins(device):
        if s.t2_s is None:
            raise ValueError(f"no published T2 for qubit {s.qubit} of '{device}'")
        out[s.qubit] = math.exp(-t_s / s.t2_s)
    return out


def couplings(device: str) -> Tuple[JCoupling, ...]:
    """Published J couplings of a device (key or alias); KeyError if none are published."""
    key = get_device(device).key
    if key not in J_COUPLINGS:
        raise KeyError(f"no published J couplings for '{device}' (NMR devices: {', '.join(J_COUPLINGS)})")
    return J_COUPLINGS[key]


def coupling(device: str, a: int, b: int) -> JCoupling:
    pair = (min(a, b), max(a, b))
    for c in couplings(device):
        if c.pair == pair:
            return c
    raise KeyError(f"'{device}' has no published J coupling between qubits {a} and {b}")


def cz_delay_s(j_hz: float) -> float:
    """1/(2|J|): the free evolution that turns the J coupling into a CZ (up to local Z)."""
    if j_hz == 0 or not math.isfinite(j_hz):
        raise ValueError(f"J must be a finite non-zero frequency in Hz, got {j_hz}")
    return 1.0 / (2.0 * abs(j_hz))


def free_evolution(device: str, t_s: float) -> Circuit:
    """Exact free evolution of ``t_s`` seconds under every published coupling of the device."""
    if t_s < 0:
        raise ValueError(f"time must be >= 0, got {t_s}")
    dev = get_device(device)
    c = Circuit(dev.qubits, name=f"{dev.key}_free_{t_s:g}s")
    for j in couplings(device):
        c.rzz(math.pi * j.hz * t_s, j.a, j.b)
    return c


def cz_sequence(device: str, a: int, b: int) -> Circuit:
    """A CZ on qubits ``a``, ``b`` from the J coupling alone.

    Delay 1/(2|J_ab|) under all couplings, with a spin echo (X at half time and at the end) on
    every other qubit, then rz(-theta) on ``a`` and ``b`` where theta = sign(J)*pi/2. The result
    equals ``cz(a, b)`` up to a global phase (checked against the exact unitary in the tests).
    """
    j = coupling(device, a, b)
    dev = get_device(device)
    t = j.cz_delay_s()
    spectators = [q for q in range(dev.qubits) if q not in (a, b)]
    c = Circuit(dev.qubits, name=f"{dev.key}_cz_{a}_{b}")
    half = free_evolution(device, t / 2)
    c.extend(half)
    for q in spectators:
        c.x(q)
    c.extend(half)
    for q in spectators:
        c.x(q)
    theta = math.copysign(math.pi / 2, j.hz)
    c.rz(-theta, a)
    c.rz(-theta, b)
    return c


def cz_delays(device: str) -> List[Tuple[Tuple[int, int], float, float]]:
    """(pair, J in Hz, CZ delay in microseconds) for every published coupling."""
    return [(j.pair, j.hz, j.cz_delay_s() * 1e6) for j in couplings(device)]


def report(device: str) -> str:
    dev = get_device(device)
    lines = [f"{dev.vendor} {dev.model}: J couplings (published) and CZ free-evolution delay 1/(2|J|)",
             f"{'pair':<8}{'nuclei':<10}{'J (Hz)':>10}{'delay (us)':>13}"]
    for j in couplings(device):
        lines.append(f"{j.pair[0]}-{j.pair[1]:<6}{j.nuclei:<10}{j.hz:>10.1f}{j.cz_delay_s() * 1e6:>13.1f}")
    lines.append(f"source: {couplings(device)[0].source}")
    key = get_device(device).key
    if key in SPINS:
        lines.append(f"{'qubit':<7}{'nucleus':<9}{'90deg (us)':>11}{'T1 (s)':>8}{'T2 (s)':>8}")
        for s in SPINS[key]:
            pw = f"{s.pi2_us:g}" if s.pi2_us is not None else "n/p"
            t1 = f"{s.t1_s:g}" if s.t1_s is not None else "n/p"
            t2 = f"{s.t2_s:g}" if s.t2_s is not None else "n/p"
            lines.append(f"{s.qubit:<7}{s.nucleus:<9}{pw:>11}{t1:>8}{t2:>8}")
        lines.append(f"pulses: {SPINS[key][0].source}")
        try:
            for j in couplings(device):
                lines.append(f"CZ {j.pair[0]}-{j.pair[1]} with echo pulses: "
                             f"{cz_duration_us(device, *j.pair):.1f} us")
        except ValueError:
            lines.append("CZ wall time: pulse widths not published (n/p), delay only")
        if key in PUBLISHED_CNOT_US:
            lines.append(f"published CNOT: about {PUBLISHED_CNOT_US[key]:g} us")
    else:
        lines.append("delays exclude RF pulse lengths, which SpinQ does not publish")
    return "\n".join(lines)


def nmr_devices() -> Sequence[str]:
    return tuple(J_COUPLINGS)
