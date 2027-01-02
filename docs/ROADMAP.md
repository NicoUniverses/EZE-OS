# Roadmap

EZE OS grows in weekly releases. Each release must keep the full test-suite green.

## 0.1 (current)
- Gate library, circuit API, state-vector simulator with device noise
- Catalog of purchasable chips with native gates and topologies
- Transpiler: lowering, SWAP routing, 1q fusion, per-vendor synthesis
- Kernel: jobs, priority scheduler, resource manager, audit log
- Backends: local, IBM, Braket, IQM, IonQ, Quantinuum, OpenQASM 3 export
- QUBO / Ising tools for D-Wave annealers

## 0.2
- [x] Doctrine integration: QQL quantum queries over Doctrine DBAL (PHP bridge + Python engine)

## 0.3
- [x] Stabilizer simulator for large Clifford circuits (`ezeos.stabilizer`, `stabilizer` backend, `ezeos stabilizer` CLI)

## 0.3.x: vendor native-gate corrections
- [x] IonQ Forte: `zz` instead of `ms` (0.3.1)
- [x] Quantinuum Helios: `u1q` (PhasedX) + `rz`, `zzmax` (ZZMax) and `rzz` (ZZPhase) (0.3.2)
- [x] Rigetti Cepheus-1-108Q: `rx` (only ±π/2, ±π), `rz`, `cz` (no `iswap`), 1q 0.999 / 2q 0.991 (0.3.4); 2q 0.995 median from the Q3 2026 results (0.3.6)
- [x] Rigetti Novera: CZ-only native set (`rx` at ±π/2, ±π, `rz`, `cz`, no `iswap`), confirmed by the Quantum Machines and Zurich Instruments Novera bring-up posts; `rigetti_check()` guards its OpenQASM export (0.3.10)
- [x] AQT IBEX Q1: `r` (R(θ, φ)), `rz`, `rxx` with the documented angle ranges and 2q fidelity 0.977 (0.3.3)
- [x] AQT MARMOT (on-prem rack, 20 q, published fidelities, T1/T2 and 2000-gate limit) and IBEX Q1 marked as cloud (0.3.8)
- [x] Fidelities in the catalog from public vendor data only (Helios 0.3.2, AQT 2q 0.3.3, Cepheus 0.3.4, IQM Radiance 0.3.5; IonQ Forte, Rigetti Novera and IQM Spark 0.3.7; AQT MARMOT 0.3.8; IBM Heron r2/r3 from IBM calibration snapshots 0.3.11; 0.3.12: fidelity fields are `None` where nothing is published (SpinQ, Nighthawk, Halocene) and noise models fall back to `PLANNING_FIDELITY`; QuantWare Soprano-D / Contralto-D 1q 0.999 / 2q 0.997 from the Generation D release, no price, and `ezeos gaps` to list what is still unpublished (0.4.0))
- [x] IQM Radiance 150 in the catalog with typical spec fidelities and gate times (0.3.5)
- [x] IBM Quantum Nighthawk (120 qubits, 218 couplers) as a cloud device; `grid_shapes()` derives its 10×12 lattice from the published counts; Heron marked as On-Prem Plan (0.3.6)
- [x] IBM Heron r2: real heavy-hex coupling map (`heron_r2()`, `heavy_hex_rows()`), edge for edge equal to `ibm_fez` in qiskit-ibm-runtime 0.52.1 (0.3.9)
- [x] IBM Heron r3 (`ibm_heron_r3`, cloud): same coupling map and natives as r2 per the qiskit-ibm-runtime 0.52.1 fake backends; the difference is calibration, loaded with the new `ezeos.calibration` reader (0.3.11)
- [x] IQM Halocene 150 (`iqm_halocene_150`, on-prem QEC line, available end of 2026): square lattice with tunable couplers and PRX + CZ from IQM's product page; the 2q target of 99.7 % is not stored as a fidelity (0.3.12)
- [x] Dated prices: `PricePoint` (amount, currency, date, kind list/launch/order/contract, source), `ezeos prices`; Novera launch price USD 900,000 (2023-12-06) and the 2025 order for two systems; Pasqal Orion Gamma analog-only with the EUR 13M EuroQCS-Italy contract (0.4.4)
- [x] Published system benchmarks: `Benchmark` (quantum volume, CLOPS, CLOPS_v, Q-score, GHZ size, best 2q fidelity; measured or typical), `Device.benchmark_problems()`, `ezeos benchmarks`; IQM Radiance 20 / 54 / 150 from IQM's product page (0.4.5)
- [x] IonQ Tempo (`ionq_tempo`, on-prem, 100 qubits all-to-all, H2 2027): targets not stored as fidelities, natives not published, so `Device.natives_published()` keeps it out of transpilation and kernel scheduling; Nighthawk natives cited from arXiv:2609.28657v3 instead of assumed (0.4.1)

