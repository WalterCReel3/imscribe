"""`TypesetView.selected_markdown` and `selection_markdown`; skipped without the library."""

from __future__ import annotations

import dataclasses
import os
from typing import Any

import pytest

from imscribe import typesetter
from imscribe.theme import Theme
from imscribe.typeset_markdown import MarkdownText, ReaderOptions, describe_markdown, parse_markdown
from imscribe.ui.typeset_view import TypesetView

pytestmark = pytest.mark.skipif(
    not os.environ.get(typesetter.LIBRARY_VARIABLE),
    reason="IMTYPESET_LIBRARY is not set: see `make test TYPESET=1`",
)

SOURCE = """# Head *it* **b**

Some **bold *both* it** and `co` [link **b**](http://x.y/a(b) "t") $a^2$ - 1. a_b
next

- one
  - two **b**
    1. deep

> q1
> > q2 *x*

```python
a = ```
b
```

| a | b |
|:-:|--:|
| 1 | **2** |
| [l](http://a.b) | `x` |
"""
THEME = Theme.build()


def _view(source: str | None = None, **options: object) -> TypesetView:
    return TypesetView(source or SOURCE, theme=THEME, math=True, **options)  # type: ignore[arg-type]


def _at(view: TypesetView, block: int, first: str, last: str | None, to: int | None) -> None:
    """Select from the start of `first` in `block` to the end of `last` (or `first`) in `to`."""
    start, to_block = view.texts[block].index(first), block if to is None else to
    end = view.texts[to_block].index(last or first, start if to is None else 0)
    view.select(((block, start), (to_block, end + len(last or first))))


def _shape(blocks: list[MarkdownText], texts: list[str]) -> list[tuple[object, ...]]:
    return [
        (b.kind.name, b.quote_depth, b.left_indent - blocks[0].left_indent, t.strip())
        for b, t in zip(blocks, texts, strict=True)
    ]


# (source or None for SOURCE, block, from, to the end of, in block, the Markdown, re-parses alike)
PARTS = [
    (None, 0, "Head", "it", None, "# Head *it*", True),
    (None, 1, "old both", "co", None, "**old** ***both*** **it** and `co`", True),
    (None, 1, "nk b", None, None, "[nk **b**](<http://x.y/a(b)>)", True),
    (None, 1, "^2", None, None, "$a^2$", False),
    (None, 1, "1. a_b", None, None, "1\\. a\\_b", True),
    (None, 6, "q2", None, None, "> > q2", True),
    (None, 7, "a =", None, None, "````python\na =\n````", False),
    (None, 8, "a", "2", None, "| a | b |\n| :---: | ---: |\n| 1 | **2** |", False),
    # A list: a part item keeps its marker and a source line's indent, whatever the depth.
    ("1. alpha\n2. beta\n", 0, "pha", "beta", 1, "1. pha\n2. beta\n", True),
    ("- alpha\n    - beta\n", 0, "pha", "bet", 1, "- pha\n    - bet", True),
    ("10. ten\n    - child\n", 0, "ten", "chi", 1, "10. ten\n    - chi", True),
    ("- a\n\n  more\n", 0, "a", "mo", 1, "- a\n\n  mo", True),
    ("> - a\n> - bravo\n", 0, "a", "bra", 1, "> - a\n> - bra", True),
    ("- aa\n  - bb\n    - cx\n      - dd\n", 2, "x", "d", 3, "- x\n  - d", True),
    # A nested block is cut free of its container's indent, whole or not, tabs included.
    ("- a\n  - b\n    1. deep\n", 2, "deep", None, None, "1. deep\n", True),
    ("> - a\n>   - b\n>     - cc\n", 2, "c", None, None, "> - c", True),
    ("- a\n\t- bravo\n", 1, "ravo", None, None, "- ravo", True),
    ("intro text\n\n- a\n  - b\n", 0, " text", "b", 2, " text\n\n- a\n  - b\n", True),
    ("1. a\n   - b\n\np\n\n    c\n", 1, "b", "c", 3, "- b\n\np\n\n    c\n", False),
    ("> - > quoted\n", 0, "uo", None, None, "> - > uo", True),
    ("- - xa\n  - b\n", 0, "a", "b", 1, "- - a\n  - b\n", True),
    ("> # Title\n> body\n", 0, "itle", "bo", 1, "> # itle\n> bo", True),
    # A quote in a list loses the list's spaces before its marks, whole or not.
    ("10. ten\n\n    > quoted\n", 1, "uoted", None, None, "> uoted", True),
    ("10. ten\n\n    > quoted\n", 1, "quoted", None, None, "> quoted\n", True),
    ("*   item\n\n    > q", 1, "q", None, None, "> q", True),
    # An indented code block's own four columns are not its container's.
    ("- a\n\n      code\n", 1, "code", None, None, "    code\n", False),
    ("# $$E=mc^2$$\n", 0, "mc", None, None, "# $$E=mc^2$$", False),
    ("see $$x^2$$ here\n", 0, "ee", "her", None, "ee $$x^2$$ her", True),
    ("one\\\ntwo\n", 0, "one\n", None, None, "one\n", True),
    # Not escaped: formula source, code. Escaped: a line start that reads as a setext underline.
    ("pre\n\n$$\n-x^2\n$$\n", 1, "x", None, None, "$$\n-x^2\n$$", False),
    ("- one\\\ntwo\n", 0, "one", "t", None, "- one\\\n  t", True),
    ("a\\\n= b\n", 0, "a", "=", None, "a\\\n\\=", True),
    ("x ``a`b`` y\n", 0, "`b", None, None, "`` `b ``", False),
    ("```diff\n-a\n \n+b\n```\n", 0, "a", "+", None, "```diff\na\n \n+\n```", False),
    # Faces are told from the heading's own base: H6 is italic, H5 bold italic (bold is lost there).
    ("###### a **bold**\n", 0, "a", "bo", None, "###### a **bo**", True),
    ("##### a **bold**\n", 0, "a", "bo", None, "##### a bo", True),
]


