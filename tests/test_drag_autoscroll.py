r"""
A drag-selection held past the edge of the pane scrolls it: `imscribe.ui.autoscroll`, and the
three views that use it (`TypesetView`, `TypesetStreamView`, `TypesetDiffView`).

Two halves, as everywhere in this suite.

**Pure** (always runs, in this process, no ImGui): `edge_scroll`, `window_edges` and
`scroll_toward` over stand-ins. What the rule is -- zero inside, signed toward the mouse outside,
faster with distance and no faster than the ceiling, proportional to the frame's time so the
same drag scrolls the same at 30 and at 240 frames a second, a stalled frame counted as at most
`MAX_FRAME_S` -- is held here, on numbers, where nothing else can move.

**Real frames** (needs the library, as `tests/test_hidden_views.py` does: skipped when
`IMTYPESET_LIBRARY` is not set, which `make test TYPESET=1` and an installed wheel both set). ONE
child process draws real ImGui frames with no window and the mouse queued through
`io.add_mouse_pos_event` / `io.add_mouse_button_event`, as that file and
`tests/test_typeset_diff_view.py` do; it prints a report of what each frame left (the pane's
scroll, the view's selection) and each test reads its part. The child aims with what ImGui says
about the pane (its position and size) and what the view says about its text (`block_rect`,
`visible_rows`); what is asserted is the scroll the pane ended up at and the selection the
view reports, never a private flag.

What a frame does: a `set_scroll_y` made in frame N lands in frame N+1, so a frame's scroll is
read at the end of the frame (it is the scroll that frame was drawn at). The press frame and the
release frame never scroll. The tests therefore compare frames from the second drag frame on.

**Not here, and not run:** a real window or a real pointer. Nothing in this file opens one; the
events enter at ImGui's input queue, where `tests/test_mouse_probe.py` enters them. The speed
constants (`BASE_SPEED`, `GAIN`, `MAX_SPEED`) were chosen by feel and are not asserted: the tests
hold the shape (grows, bounded, proportional to the frame time), not the numbers.
"""

from __future__ import annotations

import json
import math
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from imscribe import typesetter
from imscribe.ui import autoscroll
from imscribe.ui.autoscroll import (
    MAX_FRAME_S,
    MAX_SPEED,
    clamp_to_window,
    edge_scroll,
    scroll_toward,
    scrolled_this_frame,
    window_edges,
)

_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# The pure helper
# ---------------------------------------------------------------------------


def test_a_mouse_inside_the_span_or_on_its_edge_scrolls_nothing() -> None:
    for mouse in (0.0, 0.5, 50.0, 99.9, 100.0):
        assert edge_scroll(mouse, 0.0, 100.0, 1.0 / 60.0) == 0.0


def test_the_direction_is_toward_the_mouse() -> None:
    assert edge_scroll(-1.0, 0.0, 100.0, 1.0 / 60.0) < 0.0
    assert edge_scroll(101.0, 0.0, 100.0, 1.0 / 60.0) > 0.0


def test_before_and_past_are_mirror_images() -> None:
    for distance in (0.5, 7.0, 90.0, 5000.0):
        before = edge_scroll(10.0 - distance, 10.0, 200.0, 1.0 / 60.0)
        past = edge_scroll(200.0 + distance, 10.0, 200.0, 1.0 / 60.0)
        assert before == -past and past > 0.0


def test_just_outside_the_edge_already_scrolls() -> None:
    # A pixel past the edge is not a dead zone: the speed starts at its base, not at zero.
    assert edge_scroll(100.5, 0.0, 100.0, 1.0 / 60.0) > 0.0


def test_the_speed_is_base_plus_gain_times_distance_times_the_frame_time() -> None:
    got = edge_scroll(110.0, 0.0, 100.0, 0.05, base=100.0, gain=2.0, limit=1000.0)
    assert got == pytest.approx((100.0 + 2.0 * 10.0) * 0.05)
    got = edge_scroll(-30.0, 0.0, 100.0, 0.05, base=100.0, gain=2.0, limit=1000.0)
    assert got == pytest.approx(-(100.0 + 2.0 * 30.0) * 0.05)


def test_the_speed_grows_with_the_distance_past_the_edge() -> None:
    steps = [edge_scroll(100.0 + d, 0.0, 100.0, 1.0 / 60.0) for d in (1, 5, 20, 60, 120)]
    assert steps == sorted(steps) and len(set(steps)) == len(steps)


def test_the_speed_is_bounded_by_the_limit() -> None:
    dt = 1.0 / 60.0
    ceiling = MAX_SPEED * dt
    for distance in (200.0, 1e3, 1e6, 1e12):
        assert edge_scroll(100.0 + distance, 0.0, 100.0, dt) == pytest.approx(ceiling)
        assert edge_scroll(-distance, 0.0, 100.0, dt) == pytest.approx(-ceiling)
    assert edge_scroll(1e6, 0.0, 100.0, 0.25, limit=10.0) == pytest.approx(10.0 * MAX_FRAME_S)
    assert edge_scroll(1e6, 0.0, 100.0, MAX_FRAME_S, limit=10.0) == pytest.approx(
        10.0 * MAX_FRAME_S
    )
    assert edge_scroll(1e6, 0.0, 100.0, 0.01, limit=10.0) == pytest.approx(10.0 * 0.01)


def test_the_step_is_proportional_to_the_frame_time() -> None:
    one = edge_scroll(130.0, 0.0, 100.0, 0.01)
    assert edge_scroll(130.0, 0.0, 100.0, 0.02) == pytest.approx(2.0 * one)
    assert edge_scroll(130.0, 0.0, 100.0, 0.03) == pytest.approx(3.0 * one)


@pytest.mark.parametrize("distance", [3.0, 30.0, 90.0, 4000.0])
def test_a_second_of_frames_scrolls_the_same_at_any_frame_rate(distance: float) -> None:
    # Frame-rate independence: the same distance held for the same wall time.
    totals = {
        fps: sum(edge_scroll(100.0 + distance, 0.0, 100.0, 1.0 / fps) for _ in range(fps))
        for fps in (30, 60, 120, 144, 240)
    }
    for total in totals.values():
        assert total == pytest.approx(totals[60], rel=1e-9)
    assert totals[60] > 0.0


def test_a_stalled_frame_counts_as_at_most_the_longest_frame_time() -> None:
    capped = edge_scroll(150.0, 0.0, 100.0, MAX_FRAME_S)
    assert edge_scroll(150.0, 0.0, 100.0, 2.0) == pytest.approx(capped)
    assert edge_scroll(150.0, 0.0, 100.0, 1e9) == pytest.approx(capped)
    assert edge_scroll(150.0, 0.0, 100.0, MAX_FRAME_S / 2.0) < capped


@pytest.mark.parametrize("dt", [0.0, -0.01, -1.0, math.nan, math.inf, -math.inf])
def test_a_frame_time_that_is_not_a_positive_number_scrolls_nothing(dt: float) -> None:
    assert edge_scroll(500.0, 0.0, 100.0, dt) == 0.0
    assert edge_scroll(-500.0, 0.0, 100.0, dt) == 0.0


@pytest.mark.parametrize("mouse", [math.nan, math.inf, -math.inf])
def test_a_mouse_that_is_not_a_number_scrolls_nothing(mouse: float) -> None:
    # ImGui's "no mouse" is -FLT_MAX (finite) or inf, depending on the backend: neither is a drag.
    assert edge_scroll(mouse, 0.0, 100.0, 1.0 / 60.0) == 0.0


@pytest.fixture(autouse=True)
def _fresh_scroll_state() -> None:
    # The carry and the marks are module state keyed by frame and window: a fake's frame 0 must
    # not meet the last test's.
    autoscroll._carry.clear()
    autoscroll._marked = (-1, set())


class _Vec:
    def __init__(self, x: float, y: float) -> None:
        self.x, self.y = x, y


