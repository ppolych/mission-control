"""Apply a firewall change that undoes itself unless the new rules were shown to work."""
import time


def reachable(probe, attempts, pause, sleep):
    for number in range(attempts):
        if number:
            sleep(pause)
        try:
            if probe():
                return True
        except Exception:
            pass
    return False


def guarded_change(api, change, probe, attempts=3, pause=5, sleep=time.sleep):
    revision = api.savepoint()
    try:
        change(api)
        api.apply(revision)
        confirmed = reachable(probe, attempts, pause, sleep)
        if confirmed:
            api.cancel_rollback(revision)
            return 'confirmed'
    except BaseException:
        try:
            api.revert(revision)
        except Exception:
            pass  # the timer still restores the old rules; the caller needs the original error
        raise
    api.revert(revision)
    return 'reverted'
