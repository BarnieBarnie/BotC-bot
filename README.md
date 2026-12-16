# BotC-bot
Discord bot for playing Blood on the Clocktower

## Discord setup

1. Create an application in the [Discord developer portal](https://discord.com/developers/applications)
   and name it exactly `BotC-bot`. The bot looks up its own role by that name.
   No privileged intents are needed.
2. On the *Bot* page, reset and copy the token.
3. Invite the bot, replacing `CLIENT_ID` with the application ID:

   ```
   https://discord.com/oauth2/authorize?client_id=CLIENT_ID&scope=bot+applications.commands&permissions=286338064
   ```

   This grants View Channels, Manage Channels, Manage Roles, Send Messages, Manage Messages,
   Read Message History, Connect and Move Members.
4. Make sure the server has roles named exactly `Storyteller` and `Admin`;
   `/create_game_channels` fails halfway without them.
5. Drag the `BotC-bot` role above `Storyteller`, otherwise the bot cannot assign it.

## Running

Requires [uv](https://docs.astral.sh/uv/), which also installs the right Python version.

```bash
echo 'YOUR_TOKEN' > token.txt   # gitignored, never commit this
uv run main.py
```

## Playing

1. `/st` to get the Storyteller role
2. `/create_game_channels` with the number of players
3. `/game` with the day category, night category and town square channel to get the game controls
4. *Quit game* when done, then `/delete_game_channels`

See `/help` in Discord for all commands. Game buttons stop working when the bot restarts:
run `/stop_game` and then `/game` again.
