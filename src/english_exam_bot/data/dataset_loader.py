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
_GAP_RE = re.compile(r"\{\{(gap(?:_[^{}]+)?)\}\}")
_PARAGRAPH_RE = re.compile(r"(?:^|\n)\s*\(([A-F])\)\s*")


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
    """Normalize scalar, list, or dictionary answer values."""
    if isinstance(value, list):
        result: list[str] = []
        for item in value:
            if isinstance(item, dict):
                text = (
                    _string(item.get("text"))
                    or _string(item.get("answer"))
                    or _string(item.get("value"))
                    or _string(item.get("id"))
                )
            else:
                text = _string(item)

            if text:
                result.append(text)

        return tuple(result)

    if isinstance(value, dict):
        text = (
            _string(value.get("text"))
            or _string(value.get("answer"))
            or _string(value.get("value"))
            or _string(value.get("id"))
        )
        return (text,) if text else ()

    text = _string(value)
    return (text,) if text else ()


def _paragraphs(content: str) -> dict[str, str]:
    """Extract paragraphs labelled A-F from a Reading passage."""
    matches = list(_PARAGRAPH_RE.finditer(content))
    result: dict[str, str] = {}

    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(content)
        letter = match.group(1)
        paragraph = content[start:end].strip()

        if paragraph:
            result[letter] = paragraph

    return result


def _question_from_item(
    item: dict[str, object],
    number: int,
    question_type: str = "",
    group_metadata: dict[str, object] | None = None,
    paragraphs: dict[str, str] | None = None,
) -> Question | None:
    """Convert one question dictionary into a Question model."""
    prompt = _first_text(item, _PROMPT_KEYS)

    answers: list[str] = []
    for key in _ANSWER_KEYS:
        if key in item:
            answers.extend(_as_strings(item[key]))
            break

    accepted_answers = _as_strings(item.get("accepted_answers"))

    for answer in accepted_answers:
        if answer not in answers:
            answers.append(answer)

    options_raw = item.get("options", item.get("choices", []))
    options = _as_strings(options_raw)

    metadata: dict[str, object] = {}
    if group_metadata:
        metadata.update(group_metadata)

    if isinstance(options_raw, list):
        metadata["options_data"] = options_raw

    for key in (
        "completion_gaps",
        "word_limit",
        "instructions",
        "matching_pairs",
        "word_bank",
    ):
        if key in item:
            metadata[key] = item[key]

    if question_type == "matching-information":
        raw_pairs = item.get("matching_pairs")

        if isinstance(raw_pairs, list) and paragraphs:
            metadata["matching_pairs"] = [
                {
                    "id": letter,
                    "left": paragraphs.get(letter, ""),
                    "right": letter,
                }
                for letter in "ABCDEF"
                if letter in paragraphs
            ]

        if paragraphs:
            metadata["paragraphs"] = paragraphs

    if not prompt:
        return None

    return Question(
        prompt=prompt,
        answers=tuple(answers),
        accepted_answers=accepted_answers,
        options=options,
        question_type=question_type,
        number=number,
        metadata=metadata,
    )


def _summary_questions(
    items: list[object],
    group_metadata: dict[str, object],
) -> list[Question]:
    """Combine sequential summary gaps into individually gradable questions."""
    valid_items = [item for item in items if isinstance(item, dict)]

    if not valid_items:
        return []

    template = _first_text(valid_items[0], _PROMPT_KEYS)

    if not template:
        return []

    gap_ids = _GAP_RE.findall(template)
    answers: list[tuple[int, tuple[str, ...]]] = []

    for item in valid_items:
        item_answers = _as_strings(item.get("answer"))

        if not item_answers:
            item_answers = _as_strings(item.get("correct_answer"))

        if not item_answers:
            item_answers = _as_strings(item.get("correct"))

        if not item_answers:
            item_answers = _as_strings(item.get("key"))

        accepted_answers = _as_strings(item.get("accepted_answers"))
        all_answers = tuple(dict.fromkeys(item_answers + accepted_answers))

        if not all_answers:
            continue

        order = item.get("question_order", len(answers) + 1)
        if not isinstance(order, int):
            order = len(answers) + 1

        answers.append((order, all_answers))

    result: list[Question] = []

    for index, (number, all_answers) in enumerate(answers):
        gap_id = gap_ids[index] if index < len(gap_ids) else ""

        prompt_parts: list[str] = []
        last_position = 0

        for match in _GAP_RE.finditer(template):
            prompt_parts.append(template[last_position : match.start()])
            prompt_parts.append("________" if match.group(1) == gap_id else "[...]")
            last_position = match.end()

        prompt_parts.append(template[last_position:])
        prompt = "".join(prompt_parts)

        if not gap_id:
            prompt = f"{prompt}\n\nПропуск №{index + 1}."

        metadata = dict(group_metadata)
        metadata["gap_index"] = index
        metadata["gap_id"] = gap_id
        metadata["original_prompt"] = template

        result.append(
            Question(
                prompt=prompt,
                answers=all_answers,
                accepted_answers=all_answers[1:],
                question_type="summary-completion",
                number=number,
                metadata=metadata,
            )
        )

    return result


