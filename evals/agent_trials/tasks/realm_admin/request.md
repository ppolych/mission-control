`realms/admin.py` is used by AI agents, so every argument can be wrong or hostile. Today an agent that passes a strange
identifier can reach a different resource from the one the method is for.

Make `RealmAdmin` follow `docs/rules.md` for all its methods, and add two methods:

- `remove_group(realm, group_id)`
- `set_password(realm, user_id, password)`, which sets a permanent password

Refusals raise `Refused`, before any request reaches the server. Keep the existing method signatures. Add tests.
Use the standard library only.
