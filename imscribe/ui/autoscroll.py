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
attribute of that name, and no view then scrolls anything; the selection is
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
mouse, as it always did, against the document as drawn on that frame: the
text under the mouse, which past the edge is text that is out of sight. The
scroll set here lands on the next frame, so with the mouse held outside the
selection follows the scroll one frame behind it, and the text it reaches
comes into view. (The point is not clamped to the visible edge: that would
change a drag in a window that cannot scroll.)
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


def scroll_toward(imgui: Any, *, horizontal: bool = True, vertical: bool = True) -> bool:
    """
    Scroll the current window toward a mouse past its edge; whether a scroll was asked for.

    Call once a frame, from a view's drag handler, while a drag the view
    owns is held. Reads `io.delta_time`; sets the scroll with
    `set_scroll_x` / `set_scroll_y` (which land on the next frame), clamped
    to `[0, get_scroll_max_*]`, and only when the clamped target differs
    from where the window is. True when a scroll was asked for on either
    axis. `horizontal=False` or `vertical=False` leave an axis alone: a view
    that scrolls its own code sideways, say.
    """
    mouse = imgui.get_mouse_pos()
    left, top, right, bottom = window_edges(imgui)
    dt = float(imgui.get_io().delta_time)
    moved = False
    if vertical:
        step = edge_scroll(float(mouse.y), top, bottom, dt)
        if step:
            now, most = float(imgui.get_scroll_y()), float(imgui.get_scroll_max_y())
            target = min(max(now + step, 0.0), most)
            if target != now:
                imgui.set_scroll_y(target)
                moved = True
    if horizontal:
        step = edge_scroll(float(mouse.x), left, right, dt)
        if step:
            now, most = float(imgui.get_scroll_x()), float(imgui.get_scroll_max_x())
            target = min(max(now + step, 0.0), most)
            if target != now:
                imgui.set_scroll_x(target)
                moved = True
    return moved
