# Quantum hardware you can buy (November 2026)

This is the catalog behind `ezeos.devices`. Prices are public list prices or figures reported
in the press; most vendors sell by quote only. Everything here is **experimental and may be
out of date**: check with the manufacturer before relying on it.

## Chips sold on their own (bring your own fridge and control electronics)

Export control note: since 2026-12-15 the United States requires a license for every destination for
closed-loop helium refrigeration systems with at least 1,500 W of cooling at 4.5 K (ECCN 3A004), ECAD
software for cryogenic CMOS (3D008) and ultrastable optical cavities
([Federal Register 2026-25447](https://www.federalregister.gov/documents/2026/12/15/2026-25447/implementation-of-certain-controls-on-critical-quantum-and-semiconductor-technologies);
comments until 2027-02-16). EZE OS does not interpret its legal scope.

| Manufacturer | Model | Qubits | Technology | Price | Source |
|---|---|---|---|---|---|
| QuantWare (Netherlands) | Soprano-D5 | 5 | superconducting transmon, fixed couplers; 1q 99.9 % (average), 2q 99.7 % (Generation D reference setup, 2024-02-29) | quote (no public price) | <https://quantware.com/product/processors/d-line>, <https://quantware.com/news/generation-d-quantum-processors> |
| QuantWare | Contralto-D21 | 21 | superconducting transmon, fixed couplers; 1q 99.9 % (average), 2q 99.7 % (Generation D reference setup, 2024-02-29) | quote (no public price) | <https://quantware.com/product/processors/d-line>, <https://quantware.com/news/generation-d-quantum-processors> |
| QuantWare | Tenor-D64 | 64 | superconducting transmon, fixed couplers; no published fidelity | quote (no public price) | <https://quantware.com/product/processors/d-line> |
| Rigetti Computing (USA) | Novera QPU | 9 | superconducting, tunable couplers | launched "starting at USD 900,000" for the QPU (2023-12-06); current price on request | <https://rigetti.com/novera>, [Rigetti, 2023-12-06](https://investors.rigetti.com/news-releases/news-release-details/rigetti-launches-novera-qpu-companys-first-commercially) |

QuantWare publishes no price on the D-line page ("contact us directly for a precise quote", read
2026-12-09); the EUR 60,000 / 300,000 figures listed here until 0.3.12 came from third parties and
are gone. The Generation D release gives "average coherence times of 60 μs" without saying T1 or T2,
so EZE OS stores no T1/T2 for these chips, and its 97.5 % readout needs QuantWare's Crescendo-S
amplifier, so no readout fidelity is stored either. The coupling maps (star for Soprano, 3×7 and 8×8
grids) are EZE OS assumptions.

A bare QPU needs a dilution refrigerator and room-temperature control electronics
(for example Qblox, Quantum Machines or Zurich Instruments). EZE OS stops at the gate level:
it writes native-gate OpenQASM 3 that the lab's control stack calibrates into pulses.

## Complete on-premises systems

| Manufacturer | Model | Qubits | Technology | Price | Source |
|---|---|---|---|---|---|
| IQM (Finland) | IQM Spark | 5 | superconducting | reported under EUR 1M | <https://iqm.tech/products/iqm-spark/> |
| IQM | Radiance 20 / 54 / 150 | 20 / 54 / 150 | superconducting, square lattice (54, 150); median CZ 99.51 % (20), 99.5 % (54); typical spec PRX ≥ 99.9 %, CZ ≥ 99.3 %, readout ≥ 97.0 %, PRX ≤ 40 ns, CZ ≤ 60 ns; delivery from 6 months (IQM, read 2026-12-01) | quote (no public price) | <https://iqm.tech/products/iqm-radiance/> |
| IQM | Halocene 150 (error-correction line) | 150 | superconducting, square lattice with tunable couplers, natives PRX and CZ, layout for surface-code QEC, up to 5 logical qubits; IQM targets 99.7 % physical 2q fidelity (a target, not a measurement, so the catalog stores none); commercially available by the end of 2026 (IQM, 2025-11-13; product page read 2026-12-08) | on-prem, quote (no public price) | <https://iqm.tech/products/iqm-halocene/>, <https://iqm.tech/?p=14348> |
| IBM (USA) | Quantum System Two, Heron processors | 156 per Heron | superconducting, heavy-hex lattice (Heron r2: 176 couplers, map from the `ibm_fez` fake backend of qiskit-ibm-runtime 0.52.1) | On-Prem Plan: dedicated system serviced and maintained by IBM; quote (no public price) | <https://www.ibm.com/quantum>, <https://quantum.cloud.ibm.com/docs/guides/plans-overview> (read 2026-12-02), <https://quantum.cloud.ibm.com/docs/en/guides/processor-types> (read 2026-12-05) |
| IonQ (USA) | Forte Enterprise | 36 | trapped ion | quote | <https://ionq.com/quantum-systems/forte-enterprise> |
| IonQ | Tempo | 100 (target) | trapped ion, all-to-all; IonQ lists 100 qubits and 99.9 % fidelity as targets (not measurements, so the catalog stores no fidelity) and publishes no native gates; first public sale to Notch Compute (Utah) on 2026-12-07, on-prem, installation expected in the second half of 2027 | quote (no public price) | <https://www.ionq.com/quantum-systems/tempo>, [IonQ, 2026-12-07](https://investors.ionq.com/news/news-details/2026/IonQ-and-Notch-Compute-Sign-a-Multi-Year-Multi-Product-Agreement-to-Bring-Quantum-Computing-Networking-and-Sensing-to-Utah/default.aspx) (read 2026-12-10) |
| Quantinuum (USA/UK) | Helios | 98 | trapped ion; 1q fidelity 99.9975 %, 2q 99.921 % (Quantinuum, 2025-11-05) | contract | <https://www.quantinuum.com/blog/introducing-helios-the-most-accurate-quantum-computer-in-the-world> |
| AQT (Austria) | MARMOT | 20 | trapped ion, fully connected; natives RZ, R, RXX; 1q 99.96 %, 2q 98.47 % (all pairs, 11-qubit register); T1 1.165 s, T2 0.5–1.2 s; gates 10–100 µs; max. 2000 gates per circuit; two 19-inch racks, < 2 kW (AQT, read 2026-12-04) | quote (no public price) | <https://www.aqt.eu/marmot/> |
| Rigetti | Novera full system | 9 | superconducting | orders for two systems totaling about USD 5.7M (2025-09-30; not a list price, no per-unit figure) | [Rigetti, 2025-09-30](https://investors.rigetti.com/news-releases/news-release-details/rigetti-announces-purchase-orders-two-quantum-computing-systems) |
| Pasqal (France) | Orion Gamma | 140–200 atoms | neutral atoms, **analog mode only** (no digital gate set; program it with Pulser); SOL at CINECA up to 140 qubits | by contract, no public price; EuroQCS-Italy procurement EUR 13M (EuroHPC, 2025-03-27); FPT (Vietnam): seven-year agreement for a 140-qubit Orion Gamma at FPT AI Factory, "expected to become operational in 2027", no price (2026-12-21) | <https://docs.pasqal.com/qpu-emulators/qpus/>, [EuroHPC, 2025-03-27](https://eurohpc-ju.europa.eu/signature-procurement-contract-eurohpc-quantum-computer-located-italy-2025-03-27_en) (read 2026-12-13), [GlobeNewswire, 2026-12-21](https://www.globenewswire.com/news-release/2026/12/21/3425033/0/en/pasqal-and-fpt-to-deploy-vietnam-s-first-100-qubit-quantum-computer-and-advance-the-quantum-computing-ecosystem-across-asia.html) (read 2026-12-26) |

## Cloud-only processors

| Manufacturer | Model | Qubits | Technology | Access | Source |
|---|---|---|---|---|---|
| Rigetti | Cepheus-1-108Q | 108 | superconducting, twelve 9-qubit chiplets (3×4), tunable couplers; median 2q fidelity 99.5 % over 108 qubits, 99.6 % on an 80-qubit and 99.7 % on a 50-qubit sublattice (Rigetti Q3 2026 results, 2026-11-10; 99.1 % at launch, ~60 ns); median 1q 99.9 % (Rigetti, 2026-04-07) | Amazon Braket, general availability 2026-04-07; no public price | <https://www.nasdaq.com/press-release/rigetti-announces-general-availability-108-qubit-system-2026-04-07>, <https://www.globenewswire.com/news-release/2026/11/10/3400214/0/en/rigetti-computing-reports-third-quarter-2026-financial-results.html>, <https://aws.amazon.com/blogs/quantum-computing/amazon-braket-launches-rigetti-cepheus-1-108q-superconducting-device/> |
| IBM | Quantum Nighthawk r2 (`ibm_phoenix`) | 120 | superconducting, same 218-coupler map as r1; medians of the `ibm_phoenix` calibration of 2026-11-22: 1q (SX) 99.976 %, CZ 99.824 %, readout 99.536 %, T1 180 µs, T2 149 µs, CZ 68 ns; CLOPS_h 1,975,000, MCPS 109,661, EPLG 2.644×10⁻³ | IBM Quantum Platform (Premium and Flex plans); no public price | qiskit-ibm-runtime 0.53.0 `conf_phoenix.json` / `props_phoenix.json` (read 2026-12-24) |
| IBM | Quantum Nighthawk (first QPU `ibm_miami`; Nighthawk r2 since 2026-08-31) | 120 | superconducting, square lattice, 218 couplers, most qubits with four neighbours; no Nighthawk fidelity on IBM's web pages ("Heron-class"); medians of the `ibm_miami` calibration of 2026-04-17: 1q (SX) 99.980 %, CZ 99.702 %, readout 98.212 %, T1 330 µs, T2 242 µs, CZ 138 ns | IBM Quantum Platform (Premium and Flex plans); no public price | <https://www.ibm.com/quantum/blog/nighthawk-r2>, <https://www.ibm.com/quantum/blog/whats-new-q4-2025> (read 2026-12-02) |
| IBM | Heron r3 (`ibm_boston`; also `ibm_pittsburgh`, `ibm_aachen`) | 156 | superconducting, same 176-coupler heavy-hex map and natives as Heron r2; medians of the `ibm_boston` calibration of 2026-04-17: 1q (SX) 99.986 %, CZ 99.873 %, readout 99.487 %, T1 292 µs, T2 353 µs | IBM Quantum Platform; no public price | <https://quantum.cloud.ibm.com/docs/en/guides/processor-types>, `props_boston.json` in [qiskit-ibm-runtime 0.52.1](https://pypi.org/project/qiskit-ibm-runtime/0.52.1/) (read 2026-12-07) |
| AQT | IBEX Q1 | 12 | trapped ion (Ca+), fully connected; natives R, RZ, RXX; 2q fidelity 97.7 % average over all pairs (AWS, 2025-11-18). AQT's purchasable rack is MARMOT | Amazon Braket; no public price | <https://aws.amazon.com/blogs/quantum-computing/amazon-braket-launches-trapped-ion-quantum-computer-from-alpine-quantum-technologies> |

Since 0.4.7 the Cepheus map is the `connectivityGraph` Amazon Braket publishes for the device
([Braket developer guide](https://docs.aws.amazon.com/braket/latest/developerguide/braket-submit-to-qpu.html);
193 pairs read on 2026-12-13, grok-research PR #96, verified with 0 differences): 12 rows of 9 qubits, the full
12×9 lattice minus the two couplers of qubit 8 (`devices.cepheus_braket()`). Qubit 8 has no coupler there, so
`Device.isolated_qubits()` reports it and the transpiler keeps two-qubit gates on the other 107 qubits. The
April 2026 spec sheet says 216 couplers; the difference has no published explanation. The live calibration
can switch couplers on or off.

Since 0.4.7 the Nighthawk map and natives come from IBM's own data for `ibm_miami` (Nighthawk r1):
`conf_miami.json` in qiskit-ibm-runtime 0.52.1 (PyPI, read 2026-12-16) has 436 directed edges, i.e. 218
couplers, exactly 12 rows of 10 qubits (`devices.nighthawk_r1()`, qubit numbers as IBM's), and basis gates
`cz, id, rz, sx, x`. Until 0.4.6 EZE OS used the 10×12 lattice that `devices.grid_shapes(120, 218)` derives from
the published counts (same lattice, other numbering) and the natives of the paper below. IBM's Nighthawk
web pages do not list the native gates. A third-party paper run on `ibm_phoenix` (Nighthawk r2),
[arXiv:2609.28657v3](https://arxiv.org/abs/2609.28657v3) (dated 2026-12-01, read 2026-12-10), states: "The
native gate set consists of the two-qubit CZ gate together with one-qubit gates SX, X and RZ(θ)"; the device
also exposes RX(θ). That is the IBM set EZE OS uses. The same paper reports, "at the time of our runs", a
median CZ error of ~1.5×10⁻³, SX error ~2.1×10⁻⁴ and readout assignment error ~6.5×10⁻³; these describe one
device on one date and are not IBM figures, so the fidelity fields stay empty. Check `backend.target`
before a real run.

Since 0.4.15 Nighthawk r2 has its own entry, `ibm_nighthawk_r2` (aliases `ibm_phoenix`, `nighthawk_r2`), from
IBM's data in qiskit-ibm-runtime 0.53.0 (PyPI wheel of 2026-12-18, read 2026-12-24): `conf_phoenix.json`
says processor_type Nighthawk revision 2, online 2026-07-28, and has the same 218 couplers as `ibm_miami`
(`devices.nighthawk_r2()`). Its basis gates are `cz, id, rz, sx, x, xslow`; `xslow` has an empty definition in the file
("gate xslow q0 {}"). IBM documents it as a specially calibrated instruction, a "Bit-flip (X) gate with an
extended duration" (`XSlowGate`, in qiskit-ibm-runtime since 0.50.0; Grok's report in grok-research PR #151,
checked by Claude against IBM's docs and the wheel). Since 0.4.18 EZE OS models it as X (`gates.xslow`) with
the 1000 ns `gate_length` that `props_phoenix.json` gives on all 120 qubits (median error 2.37×10⁻⁴), through
`Device.gate_times_ns`: `timing.schedule` and `ezeos.density` accept it and give it that duration, while the
transpiler, like Qiskit's, never produces it from an X; it stays out of `native_gates`. Medians of `props_phoenix.json` (2026-11-22): SX error
2.37×10⁻⁴, CZ error 1.76×10⁻³, readout error 4.64×10⁻³, T1 179.9 µs, T2 148.9 µs, SX 40 ns, CZ 68 ns,
readout 1340 ns. Qubit 17 has no T1/T2 and its four couplers, plus 8-18 and 62-63, are reported with error 1;
`calibration.working_device()` leaves qubit 17 isolated. System metrics, with IBM's definitions (QPU
information guide): `clops_h` 1,975,000 and `mcps` 109,661 from `conf_phoenix.json`, and EPLG ("2Q error
(layered)") 2.644×10⁻³ from IBM's dashboard (read 2026-12-23, checked by the EZE OS verifier the same day).

`ezeos.calibration` reads IBM's BackendProperties format (`backend.properties().to_dict()` or the
`props_<name>.json` files of the qiskit-ibm-runtime fake backends), takes the median of every figure and
copies them onto a `Device` with `calibration.apply()`. The Heron figures in the catalog are those medians
for one snapshot each ([qiskit-ibm-runtime 0.52.1](https://pypi.org/project/qiskit-ibm-runtime/0.52.1/), read 2026-12-07); a real backend is calibrated daily, so load its own
properties before a run. Since 0.4.8 Nighthawk carries the medians of the `ibm_miami` snapshot
(`props_miami.json`, same release, read 2026-12-17). That snapshot lists 7 of the 218 CZ couplers
with error 1 (21-31, 66-67, 68-78, 74-84, 91-101, 93-103, 111-112): `Calibration.failed_couplers()`
finds them and `calibration.working_device()` removes them so routing avoids them. The error-1 rule is
an EZE OS heuristic, not an IBM mechanism: IBM's canonical flag is the `operational` property
(`BackendProperties.is_gate_operational()`, `is_qubit_operational()`, `faulty_gates()` and
`faulty_qubits()` in qiskit-ibm-runtime 0.52.1, which assume `True` when it is missing), and the 0.52.1
`props_*.json` files do not carry it. Since 0.4.10 EZE OS reads `operational` first for every qubit and
coupler, uses the heuristic only where the flag is absent (`Calibration.failure_source()` says which),
and `working_device()` also drops the couplers of qubits flagged as not operational. `ezeos calibration
props_miami.json --device nighthawk` prints the medians, the failed couplers and the weakest qubits.

## Desktop and educational machines

| Manufacturer | Model | Qubits | Technology | Price | Source |
|---|---|---|---|---|---|
| SpinQ (China) | Gemini Mini | 2 | NMR, room temperature | from JPY 1,188,000 at launch in Japan (2022-12-15, [PC Watch](https://pc.watch.impress.co.jp/docs/news/1463929.html)) | <https://www.spinquanta.com/> |
| SpinQ | Gemini | 2 | NMR, room temperature | JPY 5,720,000 at launch in Japan (2022-12-15, [PC Watch](https://pc.watch.impress.co.jp/docs/news/1463929.html)) | <https://arxiv.org/abs/2101.10017> |
| SpinQ | Triangulum | 3 | NMR, room temperature | JPY 7,920,000 at launch in Japan (2022-12-15, [PC Watch](https://pc.watch.impress.co.jp/docs/news/1463929.html)); discontinued at [Switch Science](https://www.switch-science.com/products/8680) (read 2026-12-19) | <https://www.spinquanta.com/> |

SpinQ publishes no gate or readout fidelity for these machines (the Triangulum II page lists only
algorithm fidelities: Grover 0.83, Deutsch 0.88), so since 0.3.12 their fidelity fields are `None`.
Note (2026-12-25): SpinQ's current [Gemini Mini technical spec page](https://www.spinq.com/en/technical-spec/spinq-gemini-mini)
gives "~3s(T₁)；~150ms(T₂)" and only algorithm fidelities (Grover 0.80, Deutsch 0.86), no gate
fidelity; EZE OS uses it since 0.4.16. The 8 s / 200 ms and the "0.99" / "0.98" gate fidelities
loaded or noted in 0.4.13 came from an undated older copy at spinquanta.com and were dropped. Pulse widths and
per-nucleus T1/T2 from SpinQ's papers (Gemini arXiv:2101.10017v2, Triangulum arXiv:2202.02983) are
in `ezeos.nmr.SPINS`.
Wherever a vendor publishes no fidelity, noise models and the kernel scheduler use the EZE OS
planning values in `devices.PLANNING_FIDELITY` (1q 0.999, 2q 0.99, readout 0.98) through
`Device.planning_fidelities()`; `Device.unpublished_fidelities()` lists the missing figures.

`ezeos gaps` (or `devices.gaps_table()`) prints, for every gate-model device, which of the eight
sourced figures (1q, 2q and readout fidelity, 1q and 2q gate time, T1, T2, readout time) the catalog
has and which are still unpublished; `devices.missing_by_field()` gives the same as lists of keys.

## Quantum annealers

| Manufacturer | Model | Qubits | Technology | Price | Source |
|---|---|---|---|---|---|
| D-Wave (Canada/USA) | Advantage2 | 4,400+ | superconducting flux qubits, annealing | on-premises sale by agreement; Florida Atlantic University: USD 20M commitment, 2026-01-26 ([Business Wire](https://www.businesswire.com/news/home/20260126961946/en/)) | <https://www.dwavequantum.com/solutions-and-products/systems/> |

Annealers do not run gate circuits. EZE OS models them with `ezeos.annealing.QUBO`
and hands the problem to D-Wave's Ocean SDK.

D-Wave no longer sells only annealers: on 2026-12-16 QuantumCT agreed to buy "a D-Wave 17-qubit
gate-model quantum computer for $15 million", with "a unique superconducting dual-rail architecture"
and "hardware-level error detection", to be deployed in New Haven, Connecticut
([D-Wave 8-K](https://www.sec.gov/Archives/edgar/data/0001907982/000190798226000196/quantumctentersinto15mpurc.htm),
[Business Wire release](https://markets.financialcontent.com/lethbridgeherald.com/article/bizwire-2026-12-16-quantumct-enters-into-15m-purchase-agreement-for-a-d-wave-gate-model-quantum-computer),
read 2026-12-26). D-Wave publishes no fidelities, native gates or topology for it, so it is not in the
gate-model catalog yet.

## Where each coupling map comes from (`ezeos maps`)

Since 0.4.9 every device carries `topology_source` and `topology_ref`. Published: Rigetti Novera
(product doc, "3x3 square array of tunable transmons", read 2026-12-18), Cepheus-1-108Q (Braket
`connectivityGraph`), IBM Heron r2/r3 and Nighthawk (qiskit-ibm-runtime 0.52.1 fake backends), IonQ
Forte Enterprise and Tempo, Quantinuum Helios (data sheet v1.2, "Connectivity All-to-all"), AQT MARMOT
and IBEX Q1 (fully connected) and SpinQ Triangulum (arXiv:2202.02983, all three J couplings).
Inferred: IQM Spark (IQM gives "5 qubits, 4 couplers"; the star shape is that of the IQM-built
[VTT Q5](https://qx.vtt.fi/docs/devices/q5.html)), Radiance 20 (Garnet), Radiance 54 (Aphrodite) and
SpinQ Gemini Mini (two qubits). Assumed: the QuantWare D-line maps and the 10×15 shape of IQM Radiance 150
and Halocene. D-Wave Advantage2 and Pasqal Orion Gamma have no gate coupling map; Advantage2's qubit graph is the
Zephyr lattice Z(12, 4) (4800 qubits, 45864 couplers, max degree 20), built by `ezeos.zephyr` and checked
edge for edge against `dwave-graphs` 1.3.0. Advantage2_system1's working graph has 4547 qubits and 40938
couplers ([D-Wave solver properties](https://docs.dwavequantum.com/en/latest/_sources/quantum_research/solver_properties_specific.rst.txt),
change of 2026-12-11, read 2026-12-21). The earlier Advantage generation uses the Pegasus lattice P(16) (5640 qubits,
40484 couplers, max degree 15), built by `ezeos.pegasus` and checked against `dwave-graphs` 1.3.0;
Advantage_system6, the only Pegasus solver on the same page, has 5612 working qubits and 40088 couplers
(read 2026-12-23).

## Coupling map of IQM Radiance 20

IQM does not publish the Radiance 20 layout. Its FAQ gives the median CZ "over 30 pairs", and IQM's
20-qubit Garnet QPU has exactly 30 couplers, so since 0.4.2 `iqm_radiance_20` uses `devices.iqm_garnet()`:
the 30 pairs of `IQMFakeGarnet` (iqm-client 37.1.1, `iqm/qiskit_iqm/fake_backends/fake_garnet.py`, read
2026-12-11), a square lattice cut to a diamond, every qubit with 2 to 4 neighbours. The 4×5 grid used before
had 31 couplers. That Radiance 20 shares Garnet's layout is an inference: no IQM page says so.

## Published system benchmarks (`ezeos benchmarks`)

Since 0.4.5 a device can carry the system benchmarks its vendor publishes, each as a `Benchmark` with the
metric, value, basis (`measured` on a real run or `typical` spec value, `>=` when the source says so), the
date of the source page and its link. EZE OS checks that each figure fits the entry: quantum volume `2**n`
needs `n` qubits, Q-score and GHZ size cannot exceed the qubit count, and the best two-qubit fidelity cannot
be below the median. Nothing is derived; a metric the vendor does not publish is simply absent.

From the [IQM Radiance page](https://iqm.tech/products/iqm-radiance/) (modified 2026-06-18, read 2026-12-14):

| Device | Quantum volume | CLOPS | Q-score | GHZ (fidelity > 0.5) | Best 2q | Basis |
|---|---|---|---|---|---|---|
| IQM Radiance 20 | 32 | 2600 | 11 | 20 qubits | 99.8 % | measured (FAQ) |
| IQM Radiance 54 | 64 | 2550 | 24 | 30 qubits | 99.85 % | measured |
| IQM Radiance 150 | >= 32 | CLOPS_v >= 2600 | >= 15 | 20 qubits | not published | typical spec |

## Coupling map of IQM Radiance 54

The Radiance 54 layout is not published either; IQM's page only says "square lattice with tunable couplers".
Since 0.4.3 `iqm_radiance_54` uses `devices.iqm_aphrodite()`: the 90 pairs of `IQMFakeAphrodite`, IQM's
54-qubit architecture (iqm-client 37.1.1, `iqm/qiskit_iqm/fake_backends/fake_aphrodite.py`, read 2026-12-12),
a square lattice cut to a diamond with rows of 2, 5, 7, 8, 9, 8, 7, 5 and 3 qubits. The 6×9 grid used before
had 93 couplers. That Radiance 54 shares Aphrodite's layout is an inference. The fake backend's PRX 40 ns and
CZ 120 ns are inputs of its noise model, not IQM specifications, so they are not stored as gate times.

## Gate times

`ezeos.timing.schedule()` builds an as-soon-as-possible schedule of a native circuit from published
gate durations and reports the wall time, busy time and idle time per qubit. Only devices with
published typical times have them: IQM Radiance 150 (PRX 40 ns, CZ 60 ns) and IQM Spark (1q 20 ns,
CZ 60 ns; [IQM Spark](https://iqm.tech/products/iqm-spark/), read 2026-12-03) and IBM Heron r2 / r3
(SX 32 ns, CZ 68 ns, readout 2280 / 2200 ns; medians of IBM calibration snapshots, see above), IBM Nighthawk since 0.4.8 (SX 32 ns, CZ 138 ns, readout 2400 ns, same source) and, since
0.4.6, Rigetti Cepheus-1-108Q (1q 40 ns, CZ 60 ns; Cepheus spec sheet of April 2026, verified in
grok-research PR #95 / Verificador 2026-12-13; the 60 ns matches the "~60 ns" of
[Rigetti's release of 2026-04-07](https://www.nasdaq.com/press-release/rigetti-announces-general-availability-108-qubit-system-2026-04-07),
read 2026-12-15). Measurements take the `readout_ns` passed in, else `Device.readout_ns`, else 0.

`ezeos.timing.timing_report()` and the `ezeos timing PROGRAM --device D [--virtual rz] [--readout-ns N]`
command transpile a program, schedule it and print the wall time and, for each qubit the circuit uses,
busy time, idle time and (when T1/T2 are published) the idle relaxation. `--virtual` names gates that take
no time, such as frame-change RZ; EZE OS does not assume it, the caller chooses.

## Coherence (T1 / T2)

`Device.t1_us`, `t2_us`, `t2_kind` and `readout_ns` hold published figures only (`None` otherwise), and
every device satisfies T2 ≤ 2·T1. `ezeos.timing.idle_relaxation(schedule, device)` turns each qubit's idle
time into the relaxation probability `1 - exp(-t/T1)` and the coherence factor `exp(-t/T2)`.

| Device | T1 | T2 | Other published figures | Source (read 2026-12-03) |
|---|---|---|---|---|
| Rigetti Novera | 32 µs (median) | 26 µs (median, kind not stated) | 1q 99.9 %, 2q 99.6 % (median) | [rigetti.com/novera](https://rigetti.com/novera) |
| Rigetti Cepheus-1-108Q | 25 µs | 10 µs (kind not stated) | 1q 99.9 %, 2q 99.5 % (median, Q3 2026); readout not published | Rigetti spec sheet (April 2026), [Open Quantum](https://www.openquantum.com/providers/rigetti) (read 2026-12-06) |
| IonQ Forte Enterprise | 10–100 s (EZE OS keeps 10 s) | ~1 s | 1Q error 0.02 %, 2Q error 0.4 %, SPAM 0.5 % | [Forte Enterprise](https://ionq.com/quantum-systems/forte-enterprise) |
| Quantinuum Helios | not published | "~seconds" (no figure, kept `None`) | | [Helios data sheet v1.2](https://docs.quantinuum.com/systems/data_sheets/Quantinuum%20Helios%20Product%20Data%20Sheet.pdf) |
| AQT MARMOT | 1.165 s (± 0.011 s) | 0.5–1.2 s (EZE OS keeps 0.5 s, kind not stated) | 1q 99.96 %, 2q 98.47 %; gates 10–100 µs (no single value, kept `None`); readout time not published | [aqt.eu/marmot](https://www.aqt.eu/marmot/) (read 2026-12-04) |
| IBM Heron r2 (`ibm_kingston`, 2026-04-15) | 283 µs (median) | 144 µs (median) | SX error 2.36e-4, CZ 1.83e-3, readout 9.52e-3; readout 2280 ns | `props_kingston.json`, [qiskit-ibm-runtime 0.52.1](https://pypi.org/project/qiskit-ibm-runtime/0.52.1/) (read 2026-12-07) |
| IBM Heron r3 (`ibm_boston`, 2026-04-17) | 292 µs (median) | 353 µs (median) | SX error 1.45e-4, CZ 1.28e-3, readout 5.13e-3; readout 2200 ns | `props_boston.json`, [qiskit-ibm-runtime 0.52.1](https://pypi.org/project/qiskit-ibm-runtime/0.52.1/) (read 2026-12-07) |
| IQM Spark, Radiance | not published | not published | | IQM product pages |

## Native gate sets used by the transpiler

| Device family | Single-qubit | Two-qubit | Notes |
|---|---|---|---|
| IBM Heron r2 / r3, Nighthawk | `rz`, `sx`, `x` | `cz` | RZ is virtual (frame change). Nighthawk: `cz, id, rz, sx, x` in IBM's `conf_miami.json` ([qiskit-ibm-runtime 0.52.1](https://pypi.org/project/qiskit-ibm-runtime/0.52.1/), read 2026-12-16); the same set per [arXiv:2609.28657v3](https://arxiv.org/abs/2609.28657v3) (third party, `ibm_phoenix`, 2026-12-01), which also mentions RX(θ) |
| IQM | `prx` | `cz` | RZ synthesized from PRX. Radiance: "arbitrary X and Y rotations" and CZ native ([IQM Radiance](https://iqm.tech/products/iqm-radiance/), read 2026-12-01) |
| Quantinuum Helios | `u1q` (TKET `PhasedX`), `rz` (virtual) | `zzmax` (ZZ() = exp(-iπ/4 Z⊗Z), TKET `ZZMax`), `rzz` (TKET `ZZPhase`) | CX uses the fixed-angle ZZ(); TKET angles are in units of π. Rxxyyzz (TK2) only on request ([Quantinuum docs](https://docs.quantinuum.com/systems/user_guide/hardware_user_guide/system_operation.html), read 2026-11-28) |
| IonQ Forte | `gpi`, `gpi2` | `zz` (ZZ, angle in turns) | RZ tracked as a virtual frame; ZZ commutes with it. MS is Aria-only ([IonQ docs](https://docs.ionq.com/guides/getting-started-with-native-gates), read 2026-11-27) |
| IonQ Tempo | not published | not published | `native_gates` is empty: `transpile()` refuses the device and the kernel does not pick it until IonQ publishes the set |
| AQT IBEX Q1, MARMOT | `r` (R(θ, φ), θ ∈ [0, π], φ ∈ [0, 2π]), `rz` | `rxx` (θ ∈ (0, π/2]) | The AQT API accepts only R, RZ, RXX and a final measurement; `AQTBackend.check()` enforces the ranges and, for MARMOT, the published limit of 2000 gates per circuit ([qiskit-aqt-provider guide](https://qiskit-community.github.io/qiskit-aqt-provider/guide.html), read 2026-11-29) |
| QuantWare, SpinQ | `rx`, `ry`, `rz` | `cz` | depends on the buyer's control stack |
| Rigetti Cepheus-1-108Q | `rx` (only ±π/2 and ±π), `rz` (any angle) | `cz` | RY(θ) = RX(π/2)·RZ(−θ)·RX(−π/2); `rigetti_cepheus_check()` rejects uncalibrated RX. CZ replaces Ankaa's iSWAP ([qBraid guide](https://docs.qbraid.com/v2/sdk/user-guide/providers/rigetti), [AWS blog, 2026-06-01](https://aws.amazon.com/blogs/quantum-computing/amazon-braket-launches-rigetti-cepheus-1-108q-superconducting-device/), read 2026-11-30). The AWS blog lists RX and RY; qBraid lists RX and RZ, which EZE OS follows |
| Rigetti Novera | `rx` (only ±π/2 and ±π), `rz` (any angle) | `cz` | Same CZ-based set as Cepheus, no iSWAP: couplers "designed for high-fidelity Controlled-Z (CZ) gates" ([Quantum Machines, 2026-05-27](https://www.quantum-machines.co/blog/rigetti-novera-99-5-fidelity-opx1000/)), chip "optimized for CZ two-qubit gate operations" ([Zurich Instruments, 2026-03-16](https://www.zhinst.com/en/blogs/first-cooldown-two-qubit-gates-how-bring-new-novera-qpu-laboneqs-automation-framework/)), both read 2026-12-06. The OpenQASM export runs `rigetti_check()` first |

Further reading used to compile this list:
<https://postquantum.com/quantum-computing/merchant-qpu-market/>
