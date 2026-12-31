# Depot API v2

Base path: `/api/v2.0`. Authentication: HTTP Basic on every request.

## Lists

Every list endpoint is paged with `page` (from 1) and `page_size` (default 10, maximum 100; a larger value is a 422).
When more results exist, the response has a `Link` header with a `rel="next"` entry, whose target is a path relative to
the server root. `X-Total-Count` is present only for administrators.

## Endpoints

| Method and path | Result |
| --- | --- |
| `GET /projects` | projects |
| `GET /projects/{project}/repositories` | repositories |
| `GET /projects/{project}/repositories/{repository}/artifacts` | artifacts, tags only with `with_tag=true` |
| `GET /projects/{project}/repositories/{repository}/artifacts/{reference}` | one artifact, by tag or digest |
| `DELETE /projects/{project}/repositories/{repository}/artifacts/{reference}` | removes the artifact and all its tags |
| `DELETE /projects/{project}/repositories/{repository}/artifacts/{reference}/tags/{tag}` | removes one tag |

`{repository}` is the repository's name inside the project. The `name` field of a repository is its full name, which
starts with the project name and a slash.

A repository name may contain slashes. The gateway decodes a path once before it routes, so a slash inside
`{repository}` has to be encoded twice, as `%252F`.

## Artifacts

`tags` is `null` when an artifact has no tag. An artifact can have several tags.

`scan_overview` is present only with `with_scan_overview=true`. It maps the report's MIME type to a report. The MIME type
depends on the scanner's version. `scan_status` is `Pending`, `Running`, `Success`, `Error` or `Stopped`; only `Success`
is a finished scan. `summary.summary` counts vulnerabilities by severity and leaves out severities with no
vulnerability. An image that was never scanned has no `scan_overview`.

## Errors

A failed request answers with `{"errors": [{"code": "NOT_FOUND", "message": "..."}]}`. A gateway in front of the server
may answer with HTML instead.
