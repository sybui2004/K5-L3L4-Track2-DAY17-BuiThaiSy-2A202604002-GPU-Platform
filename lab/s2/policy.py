"""Section 2 · autoscaling policies.  YOU EDIT THIS FILE (policy_queue).

A policy is called every DECIDE_EVERY seconds with an observation and a dict it may use
as memory. It returns the number of workers it wants (the controller clamps to [MIN, MAX]).

    Obs fields:
      t            seconds since start
      waiting      tasks in the queue, not started
      running      tasks being served right now
      ready        workers that finished cold start and take work
      starting     workers still in cold start (they cost money, serve nothing)
      cpu          mean CPU utilisation of ready workers, 0..1
      cold_s       cold start of one worker, seconds (from your Section 1 result)
      capacity     tasks/s one ready worker can serve
"""
from __future__ import annotations

import math
from dataclasses import dataclass

MIN_WORKERS, MAX_WORKERS = 1, 16
DECIDE_EVERY = 5


@dataclass
class Obs:
    t: float
    waiting: int
    running: int
    ready: int
    starting: int
    cpu: float
    cold_s: float
    capacity: float


def policy_cpu(obs: Obs, mem: dict) -> int:
    """Baseline, shaped like the Kubernetes HPA: desired = ceil(current * metric / target),
    tolerance 10 %, scale-down only after the recommendation has stayed lower for 30 s."""
    target, tol, window = 0.60, 0.10, 30
    current = obs.ready + obs.starting
    ratio = obs.cpu / target
    desired = current if abs(ratio - 1) <= tol else math.ceil(current * ratio)
    hist = mem.setdefault("recs", [])
    hist.append((obs.t, desired))
    mem["recs"] = hist = [(t, d) for t, d in hist if obs.t - t <= window]
    if desired < current:
        desired = max(d for _, d in hist)
    return desired


def policy_queue(obs: Obs, mem: dict) -> int:
    """Target a one-interval queue drain and retain recent capacity through a cold start."""
    current = obs.ready + obs.starting
    if obs.waiting:
        # Ready workers are occupied. Request enough extra capacity for the backlog.
        extra = math.ceil(obs.waiting / (obs.capacity * DECIDE_EVERY))
        target = min(MAX_WORKERS, obs.ready + extra)
    else:
        target = MIN_WORKERS

    # Return a total: workers already starting count towards the order.
    # Keep recent demand through brief lulls so pending starts can finish.
    history = mem.setdefault("queue_targets", [])
    history.append((obs.t, target))
    window = max(DECIDE_EVERY, obs.cold_s)
    mem["queue_targets"] = [(t, size) for t, size in history if obs.t - t <= window]
    if target < current:
        return max(size for _, size in mem["queue_targets"])
    return target


POLICIES = {"cpu": policy_cpu, "queue": policy_queue}
