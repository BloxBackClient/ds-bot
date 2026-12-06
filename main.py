import asyncio
import discord

from bot_log import create_log_bot
from bot_mod import create_mod_bot
from bot_sup import create_sup_bot
from config import TOKENS
from shared_bus import InternalEventBus
from state_store import StateStore


async def run_bot(client: discord.Client, token: str, name: str) -> None:
    if not token or token.startswith("ВСТАВЬ_"):
        print(f"[{name}] Токен не указан в config.py — бот не запущен.")
        return
    await client.start(token)


async def main() -> None:
    bus = InternalEventBus()
    state = StateStore()

    mod_bot = create_mod_bot(bus)
    sup_bot = create_sup_bot(state, bus)
    log_bot = create_log_bot(bus)

    await asyncio.gather(
        run_bot(mod_bot, TOKENS["BloxMOD"], "BloxMOD"),
        run_bot(sup_bot, TOKENS["BloxSUP"], "BloxSUP"),
        run_bot(log_bot, TOKENS["BloxLOG"], "BloxLOG"),
    )


if __name__ == "__main__":
    asyncio.run(main())
