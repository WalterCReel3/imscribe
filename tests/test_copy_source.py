"""
`set_document(blocks, copy_source=CopySource(...))`: Markdown copy for blocks a host made.

A host that builds its blocks (pptmstr reads each message part with
`parse_markdown`, rewrites some blocks and sets several parts in one view)
hands the Markdown they came from beside them. These are the ask's twelve
acceptance tests (`IMSCRIBE-ASK.md`, section 3) and what the operator named:
emphasis, a part of a paragraph, several blocks. Skipped without the library,
as `tests/test_selected_markdown.py`, whose helpers' pattern this follows
(nothing here draws).
"""

from __future__ import annotations

import dataclasses
import os
from typing import Any

import pytest

from imscribe import typesetter
from imscribe.markdown_rules import BlockSource
from imscribe.primitives import Face
from imscribe.theme import BlockKind, FontSpec, Theme
from imscribe.typeset_markdown import (
    CopySource,
    MarkdownCode,
    MarkdownStream,
    MarkdownText,
    ReaderOptions,
    describe_markdown,
    parse_markdown,
    selection_markdown,
)
from imscribe.ui.typeset_stream_view import TypesetStreamView
from imscribe.ui.typeset_view import TypesetView

pytestmark = pytest.mark.skipif(
    not os.environ.get(typesetter.LIBRARY_VARIABLE),
    reason="IMTYPESET_LIBRARY is not set: see `make test TYPESET=1`",
)

THEME = Theme.build()
PARA = THEME.style(BlockKind.PARAGRAPH)

FIRST = """# Head *it* **b**

Some **bold *both* it** and `co` [link **b**](http://x.y/a "t") $a^2$ end.

$$
\\int_0^1 x\\,dx
$$

- one
  - two **b**
- three
"""
SECOND = """Second **message** has `code` and $b_1$.

1. first *item*
2. second [l](http://a.b/c(d))

> quoted *text*

```python
a = 1
b = 2
```
"""


def _shift(where: BlockSource, lines: int, chars: int) -> BlockSource:
    return BlockSource(where.span.shifted(lines, chars), where.top.shifted(lines, chars))


def _parts(*parts: str, **options: Any) -> tuple[list[Any], CopySource, str]:
    """
    Each text parsed on its own, and the blocks of all of them with one map of their join.

    The texts are joined with one blank line between (each ends in a newline),
    and each part's spans are moved to where it stands in the join, as a host
    must.
    """
    blocks: list[Any] = []
    sources: list[BlockSource | None] = []
    joined = ""
    for part in parts:
        document = parse_markdown(part, THEME, math=True, **options)
        lines, chars = (
            (joined.count("\n"), len(joined))
            if not joined
            else (joined.count("\n") + 1, len(joined) + 1)
        )
        blocks.extend(document.blocks)
        sources.extend(_shift(where, lines, chars) for where in document.sources)
        joined = joined + ("\n" if joined else "") + part
    return blocks, CopySource(joined, sources), joined


def _host(*parts: str, **options: Any) -> tuple[TypesetView, str]:
    blocks, copy, joined = _parts(*parts)
    view = TypesetView(theme=THEME, math=True, **options)
    view.set_document(blocks, copy_source=copy)
    return view, joined


def _string(source: str, **options: Any) -> TypesetView:
    return TypesetView(source, theme=THEME, math=True, **options)


def _at(
    view: TypesetView, block: int, first: str, last: str | None = None, to: int | None = None
) -> None:
    """Select from the start of `first` in `block` to the end of `last` (or `first`) in `to`."""
    start, to_block = view.texts[block].index(first), block if to is None else to
    end = view.texts[to_block].index(last or first, start if to is None else 0)
    view.select(((block, start), (to_block, end + len(last or first))))


def _of(view: TypesetView, text: str) -> int:
    return next(at for at, held in enumerate(view.texts) if text in held)


def _text(block: int) -> MarkdownText:
    return MarkdownText(BlockKind.PARAGRAPH, PARA, f"block {block}")


@pytest.fixture(autouse=True)
def plain_text(monkeypatch: pytest.MonkeyPatch) -> None:
    """`selected_text` needs the fonts: it is what the fallbacks give, and is told apart."""
    monkeypatch.setattr(TypesetView, "selected_text", lambda self: "plain")


class Widget:
    """What a host draws in a block's place."""

    def __init__(self, text: str) -> None:
        self.text = text

    def height_for(self, width_px: float) -> float:
        return 20.0

    def draw(self, *, palette: object = None, width_px: float | None = None) -> None:
        return None


# --- 1. two parts in one view ----


def test_two_parts_in_one_view_copy_as_the_joined_text_does_in_a_string_view() -> None:
    host, joined = _host(FIRST, SECOND)
    string = _string(joined)
    assert host.texts == string.texts
    assert host.source is None and string.source == joined  # the map is for copying only
    host.select_all()
    string.select_all()
    assert host.selected_markdown() == string.selected_markdown() == joined
    # From the middle of a paragraph in the first part to the middle of a list item in the second.
    for view in (host, string):
        start, stop = _of(view, "Some"), _of(view, "second")
        begin = view.texts[start].index("bold")
        view.select(((start, begin), (stop, view.texts[stop].index("ond"))))
    assert host.selected_markdown() == string.selected_markdown()
    assert host.selected_markdown().startswith("**bold** ***both*** **it** and `co` [link **b**]")
    assert host.selected_markdown().endswith("2. sec")
    # Inside the second part only.
    for view in (host, string):
        stop = _of(view, "second")
        view.select(((_of(view, "first"), 2), (stop, 4)))
    assert host.selected_markdown() == string.selected_markdown()
    assert host.selected_markdown() == "1. rst *item*\n2. seco"
    for view in (host, string):
        _at(view, _of(view, "Second"), "ond mes", "has c")
    assert host.selected_markdown() == string.selected_markdown()


