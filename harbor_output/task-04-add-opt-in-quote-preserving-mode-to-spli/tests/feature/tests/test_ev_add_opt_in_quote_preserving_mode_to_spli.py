import inspect

import pytest


def test_keep_quotes_is_keyword_only_with_false_default():
    from click.shell_completion import split_arg_string

    sig = inspect.signature(split_arg_string)
    param = sig.parameters["keep_quotes"]
    assert param.kind is inspect.Parameter.KEYWORD_ONLY
    assert param.default is False
    with pytest.raises(TypeError):
        split_arg_string("a b", True)


def test_default_mode_unchanged():
    from click.shell_completion import split_arg_string

    assert split_arg_string("example 'my file'") == ["example", "my file"]
    assert split_arg_string('a "b c" d') == ["a", "b c", "d"]
    assert split_arg_string("my\\ file") == ["my file"]
    assert split_arg_string("example my") == ["example", "my"]
    assert split_arg_string("example 'my file") == ["example", "my file"]
    assert split_arg_string("example my\\") == ["example", "my"]


def test_keep_quotes_preserves_single_and_double_quotes():
    from click.shell_completion import split_arg_string

    assert split_arg_string("a 'b c' d", keep_quotes=True) == ["a", "'b c'", "d"]
    assert split_arg_string('a "b c" d', keep_quotes=True) == ["a", '"b c"', "d"]


def test_keep_quotes_preserves_backslash_escapes():
    from click.shell_completion import split_arg_string

    assert split_arg_string("my\\ file", keep_quotes=True) == ["my\\ file"]
    assert split_arg_string('"a\\\\\\"b\\""', keep_quotes=True) == [
        '"a\\\\\\"b\\""'
    ]


def test_keep_quotes_mixed_segments_are_raw_substring():
    from click.shell_completion import split_arg_string

    assert split_arg_string('pre"mid dle"post', keep_quotes=True) == [
        'pre"mid dle"post'
    ]
    assert split_arg_string("'a'b\"c d\"", keep_quotes=True) == ["'a'b\"c d\""]


def test_keep_quotes_incomplete_input_does_not_raise():
    from click.shell_completion import split_arg_string

    assert split_arg_string("example 'my file", keep_quotes=True) == [
        "example",
        "'my file",
    ]
    assert split_arg_string('example "my file', keep_quotes=True) == [
        "example",
        '"my file',
    ]
    assert split_arg_string("example my\\", keep_quotes=True) == [
        "example",
        "my\\",
    ]


def test_keep_quotes_empty_and_whitespace_return_empty_list():
    from click.shell_completion import split_arg_string

    assert split_arg_string("", keep_quotes=True) == []
    assert split_arg_string("   \t  ", keep_quotes=True) == []
    assert split_arg_string("", keep_quotes=False) == []
    assert split_arg_string("   \t  ", keep_quotes=False) == []


def test_keep_quotes_round_trip_reproduces_default_split():
    from click.shell_completion import split_arg_string

    samples = [
        "a 'b c' d",
        'a "b c" d',
        "my\\ file x",
        'pre"mid dle"post tail',
        "'x y' \"z w\" v\\ u",
        "one  two\tthree",
        "'it'\\''s' done",
    ]
    for s in samples:
        kept = split_arg_string(s, keep_quotes=True)
        rejoined = " ".join(kept)
        assert split_arg_string(rejoined) == split_arg_string(s), s
