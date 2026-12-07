"""graph.value_groups without the all-pairs scan (queue item 13, 2026-12-07).

Research's scale lane (test harness 9f9df2d, ci/run_scale.py) measured served recall growing about n^1.7 in a user's
fact count, 85% of it in value_groups' pairwise `_subsumes`. `_subsuming_values` finds the same pairs by checking each
value only against values 1.._ABSORB_MAX_EXTRA tokens shorter. These cells hold:
- the grouping equals an independent all-pairs oracle, items and key order, on random buckets built to reach both of
  its routes (direct comparison and the deletion lookup), duplicates, empty keys and multi-anchor ambiguity;
- the anchored-by cells 0 / 1 / >=2 by name (0012 §4c I8d/I8e/I8i);
- the scan is gone: at 2,000 distinct short values `_subsumes` is called far fewer times than the all-pairs count.
Mutants: the all-pairs scan restored (the count cell); the length window off by one (the oracle cell); the deletion
route dropping 2-token deletions (the oracle cell, on its many-short-values buckets).
"""
import random
from types import SimpleNamespace

from veracium import graph


def _oracle(members):
    """The pairwise definition, written independently of graph.value_groups' code (0012 §4c)."""
    by_vk = {}
    for e in members:
        by_vk.setdefault(graph._value_key(e.object), []).append(e)
    vks = list(by_vk)
    anchors = [v for v in vks if not any(o != v and graph._subsumes(o, v) for o in vks)]
    out = {a: list(by_vk[a]) for a in anchors}
    for v in vks:
        if v in out:
            continue
        holding = [a for a in anchors if graph._subsumes(a, v)]
        if len(holding) == 1:
            out[holding[0]].extend(by_vk[v])
        else:
            out[v] = list(by_vk[v])
    return out


def _members(values):
    return [SimpleNamespace(object=v, id=f"e{i}") for i, v in enumerate(values)]


def _bucket(rng):
    vocab = [f"w{i}" for i in range(rng.choice([2, 3, 5, 12, 40, 300]))]
    many_short = rng.random() < 0.3                     # the deletion route: many candidates, short values
    vals = []
    for _ in range(rng.randint(1, 400 if many_short else 50)):
        n = rng.choice([1, 2, 2, 3]) if many_short else rng.choice([0, 1, 2, 3, 4, 6, 9, rng.randint(0, 25)])
        vals.append(" ".join(rng.choice(vocab) for _ in range(n)))
    if vals and rng.random() < 0.6:                     # subsumption chains and multi-anchor ambiguity
        base = rng.choice(vals).split()
        for _ in range(rng.randint(1, 6)):
            v = list(base)
            for _ in range(rng.randint(1, 3)):
                v.insert(rng.randint(0, len(v)), rng.choice(vocab))
            vals.append(" ".join(v))
    return vals


def test_the_grouping_equals_the_all_pairs_oracle():
    rng = random.Random(1307)
    for _ in range(1500):
        m = _members(_bucket(rng))
        got, want = graph.value_groups(m), _oracle(m)
        assert list(got) == list(want)
        assert {k: [e.id for e in v] for k, v in got.items()} == {k: [e.id for e in v] for k, v in want.items()}


def test_the_anchored_by_cells_by_name():
    one = graph.value_groups(_members(["Denver", "Denver Colorado"]))
    assert list(one) == [graph._value_key("Denver Colorado")] and len(one[graph._value_key("Denver Colorado")]) == 2
    two = graph.value_groups(_members(["Denver", "Denver Colorado", "Denver Texas"]))
    assert graph._value_key("Denver") in two and len(two) == 3          # >=2 anchors: its own group
    zero = graph.value_groups(_members(["Denver", "Boston"]))
    assert len(zero) == 2                                                # no anchor: its own group
    far = graph.value_groups(_members(["Denver", "Denver in the state of Colorado"]))
    assert len(far) == 2                                                 # 4 extra tokens: beyond the window


def test_the_all_pairs_scan_is_gone(monkeypatch):
    rng = random.Random(2000)
    vocab = [f"w{i}" for i in range(300)]
    values = list(dict.fromkeys(" ".join(rng.choice(vocab) for _ in range(rng.choice([1, 2, 2, 3, 3, 4])))
                                for _ in range(2400)))[:2000]
    calls = 0
    real = graph._subsumes

    def counting(a, b):
        nonlocal calls
        calls += 1
        return real(a, b)
    monkeypatch.setattr(graph, "_subsumes", counting)
    graph.value_groups(_members(values))
    # all pairs would be len(values)**2 = 4,000,000 anchor checks alone; the windowed scan is bounded by the values
    # 1-2 tokens shorter, compared only when that is cheaper than the deletion lookup
    assert calls < 200_000, calls
