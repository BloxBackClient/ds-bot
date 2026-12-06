import asyncio
from datetime import datetime, timezone
import socket
from typing import Optional, Tuple
import urllib.request
import discord

from config import (
    AUDIT_LOG_CHANNEL_ID,
    BLOXBACK_SERVERS,
    ROBLOX_SERVERS,
    STATUS_CHANNEL_ID,
    STATUS_INTERVAL_MINUTES,
)
from shared_bus import InternalEventBus


def _check_tcp_sync(host: str, port: int, timeout: float = 3.0) -> Optional[bool]:
    if not host or host.startswith("ВСТАВЬ_"):
        return None
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except Exception:
        return False


def _check_http_sync(url: str, timeout: float = 4.0) -> Optional[bool]:
    if not url or url.startswith("ВСТАВЬ_"):
        return None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "BloxLOG-Monitor/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 500
    except Exception:
        return False


async def check_target(host_or_url: str, port: Optional[int]) -> str:
    """
    Возвращает:
      🟢 — работает
      ⚪ — не работает
      ❔ — не удалось достучаться / не настроен адрес
    """
    if port is not None:
        res = await asyncio.to_thread(_check_tcp_sync, host_or_url, port)
    else:
        res = await asyncio.to_thread(_check_http_sync, host_or_url)

    if res is True:
        return "🟢"
    if res is False:
        return "⚪"
    return "❔"