@pytest.mark.parametrize(
    ("find", "first", "last"),
    [
        ("Head", "ead", "it"),
        ("Some", "old both", "co"),
        ("Some", "nk b", None),
        ("Some", "^2", None),
        ("int", "int", None),
        ("one", "ne", None),
        ("quoted", "ted", "tex"),
        ("a = 1", "= 1", "b"),
        ("Second", "message", "code"),
        ("Second", "b_1", None),
    ],
)
def test_a_part_of_one_block_is_what_a_string_view_writes(
    find: str, first: str, last: str | None
) -> None:
    host, joined = _host(FIRST, SECOND)
    string = _string(joined)
    for view in (host, string):
        _at(view, _of(view, find), first, last)
    assert host.selected_markdown() == string.selected_markdown() != "plain"


def test_emphasis_a_part_of_a_paragraph_and_several_blocks() -> None:
    host, _ = _host(FIRST, SECOND)
    some = _of(host, "Some")
    _at(host, some, "old both", "co")
    assert host.selected_markdown() == "**old** ***both*** **it** and `co`"  # bold and italic kept
    _at(host, some, "link b")
    assert host.selected_markdown() == "[link **b**](http://x.y/a)"
    _at(host, some, "^2")
    assert host.selected_markdown() == "$a^2$"  # a formula is written whole, as today
    two = _of(host, "two")
    host.select(((two - 1, 1), (two + 1, 3)))  # a list item in part, the nested one whole
    assert host.selected_markdown() == "- ne\n  - two **b**\n- thr"
    # Paragraphs one blank line apart, the items of a list not.
    host.select_all()
    assert (
        "end.\n\n$$\n" in host.selected_markdown()
        and "- one\n  - two **b**\n- three\n" in host.selected_markdown()
    )


def test_a_selection_of_a_block_in_each_of_two_parts_is_one_blank_line_apart() -> None:
    first, joined = _host(FIRST + "\n", "tail one\n")
    last = len(first.texts) - 1
    first.select(((last - 1, 0), (last, 4)))
    assert first.selected_markdown() == "- three\n\ntail"


# --- 2. formulas ----


@dataclasses.dataclass(frozen=True, slots=True)
class _Formula(MarkdownText):
    """A host's own block for a display formula: a subclass, as pptmstr's is."""


def test_a_host_subclass_is_copied_as_its_span_whatever_part_of_it_is_taken() -> None:
    source = "before\n\n```math\nx^2 + y\n```\n\nafter *it*\n"
    document = parse_markdown(source, THEME, math=True)
    blocks = list(document.blocks)
    blocks.insert(1, _Formula(BlockKind.PARAGRAPH, PARA, "x squared plus y"))
    sources = [document.sources[0], document.sources[1], document.sources[-1]]
    del blocks[2]  # the fence the host made the formula of
    view = TypesetView(theme=THEME, math=True)
    view.set_document(blocks, copy_source=CopySource(source, sources))
    formula = _of(view, "squared")
    view.select(((formula, 2), (formula, 6)))
    assert view.selected_markdown() == "```math\nx^2 + y\n```\n"
    view.select(((formula - 1, 3), (formula + 1, 3)))  # across it, the neighbours in part
    assert view.selected_markdown() == "ore\n\n```math\nx^2 + y\n```\n\naft"


def test_an_inline_formula_is_written_whole() -> None:
    host, _ = _host("a $x^2$ b and $$y$$ end\n")
    _at(host, 0, "^2", None)
    assert host.selected_markdown() == "$x^2$"
    _at(host, 0, "y", None)
    assert host.selected_markdown() == "$$y$$"
    _at(host, 0, "b and", "e")
    assert host.selected_markdown() == "b and $$y$$ e"


# --- 3. code with a caption the host added ----


def _captioned() -> tuple[TypesetView, str]:
    source = "```python\nprint(1)\n```\n"
    (where,) = parse_markdown(source, THEME).sources
    (block,) = parse_markdown(source, THEME).blocks
    assert isinstance(block, MarkdownCode)
    captioned = dataclasses.replace(block, text="python\nprint(1)\n")
    view = TypesetView(theme=THEME)
    view.set_document([captioned], copy_source=CopySource(source, [where], lead={0: 7}))
    return view, source


def test_a_caption_the_host_set_before_code_is_not_copied() -> None:
    view, source = _captioned()
    assert view.texts == ["python\nprint(1)\n"]
    _at(view, 0, "print")
    assert view.selected_markdown() == "```python\nprint\n```"
    view.select(((0, 0), (0, view.texts[0].index("(1"))))
    assert view.selected_markdown() == "```python\nprint\n```"  # from the caption's start
    view.select(((0, 0), (0, len(view.texts[0]))))
    assert view.selected_markdown() == source  # whole: the fence as written
    view.select(((0, 0), (0, 4)))  # only the caption
    assert view.selected_markdown() == ""


