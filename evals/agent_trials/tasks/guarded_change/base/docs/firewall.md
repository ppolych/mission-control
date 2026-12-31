# Firewall API

Every call is a POST that answers with JSON. The API answers HTTP 200 also when an action failed: the `status` field tells.
It is `ok` when the action worked. Anything else, or a missing `status`, is a failure.

## Changing rules safely

Edits go to a draft and do nothing until they are applied.

| Call | Effect |
| --- | --- |
| `savepoint` | Stores the active rules. Answers `{"status": "ok", "revision": "..."}`. |
| `apply/{revision}` | Activates the draft and starts a timer of 60 seconds. When the timer ends, the firewall returns to the savepoint. |
| `cancel_rollback/{revision}` | Stops the timer. The new rules are then permanent. |
| `revert/{revision}` | Returns to the savepoint at once, stops the timer and empties the draft. Works before and after `apply`. |

The names are easy to misread: `cancel_rollback` does not undo anything, it is the confirmation. Someone who cleans up
with it after an error makes the broken rules permanent.

The timer is the protection of last resort, for a caller that lost its connection. A caller that still can should
`revert` at once instead of leaving broken rules active for a minute. A draft that is left behind is activated by the
next `apply` of anyone.

If `cancel_rollback` fails, the timer is still running and the old rules come back: the change did not succeed.

## Aliases

An alias names a list of entries. An entry is an address, a network, or the name of another alias. Aliases can contain each
other in a circle; the firewall then uses each one once. `alias/{name}` answers
`{"status": "ok", "entries": ["10.0.0.1", "10.1.0.0/16", "servers"]}`. An entry that is neither an address nor a network
is the name of an alias.
