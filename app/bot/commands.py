from __future__ import annotations

from aiogram import Bot
from aiogram.types import BotCommand, BotCommandScopeDefault


async def setup_bot_commands(bot: Bot) -> None:
    commands_en = [
        BotCommand(command="start", description="Start / main menu"),
        BotCommand(command="help", description="Show help"),
        BotCommand(command="tools", description="Choose a tool"),
        BotCommand(command="wake", description="Wake the website"),
        BotCommand(command="status", description="Check job status"),
        BotCommand(command="history", description="Recent jobs"),
        BotCommand(command="cancel", description="Cancel a job"),
        BotCommand(command="language", description="Switch language"),
    ]
    commands_km = [
        BotCommand(command="start", description="ចាប់ផ្តើម / ម៉ឺនុយមេ"),
        BotCommand(command="help", description="បង្ហាញជំនួយ"),
        BotCommand(command="tools", description="ជ្រើសឧបករណ៍"),
        BotCommand(command="wake", description="ដាស់គេហទំព័រ"),
        BotCommand(command="status", description="ពិនិត្យស្ថានភាពការងារ"),
        BotCommand(command="history", description="ការងារថ្មីៗ"),
        BotCommand(command="cancel", description="បោះបង់ការងារ"),
        BotCommand(command="language", description="ប្តូរភាសា"),
    ]
    await bot.set_my_commands(commands_en, scope=BotCommandScopeDefault(), language_code="en")
    await bot.set_my_commands(commands_km, scope=BotCommandScopeDefault(), language_code="km")
    # Default fallback
    await bot.set_my_commands(commands_en, scope=BotCommandScopeDefault())
