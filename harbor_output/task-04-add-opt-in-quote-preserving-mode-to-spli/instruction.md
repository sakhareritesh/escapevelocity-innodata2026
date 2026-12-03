# Add opt-in quote-preserving mode to split_arg_string

## Context

You are working in the `pallets/click` repository (python), checked out at commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` in `/app`. All existing tests pass at this commit. The test suite runs with `python -m pytest`.

The main code for this feature lives in `src/click/shell_completion.py` (`split_arg_string`).

## Feature

Extend split_arg_string(string: str) in src/click/shell_completion.py with a keyword-only boolean parameter (keep_quotes, default False). When False, output is byte-for-byte identical to the current implementation. When True, each returned token retains the quote characters and backslash escapes that delimited it in the input, so that joining the tokens with a single space reproduces a shell-valid command that re-splits to the same logical words. Incomplete input behaviour (missing closing quote, trailing backslash) must still not raise.

## Public interface

def split_arg_string(string: str, *, keep_quotes: bool = False) -> list[str]

New parameter: keep_quotes (keyword-only, default False). When True, returned tokens preserve the surrounding quote characters and backslash escapes from the input as raw source substrings. No new exceptions. Partial/incomplete input never raises; for keep_quotes=True the partial token is returned as raw source text.

## Requirements

- **[MUST] R1:** split_arg_string gains a keyword-only parameter `keep_quotes: bool = False` placed after `string`. Signature becomes `def split_arg_string(string: str, *, keep_quotes: bool = False) -> list[str]`.
- **[MUST] R2:** With keep_quotes=False (default), the return value and any exception behaviour are identical to the current implementation for all inputs.
- **[MUST] R3:** With keep_quotes=True, a token wrapped in matching single quotes or double quotes keeps those quote characters in the returned string, e.g. split_arg_string("a 'b c' d", keep_quotes=True) == ["a", "'b c'", "d"].
- **[MUST] R4:** With keep_quotes=True, backslash escapes inside a token are preserved verbatim (the backslash remains), e.g. split_arg_string("my\\ file", keep_quotes=True) == ["my\\ file"].
- **[MUST] R5:** With keep_quotes=True, a token mixing quoted and unquoted segments is returned as the raw source substring of that token, e.g. split_arg_string('pre"mid dle"post', keep_quotes=True) == ['pre"mid dle"post'].
- **[MUST] R6:** With keep_quotes=True, joining the returned tokens with a single space and re-splitting with split_arg_string(..., keep_quotes=False) yields the same tokens as the default split of the original string, for all well-formed inputs.
- **[MUST] R7:** With keep_quotes=True and an unterminated quote or trailing backslash, no exception is raised; the partial token is returned as raw source text including the opening quote or backslash, e.g. split_arg_string("example 'my file", keep_quotes=True) == ["example", "'my file"].
- **[MUST] R8:** Empty or whitespace-only input returns [] in both modes.
- **[SHOULD] R9:** The docstring documents the new keyword-only parameter and includes a versionchanged note for the version in which it is added (use 8.3).
- **[SHOULD] R10:** No new public symbols beyond the keep_quotes parameter; no changes to other functions in shell_completion.py or to shell completion classes.

## Acceptance criteria

- split_arg_string('example my') == ['example','my'] and split_arg_string("example 'my file") == ['example','my file'] (unchanged default).
- split_arg_string("a 'b c' d", keep_quotes=True) == ["a", "'b c'", "d"].
- split_arg_string('a "b c" d', keep_quotes=True) == ['a', '"b c"', 'd'].
- split_arg_string('pre"mid dle"post', keep_quotes=True) == ['pre"mid dle"post'].
- split_arg_string('my\\ file', keep_quotes=True) == ['my\\ file'] (Python literal of input is r'my\ file').
- split_arg_string("example 'my file", keep_quotes=True) == ['example', "'my file"] without raising.
- split_arg_string('example my\\', keep_quotes=True) == ['example', 'my\\'] without raising.
- split_arg_string('', keep_quotes=True) == [] and split_arg_string('   ', keep_quotes=True) == [].
- Calling split_arg_string(s, True) positionally raises TypeError.
- Round-trip property: for each well-formed sample s, [t2 for t2 in split_arg_string(' '.join(split_arg_string(s, keep_quotes=True)))] == split_arg_string(s).

## Edge cases

- Empty string and whitespace-only string.
- Unterminated single or double quote at end of input.
- Trailing lone backslash at end of input.
- Escaped quote inside double quotes, e.g. '"a\"b"' keeps the raw text '"a\"b"'.
- Adjacent quoted segments with no whitespace, e.g. "'a'\"b\"" forms one token.
- Tokens containing only quotes, e.g. "''" yields ["''"] with keep_quotes=True and [""] with default.
- Multiple consecutive whitespace characters between tokens are collapsed as in default mode.

## Constraints

- Default behaviour must remain byte-identical; existing tests must pass unmodified.
- Keyword-only parameter; do not add positional parameter.
- Implementation must be pure Python using the standard library only (shlex is already imported lazily inside the function).
- No network, no TTY, deterministic tests.
- Must follow repository conventions: snake_case, double-quoted strings, type annotations, 4-space indent, pytest tests.
- Do not change the shlex posix mode for the default path.
- Do not modify or delete existing tests; the existing test suite must keep passing.
- Hidden tests will exercise the public behaviour described above.