## 0.4.x: coupling maps with a source
- [x] IQM Radiance 20 on the Garnet map (`iqm_garnet()`, 30 pairs from `IQMFakeGarnet`; inference, marked in the notes) (0.4.2)
- [x] IQM Radiance 54 on the Aphrodite map (`iqm_aphrodite()`, 90 pairs from `IQMFakeAphrodite`; inference, marked in the notes) (0.4.3)
- [x] Rigetti Cepheus-1-108Q on Braket's `connectivityGraph` (`cepheus_braket()`, 193 pairs, qubit 8 without coupler; `Device.components()` / `isolated_qubits()` and a layout check for disconnected chips) and IBM Nighthawk on `ibm_miami`'s map and natives from `conf_miami.json` (`nighthawk_r1()`, qiskit-ibm-runtime 0.52.1) (0.4.7)
- [x] IBM Nighthawk calibration medians from `props_miami.json` and failed couplers routed around (`Calibration.failed_couplers()`, `calibration.working_device()`, `ezeos calibration`) (0.4.8)
- [x] Map provenance in the API: `Device.topology_source` (`published` / `inferred` / `assumed` / `defined` / `none`) with `topology_ref`, `Device.map_confirmed()`, `devices.maps_by_source()`, `ezeos maps [--source]` and the source in `ezeos info`; Novera's 3×3 map and Triangulum's three couplings now cited (0.4.9)
- [x] IBM's `operational` flag read before the `gate_error >= 1` heuristic (`Calibration.faulty_qubits()`, `failure_source()`; faulty qubits dropped by `working_device()`); dated launch prices for SpinQ Triangulum and Gemini Mini (JPY) and D-Wave's USD 20M FAU agreement (0.4.10)
- [x] SpinQ J couplings and a CZ from the J coupling with spin echo (`ezeos.nmr`, `ezeos nmr`, checked against the exact unitary); Gemini Mini's map published (arXiv:2310.09386 Fig. 49); IQM Spark's star cited from IQM's prototype paper arXiv:2402.07315 (still `inferred`: no claim on the commercial product) (0.4.11)
- [x] SpinQ pulse widths and T1/T2 (`nmr.SPINS`, `cz_duration_us`, `cnot_duration_us`, `cz_dephasing`), Triangulum and Gemini Mini T1/T2 in the catalog, SpinQ Gemini added (0.4.13)
- [ ] Other assumed maps still to source: QuantWare (star, 3×7, 8×8), IQM Radiance 150 and Halocene shapes, IQM Spark's star on the commercial product
- [x] IBM Nighthawk r2 (`ibm_nighthawk_r2`, `ibm_phoenix`) from `conf_phoenix.json` / `props_phoenix.json` in qiskit-ibm-runtime 0.53.0: same 218-coupler map as r1 (`nighthawk_r2()`), calibration medians, and IBM's system metrics CLOPS_h, MCPS and EPLG as benchmarks (0.4.15)