class _Imgui:
    """Just enough of `imgui` for `window_edges` and `scroll_toward`; records every set."""

    def __init__(
        self,
        *,
        mouse: tuple[float, float] = (50.0, 50.0),
        pos: tuple[float, float] = (10.0, 20.0),
        size: tuple[float, float] = (200.0, 100.0),
        scroll: tuple[float, float] = (0.0, 0.0),
        most: tuple[float, float] = (500.0, 500.0),
        dt: float = 1.0 / 60.0,
        inner: tuple[float, float, float, float] | None = None,
        valid: bool = True,
        window_id: int = 7,
    ) -> None:
        self.mouse, self.pos, self.size, self.scroll, self.most = mouse, pos, size, scroll, most
        self.dt = dt
        self.valid = valid
        self.frame = 100
        self.sets: list[tuple[str, float]] = []
        if inner is not None:
            rect = SimpleNamespace(min=_Vec(inner[0], inner[1]), max=_Vec(inner[2], inner[3]))
            window = SimpleNamespace(inner_rect=rect, id_=window_id)
            self.internal = SimpleNamespace(get_current_window=lambda: window)

    def is_mouse_pos_valid(self) -> bool:
        return self.valid

    def get_frame_count(self) -> int:
        return self.frame

    def next_frame(self) -> None:
        """What ImGui does between frames: a scroll asked for lands, rounded to a whole pixel."""
        for axis, value in self.sets:
            at = 0 if axis == "x" else 1
            now = list(self.scroll)
            now[at] = float(math.floor(value + 0.5))
            self.scroll = (now[0], now[1])
        self.sets.clear()
        self.frame += 1

    def get_mouse_pos(self) -> _Vec:
        return _Vec(*self.mouse)

    def get_window_pos(self) -> _Vec:
        return _Vec(*self.pos)

    def get_window_size(self) -> _Vec:
        return _Vec(*self.size)

    def get_io(self) -> Any:
        return SimpleNamespace(delta_time=self.dt)

    def get_scroll_x(self) -> float:
        return self.scroll[0]

    def get_scroll_y(self) -> float:
        return self.scroll[1]

    def get_scroll_max_x(self) -> float:
        return self.most[0]

    def get_scroll_max_y(self) -> float:
        return self.most[1]

    def set_scroll_x(self, value: float) -> None:
        self.sets.append(("x", value))

    def set_scroll_y(self, value: float) -> None:
        self.sets.append(("y", value))


def test_the_window_s_edges_are_its_inner_rectangle_when_there_is_one() -> None:
    # Inner: without the scroll bar, which is therefore "past the edge", as on a desktop.
    fake = _Imgui(inner=(11.0, 21.0, 195.0, 118.0))
    assert window_edges(fake) == (11.0, 21.0, 195.0, 118.0)


def test_the_window_s_edges_fall_back_to_its_position_and_size() -> None:
    assert window_edges(_Imgui()) == (10.0, 20.0, 210.0, 120.0)


def test_scroll_toward_scrolls_down_when_the_mouse_is_below_the_window() -> None:
    fake = _Imgui(mouse=(50.0, 150.0), scroll=(0.0, 100.0))
    assert scroll_toward(fake) is True
    assert [axis for axis, _ in fake.sets] == ["y"]
    assert fake.sets[0][1] > 100.0
    assert fake.sets[0][1] == pytest.approx(100.0 + edge_scroll(150.0, 20.0, 120.0, 1.0 / 60.0))


def test_scroll_toward_scrolls_up_and_sideways() -> None:
    up = _Imgui(mouse=(50.0, 0.0), scroll=(0.0, 100.0))
    assert scroll_toward(up) is True
    assert up.sets[0][0] == "y" and up.sets[0][1] < 100.0
    left = _Imgui(mouse=(-40.0, 60.0), scroll=(100.0, 0.0))
    assert scroll_toward(left) is True
    assert left.sets[0][0] == "x" and left.sets[0][1] < 100.0
    right = _Imgui(mouse=(400.0, 60.0), scroll=(0.0, 0.0))
    assert scroll_toward(right) is True
    assert right.sets[0][0] == "x" and right.sets[0][1] > 0.0


def test_scroll_toward_does_nothing_with_the_mouse_inside_the_window() -> None:
    fake = _Imgui(mouse=(100.0, 70.0), scroll=(30.0, 30.0))
    assert scroll_toward(fake) is False
    assert fake.sets == []


def test_scroll_toward_stays_inside_the_scrollable_range() -> None:
    at_end = _Imgui(mouse=(50.0, 900.0), scroll=(0.0, 500.0))
    assert scroll_toward(at_end) is False and at_end.sets == []
    at_top = _Imgui(mouse=(50.0, -900.0), scroll=(0.0, 0.0))
    assert scroll_toward(at_top) is False and at_top.sets == []
    nearly = _Imgui(mouse=(50.0, 9000.0), scroll=(0.0, 497.0))
    assert scroll_toward(nearly) is True
    assert nearly.sets == [("y", 500.0)]
    short = _Imgui(mouse=(50.0, -9000.0), scroll=(0.0, 2.0))
    assert scroll_toward(short) is True
    assert short.sets == [("y", 0.0)]
    no_room = _Imgui(mouse=(50.0, 900.0), most=(0.0, 0.0))
    assert scroll_toward(no_room) is False and no_room.sets == []


def test_scroll_toward_leaves_an_axis_alone_when_asked() -> None:
    fake = _Imgui(mouse=(900.0, 900.0), scroll=(0.0, 0.0))
    assert scroll_toward(fake, horizontal=False) is True
    assert [axis for axis, _ in fake.sets] == ["y"]
    fake = _Imgui(mouse=(900.0, 900.0), scroll=(0.0, 0.0))
    assert scroll_toward(fake, vertical=False) is True
    assert [axis for axis, _ in fake.sets] == ["x"]
    fake = _Imgui(mouse=(900.0, 900.0), scroll=(0.0, 0.0))
    assert scroll_toward(fake, horizontal=False, vertical=False) is False
    assert fake.sets == []


def test_scroll_toward_reads_the_frame_time_from_the_io() -> None:
    slow = _Imgui(mouse=(50.0, 150.0), dt=1.0 / 30.0)
    scroll_toward(slow)
    assert slow.sets == [("y", 14.0)]  # 420 px/s for 1/30 s
    # Four frames at 120 Hz are the same time: 3.5 px each, carried, so 14 in all.
    fast = _Imgui(mouse=(50.0, 150.0), dt=1.0 / 120.0)
    for _ in range(4):
        scroll_toward(fast)
        fast.next_frame()
    assert fast.scroll[1] == 14.0
    still = _Imgui(mouse=(50.0, 150.0), dt=0.0)
    assert scroll_toward(still) is False and still.sets == []


def _held(fake: _Imgui, frames: int) -> list[float]:
    """The scroll after each of `frames` frames of a mouse held outside, as ImGui lands them."""
    got = []
    for _ in range(frames):
        scroll_toward(fake)
        fake.next_frame()
        got.append(fake.scroll[1])
    return got


def test_a_step_under_half_a_pixel_is_carried_and_not_lost() -> None:
    # ImGui >= 1.89.9 rounds `set_scroll_y`: 10.3 lands as 10. A mouse just past the edge on a
    # 1000 Hz display asks for 0.13 px a frame; without a carry it would never move.
    # (Checked against the installed ImGui in `test_imgui_rounds_a_scroll_to_a_whole_pixel`.)
    fake = _Imgui(mouse=(50.0, 120.5), dt=0.001)
    per_frame = edge_scroll(120.5, 20.0, 120.0, 0.001)
    assert per_frame < 0.5
    got = _held(fake, 200)
    assert got[-1] == pytest.approx(200 * per_frame, abs=1.0)
    assert got == sorted(got) and got[-1] > 20.0
    assert all(value == int(value) for value in got)


def test_a_step_over_half_a_pixel_is_not_rounded_up_each_frame() -> None:
    # 0.7 px a frame: ImGui would round every frame's 0.7 to 1 (43 % too fast).
    per_frame = edge_scroll(170.0, 20.0, 120.0, 1.0 / 1000.0)
    assert 0.5 < per_frame < 1.0
    got = _held(_Imgui(mouse=(50.0, 170.0), dt=1.0 / 1000.0), 100)
    assert got[-1] == pytest.approx(100 * per_frame, abs=1.0)


def test_the_carry_is_dropped_when_the_mouse_comes_back_inside_or_the_drag_stops() -> None:
    fake = _Imgui(mouse=(50.0, 120.5), dt=0.001)
    _held(fake, 3)  # 0.39 px carried
    fake.mouse = (50.0, 60.0)
    assert scroll_toward(fake) is False
    fake.next_frame()
    fake.mouse = (50.0, 120.5)
    before = fake.scroll[1]
    scroll_toward(fake)
    # One frame's share again, not the old carry and this one: still under a pixel.
    assert fake.sets == [] and fake.scroll[1] == before
    # A drag that stops (no call for a frame) and one that starts a frame later: nothing carried.
    fake.next_frame()
    fake.next_frame()
    scroll_toward(fake)
    assert fake.sets == []


def test_the_carry_goes_with_the_direction_and_the_window() -> None:
    fake = _Imgui(mouse=(50.0, 120.5), dt=0.001, scroll=(0.0, 100.0), inner=(10, 20, 210, 120))
    _held(fake, 3)
    fake.mouse = (50.0, 19.5)  # now past the other edge: a carry downward is not carried upward
    scroll_toward(fake)
    assert fake.sets == []
    other = _Imgui(mouse=(50.0, 120.5), dt=0.001, inner=(10, 20, 210, 120), window_id=8)
    other.frame = fake.frame
    scroll_toward(other)
    assert other.sets == []  # window 8 has nothing carried from window 7