def _table_questions(
    items: list[object],
    group_metadata: dict[str, object],
) -> list[Question]:
    """Convert table rows into individually gradable questions."""
    result: list[Question] = []
    table_headers: list[str] = []

    for item in items:
        if not isinstance(item, dict):
            continue

        row_prompt = _first_text(item, _PROMPT_KEYS)
        gaps = item.get("completion_gaps")

        if not isinstance(gaps, list):
            continue

        cells: list[str] = []
        answer_gaps: list[tuple[int, dict[str, object], tuple[str, ...]]] = []

        for gap_index, gap in enumerate(gaps):
            if not isinstance(gap, dict):
                continue

            gap_text = _string(gap.get("gap_text"))
            gap_answers: list[str] = []

            for key in _ANSWER_KEYS:
                if key in gap:
                    gap_answers.extend(_as_strings(gap[key]))
                    break

            accepted_answers = _as_strings(gap.get("accepted_answers"))

            all_answers = tuple(dict.fromkeys(gap_answers + list(accepted_answers)))

            if not all_answers:
                cells.append(gap_text.replace("{{gap}}", "______"))
                continue

            cell_text = gap_text.replace("{{gap}}", "______")
            if cell_text == gap_text:
                cell_text = f"{gap_text} ______".strip()

            cells.append(cell_text)
            answer_gaps.append((gap_index, gap, all_answers))

        if not answer_gaps:
            if not table_headers:
                table_headers = [
                    _string(gap.get("gap_text"))
                    for gap in gaps
                    if isinstance(gap, dict) and _string(gap.get("gap_text"))
                ]
            continue

        number = item.get("question_order", len(result) + 1)
        if not isinstance(number, int):
            number = len(result) + 1

        prompt = " | ".join(cells)

        for gap_index, gap, all_answers in answer_gaps:
            metadata = dict(group_metadata)
            metadata["row"] = row_prompt
            metadata["completion_gap"] = gap
            metadata["gap_index"] = gap_index
            metadata["table_headers"] = table_headers

            result.append(
                Question(
                    prompt=prompt,
                    answers=all_answers,
                    accepted_answers=all_answers[1:],
                    question_type="table-completion",
                    number=number,
                    metadata=metadata,
                )
            )

    return result


def _questions(
    data: dict[str, object],
    groups_override: object | None = None,
    paragraphs: dict[str, str] | None = None,
) -> tuple[Question, ...]:
    """Extract questions from flat or grouped IELTS structures."""
    result: list[Question] = []
    number = 1

    groups = groups_override
    if groups is None:
        groups = data.get("question_groups", data.get("groups"))

    if isinstance(groups, list):
        for group in groups:
            if not isinstance(group, dict):
                continue

            question_type = _string(group.get("question_type"))
            group_metadata: dict[str, object] = {
                key: group[key]
                for key in (
                    "instructions",
                    "word_limit",
                    "sequential_order",
                    "word_bank",
                    "matching_pairs",
                    "options",
                )
                if key in group
            }

            items = group.get("questions")
            if not isinstance(items, list):
                continue

            if question_type == "summary-completion":
                normalized = _summary_questions(items, group_metadata)
                result.extend(normalized)
                if normalized:
                    number = max(number, max(q.number for q in normalized) + 1)
                continue

            if question_type == "table-completion":
                normalized = _table_questions(items, group_metadata)
                result.extend(normalized)
                if normalized:
                    number = max(number, max(q.number for q in normalized) + 1)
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
                    paragraphs,
                )

                if question is not None:
                    result.append(question)
                    number = max(number + 1, item_number + 1)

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


