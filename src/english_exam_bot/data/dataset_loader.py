"""Load IELTS JSON files and normalize common IELTS dataset structures."""

import json
import re
from collections.abc import Iterator
from pathlib import Path

from english_exam_bot.models import Exercise, Question, Section

_TEXT_KEYS = (
    "text",
    "passage",
    "reading_text",
    "transcript",
    "content",
    "description",
)

_QUESTION_KEYS = ("questions", "tasks", "items", "exercises")

_ANSWER_KEYS = ("answer", "correct_answer", "correct", "key")

_PROMPT_KEYS = ("text", "question", "prompt", "instruction", "task", "title")

_IMAGE_EXT_RE = re.compile(r"\.(png|jpe?g|webp)$", re.IGNORECASE)
_AUDIO_EXT_RE = re.compile(r"\.(mp3|wav|m4a|ogg)$", re.IGNORECASE)


def _string(value: object) -> str:
    """Convert supported scalar text values to readable strings."""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float)):
        return str(value)
    return ""


def _first_text(data: dict[str, object], keys: tuple[str, ...]) -> str:
    """Return the first non-empty string stored under a known alias."""
    for key in keys:
        value = _string(data.get(key))
        if value:
            return value
    return ""


def _as_strings(value: object) -> tuple[str, ...]:
    """Normalize scalar or list answer fields."""
    if isinstance(value, list):
        return tuple(text for item in value if (text := _string(item)))
    text = _string(value)
    return (text,) if text else ()


def _question_from_item(
    item: dict[str, object],
    number: int,
    question_type: str = "",
    group_metadata: dict[str, object] | None = None,
) -> Question | None:
    """Convert one question dictionary into a Question model."""
    prompt = _first_text(item, _PROMPT_KEYS)

    answers: tuple[str, ...] = ()
    for key in _ANSWER_KEYS:
        if key in item:
            answers = _as_strings(item[key])
            break

    accepted_answers = _as_strings(item.get("accepted_answers"))
    options = _as_strings(item.get("options", item.get("choices", [])))

    metadata: dict[str, object] = {}
    if group_metadata:
        metadata.update(group_metadata)

    for key in ("completion_gaps", "word_limit", "instructions"):
        if key in item:
            metadata[key] = item[key]

    return (
        Question(
            prompt=prompt,
            answers=answers,
            accepted_answers=accepted_answers,
            options=options,
            question_type=question_type,
            number=number,
            metadata=metadata,
        )
        if prompt
        else None
    )


def _questions(data: dict[str, object]) -> tuple[Question, ...]:
    """Extract questions from flat and grouped IELTS structures."""
    result: list[Question] = []
    number = 1

    groups = data.get("question_groups")
    if isinstance(groups, list):
        for group in groups:
            if not isinstance(group, dict):
                continue

            question_type = _string(group.get("question_type"))
            group_metadata: dict[str, object] = {
                key: group[key]
                for key in ("instructions", "word_limit", "sequential_order")
                if key in group
            }

            items = group.get("questions")
            if not isinstance(items, list):
                continue

            for item in items:
                if not isinstance(item, dict):
                    continue

                item_number = item.get("question_order", number)
                if not isinstance(item_number, int):
                    item_number = number

                question = _question_from_item(
                    item,
                    item_number,
                    question_type,
                    group_metadata,
                )
                if question is not None:
                    result.append(question)
                    number += 1

        return tuple(result)

    for key in _QUESTION_KEYS:
        items = data.get(key)
        if not isinstance(items, list):
            continue

        for item in items:
            if isinstance(item, str):
                result.append(Question(prompt=item, number=number))
                number += 1
            elif isinstance(item, dict):
                question = _question_from_item(item, number)
                if question is not None:
                    result.append(question)
                    number += 1
        break

    return tuple(result)


def _passage_content(data: dict[str, object]) -> str:
    """Combine all reading passages into one text."""
    passages = data.get("passages")
    if not isinstance(passages, list):
        return _first_text(data, _TEXT_KEYS)

    parts: list[str] = []
    for passage in passages:
        if not isinstance(passage, dict):
            continue
        title = _first_text(passage, ("title",))
        content = _first_text(passage, _TEXT_KEYS)
        if content:
            parts.append(f"{title}\n\n{content}" if title else content)

    return "\n\n".join(parts)


