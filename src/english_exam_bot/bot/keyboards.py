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
