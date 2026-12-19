"""Typed domain models for IELTS exercises."""

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path


class Section(StrEnum):
    """Supported IELTS sections."""

    LISTENING = "listening"
    READING = "reading"
    WRITING = "writing"


@dataclass(frozen=True, slots=True)
class Question:
    """One IELTS question."""

    prompt: str
    answers: tuple[str, ...] = ()
    accepted_answers: tuple[str, ...] = ()
    options: tuple[str, ...] = ()
    question_type: str = ""
    number: int = 0
    metadata: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Exercise:
    """Normalized exercise independent from source JSON schema."""

    exercise_id: str
    section: Section
    title: str
    instructions: str
    content: str
    questions: tuple[Question, ...] = ()
    audio_files: tuple[Path, ...] = ()
    image_files: tuple[Path, ...] = ()
    source_file: Path = field(default_factory=Path)
    raw: dict[str, object] = field(default_factory=dict)
    metadata: dict[str, object] = field(default_factory=dict)
