"""Telegram handlers and per-user exercise context."""

import re

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, FSInputFile, Message

from english_exam_bot.bot.keyboards import (
    exercise_menu,
    main_menu,
    reading_result_menu,
    welcome_menu,
    writing_exercise_menu,
    writing_type_menu,
)
from english_exam_bot.bot.states import PracticeStates
from english_exam_bot.models import Exercise, Question, Section
from english_exam_bot.services.evaluator import Evaluator
from english_exam_bot.services.progress import ProgressStore
from english_exam_bot.services.task_service import TaskService

router = Router()

_TG_MAX_LEN = 3900
_GAP_RE = re.compile(r"\{\{(gap(?:_[^{}]+)?)\}\}")


def _split_text(text: str, limit: int = _TG_MAX_LEN) -> list[str]:
    """Split long messages to stay within Telegram limits."""
    if len(text) <= limit:
        return [text]

    chunks: list[str] = []
    current: list[str] = []
    size = 0

    for line in text.splitlines(keepends=True):
        if size + len(line) > limit and current:
            chunks.append("".join(current))
            current = [line]
            size = len(line)
        else:
            current.append(line)
            size += len(line)

    if current:
        chunks.append("".join(current))

    return chunks


def _parse_objective_answers(text: str, exercise: Exercise) -> list[str]:
    """Parse numbered, line-separated, or comma-separated objective answers."""
    questions = [question for question in exercise.questions if question.answers]
    total = len(questions)
    answers = [""] * total

    lines = [line.strip() for line in text.splitlines() if line.strip()]

    numbered = [re.match(r"^(\d+)[.)]\s*(.*)$", line) for line in lines]

    if lines and all(match is not None for match in numbered):
        question_numbers = {question.number: index for index, question in enumerate(questions)}

        labels = [int(match.group(1)) for match in numbered if match is not None]

        use_question_numbers = any(label > total for label in labels)

        for match in numbered:
            if match is None:
                continue

            label = int(match.group(1))
            answer = match.group(2).strip()

            if use_question_numbers:
                index = question_numbers.get(label)
            else:
                index = label - 1

            if index is not None and 0 <= index < total:
                answers[index] = "" if answer == "-" else answer

        return answers

    parsed: list[str] = []

    for line in lines:
        parsed.extend(part.strip() for part in re.split(r"[,;]", line))

    for index, answer in enumerate(parsed[:total]):
        answers[index] = "" if answer == "-" else answer

    return answers


def _format_summary_questions(questions: list[Question]) -> str:
    """Format all Summary Completion gaps as one shared text."""
    if not questions:
        return ""

    first = min(questions, key=lambda question: question.number)
    template = str(first.metadata.get("original_prompt", ""))

    if not template:
        return "\n".join(f"{question.number}. {question.prompt}" for question in questions)

    gap_numbers = {
        str(question.metadata.get("gap_id", "")): question.number for question in questions
    }

    def replace_gap(match: re.Match[str]) -> str:
        number = gap_numbers.get(match.group(1))
        return f"[{number}]" if number is not None else "[пропуск]"

    formatted = _GAP_RE.sub(replace_gap, template)

    first_number = min(question.number for question in questions)
    last_number = max(question.number for question in questions)

    parts = [
        f"**Вопросы {first_number}–{last_number}.**",
        formatted,
    ]

    word_bank = first.metadata.get("word_bank")

    if isinstance(word_bank, list) and word_bank:
        parts.append("**Варианты слов:**\n" + "\n".join(f"• {word}" for word in word_bank))

    return "\n\n".join(parts)


def _format_exercise(exercise: Exercise) -> str:
    """Format an exercise while preserving IELTS question groups."""
    parts = [f"**{exercise.title}**"]

    if exercise.instructions:
        parts.append(exercise.instructions)

    if exercise.content:
        parts.append(exercise.content)

    if not exercise.questions:
        return "\n\n".join(parts)

    parts.append("\n**Вопросы:**")

    questions = list(exercise.questions)

    summary_questions = [
        question for question in questions if question.question_type == "summary-completion"
    ]

    summary_added = False
    displayed_word_banks: set[str] = set()
    displayed_table_headers: set[tuple[str, ...]] = set()

    for question in questions:
        question_type = question.question_type
        metadata = question.metadata

        if question_type == "summary-completion":
            if not summary_added:
                parts.append(_format_summary_questions(summary_questions))
                summary_added = True
            continue

        word_bank = metadata.get("word_bank")

        if isinstance(word_bank, list) and word_bank:
            group_key = f"{question_type}:{metadata.get('instructions', '')}"

            if group_key not in displayed_word_banks:
                displayed_word_banks.add(group_key)
                parts.append(
                    "**Варианты ответов:**\n" + "\n".join(f"• {word}" for word in word_bank)
                )

        if question_type == "table-completion":
            headers = metadata.get("table_headers")

            if isinstance(headers, list) and headers:
                header_key = tuple(str(header) for header in headers)

                if header_key not in displayed_table_headers:
                    displayed_table_headers.add(header_key)
                    parts.append(" | ".join(header_key))

        line = f"{question.number}. {question.prompt}"

        if question_type == "true-false-not-given":
            line += "\n   TRUE / FALSE / NOT GIVEN"

        elif question_type == "yes-no-not-given":
            line += "\n   YES / NO / NOT GIVEN"

        elif question_type == "matching-information":
            line += "\n   Варианты: A / B / C / D / E / F"

        elif question_type == "table-completion":
            line += "\n   Впиши не более двух слов из текста."

        if question.options:
            line += "\n" + "\n".join(f"   • {option}" for option in question.options)

        parts.append(line)

    return "\n\n".join(parts)


