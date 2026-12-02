#!/usr/bin/env python3
# Mutation-Matrix: tests/test_0055_recogniser.py::test_i9_the_label_evidence_check_refuses_each_tampered_record
"""0055 I9, option A (the owner's ruling, 2026-11-30; carried into round 9): the RECORDED evidence run that proves the
10x label limit RED. The two label cases (`label_repeated`, `label_no_value`) are asserted at I9_LABEL_RATIO (10x)
rather than 6x, because their per-byte cost grows with size by a CPU-dependent amount. A limit is evidence only if a
superlinear recogniser fails it, and the gate's own stride-1024 mutant reads about 7.7x on these cases, under 10x. So
the RED is a stronger quadratic term, a prefix count every I9_LABEL_QUAD_STRIDE (64) characters, measured with the
test's own `_i9_measure` on the test's own inputs. One 4 MiB call of it takes about a minute, so it runs here, once,
outside CI, and the test reads the recorded file.

    --write   run the measurement (several minutes) and write i9_label_evidence.json
    --check   the recorded file is current: the same limit, stride and cases as the test; every recorded stride-64
              ratio is over the limit (RED); and it was measured over THIS tree's mask and measurement code (the
              sha256 of src/veracium/credentials.py and of the test's measurement source). Prints
              "i9-label-evidence: current", else each problem, exit 1.

The file also records the product mask's own ratio on the label cases in the same run (their 6x-scale figure, kept
visible as the ruling asks) and the machine it ran on: a third CPU model could read the label cases higher (§9).
"""
from __future__ import annotations

import hashlib
import importlib.util
import inspect
import json
import os
import pathlib
import platform
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = HERE / "i9_label_evidence.json"
TESTS = ROOT / "tests" / "test_0055_recogniser.py"
CREDENTIALS = ROOT / "src" / "veracium" / "credentials.py"


def _tests():
    """The recogniser test module, loaded by path: its constants, inputs and measurement are the ones measured."""
    sys.path.insert(0, str(ROOT / "src"))
    spec = importlib.util.spec_from_file_location("veracium_i9_label_evidence_tests", TESTS)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _strict_pairs(pairs):
    """A JSON object whose keys repeat is refused, never read as its last value (0026's evidence-boundary rule)."""
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"duplicate key {k!r}")
        out[k] = v
    return out


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def inputs_sha256(T) -> dict:
    """What the record was measured over: the product's mask (its module's bytes) and the measurement's own source
    with the label inputs, so a change to either makes the record stale."""
    units = {k: v for k, v in T._named_inputs().items() if k in T.I9_LABEL_CASES}
    measure = inspect.getsource(T._i9_measure) + json.dumps(
        {"sizes": list(T.I9_SIZES), "units": units, "floor_s": T.I9_FLOOR_S}, sort_keys=True)
    return {"src/veracium/credentials.py": _sha(CREDENTIALS.read_bytes()), "measurement": _sha(measure.encode())}


def _quadratic(P, stride):
    def quadratic_mask(text):
        out = P.mask(text)
        for i in range(0, len(text), stride):
            text.count("\x00", 0, i)
        return out
    return quadratic_mask


def measure(T) -> dict:
    from veracium import credentials as P
    inputs = {k: v for k, v in T._named_inputs().items() if k in T.I9_LABEL_CASES}
    mutant, _, _ = T._i9_measure(_quadratic(P, T.I9_LABEL_QUAD_STRIDE), inputs, runs=2)
    product, _, _ = T._i9_measure(P.mask, inputs)
    return {
        "about": __doc__.splitlines()[0],
        "limit": T.I9_LABEL_RATIO, "stride": T.I9_LABEL_QUAD_STRIDE, "cases": list(T.I9_LABEL_CASES),
        "stride64": {r["case"]: r["ratio"] for r in mutant},
        "product_ratio": {r["case"]: r["ratio"] for r in product},
        "mutant_record": mutant, "product_record": product,
        "machine": {"cpu_model": T._cpu_model(), "cpus": os.cpu_count(), "python": platform.python_version(),
                    "load_at_end": [round(x, 2) for x in os.getloadavg()]},
        "inputs_sha256": inputs_sha256(T),
    }


def problems_of(doc: dict, T) -> list:
    """Every way a record fails to prove the label limit RED for this tree (an empty list is current)."""
    out = []
    if doc.get("limit") != T.I9_LABEL_RATIO:
        out.append(f"limit {doc.get('limit')} is not the test's I9_LABEL_RATIO {T.I9_LABEL_RATIO}")
    if doc.get("stride") != T.I9_LABEL_QUAD_STRIDE:
        out.append(f"stride {doc.get('stride')} is not the test's I9_LABEL_QUAD_STRIDE {T.I9_LABEL_QUAD_STRIDE}")
    if doc.get("cases") != list(T.I9_LABEL_CASES):
        out.append(f"cases {doc.get('cases')} are not the test's I9_LABEL_CASES {list(T.I9_LABEL_CASES)}")
    red = doc.get("stride64") or {}
    for case in T.I9_LABEL_CASES:
        r = red.get(case)
        if not isinstance(r, (int, float)) or isinstance(r, bool):
            out.append(f"{case}: no recorded stride-64 ratio")
        elif r <= T.I9_LABEL_RATIO:
            out.append(f"{case}: the stride-64 mutant read {r}x, not over the {T.I9_LABEL_RATIO}x limit (not RED)")
    if doc.get("inputs_sha256") != inputs_sha256(T):
        out.append("stale: the mask or the measurement changed since the record was taken; run --write")
    return out


def problems() -> list:
    if not OUT.exists():
        return [f"{OUT.name} does not exist; run --write"]
    return problems_of(json.loads(OUT.read_text(encoding="utf-8"), object_pairs_hook=_strict_pairs), _tests())


def main(argv) -> int:
    if "--write" in argv:
        doc = measure(_tests())
        OUT.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        print(f"wrote {OUT.relative_to(ROOT)}: stride64 {doc['stride64']}; product {doc['product_ratio']}; "
              f"limit {doc['limit']}")
        return 0
    probs = problems()
    for p in probs:
        print(f"STALE: {p}")
    if not probs:
        print("i9-label-evidence: current")
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
