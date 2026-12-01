# Quantum hardware you can buy (November 2026)

This is the catalog behind `ezeos.devices`. Prices are public list prices or figures reported
in the press; most vendors sell by quote only. Everything here is **experimental and may be
out of date**: check with the manufacturer before relying on it.

## Chips sold on their own (bring your own fridge and control electronics)

| Manufacturer | Model | Qubits | Technology | Price | Source |
|---|---|---|---|---|---|
| QuantWare (Netherlands) | Soprano-D5 | 5 | superconducting transmon | from EUR 60,000 | <https://quantware.com/product/soprano> |
| QuantWare | Contralto-D21 | 21 | superconducting transmon | from EUR 300,000 | <https://quantware.com/product/contralto> |
| QuantWare | Tenor-D64 | 64 | superconducting transmon | on request | <https://www.quantware.com/product/tenor> |
| Rigetti Computing (USA) | Novera QPU | 9 | superconducting, tunable couplers | about USD 900,000 for the QPU | <https://www.rigetti.com/> |

A bare QPU needs a dilution refrigerator and room-temperature control electronics
(for example Qblox, Quantum Machines or Zurich Instruments). EZE OS stops at the gate level:
it writes native-gate OpenQASM 3 that the lab's control stack calibrates into pulses.

## Complete on-premises systems

| Manufacturer | Model | Qubits | Technology | Price | Source |
|---|---|---|---|---|---|
| IQM (Finland) | IQM Spark | 5 | superconducting | reported under EUR 1M | <https://iqm.tech/products/iqm-spark/> |
| IQM | Radiance 20 / 54 / 150 | 20 / 54 / 150 | superconducting, square lattice (54, 150); median CZ 99.51 % (20), 99.5 % (54); typical spec PRX ≥ 99.9 %, CZ ≥ 99.3 %, readout ≥ 97.0 %, PRX ≤ 40 ns, CZ ≤ 60 ns; delivery from 6 months (IQM, read 2026-12-01) | quote (no public price) | <https://iqm.tech/products/iqm-radiance/> |
| IBM (USA) | Quantum System Two, Heron processors | 156 per Heron | superconducting | quote | <https://www.ibm.com/quantum> |
| IonQ (USA) | Forte Enterprise | 36 | trapped ion | quote | <https://ionq.com/> |
| Quantinuum (USA/UK) | Helios | 98 | trapped ion; 1q fidelity 99.9975 %, 2q 99.921 % (Quantinuum, 2025-11-05) | contract | <https://www.quantinuum.com/blog/introducing-helios-the-most-accurate-quantum-computer-in-the-world> |
| AQT (Austria) | IBEX Q1 | 12 | trapped ion (Ca+), 19-inch rack, fully connected; 2q fidelity 97.7 % average over all pairs (AWS, 2025-11-18) | quote | <https://www.aqt.eu/>, <https://aws.amazon.com/blogs/quantum-computing/amazon-braket-launches-trapped-ion-quantum-computer-from-alpine-quantum-technologies> |
| Rigetti | Novera full system | 9 | superconducting | two systems reported at about USD 5.7M | <https://www.rigetti.com/> |
| Pasqal (France) | Orion | 140+ atoms | neutral atoms, analog | contract | <https://www.pasqal.com/> |

## Cloud-only processors

| Manufacturer | Model | Qubits | Technology | Access | Source |
|---|---|---|---|---|---|
| Rigetti | Cepheus-1-108Q | 108 | superconducting, twelve 9-qubit chiplets (3×4), tunable couplers; median 2q fidelity 99.1 % (~60 ns), median 1q 99.9 % (Rigetti, 2026-04-07) | Amazon Braket, general availability 2026-04-07; no public price | <https://www.nasdaq.com/press-release/rigetti-announces-general-availability-108-qubit-system-2026-04-07>, <https://aws.amazon.com/blogs/quantum-computing/amazon-braket-launches-rigetti-cepheus-1-108q-superconducting-device/> |

EZE OS models the Cepheus lattice as a 9×12 square grid (up to four neighbours per qubit, as AWS
describes it); the live calibration can disable individual couplers.

