# Add optional step constraint to IntRange

## Context

You are working in the `pallets/click` repository (python), checked out at commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` in `/app`. All existing tests pass at this commit. The test suite runs with `python -m pytest`.

The main code for this feature lives in `src/click/types.py` (`IntRange`).

## Feature

Extend click.types.IntRange with an optional keyword parameter `step: int | None = None`. When step is given, a successfully range-checked integer value v is accepted only if (v - min) is an exact multiple of step, where min is the configured min. When min is None, the base is 0 (i.e. v must be a multiple of step). Values failing the step check raise a BadParameter via self.fail with a clear message. Existing min/max/min_open/max_open/clamp behaviour must be unchanged when step is None.

## Public interface

IntRange(min: int | None = None, max: int | None = None, min_open: bool = False, max_open: bool = False, clamp: bool = False, step: int | None = None). New keyword `step`. Raises ValueError("'step' must be a positive integer.") if step is not None and (not isinstance int, isinstance bool, or step < 1). Step failure: self.fail(_("{value} is not a multiple of {step} from {min}.")) when min is set; self.fail(_("{value} is not a multiple of {step}.")) when min is None. to_info_dict() gains key "step". Note: the error message uses the same self.fail mechanism as range errors, producing BadParameter."]

## Requirements

- **[MUST] R1:** IntRange.__init__ accepts a new optional keyword parameter `step: int | None = None`, added after the existing parameters without changing their positional order or defaults. Passing step=None preserves current behaviour exactly.
- **[MUST] R2:** step must be a positive integer (>= 1). Passing step=0, a negative step, or a non-int (including bool) raises ValueError with message "'step' must be a positive integer." at construction time.
- **[MUST] R3:** When step is set and min is set, a value v that passes range checks is valid only if (v - min) % step == 0. Example: IntRange(min=1, step=5) accepts 1, 6, 11 and rejects 2, 3, 0.
- **[MUST] R4:** When step is set and min is None, the step base is 0: valid values are integers v with v % step == 0 (for negative v too, using Python modulo semantics).
- **[MUST] R5:** When step is set and min_open is True and min is set, the base is still min; the value min itself is rejected by the existing open-bound check before the step check runs.
- **[MUST] R6:** A value failing only the step check fails via self.fail with message formatted as "{value} is not a multiple of {step} from {min}." when min is set, and "{value} is not a multiple of {step}." when min is None. The message is produced through gettext _() like the other messages in the module.
- **[MUST] R7:** Range-check failures (below min, above max, open bounds) keep their existing messages and precedence: range check runs first, then the step check.
- **[MUST] R8:** With clamp=True, the value is first clamped to [min, max] as today; if the clamped value does not satisfy the step constraint, the step check still fails (clamp does not round to the step grid). Clamping to a boundary that is itself on the step grid succeeds and returns the boundary.
- **[SHOULD] R9:** to_info_dict() includes the key "step" with the configured step value (or None) in addition to existing keys; existing keys and values are unchanged.
- **[SHOULD] R10:** __repr__ includes step when it is set, in the form "IntRange(min=1, max=10, step=5)" with only the parameters that were set appearing; when step is None the repr is identical to today's output.
- **[COULD] R11:** The class docstring gains a paragraph describing step and a `.. versionchanged::` note for the new version (use the next minor version of the project).

## Acceptance criteria

- IntRange(min=1, step=5).convert(6, None, None) returns 6; convert(2, ...) fails with BadParameter.
- IntRange(max=10, step=5).convert(0, None, None) returns 0 (base 0); convert(3, ...) fails with BadParameter.
- IntRange(min=0, max=10, step=2, clamp=True).convert(11, ...) returns 10 (on grid); IntRange(min=1, max=10, step=5, clamp=True).convert(20, ...) fails since clamped 10 is not 1 mod 5.
- Failing step check message for IntRange(min=1, step=5) with value 2 is exactly "2 is not a multiple of 5 from 1."
- IntRange(step=0) and IntRange(step=-3) raise ValueError with "'step' must be a positive integer."
- IntRange(step=True) raises ValueError.
- IntRange(min=1, step=5, min_open=True).convert(1, ...) fails with the existing open-bound message, not the step message.
- IntRange(min=1, max=10).convert(...) behaves identically to before (existing tests in tests/test_types.py pass unmodified).
- IntRange(min=1, max=10, step=5).to_info_dict()['step'] == 5 and IntRange().to_info_dict()['step'] is None.
- repr(IntRange(min=1, max=10)) is unchanged from current output.

## Edge cases

- Negative values with min None: -10 with step 5 is valid, -3 is invalid.
- Negative min: IntRange(min=-5, step=3) accepts -5, -2, 1; rejects -4.
- Step larger than the range: IntRange(min=0, max=3, step=10) accepts only 0.
- Value equal to max that is off-grid: IntRange(min=0, max=7, step=5) rejects 7.
- Non-int input is handled by existing int conversion before the step check.
- step=1 is valid and accepts every integer in range.
- Float-like input such as '5' string converts via existing path, then step check applies.

## Constraints

- Do not change the behaviour of IntRange when step is None.
- Do not modify FloatRange or _NumberRangeBase public behaviour.
- Use double-quoted strings, snake_case, type annotations, absolute imports, 4-space indentation.
- No network or TTY in tests; tests use pytest and CliRunner or direct convert calls.
- Do not add new dependencies.
- Do not delete existing tests. All existing tests must keep passing, except expectations this feature deliberately changes in `tests/test_info_dict.py`; the hidden test suite contains the updated versions of those tests.
- Hidden tests will exercise the public behaviour described above.
