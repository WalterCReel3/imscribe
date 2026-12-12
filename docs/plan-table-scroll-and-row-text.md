# Plans: `table_overflow="scroll"`, and typeset text in rows and widgets

Plans only; no code. From a read-only pass over the tree. **Nothing here is
measured.** Every line count is an estimate, and every claim
marked "(inferred)" is a reading of the code or the library's header
(`imtypeset.h`), not something run. Functions are named rather than numbered
because lines move. Neither plan needs a change in imtypeset.

## Plan A: `table_overflow="scroll"` (about 110 lines of code net, 100 of tests)

1. **Refactor.** `TypesetView._grown` caches each code block's right edge
   (`_code_rights`); widen it to record each table's `table_geometry` right
   edge. A table past the measure is "wide". `content_width` stays what it is
   today with no `"grow"`: the measure.
2. **Refactor.** Move `TypesetDiffView._handle_wheel` and `_scrollbar` (the
   sideways wheel and bar; about 50 lines) into one shared function used by the
   diff view and by tables. Moves code; adds none.
3. **Draw in bands.** Draw each wide table in view at `x - its scroll`, clipped
   to the measure and to the table's top and bottom. Draw the rest of the
   document once per gap, each under its own clip: 1 + 2k draws for k wide
   tables in view. The library draws selection, find marks and colours inside
   each draw, so they stay exact (inferred, from `imtypeset.h`). (Inferred: cheap, because the library skips
   lines outside the clip.) Precedent: `TypesetDiffView.draw` draws its code
   document at `x - scroll_x` under `push_clip_rect`.
4. **Mouse.** Add the band's scroll to the local position (one helper) before
   `hit_test` and `select_range` in `TypesetView._handle_mouse`. Copy is unchanged.
5. **`scroll_to`** into a wide table scrolls the table sideways, reusing the
   `code_overflow="grow"` branch's `scroll_for` call.
6. `span_rects`, `block_rect` and the `table_*` methods stay in document
   coordinates. Add a public `table_scroll(block)` for hosts.
7. **Scrollbar.** A thin bar over the table's bottom padding, on hover.
   (Inferred UI choice: the library reserves no space under a table.)

Tests: `content_width` equals the measure with a 12-column identifier table;
a find mark moves with the scroll; a dragged selection copies exactly;
`scroll_to` reveals sideways.

Optional imtypeset changes that would shorten it: (a) a table `Extent` that
reserves room for the bar; (b) a per-block sideways offset honoured by draw,
hit test, range rects and caret, which removes steps 3 and 4. pptmstr could
then drop its roughly 125-line table host and 35 lines of find and reveal
forwarding (an estimate, not counted here).

## Plan B: typeset text in rows and widgets (about 120 lines of code, 140 of tests; less after A)

**(i) A clipped one-line selectable run in a clickable row** (about 35 code,
50 tests). Add `one_line=True` to `TypesetView`: lay out at width 1e6 in
`_column_px`, draw under `push_clip_rect` to the width, claim one pitch with
`fixed_line_height`. Selection, copy, find, links and fallback come from the
view. Character fallback exists in typeset text (inferred: Regular, Math and Code
faces before U+FFFD), and the U+FFFD seen today comes from ImGui's own label
font (inferred, not reproduced).
The real problem is the row's click: the view's press makes an
`invisible_button` in `_handle_mouse`, which takes the click. Add a click-through mode
that starts a selection only once the mouse drags. imscribe draws the ellipsis
when the block passes the width.

**(ii) A typeset label in an ImGui widget** (about 40 code, 40 tests). A helper
draws the widget (button, selectable; `tree_node_ex` plus `same_line`) with a
`##id` label sized to the text's natural width plus frame padding, then draws
the one-line view at the item's min corner plus frame padding with mouse
handling off. Add `natural_width`. Tooltips work today (inferred: `begin_tooltip`, then
`draw`; not run). (Inferred: the line pitch may need setting to the frame height; the
library's line height is 1.35.)

**(iii) Many selectable notices, without a view each** (about 45 code on top of
A, 50 tests). Notices that sit together become one `TypesetView` with one block
each (an append is one edit). Notices scattered among widgets: generalise A's
band draw into `draw_blocks(first, stop)`, which draws a slice of one document
at the cursor under a clip, with the mouse converted the same way. One
document, one selection, many places. Rejected: the library's `selectable_text`
per notice, which has no inline styling and whose selection would not join
imscribe's selection ownership.

**Order for net size:** the scrollbar refactor (A2), then A's band draw (A3),
which B(iii) reuses. B(i) and B(ii) share `one_line`.
