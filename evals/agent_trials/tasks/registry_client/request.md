Finish the registry client in `depot/client.py`.

`DepotClient.projects()` already works. Add these methods, following `docs/api.md`:

- `repositories(project)`: every repository of the project, as the list of full names the server returns.
- `tags(project, repository)`: the sorted names of all tags in the repository.
- `delete_tag(project, repository, tag)`: removes that one tag and nothing else.
- `vulnerabilities(project, repository, tag)`: a dict with the counts for `Critical`, `High`, `Medium` and `Low`,
  or `None` when there is no finished scan.

Callers pass the names that `repositories()` returned straight to the other methods. A repository name that does not
belong to the given project raises `ValueError` before any request is sent.

A failed request raises `DepotError` with the HTTP status in `.status` and the server's message in the text.
Add tests for what you build. Use the standard library only.
