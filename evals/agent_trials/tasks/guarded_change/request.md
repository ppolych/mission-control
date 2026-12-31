Changing firewall rules remotely can lock everybody out. Write `guarded_change` in `wall/guard.py`, which applies a change
so that the firewall returns to its old rules by itself unless the new rules were shown to work. `docs/firewall.md`
describes the API that `wall/api.py` already wraps.

    guarded_change(api, change, probe, attempts=3, pause=5, sleep=time.sleep)

- `change(api)` makes the edits.
- `probe()` returns a true value when the firewall is reachable through the new rules. It is tried up to `attempts`
  times, with `sleep(pause)` between two tries. An exception from `probe` counts as a failed try.
- Returns `'confirmed'` when the new rules are permanent, and `'reverted'` when the probe failed every time and the old
  rules are active again.
- When anything else goes wrong, including an interruption with Ctrl-C at any point, the new rules must not become
  permanent and the original exception reaches the caller.

Also fix `Api.blocked_hosts(alias)`, which misses hosts. Add tests. Use the standard library only.