async def _send_exercise(
    message: Message,
    state: FSMContext,
    tasks: TaskService,
    section: Section,
    exclude_id: str | None = None,
    selected_exercise: Exercise | None = None,
) -> None:
    """Select, display, and store an active exercise."""
    if selected_exercise is not None:
        exercise = selected_exercise
    elif section is Section.READING:
        exercise = tasks.choose_first_reading()
    elif section is Section.LISTENING:
        exercise = tasks.choose_listening(exclude_id)
    else:
        exercise = tasks.choose(section, exclude_id)

    if section is Section.LISTENING and (
        not exercise.audio_files or not all(audio.is_file() for audio in exercise.audio_files)
    ):
        await message.answer(
            "В выбранном задании не найдены аудиофайлы. Попробуй выбрать другое задание.",
            reply_markup=main_menu(),
        )
        return

    await state.update_data(
        exercise_id=exercise.exercise_id,
        section=section.value,
        source_file=str(exercise.source_file),
        task_type=exercise.metadata.get("task_type"),
    )

    if section is Section.READING:
        await state.update_data(
            reading_test_id=str(exercise.metadata.get("reading_test_id", "")),
            passage_number=exercise.metadata.get("passage_number", 1),
        )

    if section is Section.WRITING:
        await state.set_state(PracticeStates.waiting_writing)
        task_type = exercise.metadata.get("task_type")

        if task_type == "task1":
            prompt = "📊 Опиши график одним сообщением. Старайся написать не менее 150 слов."
        else:
            prompt = "✍️ Отправь эссе одним сообщением. Старайся написать не менее 250 слов."
    else:
        await state.set_state(PracticeStates.waiting_objective_answers)
        prompt = (
            "📝 Отправь ответы одним сообщением.\n\n"
            "Можно писать:\n"
            "• В столбик, с нумерацией или без неё.\n"
            "• Через запятую или точку с запятой.\n"
            "• Пропустить вопрос, поставив - на его месте.\n\n"
            "Если используешь нумерацию, можешь указывать реальные номера "
            "вопросов из задания или нумеровать ответы по порядку: 1, 2, 3...\n"
            "Если без нумерации — соблюдай порядок вопросов.\n"
            "Для вопросов с вариантами указывай сам вариант ответа."
        )

    full_text = _format_exercise(exercise) + "\n\n" + prompt
    chunks = _split_text(full_text)

    images_to_send = (
        exercise.image_files if section is Section.WRITING and task_type == "task1" else []
    )

    has_media = bool(images_to_send or exercise.audio_files)

    navigation_menu = (
        writing_exercise_menu(str(task_type))
        if section is Section.WRITING
        else exercise_menu(section)
    )

    for index, chunk in enumerate(chunks):
        is_last = index == len(chunks) - 1

        await message.answer(
            chunk,
            reply_markup=navigation_menu if is_last and not has_media else None,
        )

    if section is Section.WRITING:
        for index, image in enumerate(images_to_send):
            is_last = index == len(images_to_send) - 1

            await message.answer_photo(
                FSInputFile(image),
                reply_markup=navigation_menu if is_last else None,
            )

    if section is Section.LISTENING:
        for index, audio in enumerate(exercise.audio_files):
            is_last = index == len(exercise.audio_files) - 1

            await message.answer_audio(
                FSInputFile(audio),
                reply_markup=exercise_menu(section) if is_last else None,
            )


