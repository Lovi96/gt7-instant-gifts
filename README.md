# GT7 Instant Gifts

Open a roulette ticket in **Gifts** and your prize is there straight away. No wheel, no waiting,
no roulette music.

The game still draws and pays the prize itself, exactly as it normally would. Only the wheel is
gone: the screen stays black and silent behind the prize card, and you can accept it at once.

## Requirements

- **Gran Turismo 7 (PS4 v1.71 or v1.73) running on RyGT**, on Windows or Linux/Wine. The
  installer finds out which one you have.
- **Python 3.10 or newer**. No extra packages. On Windows, get it from
  [python.org](https://www.python.org/downloads/) and tick "Add python.exe to PATH".

## Install

1. Download the zip from the [latest release](../../releases/latest) and unzip it anywhere.
2. Close **Gran Turismo 7** and **RyGTLauncher**.
3. Run **`install.bat`** and drag your RyGT folder (the one with `Gran Turismo 7.exe`) into the
   window, then press Enter.

That's it. Start the game as usual and open a ticket in Gifts.

**Linux / Wine / Steam Deck:** `./install.sh "/path/to/RyGT"`

## Uninstall

Close the game and run **`uninstall.bat`** (Linux: `./install.sh "/path/to/RyGT" uninstall`).
It puts `Gran Turismo 7.exe` back exactly as it was before.

To check whether it's installed: `py -3 instant_gifts.py status "<RyGT folder>"`.

## Compatibility

- **Standalone.** It needs no other mod and doesn't change RyGT.
- **GT7 Classic Career (GT4GT7):** works alongside it, installed before or after.
  If another mod's uninstaller restores its own backup of the exe, Instant Gifts goes with it;
  just run `install.bat` again. On 1.73 both mods add a code section to the exe. If you
  uninstall the one that was installed first, its section stays in place, unused, so the
  other one keeps working. It is removed later, or reused if you install that mod again.
- **Updating:** running `install.bat` from a newer version replaces the old one.
- The installer checks every byte it changes first. On a different game or RyGT build it stops
  with an error and changes nothing.

## How it works

The wheel is a stage scene that the Gifts screen loads from a command file
(`/stage/Menu/Roulette2/Roulette_item0..4.txt`) and then fades in. The installer appends a small
code section named `.igift` to `Gran Turismo 7.exe` and redirects five places in the game's code
to it:

- **Stage command queue** (6 bytes at its entry). Right after a wheel file it queues
  `resetSceneFrame 36000`, the scene engine's own seek, past the end of the spin. It also drops the
  wheel's fade-in (`setScreenColorScaleTarget 1 0.5`, only right after a wheel file, since other
  screens use the same line), so the scene stays black behind the prize card. The next scene load
  or `clearStage` brings the normal picture back.
- **Wheel sounds** (four 5-byte jumps or calls). While a wheel scene is loaded, the scene's music
  events (BGMP, SFXP) and entity sound events (SNDE) start nothing, so the wheel is silent. The
  next scene load or `clearStage` ends this. Menu sounds and other scenes are not affected.

No game files are changed or added, and no other bytes of the exe are touched. In particular it
leaves alone the spare space other mods use and the code RyGT hooks at runtime.

`tools/build_hook.py` is the assembly source of the section's machine code. It needs
`keystone-engine` and `capstone` and is only for development.

## License

[MIT](LICENSE). Not affiliated with or endorsed by Polyphony Digital or Sony Interactive
Entertainment. Gran Turismo is a trademark of Sony Interactive Entertainment Inc.