@pytest.mark.parametrize("case", PARTS)
def test_a_part_is_written_as_markdown_that_reads_back_alike(case: tuple[Any, ...]) -> None:
    source, block, first, last, to, want, alike = case
    view = _view(source)
    _at(view, block, first, last, to)
    assert view.selected_markdown() == want
    if alike:
        (a, start), (b, end) = view.selection
        texts = [
            view.texts[n][start if n == a else 0 : end if n == b else None] for n in range(a, b + 1)
        ]
        read = parse_markdown(want, THEME, math=True).blocks
        assert _shape(read, [r.text for r in read]) == _shape(view._blocks[a : b + 1], texts)  # type: ignore[arg-type]


def test_a_block_taken_whole_is_its_source_and_a_part_is_written_anew() -> None:
    view = _view()
    view.select_all()
    assert view.selected_markdown() == view.selected_source() == SOURCE
    view.select(((2, 0), (3, 2)))  # item one whole, item two in part
    assert view.selected_markdown() == "- one\n  - tw"
    view.select(((2, 1), (3, 5)))  # item one in part, item two whole
    assert view.selected_markdown() == "- ne\n  - two **b**\n"


@pytest.mark.parametrize(
    ("source", "span", "want"),
    [
        ("Example:\n\n    x = 1\n    y = 2\n", ((0, 8), (1, 11)), "    x = 1\n    y = 2\n"),
        ("    x = 1\n\np\n", ((0, 0), (0, 5)), "    x = 1\n"),
    ],
)
def test_a_whole_top_level_indented_code_block_is_its_source(
    source: str, span: tuple[tuple[int, int], tuple[int, int]], want: str
) -> None:
    view = _view(source)
    view.select(span)
    assert view.selected_markdown() == want
    view.select_all()
    assert view.selected_markdown() == source


def test_a_theme_without_list_or_quote_indent_still_strips_the_container() -> None:
    theme = dataclasses.replace(THEME, list_indent=0, quote_indent=0)
    view = TypesetView("- a\n  - b\n    1. deep\n", theme=theme, math=True)
    view.select(((2, 0), (2, 4)))
    assert view.selected_markdown() == "1. deep\n"


def test_a_pipe_in_a_cell_is_escaped_where_it_is_written_raw() -> None:
    view = _view("| a | b |\n|---|---|\n| `x\\|y` | $\\|z\\|$ |\n| 1 | 2 |\n")
    view.select(((0, 1), (0, 12)))
    written = view.selected_markdown()
    assert written.splitlines()[2] == "| `x\\|y` | $\\|z\\|$ |"
    read = parse_markdown(written, THEME, math=True).blocks[0]
    assert [len(row) for row in (read.header, *read.rows)] == [2, 2]  # type: ignore[union-attr]


def test_an_info_string_does_not_copy_its_fence_twice() -> None:
    view = _view(reader=ReaderOptions(show_fence_info=True))
    code = view.texts.index("a = ```\nb")
    view.select(((code - 1, 0), (code, 9)))
    assert view.selected_markdown() == "```python\na = ```\nb\n```\n"
    view.select(((code - 1, 0), (code - 1, 3)))
    assert view.selected_markdown() == "pyt"
    view.select_all()
    assert view.selected_markdown() == view.selected_source()


def test_a_view_that_cannot_write_markdown_gives_its_text_or_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert _view().selected_markdown() == ""
    monkeypatch.setattr(TypesetView, "selected_text", lambda self: "plain")
    given = TypesetView(describe_markdown("a *b*", THEME), theme=THEME)
    given.select_all()
    assert given.selected_markdown() == "plain"