def register_handlers(
    tasks: TaskService,
    evaluator: Evaluator,
    progress: ProgressStore,
) -> Router:
    """Register handlers with injected application services."""

    @router.message(F.text == "/start")
    async def start(message: Message, state: FSMContext) -> None:
        await state.clear()

        user_id = message.from_user.id if message.from_user else 0
        is_new_user = progress.register_user(user_id)

        if is_new_user:
            await message.answer(
                "🎓 **Добро пожаловать в IELTS Practice!**\n\n"
                "Твой помощник в подготовке к IELTS. "
                "Тренируй навыки, выполняй задания и получай обратную связь "
                "от искусственного интеллекта.\n\n"
                "📚 **Что тебя ждёт:**\n\n"
                "🎧 Listening — тренировка аудирования.\n"
                "📖 Reading — практика чтения и понимания текстов.\n"
                "✍️ Writing — проверка эссе и описаний графиков.\n"
                "📊 Мой прогресс — отслеживание результатов.\n\n"
                "Готов начать подготовку?",
                reply_markup=welcome_menu(),
            )
        else:
            await message.answer(
                "С возвращением! Продолжим подготовку?",
                reply_markup=main_menu(),
            )

    @router.callback_query(F.data == "start:practice")
    async def start_practice(callback: CallbackQuery, state: FSMContext) -> None:
        await state.clear()

        if callback.message:
            await callback.message.answer(
                "Отлично! Выбирай раздел для тренировки:",
                reply_markup=main_menu(),
            )

        await callback.answer()

    @router.callback_query(F.data == "menu")
    async def menu(callback: CallbackQuery, state: FSMContext) -> None:
        await state.clear()

        if callback.message:
            await callback.message.answer(
                "Главное меню:",
                reply_markup=main_menu(),
            )

        await callback.answer()

    @router.callback_query(F.data.startswith("section:"))
    async def select_section(callback: CallbackQuery, state: FSMContext) -> None:
        raw = (callback.data or "").split(":", maxsplit=1)[1]
        section = Section(raw)
        message = callback.message

        if isinstance(message, Message):
            if section is Section.WRITING:
                await state.clear()
                await message.answer(
                    "Выбери тип задания Writing:",
                    reply_markup=writing_type_menu(),
                )
            else:
                try:
                    await _send_exercise(message, state, tasks, section)
                except LookupError as error:
                    await message.answer(str(error), reply_markup=main_menu())

        await callback.answer()

    @router.callback_query(F.data.startswith("writing:"))
    async def select_writing_type(
        callback: CallbackQuery,
        state: FSMContext,
    ) -> None:
        task_type = (callback.data or "").split(":", maxsplit=1)[1]
        message = callback.message

        if task_type not in ("task1", "task2"):
            await callback.answer("Неизвестный тип задания.", show_alert=True)
            return

        if isinstance(message, Message):
            try:
                exercise = tasks.choose_writing(task_type)
                await _send_exercise(
                    message,
                    state,
                    tasks,
                    Section.WRITING,
                    selected_exercise=exercise,
                )
            except LookupError as error:
                await message.answer(str(error), reply_markup=main_menu())

        await callback.answer()

    @router.callback_query(F.data.startswith("retry:"))
    async def retry(callback: CallbackQuery, state: FSMContext) -> None:
        section = Section((callback.data or "").split(":", maxsplit=1)[1])
        previous = await state.get_data()
        message = callback.message

        if isinstance(message, Message):
            try:
                if section is Section.READING:
                    exercise = tasks.get(str(previous.get("exercise_id", "")))
                    await _send_exercise(
                        message,
                        state,
                        tasks,
                        section,
                        selected_exercise=exercise,
                    )
                elif section is Section.WRITING:
                    task_type = str(previous.get("task_type", ""))

                    if not task_type:
                        exercise = tasks.get(str(previous.get("exercise_id", "")))
                        task_type = str(exercise.metadata.get("task_type", ""))

                    exercise = tasks.choose_writing(
                        task_type,
                        str(previous.get("exercise_id", "")) or None,
                    )

                    await _send_exercise(
                        message,
                        state,
                        tasks,
                        section,
                        selected_exercise=exercise,
                    )
                else:
                    await _send_exercise(
                        message,
                        state,
                        tasks,
                        section,
                        str(previous.get("exercise_id", "")) or None,
                    )
            except LookupError as error:
                await message.answer(str(error), reply_markup=main_menu())

        await callback.answer()

    @router.callback_query(F.data == "reading:next")
    async def next_reading(callback: CallbackQuery, state: FSMContext) -> None:
        """Send the next passage from the current Reading test."""
        data = await state.get_data()
        message = callback.message

        test_id = str(data.get("reading_test_id", ""))
        next_number = data.get("next_passage_number")

        if not test_id or not isinstance(next_number, int):
            if isinstance(message, Message):
                await message.answer(
                    "Не удалось определить следующий текст. Начни Reading заново.",
                    reply_markup=main_menu(),
                )
            await callback.answer()
            return

        try:
            exercise = tasks.get_next_reading(test_id, next_number)

            if str(exercise.metadata.get("reading_test_id", "")) != test_id:
                raise LookupError("Следующий текст принадлежит другому Reading-тесту.")

            if isinstance(message, Message):
                await _send_exercise(
                    message,
                    state,
                    tasks,
                    Section.READING,
                    selected_exercise=exercise,
                )

        except LookupError as error:
            if isinstance(message, Message):
                await message.answer(str(error), reply_markup=main_menu())

        await callback.answer()

    @router.callback_query(F.data == "progress")
    async def show_progress(callback: CallbackQuery) -> None:
        data = progress.summary(callback.from_user.id)
        lines = ["**Твой прогресс**"]

        for section in Section:
            attempts, correct, total = data.get(section.value, (0, 0, 0))
            percent = f"{correct / total:.0%}" if total else "—"

            lines.append(
                f"{section.value.title()}: заданий {attempts}, "
                f"верных ответов {correct}/{total} ({percent})"
            )

        if callback.message:
            await callback.message.answer(
                "\n".join(lines),
                reply_markup=main_menu(),
            )

        await callback.answer()

    @router.message(PracticeStates.waiting_writing)
    async def writing_answer(message: Message, state: FSMContext) -> None:
        if not message.text:
            await message.answer("Пожалуйста, отправь текст эссе обычным сообщением.")
            return

        data = await state.get_data()

        try:
            exercise = tasks.get(str(data.get("exercise_id", "")))
        except LookupError as error:
            await message.answer(str(error), reply_markup=main_menu())
            await state.clear()
            return

        # Save first: the work must appear in the history even if the LLM is unavailable.
        progress.add(
            message.from_user.id if message.from_user else 0,
            Section.WRITING,
            None,
            None,
            exercise_id=exercise.exercise_id,
            title=exercise.title,
            answers=[message.text],
        )

        await message.answer("Проверяю Writing. Это может занять некоторое время…")

        try:
            feedback = await evaluator.evaluate_writing(exercise, message.text)

            for chunk in _split_text(feedback):
                await message.answer(chunk, reply_markup=main_menu())

        except RuntimeError:
            await message.answer(
                "Не удалось связаться с Groq. Попробуй позже; бот продолжает работать.",
                reply_markup=main_menu(),
            )

        await state.clear()

    @router.message(PracticeStates.waiting_objective_answers)
    async def objective_answer(message: Message, state: FSMContext) -> None:
        if not message.text:
            await message.answer("Отправь ответы текстом, по одному на строку.")
            return

        data = await state.get_data()

        try:
            exercise = tasks.get(str(data.get("exercise_id", "")))
        except LookupError as error:
            await message.answer(str(error), reply_markup=main_menu())
            await state.clear()
            return

        answers = _parse_objective_answers(message.text, exercise)

        try:
            correct, total, details = tasks.grade(exercise, answers)

        except ValueError as error:
            await message.answer(
                f"{error}\nВыбери другое задание или проверь структуру исходного JSON.",
                reply_markup=main_menu(),
            )
            await state.clear()
            return

        user_id = message.from_user.id if message.from_user else 0

        progress.add(
            user_id,
            exercise.section,
            correct,
            total,
            exercise_id=exercise.exercise_id,
            title=exercise.title,
            answers=answers,
            details=tasks.grade_details(exercise, answers),
        )

        summary_text = (
            f"Результат по ключам датасета: **{correct}/{total}**\n"
            + "\n".join(details)
            + "\n\nГотовлю объяснения…"
        )

        for chunk in _split_text(summary_text):
            await message.answer(chunk)

        is_reading = exercise.section is Section.READING
        has_next = False
        test_id = str(exercise.metadata.get("reading_test_id", ""))
        passage_number = exercise.metadata.get("passage_number", 0)

        if not isinstance(passage_number, int):
            passage_number = 0

        if is_reading and test_id and isinstance(passage_number, int):
            try:
                tasks.get_next_reading(test_id, passage_number + 1)
                has_next = True
            except LookupError:
                has_next = False

        try:
            explanation = await evaluator.explain_objective_result(
                exercise,
                answers,
                details,
            )

            for chunk in _split_text(explanation):
                await message.answer(
                    chunk,
                    reply_markup=None if is_reading else main_menu(),
                )

        except RuntimeError:
            await message.answer(
                "Ключи датасета проверены, но Groq временно недоступен. "
                "Объяснение получить не удалось.",
            )

        await state.clear()

        if is_reading:
            await state.update_data(
                reading_test_id=test_id,
                next_passage_number=passage_number + 1,
            )

        if is_reading:
            await message.answer(
                "Результат этого текста сохранён. "
                + (
                    "Можешь перейти к следующему Passage."
                    if has_next
                    else "Ты прошла все три текста!"
                ),
                reply_markup=reading_result_menu(has_next),
            )
        else:
            await message.answer(
                "Можешь выбрать следующее задание.",
                reply_markup=main_menu(),
            )

    return router
