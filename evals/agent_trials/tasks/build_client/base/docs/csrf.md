# CSRF protection

Requests with the methods GET and HEAD never need a crumb. Every other method does, for users who sign in with a password.
A user who signs in with an API token is exempt, and such clients must not ask for a crumb.

`GET /crumbIssuer/api/json` answers `{"crumbRequestField": "Build-Crumb", "crumb": "..."}`. The header's name comes from
`crumbRequestField`: administrators can change it.

A crumb is valid only within the web session it was issued in. The server sends the session as a cookie with the crumb,
and a request must carry both. A crumb can be used for any number of requests until its session ends. Issuing one is
expensive, so clients keep it.

When a crumb is missing or no longer valid, the server answers 403 with the header `X-Buildbox-Error: invalid-crumb` and
has not acted on the request. The client gets a new crumb and sends the same request again, once. Any other 403 means
the user lacks permission: repeating it is pointless and is logged as an attack.

A server with CSRF protection turned off answers 404 for the crumb issuer. Requests then need no crumb.
