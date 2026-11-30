# Changelog

Notable changes to imscribe. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). This file begins at
the first change after 0.2.0; earlier history is in `docs/status.md`,
`docs/decisions.md` and the git log.

## [Unreleased]

No version has been chosen for these, and none has been released.

### Added

- Dragging a selection past the top or bottom edge of the window a view is
  drawn in scrolls that window toward the mouse, and the selection extends to
  the text that comes into view. Applies to `TypesetView` (and so to
  markdown), `TypesetStreamView` and `TypesetDiffView`. The speed is
  `120 + 10 * distance` px/s past the edge (distance in pixels), at most
  1500 px/s, times `io.delta_time` (clamped to 0.1 s), so it does not depend
  on the frame rate. A mouse held still outside the edge keeps scrolling. A
  window that scrolls sideways does the same left and right.
- The view owns this scroll, on the window it is drawn in, because the host
  cannot see the drag. `autoscroll=False` hands it back to the host:
  `TypesetView(autoscroll=)` and `TypesetStreamView(autoscroll=)` as
  constructor arguments, and an `autoscroll` attribute on both and on
  `TypesetDiffView`. With it off nothing scrolls and the selection still
  extends to the text under the mouse.
- `imscribe.ui.autoscroll`: `edge_scroll`, `window_edges`, `scroll_toward`, and
  the constants `BASE_SPEED`, `GAIN`, `MAX_SPEED`, `MAX_FRAME_S`.

### Changed

- `TypesetDiffView`: a drag past the left or right edge of the code now scrolls
  it by the rule above (it was a fixed step of two cells a frame at any
  distance), and no longer scrolls on the frame the button is released. A drag
  past the top or bottom now scrolls the host's window, which it did not.
- `TypesetStreamView` does not follow the tail of the stream on a frame a drag
  scrolled the window.

### Not verified

- Only a headless Dear ImGui context has been driven; no pointer has been
  moved on a screen. The speed constants were chosen by feel.
- A child window itself clipped by its parent is not handled: the child's own
  rectangle is taken as the visible region.
- `scripts/mouse_probe.py`'s "drag past the bottom" gesture sets
  `autoscroll = False`, as a scroll moves the text it asserts on.
