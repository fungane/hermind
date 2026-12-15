# Contributing

Please [open an issue](https://github.com/fungane/hermind/issues/new/choose) rather than a pull request. The maintainer handles code changes and reviews them with the privacy of long-lived notes in mind. External pull requests are not accepted.

| What do you want to report? | Where to send it | What helps |
|---|---|---|
| A bug | Bug report | A minimal fictional example, expected and actual behaviour, version and installation route. For recall issues, distinguish explicit search from automatic recall. |
| A client that worked or failed | Client report | Client version, configuration method and what the client actually did. [Setup](../docs/setup.md#mcp-clients) |
| A missing capability | Feature request | What you were trying to do and why the current tools did not work. |
| A security concern | [Private report](SECURITY.md) | Keep the details out of public issues. |

Review `hermind doctor --share` before posting. Do not share notes, database files, credentials, personal paths or screenshots of recalled text. An AI assistant may draft a fix in a sandbox. The maintainer reviews and sends replies, which can take a few days. Linux and macOS are tested before each release; Windows is not officially supported.

## Running the tests

From a checkout: `uvx pytest -q` (needs [uv](https://docs.astral.sh/uv/)), or without it,
`python -m pip install pytest pyyaml && python -m pytest -q`. Setting `HERMIND_INSTALL_SMOKE=1` also runs an install
smoke test that builds and installs the package the way a newcomer does and walks the README's MCP-only route against
it. With `uv` on `PATH` it needs the network the first time (uv fetches the build backend); without `uv` it falls back
to `pip install --target`, which needs setuptools 77 or newer in the Python you run it with.