def test_a_lead_on_text_counts_the_selection_from_after_it() -> None:
    source = "word and more\n"
    document = parse_markdown(source, THEME)
    marked = MarkdownText(BlockKind.PARAGRAPH, PARA, "NOTE: word and more")
    view = TypesetView(theme=THEME)
    view.set_document([marked], copy_source=CopySource(source, document.sources, lead={0: 6}))
    view.select(((0, 0), (0, 10)))
    assert view.selected_markdown() == "word"
    view.select(((0, 8), (0, 12)))
    assert view.selected_markdown() == "rd a"
    view.select(((0, 0), (0, 19)))  # all of it: the source as it was written
    assert view.selected_markdown() == source


# --- 4. links, lists and the reader ----

READER = ReaderOptions(show_link_destinations=True, backslashes_as_written=True)
PATH = 'item C:\\_work\\*.log and [site](http://a.b/c) and [t](http://u "ttl") end\n'


def _read(source: str, reader: ReaderOptions | None) -> TypesetView:
    document = parse_markdown(source, THEME, math=True, reader=reader)
    view = TypesetView(theme=THEME, math=True, reader=reader)
    view.set_document(document.blocks, copy_source=CopySource(source, document.sources))
    return view


def test_a_link_is_written_once_and_a_backslash_as_written_under_the_readers_options() -> None:
    view = _read("- " + PATH, READER)
    assert view.texts[0] == (
        'item C:\\_work\\*.log and site (http://a.b/c) and t (http://u "ttl") end'
    )
    _at(view, 0, "_work", "end")
    assert view.selected_markdown() == (
        '- _work\\*.log and [site](http://a.b/c) and [t](http://u "ttl") end'
    )
    _at(view, 0, "C:", "site")  # the link's text, and no more
    assert view.selected_markdown() == "- C:\\_work\\*.log and [site](http://a.b/c)"
    # It is what the same reader reads back as the same text.
    again = parse_markdown(view.selected_markdown(), THEME, reader=READER).blocks[0]
    assert (
        isinstance(again, MarkdownText) and again.text == "C:\\_work\\*.log and site (http://a.b/c)"
    )
    # A selection of nothing but the destination is text, as on screen.
    _at(view, 0, "(http://a.b/c)")
    assert view.selected_markdown() == "- [(http://a.b/c)](http://a.b/c)"


def test_a_link_that_names_itself_has_no_destination_to_leave_out() -> None:
    view = _read("see [http://x.y](http://x.y) now\n", READER)
    assert view.texts[0] == "see http://x.y now"
    _at(view, 0, "x.y")
    assert view.selected_markdown() == "[x.y](http://x.y)"


def test_without_options_the_text_is_escaped_as_it_always_was() -> None:
    view = _read("- " + PATH, None)
    assert view.texts[0] == "item C:_work*.log and site and t end"
    _at(view, 0, "_work", "end")
    assert view.selected_markdown() == (
        "- \\_work\\*.log and [site](http://a.b/c) and [t](http://u) end"
    )
    # `selection_markdown` takes the options itself, and none is what it always did.
    (block,) = parse_markdown("a\\_b *c*\n", THEME, reader=READER).blocks
    assert selection_markdown(block, 0, 4, THEME, "", READER) == "a\\_b"
    assert selection_markdown(block, 0, 4, THEME, "", None) == "a\\\\\\_b"


def test_a_string_view_given_reader_options_copies_with_them_too() -> None:
    view = TypesetView("- " + PATH, theme=THEME, math=True, reader=READER)
    _at(view, 0, "_work", "end")
    assert view.selected_markdown() == (
        '- _work\\*.log and [site](http://a.b/c) and [t](http://u "ttl") end'
    )


def test_a_link_in_a_table_cell_is_written_once_too() -> None:
    source = "| a | b |\n|---|---|\n| [s](http://a.b) | x |\n"
    view = _read(source, ReaderOptions(show_link_destinations=True))
    view.select(((0, 0), (0, len(view.texts[0]))))
    written = view.selected_markdown()
    assert written == source
    view.select(((0, 3), (0, len(view.texts[0]) - 2)))
    assert "[s](http://a.b)" in view.selected_markdown()
    assert "(http://a.b)](" not in view.selected_markdown()


# --- 5. a hosted block ----


def test_a_hosted_block_is_copied_as_its_span_selected_whole_or_not() -> None:
    source = "before\n\n```mermaid\ngraph TD\n```\n\nafter\n"
    document = parse_markdown(source, THEME)
    view = TypesetView(
        theme=THEME,
        host_for=lambda view, at, block: Widget("```mermaid\ngraph TD\n```") if at == 1 else None,
    )
    view.set_document(document.blocks, copy_source=CopySource(source, document.sources))
    assert view.hosted(1) is not None
    view.select(((1, 3), (1, 12)))  # a partial selection of the widget's text
    assert view.selected_markdown() == "```mermaid\ngraph TD\n```\n"
    view.select(((0, 0), (2, 3)))
    assert view.selected_markdown() == "before\n\n```mermaid\ngraph TD\n```\n\naft"
    # Without a copy map a hosted block is still not written from the block it hides.
    plain = TypesetView(
        theme=THEME, host_for=lambda view, at, block: Widget("w") if at == 1 else None
    )
    plain.set_document(document.blocks)
    plain.select(((1, 0), (1, 1)))
    assert plain.selected_markdown() == "plain"