def test_a_scroll_is_marked_for_the_window_and_the_frame_it_was_asked_on() -> None:
    fake = _Imgui(mouse=(50.0, 150.0), inner=(10, 20, 210, 120))
    assert scrolled_this_frame(fake) is False
    assert scroll_toward(fake) is True
    assert scrolled_this_frame(fake) is True
    other = _Imgui(inner=(10, 20, 210, 120), window_id=8)
    other.frame = fake.frame
    assert scrolled_this_frame(other) is False  # another window, the same frame
    fake.next_frame()
    assert scrolled_this_frame(fake) is False  # the next frame


def test_a_mouse_inside_or_a_scroll_at_the_end_is_not_marked() -> None:
    inside = _Imgui(mouse=(50.0, 60.0), inner=(10, 20, 210, 120))
    assert scroll_toward(inside) is False and scrolled_this_frame(inside) is False
    at_end = _Imgui(mouse=(50.0, 900.0), scroll=(0.0, 500.0), inner=(10, 20, 210, 120))
    assert scroll_toward(at_end) is False and scrolled_this_frame(at_end) is False


def test_a_sub_pixel_share_still_counts_as_scrolling_for_the_mark() -> None:
    # Nothing is set this frame, but the pane is scrolling: a stream view must not pin it to the
    # end of the document on the frames that carry.
    fake = _Imgui(mouse=(50.0, 120.5), dt=0.001, inner=(10, 20, 210, 120))
    assert scroll_toward(fake) is True and fake.sets == []
    assert scrolled_this_frame(fake) is True


def test_an_invalid_mouse_position_scrolls_nothing_and_clamps_nothing() -> None:
    # ImGui's "no mouse" is -FLT_MAX: finite, and far above every pane.
    fake = _Imgui(
        mouse=(-3.4e38, -3.4e38), scroll=(50.0, 50.0), valid=False, inner=(10, 20, 210, 120)
    )
    assert scroll_toward(fake) is False and fake.sets == []
    assert scrolled_this_frame(fake) is False
    assert clamp_to_window(fake, -3.4e38, -3.4e38) == (-3.4e38, -3.4e38)
    # The same numbers with a valid flag would have scrolled to the top: the guard is what stops it.
    fake.valid = True
    assert scroll_toward(fake) is True and fake.sets


def test_the_point_is_clamped_into_the_visible_part_of_the_window() -> None:
    fake = _Imgui(inner=(10.0, 20.0, 210.0, 120.0))
    assert clamp_to_window(fake, 50.0, 60.0) == (50.0, 60.0)
    assert clamp_to_window(fake, 500.0, 900.0) == (209.0, 119.0)  # the far edges are outside
    assert clamp_to_window(fake, -5.0, -90.0) == (10.0, 20.0)
    assert clamp_to_window(fake, 10.0, 20.0) == (10.0, 20.0)


def test_imgui_rounds_a_scroll_to_a_whole_pixel() -> None:
    # What the carry is for, on the installed ImGui rather than on this file's say-so.
    from imgui_bundle import imgui

    imgui.create_context()
    try:
        io = imgui.get_io()
        io.display_size = imgui.ImVec2(800.0, 600.0)
        io.delta_time = 1.0 / 60.0
        io.backend_flags |= imgui.BackendFlags_.renderer_has_textures.value

        def frame(ask: float | None = None) -> float:
            imgui.new_frame()
            imgui.set_next_window_pos(imgui.ImVec2(0.0, 0.0))
            imgui.set_next_window_size(imgui.ImVec2(300.0, 200.0))
            imgui.begin("rounding")
            if ask is not None:
                imgui.set_scroll_y(ask)
            seen = float(imgui.get_scroll_y())
            for _ in range(100):
                imgui.text("x")
            imgui.end()
            imgui.render()
            return seen

        for _ in range(3):
            frame()
        frame(10.3)
        assert frame() == 10.0
        frame(20.7)
        assert frame() == 21.0
    finally:
        imgui.destroy_context()


# ---------------------------------------------------------------------------
# Real frames
# ---------------------------------------------------------------------------