def create_log_bot(bus: InternalEventBus) -> discord.Client:
    intents = discord.Intents.default()
    intents.guilds = True
    intents.moderation = True  # нужно для audit logs (баны и т.д.)

    client = discord.Client(intents=intents)
    status_task_started = False

    async def send_audit_embed(title: str, description: str, color: discord.Color = discord.Color.orange()) -> None:
        channel = client.get_channel(AUDIT_LOG_CHANNEL_ID)
        if channel is None:
            try:
                channel = await client.fetch_channel(AUDIT_LOG_CHANNEL_ID)
            except Exception:
                return
        if not isinstance(channel, discord.TextChannel):
            return

        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        embed = discord.Embed(title=title, description=description, color=color)
        embed.set_footer(text=f"Время: {now_str}")
        try:
            await channel.send(embed=embed)
        except Exception as exc:
            print(f"[BloxLOG] Не удалось отправить аудит-лог: {exc}")

    # Подписка на события из BloxMOD и BloxSUP
    async def on_mod_action(action: str, moderator: discord.abc.User, target: str, details: str):
        await send_audit_embed(
            title=f"🛡️ Модерация: {action}",
            description=(
                f"**Кто сделал:** {moderator.mention} (`{moderator}`, ID: `{moderator.id}`)
"
                f"**Цель:** `{target}`
"
                f"**Детали:** {details}"
            ),
            color=discord.Color.red(),
        )

    async def on_ticket_created(moderator: discord.abc.User, ticket_name: str, channel_id: int):
        await send_audit_embed(
            title="🎫 Открыт тикет",
            description=(
                f"**Кто сделал:** {moderator.mention} (`{moderator}`, ID: `{moderator.id}`)
"
                f"**Канал тикета:** `{ticket_name}` (<#{channel_id}>)"
            ),
            color=discord.Color.green(),
        )

    async def on_ticket_closed(moderator: discord.abc.User, ticket_name: str, channel_id: int):
        await send_audit_embed(
            title="🔒 Закрыт тикет",
            description=(
                f"**Кто сделал:** {moderator.mention} (`{moderator}`, ID: `{moderator.id}`)
"
                f"**Канал тикета:** `{ticket_name}` (ID: `{channel_id}`)"
            ),
            color=discord.Color.dark_grey(),
        )

    bus.on("mod_action", on_mod_action)
    bus.on("ticket_created", on_ticket_created)
    bus.on("ticket_closed", on_ticket_closed)

    @client.event
    async def on_guild_channel_create(channel: discord.abc.GuildChannel):
        actor_text = "Неизвестно"
        try:
            async for entry in channel.guild.audit_logs(limit=5, action=discord.AuditLogAction.channel_create):
                if entry.target and entry.target.id == channel.id:
                    actor_text = f"{entry.user.mention} (`{entry.user}`, ID: `{entry.user.id}`)"
                    break
        except Exception:
            pass

        await send_audit_embed(
            title="📁 Создан канал",
            description=(
                f"**Канал:** {channel.mention} (`#{channel.name}`, ID: `{channel.id}`)
"
                f"**Кто сделал:** {actor_text}"
            ),
            color=discord.Color.green(),
        )

    @client.event
    async def on_guild_channel_delete(channel: discord.abc.GuildChannel):
        actor_text = "Неизвестно"
        try:
            async for entry in channel.guild.audit_logs(limit=5, action=discord.AuditLogAction.channel_delete):
                if entry.target and entry.target.id == channel.id:
                    actor_text = f"{entry.user.mention} (`{entry.user}`, ID: `{entry.user.id}`)"
                    break
        except Exception:
            pass

        await send_audit_embed(
            title="🗑️ Удалён канал",
            description=(
                f"**Канал:** `#{channel.name}` (ID: `{channel.id}`)
"
                f"**Кто сделал:** {actor_text}"
            ),
            color=discord.Color.red(),
        )

    @client.event
    async def on_member_ban(guild: discord.Guild, user: discord.User):
        actor_text = "Неизвестно"
        reason_text = "Не указана"
        try:
            async for entry in guild.audit_logs(limit=5, action=discord.AuditLogAction.ban):
                if entry.target and entry.target.id == user.id:
                    actor_text = f"{entry.user.mention} (`{entry.user}`, ID: `{entry.user.id}`)"
                    if entry.reason:
                        reason_text = entry.reason
                    break
        except Exception:
            pass

        await send_audit_embed(
            title="🔨 Блокировка (Ban)",
            description=(
                f"**Пользователь:** `{user}` (ID: `{user.id}`)
"
                f"**Кто сделал:** {actor_text}
"
                f"**Причина:** {reason_text}"
            ),
            color=discord.Color.red(),
        )

    async def post_status_embed() -> None:
        channel = client.get_channel(STATUS_CHANNEL_ID)
        if channel is None:
            try:
                channel = await client.fetch_channel(STATUS_CHANNEL_ID)
            except Exception as exc:
                print(f"[BloxLOG] Не удалось найти канал статуса: {exc}")
                return
        if not isinstance(channel, discord.TextChannel):
            return

        roblox_lines = []
        for label, target, port in ROBLOX_SERVERS:
            icon = await check_target(target, port)
            roblox_lines.append(f"{icon} **{label}**")

        bloxback_lines = []
        for label, target, port in BLOXBACK_SERVERS:
            icon = await check_target(target, port)
            addr_info = f"`{target}:{port}`" if port else f"`{target}`"
            bloxback_lines.append(f"{icon} **{label}** ({addr_info})")

        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        embed = discord.Embed(
            title="📡 Мониторинг статуса серверов",
            description=(
                "🟢 — работает &nbsp;|&nbsp; ⚪ — не работает &nbsp;|&nbsp; ❔ — недоступно / не задан адрес

"
                "**Сервера Roblox:**
" + "
".join(roblox_lines) + "

"
                "**Сервера BloxBack:**
" + "
".join(bloxback_lines)
            ),
            color=discord.Color.blurple(),
        )
        embed.set_footer(text=f"Обновлено: {now_str} • Интервал: {STATUS_INTERVAL_MINUTES} мин.")

        try:
            await channel.send(embed=embed)
        except Exception as exc:
            print(f"[BloxLOG] Ошибка отправки статуса серверов: {exc}")

    async def status_loop() -> None:
        await client.wait_until_ready()
        while not client.is_closed():
            await post_status_embed()
            await asyncio.sleep(STATUS_INTERVAL_MINUTES * 60)

    @client.event
    async def on_ready():
        nonlocal status_task_started
        print(f"[BloxLOG] Вошёл как {client.user} (ID: {client.user.id})")
        if not status_task_started:
            status_task_started = True
            client.loop.create_task(status_loop())

    return client
