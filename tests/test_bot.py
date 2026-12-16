import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

import classes
import database
import main
from classes import GameControls, Timer, timer_key
from database import Database


@pytest.fixture(autouse=True)
def isolated_state(tmp_path, monkeypatch):
    monkeypatch.setattr(database, 'DATABASE_DIR', tmp_path)
    classes.TIMERS.clear()


def make_role(name):
    role = MagicMock(spec=discord.Role)
    role.name = name
    return role


def make_guild(*role_names, name='guild'):
    guild = MagicMock(id=1, categories=[], roles=[])
    guild.name = name
    Database(guild)  # Writes the file while there are no mocked roles to serialize
    guild.roles = [make_role(role_name) for role_name in role_names]
    guild.self_role = make_role('bot')
    guild.default_role = make_role('everyone')
    guild.create_role = AsyncMock(side_effect=lambda name: make_role(name))
    return guild


def make_member(guild, id, channel=None, manage_channels=False):
    member = MagicMock(id=id, guild=guild, display_name=f'user{id}', roles=[])
    member.move_to = AsyncMock()
    member.add_roles = AsyncMock()
    member.remove_roles = AsyncMock()
    member.voice = SimpleNamespace(channel=channel) if channel else None
    member.guild_permissions.manage_channels = manage_channels
    return member


def make_channel(id, members=()):
    channel = MagicMock(id=id, members=list(members))
    channel.name = f'channel{id}'
    return channel


def make_interaction(guild, user, message_id=99):
    interaction = MagicMock(guild=guild, user=user)
    interaction.message.id = message_id
    interaction.response.send_message = AsyncMock(return_value=SimpleNamespace(message_id=message_id))
    interaction.response.edit_message = AsyncMock()
    interaction.edit_original_response = AsyncMock()
    interaction.followup.send = AsyncMock(return_value=SimpleNamespace(id=message_id, delete=AsyncMock()))
    return interaction


def sent_text(interaction):
    interaction.response.send_message.assert_awaited_once()
    return interaction.response.send_message.call_args.args[0]


def add_game(guild, owner, **channels):
    db = Database(guild)
    db.games[str(owner.id)] = {'message_id': 99, **{key: [channel.id, channel.name] for key, channel in channels.items()}}
    db.save()
    by_id = {channel.id: channel for channel in channels.values()}
    guild.get_channel.side_effect = by_id.get


def voice_update(member, before, after):
    asyncio.run(main.on_voice_state_update(member, SimpleNamespace(channel=before), SimpleNamespace(channel=after)))


def spectating(guild, *spectators):
    db = Database(guild)
    db.linked_players['1'] = [spectator.id for spectator in spectators]
    db.save()
    guild.get_member.side_effect = {spectator.id: spectator for spectator in spectators}.get


def test_all_spectators_follow_from_any_channel():
    guild = make_guild()
    old, other, new = make_channel(1), make_channel(2), make_channel(3)
    player = make_member(guild, 1, new)
    same, elsewhere, not_in_voice = make_member(guild, 2, old), make_member(guild, 3, other), make_member(guild, 4)
    spectating(guild, same, elsewhere, not_in_voice)
    voice_update(player, old, new)
    same.move_to.assert_awaited_once_with(new)
    elsewhere.move_to.assert_awaited_once_with(new)
    not_in_voice.move_to.assert_not_awaited()
    player.move_to.assert_not_awaited()


def test_muting_does_not_move_spectators():
    guild = make_guild()
    channel = make_channel(1)
    spectator = make_member(guild, 2, make_channel(2))
    spectating(guild, spectator)
    voice_update(make_member(guild, 1, channel), channel, channel)
    spectator.move_to.assert_not_awaited()


def test_spectate_and_stop_spectate():
    guild = make_guild()
    player, spectator = make_member(guild, 1), make_member(guild, 2)
    asyncio.run(main.spectate.callback(make_interaction(guild, spectator), player))
    assert Database(guild).linked_players == {'1': [2]}
    back = make_interaction(guild, player)
    asyncio.run(main.spectate.callback(back, spectator))
    assert 'is spectating you' in sent_text(back)
    asyncio.run(main.stop_spectate.callback(make_interaction(guild, spectator)))
    assert Database(guild).linked_players == {'1': []}


def test_guild_name_with_slash():
    assert Database(make_guild(name='a/b')).path.exists()


