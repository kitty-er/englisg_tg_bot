"""Finite-state definitions for multi-message exercise flow."""

from aiogram.fsm.state import State, StatesGroup


class PracticeStates(StatesGroup):
    """States used while a learner is answering an exercise."""

    waiting_objective_answers = State()
    waiting_writing = State()
