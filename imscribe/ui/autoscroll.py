"""
Scrolling a pane toward the mouse while a drag-selection is held past its edge.

**Who owns the scroll (a decision; `docs/decisions.md`, "Drag past the edge
scrolls the pane").** The view does, on the window it is drawn in: the
host's scrolling child. The host cannot do it, because it cannot see the
drag: the press, the hold and the release are the view's own (an
`invisible_button` it makes for the length of a drag), and the pane they are
over is the one the view is drawn in. So each view that selects calls
`scroll_toward` on every frame of a drag it owns (`_dragging`), and the
window it is drawn in is moved with `set_scroll_x` / `set_scroll_y`. A host
that scrolls the pane itself (a scroll position it keeps, a scroll area of
a library of its own) passes `autoscroll=False` to the view, or sets the
attribute of that name, and no view then scrolls its window (a
`TypesetDiffView` still scrolls its own code sideways); the selection is
still extended to what the mouse is over.

Nothing scrolls without a drag the view owns: a press that began outside the
view, a drag of another view's, and a button that is up never move the pane.

**The rule** (`edge_scroll`, pure, no ImGui): while the mouse is outside the
visible span of the pane the scroll moves toward it, at a speed in pixels per
SECOND that grows with the distance past the edge and is bounded, times the
frame's `delta_time`, so the same drag scrolls the same on a 30 Hz and a
240 Hz display. A frame that took a long time (a stall) counts as
`MAX_FRAME_S`, so one slow frame does not throw the pane across the document.
The hold-still case needs nothing more: a mouse that stays outside the edge
scrolls every frame, since the distance does not change.

The selection is extended by the view's own drag code, which hit-tests the
mouse against the document as drawn on that frame, at the mouse CLAMPED to the
visible part of the window (`clamp_to_window`): so it grows only to text that
has come into view, as in a desktop text view, and the scroll set here lands
on the next frame and brings the next lines to the edge. A view with
`autoscroll=False` does not clamp: it hit-tests at the mouse, as it always did,
because it scrolls nothing and a host that scrolls the pane itself may count on
the selection reaching the text under the mouse.

Three things keep the scroll honest. A scroll ImGui is asked for is ROUNDED
to a whole pixel (ImGui 1.89.9 and later: `set_scroll_y(10.3)` lands as 10),
so a step under half a pixel (a fast display, a mouse just outside) would be
lost and one over it rounded up: `scroll_toward` sets whole pixels and carries
the rest to the next frame, per window and axis. A drag that scrolled a window
on this frame is marked (`scrolled_this_frame`), so a view that would send the
same window somewhere else after it (`TypesetStreamView` following its tail)
can see it, whichever view of the window scrolled. And an ImGui mouse position
that is not valid (it is `-FLT_MAX`, which is finite) scrolls nothing and
clamps nothing.
"""

from __future__ import annotations

import math
from typing import Any

# Pixels per second at the edge itself and for each pixel past it, and the
# most a drag scrolls in a second. A mouse a line (20 px) outside scrolls
# about 320 px/s; one 100 px outside about 1100 px/s; the ceiling is about
# a screenful a second.
BASE_SPEED = 120.0
GAIN = 10.0
MAX_SPEED = 1500.0
# The longest frame time counted: a frame slower than this scrolls as if it
# had taken this long.
MAX_FRAME_S = 0.1


def edge_scroll(
    mouse: float,
    low: float,
    high: float,
    delta_time: float,
    *,
    base: float = BASE_SPEED,
    gain: float = GAIN,
    limit: float = MAX_SPEED,
) -> float:
    """
    How far to scroll this frame, in pixels, along one axis: signed, 0.0 with the mouse inside.

    `mouse` is the mouse's coordinate on the axis and `low` and `high` are
    the edges of the visible span, in the same coordinates (screen pixels,
    say); the result is negative when the mouse is before `low` (scroll back
    toward the start) and positive past `high`. The speed is
    `base + gain * distance` pixels a second, at most `limit`; the distance
    moved is that times `delta_time` (seconds; at most `MAX_FRAME_S`, and
    0.0 for a time that is not positive or not finite).
    """
    if not (math.isfinite(mouse) and math.isfinite(delta_time)) or delta_time <= 0.0:
        return 0.0
    if mouse < low:
        sign, distance = -1.0, low - mouse
    elif mouse > high:
        sign, distance = 1.0, mouse - high
    else:
        return 0.0
    speed = min(limit, base + gain * distance)
    return sign * speed * min(delta_time, MAX_FRAME_S)


def window_edges(imgui: Any) -> tuple[float, float, float, float]:
    """
    The visible part of the current window, in screen pixels: left, top, right, bottom.

    The window's inner rectangle: without its title bar, its menu bar and
    its scroll bars, so a mouse over a scroll bar is past the edge, as it is
    in a desktop text view. Falls back to the window's whole rectangle when
    the build has no `imgui.internal`.
    """
    internal = getattr(imgui, "internal", None)
    window = getattr(internal, "get_current_window", None)
    if window is not None:
        rect = window().inner_rect
        return (float(rect.min.x), float(rect.min.y), float(rect.max.x), float(rect.max.y))
    pos, size = imgui.get_window_pos(), imgui.get_window_size()
    return (float(pos.x), float(pos.y), float(pos.x + size.x), float(pos.y + size.y))