_CHILD = r"""
import json, sys

from imgui_bundle import imgui

from imscribe import typesetter
from imscribe.diff import Diff
from imscribe.theme import Theme
from imscribe.typeset_markdown import MarkdownStream
from imscribe.ui.typeset_diff_view import TypesetDiffView
from imscribe.ui.typeset_hosts import TypesetDiffFences
from imscribe.ui.typeset_stream_view import TypesetStreamView
from imscribe.ui.typeset_view import TypesetView

report = {}
imgui.create_context()
io = imgui.get_io()
io.display_size = imgui.ImVec2(3000.0, 2000.0)   # room for a mouse far past the pane
io.delta_time = 1.0 / 60.0
io.backend_flags |= imgui.BackendFlags_.renderer_has_textures.value
report["load_fonts"] = typesetter.load_fonts()
report["ready"] = typesetter.ready()
report["module"] = typesetter.module() is not None
report["reason"] = typesetter.reason()
theme = Theme.build()

PANE_W, PANE_H = 900.0, 400.0
BAR = imgui.WindowFlags_.always_vertical_scrollbar.value
HOST = imgui.WindowFlags_.no_move.value | imgui.WindowFlags_.no_title_bar.value
FPS = 1.0 / 60.0

PARAGRAPHS = 200
TEXT = "\n\n".join(
    "Paragraph %03d: the quick brown fox jumps over the lazy dog." % n for n in range(PARAGRAPHS)
)
SHORT = "\n\n".join("Other %d: a short paragraph." % n for n in range(3))


class Scene:
    # One scrolling child in one window; `draw` is what a host draws in it.
    def __init__(self, draw, name):
        self.draw, self.name = draw, name
        self.geometry = None

    def frame(self, *, mouse=None, button=None, dt=FPS, scroll=None, scroll_x=None):
        io = imgui.get_io()
        io.delta_time = dt
        io.mouse_double_click_time = 0.3
        if mouse is not None:
            io.add_mouse_pos_event(float(mouse[0]), float(mouse[1]))
        if button is not None:
            io.add_mouse_button_event(0, button)
        imgui.new_frame()
        try:
            imgui.set_next_window_pos(imgui.ImVec2(0.0, 0.0))
            imgui.set_next_window_size(imgui.ImVec2(PANE_W, PANE_H))
            imgui.begin("host-" + self.name, None, HOST)
            imgui.begin_child("##pane", imgui.ImVec2(0.0, 0.0), 0, BAR)
            try:
                if scroll is not None:
                    imgui.set_scroll_y(scroll)
                if scroll_x is not None:
                    imgui.set_scroll_x(scroll_x)
                self.draw()
                pos, size = imgui.get_window_pos(), imgui.get_window_size()
                bar = imgui.get_style().scrollbar_size
                self.geometry = {
                    "left": pos.x, "top": pos.y, "right": pos.x + size.x - bar,
                    "bottom": pos.y + size.y,
                }
                return {
                    "scroll": imgui.get_scroll_y(), "scroll_x": imgui.get_scroll_x(),
                    "max": imgui.get_scroll_max_y(), "max_x": imgui.get_scroll_max_x(),
                }
            finally:
                imgui.end_child()
                imgui.end()
        finally:
            imgui.render()

    def settle(self, count=3, **more):
        got = None
        for _ in range(count):
            got = self.frame(**more)
        return got

    def cool(self):
        # Far from every view, button up, and long enough that no later press is a double click.
        self.frame(mouse=(-100.0, -100.0), button=False)
        for _ in range(20):
            self.frame(dt=0.03)


def selection_of(view):
    sel = view.selection
    return None if sel is None else json.loads(json.dumps(sel))


def run(scene, view, *, press, out, hold=10, name=None, inside=None, dt=FPS, record=None,
        release=True, away=6):
    # A drag: press at `press`, the mouse moved to `out` (queued once: a mouse held still) for
    # `hold` frames, optionally back to `inside` for 7 frames and out again for 6, then the
    # release and `away` frames more. Returns one record for each frame, labelled by phase.
    frames = []

    def note(phase, got):
        row = {"phase": phase, **got, "selection": selection_of(view)}
        if record is not None:
            row.update(record())
        frames.append(row)

    note("rest", scene.settle(3, dt=dt))
    note("move", scene.frame(mouse=press, dt=dt))
    note("press", scene.frame(button=True, dt=dt))
    for n in range(hold):
        note("out", scene.frame(mouse=out if n == 0 else None, dt=dt))
    if inside is not None:
        for n in range(7):
            note("in", scene.frame(mouse=inside if n == 0 else None, dt=dt))
        for n in range(6):
            note("out2", scene.frame(mouse=out if n == 0 else None, dt=dt))
    if release:
        note("release", scene.frame(button=False, dt=dt))
    for _ in range(away):
        note("after", scene.frame(dt=dt))
    return frames


def blocks_below(view, edge):
    return next(n for n in range(len(view.texts)) if view.block_rect(n)[1] >= edge)


def blocks_above(view, edge):
    return max(n for n in range(len(view.texts)) if view.block_rect(n)[3] <= edge)


def text_view(kind, **more):
    if kind == "stream":
        stream = MarkdownStream(theme)
        stream.append(TEXT + "\n")
        return TypesetStreamView(stream, **{"follow": False, **more})
    return TypesetView(TEXT, theme=theme, **more)


def pane_of(view, name):
    return Scene(lambda: view.draw(), name)


def vertical(kind, direction, **more):
    # Press near the edge the drag will leave by, in a pane that has room to scroll that way.
    view = text_view(kind, **more)
    scene = pane_of(view, "%s-%s" % (kind, direction))
    scene.settle(3)
    if direction == "up":
        scene.settle(3, scroll=3000.0)
    g = scene.geometry
    x = g["left"] + 40.0
    if direction == "down":
        press, out = (x, g["top"] + 30.0), (x + 150.0, g["bottom"] + 40.0)
    else:
        press, out = (x, g["bottom"] - 30.0), (x + 150.0, g["top"] - 40.0)
    edge = {"down": g["bottom"], "up": g["top"]}[direction]
    far = blocks_below(view, edge) if direction == "down" else blocks_above(view, edge)
    def seen():
        # The blocks with any of their height inside the pane on the frame just drawn.
        shown = [n for n in range(len(view.texts))
                 if view.block_rect(n)[3] > g["top"] and view.block_rect(n)[1] < g["bottom"]]
        return {"text": len(view.selected_text()), "first_vis": min(shown), "last_vis": max(shown)}

    frames = run(scene, view, press=press, out=out, hold=14, inside=(x + 150.0, g["top"] + 200.0),
                 record=seen)
    final = view.selected_text()
    scene.cool()
    return {"frames": frames, "far": far, "geometry": g, "selected": final}


for kind in ("typeset", "stream"):
    for direction in ("down", "up"):
        report["%s-%s" % (kind, direction)] = vertical(kind, direction)

# ---- the speed, in one view: distance, ceiling, frame rate ---------------------------------

def stepping(distance, dt=FPS, frames=12, kind="typeset", direction="down", **more):
    view = text_view(kind, **more)
    scene = pane_of(view, "step-%s-%s-%s-%s" % (kind, direction, distance, round(1 / dt)))
    scene.settle(3)
    if direction == "up":
        scene.settle(3, scroll=3000.0)
    g = scene.geometry
    x = g["left"] + 40.0
    if direction == "down":
        press, out = (x, g["top"] + 30.0), (x + 100.0, g["bottom"] + distance)
    else:
        press, out = (x, g["bottom"] - 30.0), (x + 100.0, g["top"] - distance)
    got = run(scene, view, press=press, out=out, hold=frames, dt=dt, away=1)
    scene.cool()
    return [row["scroll"] for row in got]

report["distances"] = {str(d): stepping(d) for d in (5, 20, 80, 400, 3000, 20000)}
report["distances_up"] = {str(d): stepping(d, direction="up") for d in (5, 20, 80, 3000)}
report["rates"] = {
    str(fps): stepping(30.0, dt=1.0 / fps, frames=fps, direction="down") for fps in (30, 60, 144)
}
report["rates_up"] = {
    str(fps): stepping(30.0, dt=1.0 / fps, frames=fps, direction="up") for fps in (30, 60, 144)
}
# 5 px past the edge at 1000 frames a second is 0.17 px a frame: ImGui rounds that to nothing.
report["fast_small"] = stepping(5.0, dt=1.0 / 1000.0, frames=500)
report["stream_distances"] = {str(d): stepping(d, kind="stream") for d in (20, 3000)}

# ---- nothing scrolls without a drag the view owns --------------------------------------------

def not_owned(label, setup, *, press, button=True, out_distance=60.0, frames=14):
    # `setup` makes the view(s) and returns what to draw; the press is at `press(geometry)`.
    draw, view = setup()
    scene = Scene(draw, "not-owned-" + label)
    scene.settle(3)
    g = scene.geometry
    start = press(g)
    out = (g["left"] + 200.0, g["bottom"] + out_distance)
    rows = []
    rows.append({**scene.frame(mouse=start), "phase": "move"})
    if button:
        rows.append({**scene.frame(button=True), "phase": "press"})
    for n in range(frames):
        rows.append({**scene.frame(mouse=out if n == 0 else None), "phase": "out"})
    rows.append({**scene.frame(button=False), "phase": "release"})
    for _ in range(4):
        rows.append({**scene.frame(), "phase": "after"})
    scene.cool()
    return {"frames": rows, "selection": selection_of(view)}

def one_view():
    view = text_view("typeset")
    return (lambda: view.draw()), view

report["hover"] = not_owned("hover", one_view, press=lambda g: (g["left"] + 40.0, g["top"] + 30.0),
                            button=False)

def dummy_then_view():
    view = text_view("typeset")
    def draw():
        imgui.dummy(imgui.ImVec2(300.0, 120.0))
        view.draw()
    return draw, view

report["outside"] = not_owned("outside", dummy_then_view,
                              press=lambda g: (g["left"] + 40.0, g["top"] + 60.0))

# The first of two views in one pane owns the drag; the second must not scroll as well.
def pair_run():
    first = TypesetView(SHORT, theme=theme)
    second = text_view("typeset")
    scene = Scene(lambda: (first.draw(), second.draw()), "pair")
    scene.settle(3)
    g = scene.geometry
    x = g["left"] + 40.0
    press, out = (x, g["top"] + 12.0), (x + 100.0, g["bottom"] + 60.0)
    rows = run(scene, first, press=press, out=out, hold=12, away=1)
    scene.cool()
    return [row["scroll"] for row in rows], selection_of(second)

pair, pair_second = pair_run()
report["pair"] = {"scroll": pair, "other_selection": pair_second}
report["alone"] = stepping(60.0)

def another_owns():
    # A selection in `other` (all of it); then a press in `view`, and a drag in `view` past the
    # edge: `other` has no drag, it must not scroll anything and loses its selection.
    other = TypesetView(SHORT, theme=theme)
    view = text_view("typeset")
    scene = Scene(lambda: (other.draw(), view.draw()), "another")
    scene.settle(3)
    other.select_all()
    scene.settle(2)
    g = scene.geometry
    # `view` starts below `other`'s three short paragraphs.
    x, y = g["left"] + 40.0, g["top"] + 130.0
    out = (x + 100.0, g["bottom"] + 60.0)
    rows = run(scene, view, press=(x, y), out=out, hold=10, away=1)
    scene.cool()
    return {"scroll": [r["scroll"] for r in rows], "other": selection_of(other),
            "owner": [other.owns_selection, view.owns_selection]}

report["another"] = another_owns()

# `other` selected and nothing dragged anywhere: the mouse far below scrolls nothing.
def selection_without_drag():
    other = TypesetView(TEXT, theme=theme)
    scene = Scene(lambda: other.draw(), "selected")
    scene.settle(3)
    other.select_all()
    scene.settle(2)
    g = scene.geometry
    rows = [scene.frame(mouse=(g["left"] + 50.0, g["bottom"] + 80.0))]
    rows += [scene.frame() for _ in range(10)]
    scene.cool()
    return [r["scroll"] for r in rows]

report["selected_only"] = selection_without_drag()

# autoscroll=False: the pane stays, the selection still follows the mouse.
def opted_out():
    view = text_view("typeset", autoscroll=False)
    scene = pane_of(view, "opt-out")
    scene.settle(3)
    g = scene.geometry
    x = g["left"] + 40.0
    press, out = (x, g["top"] + 30.0), (x + 100.0, g["bottom"] + 80.0)
    rows = run(scene, view, press=press, out=out, hold=12, away=1)
    flag = view.autoscroll
    view.autoscroll = True
    scene.cool()
    return {"frames": rows, "flag": flag, "after": view.autoscroll}

report["opt_out"] = opted_out()

def opted_out_by_attribute():
    view = text_view("typeset")
    view.autoscroll = False
    scene = pane_of(view, "opt-out-attr")
    scene.settle(3)
    g = scene.geometry
    x = g["left"] + 40.0
    rows = run(scene, view, press=(x, g["top"] + 30.0), out=(x + 50.0, g["bottom"] + 80.0),
               hold=8, away=1)
    scene.cool()
    return [r["scroll"] for r in rows]

report["opt_out_attribute"] = opted_out_by_attribute()

# The stream follows its tail: a drag that scrolls must not be pinned to the end again.
def stream_follow():
    view = text_view("stream", follow=True)
    scene = pane_of(view, "follow")
    first = scene.settle(4)
    g = scene.geometry
    x = g["left"] + 40.0
    press, up = (x, g["bottom"] - 30.0), (x + 100.0, g["top"] - 50.0)
    rows = run(scene, view, press=press, out=up, hold=24, away=3)
    scene.cool()
    return {"pinned": [first["scroll"], first["max"]], "frames": rows}

report["follow"] = stream_follow()

def stream_below_at_the_tail():
    view = text_view("stream", follow=True)
    scene = pane_of(view, "tail-below")
    first = scene.settle(4)
    g = scene.geometry
    x = g["left"] + 40.0
    press, down = (x, g["bottom"] - 30.0), (x + 100.0, g["bottom"] + 90.0)
    rows = run(scene, view, press=press, out=down, hold=8, away=2)
    scene.cool()
    return {"pinned": [first["scroll"], first["max"]], "scroll": [r["scroll"] for r in rows]}

report["tail_below"] = stream_below_at_the_tail()

# ---- the diff view ---------------------------------------------------------------------------

def long_diff():
    # Every line 400 columns wide, so the code runs far past the pane, and 300 lines, so the
    # pane has far to go; every seventh line is rewritten, the rest is context.
    def line(n, tail=""):
        return ("v%03d = " % n + "0123456789" * 40 + tail)
    before = "\n".join(line(n) for n in range(300)) + "\n"
    after = "\n".join(line(n, "x" if n % 7 == 3 else "") for n in range(300)) + "\n"
    return Diff.from_texts(before, after, "wide.py", context=1000)

def diff_scene(label, **more):
    view = TypesetDiffView(long_diff(), theme, **more)
    scene = Scene(lambda: view.draw(), "diff-" + label)
    scene.settle(4)
    return view, scene

def code_row(view):
    return next(r for r in range(view.row_count) if view.row_info(r).kind == "row")

def at_row(view, row, x):
    ox, oy = view.origin
    return (x, oy + view.row_top(row) + view.row_px / 2.0)

def panes_of(view):
    return view._panes(view._width, view.grid.cell)

def diff_vertical(direction):
    view, scene = diff_scene("v-" + direction)
    if direction == "up":
        scene.settle(3, scroll=2500.0)
    g = scene.geometry
    pane = panes_of(view)[0]
    ox, _ = view.origin
    x = ox + pane.code + 30.0
    if direction == "down":
        press, out = (x, g["top"] + 30.0), (x + 100.0, g["bottom"] + 40.0)
    else:
        press, out = (x, g["bottom"] - 30.0), (x + 100.0, g["top"] - 40.0)
    scene.frame(mouse=press)
    scene.frame()
    visible = view.visible_rows
    edge_row = visible.stop - 1 if direction == "down" else visible.start
    info = view.row_info(edge_row)
    def seen():
        rows = view.visible_rows
        first, last = view.row_info(rows.start), view.row_info(rows.stop - 1)
        return {"first_vis": [first.file, first.hunk, first.left],
                "last_vis": [last.file, last.hunk, last.left]}

    frames = run(scene, view, press=press, out=out, hold=14,
                 inside=(x + 100.0, g["top"] + 200.0), record=seen)
    scene.cool()
    return {"frames": frames, "edge": [info.file, info.hunk, info.left], "kind": info.kind}

report["diff-down"] = diff_vertical("down")
report["diff-up"] = diff_vertical("up")

def diff_horizontal(direction, distance=60.0, dt=FPS, frames=14, inside=True):
    view, scene = diff_scene("h-%s-%s-%d" % (direction, distance, round(1 / dt)))
    g = scene.geometry
    pane = panes_of(view)[0]
    ox, _ = view.origin
    row = code_row(view)
    if direction == "left":
        view.scroll_x = 1500
        scene.settle(3)
    left_code = ox + pane.code
    y = at_row(view, row, 0.0)[1]
    if direction == "right":
        press, out = (left_code + 60.0, y), (g["right"] + distance, y)
    else:
        press, out = (g["right"] - 200.0, y), (left_code - distance, y)
    other = (g["left"] + 400.0, g["top"] + 200.0)
    rows = run(scene, view, press=press, out=out, hold=frames, dt=dt,
               inside=(other[0], y) if inside else None, away=3,
               record=lambda: {"scroll_x": view.scroll_x, "max_x": view._max_scroll_x})
    scene.cool()
    return rows

report["diff-right"] = diff_horizontal("right")
report["diff-left"] = diff_horizontal("left")
report["diff-distances"] = {
    str(d): [r["scroll_x"] for r in diff_horizontal("right", d, inside=False)]
    for d in (5, 20, 80, 400, 3000, 20000)
}
report["diff-rates"] = {
    str(fps): [r["scroll_x"] for r in diff_horizontal("right", 30.0, 1.0 / fps, fps, inside=False)]
    for fps in (30, 60, 144)
}
report["diff-rates-v"] = {}
for fps in (30, 60, 144):
    view, scene = diff_scene("rv-%d" % fps)
    g = scene.geometry
    pane = panes_of(view)[0]
    ox, _ = view.origin
    x = ox + pane.code + 30.0
    rows = run(scene, view, press=(x, g["top"] + 30.0), out=(x + 100.0, g["bottom"] + 30.0),
               hold=fps, dt=1.0 / fps, away=1)
    scene.cool()
    report["diff-rates-v"][str(fps)] = [r["scroll"] for r in rows]

def diff_not_owned():
    out = {}
    view, scene = diff_scene("hover")
    g = scene.geometry
    y = g["top"] + 100.0
    rows = [scene.frame(mouse=(g["right"] + 80.0, g["bottom"] + 80.0)) for _ in range(10)]
    rows += [scene.frame(mouse=(g["right"] + 80.0, y)) for _ in range(10)]
    out["hover"] = [[r["scroll"], r["scroll_x"]] for r in rows]
    scene.cool()
    # A drag begun outside the view: pressed above the pane, where no view is, and then taken
    # past the pane's right and lower edges.
    view, scene = diff_scene("outside")
    g = scene.geometry
    rows = []
    rows.append(scene.frame(mouse=(g["left"] + 300.0, g["top"] - 50.0)))
    rows.append(scene.frame(button=True))
    for n in range(10):
        rows.append(scene.frame(mouse=(g["right"] + 80.0, g["bottom"] + 80.0) if n == 0 else None))
    rows.append(scene.frame(button=False))
    out["outside"] = [[r["scroll"], r["scroll_x"]] for r in rows]
    out["outside_selection"] = selection_of_diff(view)
    scene.cool()
    view, scene = diff_scene("opt-out")
    view.autoscroll = False
    g = scene.geometry
    pane = panes_of(view)[0]
    ox, _ = view.origin
    x = ox + pane.code + 30.0
    rows = run(scene, view, press=(x, g["top"] + 30.0),
               out=(g["right"] + 80.0, g["bottom"] + 80.0), hold=10, away=1,
               record=lambda: {"scroll_x": view.scroll_x})
    out["opt_out"] = [[r["scroll"], r["scroll_x"]] for r in rows]
    scene.cool()
    return out

def selection_of_diff(view):
    sel = view.selection
    return None if sel is None else json.loads(json.dumps(sel))

report["diff-not-owned"] = diff_not_owned()

# ---- review fixes: a hosted diff, an invalid mouse -------------------------------------------

DIFF_LINES = []
for n in range(60):
    DIFF_LINES += ["-old %02d" % n, "+new %02d" % n] if n % 5 == 2 else [" same line %02d" % n]
HOSTED = ("Intro.\n\n```diff\n--- a/x.py\n+++ b/x.py\n@@ -1,60 +1,60 @@\n"
          + "\n".join(DIFF_LINES) + "\n```\n\nOutro.\n")

def hosted_scene(kind, label, view_autoscroll=True, **more):
    fences = TypesetDiffFences()
    if kind == "stream":
        stream = MarkdownStream(theme)
        stream.append(HOSTED)
        stream.close()
        view = TypesetStreamView(stream, host_for=fences, autoscroll=view_autoscroll, **more)
    else:
        view = TypesetView(HOSTED, theme=theme, host_for=fences, autoscroll=view_autoscroll,
                           **more)
    scene = Scene(lambda: view.draw(), "hosted-" + label)
    scene.settle(5)
    (at,) = view.hosts
    return view, view.hosted(at).view, scene

def hosted_drag(kind, label, direction, view_autoscroll=True, **more):
    view, diff, scene = hosted_scene(kind, label, view_autoscroll, **more)
    if direction == "up":
        scene.settle(4, scroll=3000.0)
    g = scene.geometry
    ox, _ = diff.origin
    pane = panes_of(diff)[0]
    x = ox + pane.code + 40.0
    # A press ON a code row of the diff (not on the text around it, which is the document's):
    # the first row below 20 px from the top, or the last one above 30 px from the bottom.
    _, oy = diff.origin
    ys = [(oy + diff.row_top(r) + diff.row_px / 2.0, r) for r in range(diff.row_count)
          if diff.row_info(r).kind == "row"]
    if direction == "down":
        y = min(y for y, _ in ys if y >= g["top"] + 20.0)
        press, out = (x, y), (x + 60.0, g["bottom"] + 50.0)
    else:
        y = max(y for y, _ in ys if y <= g["bottom"] - 30.0)
        press, out = (x, y), (x + 60.0, g["top"] - 50.0)
    rows = run(scene, diff, press=press, out=out, hold=16, away=2,
               record=lambda: {"diff_text": len(diff.selected_text())})
    final = {"scroll": rows[-1]["scroll"], "max": rows[-1]["max"]}
    scene.cool()
    return {"frames": rows, "final": final, "start": rows[0]["scroll"],
            "diff_flag": diff.autoscroll}

# A hosted diff dragged up in a stream view that follows its tail: the stream's own "stay at the
# end" must not overwrite the diff's scroll.
report["hosted-follow-up"] = hosted_drag("stream", "follow-up", "up", follow=True)
report["hosted-follow-up-plain"] = hosted_drag("stream", "follow-up-plain", "up", follow=False)
report["hosted-down"] = hosted_drag("typeset", "down", "down")
# autoscroll=False on the document reaches the diff in it.
report["hosted-off"] = hosted_drag("typeset", "off", "down", view_autoscroll=False)
report["hosted-off-stream"] = hosted_drag("stream", "off-stream", "down", view_autoscroll=False,
                                          follow=False)

def hosted_toggled():
    # The flag changed after the diff was made: the next frame's diff has it.
    view, diff, scene = hosted_scene("typeset", "toggle", True)
    first = diff.autoscroll
    view.autoscroll = False
    scene.settle(2)
    return [first, diff.autoscroll]

report["hosted-toggled"] = hosted_toggled()

def invalid_mouse():
    # A drag whose mouse position goes away (a mouse that left the window with the button down):
    # ImGui's -FLT_MAX is finite and above every pane. The pane stays and the selection keeps.
    view = text_view("typeset")
    scene = pane_of(view, "invalid")
    scene.settle(3)
    scene.settle(3, scroll=3000.0)
    g = scene.geometry
    x = g["left"] + 40.0
    mid = (x, (g["top"] + g["bottom"]) / 2.0)
    scene.frame(mouse=mid)
    scene.frame(button=True)
    scene.frame(mouse=(x + 120.0, mid[1] + 30.0))
    before = selection_of(view)
    rows = [scene.frame(mouse=(-3.4028235e38, -3.4028235e38) if n == 0 else None)
            for n in range(8)]
    after = selection_of(view)
    scene.frame(button=False)
    scene.cool()
    return {"scroll": [r["scroll"] for r in rows], "before": before, "after": after,
            "start": 3000.0}

report["invalid"] = invalid_mouse()

report["module_at_end"] = typesetter.module() is not None
print("REPORT " + json.dumps(report))
"""