def mock_channel_creation(guild):
    """Returns the day and night category and a list of everything created"""
    created = []

    def create(name, **kwargs):
        channel = make_channel(10 + len(created))
        channel.name = name
        channel.guild = guild
        channel.delete = AsyncMock()
        created.append(channel)
        return channel

    day, night = make_channel(10), make_channel(11)
    for category in (day, night):
        create(category.name)
        created[-1] = category
        category.guild = guild
        category.delete = AsyncMock()
        category.create_voice_channel = AsyncMock(side_effect=create)
        category.create_text_channel = AsyncMock(side_effect=create)
    guild.create_category = AsyncMock(side_effect=[day, night])
    return day, night, created


def test_game_creates_channels_and_starts():
    guild = make_guild()
    day, night, created = mock_channel_creation(guild)
    user = make_member(guild, 1)
    interaction = make_interaction(guild, user)
    asyncio.run(main.game.callback(interaction, 10))
    assert night.create_voice_channel.await_count == 10
    user.add_roles.assert_awaited_once()
    assert isinstance(interaction.followup.send.call_args.kwargs['view'], GameControls)
    assert interaction.followup.send.call_args.kwargs['ephemeral'] is True
    game = Database(guild).games['1']
    names = {channel.id: channel.name for channel in created}
    assert game['message_id'] == 99
    assert game['day_category'][0] == day.id
    assert game['night_category'][0] == night.id
    assert names[game['game_chat_channel'][0]] == 'game-chat'
    assert names[game['town_square_channel'][0]].startswith('Town Square')
    assert main.STARTING_GAMES == set()
    again = make_interaction(guild, user)
    asyncio.run(main.game.callback(again, 10))
    assert 'already have a running game' in sent_text(again)


def test_game_cannot_be_started_twice_while_creating():
    guild = make_guild()
    mock_channel_creation(guild)
    user = make_member(guild, 1)
    second = make_interaction(guild, user)

    async def yield_to_second(role):
        await asyncio.sleep(0)

    user.add_roles.side_effect = yield_to_second

    async def run():
        await asyncio.gather(main.game.callback(make_interaction(guild, user), 3), main.game.callback(second, 3))

    asyncio.run(run())
    assert 'already have a running game' in sent_text(second)
    assert guild.create_category.await_count == 2


def test_failed_creation_is_cleaned_up():
    guild = make_guild()
    _, night, created = mock_channel_creation(guild)
    night.create_voice_channel.side_effect = discord.HTTPException(MagicMock(status=400, reason=''), 'Maximum number of server channels reached')
    interaction = make_interaction(guild, make_member(guild, 1))
    asyncio.run(main.game.callback(interaction, 3))
    assert all(channel.delete.await_count == 1 for channel in created)
    assert 'Maximum number' in interaction.followup.send.call_args.args[0]
    assert Database(guild).games == {}
    assert main.STARTING_GAMES == set()


def test_create_game_channels_without_roles():
    guild = make_guild()
    day, night, _ = mock_channel_creation(guild)
    asyncio.run(main.create_game_channels.callback(make_interaction(guild, make_member(guild, 1)), 5))
    assert night.create_voice_channel.await_count == 5
    for call in guild.create_category.await_args_list:
        assert None not in call.kwargs['overwrites']
    assert Database(guild).created_categories == {'10': 1, '11': 1}


@pytest.mark.parametrize('user_id, manage_channels, allowed', [(1, False, True), (2, False, False), (2, True, True)])
def test_delete_and_clear_permissions(user_id, manage_channels, allowed):
    guild = make_guild()
    db = Database(guild)
    db.created_categories = {'10': 1, '11': 1}
    db.save()
    categories = [MagicMock(id=id, overwrites={guild.self_role: None}, channels=[], delete=AsyncMock()) for id in (10, 11)]
    user = make_member(guild, user_id, manage_channels=manage_channels)
    asyncio.run(main.delete_game_channels.callback(make_interaction(guild, user), *categories))
    assert [category.delete.await_count for category in categories] == [int(allowed)] * 2
    chat = MagicMock(id=12, overwrites={guild.self_role: None}, category=categories[0], purge=AsyncMock())
    asyncio.run(main.clear_channel.callback(make_interaction(guild, user), chat))
    assert chat.purge.await_count == int(allowed)


def test_storyteller_can_clear_chat_of_own_game():
    guild = make_guild()
    user = make_member(guild, 2)
    chat = make_channel(12)
    chat.overwrites = {guild.self_role: None}
    chat.purge = AsyncMock()
    add_game(guild, user, game_chat_channel=chat)
    asyncio.run(main.clear_channel.callback(make_interaction(guild, user), chat))
    chat.purge.assert_awaited_once()