def test_a_hosted_block_of_a_string_view_is_whole_too() -> None:
    source = "before\n\n```mermaid\ngraph TD\n```\n\nafter\n"
    view = TypesetView(
        source,
        theme=THEME,
        host_for=lambda view, at, block: Widget("```mermaid\ngraph TD\n```") if at == 1 else None,
    )
    view.select(((1, 3), (1, 12)))
    assert view.selected_markdown() == "```mermaid\ngraph TD\n```\n"


# --- 6. a block with no span, 7. a block always whole ----


def test_a_block_with_no_span_is_its_text_between_pieces_that_are_markdown() -> None:
    source = "alpha *one*\n\nomega **two**\n"
    document = parse_markdown(source, THEME)
    note = MarkdownText(BlockKind.PARAGRAPH, PARA, "a *note* the host added")
    blocks = [document.blocks[0], note, document.blocks[1]]
    sources = [document.sources[0], None, document.sources[1]]
    view = TypesetView(theme=THEME)
    view.set_document(blocks, copy_source=CopySource(source, sources))
    view.select_all()
    assert view.selected_markdown() == "alpha *one*\n\na *note* the host added\n\nomega **two**\n"
    view.select(((0, 2), (2, 5)))
    assert view.selected_markdown() == "pha *one*\n\na *note* the host added\n\nomega"
    view.select(((1, 2), (1, 6)))  # the note alone: no chosen block has a span
    assert view.selected_markdown() == "plain"
    for at in (0, 1, 2):  # nothing but a block with no span: the text, as ever
        only = TypesetView(theme=THEME)
        only.set_document([blocks[at]], copy_source=CopySource(source, [None]))
        only.select_all()
        assert only.selected_markdown() == "plain"


def test_a_block_in_whole_is_copied_verbatim_when_part_of_it_is_taken() -> None:
    source = "alpha *one*\n\nomega **two**\n"
    document = parse_markdown(source, THEME)
    view = TypesetView(theme=THEME)
    view.set_document(
        document.blocks, copy_source=CopySource(source, document.sources, whole=frozenset({1}))
    )
    _at(view, 1, "mega")
    assert view.selected_markdown() == "omega **two**\n"
    _at(view, 0, "pha")  # a block that is not in `whole` is cut, as ever
    assert view.selected_markdown() == "pha"
    _at(view, 0, "pha", "mega", 1)
    assert view.selected_markdown() == "pha *one*\n\nomega **two**\n"


# --- 8. its lifetime ----


def _blocks_and_spans(source: str) -> tuple[list[Any], list[BlockSource]]:
    document = parse_markdown(source, THEME)
    return list(document.blocks), list(document.sources)


def test_every_call_replaces_the_map_even_for_the_same_blocks() -> None:
    blocks, sources = _blocks_and_spans("para\n")
    padded_blocks, padded = _blocks_and_spans("\n\n\npara\n")
    assert blocks == padded_blocks
    view = TypesetView(theme=THEME)
    view.set_document(blocks, copy_source=CopySource("para\n", sources))
    view.select_all()
    assert view.selected_markdown() == "para\n"
    revision, edits = view.revision, dict(view.edits)
    # The same blocks, another map: False, nothing described again, the new spans used.
    assert view.set_document(blocks, copy_source=CopySource("\n\n\npara\n", padded)) is False
    assert (view.revision, view.edits) == (revision, edits)
    assert view.selected_markdown() == "para\n"
    assert view.selected_source() == "para\n"
    view.select(((0, 0), (0, 2)))
    assert view.selected_markdown() == "pa"
    # The new map does not index the old text.
    assert view.set_document(blocks, copy_source=CopySource("x\n\n\n\n\n\nz\n", padded)) is False
    view.select_all()
    assert view.selected_markdown() != "para\n"  # spans that index another text: another text
    # The same blocks, no keyword: the map is dropped and the copy falls back.
    assert view.set_document(blocks) is False
    assert (view.revision, view.edits) == (revision, edits)
    view.select_all()
    assert view.selected_markdown() == "plain"
    assert view.selected_source() == ""
    # A string drops it as well, and so does a description.
    view.set_document(blocks, copy_source=CopySource("para\n", sources))
    view.set_document("another *one*\n")
    view.select_all()
    assert view.selected_markdown() == "another *one*\n"
    view.set_document(blocks, copy_source=CopySource("para\n", sources))
    view.set_document(describe_markdown("a *b*", THEME))
    view.select_all()
    assert view.selected_markdown() == "plain"


def test_set_theme_with_a_document_drops_the_map_and_without_one_keeps_it() -> None:
    blocks, sources = _blocks_and_spans("para *x*\n")
    view = TypesetView(theme=THEME)
    view.set_document(blocks, copy_source=CopySource("para *x*\n", sources))
    view.set_theme(THEME)
    view.select_all()
    assert view.selected_markdown() == "para *x*\n"
    view.set_theme(THEME, blocks)
    view.select_all()
    assert view.selected_markdown() == "plain"


