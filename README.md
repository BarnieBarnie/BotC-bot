# BotC-bot
Discord bot for playing Blood on the Clocktower

## Discord setup

1. Create an application in the [Discord developer portal](https://discord.com/developers/applications)
   (any name works). No privileged intents are needed.
2. On the *Bot* page, reset and copy the token.
3. Invite the bot, replacing `CLIENT_ID` with the application ID:

   ```
   https://discord.com/oauth2/authorize?client_id=CLIENT_ID&scope=bot+applications.commands&permissions=286338064
   ```

   This grants View Channels, Manage Channels, Manage Roles, Send Messages, Manage Messages,
   Read Message History, Connect and Move Members.
4. Create a role named exactly `Storyteller`, or let the bot create it on first use. If there is a
   role named `Admin`, it also gets access to the night channels.
5. Drag the bot's role above `Storyteller`, otherwise the bot cannot assign it.

## Running

Requires [uv](https://docs.astral.sh/uv/), which also installs the right Python version.

```bash
echo 'YOUR_TOKEN' > token.txt   # gitignored, never commit this
uv run main.py
```

## Playing

1. `/game 10` creates the channels for 10 players, gives you the Storyteller role and shows you the
   game controls, which only you can see
2. *Quit game* when done
3. `/st` to see the night category again, `/delete_game_channels`, and `/st` to remove the role

To play another game with the same channels, use `/game_existing_channels` instead of `/game`.

See `/help` in Discord for all commands. Game buttons and running timers
survive a bot restart. If the controls are gone, for example because you restarted
Discord, run `/controls`.