def _writing_content(data: dict[str, object]) -> str:
    """Build readable Writing content from tasks or fallback text fields."""
    tasks_raw = data.get("tasks")
    if isinstance(tasks_raw, list):
        parts: list[str] = []
        for idx, task in enumerate(tasks_raw, start=1):
            if not isinstance(task, dict):
                continue
            t_title = _first_text(task, ("title",)) or f"Task {idx}"
            t_prompt = _first_text(task, ("prompt", "question", "task"))
            t_fig = _first_text(task, ("figure_description",))
            block = "\n\n".join(p for p in (f"**{t_title}**", t_prompt, t_fig) if p)
            if block:
                parts.append(block)
        if parts:
            return "\n\n---\n\n".join(parts)

    return _first_text(data, _TEXT_KEYS) or _first_text(data, ("task", "prompt", "question"))


def _walk_strings(value: object) -> Iterator[str]:
    """Yield strings from nested JSON structures."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from _walk_strings(item)
    elif isinstance(value, dict):
        for item in value.values():
            yield from _walk_strings(item)


def _audio_paths(data: dict[str, object], source: Path) -> tuple[Path, ...]:
    """Find existing audio files referenced in nested JSON structures."""
    candidates: list[Path] = []
    for value in _walk_strings(data):
        if not _AUDIO_EXT_RE.search(value):
            continue
        candidate = (source.parent / Path(value).name).resolve()
        if candidate.is_file() and candidate not in candidates:
            candidates.append(candidate)

    for audio in sorted(source.parent.glob("*.mp3")):
        resolved = audio.resolve()
        if resolved not in candidates:
            candidates.append(resolved)

    return tuple(candidates)


def _image_paths(data: dict[str, object], source: Path) -> tuple[Path, ...]:
    """Find existing chart/figure images referenced in JSON or matching stem."""
    candidates: list[Path] = []
    for value in _walk_strings(data):
        if not _IMAGE_EXT_RE.search(value):
            continue
        candidate = (source.parent / Path(value).name).resolve()
        if candidate.is_file() and candidate not in candidates:
            candidates.append(candidate)

    for ext in (".jpeg", ".jpg", ".png", ".webp"):
        fallback = source.with_suffix(ext).resolve()
        if fallback.is_file() and fallback not in candidates:
            candidates.append(fallback)

    return tuple(candidates)


def _infer_section(path: Path) -> Section | None:
    """Infer section from dataset directory and file naming."""
    parts = {part.lower() for part in path.parts}
    for section in Section:
        if section.value in parts:
            return section
    return None


def _normalize(data: dict[str, object], path: Path) -> Exercise | None:
    """Convert one JSON document into a normalized exercise."""
    section = _infer_section(path)
    if section is None:
        return None

    title = _first_text(data, ("title", "name", "test_title")) or path.stem
    instructions = _first_text(data, ("instructions", "description", "task_instruction"))

    if section is Section.READING:
        content = _passage_content(data)
    elif section is Section.WRITING:
        content = _writing_content(data)
    else:
        content = _first_text(data, _TEXT_KEYS)

    questions = _questions(data)
    audio_files = _audio_paths(data, path)
    image_files = _image_paths(data, path) if section is Section.WRITING else ()

    if section is Section.READING and not content:
        return None

    if section is Section.LISTENING and not content and not questions and not audio_files:
        return None

    metadata = {
        key: data[key]
        for key in ("test_type", "difficulty", "duration", "status", "passage_number")
        if key in data
    }

    return Exercise(
        exercise_id=f"{path.parent.name}/{path.stem}",
        section=section,
        title=title,
        instructions=instructions,
        content=content,
        questions=questions,
        audio_files=audio_files,
        image_files=image_files,
        source_file=path,
        raw=data,
        metadata=metadata,
    )


def load_exercises(dataset_dir: Path) -> list[Exercise]:
    """Recursively load supported JSON exercises from a dataset checkout."""
    if not dataset_dir.exists():
        raise FileNotFoundError(
            f"Датасет не найден: {dataset_dir}. Выполните scripts/download_dataset.py."
        )

    exercises: list[Exercise] = []
    for path in sorted(dataset_dir.rglob("*.json")):
        try:
            raw = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(raw, dict):
            continue
        exercise = _normalize(raw, path)
        if exercise is not None:
            exercises.append(exercise)

    return exercises
