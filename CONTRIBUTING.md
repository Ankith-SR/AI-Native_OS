# Contributing

This project is early (v0) and intentionally narrow in scope. The goal right
now is a small, reliable, safe loop — not breadth of features.

## Philosophy

- **Safety boundary first.** `core/actions.py` and `core/executor.py` define
  what the LLM is allowed to do at all. Any change that widens this surface
  (new action types, looser path validation, expanded command allowlist)
  needs a clear justification, not just "it'd be useful."
- **Small, working increments over big redesigns.** If a change requires
  touching five files to add one capability, that's a signal to slow down,
  not push through.
- **No silent scope creep.** If you're adding something that wasn't in the
  original narrow plan (vector DB, multi-agent orchestration, desktop hooks),
  open an issue first to discuss before writing code.

## How to contribute

1. Open an issue describing the problem or improvement before submitting a PR,
   unless it's a trivial fix (typo, docs clarification).
2. Keep PRs focused — one capability or fix per PR.
3. If you're touching `core/actions.py` or `core/executor.py`, explain in the
   PR description exactly what new capability the LLM gains and why it's safe
   (e.g. "still confined to sandbox root," "still validated by allowlist").
4. Test manually against both a normal case and a misuse case (e.g. if adding
   a new filesystem action, test that sandbox escape attempts are still
   blocked).

## Setup for development

See README.md for setup. There's no formal test suite yet — testing for now
means running `main.py` and trying both expected and adversarial intents
against the LLM (ambiguous requests, requests to escape the sandbox, requests
for non-allowlisted commands) to confirm the safety boundary holds.

## Reporting issues

If you find a way to make the executor do something outside the sandbox root,
or get the LLM to bypass the action schema validation, please open an issue —
that's the most valuable kind of bug report for this project.