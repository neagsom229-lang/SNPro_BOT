from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class QRFlow(StatesGroup):
    waiting_for_text = State()
    confirming = State()


class TTSFlow(StatesGroup):
    waiting_for_text = State()
    choosing_language = State()
    confirming = State()


class CombinePDFFlow(StatesGroup):
    waiting_for_files = State()
    confirming = State()


class PDFToWordFlow(StatesGroup):
    waiting_for_file = State()
    confirming = State()
