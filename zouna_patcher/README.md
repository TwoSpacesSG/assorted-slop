## Zouna Patcher
This is a patcher for various games using Zouna game engine, because I was curious to see one that doesn't involve process hooks or custom code. However, it currently does not support a vast amount of versions compared to alternatives and has not been extensively tested.

### Options
Each supported game (one of the several Windows games by Asobo Studio or Black Sheep Studio released without copy protection) can be patched in one or several ways. Each one is turned on by default except `debug`.

`timingfix`:
This feature enables various fixes and improvements to the games' timing.
* Special Forces: Nemesis Strike should no longer rely on the clock since Windows startup (reducing "speed glitch" if Windows has been running for long)
* Sitting Ducks/The Mummy 2004/Championsheep Rally/The Ugly Duckling and Me/Noddy Taxi/The Magic Roundabout take 3-4 seconds at startup as opposed to 0.25 seconds to launch measuring the CPU speed (which should drastically reduce their speed variance between launches - in an hour or play, the difference will be 19 seconds at most instead of 4 minutes at most)
* 64 FPS cap is applied in Ratatouille, WALL-E and Up in addition to Nemesis Strike and Garfield 2 (this also requires patching the Bink library with the patcher)
* All Asobo games no longer have a frame rate threshold above which they speed up (500 FPS in The Mummy 2004, and in regards to Sitting Ducks if the game is played at 60 FPS for 4.5 days then it speeds up after prolonged play) and they also no longer change their game speed if played for several days straight until about a week in (e.g. Ratatouille did about 3 days in at 60 FPS)

`systemfix`:
This feature enables various application fixes.
* Sitting Ducks (US) no longer remains in the background in Task Manager if exited during the intro videos
* Nemesis Strike (Steam) no longer freezes on exit
* Ratatouille (RU) no longer crashes on invalid file reads (including saving into a read-only file), instead proceeding as it should
* The Magic Roundabout (EU) no longer remains in the background in Task Manager if exited in windowed mode

`windowed`:
This feature enables the windowed mode without the developers' Popup Menu (this feature is not provided for Black Sheep games which already have a built-in Alt+Enter windowed hotkey, and in WALL-E and Up it only turns off the Popup Menu for the `-W` command line option). Instead, using the command `EnablePopupMenu 1` (by inserting it into a file such as `User.tsc`) will make it so that holding the Left Arrow Key (Nemesis Strike/Garfield 2) or the Escape key (Ratatouille/WALL-E/Up) pops up the console version of said menu.
Additionally, the game now mutes on focus lost instead of pausing on focus lost (except for the attract mode video starting when focus is lost), and the cursor is hidden if `debug` is off.

`widescreen`:
This feature replaces the pre-defined resolutions in Sitting Ducks and The Mummy (2004) with widescreen resolutions ranging from 1280x720 to 2560x1440.

`enhance`:
* Trilinear filtering now works in Garfield 2 and Ratatouille.
* Anisotropic filtering now works in Ratatouille, WALL-E and Up.
* Shadow resolution is increased by 2 in Sitting Ducks, The Mummy 2004, Championsheep Rally, The Ugly Duckling and Me.
* The game loads faster in Sitting Ducks, The Mummy 2004, Championsheep Rally, The Ugly Duckling and Me, Noddy Taxi and The Magic Roundabout. The original games used 32 KB BigFile chunks during loads (128 KB in The Mummy 2004), this is increased to 1 MB chunks in Ducks, Mummy and CSR, 2 MB chunks in Ugly and Noddy, and 4 MB chunks in Roundabout.

`debug`:
This feature enables the debugging features only really accessible by editing the executable. Only this option supports the new Zouna games: Rush: A Disney-Pixar Adventure, A Plague Tale: Innocence (Windows 7 SP1 64-bit), A Plague Tale: Requiem (Windows 10 1607 64-bit), Resonance: A Plague Tale Legacy (Windows 10 1909 64-bit).
* WinConsole (.tsc command console)
* WinPopupMenu (debug menu on the right mouse button or the menu bar)
* Button codes (patching only required in WALL-E and Disney Rush)
* TSC scripts without ciphering (patching only required in Black Sheep games)

Special thanks to Sabe, felipebread and SansForSSBU (Joseph T.) for prior research.
