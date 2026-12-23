"""Command-line interface: ``ezeos <command>``."""
from __future__ import annotations

import argparse
import json
import sys
from typing import List, Optional

from . import __version__
from . import algorithms as A
from .devices import BENCHMARK_METRICS, PRICE_KINDS, TOPOLOGY_SOURCES, benchmark_table, gaps_table, get as get_device, price_table, table, topology_table
from .kernel import Job, Kernel
from .qasm import from_qasm2, to_qasm3
from .transpile import transpile

BANNER = f"EZE OS {__version__} - experimental quantum operating layer (GPL-2.0, no warranty)"


def _load(spec: str):
    """A file path (OpenQASM 2) or a built-in algorithm like ``ghz:4`` / ``grover:101``."""
    if spec.endswith(".qasm"):
        with open(spec, encoding="utf-8") as fh:
            return from_qasm2(fh.read())
    name, _, arg = spec.partition(":")
    if name not in A.ALGORITHMS:
        raise SystemExit(f"unknown program '{spec}'. built-ins: {', '.join(sorted(A.ALGORITHMS))}")
    fn = A.ALGORITHMS[name]
    if name in ("ghz", "qft", "phase_estimation") and arg:
        return fn(float(arg) if name == "phase_estimation" else int(arg))
    if name in ("bernstein_vazirani", "grover") and arg:
        return fn(arg)
    if name == "deutsch_jozsa" and arg:
        return fn(int(arg))
    defaults = {"ghz": (3,), "qft": (3,), "bernstein_vazirani": ("1011",), "grover": ("101",),
                "deutsch_jozsa": (3,), "phase_estimation": (0.25,)}
    return fn(*defaults.get(name, ()))


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="ezeos", description=BANNER)
    p.add_argument("--version", action="version", version=BANNER)
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("devices", help="list supported commercial quantum chips")

    gp = sub.add_parser("gaps", help="show which published figures each device still lacks")
    gp.add_argument("--vendor", help="only devices whose vendor contains this text")

    sub.add_parser("prices", help="dated public prices (launch, orders, contracts) with their kind")

    sub.add_parser("benchmarks", help="published system benchmarks (quantum volume, CLOPS, Q-score, GHZ)")
    mp = sub.add_parser("maps", help="where each coupling map comes from (published, inferred, assumed)")
    mp.add_argument("--source", choices=list(TOPOLOGY_SOURCES), default=None, help="only this kind of map")

    nm = sub.add_parser("nmr", help="published J couplings of an NMR device and the CZ delay 1/(2|J|)")
    nm.add_argument("device", nargs="?", default="gemini_mini")
    zp = sub.add_parser("zephyr", help="Zephyr graph of a D-Wave Advantage2 solver: ideal and working size")
    zp.add_argument("solver", nargs="?", default="Advantage2_system1")
    pg = sub.add_parser("pegasus", help="Pegasus graph of a D-Wave Advantage solver: ideal fabric, working size, change log")
    pg.add_argument("solver", nargs="?", default="Advantage_system6")
    i = sub.add_parser("info", help="show one device")
    i.add_argument("device")

    t = sub.add_parser("transpile", help="compile a program for a device")
    t.add_argument("program", help="file.qasm or built-in, e.g. ghz:4")
    t.add_argument("--device", default="ezeos_sim")
    t.add_argument("--qasm3", action="store_true", help="print the native OpenQASM 3")

    tm = sub.add_parser("timing", help="wall time, idle time and T1/T2 decay of a program on a device")
    tm.add_argument("program", help="file.qasm or built-in, e.g. ghz:4")
    tm.add_argument("--device", required=True)
    tm.add_argument("--virtual", default="", help="comma-separated zero-time gates, e.g. rz")
    tm.add_argument("--readout-ns", type=float, help="override the device's readout time")

    r = sub.add_parser("run", help="run a program through the EZE OS kernel")
    r.add_argument("program")
    r.add_argument("--device", default="ezeos_sim")
    r.add_argument("--backend", default="local", help="local | stabilizer | export | ibm | braket | iqm | ionq | quantinuum")
    r.add_argument("--shots", type=int, default=1024)
    r.add_argument("--noisy", action="store_true", help="apply the device's noise profile (local backend)")
    r.add_argument("--seed", type=int)
    r.add_argument("--json", action="store_true")

    st = sub.add_parser("stabilizer", help="run a Clifford program on the stabilizer simulator (thousands of qubits)")
    st.add_argument("program", help="file.qasm or built-in, e.g. ghz:1000")
    st.add_argument("--shots", type=int, default=16)
    st.add_argument("--seed", type=int)
    st.add_argument("--stabilizers", action="store_true", help="print the final stabilizer generators")

    cb = sub.add_parser("calibration", help="summarise an IBM calibration file (props_<name>.json)")
    cb.add_argument("file", help="BackendProperties JSON, e.g. props_miami.json")
    cb.add_argument("--device", help="also show the device's couplers left after the failed ones")

    d = sub.add_parser("draw", help="ASCII drawing of a program")
    d.add_argument("program")

    qq = sub.add_parser("query", help="run a QQL quantum query (JSON in, JSON out; used by the Doctrine bridge)")
    qq.add_argument("--request", help="path to a JSON request file (default: read stdin)")
    qq.add_argument("--qql", help="QQL text, overrides the request's qql field")

    a = sub.add_parser("anneal", help="solve a MaxCut QUBO (D-Wave style) on the CPU")
    a.add_argument("edges", help="e.g. 0-1,1-2,2-0")

    args = p.parse_args(argv)

    if args.cmd == "devices":
        print(table())
        return 0
    if args.cmd == "gaps":
        try:
            print(gaps_table(args.vendor))
        except KeyError as exc:
            print(f"error: {exc.args[0]}", file=sys.stderr)
            return 1
        print("y = published figure with a public source, - = not published")
        return 0
    if args.cmd == "prices":
        print(price_table())
        for kind, meaning in PRICE_KINDS.items():
            print(f"{kind}: {meaning}")
        return 0
    if args.cmd == "benchmarks":
        print(benchmark_table())
        for metric, meaning in BENCHMARK_METRICS.items():
            print(f"{metric}: {meaning}")
        return 0
    if args.cmd == "maps":
        print(topology_table(args.source))
        for src, meaning in TOPOLOGY_SOURCES.items():
            print(f"{src}: {meaning}")
        return 0
    if args.cmd in ("zephyr", "pegasus"):
        from . import pegasus, zephyr
        try:
            print((zephyr if args.cmd == "zephyr" else pegasus).report(args.solver))
        except KeyError as exc:
            print(f"error: {exc.args[0]}", file=sys.stderr)
            return 1
        return 0
    if args.cmd == "nmr":
        from . import nmr
        try:
            print(nmr.report(args.device))
        except KeyError as exc:
            print(f"error: {exc.args[0]}", file=sys.stderr)
            return 1
        return 0
    if args.cmd == "info":
        dev = get_device(args.device)
        print(dev.summary())
        if dev.topology_source:
            print(f"coupling map: {dev.topology_source} - {dev.topology_ref}")
        if dev.coupling_map():
            isolated = dev.isolated_qubits()
            print(f"couplers: {len(dev.coupling_map())}, largest connected region: "
                  f"{len(dev.components()[0])} qubits, isolated qubits: "
                  f"{', '.join(map(str, isolated)) if isolated else 'none'}")
        return 0
    if args.cmd == "calibration":
        from . import calibration as C
        cal = C.load(args.file)
        print(C.report(cal))
        if args.device:
            dev = get_device(args.device)
            try:
                work = C.working_device(dev, cal)
            except ValueError as exc:
                print(f"error: {exc}", file=sys.stderr)
                return 1
            print(f"{dev.key}: {len(work.coupling_map())} of {len(dev.coupling_map())} couplers usable, "
                  f"largest connected region {len(work.components()[0])} qubits")
        return 0
    if args.cmd == "draw":
        print(_load(args.program).draw())
        return 0
    if args.cmd == "transpile":
        circ = _load(args.program)
        native, report = transpile(circ, get_device(args.device))
        print(report)
        if args.qasm3:
            print(to_qasm3(native))
        return 0
    if args.cmd == "timing":
        from .timing import timing_report
        dev = get_device(args.device)
        native, _ = transpile(_load(args.program), dev)
        virtual = tuple(v for v in args.virtual.split(",") if v)
        try:
            print(timing_report(native, dev, virtual, args.readout_ns))
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        return 0
    if args.cmd == "run":
        circ = _load(args.program)
        if not circ.has_measurements():
            circ.measure_all()
        k = Kernel()
        opts = {"noisy": args.noisy, "seed": args.seed} if args.backend in ("local", "stabilizer") else {}
        jid = k.submit(Job(circ, shots=args.shots, device=args.device, backend=args.backend, options=opts))
        k.run_all()
        job = k.jobs[jid]
        if job.error:
            print(f"error: {job.error}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps({"job": job.id, "device": job.report.device, "counts": job.result.counts,
                              "report": str(job.report)}, indent=2))
        else:
            print(BANNER)
            print(job.report)
            for bits, c in job.result.top(8):
                bar = "#" * max(1, int(40 * c / job.shots))
                print(f"  {bits}  {c:6d}  {bar}")
        return 0
    if args.cmd == "stabilizer":
        from .stabilizer import NotCliffordError, StabilizerSimulator

        circ = _load(args.program)
        sim = StabilizerSimulator(seed=args.seed)
        try:
            if args.stabilizers:
                for g in sim.state(circ.remove_final_measurements()).stabilizers():
                    print(g)
                return 0
            res = sim.run(circ, args.shots)
        except NotCliffordError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        print(f"{BANNER}\n{circ.name}: {circ.num_qubits} qubits, {len(circ)} operations, stabilizer method")
        for bits, c in res.top(8):
            shown = bits if len(bits) <= 64 else f"{bits[:30]}...{bits[-30:]}"
            print(f"  {shown}  {c:6d}")
        return 0
    if args.cmd == "query":
        from .query import handle_request

        if args.request:
            with open(args.request, encoding="utf-8") as fh:
                request = json.load(fh)
        else:
            request = json.load(sys.stdin)
        if args.qql:
            request["qql"] = args.qql
        response = handle_request(request)
        print(json.dumps(response, ensure_ascii=False))
        return 0 if response.get("ok") else 1
    if args.cmd == "anneal":
        from .annealing import maxcut_qubo

        edges = [tuple(int(x) for x in e.split("-")) for e in args.edges.split(",")]
        x, e = maxcut_qubo(edges).brute_force() if len(edges) < 40 else maxcut_qubo(edges).simulated_annealing()
        print(f"assignment={x} cut={-e:g}")
        return 0
    return 2


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