def test_the_map_changes_nothing_else_the_view_does() -> None:
    blocks, sources = _blocks_and_spans("para *x*\n\nmore\n")
    view = TypesetView(theme=THEME)
    view.set_document(blocks, copy_source=CopySource("para *x*\n\nmore\n", sources))
    assert view.source is None
    assert [view.source_of(at) for at in range(3)] == [None, None, None]
    assert view.block_source(0) is None
    view.select_all()
    assert view.selected_source() == "para *x*\n\nmore\n"
    # A `MarkdownDocument` handed whole keeps what it has always meant, with or without a map.
    document = parse_markdown("para *x*\n\nmore\n", THEME)
    other = TypesetView(theme=THEME)
    other.set_document(document)
    assert other.source is None and other.source_of(0) == document.sources[0]
    other.set_document(document, copy_source=CopySource("para *x*\n\nmore\n", document.sources))
    assert other.source is None and other.source_of(1) == document.sources[1]
    other.select_all()
    assert other.selected_markdown() == "para *x*\n\nmore\n"


# --- 9. refusals ----


def _shown(view: TypesetView) -> tuple[Any, ...]:
    view.select_all()
    return (view.revision, list(view.texts), view.selected_markdown(), view.selected_source())


@pytest.mark.parametrize(
    ("make", "error"),
    [
        (lambda s: CopySource("x", s[:1]), ValueError),
        (lambda s: CopySource("x", [*s, None]), ValueError),
        (lambda s: CopySource("x", s, whole=frozenset({2})), ValueError),
        (lambda s: CopySource("x", s, whole=frozenset({-1})), ValueError),
        (lambda s: CopySource("x", s, lead={5: 1}), ValueError),
        (lambda s: CopySource("x", s, lead={0: -1}), ValueError),
        (lambda s: "not a copy source", TypeError),
        (lambda s: {"text": "x"}, TypeError),
    ],
)
def test_a_wrong_map_is_refused_and_the_view_and_its_map_are_as_they_were(
    make: Any, error: type[Exception]
) -> None:
    blocks, sources = _blocks_and_spans("one\n\ntwo\n")
    view = TypesetView(theme=THEME)
    view.set_document(blocks, copy_source=CopySource("one\n\ntwo\n", sources))
    before = _shown(view)
    other = [_text(0), _text(1)]
    with pytest.raises(error):
        view.set_document(other, copy_source=make(sources))
    assert _shown(view) == before
    assert view.set_document(blocks) is False  # the blocks on show are still the first ones


def test_a_copy_source_with_a_string_or_a_description_or_a_bad_value_is_refused() -> None:
    with pytest.raises(TypeError, match="text"):
        CopySource(3, [])  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="sources"):
        CopySource("x", "ab")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match=r"sources\[0\]"):
        CopySource("x", [(0, 1)])  # type: ignore[list-item]
    with pytest.raises(TypeError, match="whole"):
        CopySource("x", [], whole=3)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="lead"):
        CopySource("x", [None], lead={0: "a"})  # type: ignore[dict-item]
    view = TypesetView(theme=THEME)
    view.set_document([_text(0)], copy_source=CopySource("x", [None]))
    for document in ("text", describe_markdown("a *b*", THEME)):
        with pytest.raises(TypeError, match="copy_source"):
            view.set_document(document, copy_source=CopySource("x", [None]))
    assert view.texts == ["block 0"]
    string = TypesetView("a", theme=THEME)
    with pytest.raises(TypeError, match="copy_source"):
        string.set_document("b", copy_source=CopySource("x", []))
    assert string.source == "a"


def test_the_map_holds_what_it_was_given_when_it_was() -> None:
    sources: list[Any] = [None, None]
    whole, lead = {0}, {1: 2}
    copy = CopySource("x", sources, whole, lead)
    sources.append(None)
    whole.add(1)
    lead[0] = 1
    assert (len(copy.sources), copy.whole, dict(copy.lead)) == (2, frozenset({0}), {1: 2})
    assert copy == CopySource("x", [None, None], frozenset({0}), {1: 2})
    assert hash(copy) == hash(CopySource("x", [None, None], frozenset({0}), {1: 2}))
    with pytest.raises(TypeError):
        copy.lead[0] = 1  # type: ignore[index]
    with pytest.raises(dataclasses.FrozenInstanceError):
        copy.text = "y"  # type: ignore[misc]


# --- 11. a stream view ----


class Says:
    """What a host's wrapper of a stream is: the stream, and what it says of the blocks it made."""

    def __init__(
        self,
        stream: MarkdownStream,
        *,
        blocks: Any = None,
        sources: Any = None,
        whole: Any = None,
        lead: Any = None,
    ) -> None:
        self._stream, self._blocks, self._sources = stream, blocks, sources
        if whole is not None:
            self.copy_whole = whole
        if lead is not None:
            self.copy_lead = lead

    def __getattr__(self, name: str) -> Any:
        return getattr(self._stream, name)

    @property
    def blocks(self) -> Any:
        return self._stream.blocks if self._blocks is None else self._blocks

    @property
    def sources(self) -> Any:
        return self._stream.sources if self._sources is None else self._sources


def _streamed(source: str, **says: Any) -> tuple[TypesetStreamView, Says]:
    stream = MarkdownStream(THEME, math=True)
    stream.append(source)
    stream.close()
    wrapper = Says(stream, **says)
    view = TypesetStreamView(wrapper)  # type: ignore[arg-type]
    view.sync()
    return view, wrapper


