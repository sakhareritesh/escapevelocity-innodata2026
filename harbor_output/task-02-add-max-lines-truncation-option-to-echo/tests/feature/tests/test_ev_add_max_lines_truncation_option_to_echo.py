import io

import pytest


class _FakePager(io.StringIO):
    def __init__(self):
        super().__init__()
        self.flush_count = 0

    def flush(self):
        self.flush_count += 1
        super().flush()


def _install_fake_pager(monkeypatch):
    import contextlib

    import click.termui

    holder = {}

    @contextlib.contextmanager
    def fake_get_pager_file(color=None):
        pager = _FakePager()
        holder["pager"] = pager
        yield pager

    monkeypatch.setattr(click.termui, "get_pager_file", fake_get_pager_file)
    return holder


def test_max_lines_truncates_generator(monkeypatch):
    from click.termui import echo_via_pager

    holder = _install_fake_pager(monkeypatch)
    gen = (f"line{i}\n" for i in range(10))
    echo_via_pager(gen, max_lines=3)
    assert holder["pager"].getvalue() == (
        "line0\nline1\nline2\n... output truncated to 3 lines ...\n"
    )


def test_max_lines_no_notice_when_within_limit(monkeypatch):
    from click.termui import echo_via_pager

    holder = _install_fake_pager(monkeypatch)
    echo_via_pager([f"l{i}\n" for i in range(5)], max_lines=5)
    assert holder["pager"].getvalue() == "l0\nl1\nl2\nl3\nl4\n"


def test_max_lines_splits_multiline_chunk(monkeypatch):
    from click.termui import echo_via_pager

    holder = _install_fake_pager(monkeypatch)
    echo_via_pager("a\nb\nc\n", max_lines=2)
    assert holder["pager"].getvalue() == "a\nb\n... output truncated to 2 lines ...\n"


def test_max_lines_trailing_partial_line_counts(monkeypatch):
    from click.termui import echo_via_pager

    holder = _install_fake_pager(monkeypatch)
    echo_via_pager(["a\n", "b"], max_lines=2)
    assert holder["pager"].getvalue() == "a\nb"

    holder2 = _install_fake_pager(monkeypatch)
    echo_via_pager(["a\n", "b\n", "c"], max_lines=2)
    assert holder2["pager"].getvalue() == "a\nb\n... output truncated to 2 lines ...\n"


def test_max_lines_exact_boundary_no_notice(monkeypatch):
    from click.termui import echo_via_pager

    holder = _install_fake_pager(monkeypatch)
    echo_via_pager("a\nb\n", max_lines=2)
    assert holder["pager"].getvalue() == "a\nb\n"


def test_max_lines_non_str_elements_converted(monkeypatch):
    from click.termui import echo_via_pager

    holder = _install_fake_pager(monkeypatch)
    # Non-str elements are str()-converted. They carry no newlines, so the
    # whole input is a single trailing partial line: nothing is truncated.
    echo_via_pager([1, 2, 3], max_lines=2)
    assert holder["pager"].getvalue() == "123"


def test_max_lines_non_str_elements_with_newlines(monkeypatch):
    from click.termui import echo_via_pager

    holder = _install_fake_pager(monkeypatch)
    echo_via_pager([1, "\n", 2, "\n", 3], max_lines=2)
    assert holder["pager"].getvalue() == "1\n2\n... output truncated to 2 lines ...\n"


def test_max_lines_limits_generator_consumption(monkeypatch):
    from click.termui import echo_via_pager

    _install_fake_pager(monkeypatch)
    pulled = []

    def gen():
        for i in range(100):
            pulled.append(i)
            yield f"row{i}\n"

    echo_via_pager(gen(), max_lines=3)
    assert len(pulled) <= 4


@pytest.mark.parametrize("bad", [0, -1])
def test_max_lines_non_positive_raises_value_error(monkeypatch, bad):
    from click.termui import echo_via_pager

    holder = _install_fake_pager(monkeypatch)
    with pytest.raises(ValueError, match="^max_lines must be a positive integer$"):
        echo_via_pager(["a\n"], max_lines=bad)
    assert "pager" not in holder


@pytest.mark.parametrize("bad", [2.0, True, "3"])
def test_max_lines_wrong_type_raises_type_error(monkeypatch, bad):
    from click.termui import echo_via_pager

    holder = _install_fake_pager(monkeypatch)
    with pytest.raises(TypeError, match="^max_lines must be an int or None$"):
        echo_via_pager(["a\n"], max_lines=bad)
    assert "pager" not in holder


def test_max_lines_none_unchanged(monkeypatch):
    from click.termui import echo_via_pager

    holder = _install_fake_pager(monkeypatch)
    echo_via_pager(["a\n", "b\n", "c\n"], max_lines=None)
    # The original implementation always appends a trailing newline.
    assert holder["pager"].getvalue() == "a\nb\nc\n\n"