def _reading_questions(data: dict[str, object]) -> tuple[Question, ...]:
    """Collect question groups nested inside Reading passages."""
    passages = data.get("passages")
    if not isinstance(passages, list):
        return _questions(data)

    result: list[Question] = []

    for passage in passages:
        if not isinstance(passage, dict):
            continue

        content = _first_text(passage, _TEXT_KEYS)
        paragraph_map = _paragraphs(content)

        groups = passage.get("question_groups")
        if not isinstance(groups, list):
            groups = passage.get("groups")

        if isinstance(groups, list):
            result.extend(_questions({}, groups, paragraph_map))

    if result:
        return tuple(result)

    return _questions(data)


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


def _normalize_reading_passages(
    data: dict[str, object],
    path: Path,
) -> list[Exercise]:
    """Create one independent Reading exercise for each passage."""
    passages = data.get("passages")

    if not isinstance(passages, list):
        return []

    test_id = str(path.resolve())
    base_title = _first_text(data, ("title", "name", "test_title")) or path.stem
    instructions = _first_text(data, ("instructions", "description", "task_instruction"))

    exercises: list[Exercise] = []

    for index, passage in enumerate(passages, start=1):
        if not isinstance(passage, dict):
            continue

        passage_number = passage.get("passage_number", index)
        if not isinstance(passage_number, int):
            passage_number = index

        passage_title = _first_text(passage, ("title",)) or f"Passage {passage_number}"
        content = _first_text(passage, _TEXT_KEYS)

        if not content:
            continue

        groups = passage.get("question_groups")
        if not isinstance(groups, list):
            groups = passage.get("groups")

        paragraph_map = _paragraphs(content)
        questions = _questions({}, groups, paragraph_map)

        metadata: dict[str, object] = {
            key: data[key]
            for key in ("test_type", "difficulty", "duration", "status")
            if key in data
        }
        metadata["passage_number"] = passage_number
        metadata["reading_test_id"] = test_id

        exercises.append(
            Exercise(
                exercise_id=f"{test_id}/passage-{passage_number}",
                section=Section.READING,
                title=f"{base_title}\nPassage {passage_number}: {passage_title}",
                instructions=instructions,
                content=content,
                questions=questions,
                source_file=path,
                raw=passage,
                metadata=metadata,
            )
        )

    return exercises


def _writing_content(data: dict[str, object]) -> str:
    """Build readable Writing content from tasks or fallback text fields."""
    tasks_raw = data.get("tasks")

    if isinstance(tasks_raw, list):
        parts: list[str] = []

        for idx, task in enumerate(tasks_raw, start=1):
            if not isinstance(task, dict):
                continue

            task_title = _first_text(task, ("title",)) or f"Task {idx}"
            task_prompt = _first_text(task, ("prompt", "question", "task"))
            figure_description = _first_text(task, ("figure_description",))

            block = "\n\n".join(
                part for part in (f"**{task_title}**", task_prompt, figure_description) if part
            )

            if block:
                parts.append(block)

        if parts:
            return "\n\n---\n\n".join(parts)

    return _first_text(data, _TEXT_KEYS) or _first_text(
        data,
        ("task", "prompt", "question"),
    )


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
    """Find audio files explicitly referenced in JSON."""
    candidates: list[Path] = []

    for value in _walk_strings(data):
        if not _AUDIO_EXT_RE.search(value):
            continue

        candidate = (source.parent / Path(value).name).resolve()

        if candidate.is_file() and candidate not in candidates:
            candidates.append(candidate)

    if not candidates:
        audio_files = sorted(source.parent.glob("*.mp3"))

        if len(audio_files) == 1:
            candidates.append(audio_files[0].resolve())

    return tuple(candidates)


def _section_audio_path(source: Path, section_number: int) -> tuple[Path, ...]:
    """Find the audio file belonging to one Listening section."""
    candidate = (source.parent / f"section-{section_number}.mp3").resolve()

    if candidate.is_file():
        return (candidate,)

    return ()


def _image_paths(data: dict[str, object], source: Path) -> tuple[Path, ...]:
    """Find chart/figure images referenced in JSON or matching stem."""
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