def test_a_stream_view_follows_the_per_block_rules_with_its_streams_say() -> None:
    source = "alpha *one*\n\nomega **two**\n"
    view, _ = _streamed(source)
    assert view.source == source
    view.select_all()
    assert view.selected_markdown() == source
    _at(view, 0, "pha", "on")
    assert view.selected_markdown() == "pha *on*"
    # A stream that says nothing is one with nothing whole and no lead.
    atomic, _ = _streamed(source, whole={1})
    _at(atomic, 1, "mega")
    assert atomic.selected_markdown() == "omega **two**\n"
    _at(atomic, 0, "pha")
    assert atomic.selected_markdown() == "pha"


def test_a_stream_view_with_a_caption_the_host_set_does_not_copy_it() -> None:
    source = "alpha\n\n```python\nprint(1)\n```\n"
    stream = MarkdownStream(THEME, math=True)
    stream.append(source)
    stream.close()
    alpha, code = stream.blocks
    assert isinstance(code, MarkdownCode)
    captioned = dataclasses.replace(code, text="python\n" + code.text)
    view, says = _streamed(source, blocks=(alpha, captioned), lead={1: 7})
    assert view.texts[1] == "python\nprint(1)"
    _at(view, 1, "print")
    assert view.selected_markdown() == "```python\nprint\n```"
    view.select_all()
    assert view.selected_markdown() == source
    # Read at each copy: a stream that says no lead any more is followed at the next one.
    says.copy_lead = {}
    _at(view, 1, "python\nprint")
    assert view.selected_markdown() == "```python\npython\nprint\n```"


def test_a_stream_view_has_a_block_with_no_span_as_text() -> None:
    source = "alpha\n\n```python\nx\n```\n"
    stream = MarkdownStream(THEME, math=True)
    stream.append(source)
    stream.close()
    view, _ = _streamed(source, sources=(stream.sources[0], None))
    assert view.source_of(1) is None
    view.select_all()
    assert view.selected_markdown() == "alpha\n\nx"  # the code block's text: it has no span


def test_a_stream_views_reader_options_are_read_from_its_stream() -> None:
    view = TypesetStreamView(MarkdownStream(THEME, reader=READER))
    assert view._copy_reader() == READER
    assert TypesetView(theme=THEME, reader=READER)._copy_reader() == READER
    assert TypesetView(theme=THEME)._copy_reader() is None


# --- 12. line ends ----


def test_a_crlf_part_keeps_its_line_ends_whole_and_writes_new_ones_as_lf() -> None:
    crlf = "alpha **one**\r\n\r\n- item *two*\r\n- last\r\n"
    host, joined = _host(crlf, "tail\r\n")
    string = _string(joined)
    for view in (host, string):
        view.select_all()
    # A whole piece keeps its `\r\n`; the blank line between pieces is the library's, an `\n`.
    want = "alpha **one**\r\n\n- item *two*\r\n- last\r\n\ntail\r\n"
    assert host.selected_markdown() == string.selected_markdown() == want
    for view in (host, string):
        _at(view, 0, "pha", "on")
    assert host.selected_markdown() == string.selected_markdown() == "pha **on**"
    for view in (host, string):
        view.select(((_of(view, "item"), 2), (_of(view, "last"), 2)))
    assert host.selected_markdown() == string.selected_markdown()
    assert host.selected_markdown() == "- em *two*\n- la"  # a piece written anew has `\n`


# --- what the ask asked to be looked at ----


def _demoted(levels: int) -> Theme:
    """pptmstr's `demoted(n)`: each heading takes the style of the one `levels` lower, kind kept."""
    blocks = dict(THEME.blocks)
    for level in range(1, 7):
        lower = BlockKind[f"HEADING_{min(6, level + levels)}"]
        blocks[BlockKind[f"HEADING_{level}"]] = THEME.blocks[lower]
    return dataclasses.replace(THEME, blocks=blocks)


def _demoted_copy(source: str, parsed: int, shown: int, first: int, last: int) -> str:
    document = parse_markdown(source, _demoted(parsed), math=True)
    view = TypesetView(theme=_demoted(shown), math=True)
    view.set_document(document.blocks, copy_source=CopySource(source, document.sources))
    view.select(((0, first), (0, len(view.texts[0]) - last)))
    return view.selected_markdown()


def test_a_demoted_headings_marks_come_from_the_blocks_own_style() -> None:
    """
    A heading set as another level (pptmstr's `demoted`) keeps its `kind` and takes that level's
    style. Its marks are told from the block's own style, whatever the theme the view has: H1 is
    bold, so its bold has no mark; H6 is italic, so its italic has none. (0.5.0 told them from the
    view's theme, and `(5, 0)` gave `# pha *bold* it en`.)
    """
    source = "# alpha **bold** *it* end\n"
    results = {
        (parsed, shown): _demoted_copy(source, parsed, shown, 2, 1)
        for parsed, shown in ((0, 0), (5, 5), (5, 0), (0, 5))
    }
    assert results[0, 0] == "# pha bold *it* en"  # H1 is bold, so its bold has no mark
    assert results[5, 5] == "# pha **bold** it en"  # H6 is italic, so its italic has none
    assert results[5, 0] == results[5, 5] == "# pha **bold** it en"  # H6's blocks, H1's theme
    assert results[0, 5] == results[0, 0] == "# pha bold *it* en"  # and the other way round


