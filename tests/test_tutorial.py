"""Test the build-along tutorial page -- its code must really work.

The tutorial in ``docs/tutorial.md`` has readers write a tiny job scheduler
themselves. These tests pull the code out of the page and run it, so the
page can never show an output its own program doesn't print.
"""

import re
import runpy
from pathlib import Path
from typing import Any

import pytest

TUTORIAL = Path(__file__).parent.parent / "docs" / "tutorial.md"
PROGRAM_MARKERS = ("<!-- tutorial:program:start -->", "<!-- tutorial:program:end -->")
OUTPUT_MARKERS = ("<!-- tutorial:output:start -->", "<!-- tutorial:output:end -->")
DEFINITION_START = re.compile(r"(import |from |def |class |    def |[A-Z][A-Z0-9_]* = )")
PROGRAM_FILE = "tiny_scheduler.py"
EXAMPLE_FILE = "example.py"
EXAMPLE_WITH_OUTPUT = re.compile(
    r"```python\n((?:(?!```).)*)```\s*```text\n((?:(?!```).)*)```", re.DOTALL
)
STEP_EXAMPLES = 6


def _page() -> str:
    """Return the tutorial page's markdown."""
    return TUTORIAL.read_text(encoding="utf-8")


def _between(text: str, markers: tuple[str, str]) -> str:
    """Return the body of the single fenced block between two HTML-comment markers."""
    start, end = markers
    section = text.split(start, 1)[1].split(end, 1)[0]
    return section.split("\n", 2)[2].rsplit("```", 1)[0]


def _is_definition(block: str) -> bool:
    """Return True if a code block is part of the program rather than a try-it example."""
    return DEFINITION_START.match(block) is not None


def _python_blocks(text: str) -> list[str]:
    """Return every fenced Python block on the page, in order."""
    return re.findall(r"```python\n(.*?)```", text, re.DOTALL)


def _step_examples(text: str) -> list[tuple[str, str]]:
    """Return each step's example code with the output shown right under it."""
    return [
        (code, output)
        for code, output in EXAMPLE_WITH_OUTPUT.findall(text)
        if not _is_definition(code)
    ]


def _write_program(folder: Path) -> Path:
    """Save the page's finished program to a file, as a reader would."""
    path = folder / PROGRAM_FILE
    path.write_text(_between(_page(), PROGRAM_MARKERS), encoding="utf-8")
    return path


class TestFinishedProgram:
    """The whole program at the end of the page."""

    def test_prints_exactly_what_the_page_shows(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Verify running the program prints the output block shown under it."""
        runpy.run_path(str(_write_program(tmp_path)), run_name="__main__")
        assert capsys.readouterr().out == _between(_page(), OUTPUT_MARKERS)

    def test_every_step_appears_in_the_finished_program(self) -> None:
        """Verify each step's code is copied word for word into the whole program."""
        page = _page()
        program = _between(page, PROGRAM_MARKERS)
        steps = [block for block in _python_blocks(page) if _is_definition(block)]
        assert steps
        for step in steps:
            if step != program:
                assert step in program


class TestStepOutputs:
    """The small outputs shown after the examples in each step."""

    def test_page_has_an_example_for_every_step(self) -> None:
        """Verify the examples are found, so the next test can't pass by checking nothing."""
        assert len(_step_examples(_page())) == STEP_EXAMPLES

    def test_each_example_prints_what_the_page_shows(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Verify running the examples in order prints each output block on the page."""
        names: dict[str, Any] = runpy.run_path(str(_write_program(tmp_path)))
        example = tmp_path / EXAMPLE_FILE
        for code, output in _step_examples(_page()):
            example.write_text(code, encoding="utf-8")
            names = runpy.run_path(str(example), init_globals=names)
            assert capsys.readouterr().out == output
