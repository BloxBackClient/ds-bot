from datetime import datetime, timedelta, timezone
from typing import Optional
import discord
from discord import app_commands

from config import MOD_ALLOWED_ROLE_IDS
from duration_parser import format_timedelta, parse_duration_and_reason
from shared_bus import InternalEventBus


def has_mod_role(member: discord.abc.User) -> bool:
    if not isinstance(member, discord.Member):
        return False
    return any(role.id in MOD_ALLOWED_ROLE_IDS for role in member.roles)


def create_mod_bot(bus: InternalEventBus) -> discord.Client:
    intents = discord.Intents.default()
    intents.guilds = True
    intents.members = True

    client = discord.Client(intents=intents)
    tree = app_commands.CommandTree(client)

    async def deny_no_perms(interaction: discord.Interaction) -> None:
        msg = "❌ Недостаточно прав для выполнения этой команды."
        if interaction.response.is_done():
            await interaction.followup.send(msg, ephemeral=True)
        else:
            await interaction.response.send_message(msg, ephemeral=True)

    @tree.command(name="ban", description="Заблокировать участника (временно или навсегда)")
    @app_commands.describe(
        user="Участник для блокировки",
        details='Время и причина, например: "1d 2h" Нарушение правил или просто Причина (навсегда)',
    )
    async def ban_cmd(
        interaction: discord.Interaction,
        user: discord.Member,
        details: Optional[str] = None,
    ):
        if not has_mod_role(interaction.user):
            await deny_no_perms(interaction)
            return

        if interaction.guild is None:
            await interaction.response.send_message("Команда работает только на сервере.", ephemeral=True)
            return

        duration, reason = parse_duration_and_reason(details)
        dur_str = format_timedelta(duration)

        try:
            await user.ban(reason=f"[{interaction.user}] ({dur_str}) {reason}")
        except discord.Forbidden:
            await interaction.response.send_message(
                "❌ У бота недостаточно прав на сервере для блокировки этого участника.",
                ephemeral=True,
            )
            return
        except Exception as exc:
            await interaction.response.send_message(f"❌ Ошибка при бане: {exc}", ephemeral=True)
            return

        await interaction.response.send_message(
            f"✅ Участник **{user}** заблокирован на **{dur_str}**. Причина: *{reason}*"
        )
        await bus.emit(
            "mod_action",
            action="Бан",
            moderator=interaction.user,
            target=str(user),
            details=f"Срок: {dur_str} | Причина: {reason}",
        )

    @tree.command(name="mute", description="Выдать мут (таймаут) участнику")
    @app_commands.describe(
        user="Участник для мута",
        details='Время и причина, например: "12h 30m" Флуд (максимум 28 дней для таймаута Discord)',
    )
    async def mute_cmd(
        interaction: discord.Interaction,
        user: discord.Member,
        details: Optional[str] = None,
    ):
        if not has_mod_role(interaction.user):
            await deny_no_perms(interaction)
            return

        duration, reason = parse_duration_and_reason(details)
        if duration is None:
            duration = timedelta(hours=1)
        max_timeout = timedelta(days=28)
        if duration > max_timeout:
            duration = max_timeout

        dur_str = format_timedelta(duration)
        until = datetime.now(timezone.utc) + duration

        try:
            await user.timeout(until, reason=f"[{interaction.user}] {reason}")
        except discord.Forbidden:
            await interaction.response.send_message(
                "❌ У бота недостаточно прав для выдачи мута этому участнику.",
                ephemeral=True,
            )
            return
        except Exception as exc:
            await interaction.response.send_message(f"❌ Ошибка при муте: {exc}", ephemeral=True)
            return

        await interaction.response.send_message(
            f"✅ Участнику **{user}** выдан мут на **{dur_str}**. Причина: *{reason}*"
        )
        await bus.emit(
            "mod_action",
            action="Мут",
            moderator=interaction.user,
            target=str(user),
            details=f"Срок: {dur_str} | Причина: {reason}",
        )

    @tree.command(name="kick", description="Кикнуть участника с сервера")
    @app_commands.describe(
        user="Участник для кика",
        reason="Причина кика",
    )
    async def kick_cmd(
        interaction: discord.Interaction,
        user: discord.Member,
        reason: Optional[str] = None,
    ):
        if not has_mod_role(interaction.user):
            await deny_no_perms(interaction)
            return

        clean_reason = reason.strip() if reason and reason.strip() else "Причина не указана"

        try:
            await user.kick(reason=f"[{interaction.user}] {clean_reason}")
        except discord.Forbidden:
            await interaction.response.send_message(
                "❌ У бота недостаточно прав для кика этого участника.",
                ephemeral=True,
            )
            return
        except Exception as exc:
            await interaction.response.send_message(f"❌ Ошибка при кике: {exc}", ephemeral=True)
            return

        await interaction.response.send_message(
            f"✅ Участник **{user}** кикнут с сервера. Причина: *{clean_reason}*"
        )
        await bus.emit(
            "mod_action",
            action="Кик",
            moderator=interaction.user,
            target=str(user),
            details=f"Причина: {clean_reason}",
        )

    @client.event
    async def on_ready():
        print(f"[BloxMOD] Вошёл как {client.user} (ID: {client.user.id})")
        try:
            await tree.sync()
        except Exception as exc:
            print(f"[BloxMOD] Ошибка синхронизации команд: {exc}")

    return client
