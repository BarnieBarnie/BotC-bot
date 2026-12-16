# AGENTS.md

Discord bot (discord.py, slash commands only) that manages voice channels, roles and timers for
Blood on the Clocktower games. See `README.md` for Discord setup and usage.

## Commands

```bash
uv sync                      # install dependencies
uv run main.py               # run the bot, needs token.txt
uv add <package>             # add a dependency; commit pyproject.toml and uv.lock
uv lock --upgrade && uv sync # upgrade dependencies
```

There are no tests or linter. `main.py` reads the token and calls `client.run()` at import time, so
to import it without connecting, provide a dummy `token.txt` and patch `discord.Client.run`.
Do that in a copy outside the repository so a real `token.txt` is never overwritten.

## Layout

- `main.py`: entry point, event handlers and all slash commands
- `classes.py`: `GameControls` (button/select view), `Timer`, `MyClient`
- `database.py`: `Database`, one JSON file per guild in `databases/`
- `utils.py`: token loading, ownership and role helpers, `response()` for ephemeral replies
- `global_vars.py`: paths, `/help` text, room names, the in-memory `TIMERS` dict
- `logger.py`: coloured console log plus a dated file in `logs/`

## Things to know

- A `Database` is loaded from disk on every interaction. Call `save()` after changing it, and do not
  hold an instance across an `await` that may let another handler write: the last save wins.
- Users are identified by `display_name`, not ID, in `games`, `linked_players` and `TIMERS`.
  `TIMERS` is also shared between guilds.
- Button ownership compares the stored `view_id` with the live view. Views are not persistent, so
  buttons die on restart while the game stays in the JSON file; `/stop_game` clears it.
- The role names `BotC-bot`, `Storyteller` and `Admin` and the channel name `game-chat` are hardcoded.
  A `BotC-bot` permission overwrite marks a channel as made by the bot, which is what permits
  deleting or clearing it.
- An interaction accepts one initial response; use `interaction.followup` after that.
- When changing a command, update the `/help` text in `global_vars.py`. Each page must stay under
  Discord's 2000 character limit (page 1 is at about 1800).
- Commands are synced to every guild in `on_ready`, so a restart publishes command changes.
- Never read, print or commit `token.txt` or `creds.txt`.
