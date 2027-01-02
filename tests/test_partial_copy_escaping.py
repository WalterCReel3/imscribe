r"""
A partial copy escapes only what the view's reader would read as a mark (0.5.2).

`selection_markdown` under a non-default `ReaderOptions` writes a character
bare where that reader reads it as text, and protected where it would read a
mark: a backslash, or the numeric character reference `&#N;` under
`backslashes_as_written`, where a backslash would be set as text (dq-a22ee3fbdc34).
Under no options, or `ReaderOptions()`, it writes what 0.5.1 wrote. Four groups.

1.  **What each option leaves bare and what it protects**, on exact strings.
2.  **Typed backslashes**, and a character after a backslash that is before
    the selection (`\<https://x>` selected from its `<`).
3.  **The default reader is the writing 0.5.1 had**, byte for byte (the
    expected strings are what 0.5.1 at `382765c` wrote for the same calls).
4.  **The round trip**: the copy of `[i, j)`, read by the same reader, is one
    block with the text `block.text[i:j]`.

Pure Python: nothing here draws, so nothing is skipped without the library.
"""

from __future__ import annotations

import pytest

from imscribe.theme import Theme
from imscribe.typeset_markdown import (
    MarkdownText,
    ReaderOptions,
    parse_markdown,
    selection_markdown,
)

THEME = Theme.build()

R = ReaderOptions(
    html_as_text=True,
    images_as_text=True,
    keep_glob_stars=True,
    backslashes_as_written=True,
    show_link_destinations=True,
)
HTML = ReaderOptions(html_as_text=True)
GLOB = ReaderOptions(keep_glob_stars=True)
BACKSLASH = ReaderOptions(backslashes_as_written=True)
ALONE = {"html": HTML, "glob": GLOB, "backslash": BACKSLASH}
NAMES = {id(R): "R", id(HTML): "html", id(GLOB): "glob", id(BACKSLASH): "backslash"}


def _block(source: str, reader: ReaderOptions | None) -> MarkdownText:
    (block,) = parse_markdown(source, THEME, reader=reader).blocks
    assert isinstance(block, MarkdownText)
    return block


def _copy(
    source: str,
    selected: str,
    reader: ReaderOptions | None,
    read: ReaderOptions | None = None,
) -> str:
    """`selected` out of `source`'s block, copied under `reader`; read under `read` if given."""
    block = _block(source, reader if read is None else read)
    start = block.text.index(selected)
    return selection_markdown(block, start, start + len(selected), THEME, "", reader)


def _name(reader: ReaderOptions | None) -> str:
    return NAMES.get(id(reader), "default")


# --- 1. what each option leaves bare and what it protects ----
#
# (source, the selected text, reader, the copy). `&#42;` in a source is a
# literal `*` the reader does not read as a mark; `&lt;` a literal `<`.

GLOBS = "Select close_run and rm **/*.py here."
BOLD_STAR = "a **rm src/&#42;** b"

