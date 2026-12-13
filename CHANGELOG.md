# Changelog

Notable changes to imscribe. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). This file begins at
the first change after 0.2.0; earlier history is in `docs/status.md`,
`docs/decisions.md` and the git log.

## [Unreleased]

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
