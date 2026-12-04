# SPDX-License-Identifier: Apache-2.0
"""Shared pytest configuration: optional sharding for parallel CI jobs (#42).

With the environment variable ``PYTEST_SHARD`` = ``"i/n"`` (1 ≤ i ≤ n), only
part of the collected tests is run: the tests are sorted by node ID and every
n-th one, starting with the i-th, is kept; the others are deselected. The n
jobs of the CI matrix together run every test exactly once, and new test files
are included without changing the workflow. Neighbouring tests (for example the
capture replays of one test function) land in different shards, which keeps the
shards about equally long.

Without ``PYTEST_SHARD`` every test runs. The split does not depend on the
order of collection, so it is the same in every ``pytest-xdist`` worker.
"""

import os

import pytest


def _shard():
    """Return (i, n) from ``PYTEST_SHARD``, or None if it is not set."""
    value = os.environ.get("PYTEST_SHARD", "").strip()
    if not value:
        return None
    try:
        index, count = (int(part) for part in value.split("/"))
    except ValueError:
        raise pytest.UsageError(f"PYTEST_SHARD = {value!r}: expected 'i/n'") from None
    if not 1 <= index <= count:
        raise pytest.UsageError(f"PYTEST_SHARD = {value!r}: need 1 <= i <= n")
    return index, count


def pytest_configure(config):
    # Check the value once at start-up, so that a wrong value gives a clear
    # usage error instead of a crash inside a pytest-xdist worker.
    _shard()


def pytest_report_header(config):
    shard = _shard()
    if shard is not None:
        return f"shard {shard[0]} of {shard[1]} (PYTEST_SHARD)"
    return None


def pytest_collection_modifyitems(config, items):
    shard = _shard()
    if shard is None:
        return
    index, count = shard
    order = sorted(item.nodeid for item in items)
    keep_ids = set(order[index - 1::count])
    keep = [item for item in items if item.nodeid in keep_ids]
    drop = [item for item in items if item.nodeid not in keep_ids]
    if drop:
        config.hook.pytest_deselected(items=drop)
    items[:] = keep
