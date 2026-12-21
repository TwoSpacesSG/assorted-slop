## Zouna Patcher
This is a test release of a patcher for old games using Zouna game engine, because I was curious to see one that doesn't involve Frida or custom code. However, it currently does not support a vast amount of games compared to alternatives and has not been extensively tested.

### Options
Each supported game (one of the several old Windows games by Asobo Studio or Black Sheep Studio released without copy protection) can be processed in one or several ways:
* `speedfix` - enables the following fixes: the game's clock in Disney-Pixar WALL-E and Disney-Pixar Up uses higher precision likely preventing the "speed glitch" from running these two games for too long (though this will likely negligibly affect game timing and performance in other ways); Special Forces: Nemesis Strike should no longer rely on the clock since Windows startup (reducing "speed glitch" if Windows has been running for long); Sitting Ducks/The Mummy 2004/Championsheep Rally/The Ugly Duckling and Me/Noddy Taxi take longer to launch measuring their speed (which should drastically reduce their speed variance between launches).
* `windowed` - enables the windowed mode without the developers' Popup Menu (this feature is not offered for Black Sheep games, and in WALL-E and Up it only turns off the Popup Menu for the `-W` command line option).
* `debug` - enables the debugging features only really accessible by editing the executable: WinConsole, WinPopupMenu (Asobo games), codes (WALL-E) and .TSC scripts without ciphering (Black Sheep games).
