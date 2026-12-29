"""Summary numbers for the gauges at the top of the Jobs page."""
from __future__ import annotations

import re
from typing import Any

# One line per node and partition, so nodes shared by partitions repeat.
SINFO_NODE_ARGS = ['--Node', '--noheader', '--format=%N|%C']

# Queried with job steps: with --allocations, sacct reports CPU use as zero
# and leaves memory use blank.
SACCT_USAGE_FIELDS = (
    'JobID', 'State', 'ElapsedRaw', 'CPUTimeRAW', 'TotalCPU',
    'ReqMem', 'MaxRSS', 'AllocCPUS', 'NNodes',
)

FAILED_STATES = {
    'FAILED', 'TIMEOUT', 'OUT_OF_MEMORY', 'NODE_FAIL', 'BOOT_FAIL', 'DEADLINE',
}
_MB_PER_UNIT = {'K': 1 / 1024, 'M': 1, 'G': 1024, 'T': 1024 ** 2, 'P': 1024 ** 3}
_MEMORY_PATTERN = re.compile(r'^([\d.]+)([KMGTP])([cn]?)$')


def parse_duration(text: str) -> float:
    """Convert Slurm's [DD-[HH:]]MM:SS[.mmm] format to seconds."""
    try:
        days, _, clock = text.strip().rpartition('-')
        seconds = 0.0
        for part in clock.split(':'):
            seconds = seconds * 60 + float(part)
        return int(days or 0) * 86400 + seconds
    except ValueError:
        return 0.0


def parse_memory_mb(text: str, cpus: int = 1, nodes: int = 1) -> float:
    """Convert a Slurm memory value to MB.

    Older Slurm versions add 'c' (per CPU) or 'n' (per node) to ReqMem.
    """
    match = _MEMORY_PATTERN.match(text.strip())
    if not match:
        return 0.0
    amount, unit, per = match.groups()
    return float(amount) * _MB_PER_UNIT[unit] * {'c': cpus, 'n': nodes}.get(per, 1)


def _percent(part: float, whole: float) -> int | None:
    return round(part / whole * 100) if whole > 0 else None


def _cpus_by_node(sinfo_output: str) -> dict[str, tuple[int, int, int]]:
    """Map each node to its allocated, idle and other CPU counts."""
    nodes: dict[str, tuple[int, int, int]] = {}
    for line in sinfo_output.splitlines():
        name, _, counts = line.strip().partition('|')
        try:
            allocated, idle, other, _total = map(int, counts.split('/'))
        except ValueError:
            continue
        nodes[name] = (allocated, idle, other)
    return nodes


def node_counts(sinfo_output: str) -> dict[str, int]:
    """Count nodes by status, counting each node once.

    A node with any CPU in use counts as allocated.
    """
    nodes = _cpus_by_node(sinfo_output).values()
    allocated = sum(used > 0 for used, _, _ in nodes)
    offline = sum(used == 0 and other > 0 for used, _, other in nodes)
    return {
        'total_nodes': len(nodes),
        'available_nodes': len(nodes) - allocated - offline,
        'allocated_nodes': allocated,
        'offline_nodes': offline,
    }


def cluster_usage(sinfo_output: str) -> dict[str, Any]:
    """Share of the usable CPUs that are in use, counting each node once."""
    nodes = _cpus_by_node(sinfo_output)
    allocated = sum(node[0] for node in nodes.values())
    usable = allocated + sum(node[1] for node in nodes.values())
    return {
        'percent': _percent(allocated, usable),
        'used': allocated,
        'usable': usable,
        'offline': sum(node[2] for node in nodes.values()),
    }


def queue_counts(jobs: list[dict[str, str]]) -> dict[str, int]:
    """Count running and waiting entries, as listed in the queue table."""
    waiting = [job for job in jobs if job['state'] in ('PENDING', 'PD')]
    return {
        'running': sum(job['state'] in ('RUNNING', 'R') for job in jobs),
        'waiting': len(waiting),
        'waiting_arrays': sum('[' in job['id'] for job in waiting),
    }


def _int(text: str) -> int:
    return int(text) if text.isdigit() else 0


def _group_usage_rows(sacct_output: str) -> list[dict[str, Any]]:
    """Combine each job's own row with the peak memory of its steps."""
    jobs: dict[str, dict[str, Any]] = {}
    for line in sacct_output.splitlines():
        values = line.strip().split('|')
        if len(values) != len(SACCT_USAGE_FIELDS):
            continue
        row = dict(zip(SACCT_USAGE_FIELDS, values))
        job_id, _, step = row['JobID'].partition('.')
        if step:
            job = jobs.get(job_id)
            if job:
                job['peak_mb'] = max(job['peak_mb'], parse_memory_mb(row['MaxRSS']))
            continue

        nodes = _int(row['NNodes'])
        jobs[job_id] = {
            # sacct writes "CANCELLED by <uid>".
            'state': (row['State'].split() or [''])[0],
            'elapsed': _int(row['ElapsedRaw']),
            'cpu_reserved': _int(row['CPUTimeRAW']),
            'cpu_used': parse_duration(row['TotalCPU']),
            'requested_mb': parse_memory_mb(
                row['ReqMem'], _int(row['AllocCPUS']), nodes
            ),
            'peak_mb': 0.0,
            'nodes': nodes,
        }
    return list(jobs.values())


def usage_summary(sacct_output: str) -> dict[str, Any]:
    """Summarize success rate and resource use for finished jobs.

    Longer and larger jobs count for more in the efficiency figures, because
    they tie up more of the cluster. Cancelled jobs are left out of the success
    rate, since cancelling is usually a choice. Memory covers single-node jobs,
    because sacct reports a peak per process, not a total across nodes.
    """
    jobs = _group_usage_rows(sacct_output)
    completed = [job for job in jobs if job['state'] == 'COMPLETED']
    failed = sum(job['state'] in FAILED_STATES for job in jobs)

    cpu_jobs = [j for j in completed if j['cpu_reserved'] > 0 and j['cpu_used'] > 0]
    memory_jobs = [
        j for j in completed
        if j['nodes'] == 1 and j['elapsed'] > 0
        and j['requested_mb'] > 0 and j['peak_mb'] > 0
    ]
    return {
        'success': {
            'percent': _percent(len(completed), len(completed) + failed),
            'completed': len(completed),
            'failed': failed,
            'cancelled': sum(job['state'] == 'CANCELLED' for job in jobs),
        },
        'cpu': {
            'percent': _percent(
                sum(j['cpu_used'] for j in cpu_jobs),
                sum(j['cpu_reserved'] for j in cpu_jobs),
            ),
            'jobs': len(cpu_jobs),
        },
        'memory': {
            'percent': _percent(
                sum(j['peak_mb'] * j['elapsed'] for j in memory_jobs),
                sum(j['requested_mb'] * j['elapsed'] for j in memory_jobs),
            ),
            'jobs': len(memory_jobs),
        },
    }