CASES = [
    # identifiers: the parser never reads `_` as emphasis
    (GLOBS, "close_run and rm **/*.py", R, "close_run and rm **/*.py"),
    (
        "call close_run(x) or my_var_2 now",
        "close_run(x) or my_var_2",
        R,
        "close_run(x) or my_var_2",
    ),
    (
        "call close_run(x) or my_var_2 now",
        "close_run(x) or my_var_2",
        HTML,
        "close_run(x) or my_var_2",
    ),
    (
        "call close_run(x) or my_var_2 now",
        "close_run(x) or my_var_2",
        GLOB,
        "close_run(x) or my_var_2",
    ),
    (
        "call close_run(x) or my_var_2 now",
        "close_run(x) or my_var_2",
        BACKSLASH,
        "close_run(x) or my_var_2",
    ),
    # a glob star, by the reader's own rule; the selection's edge counts as a space
    (GLOBS, "**/*.py", R, "**/*.py"),
    (GLOBS, "**/*.py", GLOB, "**/*.py"),
    (GLOBS, "**/*.py", HTML, "\\*\\*/\\*.py"),
    (GLOBS, "**/*.py", BACKSLASH, "&#42;&#42;/&#42;.py"),
    # `<tag>` is text under html_as_text, and protected without it
    ("a &lt;tag> b", "<tag>", R, "<tag>"),
    ("a &lt;tag> b", "<tag>", HTML, "<tag>"),
    ("a &lt;tag> b", "<tag>", GLOB, "\\<tag>"),
    ("a &lt;tag> b", "a <tag> b", BACKSLASH, "a &#60;tag> b"),
    # an autolink-looking literal stays protected, with `html_as_text` too
    ("a &lt;https://x> b", "<https://x>", R, "&#60;https://x>"),
    ("a &lt;https://x> b", "<https://x>", HTML, "\\<https://x>"),
    ("a &lt;me@x.org> b", "<me@x.org>", R, "&#60;me@x.org>"),
    ("a &lt;me@x.org> b", "<me@x.org>", HTML, "\\<me@x.org>"),
    # a `*` that would open emphasis: `&#42;` under R, `\*` where a backslash reads
    ("a &#42;b&#42; c", "a *b* c", R, "a &#42;b&#42; c"),
    ("a &#42;b&#42; c", "a *b* c", GLOB, "a \\*b\\* c"),
    ("a &#42;b&#42; c", "a *b* c", HTML, "a \\*b\\* c"),
    ("a &#42;b&#42; c", "a *b* c", BACKSLASH, "a &#42;b&#42; c"),
    ("say &#42;b and c", "*b and c", R, "&#42;b and c"),
    # a glob star at the inner edge of a bold run: the mark written against it
    (BOLD_STAR, "rm src/*", R, "**rm src/&#42;**"),
    (BOLD_STAR, "rm src/*", GLOB, "**rm src/\\***"),
    # a `*` with white space on both sides marks nothing, under any reader
    ("2 * 3 = 6", "2 * 3", R, "2 * 3"),
    ("2 * 3 = 6", "2 * 3", HTML, "2 * 3"),
    ("2 * 3 = 6", "2 * 3", GLOB, "2 * 3"),
    ("2 * 3 = 6", "2 * 3", BACKSLASH, "2 * 3"),
    # `~` marks nothing in a run shorter than three
    ("run ~/x now", "~/x", R, "~/x"),
    ("run ~/x now", "~/x", HTML, "~/x"),
    ("a ~~~ b", "a ~~~ b", R, "a &#126;&#126;&#126; b"),
    ("a ~~~ b", "a ~~~ b", HTML, "a \\~\\~\\~ b"),
    # `|` outside a table, `[` outside a link, `]` not followed by `(` or `:`
    ("a | b c", "a | b", R, "a | b"),
    ("a | b c", "a | b", HTML, "a | b"),
    ("x a[0] y", "a[0]", R, "a[0]"),
    ("x a[0] y", "a[0]", GLOB, "a[0]"),
    ("a &#93;(y) c", "](y)", R, "&#93;(y)"),
    ("a &#93;(y) c", "](y)", HTML, "\\](y)"),
    # line starts: a mark only before a space or the line's end
    ("go --force now", "--force", R, "--force"),
    ("#tag here", "#tag", R, "#tag"),
    ("1.5 x", "1.5", R, "1.5"),
    ("go --force now", "--force", HTML, "--force"),
    ("#tag here", "#tag", GLOB, "#tag"),
    ("1.5 x", "1.5", BACKSLASH, "1.5"),
    ("&#45; x", "- x", R, "&#45; x"),
    ("&#35; x", "# x", R, "&#35; x"),
    ("1&#46; x", "1. x", R, "1&#46; x"),
    ("&gt; x", "> x", R, "&#62; x"),
    ("&#45; x", "- x", HTML, "\\- x"),
    ("&#35; x", "# x", GLOB, "\\# x"),
    ("1&#46; x", "1. x", HTML, "1\\. x"),
    ("&gt; x", "> x", HTML, "\\> x"),
    # a line of only `_`, `*`, `-` or `=` is a rule or an underline: its first mark is protected
    ("a ___ b", "___", R, "&#95;__"),
    ("a ___ b", "___", GLOB, "\\___"),
    ("a _ _ _ b", "_ _ _", R, "&#95; _ _"),
    ("a _ _ _ b", "_ _ _", GLOB, "\\_ _ _"),
    ("a *** b", "***", R, "&#42;&#42;&#42;"),
    ("a *** b", "***", GLOB, "\\*\\*\\*"),
    ("a * * * b", "* * *", R, "&#42; * *"),
    ("a * * * b", "* * *", GLOB, "\\* * *"),
    ("a __ b", "__", R, "__"),
    ("a_b_c", "a_b_c", GLOB, "a_b_c"),
]


