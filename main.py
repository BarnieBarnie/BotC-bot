from typing import NamedTuple

import discord
from logger import logger
from utils import (
    load_token_from_file, 
    pick_random_channel_names, 
    get_or_create_storyteller_role,
    get_bot_target,
    move_member,
    user_key,
    check_if_user_has_story_teller_role,
    response,
    )
from global_vars import SCRIPT_DIR, DOCUMENTATION_STRINGS, TIMERS
from classes import MyClient, GameControls, timer_key, resume_timers
from database import Database
from discord import app_commands

TOKEN_PATH = SCRIPT_DIR / 'token.txt'

# Users whose channels are being created, so they cannot start a second game meanwhile
STARTING_GAMES: set[tuple[int, int]] = set()

class GameChannels(NamedTuple):
    """Channels linked to a game, the field names are the keys in the database"""
    day_category: discord.CategoryChannel
    night_category: discord.CategoryChannel
    game_chat_channel: discord.TextChannel
    town_square_channel: discord.VoiceChannel

intents = discord.Intents.default()
client = MyClient(intents=intents)


def remember_creator(category: discord.CategoryChannel, user: discord.Member) -> None:
    database = Database(category.guild)
    database.created_categories[str(category.id)] = user.id
    database.save()

def may_manage_category(user: discord.Member, category: discord.CategoryChannel | None) -> bool:
    """Whether the bot made this category for the user, or the user can manage channels in the whole server"""
    if user.guild_permissions.manage_channels:
        return True
    return category is not None and Database(user.guild).created_categories.get(str(category.id)) == user.id

async def give_storyteller_role(interaction: discord.Interaction) -> discord.Role | None:
    """Give the user the Storyteller role, or None after telling them it failed"""
    user = interaction.user
    try:
        storyteller_role = await get_or_create_storyteller_role(interaction.guild)
        if not check_if_user_has_story_teller_role(interaction):
            logger.info(f'Attempting to add storyteller role to {user.display_name}')
            await user.add_roles(storyteller_role)
            logger.info(f'Successfully added storyteller role to {user.display_name}')
        return storyteller_role
    except discord.Forbidden:
        logger.error(f'Could not add storyteller role to {user.display_name} because of lacking permissions, add role manually')
        await response(interaction, f'Could not add Storyteller role to {user.display_name}, probably because my role is below the Storyteller role. Please add manually and try again')
        return None

async def has_running_game(interaction: discord.Interaction) -> bool:
    """Whether the user has a game or is starting one, tells them if so"""
    user = interaction.user
    if user_key(user) not in Database(interaction.guild).games and timer_key(user) not in STARTING_GAMES:
        return False
    logger.warning(f'{user.display_name} already has a running game')
    await response(interaction, 'You already have a running game, first quit the other game')
    return True

def save_game(user: discord.Member, message_id: int, channels: GameChannels) -> None:
    database = Database(user.guild)
    database.games[user_key(user)] = {
        "message_id": message_id,
        **{name: [channel.id, channel.name] for name, channel in channels._asdict().items()}
        }
    database.save()

async def create_channels(user: discord.Member, amount_of_players: int, storyteller_role: discord.Role) -> GameChannels:
    """Create all channels for a game, if one fails the ones already made are deleted again"""
    guild = user.guild
    manage_channels = discord.PermissionOverwrite(view_channel=True, manage_channels=True)
    day_overwrites = {get_bot_target(guild): manage_channels}
    night_overwrites = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
        storyteller_role: manage_channels,
        get_bot_target(guild): manage_channels,
    }
    # Optional, members with the Administrator permission see all channels anyway
    admin_role = discord.utils.get(guild.roles, name='Admin')
    if admin_role:
        night_overwrites[admin_role] = manage_channels

    created = []
    try:
        day_category = await guild.create_category(f"{user.display_name}'s Game", overwrites=day_overwrites)
        created.append(day_category)
        remember_creator(day_category, user)
        for channel_name in pick_random_channel_names(10):
            created.append(await day_category.create_voice_channel(channel_name, overwrites=day_overwrites))
        town_square_channel = await day_category.create_voice_channel(f"Town Square ({user.display_name}'s game)", overwrites=day_overwrites)
        created.append(town_square_channel)
        game_chat_channel = await day_category.create_text_channel('game-chat', overwrites=day_overwrites)
        created.append(game_chat_channel)

        night_category = await guild.create_category(f"{user.display_name}'s Night", overwrites=night_overwrites)
        created.append(night_category)
        remember_creator(night_category, user)
        for channel_name in pick_random_channel_names(amount_of_players):
            created.append(await night_category.create_voice_channel(channel_name, overwrites=night_overwrites))
    except discord.HTTPException:
        logger.error(f'Creating channels for {user.display_name} failed, deleting the {len(created)} already created')
        for channel in reversed(created):
            try:
                await channel.delete()
            except discord.HTTPException as e:
                logger.error(f'Could not delete {channel.name}, got error:\n{e}')
        raise
    logger.info(f"Created {len(created)} categories and channels on {guild.name} for {user.display_name}'s game")
    return GameChannels(day_category, night_category, game_chat_channel, town_square_channel)

