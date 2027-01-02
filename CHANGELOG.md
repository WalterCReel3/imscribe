# Changelog

Notable changes to imscribe. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). This file begins at
the first change after 0.2.0; earlier history is in `docs/status.md`,
`docs/decisions.md` and the git log.

## [Unreleased]

## [0.5.2] - unreleased

A fix to 0.5.1's Markdown copy, on the tag `v0.5.2`, **which is the owner's to
push**. Nothing here is released. No name in `__all__` is added or changed and
`requires_dist` is as in 0.5.1; no option is added either: the fix is in how the
existing `ReaderOptions` are honoured by a partial copy.

### Fixed

- A partial Markdown copy (`selection_markdown`, so `TypesetView.selected_markdown`
  and Ctrl+C) escaped every Markdown character in the text it took, whatever
  `reader=` the view was built with, so the same words copied differently
  depending on whether the selection reached both ends of the block: under a
  reader with `keep_glob_stars`, `close_run and rm **/*.py` copied as
  `close\_run and rm \*\*/\*.py` from inside a block and verbatim from a whole
  one. Under a non-default `ReaderOptions` a character is now escaped only where
  that reader would read it as a mark:
  - `_` stays bare, because imscribe never reads it as emphasis; the one
    exception is a line of nothing but three or more `_` (spaces allowed), whose
    first `_` is protected, being a thematic break.
  - A `*` stays bare where `keep_glob_stars` keeps its run as text, or where
    white space (or the selection's edge) is on both sides and it does not begin
    a line; a `*` written against an emphasis mark is protected.
  - `<` stays bare under `html_as_text` unless an autolink could begin there.
    `>` is escaped only at a line start.
  - `~` is escaped only in a run of three or more; `|` only in a table cell or
    in a block whose text has a line end; `[` only inside a link's text; `]`
    only inside a link's text or before `(` or `:`.
  - A `#` run, `-`, `+`, or `1.` / `1)` at a line start is escaped only before
    a space, tab or line end (so `--force`, `#tag` and `1.5` stay bare), and so
    is the first `=` or `-` of a line of only those (a setext underline).
  - `$` stays bare when the view reads with math off (`TypesetView` passes its own
    setting, and pptmstr reads with math off), so `costs $5` copies as it is; it is
    protected when math is on, and by the public `selection_markdown`, which is not
    told the setting and so protects it.
  - A backtick run shorter than three stays bare when it is the only run of its
    length in the selection and the selection holds no code (a lone backtick in
    ``a ` b``); otherwise it is protected, because a code span's delimiters could pair
    with it, or three at a line start could open a fence.
  - A backslash is still escaped (unless `backslashes_as_written` shows it).

  The property held by the tests: parsing the copy with the same reader gives
  the text that was selected, with the exceptions under **Limits**.
- **Under `backslashes_as_written`** a backslash is shown, so it cannot protect
  anything; a character that needs protection is written as a numeric
  character reference (`&#42;`), which every reader reads back as the bare
  character. That includes the `*` that 0.5.1 protected with a backslash under
  that option (the copy read back with the backslash shown).
- **Unchanged:** with `reader` `None` or `ReaderOptions()` (the reading there has
  always been) a copy is byte for byte what 0.5.1 wrote. Any other reader
  switches the rule, including one that changes no inline reading
  (`show_fence_info` alone). An `&` that begins an entity stays protected under
  every reader, so under `backslashes_as_written` it is `&#38;`; `$` and the
  backtick stay protected wherever the rules above do not leave them bare (under
  `backslashes_as_written`, `&#36;` and `&#96;`).
- **Limits:** the round trip does not hold in five cases, and none is fixed
  here.
  - Under `show_link_destinations` a link always writes its whole
    `](destination)`, so a selection that cuts a link does not read back as the
    selection (as in 0.5.1); the property holds for selections that contain no
    part of a link, or whole links.
  - Under `keep_glob_stars`, a selection whose bold or italic run starts or ends
    against `/`, against `.` followed by a non-space, or between letters or
    digits: the emphasis mark itself is read as a glob star (the documented
    limit of `markdown_rules._written_stars`), so it copies and reads back as in
    0.5.1, unchanged.
  - Backtick runs are judged over the whole selected text, so a pair of single
    backticks split across a bold or link boundary could still pair up in the copy
    and read back as code. That is implausible in real text and is left unguarded.
  - Where the selected text holds a run of two or more spaces, or a space at a
    line start (as left by a dropped image or raw HTML), it reads back as one
    space; as in 0.5.1, and `selection_markdown`'s docstring already lists
    white-space runs as lost.
  - Under `backslashes_as_written`, a shown backslash just before a closing
    emphasis mark is paired with the mark by the reader; as in 0.5.1.

## [0.5.1] - unreleased

A fix to 0.5.0's Markdown copy, on the tag `v0.5.1`, **which is the owner's to
push**. No name in `__all__` is added or changed (one method, `Theme.face_over`, is
added to `Theme`); `requires_dist` is as in 0.5.0.

### Fixed

- A partial Markdown copy of a heading set as another level (pptmstr's
  `demoted(n)`: the kind is kept and the style is another level's) told its
  emphasis marks from the **view's** theme and not from the block's own style,
  so a block parsed with one theme and shown in another got its bold and italic
  marks from the wrong base (`# alpha **bold** *it* end` parsed demoted by 5
  and shown in a theme demoted by 0 copied as `# pha *bold* it en`; it is now
  `# pha **bold** it en`). `selection_markdown` takes the base face from
  `block.style` (through the new `Theme.face_over(base, emphasis)`, which
  `Theme.face_for` calls; it builds no `Theme`, so Ctrl+C cannot raise).
  **Scope:** a string-fed view, and a block view whose blocks were set in the
  view's own theme, copy byte for byte as 0.5.0 did; blocks set in another
  theme (demoted headings, a stream's live blocks under a `live_theme` with
  other faces) now take their marks from their own face. This covers the
  per-kind base face only: a parse theme with a different `faces` table is
  still read against the view's. A table's cells are as they were.

### Known limits (not changed in 0.5.1, older than it)

- A table's cells are copied with the view theme's PARAGRAPH marks, though they
  are set in the TABLE style: under a theme whose TABLE face differs from
  PARAGRAPH's (pptmstr's `Prose=Monospace` with `Tables=Proportional`) emphasis
  in a partly copied cell is lost.
- With an all-monospace prose face (`Faces.mono()`) a partial copy writes every
  run as a code span, not only bold.

## [0.5.0] - unreleased

The version is the lead's choice, because the release adds public API
(`CopySource`, `copy_source=`, a `selection_markdown` argument, two stream
attributes); it stays reversible until the tag `v0.5.0` is pushed, and **the
tag is the owner's to push**. Nothing here is on PyPI. `requires_dist` is as
in 0.4.0 (the imgui-bundle and imtypeset pins do not move: nothing here
touches drawing).

### Added

- `imscribe.typeset_markdown.CopySource` (also `imscribe.CopySource`): the
  Markdown a view of blocks a host made is copied from. `text` is the
  Markdown, `sources[i]` is block `i`'s `BlockSource` in it or `None`, `whole`
  names blocks a copy always takes as their span's text, and `lead[i]` is how
  many characters at the start of block `i`'s text the host added (a caption
  before a code block's lines). A frozen value; its sequences are copied.
- `TypesetView.set_document(blocks, copy_source=CopySource(...))`. The map is
  for copying only: `selected_markdown()` and `selected_source()` read it and
  nothing else does (`source`, `source_of`, `block_source`, `host_for` and
  `TypesetDiffFences`, and a theme change are as they were). **Every
  `set_document` replaces it**, with the one given or with none, even for
  blocks that are the ones on show; `set_theme(theme, document)` drops it. A
  wrong one (`TypeError`: not a `CopySource`, or given with a string or a
  `Description`; `ValueError`: `sources` not as long as the blocks, a `whole`
  or `lead` number that is no block's, a negative `lead`) is refused with the
  view as it was. **Give the view the `reader=` its blocks were parsed
  with** (`TypesetView(..., reader=R)` or `set_document(reader=R)`): the
  reader-aware copy reads the view's reader, and a view without it escapes as
  for CommonMark. A block that stands for a source another block has (a
  caption block before the fence's code) takes the same span **and** goes in
  `whole`.
- `selection_markdown(..., reader=None)`: the `ReaderOptions` the block was
  read with. `TypesetView` passes its `reader` and `TypesetStreamView` its
  stream's.
- `TypesetStreamView` reads `copy_whole` and `copy_lead` from its stream,
  where the stream has them (the same meanings as `CopySource.whole` and
  `.lead`), at each copy.
- The same per-block rules for every view, with or without a map: a hosted
  block, a block that is not exactly one of the four block types (a host's
  subclass), and a block in `whole` are copied as their span's text, whole or
  not; a block with no span is its selected text, a blank line from its
  neighbours, and no longer sends the whole copy to `selected_text()` (a copy
  in which no chosen block has a span still does).

### Fixed

- A partial selection of a hosted block copied a slice of the block hidden
  behind its widget (`"```mermaid\nph TD\n```"` for a widget whose text was
  the whole fence); it now copies the block's span verbatim.
- `selected_markdown()` ignored the view's reader options. With
  `backslashes_as_written` a backslash the reader had set was written twice
  more (`C:\_work` came out as `C:\\\_work`), and with
  `show_link_destinations` a link's destination was written twice (`[site
  (http://a.b/c)](http://a.b/c)`); a link's title, shown in that
  destination, was lost. Both are written as the reader showed them now. That
  holds for a link whose text has a parenthesis (`[f(x) docs](http://a.b)`),
  for a second link to a target with its own title, and for a backslash that
  ends a line (one backslash and the break, not two backslashes).
- Blocks handed again with other source spans kept the old spans, because
  `set_document` puts back what it knew of the source when the blocks are
  equal. Fixed for the copy map only: it is replaced at every call. What
  `source_of` answers for blocks handed with `sources` is unchanged, since
  changing it would move `source_of`, which hosts read.
- Two failures under markdown-it-py 4.4.0 (what a fresh install takes) are
  fixed in the parser; both predate 0.5.0 (they failed on main too), and no
  dependency gained a cap. A paragraph, heading or cell that begins or ends
  in white space is read as 4.2.0 read it (`_trim_inline_ends`, every
  character `str.isspace` is true of, as `imtypeset` sets it). 4.4.0 keeps a
  no-break space and the rest there (#469), so a paragraph ending in one was
  described with a trailing space. 4.3.0's own `mdTrim` kept U+0085 and
  U+001C to U+001F at a block's edge, which 4.2.0 did not and the screen
  does not, and 0.5.0 drops them, as 4.2.0 did. And an unclosed fence in a
  quote no longer takes the source's unended blank last line into its range
  and its content (#516, 4.4.0): the fence's `BlockSource.span` and its
  code lines are the same under 4.2, 4.3 and 4.4 (`_leading_fence` reads it
  from the parser again, and needs no correction of its own). It is not yet
  the same for every source: a backslash, spaces and a newline (#482: a
  hard break under 4.4.0) and an HTML comment holding `--` (#478: inline
  HTML under 4.4.0) still read as 4.4.0 reads them, and a table row that
  ends in U+0085 or U+001C to U+001F is not a table under 4.3.0 and 4.4.0
  (`docs/decisions.md` has the counts and what is pending).

### Changed (development)

- The `dev` extra caps mypy: `"mypy>=1.11,<2.5"`. CI's fresh install took
  mypy 2.5.0, which reports `no-any-return` at `_record_copy` in
  `imscribe/ui/pages/diff.py` (CI run 52759952227, 2026-12-30), while the local
  gate had run 2.4.x. The cap is raised by running a new mypy locally first.
  Nothing a user installs changes: `requires_dist` is as before.
- `_record_copy` in the diff demo page holds `selected_text()` in a local
  `text: str` before returning it. Same value, no behaviour change; the line
  predates 0.5.0.

### Unchanged

- A view given a Markdown string: `selected_markdown()` writes what it wrote
  (750 random selections of three sources, compared with 0.4.0 byte for byte
  by a throwaway script when this was made; it is not kept in the tree),
  except where a reader option or a hosted block is involved (above).
- A view given blocks and no map, a `Description` view, the default
  `copy_format="text"` and a host's `copy_as` winning over both formats.
- `copy_format="markdown"` writes Markdown that reads back as the same text,
  so a character that marks something is still escaped (`1\.`, `a\_b`);
  `"text"` is for a plain-text target.

### Documented

- `imscribe.typeset_markdown.selection_markdown` has been public since 0.4.0
  (it is in that module's `__all__`, and 0.4.0's notes name it).
  `source_prefix`, which it and `selected_markdown()` use to read a source
  line's quote marks and list marker, is a public name of that module too but
  is not in its `__all__`; 0.4.0's notes left it out. Neither is in
  `imscribe.__all__`: a host reaches them by the module's path.

## [0.4.0] - 2026-12-13

The version is the lead's choice, because the release adds public API
(`handle_keys`, `selected_markdown` and `copy_format`); it stays reversible
until the tag `v0.4.0` is pushed.

### Added

- `TypesetView.handle_keys()`: answers Ctrl+A and Ctrl+C on a frame the view
  is not drawn, under the conditions `draw` applies (the view owns the
  selection, no text input is active, Ctrl is held). `TypesetDiffView` already
  had it. A host calls it once a frame in place of `draw`, never as well.
- `TypesetView.selected_markdown()`: the selection as Markdown that keeps its
  formatting (headings, emphasis, code, links, formulas, lists, quotes,
  tables). A block selected whole is its source lines verbatim; a part is
  written anew by `imscribe.typeset_markdown.selection_markdown`, whose
  docstring lists what is lost. `selected_text()` is unchanged.
- `copy_format` on `TypesetView` and `TypesetStreamView` (`COPY_FORMATS`,
  `set_copy_format`): `"markdown"` makes Ctrl+C and `copy()` write
  `selected_markdown()`. The default `"text"` writes what it always did, and
  a host's `copy_as` wins over both.

### Fixed

- The documented hang of a wrapped code line (`code_overflow="wrap"`) said "two
  ems" without saying whose. Measured at imtypeset 0.4.3: two ems of the
  theme's body (paragraph) size, rounded to a whole number of the code face's
  cells, so the code face's size does enter, only through the cell. With the
  code face's em the body's em that is 4 cells, two of its own ems; at a code
  em 1.5 times the body's, 3 cells (1.5 of its ems; 16 and 24 em units). The
  leading and the measure do not enter. Documentation and a test only.

## [0.3.0] - 2026-11-30

The version is the lead's choice, because the release adds public API
(`autoscroll=`, `imscribe.ui.autoscroll`) and changes a default; it stays
reversible until the tag `v0.3.0` is pushed.

### Added

- Dragging a selection past the top or bottom edge of the window a view is
  drawn in scrolls that window toward the mouse, and the selection extends to
  the text that comes into view. Applies to `TypesetView` (and so to
  markdown), `TypesetStreamView` and `TypesetDiffView`. The speed is
  `120 + 10 * distance` px/s past the edge (distance in pixels), at most
  1500 px/s, times `io.delta_time` (clamped to 0.1 s), so it does not depend
  on the frame rate. A mouse held still outside the edge keeps scrolling. A
  window that scrolls sideways does the same left and right. While it scrolls
  the selection is clamped to the visible part of the window, so it grows only
  to text that has come into view. The scroll is in whole pixels, ImGui
  rounding what it is given, with the fraction under a pixel carried to the
  next frame; an invalid mouse position (the mouse left the window with the
  button down) neither scrolls nor moves the selection.
- The view owns this scroll, on the window it is drawn in, because the host
  cannot see the drag. `autoscroll=False` hands it back to the host:
  `TypesetView(autoscroll=)` and `TypesetStreamView(autoscroll=)` as
  constructor arguments, and an `autoscroll` attribute on both and on
  `TypesetDiffView`. With it off the window is not scrolled and the selection
  still extends to the text under the mouse (it is not clamped). A diff drawn
  inside a document takes the document's `autoscroll`. `TypesetDiffView`'s
  own scroll of its code sideways does not depend on it.
- `imscribe.ui.autoscroll`: `edge_scroll`, `window_edges`, `scroll_toward`,
  `clamp_to_window`, `scrolled_this_frame`, and the constants `BASE_SPEED`, `GAIN`, `MAX_SPEED`, `MAX_FRAME_S`.

### Changed

- `TypesetDiffView`: a drag past the left or right edge of the code now scrolls
  it by the rule above (it was a fixed step of two cells a frame at any
  distance), and no longer scrolls on the frame the button is released. A drag
  past the top or bottom now scrolls the host's window, which it did not.
- `TypesetStreamView` does not follow the tail of the stream on a frame a drag
  scrolled the window, whether the drag was the stream's own or that of a diff
  drawn in it.

### Fixed

- The declared floor `markdown-it-py>=3.0` was wrong: imscribe calls
  `ParserInline.add_terminator_char`, which markdown-it-py has only since
  4.1.0, so on 3.0.0 to 4.0.0 the math rule fails with `AttributeError` and
  most of the suite with it. The floor is now `markdown-it-py>=4.1`, the
  oldest version the full suite was run on and passed (4.1.0, 4.2.0, 4.3.0).
- Under pytest 9.2.0 and later, undoing a `monkeypatch.setattr` on a name that
  `imscribe.ui` forwards from `imscribe.ui.composition` (for example
  `break_paragraph`) deleted the real function from `imscribe.ui.composition`
  for the rest of the session, so every later `compose` failed with
  `NameError`. pytest 9.2.0 undoes a `setattr` on an object by deleting the
  name when the object's own `__dict__` did not hold it, and `imscribe.ui`
  holds none of composition's names there. Forwarded names now restore
  correctly: `imscribe.ui` puts a forwarding descriptor of the name on its
  type the first time the name is read, and the name is still only
  composition's (`vars(imscribe.ui)` gains nothing). 0.2.0 has the same
  forwarding and is affected as well.

### Not verified

- `tests/test_drag_autoscroll.py` drives real ImGui frames with queued input
  events (no window; it needs the library) for the three views, the diff in a
  followed stream, `autoscroll=False`, sub-pixel steps and an invalid mouse
  position. The tests hold the speed's shape (grows, is bounded, is
  proportional to the frame time), not its values.
- Hand-tested on 2026-11-30: the operator ran eight checks in the demo
  (`make run`) with a real window and mouse and judged the feel right: the
  speed just past the bottom edge and further out up to the ceiling, the top
  edge, the selection held to the visible edge with Ctrl+C copying what was
  highlighted, stopping on release and when the mouse comes back inside, no
  scroll for a press outside the pane or a hover with the button up, the
  diff tab's sideways drag, and a stream following its tail, dragged up. The
  speed constants (120 / 10 / 1500) were left unchanged.
- Not run: wheel or touch-pad events; `TypesetView`'s horizontal scroll
  (`code_overflow="grow"`); a diff hosted with a `height_cap`. Not asserted
  by any test: that the sideways selection in `TypesetDiffView` stops at the
  visible column.
- A child window itself clipped by its parent is not handled: the child's own
  rectangle is taken as the visible region.
- `scripts/mouse_probe.py`'s "drag past the bottom" gesture sets
  `autoscroll = False`, as a scroll moves the text it asserts on.
