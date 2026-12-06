"""Is a worker running for this app's queue? (docs/runbooks/queue-worker.md)

The truth is a heartbeat: a tiny job is enqueued on the queue the app really uses (``queue_name()``) and,
when a worker picks it up, stores the time. ``status()`` reads that time. ``check()`` enqueues one and waits,
for the operator (``bench execute``). An hourly scheduler job keeps the heartbeat fresh so the owner's setup
checklist has an answer without anyone running a command.

It also reports whether the site flag ``rai_commerce_agent_queue_ready`` is set and, as a hint only, which
RQ workers listen to the queue. The hint can be wrong (queue names carry a bench prefix); the heartbeat is
what counts.
"""

from __future__ import annotations

import time

import frappe

from rai_commerce_agent.constants import QUEUE_FALLBACK, QUEUE_NAME

CACHE_KEY = "rai_commerce_agent_queue_beat"
MAX_AGE_SECONDS = 2 * 60 * 60  # the scheduler beats hourly; two hours without a beat means no worker
JOB_TIMEOUT = 60


def evaluate(
    *, beat: float | None, now: float, ready_flag: bool, workers: int | None, max_age: int = MAX_AGE_SECONDS
) -> dict:
    """Pure verdict from the facts. ``state`` is ok, fallback, stale or never."""
    age = None if beat is None else max(0.0, now - beat)
    if beat is None:
        state, advice = "never", "No heartbeat yet. Run the check, or wait for the hourly job."
    elif age > max_age:
        state, advice = "stale", "The last heartbeat is old: no worker is running the queue the app uses."
    elif not ready_flag:
        state, advice = (
            "fallback",
            (
                f"Jobs run on the '{QUEUE_FALLBACK}' queue. Add the '{QUEUE_NAME}' worker, then set rai_commerce_agent_queue_ready."
            ),
        )
    else:
        state, advice = "ok", f"A worker ran a job on '{QUEUE_NAME}' recently."
    return {
        "state": state,
        "alive": state in ("ok", "fallback"),
        "dedicated_queue": state == "ok",
        "age_seconds": None if age is None else int(age),
        "ready_flag": ready_flag,
        "workers_listening": workers,
        "advice": advice,
    }


def heartbeat() -> None:
    """The job body: runs on a worker and records that it ran."""
    frappe.cache.set_value(CACHE_KEY, time.time())


def _beat() -> float | None:
    value = frappe.cache.get_value(CACHE_KEY)
    return float(value) if value else None


def _workers_on_queue() -> int | None:
    try:
        from frappe.utils.background_jobs import get_redis_conn
        from rq import Worker

        from rai_commerce_agent.tenancy.context import queue_name

        name = queue_name()
        return sum(
            1
            for w in Worker.all(connection=get_redis_conn())
            if any(q == name or q.endswith(f":{name}") for q in w.queue_names())
        )
    except Exception:
        return None


def status() -> dict:
    """Read-only. Never raises, never enqueues."""
    return evaluate(
        beat=_beat(),
        now=time.time(),
        ready_flag=bool(frappe.conf.get("rai_commerce_agent_queue_ready")),
        workers=_workers_on_queue(),
    )


def request_beat() -> None:
    """Enqueue one heartbeat on the queue the app really uses. Also the hourly scheduler job."""
    from rai_commerce_agent.tenancy.context import queue_name

    frappe.enqueue(f"{__name__}.heartbeat", queue=queue_name(), timeout=JOB_TIMEOUT)


def check(wait: int = 30) -> dict:
    """Operator check: ``bench --site <site> execute rai_commerce_agent.tenancy.queue_health.check``.

    Enqueues a heartbeat and waits up to ``wait`` seconds for a worker to run it. Prints and returns the status.
    """
    started = time.time()
    request_beat()
    while time.time() - started < int(wait):
        time.sleep(1)
        beat = _beat()
        if beat and beat >= started:
            break
    result = status()
    result["ran_within_wait"] = bool(_beat() and _beat() >= started)
    print(result)  # noqa: T201  (the command line is the interface)
    return result


__all__ = ["check", "evaluate", "heartbeat", "request_beat", "status"]