def _report_of(stdout: str) -> dict[str, Any]:
    lines = [line for line in stdout.splitlines() if line.startswith("REPORT ")]
    assert len(lines) == 1, stdout[-4000:]
    report: dict[str, Any] = json.loads(lines[0][len("REPORT ") :])
    return report


@pytest.fixture(scope="module")
def drawn() -> dict[str, Any]:
    if not os.environ.get(typesetter.LIBRARY_VARIABLE):
        pytest.skip("IMTYPESET_LIBRARY is not set: see `make test TYPESET=1`")
    done = subprocess.run(
        [sys.executable, "-B", "-c", _CHILD, str(_ROOT)],
        capture_output=True,
        text=True,
        timeout=900,
        check=False,
        env={**os.environ, "PYTHONPATH": str(_ROOT)},
        cwd=str(_ROOT),
    )
    assert done.returncode == 0, done.stdout[-4000:] + done.stderr[-4000:]
    got = _report_of(done.stdout)
    assert got["module"] is True, "IMTYPESET_LIBRARY is set and imtypeset is not in use"
    assert got["load_fonts"] is True and got["ready"] is True, got["reason"]
    return got


def _phase(frames: list[dict[str, Any]], phase: str) -> list[dict[str, Any]]:
    return [frame for frame in frames if frame["phase"] == phase]


