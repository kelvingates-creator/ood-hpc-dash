"""Tests for the numbers behind the Jobs page gauges."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from blueprints.job_gauges import (
    cluster_usage,
    node_counts,
    parse_duration,
    parse_memory_mb,
    queue_counts,
    usage_summary,
)


@pytest.mark.parametrize(
    ("text", "seconds"),
    [
        ("12:34.500", 754.5),
        ("01:30:00", 5400),
        ("1-02:00:00", 93600),
        ("", 0),
        ("Unknown", 0),
    ],
)
def test_parse_duration(text: str, seconds: float) -> None:
    assert parse_duration(text) == seconds


@pytest.mark.parametrize(
    ("text", "megabytes"),
    [("2048M", 2048), ("4G", 4096), ("4Gc", 32768), ("4Gn", 8192), ("", 0), ("?", 0)],
)
def test_parse_memory_handles_old_and_new_formats(text: str, megabytes: float) -> None:
    assert parse_memory_mb(text, cpus=8, nodes=2) == megabytes


def test_cluster_usage_counts_shared_nodes_once() -> None:
    usage = cluster_usage("c1|30/10/0/40\nc1|30/10/0/40\nc2|0/40/0/40\nc3|0/0/40/40\n")

    assert usage == {"percent": 38, "used": 30, "usable": 80, "offline": 40}


def test_node_counts_counts_shared_nodes_once() -> None:
    counts = node_counts("c1|30/10/0/40\nc1|30/10/0/40\nc2|0/40/0/40\nc3|0/0/40/40\n")

    assert counts == {
        "total_nodes": 3,
        "available_nodes": 1,
        "allocated_nodes": 1,
        "offline_nodes": 1,
    }


def test_queue_counts_flags_waiting_arrays() -> None:
    jobs = [
        {"id": "1", "state": "RUNNING"},
        {"id": "2", "state": "PENDING"},
        {"id": "3_[1-22]", "state": "PENDING"},
        {"id": "4", "state": "COMPLETING"},
    ]

    assert queue_counts(jobs) == {"running": 1, "waiting": 2, "waiting_arrays": 1}


def test_usage_summary_weights_jobs_and_reads_memory_from_steps() -> None:
    output = "\n".join([
        # 4 CPUs for 1,000 s: half used. Asked for 1,000 MB, peaked at 250.
        "1|COMPLETED|1000|4000|33:20.000|1000M||4|1",
        "1.batch|COMPLETED|1000|4000|33:20.000||250M|4|1",
        "1.extern|COMPLETED|1000|4000|00:00:00||1M|4|1",
        # 1 CPU for 1,000 s: fully used. Two nodes, so no memory figure.
        "2|COMPLETED|1000|1000|16:40.000|1000M||1|2",
        "2.batch|COMPLETED|1000|1000|16:40.000||1000M|1|1",
        "3|FAILED|10|10|00:01.000|1000M||1|1",
        "4|CANCELLED by 99|10|10|00:01.000|1000M||1|1",
        "5|RUNNING|10|10|00:00:00|1000M||1|1",
    ])
    summary = usage_summary(output)

    assert summary["success"] == {
        "percent": 67, "completed": 2, "failed": 1, "cancelled": 1,
    }
    assert summary["cpu"] == {"percent": 60, "jobs": 2}
    assert summary["memory"] == {"percent": 25, "jobs": 1}


def test_usage_summary_without_jobs_has_no_percentages() -> None:
    summary = usage_summary("")

    assert summary["success"]["percent"] is None
    assert summary["cpu"]["percent"] is None
    assert summary["memory"]["percent"] is None


@patch("blueprints.jobs._run_slurm_command", return_value=(None, "not found"))
def test_gauges_route_reports_unavailable_sources(_mock_run, client, monkeypatch) -> None:
    monkeypatch.setenv("USER", "someone")
    response = client.get("/jobs/gauges")

    assert response.status_code == 200
    assert response.get_json() == {"cluster": None, "queue": None, "usage": None}
