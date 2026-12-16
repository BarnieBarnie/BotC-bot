import discord
from logger import logger
from utils import (
    load_token_from_file, 
    dict_to_str, 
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
async def game(interaction: discord.Interaction, day_category: discord.CategoryChannel, night_category: discord.CategoryChannel, town_square_channel: discord.VoiceChannel):
    """Gives storyteller buttons to manage the game with"""
    guild = interaction.guild
    user = interaction.user
    game_owner = user.display_name
    logger.info(f'{game_owner} called /game "{day_category.name}" "{night_category.name}" "{town_square_channel.name}"')
    if user_key(user) in Database(guild).games:
        await response(interaction, 'You already have a running game, first quit the other game')
        logger.warning(f'{game_owner} already has a running game')
        return

    game_chat_channel = discord.utils.get(day_category.text_channels, name='game-chat')
    if not game_chat_channel:
        await response(interaction, f'{day_category.name} has no text channel named "game-chat", add one and try again')
        logger.warning(f'No game-chat channel in {day_category.name}')
        return

    try:
        storyteller_role = await get_or_create_storyteller_role(guild)
        if not check_if_user_has_story_teller_role(interaction):
            logger.info(f'Attempting to add storyteller role to {game_owner}')
            await user.add_roles(storyteller_role)
            logger.info(f'Successfully added storyteller role to {game_owner}')
    except discord.Forbidden:
        logger.error(f'Could not add storyteller role to {game_owner} because of lacking permissions, add role manually')
        await response(interaction, f'Could not add Storyteller role to {game_owner}, probably because my role is below the Storyteller role. Please add manually and try again')
        return

    callback = await interaction.response.send_message(f"Game commands for {game_owner}'s game", view=GameControls())
    # Loaded only now, other handlers may have saved during the awaits above
    database = Database(guild)
    database.games[user_key(user)] = {
        "message_id": callback.message_id,
        "day_category": [day_category.id, day_category.name],
        "night_category": [night_category.id, night_category.name],
        "game_chat_channel": [game_chat_channel.id, game_chat_channel.name],
        "town_square_channel": [town_square_channel.id, town_square_channel.name]
        }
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
    """Creates channels for a new game"""
    command_caller = interaction.user.display_name
    logger.info(f'{command_caller} called /create_game_channels {amount_of_players}')

    guild = interaction.guild
    try:
        storyteller_role = await get_or_create_storyteller_role(guild)
    except discord.Forbidden:
        logger.error('Could not create the Storyteller role because of lacking permissions')
        await response(interaction, 'I am not allowed to create the Storyteller role, please add it manually and try again')
        return

    night_category_name = f"{command_caller}'s Night"
    random_night_channel_names = pick_random_channel_names(amount_of_players)
    logger.debug(f'Picked the following random night channel names:\n{random_night_channel_names}')

    day_category_name = f"{command_caller}'s Game"
    random_day_channel_names = pick_random_channel_names(10)
    logger.debug(f'Picked the following random day channel names:\n{random_day_channel_names}')

    town_square_name = f"Town Square ({command_caller}'s game)"
    random_day_channel_names.append(town_square_name)

    channels_to_be_created = {
        day_category_name: random_day_channel_names,
        night_category_name: random_night_channel_names

    }

    response_message = f"""These channels will be created:
{dict_to_str(channels_to_be_created)}
"""
    logger.debug(response_message)
    await response(interaction, response_message)

    manage_channels = discord.PermissionOverwrite(view_channel=True, manage_channels=True)
    overwrites = {get_bot_target(guild): manage_channels}

    day_category = await guild.create_category(day_category_name, overwrites=overwrites)
    remember_creator(day_category, interaction.user)
    logger.info(f"Created {day_category_name} on {guild.name} for {command_caller}'s game")

    for channel_name in random_day_channel_names:
        await day_category.create_voice_channel(channel_name, overwrites=overwrites)
        logger.info(f"Created {channel_name} in {day_category_name}")
    await day_category.create_text_channel('game-chat', overwrites=overwrites)
    logger.info(f'Created "game-chat" in {day_category_name}')

    overwrites = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
        storyteller_role: manage_channels,
        get_bot_target(guild): manage_channels,
    }
    # Optional, members with the Administrator permission see all channels anyway
    admin_role = discord.utils.get(guild.roles, name='Admin')
    if admin_role:
        overwrites[admin_role] = manage_channels

    night_category = await guild.create_category(night_category_name, overwrites=overwrites)
    remember_creator(night_category, interaction.user)
    logger.info(f"Created {night_category_name} on {guild.name} for {command_caller}'s game")

    for channel_name in random_night_channel_names:
        await night_category.create_voice_channel(channel_name, overwrites=overwrites)
        logger.info(f"Created {channel_name} in {night_category_name}")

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

