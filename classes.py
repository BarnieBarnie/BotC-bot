from logger import logger
import discord
import asyncio
import time
from utils import is_owner, user_key, move_member, get_storyteller_role
from discord import app_commands
from database import Database
from global_vars import TIMERS


def timer_key(member: discord.Member) -> tuple[int, int]:
    return member.guild.id, member.id

# A timer that ended longer ago while the bot was down is dropped, players will have moved on
MAX_TIMER_OVERDUE_SECONDS = 5 * 60

def store_timer_end(member: discord.Member, ends_at: float | None) -> None:
    """Remember when the timer of a game ends so it can be resumed after a restart, None if there is no timer"""
    database = Database(member.guild)
    game = database.games.get(user_key(member))
    if game is not None:
        game["timer_ends_at"] = ends_at
        database.save()

async def get_game_channels(interaction: discord.Interaction, *names: str) -> list | None:
    """Channels linked to the game of the user, or None after telling them which ones no longer exist"""
    game = Database(interaction.guild).games[user_key(interaction.user)]
    channels = [interaction.guild.get_channel(game[name][0]) for name in names]
    missing = [game[name][1] for name, channel in zip(names, channels) if channel is None]
    if not missing:
        return channels
    logger.warning(f'Channels of the game of {interaction.user.display_name} no longer exist: {missing}')
    await interaction.response.send_message(
        f'These channels of your game no longer exist: {", ".join(missing)}. Use "Quit game" and start a new game with /game.',
        ephemeral=True, delete_after=30)
    return None

class Timer:
    def __init__(self, time_to_sleep: int, channel_to_notify: discord.TextChannel, day_category: discord.CategoryChannel, user_to_ignore: discord.Member, channel_to_move_to: discord.VoiceChannel) -> None:
        self.time_to_sleep = time_to_sleep
        self.cancelled = False
        self.channel_to_notify = channel_to_notify
        self.day_category = day_category
        self.user_to_ignore = user_to_ignore
        self.channel_to_move_to = channel_to_move_to
        self.key = timer_key(user_to_ignore)

    async def notify(self, message: str, delete_after: int) -> None:
        """Failing to notify, for example because the channel was deleted, should not stop the timer"""
        try:
            await self.channel_to_notify.send(content=message, delete_after=delete_after)
        except discord.HTTPException as e:
            logger.error(f'While trying to notify {self.channel_to_notify.name} got error:\n{e}')

    async def run(self):
        try:
            while self.time_to_sleep > 0 and not self.cancelled:
                logger.debug(f'Sleeping for another second... {self.time_to_sleep} left')
                if self.time_to_sleep % 30 == 0:
                    logger.info(f'Notifing {self.channel_to_notify.name}')
                    await self.notify(f'You have {self.time_to_sleep / 60:.1f} minutes before voting!', delete_after=30)
                await asyncio.sleep(1)
                self.time_to_sleep -= 1
            await self.finish()
        finally:
            # After a cancel a new timer may already have taken this spot
            if TIMERS.get(self.key) is self:
                TIMERS.pop(self.key)

    async def cancel(self):
        self.cancelled = True
        TIMERS.pop(self.key, None)
        store_timer_end(self.user_to_ignore, None)
        await self.notify('Timer was cancelled!', delete_after=10)
        logger.warning('Timer was cancelled!')

    async def finish(self):
        if self.cancelled:
            return
        store_timer_end(self.user_to_ignore, None)
        for channel in self.day_category.voice_channels:
            if channel == self.channel_to_move_to:
                continue
            for member in channel.members:
                if member == self.user_to_ignore:
                    continue
                await move_member(member, self.channel_to_move_to)

async def resume_timers(guild: discord.Guild) -> None:
    """Restart the timers that were running when the bot stopped, does nothing for timers still running"""
    for user_id, game in Database(guild).games.items():
        if not game.get("timer_ends_at") or (guild.id, int(user_id)) in TIMERS:
            continue
        try:
            game_owner = await guild.fetch_member(int(user_id))
        except discord.HTTPException as e:
            logger.error(f'Could not resume timer of {user_id}, got error:\n{e}')
            continue
        # The game may have changed while fetching the member
        game = Database(guild).games.get(user_id)
        if not game or not game.get("timer_ends_at") or timer_key(game_owner) in TIMERS:
            continue
        seconds_left = round(game["timer_ends_at"] - time.time())
        channels = [guild.get_channel(game[name][0]) for name in ("game_chat_channel", "day_category", "town_square_channel")]
        if seconds_left < -MAX_TIMER_OVERDUE_SECONDS or None in channels:
            logger.warning(f'Dropping timer of {game_owner.display_name}, it ended too long ago or a channel no longer exists')
            store_timer_end(game_owner, None)
            continue
        game_chat_channel, day_category, town_square_channel = channels
        logger.info(f'Resuming timer of {game_owner.display_name} with {seconds_left} seconds left')
        timer = Timer(seconds_left, game_chat_channel, day_category, game_owner, town_square_channel)
        TIMERS[timer.key] = timer
        # The event loop only keeps weak references to tasks
        timer.task = asyncio.create_task(timer.run())

