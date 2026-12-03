from __future__ import annotations

import enum

import pytest

import click
from click.exceptions import BadParameter


def test_choice_allow_prefix_default_false_and_stored():
    from click.types import Choice

    choice = Choice(["apple", "banana"])
    assert choice.allow_prefix is False
    assert Choice(["x"], allow_prefix=True).allow_prefix is True


def test_choice_allow_prefix_keyword_only():
    from click.types import Choice

    with pytest.raises(TypeError):
        Choice(["apple"], True, True)  # type: ignore[misc]


def test_choice_default_rejects_prefix():
    from click.types import Choice

    with pytest.raises(BadParameter) as exc:
        Choice(["apple", "banana"]).convert("app", None, None)
    assert "'app' is not one of 'apple', 'banana'." in exc.value.message


def test_choice_prefix_unique_match_returns_choice():
    from click.types import Choice

    assert Choice(["apple", "banana"], allow_prefix=True).convert(
        "app", None, None
    ) == "apple"
    assert Choice(["apple", "banana"], allow_prefix=True).convert(
        "ban", None, None
    ) == "banana"


def test_choice_prefix_ambiguous_raises_with_matches_in_order():
    from click.types import Choice

    choice = Choice(["apple", "apricot", "banana"], allow_prefix=True)
    with pytest.raises(BadParameter) as exc:
        choice.convert("ap", None, None)
    assert exc.value.message == (
        "Ambiguous choice: 'ap' matches apple, apricot."
    )


def test_choice_exact_match_wins_over_prefix():
    from click.types import Choice

    assert Choice(["a", "ab"], allow_prefix=True).convert("a", None, None) == "a"
    assert Choice(["a", "ab"], allow_prefix=True).convert("ab", None, None) == "ab"


def test_choice_prefix_case_sensitivity():
    from click.types import Choice

    insensitive = Choice(["Apple"], allow_prefix=True, case_sensitive=False)
    assert insensitive.convert("APP", None, None) == "Apple"

    sensitive = Choice(["Apple"], allow_prefix=True, case_sensitive=True)
    with pytest.raises(BadParameter):
        sensitive.convert("APP", None, None)


def test_choice_prefix_empty_string_fails():
    from click.types import Choice

    with pytest.raises(BadParameter):
        Choice(["apple"], allow_prefix=True).convert("", None, None)


def test_choice_prefix_duplicate_original_counts_once():
    from click.types import Choice

    choice = Choice(["apple", "apple", "banana"], allow_prefix=True)
    assert choice.convert("app", None, None) == "apple"


def test_choice_prefix_enum_members_use_str_for_display():
    from click.types import Choice

    class Color(enum.Enum):
        RED = "red"
        REDDISH = "reddish"

        def __str__(self) -> str:
            return self.value

    # Enum members are normalized by name; use case-insensitive matching.
    choice = Choice(list(Color), allow_prefix=True, case_sensitive=False)
    assert choice.convert("redd", None, None) is Color.REDDISH
    with pytest.raises(BadParameter) as exc:
        choice.convert("re", None, None)
    assert exc.value.message == "Ambiguous choice: 're' matches red, reddish."


def test_choice_info_dict_includes_allow_prefix():
    from click.types import Choice

    assert Choice(["x"], allow_prefix=True).to_info_dict()["allow_prefix"] is True
    assert Choice(["x"]).to_info_dict()["allow_prefix"] is False


def test_choice_prefix_through_cli():
    @click.command()
    @click.option("--fruit", type=click.Choice(["apple", "banana"], allow_prefix=True))
    def cli(fruit):
        click.echo(fruit)

    from click.testing import CliRunner

    result = CliRunner().invoke(cli, ["--fruit", "ban"])
    assert result.exit_code == 0
    assert result.output == "banana\n"

    result = CliRunner().invoke(cli, ["--fruit", "x"])
    assert result.exit_code == 2
    assert "Invalid value for '--fruit'" in result.output