def test_game_needs_game_chat_channel():
    guild = make_guild('Storyteller')
    interaction = make_interaction(guild, make_member(guild, 1))
    asyncio.run(main.game_existing_channels.callback(interaction, MagicMock(text_channels=[]), MagicMock(), make_channel(3)))
    assert 'game-chat' in sent_text(interaction)
    assert Database(guild).games == {}


def test_game_is_kept_after_rename_and_restart():
    guild = make_guild('Storyteller')
    chat = make_channel(4)
    chat.name = 'game-chat'
    day, night = make_channel(1), make_channel(2)
    day.text_channels = [chat]
    user = make_member(guild, 1)
    asyncio.run(main.game_existing_channels.callback(make_interaction(guild, user), day, night, make_channel(3)))
    user.display_name = 'renamed'

    async def click(clicker, message_id=99):
        return await GameControls().interaction_check(make_interaction(guild, clicker, message_id))

    assert asyncio.run(click(user))
    assert not asyncio.run(click(user, message_id=98))
    assert not asyncio.run(click(make_member(guild, 2)))


def test_controls_are_registered_as_persistent():
    async def run():
        client = classes.MyClient(intents=discord.Intents.default())
        await client.setup_hook()
        return client.persistent_views

    assert len(asyncio.run(run())) == 1


@pytest.mark.parametrize('night_channel_count, moved', [(1, False), (2, True)])
def test_night_moves_everyone_or_nobody(night_channel_count, moved):
    guild = make_guild()
    owner = make_member(guild, 1)
    players = [make_member(guild, 2), make_member(guild, 3)]
    players[0].move_to.side_effect = discord.HTTPException(MagicMock(status=400, reason=''), 'not connected to voice')
    night = make_channel(20)
    night.voice_channels = [make_channel(30 + i) for i in range(night_channel_count)]
    add_game(guild, owner, town_square_channel=make_channel(10, [owner, *players]), night_category=night)

    async def run():
        await GameControls().night.callback(make_interaction(guild, owner))

    asyncio.run(run())
    assert [player.move_to.await_count for player in players] == [int(moved)] * 2
    owner.move_to.assert_not_awaited()


def test_cancelled_timer_does_not_remove_its_successor():
    guild = make_guild()
    owner = make_member(guild, 1)
    chat = make_channel(1)
    chat.send = AsyncMock()

    async def run():
        timer = Timer(45, chat, MagicMock(voice_channels=[]), owner, make_channel(2))
        classes.TIMERS[timer.key] = timer
        task = asyncio.create_task(timer.run())
        await asyncio.sleep(0)
        interaction = make_interaction(guild, owner)
        await GameControls().cancel_timer.callback(interaction)
        assert sent_text(interaction) == 'Timer cancelled!'
        assert timer_key(owner) not in classes.TIMERS
        classes.TIMERS[timer_key(owner)] = successor = object()
        await task
        assert classes.TIMERS[timer_key(owner)] is successor

    asyncio.run(run())


def test_finished_timer_moves_players_to_town_square():
    guild = make_guild()
    owner, player = make_member(guild, 1), make_member(guild, 2)
    town_square = make_channel(2)
    day = MagicMock(voice_channels=[make_channel(3, [owner, player]), town_square])
    timer = Timer(0, make_channel(1), day, owner, town_square)
    classes.TIMERS[timer.key] = timer
    asyncio.run(timer.run())
    player.move_to.assert_awaited_once_with(town_square)
    owner.move_to.assert_not_awaited()
    assert classes.TIMERS == {}


def test_quit_removes_game():
    guild = make_guild('Storyteller')
    owner = make_member(guild, 1)
    add_game(guild, owner)
    interaction = make_interaction(guild, owner)

    async def run():
        await GameControls().quit.callback(interaction)

    asyncio.run(run())
    assert Database(guild).games == {}
    assert interaction.response.edit_message.call_args.kwargs['view'] is None


@pytest.mark.parametrize('command', ['quit button', '/stop_game'])
def test_ending_game_cancels_timer(command):
    guild = make_guild('Storyteller')
    owner, player = make_member(guild, 1), make_member(guild, 2)
    add_game(guild, owner)
    chat = make_channel(1)
    chat.send = AsyncMock()
    day = MagicMock(voice_channels=[make_channel(3, [player])])

    async def run():
        timer = Timer(1, chat, day, owner, make_channel(2))
        classes.TIMERS[timer.key] = timer
        task = asyncio.create_task(timer.run())
        await asyncio.sleep(0)
        interaction = make_interaction(guild, owner)
        if command == '/stop_game':
            await main.stop_game.callback(interaction)
        else:
            await GameControls().quit.callback(interaction)
        await task

    asyncio.run(run())
    player.move_to.assert_not_awaited()
    assert classes.TIMERS == {}


