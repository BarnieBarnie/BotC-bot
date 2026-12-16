# BotC-bot
This bot runs the voice channels for Blood on the Clocktower: it creates the rooms, moves everyone between day and night, and keeps the time until the vote. The PDF in this channel has the full guide.

## Players
You need no commands. Join the **Town Square** voice channel of your game and stay connected, the bot moves you.
- **Night:** you get a private room, the Storyteller can visit you
- **Day:** everyone returns to the Town Square
- **Private talks:** use the other day rooms, `game-chat` shows the time left

## Host
1. `/game 10` creates the channels for 10 players (do not count yourself) and shows your game controls
2. Ask everyone to join the Town Square
3. **Night** and **Day** move the players
4. The time menu starts a timer, after which everyone returns to the Town Square
5. **Quit game** ends the game

Controls gone? Type `/controls`. Only you can see them.

**Cleaning up:** `/st` to see the night category, `/delete_game_channels`, then `/st` again to remove the role.

## Other commands
- `/st` gives you the Storyteller role or removes it. It shows the night rooms, so do not use it while you are a player
- `/spectate` follows someone between voice channels, for example to learn from the Storyteller. `/stop_spectate` stops
- `/game_existing_channels` starts a game in channels that already exist
- `/create_game_channels` creates channels without starting a game
- `/clear_channel` deletes all messages in `game-chat`
- `/stop_game` ends your game if **Quit game** does not work
- `/help` explains the commands
