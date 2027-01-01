"""Tests for missing encoding detection."""

import pytest

from portabilityguard.encoding_detector import (
    MISSING_ENCODING_MESSAGE,
    find_missing_encodings,
)


@pytest.mark.parametrize("mode", ["r", "w", "a", "x", "rt", "r+"])
def test_find_missing_encodings_detects_text_modes(mode: str) -> None:
    source = f'open("file.txt", "{mode}")\n'

    assert find_missing_encodings(source) == [(1, MISSING_ENCODING_MESSAGE)]


def test_find_missing_encodings_detects_default_mode() -> None:
    source = 'open("file.txt")\n'

    assert find_missing_encodings(source) == [(1, MISSING_ENCODING_MESSAGE)]


def test_find_missing_encodings_detects_keyword_mode() -> None:
    source = 'open("file.txt", mode="w")\n'

    assert find_missing_encodings(source) == [(1, MISSING_ENCODING_MESSAGE)]


@pytest.mark.parametrize("mode", ["rb", "wb", "ab", "xb", "r+b"])
def test_find_missing_encodings_ignores_binary_modes(mode: str) -> None:
    source = f'open("file.bin", "{mode}")\n'

    assert find_missing_encodings(source) == []


def test_find_missing_encodings_ignores_binary_keyword_mode() -> None:
    source = 'open("file.bin", mode="wb")\n'

    assert find_missing_encodings(source) == []


def test_find_missing_encodings_ignores_binary_mode_with_none_encoding() -> None:
    source = 'open("file.bin", "rb", encoding=None)\n'

    assert find_missing_encodings(source) == []


@pytest.mark.parametrize(
    "source",
    [
        'open("file.txt", encoding="utf-8")\n',
        'open("file.txt", "r", encoding="utf-8")\n',
        'open("file.txt", "r", -1, "utf-8")\n',
        'open(file="file.txt", mode="w", encoding=selected_encoding)\n',
    ],
)
def test_find_missing_encodings_ignores_explicit_encoding(source: str) -> None:
    assert find_missing_encodings(source) == []


@pytest.mark.parametrize(
    "source",
    [
        'open("file.txt", encoding=None)\n',
        'open("file.txt", "w", encoding=None)\n',
        'open("file.txt", "r", -1, None)\n',
    ],
)
def test_find_missing_encodings_detects_none_encoding(source: str) -> None:
    assert find_missing_encodings(source) == [(1, MISSING_ENCODING_MESSAGE)]


def test_find_missing_encodings_returns_multiple_findings_and_line_numbers() -> None:
    source = (
        'open("first.txt")\n'
        'open("binary.bin", "rb")\n'
        "\n"
        'open("second.txt", mode="a")\n'
    )

    assert find_missing_encodings(source) == [
        (1, MISSING_ENCODING_MESSAGE),
        (4, MISSING_ENCODING_MESSAGE),
    ]


def test_find_missing_encodings_ignores_code_without_problems() -> None:
    source = (
        'with open("input.txt", encoding="utf-8") as input_file:\n'
        "    content = input_file.read()\n"
        'with open("output.bin", "wb") as output_file:\n'
        '    output_file.write(b"data")\n'
    )

    assert find_missing_encodings(source) == []


def test_find_missing_encodings_ignores_comments_and_strings() -> None:
    source = (
        '# open("comment.txt")\n'
        "example = 'open(\"string.txt\")'\n"
        'description = "Call open() safely"\n'
    )

    assert find_missing_encodings(source) == []


@pytest.mark.parametrize(
    "source",
    [
        'open("file.txt", mode)\n',
        'open("file.txt", mode=get_mode())\n',
        'open("file.txt", *options)\n',
        'open("file.txt", **options)\n',
    ],
)
def test_find_missing_encodings_ignores_indeterminate_arguments(source: str) -> None:
    assert find_missing_encodings(source) == []


