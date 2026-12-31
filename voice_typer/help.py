"""The User Guide window, and where its content lives.

The guide is a markdown file under `docs/`, rendered by
`windowchrome.show_markdown()` (`../windowchrome/README.md` §5). The same file
is the repository's documentation and the app's, as in Crenel.
"""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtWidgets import QWidget
from windowchrome import show_markdown

from . import APP_NAME

# `docs/` sits beside the package. `packaging/build-deb.sh` installs the whole
# tree into /usr/lib/voxenter beside the package for this reason.
DOCS_DIR = Path(__file__).resolve().parent.parent / "docs"


def show_user_guide(parent: QWidget | None = None) -> None:
    """Open the guide, or bring it to the front if it is open already."""
    show_markdown(
        DOCS_DIR / "USER_GUIDE.md",
        parent,
        title=f"{APP_NAME} — User Guide",
        shared_look=True,
    )