def _scrolls(frames: list[dict[str, Any]], key: str = "scroll") -> list[float]:
    return [frame[key] for frame in frames]


def _steps(values: list[float]) -> list[float]:
    return [b - a for a, b in zip(values, values[1:], strict=False)]


def _grows(values: list[float]) -> bool:
    return all(b > a for a, b in zip(values, values[1:], strict=False))


def _falls(values: list[float]) -> bool:
    return all(b < a for a, b in zip(values, values[1:], strict=False))


def _drag_scroll(frames: list[dict[str, Any]], key: str = "scroll") -> list[float]:
    # The scroll at each held frame from the second: the first one is drawn before the scroll its
    # own frame asked for has landed.
    return _scrolls(_phase(frames, "out"), key)[1:]


# ---- TypesetView and TypesetStreamView, vertical -------------------------------------------


@pytest.mark.parametrize("kind", ["typeset", "stream"])
def test_a_drag_below_the_pane_scrolls_it_down_and_the_selection_reaches_the_new_text(
    drawn: dict[str, Any], kind: str
) -> None:
    got = drawn[f"{kind}-down"]
    held = _phase(got["frames"], "out")
    scroll = _drag_scroll(got["frames"])
    assert scroll[0] > 0.0 and _grows(scroll), scroll
    press = _phase(got["frames"], "press")[0]
    # Nothing moved on the frames before the first drag frame landed.
    assert press["scroll"] == _phase(got["frames"], "rest")[-1]["scroll"] == 0.0
    # The selection grows frame after frame (never shrinks while the mouse is below)...
    ends = [frame["selection"][1][0] for frame in held if frame["selection"]]
    assert ends == sorted(ends) and ends[-1] > ends[0]
    texts = [frame["text"] for frame in held]
    assert texts == sorted(texts)
    # ...past what was on screen when the drag began, and its text is copied.
    assert held[-1]["selection"][1][0] >= got["far"], (held[-1]["selection"], got["far"])
    assert f"Paragraph {got['far']:03d}" in got["selected"]


@pytest.mark.parametrize("kind", ["typeset", "stream"])
def test_a_drag_above_the_pane_scrolls_it_up_and_the_selection_reaches_the_new_text(
    drawn: dict[str, Any], kind: str
) -> None:
    got = drawn[f"{kind}-up"]
    held = _phase(got["frames"], "out")
    scroll = _drag_scroll(got["frames"])
    assert _falls(scroll), scroll
    assert scroll[-1] < _phase(got["frames"], "press")[0]["scroll"]
    starts = [frame["selection"][0][0] for frame in held if frame["selection"]]
    assert starts == sorted(starts, reverse=True) and starts[-1] < starts[0]
    assert held[-1]["selection"][0][0] <= got["far"], (held[-1]["selection"], got["far"])
    assert f"Paragraph {got['far']:03d}" in got["selected"]
    texts = [frame["text"] for frame in held]
    assert texts == sorted(texts)


