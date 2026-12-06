from rai_commerce_agent.tenancy.queue_health import evaluate

NOW = 1_000_000.0


def verdict(**kw):
    base = {"beat": NOW - 60, "now": NOW, "ready_flag": True, "workers": 1}
    return evaluate(**{**base, **kw})


def test_recent_beat_and_flag_is_ok():
    v = verdict()
    assert (v["state"], v["alive"], v["dedicated_queue"], v["age_seconds"]) == ("ok", True, True, 60)


def test_recent_beat_without_flag_means_jobs_run_on_the_long_queue():
    v = verdict(ready_flag=False)
    assert (v["state"], v["alive"], v["dedicated_queue"]) == ("fallback", True, False)
    assert "rai_commerce_agent_queue_ready" in v["advice"]


def test_old_beat_is_stale_and_not_alive():
    v = verdict(beat=NOW - 3 * 3600)
    assert (v["state"], v["alive"]) == ("stale", False)


def test_no_beat_is_never_and_not_alive():
    v = verdict(beat=None)
    assert (v["state"], v["alive"], v["age_seconds"]) == ("never", False, None)


def test_worker_count_is_only_a_hint():
    assert verdict(workers=0)["state"] == "ok"
    assert verdict(workers=None)["workers_listening"] is None