def test_st_creates_missing_role():
    guild = make_guild()
    user = make_member(guild, 1)
    asyncio.run(main.st.callback(make_interaction(guild, user)))
    user.add_roles.assert_awaited_once()


def test_help_pages_fit_in_a_message():
    assert all(len(page) <= 2000 for page in main.DOCUMENTATION_STRINGS)


@pytest.mark.parametrize('control', ['day', 'night', 'timer'])
def test_controls_report_deleted_channels(control):
    guild = make_guild()
    owner = make_member(guild, 1)
    add_game(guild, owner, town_square_channel=make_channel(10), night_category=make_channel(20),
             day_category=make_channel(30), game_chat_channel=make_channel(40))
    guild.get_channel.side_effect = lambda id: None if id == 10 else make_channel(id)
    interaction = make_interaction(guild, owner)

    async def run():
        view = GameControls()
        view.timer._values = ['2.0 minutes']
        await getattr(view, control).callback(interaction)

    asyncio.run(run())
    assert 'channel10' in sent_text(interaction)
    assert classes.TIMERS == {}


def test_timer_survives_deleted_game_chat(monkeypatch):
    monkeypatch.setattr(classes.asyncio, 'sleep', AsyncMock())
    guild = make_guild()
    owner, player = make_member(guild, 1), make_member(guild, 2)
    chat = make_channel(1)
    chat.send = AsyncMock(side_effect=discord.NotFound(MagicMock(status=404, reason=''), 'Unknown Channel'))
    day = MagicMock(voice_channels=[make_channel(3, [player])])
    asyncio.run(Timer(30, chat, day, owner, make_channel(2)).run())
    chat.send.assert_awaited_once()
    player.move_to.assert_awaited_once()


def start_timer_and_kill_bot(guild, owner, chat, day, town_square):
    add_game(guild, owner, game_chat_channel=chat, day_category=day, town_square_channel=town_square)

    async def run():
        view = GameControls()
        view.timer._values = ['2.0 minutes']
        task = asyncio.create_task(view.timer.callback(make_interaction(guild, owner)))
        await asyncio.sleep(0.01)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())
    assert classes.TIMERS == {}


@pytest.mark.parametrize('seconds_down, seconds_left', [(30, 90), (150, -30), (600, None)])
def test_timer_resumes_after_restart(monkeypatch, seconds_down, seconds_left):
    guild = make_guild()
    owner, player = make_member(guild, 1), make_member(guild, 2)
    guild.fetch_member = AsyncMock(return_value=owner)
    chat, day, town_square = make_channel(1), make_channel(2), make_channel(3)
    chat.send = AsyncMock()
    day.voice_channels = [make_channel(4, [player])]
    start_timer_and_kill_bot(guild, owner, chat, day, town_square)
    now = classes.time.time()
    monkeypatch.setattr(classes, 'time', SimpleNamespace(time=lambda: now + seconds_down))

    async def run():
        await classes.resume_timers(guild)
        timer = classes.TIMERS.get(timer_key(owner))
        if seconds_left is None:
            assert timer is None
            return
        assert timer.time_to_sleep == seconds_left
        await classes.resume_timers(guild)  # A reconnect must not start a second one
        assert classes.TIMERS[timer_key(owner)] is timer
        timer.time_to_sleep = min(timer.time_to_sleep, 0)
        await timer.task

    asyncio.run(run())
    assert player.move_to.await_count == (0 if seconds_left is None else 1)
    assert Database(guild).games['1']['timer_ends_at'] is None


def test_cancelled_timer_does_not_resume():
    guild = make_guild()
    owner = make_member(guild, 1)
    guild.fetch_member = AsyncMock(return_value=owner)
    chat = make_channel(1)
    chat.send = AsyncMock()
    day, town_square = make_channel(2), make_channel(3)
    start_timer_and_kill_bot(guild, owner, chat, day, town_square)
    asyncio.run(Timer(60, chat, day, owner, town_square).cancel())
    asyncio.run(classes.resume_timers(guild))
    guild.fetch_member.assert_not_awaited()
    assert classes.TIMERS == {}


def test_controls_replaces_lost_controls():
    guild = make_guild()
    owner = make_member(guild, 1)
    add_game(guild, owner)
    interaction = make_interaction(guild, owner, message_id=100)
    asyncio.run(main.controls.callback(interaction))
    assert interaction.response.send_message.call_args.kwargs['ephemeral'] is True
    assert Database(guild).games['1']['message_id'] == 100

    other = make_interaction(guild, make_member(guild, 2))
    asyncio.run(main.controls.callback(other))
    assert 'no running game' in sent_text(other)