@pytest.mark.parametrize("name", ["typeset-down", "typeset-up", "stream-down", "stream-up"])
def test_a_mouse_held_still_outside_keeps_scrolling_every_frame(
    drawn: dict[str, Any], name: str
) -> None:
    # The position is queued on the first frame only; the pane moves on every one after.
    scroll = _drag_scroll(drawn[name]["frames"])
    assert len(scroll) >= 10
    steps = [abs(s) for s in _steps(scroll)]
    assert all(step > 0.0 for step in steps)
    # And at one rate: the distance past the edge does not change. Whole pixels are what ImGui
    # lands, the fraction carried: a frame's step is the rate or a pixel over it, and over the
    # run the mean is the rate.
    assert max(steps) - min(steps) <= 1.0, steps
    assert sum(steps) / len(steps) == pytest.approx(steps[len(steps) // 2], abs=1.0)


@pytest.mark.parametrize("name", ["typeset-down", "typeset-up", "stream-down", "stream-up"])
def test_scrolling_stops_when_the_mouse_comes_back_inside_and_starts_again_when_it_leaves(
    drawn: dict[str, Any], name: str
) -> None:
    frames = drawn[name]["frames"]
    down = name.endswith("down")
    inside = _phase(frames, "in")
    # One frame after the mouse moved the last scroll it asked for lands; then the pane is still.
    settled = _scrolls(inside)[1:]
    assert len(settled) == 6 and len(set(settled)) == 1, settled
    # The button was never released, so the drag is the view's still: out again, and it goes on.
    again = _scrolls(_phase(frames, "out2"))[1:]
    assert _grows(again) if down else _falls(again), again
    assert again[0] != settled[0]


@pytest.mark.parametrize("name", ["typeset-down", "typeset-up", "stream-down", "stream-up"])
def test_scrolling_stops_when_the_button_is_released_even_with_the_mouse_outside(
    drawn: dict[str, Any], name: str
) -> None:
    frames = drawn[name]["frames"]
    held = _scrolls(_phase(frames, "out2"))
    release = _phase(frames, "release")
    after = _phase(frames, "after")
    assert len(release) == 1 and len(after) == 6
    # The release frame lands the last request of the held frame before it, and nothing after.
    tail = [release[0]["scroll"], *_scrolls(after)]
    assert len(set(tail)) == 1, tail
    assert abs(tail[0] - held[-1]) < 40.0
    # A drag over: the mouse is still outside and nothing moves, frame after frame.


@pytest.mark.parametrize("kind", ["typeset", "stream"])
def test_the_selection_follows_the_mouse_back_inside(drawn: dict[str, Any], kind: str) -> None:
    got = drawn[f"{kind}-down"]
    out = _phase(got["frames"], "out")[-1]["selection"]
    back = _phase(got["frames"], "in")[-1]["selection"]
    # The mouse went from below the pane to its middle: the end of the selection comes back up.
    assert back[1] < out[1]


def test_the_selection_grows_only_to_what_is_in_view_when_the_pane_follows_the_mouse(
    drawn: dict[str, Any],
) -> None:
    # The mouse is 40 px below the pane (or above it), a line and a bit: unclamped, the first
    # frame of the drag selected the text out of sight there. Clamped to the visible edge, the
    # first frame ends in the last block in view and each frame after in what has come in.
    for kind in ("typeset", "stream"):
        down = drawn[f"{kind}-down"]
        held = _phase(down["frames"], "out")
        assert held[0]["selection"][1][0] < down["far"], (held[0]["selection"], down["far"])
        # `block_rect` answers a frame behind the scroll that has just landed: what the
        # selection reached on a frame is in view on the next (measured, not argued).
        for now, later in zip(held, held[1:], strict=False):
            assert now["selection"][1][0] <= later["last_vis"], (now, later)
        up = drawn[f"{kind}-up"]
        held = _phase(up["frames"], "out")
        assert held[0]["selection"][0][0] > up["far"], (held[0]["selection"], up["far"])
        for frame in held:
            assert frame["selection"][0][0] >= frame["first_vis"], frame


def test_the_diff_view_selects_only_to_the_rows_in_view_too(drawn: dict[str, Any]) -> None:
    for name in ("diff-down", "diff-up"):
        held = _phase(drawn[name]["frames"], "out")
        for frame in held:
            if name == "diff-down":
                assert _position(frame["selection"], 1)[:3] <= tuple(frame["last_vis"]), frame
            else:
                assert _position(frame["selection"], 0)[:3] >= tuple(frame["first_vis"]), frame


# ---- speed -----------------------------------------------------------------------------------


def _rate(scroll: list[float]) -> float:
    # The scroll of one frame in the middle of a held drag, from a run of positions.
    steps = _steps(scroll[2:])
    return steps[len(steps) // 2]


def test_the_scroll_speed_grows_with_the_distance_past_the_edge(drawn: dict[str, Any]) -> None:
    rates = [_rate(drawn["distances"][d]) for d in ("5", "20", "80")]
    assert rates == sorted(rates) and len(set(rates)) == 3, rates
    up = [-_rate(drawn["distances_up"][d]) for d in ("5", "20", "80")]
    assert up == sorted(up) and len(set(up)) == 3, up


def test_the_scroll_speed_is_bounded_however_far_the_mouse_is(drawn: dict[str, Any]) -> None:
    far = [_rate(drawn["distances"][d]) for d in ("3000", "20000")]
    assert far[0] == pytest.approx(far[1], rel=0.01)
    near = _rate(drawn["distances"]["80"])
    assert far[0] >= near
    # The ceiling, in pixels a second, at 60 frames a second: no more than the helper's.
    assert far[0] == pytest.approx(MAX_SPEED / 60.0, rel=0.02)
    assert _rate(drawn["distances"]["400"]) <= far[0] + 0.01
    up = [-_rate(drawn["distances_up"][d]) for d in ("3000",)]
    assert up[0] == pytest.approx(far[0], rel=0.02)


@pytest.mark.parametrize("name", ["rates", "rates_up"])
def test_a_second_of_a_drag_scrolls_the_same_at_30_60_and_144_frames_a_second(
    drawn: dict[str, Any], name: str
) -> None:
    # The same 30 px past the edge for the same wall time. Each run is `fps` frames; the last
    # recorded scroll is the one the frame after the last held frame saw.
    totals = {fps: abs(runs[-1] - runs[0]) for fps, runs in drawn[name].items()}
    assert totals["60"] > 100.0, totals
    assert totals["30"] == pytest.approx(totals["60"], rel=0.06), totals
    assert totals["144"] == pytest.approx(totals["60"], rel=0.06), totals


def test_a_step_under_half_a_pixel_a_frame_still_scrolls_the_pane(drawn: dict[str, Any]) -> None:
    # 5 px past the edge at 1000 frames a second asks for 0.17 px a frame, which ImGui rounds
    # to nothing; carried from frame to frame it is 170 px a second, half a second here.
    scroll = drawn["fast_small"]
    moved = scroll[-1] - scroll[3]
    assert moved == pytest.approx(0.5 * (120.0 + 10.0 * 5.0), abs=8.0), moved
    assert _grows(scroll[5:][::10])


def test_the_stream_view_scrolls_by_the_same_speed_rule(drawn: dict[str, Any]) -> None:
    near, far = (_rate(drawn["stream_distances"][d]) for d in ("20", "3000"))
    assert near < far
    assert far == pytest.approx(MAX_SPEED / 60.0, rel=0.02)
    # Same distance, same step: the stream view is the typeset view's drag.
    assert near == pytest.approx(_rate(drawn["distances"]["20"]), rel=0.01)


# ---- nothing scrolls without a drag the view owns ------------------------------------------


def _all_still(frames: list[dict[str, Any]]) -> bool:
    return len({frame["scroll"] for frame in frames}) == 1


def test_the_mouse_hovering_below_the_pane_with_no_button_scrolls_nothing(
    drawn: dict[str, Any],
) -> None:
    got = drawn["hover"]
    assert _all_still(got["frames"]) and got["frames"][0]["scroll"] == 0.0
    assert got["selection"] is None


def test_a_drag_begun_outside_the_view_scrolls_nothing(drawn: dict[str, Any]) -> None:
    # Pressed on the pane's own empty space above the view, then taken below the pane.
    got = drawn["outside"]
    assert _all_still(got["frames"]) and got["frames"][0]["scroll"] == 0.0
    assert got["selection"] is None


def test_a_drag_in_one_view_scrolls_the_pane_once_not_once_for_each_view_in_it(
    drawn: dict[str, Any],
) -> None:
    scroll = drawn["pair"]["scroll"]
    # The records are: rest, move, press, then the 12 held frames; the first of those is drawn
    # before its own scroll lands, so the run of scrolls begins at the fifth.
    held = scroll[4:15]
    assert held[0] > 0.0 and _grows(held), scroll
    alone = _steps(drawn["alone"][4:])
    # `alone` is a run in a pane of one view with a mouse 60 px past the edge, and this one's 60.
    # Same rule, same steps: a second view in the pane adds none.
    assert _steps(held)[3] == pytest.approx(alone[3], rel=0.02)
    assert drawn["pair"]["other_selection"] is None


def test_a_drag_another_view_owns_does_not_scroll_for_a_view_with_a_selection(
    drawn: dict[str, Any],
) -> None:
    got = drawn["another"]
    held = got["scroll"][4:]
    assert _grows(held[1:-1]) or _grows(held[1:])
    # The first view's selection was given up when the second began its own.
    assert got["other"] is None
    assert got["owner"] == [False, True]


def test_a_selection_and_a_mouse_outside_scroll_nothing_without_a_drag(
    drawn: dict[str, Any],
) -> None:
    assert len(set(drawn["selected_only"])) == 1 and drawn["selected_only"][0] == 0.0


def test_with_autoscroll_off_nothing_scrolls_and_the_selection_still_extends(
    drawn: dict[str, Any],
) -> None:
    got = drawn["opt_out"]
    assert got["flag"] is False and got["after"] is True
    assert _all_still(got["frames"])
    held = _phase(got["frames"], "out")
    ends = [frame["selection"][1] for frame in held if frame["selection"]]
    assert ends and ends[-1] >= ends[0]
    # What is under a mouse 80 px below a 400 px pane is selected, though it is out of sight:
    # some thirty lines down, the paragraphs here being about 30 px apart.
    assert ends[-1][0] >= 8, ends


def test_the_attribute_turns_it_off_as_the_constructor_argument_does(
    drawn: dict[str, Any],
) -> None:
    assert len(set(drawn["opt_out_attribute"])) == 1


# ---- the stream view's tail ------------------------------------------------------------------


def test_a_drag_up_from_the_followed_tail_is_not_pinned_back_to_the_end(
    drawn: dict[str, Any],
) -> None:
    got = drawn["follow"]
    pinned, maximum = got["pinned"]
    assert pinned == maximum > 1000.0  # the tail is followed
    scroll = _drag_scroll(got["frames"])
    assert _falls(scroll), scroll
    # Released and still: the reader stays where the drag took them, not at the end.
    after = _scrolls(_phase(got["frames"], "after"))
    assert len(set(after)) == 1 and after[0] < maximum - 100.0


def test_a_drag_below_the_pane_at_the_followed_tail_goes_nowhere(drawn: dict[str, Any]) -> None:
    got = drawn["tail_below"]
    pinned, maximum = got["pinned"]
    assert pinned == maximum
    assert set(got["scroll"]) == {maximum}


# ---- the diff view ---------------------------------------------------------------------------


def _position(selection: list[list[int]], end: int) -> tuple[int, ...]:
    return tuple(selection[end])


def test_the_diff_view_scrolls_down_for_a_drag_below_and_the_selection_reaches_new_rows(
    drawn: dict[str, Any],
) -> None:
    got = drawn["diff-down"]
    scroll = _drag_scroll(got["frames"])
    assert scroll[0] > 0.0 and _grows(scroll), scroll
    held = _phase(got["frames"], "out")
    ends = [_position(f["selection"], 1) for f in held if f["selection"]]
    assert ends == sorted(ends) and ends[-1] > ends[0]
    # Past the last row that was on screen when the drag began.
    assert ends[-1][:3] > tuple(got["edge"]), (ends[-1], got["edge"])


def test_the_diff_view_scrolls_up_for_a_drag_above_and_the_selection_reaches_new_rows(
    drawn: dict[str, Any],
) -> None:
    got = drawn["diff-up"]
    scroll = _drag_scroll(got["frames"])
    assert _falls(scroll), scroll
    held = _phase(got["frames"], "out")
    starts = [_position(f["selection"], 0) for f in held if f["selection"]]
    assert starts == sorted(starts, reverse=True) and starts[-1] < starts[0]
    assert starts[-1][:3] < tuple(got["edge"]), (starts[-1], got["edge"])


@pytest.mark.parametrize("name", ["diff-down", "diff-up"])
def test_the_diff_view_stops_vertically_on_release_and_when_the_mouse_comes_back(
    drawn: dict[str, Any], name: str
) -> None:
    frames = drawn[name]["frames"]
    inside = _scrolls(_phase(frames, "in"))[1:]
    assert len(set(inside)) == 1, inside
    again = _scrolls(_phase(frames, "out2"))[1:]
    assert _grows(again) if name == "diff-down" else _falls(again)
    tail = [_phase(frames, "release")[0]["scroll"], *_scrolls(_phase(frames, "after"))]
    assert len(set(tail)) == 1, tail


def test_the_diff_view_scrolls_its_code_right_and_the_selection_reaches_the_new_columns(
    drawn: dict[str, Any],
) -> None:
    frames = drawn["diff-right"]
    scroll = _drag_scroll(frames, "scroll_x")
    assert scroll[0] > 0.0 and _grows(scroll), scroll
    held = _phase(frames, "out")
    ends = [_position(f["selection"], 1)[3] for f in held if f["selection"]]
    assert ends == sorted(ends) and ends[-1] > ends[0]
    # The pane itself did not move vertically: the mouse is level with the row it began on.
    assert len(set(_scrolls(frames))) == 1


def test_the_diff_view_scrolls_its_code_left_for_a_drag_before_the_code(
    drawn: dict[str, Any],
) -> None:
    frames = drawn["diff-left"]
    scroll = _drag_scroll(frames, "scroll_x")
    assert _falls(scroll), scroll
    assert scroll[0] < 1500


@pytest.mark.parametrize("name", ["diff-right", "diff-left"])
def test_the_diff_view_stops_sideways_on_release_and_when_the_mouse_comes_back(
    drawn: dict[str, Any], name: str
) -> None:
    frames = drawn[name]
    inside = _scrolls(_phase(frames, "in"), "scroll_x")[1:]
    assert len(set(inside)) == 1, inside
    again = _scrolls(_phase(frames, "out2"), "scroll_x")[1:]
    assert _grows(again) if name == "diff-right" else _falls(again), again
    tail = [
        _phase(frames, "release")[0]["scroll_x"],
        *_scrolls(_phase(frames, "after"), "scroll_x"),
    ]
    assert len(set(tail)) == 1, tail


def test_the_diff_view_s_sideways_speed_grows_with_distance_and_is_bounded(
    drawn: dict[str, Any],
) -> None:
    runs = drawn["diff-distances"]

    def per_frame(distance: str) -> float:
        steps = _steps(runs[distance][3:])  # whole pixels: take the mean of the held frames
        return sum(steps[2:11]) / len(steps[2:11])

    rates = [per_frame(d) for d in ("5", "20", "80", "400")]
    assert rates == sorted(rates) and len(set(rates)) == 4, rates
    far = [per_frame(d) for d in ("3000", "20000")]
    assert far[0] == pytest.approx(far[1], rel=0.02)
    assert far[0] == pytest.approx(MAX_SPEED / 60.0, rel=0.05)
    assert rates[-1] <= far[0] + 0.5


def test_the_diff_view_scrolls_the_same_in_a_second_at_any_frame_rate(
    drawn: dict[str, Any],
) -> None:
    totals = {fps: runs[-1] - runs[3] for fps, runs in drawn["diff-rates"].items()}
    assert totals["60"] > 100.0, totals
    assert totals["30"] == pytest.approx(totals["60"], rel=0.06), totals
    assert totals["144"] == pytest.approx(totals["60"], rel=0.06), totals
    vertical = {fps: abs(runs[-1] - runs[0]) for fps, runs in drawn["diff-rates-v"].items()}
    assert vertical["60"] > 100.0, vertical
    assert vertical["30"] == pytest.approx(vertical["60"], rel=0.06), vertical
    assert vertical["144"] == pytest.approx(vertical["60"], rel=0.06), vertical


def test_the_diff_view_scrolls_nothing_without_a_drag_it_owns(drawn: dict[str, Any]) -> None:
    got = drawn["diff-not-owned"]
    assert set(map(tuple, got["hover"])) == {(0.0, 0.0)}
    assert set(map(tuple, got["outside"])) == {(0.0, 0.0)}
    assert got["outside_selection"] is None
    # Switched off: the window does not move up or down; the view's own code still scrolls
    # sideways, as it did before there was a flag (the mouse is past the pane's right edge).
    assert {y for y, _ in got["opt_out"]} == {0.0}
    xs = [x for _, x in got["opt_out"]]
    assert xs[-1] > 0.0 and xs == sorted(xs)


# ---- a hosted diff in a document -------------------------------------------------------------


def test_a_hosted_diff_dragged_up_in_a_followed_stream_is_not_pinned_back_to_the_end(
    drawn: dict[str, Any],
) -> None:
    # The stream view follows its tail and sends the window to the end after it has drawn; the
    # drag is the diff's, hosted in the stream's window, and the stream must let it scroll.
    for name in ("hosted-follow-up", "hosted-follow-up-plain"):
        got = drawn[name]
        assert got["start"] == got["final"]["max"] > 500.0  # the pane began at the end
        scroll = _drag_scroll(got["frames"])
        assert _falls(scroll), (name, scroll)
        assert got["final"]["scroll"] < got["final"]["max"] - 100.0
        after = _scrolls(_phase(got["frames"], "after"))
        assert len(set(after)) == 1  # released: it stays where the drag left it


def test_a_hosted_diff_dragged_below_the_pane_scrolls_the_document(drawn: dict[str, Any]) -> None:
    got = drawn["hosted-down"]
    scroll = _drag_scroll(got["frames"])
    assert scroll[0] > 0.0 and _grows(scroll), scroll
    assert got["diff_flag"] is True


@pytest.mark.parametrize("name", ["hosted-off", "hosted-off-stream"])
def test_autoscroll_false_on_the_document_reaches_the_diffs_in_it(
    drawn: dict[str, Any], name: str
) -> None:
    got = drawn[name]
    assert got["diff_flag"] is False
    assert len({frame["scroll"] for frame in got["frames"]}) == 1
    # The selection still follows the mouse, as for a diff on its own with the flag off.
    assert _phase(got["frames"], "out")[-1]["diff_text"] > 0


def test_a_flag_changed_after_the_diff_was_made_reaches_it(drawn: dict[str, Any]) -> None:
    assert drawn["hosted-toggled"] == [True, False]


# ---- the mouse that is not anywhere ----------------------------------------------------------


def test_a_drag_whose_mouse_position_is_invalid_neither_scrolls_nor_moves_the_selection(
    drawn: dict[str, Any],
) -> None:
    got = drawn["invalid"]
    assert set(got["scroll"]) == {got["start"]}
    assert got["after"] == got["before"] and got["before"] is not None
