# Allow unique-prefix matching in Choice.convert with opt-in flag

## Context

You are working in the `pallets/click` repository (python), checked out at commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` in `/app`. All existing tests pass at this commit. The test suite runs with `python -m pytest`.

The main code for this feature lives in `src/click/types.py` (`Choice.convert`).

## Feature

Add an opt-in keyword argument to Choice so that, when enabled, Choice.convert accepts a value that is a prefix of exactly one choice (after the same normalization used for exact matching) and returns that choice. If a prefix matches more than one choice, conversion fails with a BadParameter-style error naming the ambiguity. Exact matches always take priority. With the flag left at its default, behaviour is unchanged: only exact matches succeed.

## Public interface

Choice(choices: cabc.Sequence[_ValueT_co], case_sensitive: bool = True, *, allow_prefix: bool = False). Attribute: Choice.allow_prefix: bool. ChoiceInfoDict gains key 'allow_prefix': bool. Ambiguity error message (via self.fail, gettext): 'Ambiguous choice: {value!r} matches {choices}.' where choices = ', '.join(str(c) for c in matches) in declaration order. Invalid-choice message unchanged (from get_invalid_choice_message).

## Requirements

- **[MUST] R1:** Choice.__init__ accepts a new keyword-only parameter `allow_prefix: bool = False` and stores it as `self.allow_prefix`. Existing positional and keyword arguments keep their meaning.
- **[SHOULD] R2:** Choice.to_info_dict includes the key `allow_prefix` with the stored boolean value.
- **[MUST] R3:** With allow_prefix=False (default), Choice.convert behaves exactly as before: exact normalized match returns the original choice; anything else fails with the existing invalid-choice message.
- **[MUST] R4:** With allow_prefix=True, if the normalized value equals a normalized choice exactly, that choice is returned (exact match wins even if it is also a prefix of other choices).
- **[MUST] R5:** With allow_prefix=True and no exact match, if the normalized value is a non-empty prefix of exactly one normalized choice, the original choice for that match is returned.
- **[MUST] R6:** With allow_prefix=True and no exact match, if the normalized value is a prefix of two or more normalized choices, conversion calls self.fail with a message stating the value is ambiguous and listing the matching choices, using gettext _() and the format 'Ambiguous choice: {value!r} matches {choices}.' where choices is a comma-separated list of the matching original choices in declaration order, each formatted with str().
- **[SHOULD] R7:** With allow_prefix=True, an empty string value matches no prefix (empty string is not a prefix match) and fails with the existing invalid-choice message unless an exact match exists.
- **[MUST] R8:** Prefix matching respects case_sensitive: normalization via normalize_choice is applied to both the input and the choices before comparing prefixes.
- **[MUST] R9:** Ambiguity and no-match errors are raised through self.fail with param and ctx passed through, producing click.BadParameter subclasses as other choice errors do.
- **[COULD] R10:** shell_complete behaviour is unchanged by this feature.

## Acceptance criteria

- Choice(['apple','banana']).convert('app', None, None) raises BadParameter with the invalid-choice message (default allow_prefix=False).
- Choice(['apple','banana'], allow_prefix=True).convert('app', None, None) returns 'apple'.
- Choice(['apple','apricot'], allow_prefix=True).convert('ap', None, None) raises BadParameter whose message contains 'Ambiguous choice' and both 'apple' and 'apricot'.
- Choice(['a','ab'], allow_prefix=True).convert('a', None, None) returns 'a' (exact match wins).
- Choice(['Apple'], allow_prefix=True, case_sensitive=False).convert('APP', None, None) returns 'Apple'.
- Choice(['Apple'], allow_prefix=True, case_sensitive=True).convert('APP', None, None) raises BadParameter.
- Choice(['apple'], allow_prefix=True).convert('', None, None) raises BadParameter.
- Choice(['x'], allow_prefix=True).to_info_dict()['allow_prefix'] is True.
- Choice(['apple']).convert('apple', None, None) still returns 'apple' with no change to existing tests.

## Edge cases

- Value equal to one choice and prefix of another: exact match returned.
- Empty string input with allow_prefix=True: no prefix match, fails.
- Case-insensitive normalization applied before prefix comparison.
- Non-string choices (e.g. enum members): prefix is compared on normalized string form produced by normalize_choice; choices are displayed with str() in the ambiguity message.
- Duplicate normalized choices: treated as multiple matches only if they are distinct original choices; identical original choices count once.

## Constraints

- Do not change default behaviour of Choice when allow_prefix is not passed.
- Do not change the signature of convert or get_invalid_choice_message.
- Do not use network or TTY in tests.
- Keep the ParamType.convert contract: return an original choice object, fail via self.fail.
- Python version support as the existing project (no new dependencies).
- Do not delete existing tests. All existing tests must keep passing, except expectations this feature deliberately changes in `tests/test_info_dict.py`; the hidden test suite contains the updated versions of those tests.
- Hidden tests will exercise the public behaviour described above.