def test_a_demoted_heading_with_a_link_and_code_is_told_from_its_own_style_in_any_view() -> None:
    source = "## see **[the docs](http://a.b)** and `code` or *it* here\n"
    for parsed in (0, 1, 4):
        want = _demoted_copy(source, parsed, parsed, 2, 3)
        for shown in (0, 1, 4, 5):
            assert _demoted_copy(source, parsed, shown, 2, 3) == want
        # A string-fed view reads the source in its own theme, and agrees with the blocks parsed
        # with it: nothing there reads the block's style differently.
        string = TypesetView(theme=_demoted(parsed), math=True)
        string.set_document(source)
        string.select(((0, 2), (0, len(string.texts[0]) - 3)))
        assert string.selected_markdown() == want
    # Pinned: demoted by 0 the heading is H2, bold, so its bold has no mark and its italic has
    # `*`; demoted by 4 it is H6, italic, so its italic has none and its bold is written.
    assert _demoted_copy(source, 0, 5, 2, 3) == "## e [the docs](http://a.b) and `code` or *it* h"
    assert _demoted_copy(source, 4, 0, 2, 3) == "## e [**the docs**](http://a.b) and `code` or it h"


def test_a_copy_never_raises_for_a_theme_whose_validation_a_replaced_block_would_fail() -> None:
    """
    The marks of a block set in another theme are told without building a `Theme` (whose
    `__post_init__` checks every block against `inline_code_step` and can raise). Here the view's
    step is as large as the small parse theme's headings: 0.5.1's first build raised ValueError
    from Ctrl+C, 0.5.0 returned a string.
    """
    small = Theme.build(8.0)
    step = -small.style(BlockKind.PARAGRAPH).font.size
    shown = dataclasses.replace(Theme.build(16.0), inline_code_step=step)
    source = "# alpha **bold** *it* end\n"
    parsed = dataclasses.replace(
        small,
        blocks={
            **small.blocks,
            **{
                BlockKind[f"HEADING_{n}"]: small.blocks[BlockKind[f"HEADING_{min(6, n + 5)}"]]
                for n in range(1, 7)
            },
        },
    )
    document = parse_markdown(source, parsed, math=True)
    view = TypesetView(theme=shown, math=True)
    view.set_document(document.blocks, copy_source=CopySource(source, document.sources))
    view.select(((0, 2), (0, len(view.texts[0]) - 1)))
    assert view.selected_markdown() == "# pha **bold** it en"  # H6's italic base, as the block says


def test_a_stream_views_live_blocks_take_their_marks_from_their_own_face() -> None:
    """
    A stream whose `live_theme` sets a kind in another face than `theme`: its unfinished block is
    set against the live style, so its marks come from that face (0.5.0 told them from `theme`'s
    and copied `pha it ***bold*** en`). Here the live paragraph is italic, so italic has no mark
    and bold-italic, the only run, has `**`.
    """
    base = Theme.build()
    para = base.style(BlockKind.PARAGRAPH)
    italic = dataclasses.replace(para, font=FontSpec(Face.PROSE_ITALIC, para.font.size))
    live = dataclasses.replace(base, blocks={**base.blocks, BlockKind.PARAGRAPH: italic})
    stream = MarkdownStream(base, live_theme=live)
    stream.append("alpha *it* **bold** end")  # no newline: the block stays live
    view = TypesetStreamView(stream)
    view.select(((0, 2), (0, len(view.texts[0]) - 1)))
    assert view.selected_markdown() == "pha it **bold** en"


# --- the selection helpers a host may call ----


def test_selected_source_uses_the_map_and_an_explicit_source_still_means_that_source() -> None:
    host, joined = _host(FIRST, SECOND)
    _at(host, _of(host, "Some"), "bold", "end", None)
    assert host.selected_source().startswith("Some **bold *both* it**")
    start, stop = _of(host, "Head"), _of(host, "first")
    host.select(((start, 0), (stop, 2)))
    assert host.selected_source() == joined[: joined.index("2. second")]
    assert host.selected_source(joined) == ""  # no `source_of` here: the argument is `source`'s
    document = parse_markdown(FIRST, THEME, math=True)
    held = TypesetView(theme=THEME, math=True)
    held.set_document(document)
    held.select_all()
    assert held.selected_source(FIRST) == FIRST
    assert held.selected_source() == ""


def test_a_selection_that_takes_no_block_is_nothing_in_a_view_with_a_source() -> None:
    for view in (_string(FIRST), _host(FIRST)[0]):
        view.select(
            ((0, len(view.texts[0])), (1, 0))
        )  # the end of one block, the start of the next
        assert view.selected_blocks() == ()
        assert view.selected_markdown() == ""


# --- 9. what the review of the first version found ----


