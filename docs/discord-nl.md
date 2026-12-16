# BotC-bot
Deze bot regelt de spraakkanalen voor Blood on the Clocktower: hij maakt de kamers, verplaatst iedereen tussen dag en nacht en houdt de tijd tot de stemming bij. De volledige handleiding staat in de pdf in dit kanaal.

## Spelers
Je hebt geen commando's nodig. Ga naar het spraakkanaal **Town Square** van je spel en blijf verbonden, de bot verplaatst je.
- **Nacht:** je krijgt een eigen kamer, de Storyteller kan je bezoeken
- **Dag:** iedereen gaat terug naar de Town Square
- **Privégesprekken:** gebruik de andere dagkamers, in `game-chat` zie je hoeveel tijd er nog is

## Host
1. `/game 10` maakt de kanalen voor 10 spelers (tel jezelf niet mee) en toont je spelknoppen
2. Vraag iedereen om naar de Town Square te komen
3. **Night** en **Day** verplaatsen de spelers
4. Het tijdmenu start een timer, daarna gaat iedereen terug naar de Town Square
5. **Quit game** beëindigt het spel

Knoppen weg? Typ `/controls`. Alleen jij ziet ze.

**Opruimen:** `/st` om de nachtcategorie te zien, `/delete_game_channels`, en dan nog een keer `/st` om de rol weg te halen.

## Andere commando's
- `/st` geeft je de rol Storyteller of haalt die weg. Je ziet er de nachtkamers mee, dus gebruik het niet als speler
- `/spectate` laat je iemand volgen tussen spraakkanalen, bijvoorbeeld om van de Storyteller te leren. `/stop_spectate` stopt
- `/game_existing_channels` start een spel in bestaande kanalen
- `/create_game_channels` maakt kanalen zonder een spel te starten
- `/clear_channel` verwijdert alle berichten in `game-chat`
- `/stop_game` beëindigt je spel als **Quit game** niet werkt
- `/help` geeft uitleg over de commando's (in het Engels)
