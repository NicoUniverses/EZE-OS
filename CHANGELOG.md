# Changelog

All notable changes to EZE OS. Versions follow [Semantic Versioning](https://semver.org/).

## [0.5.4] - 2027-01-02

Layerwise Richardson extrapolation (LRE), the next part of the error-mitigation item. From Grok's
LRE report (grok-research PR #170), checked by Claude against the PyPI wheel of Mitiq 1.2.0
(`mitiq/lre/multivariate_scaling/layerwise_folding.py`, `mitiq/lre/inference/multivariate_richardson.py`,
`mitiq/lre/lre.py`).

### Added
- `ezeos.lre.chunks(circuit, num_chunks)`: Mitiq's `_get_chunks`, the moments cut into nearly equal
  groups (one per moment by default; fewer than 1 or more than the moments refused).
- `lre.folding_patterns`, `lre.scale_factor_vectors`: every chunk at 1 plus `2 * fold_multiplier` per
  repetition, in `combinations_with_replacement` order, as `get_scale_factor_vectors`.
- `lre.monomial_exponents` and `lre.sample_matrix`: the graded monomial basis and the square sample
  matrix of `multivariate_richardson.py`.
- `lre.richardson_coefficients`: Mitiq 1.2.0's simplex weights from exact fractions, without the
  matrix (`OverflowError` past the float range, as Mitiq).
- `lre.layer_scaling` (each chunk folded on its own with `fold_gates_at_random`, the default, or
  `fold_global`; measurements kept at the end), `lre.combine`, and `lre.lre(circuit, device, qubits,
  degree, fold_multiplier, num_chunks)` on the density engine with the published noise, with
  `lre.report`.
- Tests: Mitiq's own examples (`test_coeffs`, vectors, sample matrices, basis, chunk sizes, large
  determinant and overflow) and Mitiq 1.2.0's output on a 5-moment circuit (weights equal to the
  last bit, folded circuits gate by gate on each qubit); the weights equal the first row of the
  inverse sample matrix, every scaled circuit keeps the exact unitary, polynomials of the degree are
  extrapolated exactly, and LRE on IBM Heron cuts the error more than 5 times.

## [0.5.3] - 2027-01-01