def test_find_missing_encodings_does_not_report_other_open_methods() -> None:
    source = 'path.open("r")\nopener.open("file.txt")\n'

    assert find_missing_encodings(source) == []


def test_find_missing_encodings_ignores_invalid_calls_and_modes() -> None:
    source = (
        "open()\n" 'open("file.txt", "invalid")\n' 'open("file.txt", "r", mode="w")\n'
    )

    assert find_missing_encodings(source) == []


@pytest.mark.parametrize(
    "source",
    [
        'import io\nio.open("file.txt")',
        'import io as streams\nstreams.open("file.txt", encoding=None)',
        'from io import open as stream_open\nstream_open("file.txt", "w")',
        'from pathlib import Path\nPath("file.txt").open()',
        'from pathlib import Path as P\nP("file.txt").open("r", -1, None)',
        'import pathlib as pl\npl.Path("file.txt").open(mode="w")',
        'from pathlib import Path\np = Path("file.txt")\np.open(encoding=None)',
        'import pathlib\np = pathlib.Path("file.txt")\nq = p\nq.open()',
        'from pathlib import Path\ndef read():\n    Path("file.txt").open()',
    ],
)
def test_supported_file_open_calls(source: str) -> None:
    line = len(source.splitlines())
    assert find_missing_encodings(source) == [(line, MISSING_ENCODING_MESSAGE)]


@pytest.mark.parametrize(
    "source",
    [
        'import io\nio.open("f", "rb")',
        'import io\nio.open("f", "w", -1, "utf-8")',
        'from pathlib import Path\nPath("f").open("rb")',
        'from pathlib import Path\nPath("f").open("r", -1, "utf-8")',
        'from pathlib import Path\nPath("f").open(encoding=chosen)',
        'from pathlib import Path\nPath("f").open(mode=mode)',
        'from pathlib import Path\nPath("f").open(*args)',
        'from pathlib import Path\nPath("f").open(**kwargs)',
        'from pathlib import Path\nPath("f").open("r", mode="w")',
        'from pathlib import Path\nPath("f").open("r", -1, None, encoding=None)',
        'from pathlib import Path\nPath("f").open("r", -1, None, None, None, None)',
        'import io\nio.open("f", "r", -1, None, encoding=None)',
        'import io\nio.open("f", unknown=True)',
        'import io\nio = custom\nio.open("f")',
        'import pathlib\npathlib = custom\npathlib.Path("f").open()',
        'from pathlib import Path\nPath = custom\nPath("f").open()',
        'from pathlib import Path\np = Path("f")\np = custom\np.open()',
        'from pathlib import Path\ndef read(Path):\n    Path("f").open()',
        'open = custom\nopen("f")',
        'custom_object.open("file.txt")',
    ],
)
def test_unsupported_or_safe_file_open_calls(source: str) -> None:
    assert find_missing_encodings(source) == []


def test_mixed_open_calls_are_in_source_order() -> None:
    source = (
        "import io\nfrom pathlib import Path\n"
        'io.open("a"); Path("b").open(); open("c")\n'
        'p = Path("d")\np.open("w")\n'
    )
    assert find_missing_encodings(source) == [
        (3, MISSING_ENCODING_MESSAGE),
        (3, MISSING_ENCODING_MESSAGE),
        (3, MISSING_ENCODING_MESSAGE),
        (5, MISSING_ENCODING_MESSAGE),
    ]


@pytest.mark.parametrize(
    "source",
    [
        'from pathlib import Path\nif flag:\n p = Path("a")\nelse:\n p.open()',
        'import io\ndef f():\n io.open("a")\nio = custom',
        'from pathlib import Path\ndef f():\n Path("a").open()\nPath = custom',
        'import io\n[io.open("a") for io in objects]',
        'import io\n(lambda io: io.open("a"))(custom)',
        'import io\nclass C:\n io = custom\n def f(self):\n  io.open("a")',
        'from pathlib import Path\np = Path("a")\np.open = custom\np.open()',
        'import io\nio.open = custom\nio.open("a")',
    ],
)
def test_uncertain_bindings_are_not_reported(source: str) -> None:
    assert find_missing_encodings(source) == []


