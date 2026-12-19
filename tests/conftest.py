"""Shared pytest fixtures."""

import json
from pathlib import Path

import pytest

from english_exam_bot.data.dataset_loader import load_exercises


@pytest.fixture
def dataset_dir(tmp_path: Path) -> Path:
    """Create small fixture data shaped like a source dataset directory."""
    reading = tmp_path / "practice_drills" / "reading"
    writing = tmp_path / "practice_drills" / "writing"
    listening = tmp_path / "practice_drills" / "listening"
    reading.mkdir(parents=True)
    writing.mkdir(parents=True)
    listening.mkdir(parents=True)
    (reading / "sample.json").write_text(
        json.dumps(
            {
                "title": "Reading sample",
                "passage": "A short passage.",
                "questions": [
                    {"question": "What is this?", "answer": "A"},
                    {"question": "Choose a number", "answer": ["2", "two"]},
                ],
            }
        ),
        encoding="utf-8",
    )
    (writing / "sample.json").write_text(
        json.dumps({"title": "Writing task", "task": "Discuss both views."}),
        encoding="utf-8",
    )
    (listening / "sample.json").write_text(
        json.dumps(
            {
                "title": "Listening sample",
                "transcript": "Audio transcript",
                "questions": [{"question": "Name?", "correct_answer": "Alex"}],
            }
        ),
        encoding="utf-8",
    )
    return tmp_path


@pytest.fixture
def exercises(dataset_dir: Path):
    """Load fixture exercises."""
    return load_exercises(dataset_dir)
