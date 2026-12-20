"""J-coupling gates for SpinQ's NMR desktops (0.4.11).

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

The delays below are lower bounds: they leave out the RF pulse lengths, which SpinQ does not
publish.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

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
    "spinq_gemini_mini": (JCoupling(0, 1, 697.4, "31P-1H", _GEMINI_SOURCE),),
    "spinq_triangulum": (
        JCoupling(0, 1, -128.0, "19F-19F", _TRIANGULUM_SOURCE),
        JCoupling(0, 2, 68.0, "19F-19F", _TRIANGULUM_SOURCE),
        JCoupling(1, 2, 49.0, "19F-19F", _TRIANGULUM_SOURCE),
    ),
}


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
    lines.append("delays exclude RF pulse lengths, which SpinQ does not publish")
    return "\n".join(lines)


def nmr_devices() -> Sequence[str]:
    return tuple(J_COUPLINGS)