def test_a_link_whose_text_has_a_parenthesis_is_written_once() -> None:
    view = _read("see [f(x) docs](http://a.b) now\n", READER)
    assert view.texts[0] == "see f(x) docs (http://a.b) now"
    _at(view, 0, "f(x)", "no")
    assert view.selected_markdown() == "[f(x) docs](http://a.b) no"
    # A text that already ends in the destination: the last one is the reader's.
    view = _read('[a (http://a.b)](http://a.b) and [b (c)](http://x.y "t") end\n', READER)
    assert view.texts[0] == 'a (http://a.b) (http://a.b) and b (c) (http://x.y "t") end'
    view.select_all()
    assert (
        view.selected_markdown() == '[a (http://a.b)](http://a.b) and [b (c)](http://x.y "t") end\n'
    )
    _at(view, 0, "a (", "an")
    assert view.selected_markdown() == "[a (http://a.b)](http://a.b) an"


def test_a_second_link_to_a_target_has_its_own_title_not_the_firsts() -> None:
    view = _read('[a](http://t "x") and [b](http://t) end\n', READER)
    assert view.texts[0] == 'a (http://t "x") and b (http://t) end'
    _at(view, 0, "a", "en")
    assert view.selected_markdown() == '[a](http://t "x") and [b](http://t) en'
    _at(view, 0, "b", "en")
    assert view.selected_markdown() == "[b](http://t) en"


def test_a_backslash_that_ends_a_line_is_one_backslash_and_a_break() -> None:
    view = _read("C:\\dir\\\nnext\n", READER)
    assert view.texts[0] == "C:\\dir\\\nnext"
    view.select(((0, 3), (0, 11)))
    got = view.selected_markdown()
    assert got == "dir\\\nnex"
    again = parse_markdown(got, THEME, reader=READER).blocks[0]
    assert isinstance(again, MarkdownText) and again.text == "dir\\\nnex"
    # Whole, and ending after the break: the backslash is the reader's, and stays.
    view.select(((0, 3), (0, 8)))
    assert view.selected_markdown() == "dir\\\n"
    # A break the writer made with spaces has no backslash of its own to keep.
    view = _read("one  \ntwo\n", READER)
    assert view.texts[0] == "one\ntwo"
    view.select(((0, 1), (0, 6)))
    again = parse_markdown(view.selected_markdown(), THEME, reader=READER).blocks[0]
    assert isinstance(again, MarkdownText) and again.text == "ne\ntw"


def test_a_fence_split_in_two_blocks_is_given_once_whole_when_both_are_in_whole() -> None:
    source = "before\n\n```python\nprint(1)\n```\n\nafter\n"
    document = parse_markdown(source, THEME)
    fence = document.sources[1]
    warning = MarkdownCode(
        THEME.style(BlockKind.CODE), "Warning: not run"
    )  # the host's, for the fence
    blocks = [document.blocks[0], warning, document.blocks[1], document.blocks[2]]
    sources = [document.sources[0], fence, fence, document.sources[2]]
    view = TypesetView(theme=THEME)
    view.set_document(blocks, copy_source=CopySource(source, sources, whole=frozenset({1, 2})))
    view.select(((1, 4), (2, 3)))  # from the middle of the warning into the code
    assert view.selected_markdown() == "```python\nprint(1)\n```\n"
    view.select(((0, 2), (3, 3)))
    assert view.selected_markdown() == "fore\n\n```python\nprint(1)\n```\n\naft"
    # Not in `whole`, the real block is lost: the doc says "the same span AND in `whole`".
    loose = TypesetView(theme=THEME)
    loose.set_document(blocks, copy_source=CopySource(source, sources))
    loose.select(((1, 4), (2, 3)))
    assert "print(1)" not in loose.selected_markdown()


def test_whole_given_as_a_generator_is_kept() -> None:
    copy = CopySource("x", [None], whole=(i for i in [0]))
    assert copy.whole == frozenset({0})


def test_a_block_with_no_span_and_no_text_adds_no_blank_line() -> None:
    source = "alpha\n\nomega\n"
    document = parse_markdown(source, THEME)
    empty = MarkdownText(BlockKind.PARAGRAPH, PARA, "")
    view = TypesetView(theme=THEME)
    view.set_document(
        [document.blocks[0], empty, document.blocks[1]],
        copy_source=CopySource(source, [document.sources[0], None, document.sources[1]]),
    )
    view.select_all()
    assert view.selected_markdown() == "alpha\n\nomega\n"
    view.select(((0, 2), (2, 3)))
    assert view.selected_markdown() == "pha\n\nome"
    view.set_document(
        [document.blocks[0], empty], copy_source=CopySource(source, [document.sources[0], None])
    )
    view.select_all()
    assert view.selected_markdown() == "alpha\n"


def test_a_block_view_needs_the_reader_its_blocks_were_read_with_for_the_reader_aware_copy() -> (
    None
):
    source = "see C:\\_work\\*.log end\n"
    document = parse_markdown(source, THEME, reader=READER)
    copy = CopySource(source, document.sources)
    without = TypesetView(theme=THEME)  # no reader: escaped as for CommonMark
    without.set_document(document.blocks, copy_source=copy)
    _at(without, 0, "C:", "wor")
    assert without.selected_markdown() == "C:\\\\\\_wor"
    for given in (
        TypesetView(theme=THEME, reader=READER),
        TypesetView(theme=THEME),
    ):
        given.set_document(
            document.blocks, copy_source=copy, **({} if given.reader else {"reader": READER})
        )
        _at(given, 0, "C:", "wor")
        assert given.selected_markdown() == "C:\\_wor"
