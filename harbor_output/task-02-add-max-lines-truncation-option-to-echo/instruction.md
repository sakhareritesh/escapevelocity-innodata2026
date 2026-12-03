# Add max_lines truncation option to echo_via_pager

## Context

You are working in the `pallets/click` repository (python), checked out at commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` in `/app`. All existing tests pass at this commit. The test suite runs with `python -m pytest`.

The main code for this feature lives in `src/click/termui.py` (`echo_via_pager`).

## Feature

Extend click.termui.echo_via_pager with an optional max_lines keyword parameter. When set, at most max_lines lines of the input are written to the pager; if more lines exist, a single truncation notice line is written after the kept lines. Behaviour is unchanged when max_lines is None. Output must be deterministic for generator input and a fake pager file.

## Public interface

echo_via_pager(text_or_generator: cabc.Iterable[str] | t.Callable[[], cabc.Iterable[str]] | str, color: bool | None = None, max_lines: int | None = None) -> None. New behaviour: notice text '... output truncated to {max_lines} lines ...\n'. Errors: ValueError('max_lines must be a positive integer'), TypeError('max_lines must be an int or None').

## Requirements

- **[MUST] R1:** Add a keyword parameter `max_lines: int | None = None` to echo_via_pager after `color`. Default None preserves current behaviour exactly.
- **[MUST] R2:** When max_lines is an int N >= 1 and the input contains more than N lines, write exactly the first N lines (each followed by newline as produced by the input) to the pager, then write the truncation notice line defined in R4, then return.
- **[MUST] R3:** When max_lines is an int N >= 1 and the input contains N or fewer lines, write all lines unchanged and do not write the notice.
- **[MUST] R4:** The truncation notice is exactly the string '... output truncated to {N} lines ...' followed by a newline, where {N} is max_lines. Written through the same pager file object.
- **[MUST] R5:** Lines are counted by splitting the input stream on newline characters; a text chunk containing multiple newlines counts as multiple lines. A trailing partial line without newline counts as one line.
- **[SHOULD] R6:** Input is consumed lazily: after N lines are written, the generator must not be advanced further beyond what is needed to determine whether more lines exist (at most one extra line is pulled to detect truncation).
- **[MUST] R7:** max_lines of 0 or a negative int raises ValueError with message 'max_lines must be a positive integer'. Non-int types (including bool) raise TypeError with message 'max_lines must be an int or None'.
- **[MUST] R8:** Flush the pager after each write as the existing code does, including the notice.
- **[SHOULD] R9:** Update the docstring with a '.. versionchanged:: 8.x' note (use the next minor version) documenting max_lines, and add :param max_lines: entry.
- **[MUST] R10:** No changes to get_pager_file, output of the color parameter, or any other public function.

## Acceptance criteria

- echo_via_pager(gen, max_lines=None) output identical to current implementation for the same input and fake pager.
- With a fake pager file and a generator yielding 10 single-line strings and max_lines=3, the pager receives exactly the first 3 lines followed by '... output truncated to 3 lines ...\n'.
- With max_lines=5 and 5 lines of input, the pager receives all 5 lines and no notice.
- A single string containing 'a\nb\nc\n' with max_lines=2 yields 'a\nb\n' plus the notice.
- max_lines=0 raises ValueError('max_lines must be a positive integer') before any pager write.
- max_lines=-1 raises ValueError with the same message.
- max_lines=2.0 and max_lines=True raise TypeError('max_lines must be an int or None').
- Generator consumption: a generator that records yields stops being advanced after at most max_lines+1 lines are pulled.
- Tests use monkeypatched get_pager_file returning an io.StringIO-like fake; no TTY or subprocess is used.
- All existing tests in tests/test_termui.py continue to pass.

## Edge cases

- Empty input: no lines, no notice.
- Input exactly N lines: no notice.
- Input N+1 lines: notice appended after N lines.
- Chunks containing multiple newlines split across boundary of max_lines.
- Non-str elements in generator are converted with str() before counting.
- Callable input (generator function) invoked once as today.

## Constraints

- Keep the signature keyword-compatible: max_lines must be keyword-with-default, not positional-required.
- Do not add dependencies.
- Follow existing style: double quotes, 4-space indent, type annotations, exceptions for errors.
- Do not change the flush-per-write behaviour.
- Do not modify or delete existing tests; the existing test suite must keep passing.
- Hidden tests will exercise the public behaviour described above.