async def create_channels_or_report(interaction: discord.Interaction, amount_of_players: int, storyteller_role: discord.Role) -> GameChannels | None:
    """Create the channels, or None after telling the user it failed. Needs an interaction already responded to"""
    try:
        return await create_channels(interaction.user, amount_of_players, storyteller_role)
    except discord.HTTPException as e:
        logger.error(f'Could not create game channels, got error:\n{e}')
        await interaction.followup.send(f'Could not create the channels: {e.text or e}', ephemeral=True)
        return None

@client.event
async def on_ready():
    logger.info(f'Logged in as {client.user} (ID: {client.user.id}), connected to {len(client.guilds)} guilds')
    logger.info('------')
    for guild in client.guilds:
        logger.info(f'Setting up Database for {guild.name}')
        database = Database(guild)
        database.get_dict_from_guild()
        await resume_timers(guild)
        guild_name = guild.name
        logger.info(f"Copying commands to {guild_name}[{guild.id}]")
        client.tree.copy_global_to(guild=guild)
        await client.tree.sync(guild=guild)

@client.event
async def on_voice_state_update(member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
    # Also fires for muting, deafening and streaming
    if not after.channel or before.channel == after.channel:
        return
    for spectator_id in Database(member.guild).linked_players.get(user_key(member), []):
        spectator = member.guild.get_member(spectator_id)
        if not spectator or not spectator.voice or spectator.voice.channel == after.channel:
            continue
        logger.info(f"{spectator.display_name} is spectating {member.display_name}, moving to {after.channel.name}")
        await move_member(spectator, after.channel)

@client.tree.command()
async def spectate(interaction: discord.Interaction, user_to_spectate: discord.Member):
    """Link yourself to another member, when they move channels you move with them"""
    database = Database(interaction.guild)
    user = interaction.user
    user_to_spectate_name = user_to_spectate.display_name
    logger.info(f"{user.display_name} called /spectate {user_to_spectate_name}")
    if user.id == user_to_spectate.id:
        logger.error(f"{user.display_name} tried to spectate themselves!")
        await response(interaction, 'You cannot spectate yourself!')
        return

    if user_to_spectate.id in database.linked_players.get(user_key(user), []):
        logger.error(f'Infinite spectate loop detected, {user_to_spectate_name} is spectating {user.display_name} so {user.display_name} cannot spectate {user_to_spectate_name} aswell')
        await response(interaction, f'{user_to_spectate_name} is spectating you, you cannot spectate eachother at the same time, ask {user_to_spectate_name} to call /stop_spectate')
        return

    for spectated_id, spectators in database.linked_players.items():
        if user.id in spectators:
            logger.warning(f"{user.display_name} is already spectating {spectated_id}")
            await response(interaction, f'You are already spectating <@{spectated_id}>! First unlink using /stop_spectate!')
            return

    database.linked_players.setdefault(user_key(user_to_spectate), []).append(user.id)
    database.save()
    logger.info(f'{user.display_name} is now spectating {user_to_spectate_name}')
    await response(interaction, f'You are now spectating {user_to_spectate_name}, you will follow them around until you run /stop_spectate')

@client.tree.command()
async def stop_spectate(interaction: discord.Interaction):
    """Unlink yourself from other members, you no longer move where they move"""
    database = Database(interaction.guild)
    user = interaction.user
    logger.info(f'{user.display_name} called /stop_spectate')
    for spectated_id, spectators in database.linked_players.items():
        if user.id in spectators:
            spectators.remove(user.id)
            database.save()
            logger.info(f'Unlinked {user.display_name} from {spectated_id}')
            await response(interaction, f'You are no longer spectating <@{spectated_id}>')
            return
    logger.warning(f'{user.display_name} was not spectating anyone')
    await response(interaction, 'You are not spectating anyone!')

@client.tree.command()
async def game(interaction: discord.Interaction, amount_of_players: app_commands.Range[int, 1, 50]):
    """Creates channels for a new game and starts it, gives you buttons to manage the game with"""
    user = interaction.user
    logger.info(f'{user.display_name} called /game {amount_of_players}')
    if await has_running_game(interaction):
        return

    STARTING_GAMES.add(timer_key(user))
    try:
        storyteller_role = await give_storyteller_role(interaction)
        if not storyteller_role:
            return
        # Creating takes longer than the 3 seconds Discord waits for a response
        await response(interaction, f'Creating channels for {amount_of_players} players, the game controls will appear here when done...')
        channels = await create_channels_or_report(interaction, amount_of_players, storyteller_role)
        if not channels:
            return
        message = await interaction.followup.send(f"Game commands for {user.display_name}'s game", view=GameControls(), ephemeral=True, wait=True)
        save_game(user, message.id, channels)
    finally:
        STARTING_GAMES.discard(timer_key(user))

@client.tree.command()
async def game_existing_channels(interaction: discord.Interaction, day_category: discord.CategoryChannel, night_category: discord.CategoryChannel, town_square_channel: discord.VoiceChannel):
    """Starts a game using channels that already exist, gives you buttons to manage the game with"""
    user = interaction.user
    logger.info(f'{user.display_name} called /game_existing_channels "{day_category.name}" "{night_category.name}" "{town_square_channel.name}"')
    if await has_running_game(interaction):
        return

    game_chat_channel = discord.utils.get(day_category.text_channels, name='game-chat')
    if not game_chat_channel:
        await response(interaction, f'{day_category.name} has no text channel named "game-chat", add one and try again')
        logger.warning(f'No game-chat channel in {day_category.name}')
        return

    if not await give_storyteller_role(interaction):
        return
    callback = await interaction.response.send_message(f"Game commands for {user.display_name}'s game", view=GameControls(), ephemeral=True)
    save_game(user, callback.message_id, GameChannels(day_category, night_category, game_chat_channel, town_square_channel))

@client.tree.command()
async def controls(interaction: discord.Interaction):
    """Shows the buttons of your running game again, for when you lost them"""
    user = interaction.user
    logger.info(f'{user.display_name} called /controls')
    if user_key(user) not in Database(interaction.guild).games:
        await response(interaction, 'You have no running game, start one with /game')
        return
    callback = await interaction.response.send_message(f"Game commands for {user.display_name}'s game", view=GameControls(), ephemeral=True)
    database = Database(interaction.guild)
    # Only the newest controls work, the game may have ended during the await
    if user_key(user) in database.games:
        database.games[user_key(user)]["message_id"] = callback.message_id
        database.save()

@client.tree.command()
async def stop_game(interaction: discord.Interaction):
    """Stop game if you have any game running, only use this if game controls no longer work"""
    database = Database(interaction.guild)
    game_owner = interaction.user
    game_owner_name = game_owner.display_name
    logger.info(f'{game_owner_name} called /stop_game')

    if user_key(game_owner) in database.games:
        database.games.pop(user_key(game_owner))
        database.save()
        await response(interaction, 'Ended your game, you can now start a new game')
        timer = TIMERS.get(timer_key(game_owner))
        if timer:
            await timer.cancel()
        return
    
    await response(interaction, f'No game found for {game_owner_name}, you can freely start a new game')

@client.tree.command()
async def create_game_channels(interaction: discord.Interaction, amount_of_players: app_commands.Range[int, 1, 50]):
    """Creates channels for a game without starting it"""
    logger.info(f'{interaction.user.display_name} called /create_game_channels {amount_of_players}')
    try:
        storyteller_role = await get_or_create_storyteller_role(interaction.guild)
    except discord.Forbidden:
        logger.error('Could not create the Storyteller role because of lacking permissions')
        await response(interaction, 'I am not allowed to create the Storyteller role, please add it manually and try again')
        return

    await response(interaction, f'Creating channels for {amount_of_players} players...')
    channels = await create_channels_or_report(interaction, amount_of_players, storyteller_role)
    if channels:
        await interaction.followup.send(f'Created {channels.day_category.name} and {channels.night_category.name}', ephemeral=True)

@client.tree.command()
async def delete_game_channels(interaction: discord.Interaction, day_category: discord.CategoryChannel, night_category: discord.CategoryChannel):
    """Deletes game channels from a closed game"""
    user = interaction.user
    logger.info(f'{user.display_name} called /delete_game_channels "{day_category.name}" "{night_category.name}"')

    for category in [day_category, night_category]:
        if get_bot_target(interaction.guild) not in category.overwrites:
            await response(interaction, f'The category {category.name} was not made by this bot, will not delete anything.')
            logger.warning(f'The category {category.name} was not made by this bot, will not delete anything')
            return
        if not may_manage_category(user, category):
            await response(interaction, f'The category {category.name} was not made for you, only its creator or someone who can manage channels can delete it.')
            logger.warning(f'{user.display_name} is not allowed to delete {category.name}')
            return

    await response(interaction, f"Deleting all channels in {day_category.name} and {night_category.name}...")
    logger.info(f"Deleting all channels in {day_category.name} and {night_category.name}...")
    for category in [day_category, night_category]:
        for channel in category.channels:
            logger.info(f'Deleting {channel.name} from {category.name}')
            await channel.delete()
        logger.info(f"Deleting {category.name}")
        await category.delete()

@client.tree.command()
async def clear_channel(interaction: discord.Interaction, channel: discord.TextChannel):
    """Clears all messages from the channel"""
    user = interaction.user
    logger.info(f'{user.display_name} called /clear_channel "{channel.name}"')

    if get_bot_target(interaction.guild) not in channel.overwrites:
        await response(interaction, f'Channel {channel.name} was not created by this bot, will not clear this channel')
        logger.warning(f'Channel {channel.name} was not created by this bot, will not clear this channel')
        return

    running_game = Database(interaction.guild).games.get(user_key(user))
    is_own_game_chat = running_game is not None and running_game["game_chat_channel"][0] == channel.id
    if not is_own_game_chat and not may_manage_category(user, channel.category):
        await response(interaction, f'Only the creator of {channel.name}, the storyteller using it or someone who can manage channels can clear it.')
        logger.warning(f'{user.display_name} is not allowed to clear {channel.name}')
        return

    await response(interaction, f"Purging {channel.name}...")
    logger.info(f'Clearing {channel.name} of messages')
    await channel.purge()

@client.tree.command()
async def st(interaction: discord.Interaction):
    """Gives you the Storyteller role or removes it if you already have it"""
    user = interaction.user
    logger.info(f'{user.display_name} called /st')
    try:
        storyteller_role = await get_or_create_storyteller_role(interaction.guild)
        if check_if_user_has_story_teller_role(interaction):
            await user.remove_roles(storyteller_role)
            logger.info(f'Successfully removed Storyteller role from {user.display_name}')
            await response(interaction, 'You already had the Storyteller role, removed it')
        else:
            await user.add_roles(storyteller_role)
            logger.info(f'Successfully added Storyteller role to {user.display_name}')
            await response(interaction, 'Successfully gave you Storyteller role')
    except discord.Forbidden:
        logger.error(f'Could not change Storyteller role of {user.display_name} due to lack of authorization')
        await response(interaction, 'Bot is not allowed to change your Storyteller role, ask a moderator')

@client.tree.command()
async def help(interaction: discord.Interaction, page: app_commands.Range[int, 1, 2]):
    """Lists all commands with explanation about what they do, page 1 or 2"""
    logger.info(f'{interaction.user.display_name} called /help {page}')
    index = page -1
    await interaction.response.send_message(DOCUMENTATION_STRINGS[index], ephemeral=True, delete_after=180)


if __name__ == '__main__':
    client.run(load_token_from_file(TOKEN_PATH))

