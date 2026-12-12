"""`copy_format`: what Ctrl+C and `copy()` write without a `copy_as`."""

from __future__ import annotations

import os
from typing import Any

import pytest

from imscribe import typesetter
from imscribe.theme import Theme
from imscribe.typeset_markdown import MarkdownStream
from imscribe.ui.typeset_stream_view import TypesetStreamView
from imscribe.ui.typeset_view import COPY_FORMATS, TypesetView

pytestmark = pytest.mark.skipif(
    not os.environ.get(typesetter.LIBRARY_VARIABLE),
    reason="IMTYPESET_LIBRARY is not set: see `make test TYPESET=1`",
)
THEME = Theme.build()
CASES = [
    ({}, "plain"),
    ({"copy_format": "markdown"}, "**b**"),
    ({"copy_format": "markdown", "copy_as": lambda view: "host"}, "host"),
]


@pytest.mark.parametrize(("options", "want"), CASES)
def test_copy_and_ctrl_c_write_the_chosen_format(
    monkeypatch: pytest.MonkeyPatch, fake_keys: Any, options: dict[str, object], want: str
) -> None:
    view = TypesetView("**b**", theme=THEME, **options)  # type: ignore[arg-type]
    view.select_all()
    clipboard = fake_keys()
    monkeypatch.setattr(TypesetView, "selected_text", lambda self: "plain")
    view.copy()
    view.handle_keys()
    assert clipboard == [want, want]


def test_the_setting_is_checked_and_a_stream_view_takes_it() -> None:
    assert COPY_FORMATS == ("text", "markdown")
    view = TypesetStreamView(MarkdownStream(THEME), copy_format="markdown")
    assert view.copy_format == "markdown" and view.set_copy_format("text")
    with pytest.raises(ValueError, match="copy_format"):
        view.set_copy_format("html")
