from __future__ import annotations

import pytest

import click
from click.exceptions import BadParameter


def test_step_accepts_on_grid_values_from_min():
    from click.types import IntRange

    rng = IntRange(min=1, step=5)
    assert rng.convert(1, None, None) == 1
    assert rng.convert(6, None, None) == 6
    assert rng.convert(11, None, None) == 11
    with pytest.raises(BadParameter):
        rng.convert(2, None, None)


def test_step_base_zero_when_min_none():
    from click.types import IntRange

    rng = IntRange(max=10, step=5)
    assert rng.convert(0, None, None) == 0
    assert rng.convert(-10, None, None) == -10
    with pytest.raises(BadParameter):
        rng.convert(3, None, None)


def test_step_message_exact_with_min():
    from click.types import IntRange

    with pytest.raises(BadParameter) as exc_info:
        IntRange(min=1, step=5).convert(2, None, None)
    assert exc_info.value.message == "2 is not a multiple of 5 from 1."


def test_step_message_exact_without_min():
    from click.types import IntRange

    with pytest.raises(BadParameter) as exc_info:
        IntRange(max=10, step=5).convert(3, None, None)
    assert exc_info.value.message == "3 is not a multiple of 5."


def test_step_invalid_construction_raises():
    from click.types import IntRange

    for bad in (0, -3, True, 2.5):
        with pytest.raises(ValueError, match="'step' must be a positive integer."):
            IntRange(step=bad)


def test_step_clamp_then_step_check():
    from click.types import IntRange

    rng = IntRange(min=0, max=10, step=2, clamp=True)
    assert rng.convert(11, None, None) == 10
    rng2 = IntRange(min=1, max=10, step=5, clamp=True)
    with pytest.raises(BadParameter):
        rng2.convert(20, None, None)


def test_step_open_bound_message_takes_precedence():
    from click.types import IntRange

    rng = IntRange(min=1, step=5, min_open=True)
    with pytest.raises(BadParameter) as exc_info:
        rng.convert(1, None, None)
    message = exc_info.value.message
    assert "multiple" not in message
    assert message == "1 is not in the range x>1."


def test_step_edge_cases_negative_and_max():
    from click.types import IntRange

    neg = IntRange(min=-5, step=3)
    assert neg.convert(-5, None, None) == -5
    assert neg.convert(-2, None, None) == -2
    assert neg.convert(1, None, None) == 1
    with pytest.raises(BadParameter):
        neg.convert(-4, None, None)

    big = IntRange(min=0, max=3, step=10)
    assert big.convert(0, None, None) == 0
    with pytest.raises(BadParameter):
        big.convert(1, None, None)

    edge = IntRange(min=0, max=7, step=5)
    with pytest.raises(BadParameter):
        edge.convert(7, None, None)

    ones = IntRange(min=0, max=5, step=1)
    assert [ones.convert(i, None, None) for i in range(6)] == [0, 1, 2, 3, 4, 5]


def test_step_string_input_converted_then_checked():
    from click.types import IntRange

    rng = IntRange(min=1, step=5)
    assert rng.convert("6", None, None) == 6
    with pytest.raises(BadParameter):
        rng.convert("2", None, None)


def test_step_info_dict_and_repr():
    from click.types import IntRange

    assert IntRange(min=1, max=10, step=5).to_info_dict()["step"] == 5
    assert IntRange().to_info_dict()["step"] is None
    assert repr(IntRange(min=1, max=10)) == "<IntRange 1<=x<=10>"


def test_step_failure_reported_through_cli(runner=None):
    from click.testing import CliRunner

    @click.command()
    @click.option("--n", type=click.IntRange(min=1, step=5))
    def cli(n):
        click.echo(str(n))

    result = CliRunner().invoke(cli, ["--n", "6"])
    assert result.exit_code == 0
    assert result.output == "6\n"

    result = CliRunner().invoke(cli, ["--n", "2"])
    assert result.exit_code == 2
    assert "2 is not a multiple of 5 from 1." in result.output
