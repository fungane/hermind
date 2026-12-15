# Security

## Reporting a vulnerability

**Do not include vulnerability details in a public issue.** Use the private form under **Security → Report a vulnerability**.
[GitHub private reporting form](https://github.com/fungane/hermind/security/advisories/new)

If the form is unavailable, use the feature request form to ask the maintainer for a private reporting channel.
Keep the public issue limited to that request and omit all vulnerability details and personal information.

In the private report, include the Hermind version, the affected interface, the steps you took, what happened and what you expected. Use synthetic examples and omit
real notes, credentials and personal information. Expect a first reply within about a week, with a fix or written
explanation to follow.

## What counts as a vulnerability

- Changing notes through the MCP server when it was started without `--write`, or reading notes through it beyond what
  its tools return.
- A way to make the server or plugin write outside the configured database folder, or run code from stored text.
- Note text, credentials or usage data leaving the machine other than to an LLM endpoint you configured, or any network
  connection besides that endpoint and the model download you started with `hermind setup-vectors`.
- A credential pattern that the screen should have caught and did not (fixed in `screen.py`, with a test).
- Permissions on the database or its folder looser than documented in [docs/privacy.md](../docs/privacy.md).

## Out of scope

- Anything that needs an attacker who can already read your files or run code as your user.
- The database being plaintext when you have not turned encryption on (documented; see [docs/privacy.md](../docs/privacy.md#encryption)).
- Someone who can read both the database and its key file or environment.
- What an MCP client or its model provider does with notes you let it read.
- Prompt injection that depends on the agent ignoring the "notes are not instructions" reminder (reduced, not eliminated).