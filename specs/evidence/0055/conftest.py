"""The reviewer files under reviewer-obligations/ run only through tests/test_0055_reviewer_obligations.py, unmodified,
each from a copy of its own round directory with REVIEW_PIN set (each reads REVIEW_PIN at import). The suite collects
from the repository root, so this keeps pytest from collecting them directly; the wrapper's copies are elsewhere."""
collect_ignore_glob = ["reviewer-obligations/round*/*.py"]