@pytest.mark.parametrize(
    ("source", "selected", "reader", "expected"),
    CASES,
    ids=[f"{n}-{_name(c[2])}-{c[1]!r}" for n, c in enumerate(CASES)],
)
def test_a_selection_is_copied_with_only_the_marks_the_reader_would_read(
    source: str, selected: str, reader: ReaderOptions, expected: str
) -> None:
    assert _copy(source, selected, reader) == expected


def test_the_brief_example_copies_as_it_reads() -> None:
    copy = _copy(GLOBS, "close_run and rm **/*.py", R)
    assert copy == "close_run and rm **/*.py"
    assert _block(copy, R).text == "close_run and rm **/*.py"


@pytest.mark.parametrize("reader", [R, GLOB], ids=["R", "glob"])
@pytest.mark.parametrize("selected", ["___", "_ _ _", "***", "* * *"])
def test_a_selection_that_is_only_a_rule_reads_back_as_text(
    selected: str, reader: ReaderOptions
) -> None:
    copy = _copy(f"a {selected} b", selected, reader)
    assert _block(copy, reader).text == selected


# --- 2. typed backslashes ----


@pytest.mark.parametrize(
    ("source", "selected", "reader", "expected"),
    [
        # a typed backslash and the character it sets stay as written
        ("C:\\_work\\*.log now", "C:\\_work\\*.log", R, "C:\\_work\\*.log"),
        ("C:\\_work\\*.log now", "C:\\_work\\*.log", BACKSLASH, "C:\\_work\\*.log"),
        ("C:\\work\\new x", "C:\\work\\new", BACKSLASH, "C:\\work\\new"),
        ("a \\<b> c", "a \\<b> c", BACKSLASH, "a \\<b> c"),
        # the reader that does not set them read `\_` and `\*` as `_` and `*`
        ("C:\\_work\\*.log now", "C:_work*.log", GLOB, "C:_work*.log"),
        ("C:\\_work\\*.log now", "C:_work*.log", HTML, "C:_work\\*.log"),
        # hole B: the selection starts after the typed backslash, so `<` is
        # not the second of a pair; bare it would read as an autolink or HTML
        ("a \\<https://x> b", "<https://x>", R, "&#60;https://x>"),
        ("a \\<https://x> b", "<https://x>", BACKSLASH, "&#60;https://x>"),
        ("a \\<b> c", "<b>", BACKSLASH, "&#60;b>"),
        ("a \\<b> c", "<b>", R, "<b>"),
    ],
)
def test_a_backslash_as_written(
    source: str, selected: str, reader: ReaderOptions, expected: str
) -> None:
    assert _copy(source, selected, reader) == expected


@pytest.mark.parametrize("reader", [R, BACKSLASH], ids=["R", "backslash"])
def test_a_character_after_a_backslash_before_the_selection_does_not_read_as_a_mark(
    reader: ReaderOptions,
) -> None:
    copy = _copy("a \\<https://x> b", "<https://x>", reader)
    (block,) = parse_markdown(copy, THEME, reader=reader).blocks
    assert isinstance(block, MarkdownText)
    assert block.text == "<https://x>"
    assert not block.links


# --- 3. the default reader is 0.5.1's writing ----
#
# The strings are what imscribe 0.5.1 (`382765c`) wrote for these calls, taken
# by running it on the same sources before the fix.

