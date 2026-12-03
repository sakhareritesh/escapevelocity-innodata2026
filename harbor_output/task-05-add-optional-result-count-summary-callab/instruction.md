# Add optional result-count summary callable to Group.result_callback

## Context

You are working in the `pallets/click` repository (python), checked out at commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` in `/app`. All existing tests pass at this commit. The test suite runs with `python -m pytest`.

The main code for this feature lives in `src/click/core.py` (`Group.result_callback`).

## Feature

Extend Group.result_callback with an optional keyword parameter `summary` (a callable taking one int). When the group is in chained mode (Group.chain is True) and the result callback is invoked with the list of subcommand results, the summary callable is invoked afterwards with the number of results (len of the results list), after the main result callback has returned. The result callback's return value is unchanged. For non-chained groups the summary is never invoked and behaviour is identical to today. The decorator continues to work as a decorator factory with its existing `replace` parameter.

## Public interface

Group.result_callback(self, replace: bool = False, summary: t.Callable[[int], t.Any] | None = None) -> t.Callable[[F], F]. New keyword parameter `summary`; no new exceptions or messages. Summary receives one positional int argument (the result count) and its return value is ignored.

## Requirements

- **[MUST] R1:** Group.result_callback accepts a new keyword-only parameter `summary: t.Callable[[int], t.Any] | None = None` in addition to `replace: bool = False`. Existing positional usage `result_callback(replace)` keeps working.
- **[MUST] R2:** When summary is provided and the group has chain=True, the summary callable is called exactly once per group invocation with a single int argument equal to the number of subcommand results (len of the list passed to the result callback).
- **[MUST] R3:** The summary callable is invoked after the main result callback has completed (including any chained previously registered callbacks). Its return value is ignored.
- **[MUST] R4:** The value returned by the result callback is unchanged by the presence of summary; the group's invoke returns the result callback's return value.
- **[MUST] R5:** For non-chained groups (chain=False), summary is never called and the result callback behaves exactly as before.
- **[MUST] R6:** If summary is None (default) no extra behaviour occurs.
- **[SHOULD] R7:** If the main result callback raises an exception, summary is not invoked.
- **[SHOULD] R8:** Existing decorator semantics (chaining with an existing callback when replace=False, replacement when replace=True) are preserved; summary is applied to the callback being registered by that decorator call.

## Acceptance criteria

- Group(chain=True) with a subcommand group returning values 1,2,3 and @cli.result_callback(summary=s) where s records its argument: after invocation, s was called exactly once with 3 and the result callback received [1,2,3].
- The summary is called after the main result callback: a shared list records 'main' then 'summary' order.
- Group(chain=False) with summary provided: summary is never called; the main callback still receives the single result.
- Group(chain=True) with summary=None: no error and output identical to current behaviour.
- Return value of cli.main(..., standalone_mode=False) (or invoke) equals the result callback's return value when summary is supplied.
- If the result callback raises, summary is not called and the exception propagates.
- Calling result_callback() with no arguments still returns a decorator that registers the function and returns it unchanged in identity-preserving form when no prior callback exists.
- result_callback(True) still positional-binds to replace.

## Edge cases

- Chained group with zero subcommands invoked: summary receives 0 only if the result callback is invoked; the test must confirm behaviour matches Group.invoke (result callback is invoked with empty list in chain mode).
- Summary raising an exception propagates to the caller.
- Multiple decorator applications with replace=False: summary is attached to the wrapper and called once per invocation, not once per chained callback.

## Constraints

- Modify only src/click/core.py; no new files.
- Keep Python 3.10+ compatible typing with `from __future__ import annotations`.
- Do not change Group.invoke signature or result semantics.
- Tests must be deterministic and use no network or TTY; pytest style.
- Use double quotes and 4-space indentation; no docstring style beyond the existing docstring update.
- Do not modify or delete existing tests; the existing test suite must keep passing.
- Hidden tests will exercise the public behaviour described above.