class GameControls(discord.ui.View):
    """Buttons to manage a game with

    Persistent: the fixed custom IDs let one instance registered at startup handle the buttons of
    every running game. Never change the items of `self`, edit messages with a new GameControls.

    The messages are ephemeral, so only the response of an interaction can edit them.
    """

    def __init__(self) -> None:
        super().__init__(timeout=None)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if is_owner(interaction):
            return True
        logger.warning(f'{interaction.user.display_name} clicked on button it has no rights to!')
        await interaction.response.send_message('These are not the controls of your current game! Use /controls to get the right ones.', ephemeral=True, delete_after=10)
        return False

    @discord.ui.button(label='Day', style=discord.ButtonStyle.success, custom_id='game_controls:day')
    async def day(self, interaction: discord.Interaction, button: discord.ui.Button):
        game_owner = interaction.user
        logger.info(f"{game_owner.display_name} clicked Day button")
        channels = await get_game_channels(interaction, "town_square_channel", "night_category")
        if not channels:
            return
        town_square_channel, night_category = channels
        moving_view = GameControls()
        moving_view.day.label = 'Moving players...'
        await interaction.response.edit_message(view=moving_view)
        logger.info(f'Moving players from {night_category.name} to {town_square_channel.name}')
        for channel in night_category.voice_channels:
            if channel == town_square_channel:
                continue
            for member in channel.members:
                if member.id == game_owner.id:
                    continue
                await move_member(member, town_square_channel)

        await interaction.edit_original_response(view=GameControls())

    @discord.ui.button(label='Night', style=discord.ButtonStyle.gray, custom_id='game_controls:night')
    async def night(self, interaction: discord.Interaction, button: discord.ui.Button):
        game_owner = interaction.user
        logger.info(f'{game_owner.display_name} clicked Night button')
        channels = await get_game_channels(interaction, "town_square_channel", "night_category")
        if not channels:
            return
        town_square_channel, night_category = channels
        night_channels = night_category.voice_channels
        players = [member for member in town_square_channel.members if member.id != game_owner.id]
        if len(players) > len(night_channels):
            logger.warning(f'{len(players)} players but only {len(night_channels)} channels in {night_category.name}')
            await interaction.response.send_message(
                f'There are {len(players)} players but only {len(night_channels)} night channels, nobody was moved. Add voice channels to {night_category.name} and try again.',
                ephemeral=True, delete_after=30)
            return

        moving_view = GameControls()
        moving_view.night.label = 'Moving players...'
        await interaction.response.edit_message(view=moving_view)
        logger.info(f'Moving players from {town_square_channel.name} to {night_category.name}')
        for member, channel in zip(players, night_channels):
            await move_member(member, channel)

        await interaction.edit_original_response(view=GameControls())

    @discord.ui.button(label='Cancel timer', style=discord.ButtonStyle.red, custom_id='game_controls:cancel_timer')
    async def cancel_timer(self, interaction: discord.Interaction, button: discord.ui.Button):
        game_owner = interaction.user
        logger.info(f'{game_owner.display_name} clicked Cancel timer button')
        timer: Timer | None = TIMERS.get(timer_key(game_owner))
        if not timer:
            logger.warning(f'No timer found for {game_owner.display_name}')
            await interaction.response.send_message('No timer found!', ephemeral=True, delete_after=10)
            return
        await interaction.response.send_message('Timer cancelled!', ephemeral=True, delete_after=10)
        await timer.cancel()

    @discord.ui.button(label='Quit game', style=discord.ButtonStyle.red, custom_id='game_controls:quit')
    async def quit(self, interaction: discord.Interaction, button: discord.ui.Button):
        game_owner = interaction.user
        game_owner_name = game_owner.display_name
        logger.info(f'{game_owner_name} clicked Quit game')
        guild = interaction.guild
        database = Database(guild)
        database.games.pop(user_key(game_owner))
        database.save()
        storyteller_role = get_storyteller_role(guild)
        if storyteller_role:
            try:
                logger.info(f'Attempting to remove storyteller role from {game_owner_name}')
                await game_owner.remove_roles(storyteller_role)
                logger.info(f'Successfully removed storyteller role from {game_owner_name}')
            except discord.Forbidden:
                logger.error(f'Could not remove storyteller role from {game_owner_name} because user probably has higher privileges')
        await interaction.response.edit_message(content='Game ended', view=None, delete_after=10)
        timer = TIMERS.get(timer_key(game_owner))
        if timer:
            await timer.cancel()
        logger.info(f'{game_owner_name} game ended successfully')

    @discord.ui.select(min_values=1, max_values=1, options=[discord.SelectOption(label=f'{i*0.5} minutes') for i in range(4,27)], placeholder='Select time players have until vote', custom_id='game_controls:timer')
    async def timer(self, interaction: discord.Interaction, select: discord.ui.Select):
        game_owner = interaction.user
        game_owner_name = game_owner.display_name
        if timer_key(game_owner) in TIMERS:
            logger.warning(f'{game_owner_name} already has a running timer!')
            await interaction.response.send_message('You already have a running timer! Cancel that one first!', ephemeral=True, delete_after=10)
            return
        selected_value = select.values[0]
        logger.info(f"{game_owner_name} started a timer of {selected_value}")
        time_to_sleep = float(selected_value.replace(' minutes', '')) * 60
        channels = await get_game_channels(interaction, "game_chat_channel", "day_category", "town_square_channel")
        if not channels:
            return
        game_chat_channel, day_category, town_square_channel = channels
        timer = Timer(time_to_sleep, game_chat_channel, day_category, game_owner, town_square_channel)
        TIMERS[timer.key] = timer
        store_timer_end(game_owner, time.time() + time_to_sleep)
        # Resets the select so the same time can be picked again
        await interaction.response.edit_message(view=GameControls())
        notice = await interaction.followup.send(f'Will return players to Town Square after {selected_value}', ephemeral=True, wait=True)
        await notice.delete(delay=10)
        await timer.run()

class MyClient(discord.Client):
    def __init__(self, *, intents: discord.Intents):
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self) -> None:
        # Keeps the buttons of running games working after a restart
        self.add_view(GameControls())
