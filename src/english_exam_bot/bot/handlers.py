"""Telegram handlers and per-user exercise context."""

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, FSInputFile, Message

from english_exam_bot.bot.keyboards import exercise_menu, main_menu
from english_exam_bot.bot.states import PracticeStates
from english_exam_bot.models import Exercise, Section
from english_exam_bot.services.evaluator import Evaluator
from english_exam_bot.services.progress import ProgressStore
from english_exam_bot.services.task_service import TaskService

router = Router()

_TG_MAX_LEN = 3900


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


def _format_exercise(exercise: Exercise) -> str:
    """Format an exercise while preserving source-provided material."""
    parts = [f"**{exercise.title}**"]
    if exercise.instructions:
        parts.append(exercise.instructions)
    if exercise.content:
        parts.append(exercise.content)
    if exercise.questions:
        parts.append("\n**Вопросы:**")
        for question in exercise.questions:
            line = f"{question.number}. {question.prompt}"
            if question.options:
                line += "\n" + "\n".join(f"   • {option}" for option in question.options)
            parts.append(line)
    if exercise.section is Section.LISTENING and not exercise.audio_files:
        parts.append(
            "⚠️ Для этого задания в локальной копии не найден аудиофайл. "
            "Это задание нельзя считать полноценным аудированием; выбери другое."
        )
    return "\n\n".join(parts)


async def _send_exercise(
    message: Message,
    state: FSMContext,
    tasks: TaskService,
    section: Section,
    exclude_id: str | None = None,
) -> None:
    """Select, display, and store an active exercise."""
    exercise = tasks.choose(section, exclude_id)
    if section is Section.LISTENING and not exercise.audio_files:
        await message.answer(
            "В выбранном задании не найден аудиофайл. Чтобы не выдавать чтение за "
            "аудирование, это упражнение пропущено. Выбери другое задание или проверь "
            "локальную копию датасета.",
            reply_markup=main_menu(),
        )
        return
    await state.update_data(
        exercise_id=exercise.exercise_id,
        section=section.value,
        source_file=str(exercise.source_file),
    )
    if section is Section.WRITING:
        await state.set_state(PracticeStates.waiting_writing)
        prompt = "Отправь эссе одним сообщением. Для более точной оценки соблюдай лимит задания."
    else:
        await state.set_state(PracticeStates.waiting_objective_answers)
        prompt = (
            "Отправь ответы одним сообщением: по одному на строку, в том же порядке, что и вопросы."
        )
    full_text = _format_exercise(exercise) + "\n\n" + prompt
    for chunk in _split_text(full_text):
        await message.answer(chunk, reply_markup=exercise_menu(section))
    if section is Section.WRITING:
        for image in exercise.image_files:
            await message.answer_photo(FSInputFile(image))
    if section is Section.LISTENING:
        for audio in exercise.audio_files:
            await message.answer_audio(FSInputFile(audio))


def register_handlers(tasks: TaskService, evaluator: Evaluator, progress: ProgressStore) -> Router:
    """Register handlers with injected application services."""

    @router.message(F.text == "/start")
    async def start(message: Message, state: FSMContext) -> None:
        await state.clear()
        await message.answer(
            "Привет! Я помогу подготовиться к IELTS. Выбери раздел:",
            reply_markup=main_menu(),
        )

    @router.callback_query(F.data == "menu")
    async def menu(callback: CallbackQuery, state: FSMContext) -> None:
        await state.clear()
        if callback.message:
            await callback.message.answer("Главное меню:", reply_markup=main_menu())
        await callback.answer()

    @router.callback_query(F.data.startswith("section:"))
    async def select_section(callback: CallbackQuery, state: FSMContext) -> None:
        raw = (callback.data or "").split(":", maxsplit=1)[1]
        section = Section(raw)
        message = callback.message
        if isinstance(message, Message):
            await _send_exercise(message, state, tasks, section)
        await callback.answer()

    @router.callback_query(F.data.startswith("retry:"))
    async def retry(callback: CallbackQuery, state: FSMContext) -> None:
        section = Section((callback.data or "").split(":", maxsplit=1)[1])
        previous = await state.get_data()
        message = callback.message
        if isinstance(message, Message):
            await _send_exercise(
                message,
                state,
                tasks,
                section,
                str(previous.get("exercise_id", "")) or None,
            )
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
            await callback.message.answer("\n".join(lines), reply_markup=main_menu())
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
        await message.answer("Проверяю Writing. Это может занять некоторое время…")
        try:
            feedback = await evaluator.evaluate_writing(exercise, message.text)
            progress.add(
                message.from_user.id if message.from_user else 0,
                Section.WRITING,
                None,
                None,
            )
            for chunk in _split_text(feedback):
                await message.answer(chunk, reply_markup=main_menu())
        except RuntimeError:
            await message.answer(
                "Не удалось связаться с GigaChat. Попробуй позже; бот продолжает работать.",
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
        answers = [line.strip() for line in message.text.splitlines() if line.strip()]
        try:
            correct, total, details = tasks.grade(exercise, answers)
        except ValueError as error:
            await message.answer(
                f"{error}\nВыбери другое задание или проверь структуру исходного JSON.",
                reply_markup=main_menu(),
            )
            await state.clear()
            return
        progress.add(
            message.from_user.id if message.from_user else 0,
            exercise.section,
            correct,
            total,
        )
        summary_text = (
            f"Результат по ключам датасета: **{correct}/{total}**\n"
            + "\n".join(details)
            + "\n\nГотовлю объяснения…"
        )
        for chunk in _split_text(summary_text):
            await message.answer(chunk)
        try:
            explanation = await evaluator.explain_objective_result(exercise, answers, details)
            for chunk in _split_text(explanation):
                await message.answer(chunk, reply_markup=main_menu())
        except RuntimeError:
            await message.answer(
                "Ключи датасета проверены, но GigaChat временно недоступен. "
                "Попробуй получить объяснение позже.",
                reply_markup=main_menu(),
            )
        await state.clear()

    return router
