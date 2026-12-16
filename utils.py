from pathlib import Path
from logger import logger
import discord
from global_vars import ROOMS_COUNT, ROOMS
from database import Database
import random

def load_token_from_file(file: Path) -> str:
    if not file.exists():
        logger.critical(f'{file} does not exist, either wrong path was specified or no token file exists')
        exit(1)
    logger.debug(f'Loading token from {file}')
    token = file.read_text()
    if token:
        logger.debug(f'Succesfully loaded token from {file}')
        return token
    logger.critical(f'Token file {file} seems to be empty, please add the token to the file')
    exit(1)

def user_key(user: discord.abc.User) -> str:
    """Key identifying a user in the database, a string because JSON object keys always are"""
    return str(user.id)

def is_owner(interaction: discord.Interaction) -> bool:
    """Whether the user that clicked started the game these controls belong to"""
    game = Database(interaction.guild).games.get(user_key(interaction.user))
    return game is not None and game["message_id"] == interaction.message.id

async def move_member(member: discord.Member, channel: discord.VoiceChannel) -> None:
    """Move a member, a failure (for example because they just left voice) should not stop moving the others"""
    try:
        await member.move_to(channel)
        logger.info(f'Moved {member.display_name} to {channel.name}')
    except discord.HTTPException as e:
        logger.error(f'While trying to move {member.display_name} to {channel.name} got error:\n{e}')

def pick_random_channel_names(amount_of_rooms: int) -> list[str]:
    rooms_count = ROOMS_COUNT
    local_rooms_copy = ROOMS[:]
    random_rooms = []

    for _ in range(amount_of_rooms):
        random_index = random.choice(range(rooms_count))
        random_rooms.append(local_rooms_copy.pop(random_index))
        rooms_count -= 1
    
    return random_rooms

def dict_to_str(dict: dict) -> str:
    string = ''
    for key,values in dict.items():
        string += f'- {key}\n'
        for value in values:
            string += f'  - {value}\n'
    return string

def get_storyteller_role(guild: discord.Guild) -> discord.Role | None:
    return discord.utils.get(guild.roles, name='Storyteller')

async def get_or_create_storyteller_role(guild: discord.Guild) -> discord.Role:
    storyteller_role = get_storyteller_role(guild)
    if not storyteller_role:
        logger.warning('No Storyteller role found! Adding now...')
        storyteller_role = await guild.create_role(name='Storyteller')
    return storyteller_role

def get_bot_target(guild: discord.Guild) -> discord.Role | discord.Member:
    """What to set permission overwrites on for the bot itself, its role is missing if invited without permissions"""
    return guild.self_role or guild.me

def check_if_user_has_story_teller_role(interaction: discord.Interaction) -> bool:
    user_has_story_teller_role = False
    for role in interaction.user.roles:
        if role.name == 'Storyteller':
            user_has_story_teller_role = True
            break
    return user_has_story_teller_role

async def response(interaction: discord.Interaction, message: str):
    await interaction.response.send_message(message, ephemeral=True, delete_after=10)