def test_nested_function_does_not_assume_outer_binding_stays_unchanged() -> None:
    source = 'def outer():\n import io\n def inner():\n  io.open("a")\n io = custom\n'
    assert find_missing_encodings(source) == []


def test_assignment_expression_invalidates_known_receiver() -> None:
    source = 'import io\n(io := custom, io.open("a"))'
    assert find_missing_encodings(source) == []


@pytest.mark.parametrize(
    "source",
    [
        "from pathlib import Path\nPath(*args).open()",
        'from pathlib import Path\nPath(path="a").open()',
        'from .io import open as op\nop("a")',
        'import io\nfrom unknown import *\nio.open("a")',
        'import io\nio.sub.open = custom\nio.open("a")',
        'import io\nfactory().open = custom\nio.open("a", encoding="utf-8")',
        'if flag:\n import io\n io.open("a")',
        'if flag:\n from pathlib import Path\n Path("a").open()',
        'import io\nasync def f(*io, **kwargs):\n io.open("a")',
        'import io\n(lambda *io, **kwargs: io.open("a"))()',
        'from pathlib import Path\ndef f():\n p: object = Path("a")\n p.open()',
        'import io\ndef f():\n del io\n io.open("a")',
    ],
)
def test_conservative_bindings_and_constructor_calls(source: str) -> None:
    assert find_missing_encodings(source) == []


def test_calls_in_defaults_decorators_classes_and_comprehensions() -> None:
    source = (
        '@decorate(open("decorator"))\n'
        'def f(x=open("default"), *, optional, y=open("keyword")):\n pass\n'
        'x = (lambda a=open("default"), *args, required, b=open("keyword"), '
        '**kwargs: open("body"))\n'
    )
    source += (
        '@decorate(open("class decorator"))\n'
        'class C(base(open("base")), metaclass=meta(open("meta"))):\n'
        ' value = open("class body")\n'
        ' def method(self):\n  open("method")\n'
        'values = {open("key"): open("value") for x in seq '
        'for y in other if open("condition")}\n'
    )
    findings = find_missing_encodings(source)
    assert [line for line, _ in findings] == [
        1,
        2,
        2,
        4,
        4,
        4,
        5,
        6,
        6,
        7,
        9,
        10,
        10,
        10,
    ]


@pytest.mark.parametrize(
    "source",
    [
        'import io\ntry:\n pass\nexcept Exception as io:\n io.open("a")',
        'import io\nmatch x:\n case io:\n  io.open("a")',
        'import io\nmatch x:\n case [*io]:\n  io.open("a")',
        'import io\nmatch x:\n case {"a": _, **io}:\n  io.open("a")',
        (
            "import io\ntry:\n pass\nexcept Exception:\n pass\n"
            'match x:\n case {"a": _}:\n  io.open("a", encoding="utf-8")'
        ),
    ],
)
def test_exception_and_pattern_captures_shadow_imports(source: str) -> None:
    assert find_missing_encodings(source) == []


def test_assignment_expression_in_comprehension_invalidates_outer_name() -> None:
    source = 'import io\n[io := obj for obj in objects]\nio.open("a")'
    assert find_missing_encodings(source) == []


def test_open_calls_in_function_annotations_remain_detectable() -> None:
    source = 'def f(x: open("annotation")) -> open("return"):\n pass'
    assert find_missing_encodings(source) == [
        (1, MISSING_ENCODING_MESSAGE),
        (1, MISSING_ENCODING_MESSAGE),
    ]


@pytest.mark.parametrize(
    "source",
    [
        'import io\nif condition:\n from unknown import *\nio.open("a")',
        'import io\ndef f():\n io.open("a")\nfrom unknown import *',
    ],
)
def test_wildcard_imports_make_existing_bindings_uncertain(source: str) -> None:
    assert find_missing_encodings(source) == []