## Desktop and educational machines

| Manufacturer | Model | Qubits | Technology | Price | Source |
|---|---|---|---|---|---|
| SpinQ (China) | Gemini Mini | 2 | NMR, room temperature | about USD 8,700 | <https://www.spinquanta.com/> |
| SpinQ | Triangulum | 3 | NMR, room temperature | about USD 58,000 | <https://www.spinquanta.com/> |

## Quantum annealers

| Manufacturer | Model | Qubits | Technology | Price | Source |
|---|---|---|---|---|---|
| D-Wave (Canada/USA) | Advantage2 | 4,400+ | superconducting flux qubits, annealing | on-premises sale by quote | <https://www.dwavequantum.com/solutions-and-products/systems/> |

Annealers do not run gate circuits. EZE OS models them with `ezeos.annealing.QUBO`
and hands the problem to D-Wave's Ocean SDK.

## Gate times

`ezeos.timing.schedule()` builds an as-soon-as-possible schedule of a native circuit from published
gate durations and reports the wall time, busy time and idle time per qubit. Only devices with
published typical times have them: today IQM Radiance 150 (PRX 40 ns, CZ 60 ns). Readout time is
not published, so measurements take `readout_ns` (default 0).

## Native gate sets used by the transpiler

| Device family | Single-qubit | Two-qubit | Notes |
|---|---|---|---|
| IBM Heron | `rz`, `sx`, `x` | `cz` | RZ is virtual (frame change) |
| IQM | `prx` | `cz` | RZ synthesized from PRX. Radiance: "arbitrary X and Y rotations" and CZ native ([IQM Radiance](https://iqm.tech/products/iqm-radiance/), read 2026-12-01) |
| Quantinuum Helios | `u1q` (TKET `PhasedX`), `rz` (virtual) | `zzmax` (ZZ() = exp(-iπ/4 Z⊗Z), TKET `ZZMax`), `rzz` (TKET `ZZPhase`) | CX uses the fixed-angle ZZ(); TKET angles are in units of π. Rxxyyzz (TK2) only on request ([Quantinuum docs](https://docs.quantinuum.com/systems/user_guide/hardware_user_guide/system_operation.html), read 2026-11-28) |
| IonQ Forte | `gpi`, `gpi2` | `zz` (ZZ, angle in turns) | RZ tracked as a virtual frame; ZZ commutes with it. MS is Aria-only ([IonQ docs](https://docs.ionq.com/guides/getting-started-with-native-gates), read 2026-11-27) |
| AQT IBEX Q1 | `r` (R(θ, φ), θ ∈ [0, π], φ ∈ [0, 2π]), `rz` | `rxx` (θ ∈ (0, π/2]) | The AQT API accepts only R, RZ, RXX and a final measurement; `AQTBackend.check()` enforces the ranges ([qiskit-aqt-provider guide](https://qiskit-community.github.io/qiskit-aqt-provider/guide.html), read 2026-11-29) |
| QuantWare, SpinQ | `rx`, `ry`, `rz` | `cz` | depends on the buyer's control stack |
| Rigetti Cepheus-1-108Q | `rx` (only ±π/2 and ±π), `rz` (any angle) | `cz` | RY(θ) = RX(π/2)·RZ(−θ)·RX(−π/2); `rigetti_cepheus_check()` rejects uncalibrated RX. CZ replaces Ankaa's iSWAP ([qBraid guide](https://docs.qbraid.com/v2/sdk/user-guide/providers/rigetti), [AWS blog, 2026-06-01](https://aws.amazon.com/blogs/quantum-computing/amazon-braket-launches-rigetti-cepheus-1-108q-superconducting-device/), read 2026-11-30). The AWS blog lists RX and RY; qBraid lists RX and RZ, which EZE OS follows |
| Rigetti Novera | `rx`, `rz` | `cz`, `iswap` | native set not yet confirmed with a public source; RX is also emitted only at ±π/2 and ±π |

Further reading used to compile this list:
<https://postquantum.com/quantum-computing/merchant-qpu-market/>
