"""Telegram inline keyboards."""

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from english_exam_bot.models import Section


def main_menu() -> InlineKeyboardMarkup:
    """Build the main section menu."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🎧 Listening", callback_data="section:listening")],
            [InlineKeyboardButton(text="📖 Reading", callback_data="section:reading")],
            [InlineKeyboardButton(text="✍️ Writing", callback_data="section:writing")],
            [InlineKeyboardButton(text="📊 Мой прогресс", callback_data="progress")],
        ]
    )


def exercise_menu(section: Section) -> InlineKeyboardMarkup:
    """Build navigation actions for an active exercise."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🔄 Другое задание",
                    callback_data=f"retry:{section.value}",
                )
            ],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="menu")],
        ]
    )


def reading_result_menu(has_next: bool) -> InlineKeyboardMarkup:
    """Build navigation after checking a Reading passage."""
    buttons = []

    if has_next:
        buttons.append(
            [
                InlineKeyboardButton(
                    text="➡️ Следующий текст",
                    callback_data="reading:next",
                )
            ]
        )

    buttons.append([InlineKeyboardButton(text="🏠 Главное меню", callback_data="menu")])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def writing_type_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="📊 Task 1 — Graph / Chart",
                    callback_data="writing:task1",
                )
            ],
            [
                InlineKeyboardButton(
                    text="✍️ Task 2 — Essay",
                    callback_data="writing:task2",
                )
            ],
            [
                InlineKeyboardButton(
                    text="🏠 Главное меню",
                    callback_data="menu",
                )
            ],
        ]
    )


def writing_exercise_menu(task_type: str) -> InlineKeyboardMarkup:
    other_task = "task2" if task_type == "task1" else "task1"

    other_task_text = "✍️ Essay — Task 2" if other_task == "task2" else "📊 Graph / Chart — Task 1"

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🔄 Другое задание",
                    callback_data="retry:writing",
                )
            ],
            [
                InlineKeyboardButton(
                    text=other_task_text,
                    callback_data=f"writing:{other_task}",
                )
            ],
            [
                InlineKeyboardButton(
                    text="🏠 Главное меню",
                    callback_data="menu",
                )
            ],
        ]
    )


def welcome_menu() -> InlineKeyboardMarkup:
    """Build the welcome screen button."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🚀 Начать подготовку",
                    callback_data="start:practice",
                )
            ]
        ]
    )
