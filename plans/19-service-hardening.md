# Plan 19: Service hardening

**Status:** Planned

**Depends on:** nothing open. These are the leftovers of the completed Acervo integration (the old
Plan 07, now in Git history), whose host side is built in the Acervo repository.

## Outcome

Close three small gaps the integration surfaced, all on this side of the HTTP contract and none
needing the network, models, or the owner.

## Work

1. **`channels add` can start a language.** Today `ChannelRepository._path`
   (`src/speech_retrieval/channels.py`) raises `ChannelNotFoundError` when `<language>.json` does not
   exist, and the loader rejects a catalogue with no sections. So a host can manage channels only
   for languages the packaged seed covers. When the file is missing, `add` should create a valid
   catalogue holding one section (for example `id: "added"`, `name: "Added channels"`) with the new
   channel in it, using an atomic write like the existing mutations. It should not create a file for
   an invalid language tag. Cover the Python, CLI and HTTP paths. If a response shape changes,
   regenerate `docs/openapi-v1.json`, and note the change in the release notes.
2. **SIGTERM shutdown is tested.** `tests/test_serve_subprocess.py` asserts a clean exit on SIGINT
   only. Docker and systemd send SIGTERM. Add the same assertion for SIGTERM (parametrize the
   existing test), and fix `serve` if it does not exit cleanly.
3. **A cross-package compatibility check.** Something should fail when the TypeScript client and the
   HTTP contract drift apart. The smallest version: a Vitest test in `packages/react` that loads
   `docs/openapi-v1.json` and checks that the paths and the required response fields the client
   reads (`search`, `clips/{segment_id}`) exist with the expected types. A test that starts a real
   `serve` from Node is not wanted.

## Verification

`uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy`, and
`npm test` plus `npm run verify:pack` in `packages/react`.

## Non-goals

A general catalogue editor, renaming or deleting languages, and signal handling beyond a clean exit.
