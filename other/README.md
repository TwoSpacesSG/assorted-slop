## Zouna Patcher
This is a patcher for old games using Zouna game engine, because I was curious to see one that doesn't involve Frida or custom code. However, it currently does not support a vast amount of games compared to alternatives and has not been extensively tested.

### Options
Each supported game (one of the several old Windows games by Asobo Studio or Black Sheep Studio released without copy protection) can be processed in one or several ways:
* `speedfix` - enables the following fixes: Special Forces: Nemesis Strike should no longer rely on the clock since Windows startup (reducing "speed glitch" if Windows has been running for long); Sitting Ducks/The Mummy 2004/Championsheep Rally/The Ugly Duckling and Me/Noddy Taxi take longer to launch measuring their speed (which should drastically reduce their speed variance between launches).
* `windowed` - enables the windowed mode without the developers' Popup Menu (this feature is not offered for Black Sheep games, and in WALL-E and Up it only turns off the Popup Menu for the `-W` command line option). Instead, using the command `EnablePopupMenu 1` (by inserting it into a file such as `User.tsc`) will make it so that holding the Left Arrow Key (Nemesis Strike/Garfield 2) or the Escape key (Ratatouille/WALL-E/Up) pops up the console version of said menu.
* `debug` - enables the debugging features only really accessible by editing the executable: WinConsole, WinPopupMenu (Asobo games), codes (WALL-E) and .TSC scripts without ciphering (Black Sheep games).