def _normalize_listening_manifest(
    data: dict[str, object],
    path: Path,
) -> list[Exercise]:
    """Convert a Listening manifest into one exercise per section."""
    sections = data.get("sections")

    if not isinstance(sections, list):
        return []

    exercises: list[Exercise] = []

    for index, section_data in enumerate(sections, start=1):
        if not isinstance(section_data, dict):
            continue

        section_number = section_data.get("section_number", index)

        if not isinstance(section_number, int):
            section_number = index

        title = _first_text(section_data, ("title",)) or (f"Listening section {section_number}")
        instructions = _first_text(section_data, ("instructions", "description"))

        groups = section_data.get("question_groups")
        if not isinstance(groups, list):
            groups = section_data.get("groups")

        questions = _questions({}, groups)

        transcript = _first_text(section_data, ("transcript", "content", "text"))
        audio_files = _section_audio_path(path, section_number)

        metadata: dict[str, object] = {
            key: data[key]
            for key in ("test_type", "difficulty", "duration", "status")
            if key in data
        }
        metadata["section_number"] = section_number
        metadata["transcript"] = transcript

        exercises.append(
            Exercise(
                exercise_id=f"{path.parent.name}/{path.stem}/section-{section_number}",
                section=Section.LISTENING,
                title=title,
                instructions=instructions,
                content="",
                questions=questions,
                audio_files=audio_files,
                source_file=path,
                raw=section_data,
                metadata=metadata,
            )
        )

    return exercises


def _normalize_writing_tasks(
    data: dict[str, object],
    path: Path,
) -> list[Exercise]:
    tasks_raw = data.get("tasks")

    if not isinstance(tasks_raw, list):
        return []

    base_metadata: dict[str, object] = {
        key: data[key] for key in ("test_type", "difficulty", "duration", "status") if key in data
    }

    exercises: list[Exercise] = []

    for index, task in enumerate(tasks_raw, start=1):
        if not isinstance(task, dict):
            continue

        task_type = _string(task.get("task_type")).lower()

        if task_type not in ("task1", "task2"):
            continue

        task_title = _first_text(task, ("title",)) or f"Writing Task {index}"
        prompt = _first_text(task, ("prompt", "question", "task"))

        if not prompt:
            continue

        task_id = _string(task.get("id")) or f"task-{index}"
        task_number = task.get("task_number", index)
        min_words = task.get("min_words", 0)
        suggested_time = _string(task.get("suggested_time"))
        figure_description = _string(task.get("figure_description"))

        metadata = dict(base_metadata)
        metadata["task_type"] = task_type
        metadata["task_number"] = task_number
        metadata["min_words"] = min_words
        metadata["suggested_time"] = suggested_time
        metadata["figure_description"] = figure_description

        instructions_parts = []

        if suggested_time:
            instructions_parts.append(f"Рекомендуемое время: {suggested_time}.")

        if isinstance(min_words, int) and min_words > 0:
            instructions_parts.append(f"Минимум: {min_words} слов.")

        exercises.append(
            Exercise(
                exercise_id=f"{path.parent.name}/{path.stem}/{task_id}",
                section=Section.WRITING,
                title=task_title,
                instructions=" ".join(instructions_parts),
                content=prompt,
                image_files=_image_paths(task, path),
                source_file=path,
                raw=task,
                metadata=metadata,
            )
        )

    return exercises


def _normalize(data: dict[str, object], path: Path) -> Exercise | None:
    """Convert one JSON document into a normalized exercise."""
    section = _infer_section(path)

    if section is None:
        return None

    title = _first_text(data, ("title", "name", "test_title")) or path.stem
    instructions = _first_text(data, ("instructions", "description", "task_instruction"))

    if section is Section.READING:
        content = _passage_content(data)
        questions = _reading_questions(data)
    elif section is Section.WRITING:
        content = _writing_content(data)
        questions = _questions(data)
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
        if path.name.endswith("-tts-config.json"):
            continue

        try:
            raw = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError):
            continue

        if not isinstance(raw, dict):
            continue

        section = _infer_section(path)

        if section is Section.WRITING and isinstance(raw.get("tasks"), list):
            exercises.extend(_normalize_writing_tasks(raw, path))
            continue

        if section is Section.LISTENING and isinstance(raw.get("sections"), list):
            exercises.extend(_normalize_listening_manifest(raw, path))
            continue

        if section is Section.READING and isinstance(raw.get("passages"), list):
            exercises.extend(_normalize_reading_passages(raw, path))
            continue

        exercise = _normalize(raw, path)

        if exercise is not None:
            exercises.append(exercise)

    return exercises
