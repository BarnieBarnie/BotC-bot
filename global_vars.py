from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
DATABASE_DIR = SCRIPT_DIR / 'databases'
DATABASE_DIR.mkdir(exist_ok=True)

DOCUMENTATION_STRING_1 = """
1/2
Descriptions of commands

/spectate
Links you to another player. Everytime they move to another voice channel you move to that channel aswell. Used to spectate a Storyteller to learn the Storyteller role.

/stop_spectate
Unlinks you from the player you were spectating, you no longer follow them around.

/game
Start a new game, for example "/game 10" for 10 players. This creates all channels, gives you the Storyteller role and then gives you the buttons to control the game with. Only you can see the buttons. If you lose them, for example by restarting Discord, use /controls.

The game controls have the following buttons:
- Day - Moves all players except you from the night channels to the town_square channel
- Night - Moves all players except you from the town_square channel to the night channels, each player to their own channel.
- Cancel timer - Cancels the timer if one was set, see more about timers below
- Quit game - Quits the game (channels stay, see /delete_game_channels), cancels a running timer and removes the Storyteller role from you
- Select time players have until vote - Select how many minutes the timer should take. If the timer reaches 0 all players from the day channels are moved to the Town Square channel. This is used to give players a certain time to talk before voting starts. This also updates the #game-chat channel every 30 seconds so players know how much time they have left.

/controls
Shows the buttons of your running game again. Older buttons stop working.

/stop_game
Stop the game. You should always try to stop the game with the "Quit game" button. But if for some reason that doesn't work you can stop the game using this command, this does not remove the Storyteller role use /st for that.
"""

DOCUMENTATION_STRING_2 = """
2/2
/game_existing_channels
Start a game like /game, but with channels that already exist. Specify a day category with a #game-chat channel, a night category and the Town Square voice channel. Use /st first if you cannot see the night category.

/create_game_channels
This creates the channels for a game without starting it.

/delete_game_channels
This deletes the game channels specified by you. This will only delete channels made by this bot, and only if they were made for you or you can manage channels. It will throw an error if you try to delete non bot made categories and it won't delete anything then.

/clear_channel
This deletes all messages from a text channel. This is meant for clearing the #game-chat channel. This will only clear channels made by the bot, and only if it is your game or you can manage channels. It will throw an error and not delete anything when trying to clear a non bot created channel.

/st
This gives you the Storyteller role. This allows you to see the night channels and join them.

/help
This returns all of this information and deletes it after 3 minutes to not fill your entire screen.

"""

DOCUMENTATION_STRINGS = [DOCUMENTATION_STRING_1, DOCUMENTATION_STRING_2]

ROOMS = [
	"Aerary",
	"Air shower",
	"Aircraft cabin",
	"Airport lounge",
	"Aisle",
	"Almonry",
	"Anechoic chamber",
	"Apodyterium",
	"Arizona room",
	"Assembly hall",
	"Atrium",
	"Attic",
	"Auditorium",
	"Aula regia",
	"Ballroom",
	"Bang",
	"Banishment room",
	"Bank vault",
	"Banking hall",
	"Banquet hall",
	"Basement",
	"Bathroom",
	"Battery room",
	"Bedroom",
	"Billiard room",
	"Bonus room",
	"Boudoir",
	"Breezeway",
	"Buttery",
	"Cabinet",
	"Cafeteria",
	"Caldarium",
	"Calefactory",
	"Castle chapel",
	"Central apparatus room",
	"Changing room",
	"Church hall",
	"Church porch",
	"Classroom",
	"Cleanroom",
	"Cloakroom",
	"Closet",
	"Committee room",
	"Common room",
	"Companionway",
	"Computer lab",
	"Conference hall",
	"Conservatory",
	"Control room",
	"Conversation pit",
	"Corner office",
	"Count room",
	"Counting house",
	"Courtroom",
	"Cry room",
	"Crypt",
	"Cryptoporticus",
	"Cubiculum",
	"Cyzicene hall",
	"Darbazi",
	"Dark room",
	"Darkroom",
	"Data room",
	"Den",
	"Dewaniya",
	"Dining room",
	"Diwan-khane",
	"Drawing room",
	"Drying room",
	"Dungeon",
	"Electrical room",
	"Equatorial room",
	"Equipment room",
	"Execution chamber",
	"Fainting room",
	"Family room",
	"First aid room",
	"Frigidarium",
	"Function hall",
	"Furnace room",
	"Garden office",
	"Garderobe",
	"Garret",
	"Genkan",
	"Ghorfa",
	"Granary",
	"Great chamber",
	"Great hall",
	"Great room",
	"Green room",
	"Hall",
	"Hallway",
	"Harem",
	"Hidden compartment",
	"Honeymoon suite",
	"Inglenook",
	"Kitchen",
	"Laconicum",
	"Lactation room",
	"Lanai",
	"Larder",
	"Laundry room",
	"Living room",
	"Lobby",
	"Locker room",
	"Loft",
	"Long gallery",
	"Lumber room",
	"Luxury box",
	"Maashaus",
	"Mail services center",
	"Mailroom",
	"Majlis",
	"Man cave",
	"Master control",
	"Mechanical floor",
	"Mechanical room",
	"Megaron",
	"Mehmaan khana",
	"Mission control center",
	"Mizuya",
	"Monastic cell",
	"Money room",
	"Musalla",
	"Music rehearsal space",
	"Network operations center",
	"Nilavara",
	"Nursery",
	"Oecus",
	"Office",
	"Opisthodomos",
	"Padded cell",
	"Pantry",
	"Parlour",
	"Period room",
	"Pinacotheca",
	"Portego",
	"Porters' lodge",
	"Porticus",
	"Presidential suite",
	"Priest hole",
	"Print room",
	"Prison cell",
	"Psychomanteum",
	"Public toilet",
	"Qa'a",
	"Quiet room",
	"Railway refreshment room",
	"Rain porch",
	"Recreation room",
	"Refectory",
	"Reredorter",
	"Riding hall",
	"Room number",
	"Roomsharing",
	"Root cellar",
	"Rotunda",
	"Sacristy",
	"Safe room",
	"Sauna",
	"Screened porch",
	"Secret passage",
	"Semi-basement",
	"Sensitive compartmented information facility",
	"Servants' hall",
	"Servants' quarters",
	"Server room",
	"Shoin",
	"Showroom",
	"Sky lobby",
	"Skyway",
	"Sleeping porch",
	"Slick (hiding place)",
	"Slype",
	"Small office/home office",
	"Smoking room",
	"Solar",
	"Staffroom",
	"Staircase tower",
	"State room",
	"Still room",
	"Storage room",
	"Storm cellar",
	"Stube",
	"Student lounge",
	"Studio",
	"Study",
	"Sudatorium",
	"Suite",
	"Sunroom",
	"Tabagie",
	"Tablinum",
	"Tasting room",
	"Tepidarium",
	"Throne room",
	"Torture chamber",
	"Transmission control room",
	"Triclinium",
	"Undercroft",
	"Utility room",
	"Utility vault",
	"Vestibule",
	"Waiting room",
	"Walk-in closet",
	"Washitsu",
	"Whispering gallery",
	"Wine cellar",
	"Wiring closet"
]
ROOMS_COUNT = len(ROOMS)

TIMERS = {}