DEFAULTS = [
    (GLOBS, "close_run and rm **/*.py", "close\\_run and rm \\*\\*/\\*.py"),
    (GLOBS, "**/*.py", "\\*\\*/\\*.py"),
    (
        "call close_run(x) or my_var_2 now",
        "close_run(x) or my_var_2",
        "close\\_run(x) or my\\_var\\_2",
    ),
    ("a &lt;tag> b", "<tag>", "\\<tag\\>"),
    ("a &lt;https://x> b", "<https://x>", "\\<https://x\\>"),
    ("2 * 3 = 6", "2 * 3", "2 \\* 3"),
    ("a | b c", "a | b", "a \\| b"),
    ("x a[0] y", "a[0]", "a\\[0\\]"),
    ("a &#93;(y) c", "](y)", "\\](y)"),
    ("go --force now", "--force", "\\--force"),
    ("#tag here", "#tag", "\\#tag"),
    ("1.5 x", "1.5", "1\\.5"),
    ("&#45; x", "- x", "\\- x"),
    ("&#35; x", "# x", "\\# x"),
    ("1&#46; x", "1. x", "1\\. x"),
    ("&gt; x", "> x", "\\> x"),
    ("a &#42;b&#42; c", "a *b* c", "a \\*b\\* c"),
    ("say &#42;b and c", "*b and c", "\\*b and c"),
    (BOLD_STAR, "rm src/*", "**rm src/\\***"),
    ("run ~/x now", "~/x", "\\~/x"),
    ("a ~~~ b", "a ~~~ b", "a \\~\\~\\~ b"),
    ("C:\\_work\\*.log now", "C:_work*.log", "C:\\_work\\*.log"),
]


@pytest.mark.parametrize("reader", [None, ReaderOptions()], ids=["none", "ReaderOptions()"])
@pytest.mark.parametrize(
    ("source", "selected", "expected"), DEFAULTS, ids=[repr(case[1]) for case in DEFAULTS]
)
def test_the_default_reader_copies_as_0_5_1_did(
    source: str, selected: str, expected: str, reader: ReaderOptions | None
) -> None:
    assert _copy(source, selected, reader) == expected


@pytest.mark.parametrize("reader", [None, ReaderOptions()], ids=["none", "ReaderOptions()"])
def test_the_default_reader_escapes_a_backslash_as_0_5_1_did(reader: ReaderOptions | None) -> None:
    # Read with the options, copied without (`tests/test_copy_source.py` does the same).
    assert _copy("C:\\_work\\*.log now", "C:\\_work\\*.log", reader, read=R) == (
        "C:\\\\\\_work\\\\\\*.log"
    )
    assert _copy("a \\<b> c", "<b>", reader, read=BACKSLASH) == "\\<b\\>"


# --- 4. the round trip ----

SAMPLES = [
    "run a_b and **/*.py now",
    "a &lt;tag> b &lt;https://x> c",
    "C:\\_work\\*.log x \\<b> y",
    "x **rm s&#42;** y *it* z",
    "see [site](http://a.b) and a*b* x",
    "a &#42;b&#42; 2 * 3 ~/x a | b [0]",
    "--force #tag 1.5 &gt; y ~~~",
    "&#35; x &#93;(y) a]",
    "&#45; x and --y",
]


def _whole_links_only(block: MarkdownText, start: int, end: int) -> bool:
    return all(
        end <= link.start or link.end <= start or (start <= link.start and link.end <= end)
        for link in block.links
    )


@pytest.mark.parametrize("name", ["R", *ALONE], ids=str)
@pytest.mark.parametrize("source", SAMPLES, ids=range(len(SAMPLES)))
def test_the_copy_of_any_selection_reads_back_as_the_selection(source: str, name: str) -> None:
    reader = R if name == "R" else ALONE[name]
    block = _block(source, reader)
    text = block.text
    failures = []
    for start in range(len(text)):
        if text[start].isspace():
            continue
        for end in range(start + 1, len(text) + 1):
            if text[end - 1].isspace() or not _whole_links_only(block, start, end):
                continue
            copy = selection_markdown(block, start, end, THEME, "", reader)
            again = parse_markdown(copy, THEME, reader=reader).blocks
            if not (
                len(again) == 1
                and isinstance(again[0], MarkdownText)
                and again[0].text == text[start:end]
            ):
                failures.append((text[start:end], copy, [getattr(b, "text", b) for b in again]))
    assert (
        not failures
    ), f"{name}: {len(failures)} selections of {text!r} do not read back, first: {failures[:3]}"