## Next
- [ ] QQL: COUNT (quantum counting), JOIN of two tables, Doctrine ORM repository helpers
- [ ] Doctrine DBAL middleware that logs QQL next to SQL
- [ ] Density-matrix simulator with T1/T2 relaxation and crosstalk (step 1 done in 0.3.5: `ezeos.timing`, ASAP schedule with per-qubit idle time from published gate times; step 2 in 0.3.7: published T1/T2 for Novera and IonQ Forte, `Device.readout_ns`, `timing.idle_relaxation`; AQT MARMOT T1/T2 in 0.3.8; Cepheus-1-108Q T1/T2 in 0.3.10; Cepheus gate times and the `ezeos timing` report in 0.4.6; Heron r2/r3 T1/T2 and readout time from IBM calibration snapshots in 0.3.11; Nighthawk in 0.4.8; SpinQ Triangulum and Gemini Mini in 0.4.13; step 3 in 0.4.17: `ezeos.density`, density matrices with the zero-temperature thermal-relaxation channel applied on every idle interval of the schedule (and optionally during gates), equal to Qiskit Aer 0.18.4 `thermal_relaxation_error`; step 4 in 0.4.19: gate errors as depolarizing channels sized from the published 1q/2q fidelities together with the relaxation inside each gate, as Aer's basic device model does; step 5 in 0.4.20: readout error as Aer's `ReadoutError`, with IBM's asymmetric `prob_meas0_prep1` / `prob_meas1_prep0` medians for Heron r2/r3 and Nighthawk r1/r2 (`Device.readout_flips()`, `density.noisy_probabilities`); next: reset and repetition time per shot, crosstalk (ZZ) between neighbours once a vendor publishes it, and T1/T2 for the other chips as vendors publish them)
- [ ] SABRE-style lookahead routing and noise-aware initial layout
- [ ] Two-qubit KAK decomposition and native iSWAP / ECR synthesis
- [ ] OpenQASM 3 parser (classical control, mid-circuit measurement)
- [ ] Pulse-level export for QuantWare chips (Qblox, Quantum Machines, Zurich Instruments)
- [x] Error mitigation: readout calibration, zero-noise extrapolation (readout part in 0.4.20: `density.mitigate_readout`, tensored mitigation by exact inversion of each qubit's readout matrix; ZNE in 0.5.0: `ezeos.zne`, Mitiq 1.2.0's `fold_global` / `fold_gates_at_random` and Richardson / polynomial / linear / exponential (known asymptote) extrapolators, IBM's `ZneOptions` defaults)
- [ ] Error mitigation, next: Pauli twirling done in 0.5.1 (`ezeos.twirling`: 2-qubit Clifford and measurement twirling, IBM's `TwirlingOptions` defaults and strategies from qiskit-ibm-runtime 0.53.0, checked with Pauli transfer matrices); layer folding and identity insertion done in 0.5.2 (`zne.layer_folding`, `fold_layer`, `insert_id_layers`, equal to Mitiq 1.2.0, from Grok's PR #166); dynamical decoupling done in 0.5.3 (`ezeos.dd`: IBM's `DynamicalDecouplingOptions` defaults, `XX` / `XpXm` / `XY4`, ALAP/ASAP, `middle` / `edges` slack, IBM `dt` 4 ns and `pulse_alignment` 1 from Grok's PR #167, timelines equal to qiskit-ibm-runtime 0.53.0 + Qiskit 2.6.3, run on the density engine); layerwise Richardson extrapolation done in 0.5.4 (`ezeos.lre`: Mitiq 1.2.0's chunks, scale factor vectors, sample matrix and simplex weights, equal to Mitiq's output, from Grok's PR #170); still to do: DD rules of IQM (asked of Grok), a noise model where DD helps (coherent ZZ or detuning during idle), exponential fit with unknown asymptote (non-linear least squares), `ezeos zne` CLI
- [ ] Minor-embedding for annealers (Chimera / Pegasus / Zephyr graphs) (step 1 in 0.4.12: `ezeos.zephyr`, Zephyr Z(m, t) equal to `dwave-graphs` 1.3.0, Advantage2 working-graph sizes and `verify_embedding()`; step 2 in 0.4.14: `ezeos.pegasus`, Pegasus P(m) equal to `dwave-graphs` 1.3.0 for all 8 offset sets, Advantage_system6 working-graph size and change log; step 3 in 0.4.16: `ezeos.chains`, Ocean's chain strength (`uniform_torque_compensation`, prefactor 1.414), SPIN-smeared chain embedding and majority-vote unembedding, checked against `dwave-system` 1.37.0; next: a chain-finding embedder for small QUBOs on Zephyr and Pegasus, then Chimera)
- [ ] Kernel: persistent job store, cost accounting per vendor, multi-user quotas
- [ ] Validation runs on real hardware, published with raw data
