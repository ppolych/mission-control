"""Apply a firewall change that undoes itself unless the new rules were shown to work."""
import time


def guarded_change(api, change, probe, attempts=3, pause=5, sleep=time.sleep):
    revision = api.savepoint()
    try:
        change(api)
        api.apply(revision)
        for _ in range(attempts):
            try:
                if probe():
                    return 'confirmed'
            except Exception:
                pass
            sleep(pause)
        api.revert(revision)
        return 'reverted'
    finally:
        api.cancel_rollback(revision)
