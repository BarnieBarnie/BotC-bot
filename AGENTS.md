# AGENTS.md

Discord bot (discord.py, slash commands only) that manages voice channels, roles and timers for
Blood on the Clocktower games. See `README.md` for Discord setup and usage.

## Commands

```bash
uv sync                      # install dependencies
uv run main.py               # run the bot, needs token.txt
uv run pytest                # run the tests, no token or connection needed
uv add <package>             # add a dependency; commit pyproject.toml and uv.lock
uv lock --upgrade && uv sync # upgrade dependencies
```

Tests mock Discord objects and write to a temporary database directory. They do not prove that
Discord accepts a request; try permission and voice changes in a real server.

## Layout

- `main.py`: entry point, event handlers and all slash commands
- `classes.py`: `GameControls` (button/select view), `Timer`, `MyClient`
- `database.py`: `Database`, one JSON file per guild in `databases/`
- `utils.py`: token loading, ownership and role helpers, `response()` for ephemeral replies
- `global_vars.py`: paths, `/help` text, room names, the in-memory `TIMERS` dict
- `logger.py`: coloured console log plus a dated file in `logs/`
- `tests/`: pytest tests

## Things to know

- A `Database` is loaded from disk on every interaction. Call `save()` after changing it, and do not
  hold an instance across an `await` that may let another handler write: the last save wins.
- Identify users by ID, never by display name. `games` and `linked_players` are keyed by
  `user_key()`, a string because JSON keys are; `TIMERS` by `timer_key()`, (guild ID, user ID).
- `GameControls` is a persistent view: one instance registered in `setup_hook` handles old messages
  after a restart. Keep the `custom_id`s stable and never change items on `self`; edit messages with
  a new `GameControls()`. The messages are ephemeral: edit them with `interaction.response.edit_message`
  first and `interaction.edit_original_response` after that, not by message ID. Ownership compares the stored `message_id` with the clicked message.
- Running timers live in `TIMERS`; the end time is also stored in the game as `timer_ends_at`, which
  `resume_timers()` uses in `on_ready`. That event also fires on reconnects, so keep it repeatable.
- The role names `Storyteller` and `Admin` and the channel name `game-chat` are hardcoded.
- A permission overwrite for the bot marks a channel as made by the bot. Deleting or clearing also
  requires being its creator (`created_categories`) or having server-wide Manage Channels.
- `/game` creates channels and starts the game; `GameChannels` field names are the keys stored in the
  database. Creating channels is slow, so respond first and use followups.
- An interaction accepts one initial response; use `interaction.followup` after that.
- When changing a command, update the `/help` text in `global_vars.py`. Each page must stay under
  Discord's 2000 character limit (page 1 is at about 1800).
- Commands are synced to every guild in `on_ready`, so a restart publishes command changes.
- Never read, print or commit `token.txt` or `creds.txt`.
