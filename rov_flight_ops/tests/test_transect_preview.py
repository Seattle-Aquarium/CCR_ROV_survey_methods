"""The dive profile actually reaches the Transects tab.

`widgets.Label` is a plain Tk label and cannot show a CTkImage. The preview
was given one, and every preview ended in a TclError after the work was done.
"""

from __future__ import annotations

from PIL import Image

from rov_flight_ops.gui.transectsetup import _Preview


def test_the_preview_picture_is_shown_and_can_be_drawn_again(app):
    page = app.pages["transects"]
    stats = [{"name": "T1", "seconds": 60.0, "depth_min": 1.0, "depth_max": 2.0}]
    try:
        for color in ("navy", "teal"):              # a second preview replaces the first
            page._show(_Preview(Image.new("RGB", (98, 30), color), stats, [], "a test"))
            app.update_idletasks()
            assert str(page.preview_img.cget("image")) == str(page._profile_img)
            assert page.preview_img.winfo_reqwidth() >= 98
            assert page.preview_img.winfo_manager() == "grid"
            assert "T1: 1.0 min" in page.preview_note.cget("text")
    finally:
        page.preview_img.grid_remove()