# Which windows a drag scrolled on which frame, and what each (window, axis) has
# left under a pixel from the frame before. Module state, because the views that
# read it do not know of each other; keyed by frame so that nothing outlives a
# frame it was not made on.
_marked: tuple[int, set[int]] = (-1, set())
_carry: dict[tuple[int, int], tuple[int, float]] = {}


def _window_id(imgui: Any) -> int:
    window = getattr(getattr(imgui, "internal", None), "get_current_window", None)
    return int(getattr(window(), "id_", 0)) if window is not None else 0


def scrolled_this_frame(imgui: Any) -> bool:
    """
    Whether `scroll_toward` asked for a scroll of the current window on this frame.

    For a view that would send the window somewhere else after one that
    scrolled it (the last `set_scroll_y` of a frame wins): `TypesetStreamView`
    following its tail, with a hosted diff of the same window dragged past its
    edge.
    """
    frame, windows = _marked
    return frame == int(imgui.get_frame_count()) and _window_id(imgui) in windows


def _mark(imgui: Any) -> None:
    global _marked
    frame = int(imgui.get_frame_count())
    if _marked[0] != frame:
        _marked = (frame, set())
    _marked[1].add(_window_id(imgui))


def clamp_to_window(imgui: Any, x: float, y: float) -> tuple[float, float]:
    """
    The point `(x, y)` (screen pixels) taken into the visible part of the current window.

    What a drag past the edge hit-tests at, so the selection reaches the text
    in view and no further (see the module's text). A mouse position ImGui
    calls invalid is returned as it is.
    """
    if not imgui.is_mouse_pos_valid():
        return (x, y)
    left, top, right, bottom = window_edges(imgui)
    # The inner rectangle's far edges are outside it: a pixel in.
    return (min(max(x, left), max(left, right - 1.0)), min(max(y, top), max(top, bottom - 1.0)))


def _along(
    imgui: Any, axis: int, mouse: float, low: float, high: float, dt: float, now: float, most: float
) -> bool:
    """One axis of `scroll_toward`: whole pixels now, the rest carried; whether it is scrolling."""
    frame = int(imgui.get_frame_count())
    key = (_window_id(imgui), axis)
    step = edge_scroll(mouse, low, high, dt)
    # At the end of the range in the mouse's direction there is nothing to do.
    if not step or (step > 0.0 and now >= most) or (step < 0.0 and now <= 0.0):
        _carry.pop(key, None)
        return False
    seen, held = _carry.get(key, (-2, 0.0))
    # Only what the frame just before left, and only toward the same side.
    want = step + (held if seen == frame - 1 and held * step > 0.0 else 0.0)
    whole = float(int(want))  # toward zero
    target = min(max(now + whole, 0.0), most)
    _carry[key] = (frame, want - whole if target == now + whole else 0.0)
    if target != now:
        (imgui.set_scroll_x if axis == 0 else imgui.set_scroll_y)(target)
    return True


def scroll_toward(imgui: Any, *, horizontal: bool = True, vertical: bool = True) -> bool:
    """
    Scroll the current window toward a mouse past its edge; whether it is scrolling.

    Call once a frame, from a view's drag handler, while a drag the view
    owns is held. Reads `io.delta_time`; sets the scroll with
    `set_scroll_x` / `set_scroll_y` (which land on the next frame), in whole
    pixels (ImGui rounds what it is given; the rest of a step is carried to
    the next frame), clamped to `[0, get_scroll_max_*]`. True when the mouse
    is past an edge the window can still scroll toward on either axis,
    including a frame whose share is under a pixel and so sets nothing yet;
    False otherwise, and for a mouse position ImGui calls invalid. A True is
    marked: `scrolled_this_frame`. `horizontal=False` or `vertical=False`
    leave an axis alone: a view that scrolls its own code sideways, say.
    """
    if not imgui.is_mouse_pos_valid():
        return False
    mouse = imgui.get_mouse_pos()
    left, top, right, bottom = window_edges(imgui)
    dt = float(imgui.get_io().delta_time)
    moved = False
    if vertical:
        moved = _along(
            imgui, 1, float(mouse.y), top, bottom, dt,
            float(imgui.get_scroll_y()), float(imgui.get_scroll_max_y()),
        )  # fmt: skip
    if horizontal:
        sideways = _along(
            imgui, 0, float(mouse.x), left, right, dt,
            float(imgui.get_scroll_x()), float(imgui.get_scroll_max_x()),
        )  # fmt: skip
        moved = moved or sideways
    if moved:
        _mark(imgui)
    return moved
