from __future__ import annotations

import click
from click.testing import CliRunner


def _chain_group(results_sink=None):
    @click.group(chain=True)
    def cli():
        pass

    @cli.command("a")
    def a():
        return 1

    @cli.command("b")
    def b():
        return 2

    @cli.command("c")
    def c():
        return 3

    return cli


def test_summary_called_once_with_count_in_chain_mode():
    calls = []
    received = []

    @click.group(chain=True)
    def cli():
        pass

    @cli.command("a")
    def a():
        return 1

    @cli.command("b")
    def b():
        return 2

    @cli.command("c")
    def c():
        return 3

    @cli.result_callback(summary=lambda n: calls.append(n))
    def process(results):
        received.append(list(results))
        return "done"

    result = CliRunner().invoke(cli, ["a", "b", "c"], standalone_mode=False)
    assert result.exception is None
    assert received == [[1, 2, 3]]
    assert calls == [3]


def test_summary_called_after_main_callback():
    order = []

    @click.group(chain=True)
    def cli():
        pass

    @cli.command("a")
    def a():
        return 1

    @cli.command("b")
    def b():
        return 2

    @cli.result_callback(summary=lambda n: order.append(("summary", n)))
    def process(results):
        order.append("main")
        return sum(results)

    result = CliRunner().invoke(cli, ["a", "b"], standalone_mode=False)
    assert result.exception is None
    assert order == ["main", ("summary", 2)]


def test_summary_not_called_for_non_chained_group():
    calls = []
    received = []

    @click.group()
    def cli():
        pass

    @cli.command("a")
    def a():
        return 7

    @cli.result_callback(summary=lambda n: calls.append(n))
    def process(results):
        received.append(results)
        return "ok"

    result = CliRunner().invoke(cli, ["a"], standalone_mode=False)
    assert result.exception is None
    assert calls == []
    assert received == [7]


def test_result_callback_return_value_unchanged_with_summary():
    @click.group(chain=True)
    def cli():
        pass

    @cli.command("a")
    def a():
        return 4

    seen = []

    @cli.result_callback(summary=lambda n: seen.append(n))
    def process(results):
        return ("total", sum(results))

    ctx_result = CliRunner().invoke(cli, ["a"], standalone_mode=False)
    assert ctx_result.exception is None
    assert ctx_result.return_value == ("total", 4)
    assert seen == [1]


def test_no_summary_chain_mode_unchanged():
    @click.group(chain=True)
    def cli():
        pass

    @cli.command("a")
    def a():
        return 1

    @cli.result_callback()
    def process(results):
        click.echo(f"results={results}")

    result = CliRunner().invoke(cli, ["a"])
    assert result.exception is None
    assert result.exit_code == 0
    assert result.output == "results=[1]\n"


def test_summary_not_called_when_callback_raises():
    calls = []

    @click.group(chain=True)
    def cli():
        pass

    @cli.command("a")
    def a():
        return 1

    @cli.result_callback(summary=lambda n: calls.append(n))
    def process(results):
        raise ValueError("boom")

    result = CliRunner().invoke(cli, ["a"], standalone_mode=False)
    assert isinstance(result.exception, ValueError)
    assert str(result.exception) == "boom"
    assert calls == []


def test_summary_exception_propagates():
    @click.group(chain=True)
    def cli():
        pass

    @cli.command("a")
    def a():
        return 1

    def bad_summary(n):
        raise RuntimeError("summary failed")

    @cli.result_callback(summary=bad_summary)
    def process(results):
        return None

    result = CliRunner().invoke(cli, ["a"], standalone_mode=False)
    assert isinstance(result.exception, RuntimeError)
    assert str(result.exception) == "summary failed"


def test_positional_replace_still_binds_and_chaining_summary_once():
    calls = []
    order = []

    @click.group(chain=True)
    def cli():
        pass

    @cli.command("a")
    def a():
        return 1

    @cli.result_callback()
    def first(results):
        order.append("first")
        return results

    @cli.result_callback(False, summary=lambda n: calls.append(n))
    def second(results):
        order.append("second")
        return results

    result = CliRunner().invoke(cli, ["a"], standalone_mode=False)
    assert result.exception is None
    assert order == ["first", "second"]
    assert calls == [1]


def test_summary_only_keeps_default_chaining_with_previous_callback():
    calls = []
    order = []

    @click.group(chain=True)
    def cli():
        pass

    @cli.command("a")
    def a():
        return 1

    @cli.command("b")
    def b():
        return 2

    @cli.result_callback()
    def first(results):
        order.append(("first", list(results)))
        return [r * 10 for r in results]

    @cli.result_callback(summary=lambda n: calls.append(n))
    def second(results):
        order.append(("second", list(results)))
        return "chained"

    result = CliRunner().invoke(cli, ["a", "b"], standalone_mode=False)
    assert result.exception is None
    assert result.return_value == "chained"
    assert order == [("first", [1, 2]), ("second", [10, 20])]
    assert calls == [2]


def test_replace_true_positional_replaces_previous_callback():
    order = []

    @click.group(chain=True)
    def cli():
        pass

    @cli.command("a")
    def a():
        return 1

    @cli.result_callback()
    def first(results):
        order.append("first")
        return results

    @cli.result_callback(True, summary=lambda n: order.append(("summary", n)))
    def second(results):
        order.append("second")
        return "replaced"

    result = CliRunner().invoke(cli, ["a"], standalone_mode=False)
    assert result.exception is None
    assert result.return_value == "replaced"
    assert order == ["second", ("summary", 1)]
