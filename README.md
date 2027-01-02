# EZE OS

**Experimental software for managing quantum chips.** Mascot: Qubi, the kitten.

EZE OS takes one quantum program and runs it on the chips you can actually buy today:
superconducting QPUs from QuantWare, Rigetti, IQM and IBM, trapped-ion systems from IonQ,
Quantinuum and AQT, desktop NMR machines from SpinQ, and D-Wave annealers. It compiles the
program to each chip's native gates and wiring, schedules jobs like an operating system and
keeps an audit log of everything it does.

Website: <https://ezeos.org/index.php> · Releases: [GitHub Releases](../../releases)

> **EXPERIMENTAL. NO WARRANTY. NO LIABILITY.** See the [disclaimer](#disclaimer) below.

---

## Author and maintainer

- **Author:** Nicolás E. Veiga Palacios
- **Maintained by:** EZE Capital, Switzerland
- **License:** GNU General Public License, version 2 (GPL-2.0-only), the same license as the Linux kernel
- **Status:** open source, pre-1.0, experimental

## What it does

| Layer | Module | What it gives you |
|---|---|---|
| Gates | `ezeos.gates` | 37 exact gate definitions, including vendor natives (`sx`, `prx`, `u1q`, `gpi`, `gpi2`, `ms`, `zz`, `ecr`, `rzz`, `zzmax`) |
| Circuits | `ezeos.circuit` | Fluent circuit API, depth, layers, inverse, ASCII drawing |
| Simulator | `ezeos.simulator` | Pure-Python state-vector simulator (up to 22 qubits), noise from device fidelities |
| Stabilizer | `ezeos.stabilizer` | Clifford tableau simulator (Aaronson-Gottesman) for thousands of qubits, with Pauli and readout noise |
| Devices | `ezeos.devices` | Catalog of purchasable chips: qubits, topology, native gates, dated prices with their kind (`ezeos prices`), published system benchmarks (`ezeos benchmarks`), where each coupling map comes from (`ezeos maps`), source |
| Calibration | `ezeos.calibration` | Reads IBM BackendProperties snapshots (no Qiskit needed), medians per figure, failed couplers, applies them to a device (`ezeos calibration`) |
| NMR | `ezeos.nmr` | Published J couplings, pulse widths and T1/T2 of SpinQ desktops, exact free evolution, CZ via delay + spin echo and its wall time (`ezeos nmr`) |
| Density | `ezeos.density` | Density-matrix engine: T1/T2 thermal relaxation on each idle interval of the schedule (optionally during gates), equal to Qiskit Aer's `thermal_relaxation_error`, plus depolarizing gate errors from published fidelities as in Aer's device model, and readout error (IBM's asymmetric P(0\|1) / P(1\|0)) with tensored readout mitigation; up to 8 active qubits |
| ZNE | `ezeos.zne` | Zero-noise extrapolation as in Mitiq 1.2.0: global, random (2-qubit-only like IBM's `gate_folding`) and layer-wise unitary folding, identity-layer insertion, Richardson, polynomial, linear and exponential extrapolators, IBM's `ZneOptions` defaults, run on the density engine with published noise |
| LRE | `ezeos.lre` | Layerwise Richardson extrapolation as in Mitiq 1.2.0: per-chunk folding (`fold_gates_at_random` or `fold_global`), scale factor vectors, sample matrix and exact zero-noise weights, run on the density engine with published noise |
| Dynamical decoupling | `ezeos.dd` | IBM's DD as qiskit-ibm-runtime 0.53.0 runs it: `XX`, `XpXm` and `XY4` sequences padded into every idle gap of an ALAP or ASAP schedule with Qiskit's `PadDynamicalDecoupling` rules (`middle` / `edges` slack, pulse alignment, `skip_reset_qubits`), IBM `dt` 4 ns; timelines equal to Qiskit's, run on the density engine |
| Twirling | `ezeos.twirling` | Pauli twirling of 2-qubit Clifford gates (tables found from the exact unitaries) and of measurements, IBM's `TwirlingOptions` defaults and strategies (`active`, `active-accum`, `active-circuit`, `all`), Pauli transfer matrices, twirled expectation values on the density engine |
| Timing | `ezeos.timing` | ASAP schedule of native circuits from published gate times: duration, busy and idle time per qubit, T1/T2 idle decay (`ezeos timing`) |
| Transpiler | `ezeos.transpile` | Lowering, routing with SWAP insertion, 1-qubit fusion, native synthesis per vendor |
| Backends | `ezeos.backends` | Adapters for IBM, Amazon Braket, IQM, IonQ, Quantinuum, and OpenQASM 3 export |
| Kernel | `ezeos.kernel` | Jobs, priority scheduler, device resource manager, audit log |
| Annealing | `ezeos.annealing` | QUBO and Ising models, exact and simulated-annealing solvers, D-Wave handoff |
| Zephyr | `ezeos.zephyr` | Zephyr lattice Z(m, t) of D-Wave Advantage2 (equal to `dwave-graphs` 1.3.0), published working-graph sizes, minor-embedding checker (`ezeos zephyr`) |
| Chains | `ezeos.chains` | Chain strength (`uniform_torque_compensation`, `scaled`), chain embedding of an Ising problem and majority-vote unembedding, as in `dwave-system` 1.37.0 |
| Pegasus | `ezeos.pegasus` | Pegasus lattice P(m) of D-Wave Advantage (equal to `dwave-graphs` 1.3.0), Advantage_system6 working-graph size and change log (`ezeos pegasus`) |
| Quantum queries | `ezeos.query` | QQL: SEARCH (Grover), OPTIMIZE (QAOA / annealing), SAMPLE; Doctrine-style builder |
| Doctrine bridge | `bridges/doctrine-php` | PHP package on Doctrine DBAL: quantum queries over MySQL, PostgreSQL, SQLite ... |
| Algorithms | `ezeos.algorithms` | Bell, GHZ, QFT, Bernstein-Vazirani, Deutsch-Jozsa, Grover, QPE, QAOA, VQE |

No third-party dependencies. Vendor SDKs are imported only when you use that vendor's backend.

## Install

```bash
pip install ezeos-0.3.5-py3-none-any.whl     # from the GitHub release
# or from source
pip install .
```

Python 3.10 or newer.

## Quick start

```python
from ezeos import Circuit, devices, transpile, run

bell = Circuit(2).h(0).cx(0, 1).measure_all()
print(run(bell, shots=1000, seed=1).counts)          # {'00': ~500, '11': ~500}

native, report = transpile(bell, devices.get("iqm_spark"))
print(report)                                          # PRX + CZ on IQM's star topology
```

```bash
ezeos devices                                   # chips you can buy, with prices and sources
ezeos gaps --vendor iqm                         # which published figures each chip still lacks
ezeos benchmarks                                # quantum volume, CLOPS, Q-score, GHZ size as published
ezeos maps --source inferred                    # coupling maps: published, inferred or assumed
ezeos nmr triangulum                            # published J couplings and CZ delays of SpinQ NMR desktops
ezeos timing ghz:3 --device cepheus --virtual rz  # wall time and idle T1/T2 decay per qubit
ezeos calibration props_miami.json --device nighthawk  # medians, failed couplers, weakest qubits
ezeos run grover:101 --device rigetti_novera --noisy
ezeos transpile ghz:4 --device quantware_soprano_d5 --qasm3 > ghz.qasm
ezeos anneal 0-1,1-2,2-3,3-0                    # MaxCut as a D-Wave style QUBO
ezeos zephyr Advantage2_system1                 # Zephyr Z(12, 4): ideal vs working qubits and couplers
ezeos pegasus Advantage_system6                 # Pegasus P(16): 5640-qubit fabric, 5612 working
ezeos stabilizer ghz:1000 --shots 8             # Clifford circuits far beyond state-vector size
```

## Doctrine integration

EZE OS reads data through [Doctrine DBAL](https://www.doctrine-project.org/) and answers quantum
queries about it:

```php
$qc = new EzeOs\Doctrine\QuantumConnection($doctrineConnection);
$best = $qc->createQuantumQueryBuilder()
    ->optimize(3)->from('assets')->where('sector != :x')->setParameter('x', 'crypto')
    ->maximize('expected_return')->minimize('risk', 0.5)->on('iqm_radiance_20')
    ->executeQuantumQuery();
```

Layers, the QQL language and the code taken from Doctrine: [docs/DOCTRINE.md](docs/DOCTRINE.md).

## Supported hardware

See [docs/HARDWARE.md](docs/HARDWARE.md) for models, manufacturers, prices and sources.

| Manufacturer | Model | Qubits | Technology | How EZE OS reaches it |
|---|---|---|---|---|
| QuantWare | Soprano-D5, Contralto-D21, Tenor-D64 | 5 / 21 / 64 | superconducting; Soprano-D and Contralto-D 1q 99.9 %, 2q 99.7 % (reference setup); price on request | OpenQASM 3 for your control stack |
| Rigetti | Novera QPU | 9 | superconducting; natives RX (±π/2, ±π), RZ, CZ (no iSWAP); T1 32 µs, T2 26 µs | OpenQASM 3 export (checked with `rigetti_check`) |
| Rigetti | Cepheus-1-108Q (cloud) | 108 | superconducting; natives RX (±π/2, ±π), RZ, CZ; 1q 40 ns, CZ 60 ns; T1 25 µs, T2 10 µs; map: Braket `connectivityGraph` (193 couplers) | Amazon Braket; on-premises 9–108 qubits on request |
| IQM | Spark, Radiance 20, Radiance 54, Radiance 150, Halocene 150 | 5 / 20 / 54 / 150 / 150 | superconducting; natives PRX, CZ; Halocene is the on-prem error-correction line (end of 2026) | iqm-client |
| IBM | Quantum System Two (Heron r2), Heron r3 (cloud), Nighthawk r1 and r2 (cloud) | 156 / 156 / 120 / 120 | superconducting; Heron r2 and r3 on the real heavy-hex map (176 couplers) with IBM calibration medians (`ezeos.calibration`), Nighthawk r1 (`ibm_miami`) and r2 (`ibm_phoenix`) on IBM's map, natives (CZ + SX, X, RZ) and calibration medians from IBM's `conf_*.json` / `props_*.json`; r2 with CLOPS_h, MCPS and EPLG | Qiskit Runtime |
| IonQ | Forte Enterprise, Tempo | 36 / 100 | trapped ion; Forte 2q 99.6 %; Tempo on-prem from H2 2027, 100 qubits and 99.9 % are targets, natives not published | native JSON API (Forte) |
| Quantinuum | Helios | 98 | trapped ion | pytket + qnexus (U1q, Rz, ZZ(), RZZ) |
| AQT | MARMOT (on-prem), IBEX Q1 (cloud) | 20 / 12 | trapped ion; natives R, RZ, RXX; MARMOT T1 1.165 s | qiskit-aqt-provider (`aqt`) / Amazon Braket |
| SpinQ | Gemini Mini, Gemini, Triangulum | 2 / 2 / 3 | NMR, desktop; no published gate fidelity; J couplings 697.4 Hz (31P-1H) / -128, 68, 49 Hz (19F) with CZ from 1/(2J) delays; 90-degree pulses 20/10 us (Gemini) and 10 us (Triangulum), T1/T2 ~3 s/0.15 s (Gemini Mini) and ~7 s/0.2 s (Triangulum) (`ezeos nmr`); launch prices from JPY 1,188,000 / JPY 5,720,000 / JPY 7,920,000 (2022) | OpenQASM export |
| D-Wave | Advantage2 | 4,400+ | annealing on Zephyr Z(12, 4) (4547 working qubits on Advantage2_system1, `ezeos zephyr`); FAU on-prem agreement USD 20M (2026-01-26) | `ezeos.annealing` + Ocean |
| Pasqal | Orion Gamma | 140–200 | neutral atoms, analog mode only (the transpiler refuses it) | Pulser |

The vendor adapters have **not** been validated on physical hardware by this project yet.

## Development

```bash
python -m pytest -q          # every rewrite rule is checked against exact unitaries
python scripts/count_lines.py
```

Third-party code: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Read [CONTRIBUTING.md](CONTRIBUTING.md), [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and
[docs/ROADMAP.md](docs/ROADMAP.md). Security reports: [SECURITY.md](SECURITY.md).

## Disclaimer

EZE OS is **experimental software**. Everything in this repository, including the code,
the device catalog, prices, the documentation and the website, is experimental and may be
wrong, incomplete or out of date.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED,
INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR
PURPOSE AND NON-INFRINGEMENT. IN NO EVENT SHALL THE AUTHOR, EZE CAPITAL OR ANY CONTRIBUTOR
BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT,
TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR ITS USE.
Sections 11 and 12 of the GPL-2.0 apply in full.

- EZE OS can make mistakes. Verify every result independently.
- Nothing produced by EZE OS is financial, investment, medical, legal or other professional advice.
- Running programs on real quantum hardware can cost money. You are responsible for your
  accounts, credentials and bills with each vendor.
- Trademarks belong to their owners. EZE OS is not affiliated with or endorsed by any
  hardware manufacturer listed here.

Copyright (C) 2026 Nicolás E. Veiga Palacios. Maintained by EZE Capital, Switzerland.
