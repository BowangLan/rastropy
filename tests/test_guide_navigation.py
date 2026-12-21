"""Protect the path from a comparison in the README to its example and evidence."""

import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / "README.md"
GUIDE = ROOT / "docs/guide"
INDEX = GUIDE / "README.md"
PAGES = [HOME, *sorted(GUIDE.glob("*.md"))]


def links(page):
    for target in re.findall(r"\]\(([^)]+)\)", page.read_text()):
        url = urlsplit(target)
        if url.scheme:
            continue
        yield (
            (page.parent / unquote(url.path)).resolve() if url.path else page,
            unquote(url.fragment),
        )


def test_guides_have_a_round_trip_to_the_front_page():
    chapters = set(PAGES) - {HOME, INDEX}
    assert chapters
    assert INDEX in {path for path, _ in links(HOME)}
    assert chapters <= {path for path, _ in links(INDEX)}
    for path in chapters:
        neighbors = {target for target, _ in links(path)}
        assert {HOME, INDEX} <= neighbors
    for page in PAGES:
        for target, fragment in links(page):
            assert target.is_relative_to(ROOT) and target.exists(), (page.name, target)
            if not fragment or target not in PAGES:
                continue
            # The linked headings in the guides use ordinary words and punctuation.
            headings = re.findall("^#+ (.*)$", target.read_text(), re.M)
            assert fragment in {
                re.sub(r"[^\w -]", "", s.lower()).replace(" ", "-") for s in headings
            }, (page, target, fragment)


@pytest.mark.parametrize("page", PAGES, ids=lambda p: str(p.relative_to(ROOT)))
def test_chart_links_and_accessible_alternatives(page):
    source = page.read_text()
    parts = re.findall(r"<picture>(.*?)</picture>", source, re.S)
    assert len(parts) == source.count("<picture>") == source.count("</picture>")
    for picture in parts:
        (mobile,) = re.findall(r'<source media="\(max-width: 640px\)" srcset="([^"]+)"', picture)
        ((desktop, alt),) = re.findall(r'<img src="([^"]+)" alt="([^"]+)"', picture)
        assert alt.strip() and mobile == desktop.removesuffix(".svg") + "-mobile.svg"
        for name in (mobile, desktop):
            path = (page.parent / name).resolve()
            assert path.is_relative_to(ROOT)
            svg = ElementTree.parse(path).getroot()
            assert svg.tag == "{http://www.w3.org/2000/svg}svg"
    assert source.count("```") % 2 == 0
    assert source.count("<details>") == source.count("</details>")


def test_home_has_separate_comparisons_for_searches_calls_and_projects():
    text = HOME.read_text()
    pairs = {
        "Astropy vs. Rastropy": "docs/benchmarks/method_overview/times.svg",
        "Common Astropy calls": "docs/benchmarks/development378/overview.svg",
        "How fast are the ten projects?": "assets/workflow-timings.svg",
    }
    for title, image in pairs.items():
        part = text.split("## " + title + "\n", 1)[1].split("\n## ", 1)[0]
        assert f'src="{image}"' in part and "Astropy" in part and "Rastropy" in part
    assert text.index("docs/benchmarks/method_overview/times.svg") < text.index(
        "## Install with uv"
    )
    assert "one of ten" in text and "slower" in text


@pytest.mark.parametrize("study", [310, 311, 312, 352])
def test_chart_command_checks_the_moved_descriptions(study):
    """These four commands used to resolve the page indirectly via its directory."""
    path = ROOT / f"docs/benchmarks/development{study}/charts.py"
    subprocess.run(
        [sys.executable, "-B", str(path), "--check"],
        env=dict(os.environ, PYTHONPATH=str(ROOT)),
        cwd=ROOT,
        check=True,
    )
