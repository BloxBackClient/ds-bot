import re
from typing import Optional
import discord
from discord import app_commands

from config import (
    TICKET_ALLOWED_ROLE_IDS,
    TICKET_CATEGORY_ID,
    TICKET_COOLDOWN_SECONDS,
    TICKET_PANEL_CHANNEL_ID,
)
from shared_bus import InternalEventBus
from state_store import StateStore


def can_manage_ticket_staff(member: discord.abc.User) -> bool:
    if not isinstance(member, discord.Member):
        return False
    return any(role.id in TICKET_ALLOWED_ROLE_IDS for role in member.roles)


def sanitize_username(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "-", name.lower()).strip("-")
    return cleaned[:20] if cleaned else "user"


class CloseTicketView(discord.ui.View):
    def __init__(self, bus: InternalEventBus):
        super().__init__(timeout=None)
        self.bus = bus

    @discord.ui.button(
        label="Закрыть тикет",
        style=discord.ButtonStyle.danger,
        custom_id="bloxsup_close_ticket_btn",
    )
    async def close_ticket_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await close_ticket_channel(interaction, self.bus)


class CreateTicketView(discord.ui.View):
    def __init__(self, state: StateStore, bus: InternalEventBus):
        super().__init__(timeout=None)
        self.state = state
        self.bus = bus

    @discord.ui.button(
        label="Создать обращение",
        style=discord.ButtonStyle.primary,
        custom_id="bloxsup_create_ticket_btn",
    )
    async def create_ticket_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await open_ticket_for_user(interaction, self.state, self.bus)


async def open_ticket_for_user(
    interaction: discord.Interaction,
    state: StateStore,
    bus: InternalEventBus,
) -> None:
    if interaction.guild is None or not isinstance(interaction.user, discord.Member):
        await interaction.response.send_message("Команда доступна только на сервере.", ephemeral=True)
        return

    rem = state.check_cooldown(interaction.user.id, TICKET_COOLDOWN_SECONDS)
    if rem > 0:
        mins = rem // 60
        secs = rem % 60
        await interaction.response.send_message(
            f"⏳ Нельзя создать больше 1 тикета за 30 минут. Подождите **{mins}м {secs}с**.",
            ephemeral=True,
        )
        return

    guild = interaction.guild
    overwrites = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
        interaction.user: discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            read_message_history=True,
            attach_files=True,
        ),
        guild.me: discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            manage_channels=True,
            read_message_history=True,
        ),
    }

    for role_id in TICKET_ALLOWED_ROLE_IDS:
        role = guild.get_role(role_id)
        if role is not None:
            overwrites[role] = discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                read_message_history=True,
                manage_messages=True,
            )

    category = guild.get_channel(TICKET_CATEGORY_ID) if TICKET_CATEGORY_ID else None
    if category is not None and not isinstance(category, discord.CategoryChannel):
        category = None

    ticket_num = state.next_ticket_number()
    channel_name = f"{ticket_num}-{sanitize_username(interaction.user.name)}"

    try:
        channel = await guild.create_text_channel(
            name=channel_name,
            category=category,
            overwrites=overwrites,
            reason=f"Создан тикет #{ticket_num} пользователем {interaction.user}",
        )
    except discord.Forbidden:
        await interaction.response.send_message(
            "❌ У бота недостаточно прав для создания канала тикета.",
            ephemeral=True,
        )
        return

    state.set_ticket_created(interaction.user.id)

    embed = discord.Embed(
        title=f"Обращение #{ticket_num}",
        description=(
            f"Пользователь: {interaction.user.mention} (`{interaction.user}`)
"
            f"Опишите вашу проблему или вопрос. Поддержка ответит в ближайшее время.

"
            f"Чтобы закрыть обращение, нажмите кнопку **Закрыть тикет** или используйте `/close-t`."
        ),
        color=discord.Color.red(),
    )
    await channel.send(
        content=interaction.user.mention,
        embed=embed,
        view=CloseTicketView(bus),
    )

    await interaction.response.send_message(
        f"✅ Ваш тикет создан: {channel.mention}",
        ephemeral=True,
    )
    await bus.emit(
        "ticket_created",
        moderator=interaction.user,
        ticket_name=channel.name,
        channel_id=channel.id,
    )


async def close_ticket_channel(interaction: discord.Interaction, bus: InternalEventBus) -> None:
    if interaction.guild is None or not isinstance(interaction.channel, discord.TextChannel):
        await interaction.response.send_message("Эта команда работает только в текстовом канале.", ephemeral=True)
        return

    channel = interaction.channel
    # Проверяем, что это канал тикета (начинается с <число>-) или у пользователя есть роль поддержки
    is_ticket_channel = bool(re.match(r"^\d+-", channel.name))
    if not is_ticket_channel and not can_manage_ticket_staff(interaction.user):
        await interaction.response.send_message(
            "❌ Этот канал не похож на тикет или у вас недостаточно прав.",
            ephemeral=True,
        )
        return

    await interaction.response.send_message("🔒 Тикет закрывается, канал будет удалён через 3 секунды...")
    await bus.emit(
        "ticket_closed",
        moderator=interaction.user,
        ticket_name=channel.name,
        channel_id=channel.id,
    )

    import asyncio
    await asyncio.sleep(3)
    try:
        await channel.delete(reason=f"Тикет закрыт пользователем {interaction.user}")
    except Exception:
        pass


def create_sup_bot(state: StateStore, bus: InternalEventBus) -> discord.Client:
    intents = discord.Intents.default()
    intents.guilds = True
    intents.members = True

    client = discord.Client(intents=intents)
    tree = app_commands.CommandTree(client)

    client.add_view(CreateTicketView(state, bus))
    client.add_view(CloseTicketView(bus))

    @tree.command(name="create-t", description="Создать тикет обращения в поддержку")
    async def create_t_cmd(interaction: discord.Interaction):
        await open_ticket_for_user(interaction, state, bus)

    @tree.command(name="close-t", description="Закрыть текущий тикет обращения")
    async def close_t_cmd(interaction: discord.Interaction):
        await close_ticket_channel(interaction, bus)

    async def recreate_panel_message() -> None:
        channel = client.get_channel(TICKET_PANEL_CHANNEL_ID)
        if channel is None:
            try:
                channel = await client.fetch_channel(TICKET_PANEL_CHANNEL_ID)
            except Exception as exc:
                print(f"[BloxSUP] Не удалось найти канал панели тикетов: {exc}")
                return

        if not isinstance(channel, discord.TextChannel):
            return

        # Удаляем старые сообщения бота в этом канале, чтобы пересоздать панель в самом низу
        try:
            async for msg in channel.history(limit=25):
                if msg.author.id == client.user.id:
                    try:
                        await msg.delete()
                    except Exception:
                        pass
        except Exception:
            pass

        embed = discord.Embed(
            title="Поддержка • Создать обращение",
            description="Нажмите кнопку **Создать обращение** ниже, чтобы открыть приватный канал с поддержкой.
Лимит: не более 1 обращения за 30 минут.",
            color=discord.Color.red(),
        )
        await channel.send(embed=embed, view=CreateTicketView(state, bus))

    @client.event
    async def on_ready():
        print(f"[BloxSUP] Вошёл как {client.user} (ID: {client.user.id})")
        try:
            await tree.sync()
        except Exception as exc:
            print(f"[BloxSUP] Ошибка синхронизации команд: {exc}")
        await recreate_panel_message()

    return client
