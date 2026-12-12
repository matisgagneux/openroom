"""The people and projects OpenRoom stands on are thanked in one file, ACKNOWLEDGEMENTS.md, at the repository's root.

Held here: the file is there and thanks each by name, with links that lead somewhere; the README,
CONTRIBUTING.md and the reference point at it and name nobody themselves. The legal notices (LICENSE, NOTICE, copyright lines) are not credits and are not this test's business."""
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
THANKS = REPO / "ACKNOWLEDGEMENTS.md"
# Who the file thanks by name. None of these is written on the repository's other front pages.
NAMED = ("PiMeet", "Peter Mansour", "pmansour", "ben-abeo", "MacFadyen", "Tiphonet", "Raphitpt", "Matt Hanley", "Inflection-Space-Systems")


def read(path):
    return (REPO / path).read_text(encoding="utf-8")


def test_the_file_thanks_each_by_name_and_its_links_lead_somewhere():
    text = THANKS.read_text(encoding="utf-8")
    assert text.startswith("# Thanks and acknowledgements\n")
    assert "**Thank you, Ben.**" in text and "[ben-abeo/croom.to](https://github.com/ben-abeo/croom.to)" in text   # the fork, by name, once
    assert text.count("https://github.com/ben-abeo/croom.to") == 1
    assert "**[PiMeet](https://github.com/pmansour/pimeet)** by Peter Mansour" in text
    assert "**John MacFadyen** ([johnmacfadyen](https://github.com/johnmacfadyen))" in text
    assert "**Raphaël Tiphonet** ([Raphitpt](https://github.com/Raphitpt))" in text
    assert "**[Inflection-Space-Systems/croom.to](https://github.com/Inflection-Space-Systems/croom.to)** by Matt Hanley" in text
    for credit in ("[Lucide](https://lucide.dev)", "[Lexend](https://www.lexend.com)", "[Inter](https://rsms.me/inter/)"):
        assert credit in text, credit
    for target in ("docs/superpowers", "docs/reference.md#read-a-microsoft-365-room-calendar",
                   "docs/superpowers/research/2026-11-29-teams-join-findings.md", "src/openroom/control/static/backgrounds/CREDITS.md"):
        assert f"]({target})" in text, target                       # written from the repository's root, where the file is
        assert (REPO / target.split("#")[0]).exists(), target


def test_the_readme_points_at_the_file_and_names_nobody():
    front = read("README.md")
    assert "· [Acknowledgements](ACKNOWLEDGEMENTS.md) ·" in front.splitlines()[11]          # the line of links under the badges
    section = front[front.index("## Acknowledgements\n"):front.index("## License\n")]
    assert "[ACKNOWLEDGEMENTS.md](ACKNOWLEDGEMENTS.md)" in section
    assert len([line for line in section.splitlines()[1:] if line.strip()]) <= 2           # a pointer, not a second copy
    assert "#thanks-and-acknowledgements" not in front and "## Thanks and acknowledgements" not in front
    for name in (*NAMED, "Thank you, Ben"):
        assert name not in front, name
    assert not re.search(r"\b(started|launched|founded) by\b", front, flags=re.I)


@pytest.mark.parametrize("page", ["CONTRIBUTING.md", "SECURITY.md", "docs/quick-start.md", "docs/reference.md", "README.fr.md"])
def test_the_other_front_pages_name_nobody_either(page):
    text = read(page)
    if page == "docs/reference.md":
        # Its index of design specs says whose design one of them is, in the row that links the spec: design history, kept as written.
        rows = [line for line in text.splitlines() if "Matt Hanley" in line or "Inflection-Space-Systems" in line]
        assert len(rows) == 1 and "](../docs/superpowers/specs/2026-11-29-dashboard-device-authentication-design.md)" in rows[0]
        text = text.replace(rows[0], "")
    for name in NAMED:
        assert name not in text, name
    assert not re.search(r"\bBen\b", text)                          # not even as the example of someone who books a meeting
    assert "#thanks-and-acknowledgements" not in text


def test_contributing_and_the_reference_point_at_the_file():
    assert "are thanked in\n[ACKNOWLEDGEMENTS.md](ACKNOWLEDGEMENTS.md)." in read("CONTRIBUTING.md")
    reference = read("docs/reference.md")
    assert "| Run in real conference rooms, in the fork this work came from. | [Acknowledgements](../ACKNOWLEDGEMENTS.md) |" in reference
    assert 'room then shows "Alex" for every meeting Alex books and finds no Zoom or Meet link to join.' in reference

