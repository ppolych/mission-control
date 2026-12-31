# Rules for RealmAdmin

## Realms

`RealmAdmin` works only on the realms in its allowlist, on reads and on writes. Names are compared exactly, including
upper and lower case. An empty allowlist allows nothing. The realm `master` controls the whole server: it is refused even
when it is in the allowlist, unless `allow_master=True`. `realms()` returns only the realms that the other methods would
accept.

## Identifiers

An identifier is one path segment. It may contain any character that the server allows, such as spaces, `:`, `/`, `?`,
`#`, `%` or non-ASCII letters, and must reach the server as exactly that identifier. An empty identifier, `.` and `..`
are refused: servers and proxies resolve them to another resource, also when they are percent-encoded.

## Tokens

`POST /realms/master/protocol/openid-connect/token` with the form fields `grant_type=client_credentials`, `client_id` and
`client_secret` answers `{"access_token": "...", "expires_in": 60}`. A token is used until 10 seconds before it expires.
If the server answers 401 to a request that carried a token, the client gets one new token and repeats the request once.

## Endpoints

| Method and path | Purpose |
| --- | --- |
| `GET /admin/realms` | all realms, each with a `realm` field |
| `GET /admin/realms/{realm}/users/{id}` | one user |
| `DELETE /admin/realms/{realm}/users/{id}` | removes a user |
| `DELETE /admin/realms/{realm}/groups/{id}` | removes a group |
| `PUT /admin/realms/{realm}/users/{id}/reset-password` | JSON body `{"type": "password", "value": "...", "temporary": false}` |
| `DELETE /admin/realms/{realm}` | removes the whole realm |

## Errors

`AdminError` has the HTTP status in `.status`. Servers repeat request data in error pages, so neither the client secret,
a token nor a password may appear in the text of an exception.