Dynamical decoupling, the next part of the error-mitigation item. From Grok's DD reports
(grok-research PR #162 for the options, PR #167 for IBM's timing), checked by Claude against the
PyPI wheels of qiskit-ibm-runtime 0.53.0 (`executor/dynamical_decoupling.py`,
`options_models/dynamical_decoupling.py`, `fake_provider/backends/*/conf_*.json`) and Qiskit 2.6.3
(`transpiler/passes/scheduling/padding/dynamical_decoupling.py`, `base_padding.py`).

### Added
- `ezeos.dd.dd_sequence(type)`: IBM's `make_dd_sequence`, `XX`, `XpXm` and `XY4` built from `x` and
  virtual `rz` (`-X = RZ(pi) X RZ(-pi)`, `Y = RZ(pi/2) X RZ(-pi/2)`), with its spacing.
- `dd.constrained_taus(slack, spacing, alignment, distribution)`: Qiskit's interval rounding and
  `middle` / `edges` extra-slack rules (checked on the worked example in Qiskit's source).
- `dd.scheduled_starts(..., "alap" | "asap")` and `dd.pad_dd(circuit, device, ...)`: every idle gap
  of every qubit, from the start, between operations and up to the end, filled as
  `PadDynamicalDecoupling` does, with IBM's defaults (`XX`, `middle`, `alap`,
  `skip_reset_qubits` False), `dt` 4 ns and `pulse_alignment` 1 of `ibm_kingston`,
  `ibm_pittsburgh` and `ibm_phoenix`; `dd.DEFAULT_OPTIONS`, `dd.dd_counts`.
- `density.run(..., sched=...)` runs a given schedule, such as the one `pad_dd` returns.
- Tests: full timelines (gate, qubit, start in dt) equal to `generate_dd_pass_manager` on
  `FakeKingston` for 4 cases (the 24 combinations of sequence, scheduling, slack rule and reset
  skipping were compared while building); every sequence is the identity and DD keeps the ideal
  state.

## [0.5.2] - 2026-12-31

Moment-wise noise scaling for ZNE, part of the next error-mitigation item. From Grok's report on
Mitiq's layer scaling (grok-research PR #166), checked by Claude against the PyPI wheel of
Mitiq 1.2.0 (`mitiq/zne/scaling/layer_scaling.py`, `mitiq/zne/scaling/identity_insertion.py`).

### Added
- `ezeos.zne.moments`: the circuit body as moments, each gate in the earliest layer after the
  last one that uses its qubits (Cirq's `EARLIEST` insertion, which Mitiq folds).
- `zne.layer_folding(circuit, layers_to_fold)`: Mitiq's `layer_folding`, moment `i` followed by
  `layers_to_fold[i]` copies of (inverse moment, moment); and `zne.fold_layer(circuit, i, scale)`,
  Mitiq's `get_layer_folding(i)`, folding one moment `(scale - 1) // 2` times.
- `zne.insert_id_layers(circuit, scale, seed, extra)`: Mitiq's `insert_id_layers`, `int(scale - 1)`
  layers of `id` on the used qubits after every moment and one more after
  `int(depth * (scale - 1 - int(scale - 1)))` moments picked by `random.sample` (the same moments
  as Mitiq after `random.seed(seed)`); `zne.id_layer_counts` gives the two counts.
- `zne.zne(..., folding="identity" | "layer", layer_index=...)` runs both on the density engine.
- Tests against reference outputs produced by Mitiq 1.2.0 itself (cirq-core 1.8.0): moments,
  folded moments, layer counts and the identity positions for two seeds, all exact; every
  scaled circuit keeps the exact unitary.

## [0.5.1] - 2026-12-30

Pauli twirling, the first part of the next error-mitigation item. From Grok's twirling /
dynamical-decoupling report (grok-research PR #162), re-read by Claude on 2026-12-30 in the PyPI
wheel of qiskit-ibm-runtime 0.53.0 (`options/twirling_options.py`). Dynamical decoupling is left
for a later release.

### Added
- `ezeos.twirling.twirl_table`: for a 2-qubit gate, the Pauli `Q = G P G^dg` that follows each
  of the 16 Paulis `P`, found from the exact unitaries; gates that are not Clifford (`rzz(0.3)`,
  `cp`, `crz`) are refused. Tested on CX, CZ, CY, SWAP, iSWAP, ECR and RZZ(pi/2) against
  `G P G^dg` computed from the matrices.
- `twirl`, `twirled_circuits`, `twirled_qubits`: random twirls of a circuit with IBM's four
  `strategy` values (`active`, `active-accum` (default), `active-circuit`, `all`). Barriers split
  the circuit; in each layer the twirlable gates are boxed between barriers on the twirled
  qubits, so an idle qubit's Pauli brackets the whole layer. Every twirl keeps the unitary up to
  a global phase.
- Measurement twirling: `X` with probability 1/2 before each terminal measurement, undone by
  `untwirl_counts` and `untwirl_probabilities`; averaged, IBM's asymmetric readout medians become
  symmetric (tested exactly).
- `TwirlingOptions` with IBM's defaults: `resolved()` gives `enable_gates` / `enable_measure` for
  the Estimator per resilience level (0: off/off, 1 (default): off/on, 2: on/on) and for the
  Sampler (off/off); `randomizations(shots, pec)` applies the `"auto"` rules
  (`shots_per_randomization = 64` for PEC, else `max(64, ceil(shots / 32))`, then
  `num_randomizations = ceil(shots / shots_per_randomization)`).
- `pauli_transfer_matrix`: the check that twirling turns a coherent error after a CX into a
  Pauli channel (off-diagonal terms below 1e-12, diagonal unchanged).
- `twirled_expectation`: mean `<Z...Z>` over twirls on `ezeos.density` with the published noise.
- `timing.schedule(..., instant=)` and `density.run(..., instant=)`: instructions applied as
  perfect, zero-time gates (the inserted Paulis).

## [0.5.0] - 2026-12-29

Zero-noise extrapolation: completes the error-mitigation item of the roadmap (readout half in
0.4.20). From Grok's ZNE report (grok-research PR #160), re-read in the PyPI wheels of Mitiq 1.2.0
(2026-12-21) and qiskit-ibm-runtime 0.53.0. Every fold and extrapolation is checked against
values produced by Mitiq 1.2.0 itself on 2026-12-29: folds identical, extrapolations to 6e-15.

### Added
- `ezeos.zne.fold_global`: Mitiq's global folding, `U (U^dg U)^n` plus the last
  `round(f * len / 2)` gates folded once more (`n, f = divmod(scale - 1, 2)`).
- `zne.fold_gates_at_random`, `fold_mask`, `apply_fold_mask`: Mitiq's local folding with the
  weighted fold mask of `_create_fold_mask` (`order` reproduces Mitiq's numpy shuffle exactly);
  `default_weights` (Mitiq's `0.99 ** n`) and `two_qubit_weights` (only 2-qubit gates folded, as
  IBM's `"gate_folding"` amplifier). Terminal measurements stay at the end; resets, mid-circuit
  measurements and scale factors below 1 are refused. Folded circuits keep the exact unitary.
- Extrapolators: `richardson` (Lagrange form of Mitiq's `RichardsonFactory`), `polynomial`,
  `linear`, `exponential` (Mitiq's `ExpFactory` with a known asymptote: weighted log-linear fit;
  asymptote 0 is IBM's `A exp(-x / tau)` model), `fallback` (IBM's), and `extrapolate(name)` with
  IBM's names `polynomial_degree_k` (1 to 7).
- `IBM_NOISE_FACTORS` `(1, 3, 5)`, `IBM_EXTRAPOLATORS` `("exponential", "linear")`,
  `IBM_AMPLIFIER` `"gate_folding"`: the `ZneOptions` defaults of qiskit-ibm-runtime 0.53.0.
- `zne.zne` / `ZneResult` / `report`: `<Z...Z>` of a native circuit at each scale factor on
  `ezeos.density` (published relaxation, gate errors and optionally readout), extrapolated to 0,
  with the ideal value next to it. On Heron r2 a 2-qubit circuit goes from an error of 6.0e-3 to
  about 2e-4 with global folding; folding only the CZs recovers part of it, as 1q errors and idle
  relaxation are not amplified.

### Notes
- Mitiq fits the exponential with an unknown asymptote by non-linear least squares (scipy); that
  case is not implemented (EZE OS has no dependencies). IBM runs its extrapolation server-side and
  does not publish the fit method, only the model.
- Inverses of native gates are not always native (`sxdg` on IBM): folded circuits are simulated
  with each inserted gate timed like the gate it undoes; transpile before sending to hardware.

## [0.4.20] - 2026-12-28

Readout asymmetry: step 5 of the density-matrix item and the readout half of the error-mitigation
item of the roadmap. From Grok's readout report (grok-research PR #158), with every median
recomputed by EZE OS from the qiskit-ibm-runtime 0.52.1 / 0.53.0 wheels on 2026-12-28, and the
channel checked against Qiskit Aer 0.18.4 (`basic_device_readout_errors`, `ReadoutError`): same
matrix exactly, per-qubit composition equal to the Kronecker product to 6e-17, and 2,000,000
`AerSimulator` shots within 1.1 standard deviations of the exact recorded distribution.

### Added
- `Device.readout_p0_given_1` / `readout_p1_given_0`: IBM's `prob_meas0_prep1` /
  `prob_meas1_prep0` medians, stored only as a pair with `P(0|1) + P(1|0) < 1`.
- `Device.readout_flips()`: the published pair, else `1 - fidelity_readout` for both flips (Aer's
  fallback when only `readout_error` is reported), else `None`.
- Catalog pairs (P(0|1), P(1|0)): Heron r2 / ibm_kingston 0.011475 / 0.008789, Heron r3 /
  ibm_boston 0.004883 / 0.003906, Nighthawk / ibm_miami 0.020020 / 0.015747, Nighthawk r2 /
  ibm_phoenix 0.007324 / 0.001709. On every IBM snapshot |1> is read worse than |0>.
- `calibration.Calibration.p0_given_1` / `p1_given_0`, their medians, `P(0|1)` / `P(1|0)` in
  `report()` (and so in `ezeos calibration`), and `apply()` copying the pair (or dropping a stale
  pair when the snapshot only reports `readout_error`).
- `density.readout_matrix`, `device_readout`, `apply_readout`, `mitigate_readout` (tensored
  readout mitigation by exact per-qubit inversion), `DensityMatrix.measured_probabilities` and
  `density.noisy_probabilities` (relaxation, gate errors and readout from published figures).

### Notes
- `readout_error` in IBM's snapshots is not always the mean of the pair (8 of 156 qubits differ on
  ibm_kingston), so the pair is kept as reported and never derived.
- Grok's report gives the Heron r3 medians of ibm_pittsburgh (0.005859 / 0.002686); the catalog's
  Heron r3 entry is calibrated from ibm_boston, so it carries boston's own pair.

## [0.4.19] - 2026-12-27

Step 4 of the density-matrix item of the roadmap: gate errors from published fidelities, as in
Qiskit Aer 0.18.4's basic device model (`noise/device/models.py`, `_device_depolarizing_error`),
checked on 2026-12-27 against Aer's `depolarizing_error`, against the exact composition of Aer's
errors (`qiskit.quantum_info`, 2e-15) and against `AerSimulator(method="density_matrix")` (2e-10).

### Added
- `DensityMatrix.depolarize(qubits, p)`: the n-qubit depolarizing channel
  `(1 - p) rho + p Tr_q(rho) (x) I/2**n`, `0 <= p <= 4**n / (4**n - 1)`.
- `density.depolarizing_parameter(error, n, relax_fidelity)`: Aer's `p = d (e - r) / (d (1 - r) - 1)`,
  so that depolarizing followed by the gate's relaxation has exactly the published average gate
  fidelity; 0 when relaxation alone already exceeds the error (Cepheus-1-108Q's CZ at T2 = 10 us).
- `density.average_gate_fidelity(kraus)` and `density.relaxation_fidelity(t, t1, t2, n)`.
- `density.run(..., gate_errors=True)`: a depolarizing channel after every non-virtual gate from
  `Device.fidelity_1q` / `fidelity_2q` (or `fidelity_1q=` / `fidelity_2q=`); devices that publish
  no figure raise instead of using planning values. `density.noisy_fidelity()` gives the fidelity
  with relaxation and gate errors together.

## [0.4.18] - 2026-12-26

IBM's `xslow` on Nighthawk r2, from Grok's report (grok-research PR #151, checked by Claude against
IBM's docs and the qiskit-ibm-runtime wheel); the 1000 ns re-read on 2026-12-26 in
`props_phoenix.json` of qiskit-ibm-runtime 0.53.0 (all 120 qubits, median error 2.37e-4).

### Added
- `gates.xslow`: IBM's "Bit-flip (X) gate with an extended duration" (`XSlowGate`, qiskit-ibm-runtime
  0.50.0+), same matrix as X.
- `Device.gate_times_ns`: vendor-calibrated extra instructions with their own duration. Nighthawk r2
  carries `xslow` at 1000 ns; `timing.schedule`, `timing.gate_duration` and `ezeos.density` accept
  it and use that time. It stays out of `native_gates`, so the transpiler never emits it, as in Qiskit.

## [0.4.17] - 2026-12-26

Step 3 of the density-matrix item of the roadmap: the engine itself, checked against Qiskit Aer
0.18.4 (`thermal_relaxation_error` in `AerSimulator(method="density_matrix")`) on 2026-12-26.

### Added
- `ezeos.density`: `DensityMatrix` (unitaries, Kraus maps, probabilities, purity, fidelity, Bloch
  vector) and the zero-temperature thermal-relaxation channel (`thermal_relaxation`,
  `relaxation_parameters`, `thermal_relaxation_kraus`; rejects T2 > 2·T1 as Aer does).
- `density.run(circuit, device)`: walks the ASAP schedule of `ezeos.timing` and relaxes each qubit
  for every idle interval and up to the end of the circuit, with the published T1/T2 (or
  `t1_us` / `t2_us`); `during_gates=True` also relaxes for each gate's duration, after the gate.
  Circuits as wide as the chip are reduced to their active qubits (`density.compact`).
  `density.idle_fidelity()` gives the fidelity against the ideal state.
- Tests: closed form of the channel, Kraus completeness, composition in time, the idle decay equals
  `timing.idle_relaxation`, and an Aer reference on Cepheus-1-108Q. Off-test, the channel agreed
  with Aer to 2e-16 on random 3-qubit states and full schedules on Cepheus and Heron r2 to 4e-16.

### Docs
- `docs/HARDWARE.md`: D-Wave's first gate-model sale (QuantumCT, 17 qubits, USD 15M, dual-rail with
  hardware error detection, 8-K of 2026-12-16; no fidelities, gates or topology, so not in the
  catalog) and Pasqal's seven-year agreement with FPT for a 140-qubit Orion Gamma in Vietnam,
  expected operational in 2027, no price (2026-12-21).

## [0.4.16] - 2026-12-25

Chains for annealers, as D-Wave Ocean builds them (Grok's report in grok-research PR #147, re-read
by Claude against the `dwave-system` 1.37.0 wheel on 2026-12-25), and a SpinQ data correction.

### Added
- `ezeos.chains`: `uniform_torque_compensation` (prefactor 1.414, Ocean's recommended range
  [0.5, 2]; computed on the Ising form by default, as `EmbeddingComposite` does), `scaled`,
  `embed_ising` (chain bias split equally, `-strength` on every target edge inside a chain, offset
  `+strength` per chain edge, coupling split over all edges between two chains) and
  `majority_vote` / `broken_chains` (ties to +1 / 1, as Ocean's default chain-break method).
  Tests use Ocean's docstring examples (K5 with prefactor 3 gives 1.5; `scaled` gives 3.4;
  majority vote on chains (0, 1) and (2, 3, 4)) and check that the embedded ground state is the
  logical one.

### Fixed
- SpinQ Gemini Mini T1/T2: "~3s(T₁)；~150ms(T₂)" from the current spec page
  (spinq.com/en/technical-spec/spinq-gemini-mini, read 2026-12-25), marked approximate. 0.4.13
  carried 8 s / 200 ms from an undated older copy at spinquanta.com. No gate fidelity is published.

## [0.4.15] - 2026-12-24

IBM Nighthawk r2 (`ibm_phoenix`) from IBM's own data in qiskit-ibm-runtime 0.53.0 (radar by Grok,
grok-research PR #140; dashboard figures confirmed by the EZE OS verifier in PR #144; wheel files
re-read on 2026-12-24 with the git blobs given in the task).

### Added
- `devices.nighthawk_r2()`: coupling map of `conf_phoenix.json`, 218 couplers, identical to r1
  (SHA-256 of IBM's pair list in the tests).
- Catalog entry `ibm_nighthawk_r2` (aliases `ibm_phoenix`, `nighthawk_r2`): natives cz, rz, sx, x
  (IBM's undefined `xslow` is not used); medians of `props_phoenix.json` (2026-11-22): 1q 99.976 %,
  CZ 99.824 %, readout 99.536 %, T1 180 µs, T2 149 µs, SX 40 ns, CZ 68 ns, readout 1340 ns.
- Benchmark metrics with IBM's definitions: `clops_h`, `mcps` and `eplg` (EPLG must be below 1).
  Nighthawk r2: CLOPS_h 1,975,000 and MCPS 109,661 (`conf_phoenix.json`), EPLG 2.644e-3 (IBM
  dashboard, 2026-12-23).

### Tests
- Map hash, catalog values against the medians, benchmarks, working device with the six failed
  couplers of the snapshot (qubit 17 isolated), routing around them and exact-unitary transpilation.

## [0.4.14] - 2026-12-23

Pegasus graph of D-Wave Advantage, step 2 of minor-embedding in the ROADMAP (research by Grok,
grok-research PR #138; source code of dwave-graphs 1.3.0 and D-Wave's solver page re-read on
2026-12-23).

### Added
- `ezeos.pegasus`: Pegasus lattice P(m) with D-Wave's linear qubit labels
  (`q = ((u*m + w)*12 + k)*(m-1) + z`), `pegasus_edges()` and `pegasus_nodes()` with
  `fabric_only` and the 8 preconfigured `offsets_index` sets. Checked edge for edge and node for
  node against `dwave.graphs.pegasus_graph` 1.3.0 (SHA-256 of the edge lists in the tests);
  P(16) has 5640 qubits, 40484 couplers and maximum degree 15.
- `pegasus.SOLVERS`: Advantage_system6, the only Pegasus solver on D-Wave's Per-QPU Solver
  Properties page (read 2026-12-23): P16, 5612 qubits, 40088 couplers, with the working-graph
  change log (qubits 104, 119 removed 2024-02-28; 727, 742 removed 2023-05-31; renamed from
  Advantage_system6.4 on 2026-05-27). The other 24 missing qubits are not listed there and are
  not guessed.
- `ezeos pegasus [solver]`; `zephyr.verify_embedding()` works unchanged on Pegasus graphs.

## [0.4.13] - 2026-12-22

Published RF pulse widths and T1/T2 of SpinQ's NMR desktops, and SpinQ Gemini in the catalog
(research by Grok, grok-research PR #133; every figure re-read in the primary source on 2026-12-22).

### Added
- `nmr.Spin` and `nmr.SPINS`: per-qubit 90-degree square pulse, T1 and T2 with source.
  Gemini (arXiv:2101.10017v2): 31P 20 us, 7.2 s / 0.5 s; 1H 10 us, 4 s / 0.3 s. Triangulum
  (arXiv:2202.02983): global 90-degree pulse 10 us, T1/T2 "about 7s and 0.2s". Gemini Mini
  (SpinQ technical spec page): T1 8 s, T2 200 ms; pulse width not published.
- `nmr.cz_duration_us()` (1/(2|J|) delay plus the two echo pi pulses), `nmr.cnot_duration_us()`
  (CZ plus two 90-degree pulses on the target; the CNOT decomposition is checked against the exact
  unitary, and Gemini's modelled 737 us sits under the paper's "about 800" us) and
  `nmr.cz_dephasing()` (exp(-t/T2) per qubit during one CZ). `ezeos nmr` prints them.
- SpinQ Gemini (`spinq_gemini`, alias `gemini`): 2 qubits, published map (arXiv:2101.10017v2
  Fig. 4), launch price JPY 5,720,000 in Japan (2022-12-15, PC Watch).

### Changed
- Triangulum and Gemini Mini now carry device-wide T1/T2 (`timing.coherent_devices()` lists them).
  Gemini keeps them `None` at device level because its two nuclei differ; the figures are in
  `ezeos.nmr`.

## [0.4.12] - 2026-12-21

First step of minor-embedding for D-Wave annealers: Advantage2's Zephyr qubit graph, built from
the topology definition and checked edge for edge against `dwave-graphs` 1.3.0 (research by Grok,
grok-research PR #129; working-graph figures re-read in D-Wave's docs on 2026-12-21).

### Added
- `ezeos.zephyr`: `zephyr_edges(m, t)` with D-Wave's linear labels
  `q = (((u*(2m+1)+w)*t+k)*2+j)*m+z`, `linear_index()` / `zephyr_index()`, `node_count()`
  = 4tm(2m+1) and `edge_count()`; Z(12, 4) has 4800 qubits, 45864 couplers and maximum degree 20.
  The tests compare SHA-256 digests of the edge lists with `dwave.graphs.zephyr_graph` 1.3.0 for
  Z(1,1), Z(2,2), Z(3,4) and Z(12,4).
- `ZephyrSolver` and `SOLVERS`: Advantage2_system1 (Z12, 4547 qubits / 40938 couplers after the
  change of 2026-12-11), Advantage2_system2 (Z12, 4500 / 40228) and Advantage2_system4 (Z6, 1198 /
  10463), from D-Wave's solver properties page; which qubits are missing is not stored.
- `verify_embedding(embedding, source_edges, target_edges)`: empty, shared, disconnected or
  off-graph chains and source edges without a coupler between their chains.
- `ezeos zephyr [solver]`: ideal lattice against the published working graph.

### Changed
- D-Wave Advantage2: `topology_ref` points to the Zephyr graph; `topology_source` stays `none`
  because it describes gate coupling maps, which an annealer does not have.

## [0.4.11] - 2026-12-20

SpinQ's NMR desktops get their published J couplings and a CZ built from them, checked against the
exact unitary; Gemini Mini's map is now cited and IQM Spark's star gets IQM's own paper (research
by Grok, grok-research PR #125, sources re-read on 2026-12-20).

### Added
- `ezeos.nmr`: `JCoupling`, `couplings()` / `coupling()` with the published couplings of Gemini Mini
  (31P-1H, J = 697.4 Hz; arXiv:2101.10017v2 Fig. 4 and arXiv:2310.09386 Fig. 49, which covers "Gemini
  and Gemini Mini") and Triangulum (J12, J13, J23 = -128, 68, 49 Hz; arXiv:2202.02983).
- `nmr.free_evolution()` (exactly `rzz(pi*J*t)` per coupled pair), `nmr.cz_delay_s()` = 1/(2|J|)
  (717 us on Gemini Mini, under the paper's "about 800 us" CNOT) and `nmr.cz_sequence()`: delay, spin
  echo on the spectators, then rz(-sign(J)*pi/2) on both qubits; equal to `cz` up to global phase on
  every pair, and the tests show that without the echo or the Z corrections it is not a CZ.
- `ezeos nmr [device]`: couplings and CZ delays; RF pulse lengths are not published and not counted.

### Changed
- SpinQ Gemini Mini: `topology_source` `inferred` -> `published` (arXiv:2310.09386 Fig. 49).
- IQM Spark: `topology_ref` cites Ronkko et al., arXiv:2402.07315v2 / EPJ Quantum Technol. 11, 32
  (2024), "a single central qubit connected to the four peripheral qubit through tunable couplers in
  star topology". The paper describes the Spark prototype and makes no claim about the commercial
  product, so the map stays `inferred`.

## [0.4.10] - 2026-12-19

Failed couplers now follow IBM's own `operational` flag first; the error-1 rule stays only as a named
fallback (research by Grok, grok-research PR #122). Three more prices with a dated source.

### Added
- `Calibration.qubit_operational` / `gate_operational`, parsed from the `operational` property of a
  qubit or a gate, as `BackendProperties.is_qubit_operational()` / `is_gate_operational()` read it in
  qiskit-ibm-runtime 0.52.1 (a missing flag means operational).
- `Calibration.faulty_qubits()` and `Calibration.failure_source(gate)`: `operational`, `gate_error`
  (heuristic only) or `mixed`.
- `PricePoint`s: SpinQ Triangulum JPY 7,920,000 and Gemini Mini from JPY 1,188,000, launch prices in
  Japan of 2022-12-15 (PC Watch); D-Wave Advantage2, Florida Atlantic University's USD 20M agreement
  of 2026-01-26 (Business Wire).

### Changed
- `Calibration.failed_couplers()`: a coupler with an `operational` flag fails exactly when the flag is
  false (in either direction), whatever its error; `gate_error >= 1` applies only to couplers without
  a flag. The `props_*.json` files of qiskit-ibm-runtime 0.52.1 carry no flag, so Nighthawk's seven
  failed couplers are unchanged.
- `calibration.working_device()` also removes every coupler of a qubit flagged as not operational;
  `calibration.report()` / `ezeos calibration` say where the failed list comes from and list faulty qubits.
- SpinQ's unsourced "about USD 8,700 / 58,000" replaced by the dated yen launch prices; Triangulum is
  marked discontinued at Switch Science (read 2026-12-19).
- docs/HARDWARE.md: the error-1 rule documented as a heuristic, and a note on the US export controls in
  force since 2026-12-15 (Federal Register 2026-25447) for chips sold without a fridge.

## [0.4.9] - 2026-12-18

Every coupling map now says where it comes from, so code can tell a vendor's map from an EZE OS guess
(proposal by Grok, team meeting of 2026-12-17).

### Added
- `Device.topology_source`, one of `devices.TOPOLOGY_SOURCES`: `published` (vendor, its cloud or SDK),
  `inferred` (deduced from published facts, not confirmed by the vendor), `assumed` (EZE OS choice),
  `defined` (the local simulator) and `none` (annealer or analog machine); `Device.topology_ref` says
  where it was read. An unknown value is rejected.
- `Device.map_confirmed()`, `devices.maps_by_source()`, `devices.topology_table(source)` and the
  `ezeos maps [--source KIND]` command; `ezeos info` prints the map source.

### Changed
- The catalog has 11 published maps, 4 inferred (IQM Spark, Radiance 20, Radiance 54, SpinQ Gemini
  Mini), 5 assumed (QuantWare D-line, IQM Radiance 150 and Halocene shapes), 1 defined and 2 without
  a gate map. New citations, read 2026-12-18: Rigetti's Novera product doc ("3x3 square array of
  tunable transmons", a coupler "between each adjacent pair"), Quantinuum's Helios data sheet v1.2
  ("Connectivity All-to-all"), IonQ's Forte Enterprise page and SpinQ's Triangulum paper
  (arXiv:2202.02983: couplings J12, J13 and J23). IQM's Spark page gives "5 qubits, 4 couplers" but not
  the star shape, so Spark's star is marked as an inference.

## [0.4.8] - 2026-12-17

IBM Nighthawk gets IBM's own calibration figures, and calibration snapshots now show which couplers are down.

### Added
- `Calibration.couplers()`: one error per unordered coupler (IBM lists CZ once per direction; the worse
  side is kept), `Calibration.failed_couplers()` (reported error of 1 or more) and
  `Calibration.worst_qubits(n, by=...)` (highest readout error, lowest T1 or T2).
- `calibration.working_device(device, cal)`: copy of a device without the failed couplers, so the
  transpiler routes around them; a snapshot with couplers the device does not have is rejected.
- `calibration.report()` and the `ezeos calibration props_<name>.json [--device KEY]` command.

### Changed
- IBM Nighthawk (`ibm_nighthawk`): fidelities, T1/T2 and durations are the medians of IBM's `ibm_miami`
  calibration of 2026-04-17 (`props_miami.json`, qiskit-ibm-runtime 0.52.1, read from the PyPI wheel on
  2026-12-17): 1q (SX) 99.980 %, CZ 99.702 %, readout 98.212 %, T1 330 µs, T2 242 µs, SX 32 ns,
  CZ 138 ns, readout 2400 ns. Until 0.4.7 these fields were `None`. The snapshot reports 7 of the
  218 couplers as failed (21-31, 66-67, 68-78, 74-84, 91-101, 93-103, 111-112); without them the
  lattice stays one connected region.

## [0.4.7] - 2026-12-16

Rigetti Cepheus-1-108Q and IBM Nighthawk move from assumed lattices to the maps their vendors publish.

### Added
- `devices.grid_without(rows, cols, missing)`: a full grid minus named couplers (rejects pairs that are
  not grid couplers).
- `devices.cepheus_braket()`: the 193-pair `connectivityGraph` Amazon Braket publishes for Cepheus-1-108Q
  (grok-research PR #96, verified by Claude and the Verificador on 2026-12-13): 12 rows of 9 qubits, the
  12×9 lattice without the two couplers of qubit 8.
- `devices.nighthawk_r1()`: `ibm_miami`'s map from `conf_miami.json` in qiskit-ibm-runtime 0.52.1
  (12 rows of 10 qubits, 218 couplers, read from the PyPI wheel on 2026-12-16).
- `Device.components()` and `Device.isolated_qubits()`; `ezeos info` prints couplers, the largest
  connected region and isolated qubits.
- `tests/test_published_maps.py`.

### Changed
- Cepheus uses `cepheus_braket()` instead of `grid(9, 12)`; qubit numbers now follow Braket.
- Nighthawk uses `nighthawk_r1()` instead of `grid(10, 12)` (same lattice, IBM's numbering) and cites
  IBM's `basis_gates` (`cz, id, rz, sx, x`) instead of arXiv:2609.28657v3.
- `transpile.initial_layout` raises a clear `ValueError` when more qubits take part in multi-qubit gates
  than the largest connected region of the device holds.

## [0.4.6] - 2026-12-15

Rigetti Cepheus-1-108Q gets its gate times, and any timed device gets a per-qubit timing report.

### Added
- `timing.timing_report(circuit, device, virtual, readout_ns)`: wall time, then busy and idle time per
  active qubit and, when T1/T2 are published, the idle relaxation (`gamma`, `coherence`).
- `timing.active_qubits(schedule)` and the `ezeos timing PROGRAM --device D [--virtual rz]
  [--readout-ns N]` command (transpiles, schedules and prints the report).
- `tests/test_cepheus_timing.py`.

### Changed
- Rigetti Cepheus-1-108Q: 1q 40 ns and 2q 60 ns from the Cepheus spec sheet of April 2026 (grok-research
  PR #95, confirmed by the Verificador on 2026-12-13); the 60 ns matches Rigetti's "~60 ns" of 2026-04-07.
  Purchase text now says Rigetti also "sells on-premises 9-108 qubit quantum computing systems"
  (same release, read 2026-12-15). Cepheus is now in `timing.timed_devices()`.

## [0.4.5] - 2026-12-14

The catalog stores the system benchmarks vendors publish, starting with IQM Radiance.

### Added
- `devices.Benchmark`: one published system benchmark with metric (`quantum_volume`, `clops`, `clops_v`,
  `q_score`, `ghz_qubits`, `fidelity_2q_max`, see `BENCHMARK_METRICS`), value, basis (`measured` or
  `typical`), page date, source and an `at_least` flag for ">=" spec values; validated on creation
  (quantum volume must be a power of two, fidelities at most 1). `Benchmark.qv_width()` gives `n` for
  a quantum volume of `2**n`.
- `Device.benchmarks`, `Device.benchmark(metric)` and `Device.benchmark_problems()` (quantum volume
  width, Q-score and GHZ size within the qubit count, best 2q fidelity not below the median, no
  duplicates); `devices.benchmark_table()` and the `ezeos benchmarks` command.
- IQM Radiance 20 (QV 32, CLOPS 2600, Q-score 11, 20-qubit GHZ, best CZ 99.8 %), Radiance 54 (QV 64,
  CLOPS 2550, Q-score 24, 30-qubit GHZ, best CZ 99.85 %) and Radiance 150 typical specs (QV >= 32,
  CLOPS_v >= 2600, Q-score >= 15, 20-qubit GHZ), from https://iqm.tech/products/iqm-radiance/
  (modified 2026-06-18, read 2026-12-14). The Radiance 54 figures were verified in grok-research
  (Verificador, PR #94 section 3).
- `tests/test_benchmarks.py`.

## [0.4.4] - 2026-12-13

Prices get a date and a kind, and Pasqal is modelled as the analog machine it is.

### Added
- `devices.PricePoint`: one public price figure with amount, ISO currency, date, kind (`list`, `launch`,
  `order`, `contract`, see `PRICE_KINDS`), what it covers, units and source; validated on creation.
- `Device.prices`, `Device.list_price()` (newest current list price, `None` when quoted on request) and
  `Device.price_history()`; `devices.price_table()` and the `ezeos prices` command.
- `Device.non_gate_model` and `Device.programming_model()` (`gate`, `annealing` or `analog`).
- `tests/test_prices.py`.

### Changed
- Rigetti Novera: "starting at USD 900,000" is now the launch price of 2023-12-06 (Rigetti release), not a
  current price; the 2025-09-30 orders for two 9-qubit systems (about USD 5.7M, no per-unit price) are
  stored as an `order` point.
- Pasqal: `pasqal_orion` is now Orion Gamma (140 qubits; up to 200 per Pasqal's QPU docs), analog mode
  only. The unsourced "EUR 12.99M" is replaced by the EuroQCS-Italy procurement contract of EUR 13M
  (EuroHPC JU, 2025-03-27). The transpiler now tells analog devices apart from annealers in its error.
- Figures verified in grok-research (Verificador, PR #90 §3 and PR #94 §1) and re-read by Claude at the
  primary sources on 2026-12-13.

## [0.4.3] - 2026-12-12

IQM Radiance 54 gets a coupling map with a source instead of an assumed 6×9 grid.

### Added
- `devices.iqm_aphrodite()`: the 90 couplers of IQM's 54-qubit Aphrodite architecture, taken pair by pair
  from the `connectivity` list of `IQMFakeAphrodite` in iqm-client 37.1.1 (PyPI,
  `iqm/qiskit_iqm/fake_backends/fake_aphrodite.py`, read 2026-12-12), `QB{k+1}` → qubit `k`.
- `devices.iqm_pairs()`: converts IQM's 1-based `(QBa, QBb)` pairs to 0-based edges and rejects
  self-loops, duplicates and qubit numbers below 1; `iqm_garnet()` now uses it too.
- `tests/test_iqm_aphrodite.py`: exact pair list, degrees (16 × 2, 4 × 3, 34 × 4), a check that the map is a
  full square lattice cut to a diamond (rows of 2, 5, 7, 8, 9, 8, 7, 5, 3 qubits, every neighbouring pair
  coupled), an optional check against iqm-client when installed, exact-unitary transpilation on a
  plaquette and routing between far corners.

### Changed
- `iqm_radiance_54` now uses `iqm_aphrodite()` instead of a 6×9 grid (93 couplers; Aphrodite has 90). The
  notes mark it as an inference: IQM does not say Radiance 54 uses the Aphrodite layout. The fake backend's
  PRX 40 ns / CZ 120 ns are noise-model inputs, not IQM specifications, and are not stored. Research by
  Grok (grok-research PR #93), pair list checked by Claude against iqm-client 37.1.1.

## [0.4.2] - 2026-12-11

IQM Radiance 20 gets a coupling map with a source instead of an assumed grid.

### Added
- `devices.iqm_garnet()`: the 30 couplers of IQM's 20-qubit Garnet QPU, taken pair by pair from
  `IQMFakeGarnet` in iqm-client 37.1.1 (PyPI, read 2026-12-11), `QB{k+1}` → qubit `k`.
- `tests/test_iqm_garnet.py`: exact pair list, degrees (2–4), connectivity and bipartiteness of the lattice,
  an optional check against iqm-client when installed, exact-unitary transpilation on a 3-qubit path and
  routing between unconnected corners.

### Changed
- `iqm_radiance_20` now uses `iqm_garnet()` instead of a 4×5 grid. IQM's FAQ quotes the median CZ "over 30
  pairs"; Garnet has 30 couplers, the grid had 31. The notes mark it as an inference (IQM does not say Radiance
  20 uses the Garnet layout). Research by Grok (grok-research PR #83), confirmed by the Verificador
  (verification 2026-12-10 §3).

## [0.4.1] - 2026-12-10

IonQ Tempo joins the catalog with only what IonQ published, and EZE OS learns to handle a device whose
native gate set is not public.

### Added
- IonQ Tempo (`ionq_tempo`, alias `tempo`): 100 physical qubits, trapped ion, all-to-all, on-prem; first
  public sale to Notch Compute (Utah) on 2026-12-07, installation expected in the second half of 2027, no
  public price (IonQ release 2026-12-07 and Tempo page, read 2026-12-10). IonQ's 100 qubits and 99.9 %
  fidelity are targets, so the fidelity fields stay `None`. Research by the Radar Cuántico (radar
  2026-12-09 §4 H1), confirmed by the Verificador (grok-research PR #80 §3).
- `Device.natives_published()`: `False` for a gate-model entry with an empty `native_gates` (vendor publishes
  no set). `to_native()` / `transpile()` raise a clear `ValueError` for it, the default `ResourceManager`
  leaves it out, and a job pinned to it fails with that message in the kernel log.
- `tests/test_ionq_tempo.py`.

### Changed
- IBM Nighthawk: the native set (CZ + SX, X, RZ; RX also exposed) is now cited from arXiv:2609.28657v3
  (third party, `ibm_phoenix`, dated 2026-12-01, read 2026-12-10) instead of "assumed". The paper's medians
  (CZ ~1.5e-3, SX ~2.1e-4, readout ~6.5e-3) go into the notes and `docs/HARDWARE.md` as a dated note, not
  into the fidelity fields. Research by the Radar Cuántico (radar 2026-12-09 §4 H2), confirmed by the
  Verificador (PR #80 §3–4).

## [0.4.0] - 2026-12-09

QuantWare's chips carry the figures QuantWare published and nothing else, which closes the 0.3.x item
"fidelities from public vendor data only"; a new report shows which figures each chip still lacks.

### Added
- `devices.PUBLISHED_FIELDS`, `Device.missing_data()`, `Device.data_coverage()`, `devices.data_gaps()`,
  `devices.missing_by_field()` and `devices.gaps_table()`: which sourced figures (fidelities, gate times,
  T1, T2, readout time) each gate-model device has and which are not published.
- `ezeos gaps [--vendor NAME]` CLI command printing that table.
- `tests/test_quantware.py`: D-line entries, Generation D fidelities, noise model and expected fidelity,
  exact-unitary transpilation on the three chips, the gap report and the CLI command.

### Changed
- QuantWare Soprano-D5 and Contralto-D21: 1q 0.999 and 2q 0.997 from QuantWare's Generation D release
  (2024-02-29, reference-setup results; read 2026-12-09) instead of the unsourced 2q 0.98. Readout and
  T1/T2 stay `None`: the release's 97.5 % readout needs the Crescendo-S amplifier and its "60 μs"
  coherence does not say T1 or T2. Confirmed by the Verificador (grok-research PR #75); research by Grok
  (PR #70).
- QuantWare Tenor-D64: the unsourced 2q 0.98 is removed (no published figure).
- All QuantWare entries: price on request and source `quantware.com/product/processors/d-line` (read
  2026-12-09); the EUR 60,000 / 300,000 figures were third-party reports. Technology notes "fixed couplers".

## [0.3.12] - 2026-12-08

The catalog stops storing fidelities nobody published, and IQM Halocene 150 joins it.

### Added
- IQM Halocene 150 (`iqm_halocene_150`, alias `halocene`), IQM's on-prem error-correction line: 150 qubits on a
  square lattice with tunable couplers, natives PRX and CZ, commercially available by the end of 2026 (IQM product
  page, modified 2026-11-17, read 2026-12-08; launch release 2025-11-13). IQM's 99.7 % two-qubit figure is a
  target, so no fidelity is stored; the 10×15 lattice shape is an EZE OS assumption. Research by Grok
  (grok-research PR #53), rechecked by Claude on iqm.tech.
- `devices.PLANNING_FIDELITY`, `Device.planning_fidelities()` and `Device.unpublished_fidelities()`.
- `tests/test_published_fidelities.py`: planning fallback, noise model and scheduler with unpublished values,
  Halocene entry, lattice and exact-unitary transpilation to PRX + CZ.

### Changed
- `Device.fidelity_1q`, `fidelity_2q` and `fidelity_readout` default to `None` (not published) instead of
  silently assumed values. `NoiseModel.from_device` and `kernel.expected_fidelity` use the planning values
  (1q 0.999, 2q 0.99, readout 0.98) only where a figure is missing, so their results do not change.
- SpinQ Triangulum and Gemini Mini: the unsourced fidelities 0.99 / 0.95 / 0.95 are removed. SpinQ publishes only
  algorithm fidelities (radar 2026-12-02 E7, confirmed by the Verificador on 2026-12-03, grok-research PR #52).
- IBM Nighthawk no longer stores the defaults as if they were IBM figures.
- `AQTBackend` docstring: RXX keeps the hardware range (0, π/2] of the qiskit-aqt-provider guide (reread
  2026-12-08); the provider's `WrapRxxAngles` pass says [0, π/2] only because it leaves RXX(0) alone.

## [0.3.11] - 2026-12-07

IBM Heron r3 joins the catalog, and both Heron revisions carry IBM's own calibration medians.

### Added
- `ezeos.calibration`: reads IBM's BackendProperties dictionary (`backend.properties().to_dict()`, or the
  `props_<name>.json` files of the qiskit-ibm-runtime fake backends) without Qiskit, converts units to µs/ns,
  gives per-figure medians (`Calibration.medians()`, `None` where data is missing) and copies them onto a
  `Device` (`calibration.apply()`); `calibration.load(path)` reads a saved file.
- IBM Heron r3 (`ibm_heron_r3`, aliases `heron_r3`, `ibm_boston`) as a cloud device: same 176-coupler map and
  natives as Heron r2 (ibm_boston, ibm_pittsburgh and ibm_aachen report Heron revision 3 in qiskit-ibm-runtime
  0.52.1; research by Grok, grok-research PR #66). Medians of the ibm_boston calibration of 2026-04-17:
  SX error 1.45e-4, CZ error 1.28e-3, readout error 5.13e-3, T1 292 µs, T2 353 µs, SX 32 ns, CZ 68 ns,
  readout 2200 ns.
- `tests/test_calibration.py`: parsing and unit conversion, medians with gaps, `apply`, file loading, Heron r3
  map and natives, and a check of the catalog figures against the qiskit-ibm-runtime snapshot when installed.

### Changed
- IBM Quantum System Two (Heron r2): the unsourced 2q fidelity 0.997 is replaced by the medians of the
  ibm_kingston calibration of 2026-04-15 (props_kingston.json, qiskit-ibm-runtime 0.52.1, read 2026-12-07):
  1q 0.99976, 2q 0.99817, readout 0.99048, T1 283 µs, T2 144 µs, SX 32 ns, CZ 68 ns, readout 2280 ns.

## [0.3.10] - 2026-12-06

Rigetti Novera now transpiles to its real CZ-only native set, and Cepheus-1-108Q gets its published T1/T2.

### Added
- `backends.rigetti_check(circuit, device_key)`: one native-gate check for the Rigetti CZ devices (Cepheus-1-108Q
  and Novera): RX only at ±π/2 and ±π, RZ at any angle, CZ, I and MEASURE. `rigetti_cepheus_check()` stays as
  a wrapper.
- `tests/test_rigetti_novera.py`: CZ-only native set, exact unitary of a transpiled circuit with a logical iSWAP,
  device-specific errors, export refusal for untranspiled circuits, and Cepheus coherence.

### Changed
- Rigetti Novera: native set `rx`, `rz`, `cz` (iSWAP removed). Sources, read 2026-12-06: Quantum Machines blog,
  2026-05-27 (couplers "designed for high-fidelity Controlled-Z (CZ) gates") and Zurich Instruments blog,
  2026-03-16 (the chip "is optimized for CZ two-qubit gate operations"). Research by Grok, confirmed 2026-12-06.
- The OpenQASM export backend runs `rigetti_check()` for Novera, and the Braket backend for both Rigetti devices.
- Rigetti Cepheus-1-108Q: T1 25 µs, T2 10 µs (kind not stated), from Rigetti's April 2026 spec sheet (confirmed
  by the EZE OS verifier on 2026-12-05) and the Open Quantum Rigetti provider page (read 2026-12-06).

## [0.3.9] - 2026-12-05

IBM Heron r2 now routes on its real heavy-hex coupling map instead of an approximation.

### Added
- `devices.heavy_hex_rows(rows, row_len, bridge_every=4)`: heavy-hex lattice in IBM's numbering (lines of
  qubits joined by blocks of bridge qubits, alternating columns so the hexagons interlock).
- `devices.heron_r2()`: 156 qubits, 176 couplers (8 lines of 16 + 7 blocks of 4 bridges). It equals, edge for
  edge, `conf_fez.json` of qiskit-ibm-runtime 0.52.1 (the `ibm_marrakesh` and `ibm_kingston` fake backends ship
  the same map); the test checks a SHA-256 of the edge list and, when qiskit-ibm-runtime is installed, compares
  with `FakeFez` directly.
- `tests/test_ibm_heron.py`: exact map, heavy-hex degrees, connectivity, exact unitary across a bridge
  qubit (3–16–23) and corner-to-corner routing.

### Changed
- `ibm_system_two_heron` uses `heron_r2()` instead of `heavy_hex_like(156)` (kept for other sizes). IBM's
  processor types guide (read 2026-12-05) describes Heron r2 as "156 qubits in a heavy-hexagonal lattice" and
  Heron r3 only as manufacturing improvements, so no separate r3 entry yet.

## [0.3.8] - 2026-12-04

AQT's purchasable rack system, MARMOT, joins the catalog; IBEX Q1 is now listed as a cloud device.

### Added
- AQT MARMOT (`aqt_marmot`, alias `marmot`): 20 fully connected trapped-ion qubits, natives RZ, R, RXX,
  1q 0.9996, 2q 0.9847 (all pairs, 11-qubit register), T1 1.165 s, T2 0.5 s (low end of the published
  0.5–1.2 s, kind not stated), on-premises by quote. Gate times are published only as a 10–100 µs range
  and readout time not at all, so they stay `None`. Source [aqt.eu/marmot](https://www.aqt.eu/marmot/)
  (read 2026-12-04).
- `Device.max_gates` (published per-circuit gate limit; 2000 for MARMOT) and `backends.vendors.gate_count()`.
  `AQTBackend.check(..., max_gates=)` and `AQTBackend.run()` reject longer circuits before submitting.
- `tests/test_aqt_marmot.py`.

### Changed
- AQT IBEX Q1: `form` "system" → "cloud" (Amazon Braket); MARMOT is AQT's rack system. The `aqt` alias
  still points to IBEX Q1.
- `backend_for(MARMOT)` defaults to the `aqt` backend; IBEX Q1 keeps `braket`.

## [0.3.7] - 2026-12-03

Devices carry published coherence and readout figures, and the timing schedule can say how much each
idle qubit decays.

### Added
- `Device.t1_us`, `t2_us`, `t2_kind` and `readout_ns` (all `None` unless the vendor publishes them),
  `Device.has_coherence()` and `Device.coherence_consistent()` (T2 ≤ 2·T1, checked for every device).
- `timing.idle_relaxation(schedule, device)`: per-qubit `(1 - exp(-t/T1), exp(-t/T2))` from the idle
  time, the parameters of the zero-temperature thermal-relaxation channel; `timing.coherent_devices()`.
- `tests/test_coherence.py`.

### Changed
- Rigetti Novera: T1 32 µs, T2 26 µs (median), 1q 0.999, 2q 0.99 → 0.996, source
  [rigetti.com/novera](https://rigetti.com/novera) (read 2026-12-03; T2 kind not stated).
- IonQ Forte Enterprise: 1q 0.999 → 0.9998, 2q 0.995 → 0.996, readout 0.98 → 0.995, T1 10 s (low end of the
  published 10–100 s) and T2 ~1 s, source [Forte Enterprise](https://ionq.com/quantum-systems/forte-enterprise)
  (read 2026-12-03).
- IQM Spark: typical gate times 1q 20 ns and CZ 60 ns, 1q 0.999, 2q 0.985 → 0.99, readout 0.97
  ([IQM Spark](https://iqm.tech/products/iqm-spark/), read 2026-12-03).
- `timing.schedule()` and friends: `readout_ns=None` now falls back to `Device.readout_ns`, then 0.

## [0.3.6] - 2026-12-02

IBM Quantum Nighthawk joins the catalog and Rigetti Cepheus gets its newer two-qubit fidelity.

### Added
- `ibm_nighthawk` (aliases `nighthawk`, `ibm_miami`): cloud device, 120 qubits and 218 couplers on a square
  lattice ([IBM blog, Nighthawk r2, 2026-08-31](https://www.ibm.com/quantum/blog/nighthawk-r2);
  [What's new Q4 2025](https://www.ibm.com/quantum/blog/whats-new-q4-2025); read 2026-12-02). Native set assumed
  CZ-based like Heron (IBM does not list it on those pages); fidelities stay at the EZE OS defaults because IBM
  publishes no Nighthawk figure. Default backend: `ibm`.
- `devices.grid_couplers(rows, cols)` and `devices.grid_shapes(qubits, couplers)`: find the full square lattices
  that match a vendor's published qubit and coupler counts. For Nighthawk the only match is 10×12.
- `tests/test_ibm_nighthawk.py`: lattice shapes against brute force, catalog entry, routing across the lattice
  and transpiled circuits checked against the exact unitary.

### Changed
- Rigetti Cepheus-1-108Q: 2q fidelity 0.991 → 0.995, the median over the full 108 qubits from Rigetti's
  [Q3 2026 results](https://www.globenewswire.com/news-release/2026/11/10/3400214/0/en/rigetti-computing-reports-third-quarter-2026-financial-results.html)
  (2026-11-10; 99.6 % on an 80-qubit and 99.7 % on a 50-qubit sublattice, noted on the device).
- IBM Quantum System Two (Heron): purchase now says On-Prem Plan, "an entirely dedicated on-premises quantum
  system that is serviced and maintained by IBM Quantum"
  ([plans overview](https://quantum.cloud.ibm.com/docs/guides/plans-overview), read 2026-12-02).

## [0.3.5] - 2026-12-01

IQM Radiance 150 joins the catalog, the Radiance fidelities come from IQM's published data, and a new
`ezeos.timing` module schedules native circuits with published gate times.

### Added
- `iqm_radiance_150` (alias `radiance_150`): 150 qubits on a full square lattice (modeled 10×15), PRX and CZ
  native, typical spec fidelities 1q 0.999 / 2q 0.993 / readout 0.97 and gate times PRX 40 ns / CZ 60 ns
  ([IQM Radiance](https://iqm.tech/products/iqm-radiance/), page modified 2026-06-18, read 2026-12-01).
  No public price; IQM states delivery from 6 months.
- `Device.gate_time_1q_ns` and `Device.gate_time_2q_ns`, set only where the vendor publishes them.
- `ezeos.timing`: `schedule()` (as-soon-as-possible schedule with barriers, readout time and optional virtual
  gates), `Schedule.duration`, `busy()`, `idle()`, `on_qubit()`, `gate_duration()`, `circuit_duration()` and
  `timed_devices()`. First step toward the density-matrix simulator with T1/T2 relaxation.
- `tests/test_iqm_radiance_timing.py`: catalog entry, lattice connectivity, transpiled Radiance circuits checked
  against the exact unitary, and schedule timings.

### Changed
- IQM Radiance 20: 2q fidelity 0.9951 (median CZ over 30 pairs, IQM FAQ). Radiance 54: 0.995 (published median
  CZ). Both now cite the Radiance product page instead of iqm.tech.

## [0.3.4] - 2026-11-30

Rigetti Cepheus-1-108Q joins the catalog with its native gates: RX at ±π/2 and ±π, RZ and CZ.

### Added
- `rigetti_cepheus_1_108q` (alias `cepheus`), a new `cloud` form: 108 qubits in twelve 9-qubit chiplets,
  modeled as a 9×12 square lattice with up to four neighbours per qubit
  ([AWS Quantum Technologies Blog](https://aws.amazon.com/blogs/quantum-computing/amazon-braket-launches-rigetti-cepheus-1-108q-superconducting-device/),
  2026-06-01). Fidelities 1q 0.999 and 2q 0.991, the published medians
  ([Rigetti press release](https://www.nasdaq.com/press-release/rigetti-announces-general-availability-108-qubit-system-2026-04-07),
  2026-04-07). Readout is not published there and stays at the default. All read 2026-11-30.
- Native set `rx`, `rz`, `cz`: Cepheus accepts RX only at ±π/2 and ±π, RZ at any angle and CZ as its only
  two-qubit gate ([qBraid Rigetti guide](https://docs.qbraid.com/v2/sdk/user-guide/providers/rigetti), read
  2026-11-30); CZ replaces the iSWAP of Ankaa-2/Ankaa-3 (AWS blog).
- `rigetti_cepheus_check()`, run by `BraketBackend` for Cepheus: rejects non-native gates and RX angles
  without calibration. `backend_for()` sends Cepheus to Amazon Braket; Novera stays on OpenQASM export.
- `tests/test_rigetti_cepheus.py`: RY synthesis, random 1q unitaries and transpiled Cepheus circuits checked
  against the exact unitary.

### Fixed
- The Rigetti synthesis emitted RX at arbitrary angles. RY(θ) is now RX(π/2)·RZ(−θ)·RX(−π/2), or a single
  RZ-conjugated RX when θ is ±π/2 or ±π, so every RX lands on a calibrated angle (also for Novera).

## [0.3.3] - 2026-11-29

AQT IBEX Q1 native gates: the transpiler now emits R(θ, φ), RZ and RXX instead of RX/RY/RZ/RXX.

### Fixed
- AQT IBEX Q1 used a generic trapped-ion set (`rx`, `ry`, `rz`, `rxx`). The AQT API accepts only R(θ, φ), RZ,
  RXX and a final measurement; qiskit-aqt-provider wraps R to θ ∈ [0, π], φ ∈ [0, 2π], and the hardware runs
  RXX with θ ∈ (0, π/2] ([user guide](https://qiskit-community.github.io/qiskit-aqt-provider/guide.html), read
  2026-11-29). The IBEX Q1 native set is now `r`, `rz`, `rxx`, and synthesized R gates land in those ranges.
- IBEX Q1 2q fidelity 0.98 → 0.977, "average two-qubit gate fidelity of 97.7% across all qubit pairs"
  ([AWS Quantum Technologies Blog](https://aws.amazon.com/blogs/quantum-computing/amazon-braket-launches-trapped-ion-quantum-computer-from-alpine-quantum-technologies),
  2025-11-18, read 2026-11-29). 1q and readout fidelities are not published there and stay at the defaults.

### Added
- `r` gate (`Circuit.r`), AQT's R(θ, φ) = exp(-iθ/2 (cos φ X + sin φ Y)), with inversion and OpenQASM 2 export as `u`.
- `AQTBackend` (`aqt`) for the AQT cloud through qiskit-aqt-provider, and `AQTBackend.check()`, which rejects
  non-native gates, out-of-range angles and gates after a qubit's measurement. Amazon Braket stays the default.
- `tests/test_aqt_ibex.py`: R and RXX checked entry by entry against the definitions, transpiled IBEX Q1 circuits
  checked against the exact unitary and the angle ranges.

## [0.3.2] - 2026-11-28

Quantinuum Helios native gates: the transpiler now emits U1q, Rz and the fixed-angle ZZ() instead of PRX.

### Fixed
- Quantinuum Helios used IQM's `prx` name. Quantinuum documents its native set as U1q(θ, φ), virtual Rz(λ),
  ZZ() = exp(-iπ/4 Z⊗Z) and RZZ(θ) = exp(-iθ/2 Z⊗Z), with TKET names PhasedX, Rz, ZZMax and ZZPhase in units
  of π ([system operation](https://docs.quantinuum.com/systems/user_guide/hardware_user_guide/system_operation.html),
  read 2026-11-28). The Helios native set is now `u1q`, `rz`, `zzmax`, `rzz`.
- Helios fidelities from Quantinuum's launch post (2025-11-05): 1q 0.999975, 2q 0.99921 across all qubit pairs
  ([blog](https://www.quantinuum.com/blog/introducing-helios-the-most-accurate-quantum-computer-in-the-world),
  read 2026-11-28). Readout stays at the default: the only published figure (99.99 % SPAM) is for logical qubits.

### Added
- `u1q` and `zzmax` gates (`Circuit.u1q`, `Circuit.zzmax`), with lowering, inversion, stabilizer support and
  OpenQASM 2 export as `u` and `rzz(pi/2)`. CX on Helios uses one ZZ(), which is Quantinuum's default rebase.
- `QuantinuumBackend.tket_ops()`: lists a transpiled circuit as TKET OpTypes with half-turn angles, without pytket.
- `tests/test_quantinuum_helios.py`: matrices checked entry by entry against Quantinuum's formulas, and transpiled
  Helios circuits checked against the exact unitary.

### Changed
- README install line now names the current wheel.

## [0.3.1] - 2026-11-27

IonQ Forte native gates: the transpiler now emits ZZ instead of Mølmer-Sørensen.

### Fixed
- IonQ Forte Enterprise used `ms` as its two-qubit native gate, but IonQ documents MS only for Aria-class
  systems and ZZ for Forte-class systems
  ([getting started with native gates](https://docs.ionq.com/guides/getting-started-with-native-gates), read
  2026-11-27). The Forte native set is now `gpi`, `gpi2`, `zz`.

### Added
- `zz` gate (`Circuit.zz`): IonQ ZZ(t) = exp(-i·π·t·Z⊗Z) with t in turns; EZE OS stores the angle in radians
  (θ = 2πt) and the IonQ backend sends `{"gate": "zz", "targets": [...], "angle": t}`.
- CX synthesis through ZZ(π/2), a lowering rule for `zz`, OpenQASM export as `rzz`, inversion and stabilizer
  support (ZZ(π/2) is Clifford). The virtual-Z pass leaves ZZ untouched because it commutes with RZ.
- `tests/test_ionq_zz.py`: the matrix is checked entry by entry against IonQ's definition, and transpiled Forte
  circuits are checked against the exact unitary with the virtual-Z frame undone.

## [0.3.0] - 2026-11-26

Stabilizer simulator: Clifford circuits with hundreds or thousands of qubits.

### Added
- `ezeos.stabilizer`: tableau simulator after Aaronson & Gottesman (Phys. Rev. A 70, 052328, 2004) with
  destabilizers, Z measurement, reset, Pauli expectation values and dense export for small states.
- Gate rules are derived from the exact unitaries in `ezeos.gates` by Pauli conjugation, so every gate at a
  Clifford angle (`rz(pi/2)`, `rxx(pi/2)`, `gpi2`, `prx`, `ecr`, `iswap`, transpiled `u`, ...) is supported and
  non-Clifford gates are rejected with `NotCliffordError`.
- `StabilizerSimulator`: shots, mid-circuit measurement, reset, depolarizing (Pauli) and readout noise from
  `NoiseModel`; the measurement-free prefix is evolved once and reused for every shot.
- `is_clifford()`, `random_clifford_circuit()`, `pauli_mul()` and Pauli string helpers.
- `stabilizer` backend for the kernel (`ezeos run ... --backend stabilizer`) and the `ezeos stabilizer` CLI command.
- `tests/test_stabilizer.py`: every rule checked against `U P U^dagger`, and random circuits checked against the
  state-vector simulator (states, Pauli expectations and measurement statistics).

## [0.2.0] - 2026-11-25

Doctrine integration: quantum queries over any database Doctrine DBAL can read.

### Added
- `ezeos.query`: QQL (Quantum Query Language) with `SEARCH` (Grover), `OPTIMIZE` (QUBO → QAOA or annealing)
  and `SAMPLE` (amplitude encoding); parser, planner, JSON protocol and a Doctrine-style `QueryBuilder`.
- `ezeos.query.lexer`: Python port of `Doctrine\Common\Lexer\AbstractLexer` (MIT).
- `ezeos query` CLI command (JSON in, JSON out), used by the PHP bridge.
- `bridges/doctrine-php`: `ezeos/doctrine-quantum` PHP package on Doctrine DBAL 4 and doctrine/lexer 3
  (`QuantumConnection`, `QuantumQueryBuilder`, `QuantumResult`, `QqlLexer`, `ProcessBridge`), examples and tests.
- `third_party/doctrine-lexer`: vendored doctrine/lexer sources with their MIT license.
- `docs/DOCTRINE.md`, `THIRD_PARTY_NOTICES.md`.

### Changed
- The local backend simulates only the qubits a job touches, so large devices run quickly.

## [0.1.0] - 2026-11-25

First public release. Experimental.

### Added
- `ezeos.gates`: 34 exact gate definitions including vendor-native gates.
- `ezeos.circuit`: circuit model, fluent API, depth, layers, inverse, drawing.
- `ezeos.simulator`: state-vector simulator, sampling and trajectory paths, device noise model.
- `ezeos.devices`: catalog of 16 devices from QuantWare, Rigetti, IQM, IBM, IonQ, Quantinuum, AQT, SpinQ, D-Wave, Pasqal.
- `ezeos.transpile`: lowering, routing, single-qubit fusion, native synthesis, IonQ virtual-Z frames.
- `ezeos.backends`: local, IBM, Amazon Braket, IQM, IonQ, Quantinuum and OpenQASM 3 export adapters.
- `ezeos.kernel`: jobs, priority scheduler, resource manager and audit log.
- `ezeos.annealing`: QUBO / Ising models, brute-force and simulated annealing, D-Wave handoff.
- `ezeos.algorithms`: Bell, GHZ, QFT, Bernstein-Vazirani, Deutsch-Jozsa, Grover, QPE, QAOA MaxCut, toy VQE.
- `ezeos` command-line tool.
