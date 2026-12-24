# BluHunter

*By Taink from Asura*

A Windower addon and a desktop companion app for hunting Blue Magic.

* The **addon** (`BluHunter.lua`) reads which blue magic spells you have learned, your blue magic skill, the skill+ on your equipped gear, and your current zone. It writes them to `data/<Character>.json` whenever they change.
* The **app** (`app/bluhunter.pyw`) runs in its own window. Pick a spell and it shows:
  * where to hunt it: monster, level, zone, and spawn conditions;
  * the zone map from BG-Wiki, cached locally after the first view;
  * whether you can learn it now with your actual skill, and how short you are if not.
* **Hunt list:** star the spells you're after and see just those, with where to find them.
  * Add or remove a spell by double-clicking it, pressing Space, right-clicking it, or with the **☆ Add to hunt list** button. Starred spells show ★ in the list, and the **Hunt list** filter shows only them.
  * **★ Hunt list** (top right) opens a window with every spell on the list and its monsters, levels, zones and spawn notes. Group it **by spell** or **by zone**. By zone, the zones that cover the most spells on your list come first, and your current zone is marked. Click a monster to show it and its map in the main window.
  * **Load preset** fills the list with one of the spell sets from Prothescar's [The Beast Within](https://www.ffxiah.com/node/25) BLU guide: Basic, Intermediate and Advanced DD, Zahak Reborn (Expert DD), Dynamis, AoE, and Omen AoE. There's also **Sub BLU Tanking** for RUN/BLU or PLD/BLU: a 30-point set of enmity and defense spells from the same guide's forum thread, plus Soporific. If you already have spells on the list, it asks whether to replace them or add the preset to them.
  * **Remove selected** (or Delete), **Remove learned** and **Clear all** edit the list. **Hide learned** keeps finished spells out of view.
  * The list, and whether the window was open, are saved in `app/cache/prefs.json`, so they're still there next time you open the app.
* Click a column heading (Spell, Lv, Skill, Trait, Status) to sort the spell list; click it again to reverse. Sorting by **Trait** groups spells by the job trait they give (Dual Wield, Auto Refresh, ...), with no-trait spells last. The search box matches trait names too.

## Install
1. Download **`BluHunter-vX.Y.Z.zip`** from the [Releases](../../releases/latest) page. Use that zip, not the green "Code → Download ZIP" button.
2. Extract it into your `Windower/addons/` folder. You should end up with:
   ```
   Windower/addons/BluHunter/BluHunter.lua
   Windower/addons/BluHunter/app/BluHunter.exe
   ```
3. In game: `//lua load bluhunter`, then `//bh open`.

If the exe ends up in the wrong place, it tells you where it belongs. If Windower is under `Program Files`, the app keeps its map cache in `%LOCALAPPDATA%\BluHunter`.

## Setup
1. In game: `//lua load bluhunter` (add it to autoload in Windower's `settings.xml` if you like).
2. `//bh open` launches the app, or double-click `app/BluHunter.exe` (no Python needed).
   Keep the exe in `app/`, because it reads `app/data/` and `../data/` relative to itself.
   You can also run `app/bluhunter.pyw` directly, which needs Python 3.9+ and Pillow.

`BluHunter.exe` is only there for convenience. Running `app/bluhunter.pyw` does exactly the same thing. See [Privacy and source code](#privacy-and-source-code).

## Commands
| Command | What it does |
|---|---|
| `//bh open` | Launch the companion app |
| `//bh status` | Learned count and skill, in the chat log |
| `//bh export` | Force a fresh export |
| `//bh gear <n>` / `//bh gear auto` | Fix the gear skill bonus at a number, or go back to auto-detection |
| `//bh notice` | Turn the "this mob can teach you…" box on or off |
| `//bh notice locked` | Show or hide spells you don't have enough skill for yet |
| `//bh notice target` | On BLU, show the box as soon as you target a mob (default), or only while engaged |
| `//bh notice test` | Show a sample box so you can drag it into place (run it again to finish) |
| `//bh flash` | Turn the flashing banner on or off |
| `//bh flash sound` | Turn the chime on or off |
| `//bh flash test` | Show a sample flash (drag it while it's up to move it) |
| `//bh dia` | Keep casting Dia on your target until it readies a blue spell you don't know, then stop (run again to stop early) |
| `//bh dia <spell>` | Same, but only stop for that blue spell, e.g. `//bh dia sheep song` |
| `//bh dia off` | Stop the Dia spam |
| `//bh dia cast <spell>` | Change the spell it repeats (default Dia, e.g. `//bh dia cast dia ii`) |

## In-game alerts
* **Mob notice:** on BLU main, as soon as you target a monster (on other jobs, while you're engaged), a box lists the spells your target can teach you that you haven't learned. Green spells you can learn now; red spells need more skill, and the box says how much.
* **Flash:** when your target, or a monster your party has claimed, starts readying a TP move that is a blue spell you don't know, a banner flashes for 4 seconds, a chime plays, and a line goes to the chat log. Starting to ready the move is enough for it to count toward learning.
* **Dia spam:** `//bh dia` keeps your target busy with Dia so it lives long enough to use its TP moves. As soon as it readies the spell you're after, the spam stops and the flash tells you to finish it off. It only casts on a monster that can teach you something new (or the spell you named), that isn't claimed by another party, and that is in range. It waits for the recast and MP, and pauses while you're silenced, asleep, stunned and so on. Dia is white magic, so BLU needs **/WHM or /RDM**; otherwise it tells you once in chat. It turns off when you change zones.
* **Used moves** ("USED!" and "KILL MODE GO") are remembered per monster until it dies, then cleared, so the next spawn starts fresh. They also clear when you change zones.
* Box positions are saved when you unload the addon or log out.

## Learn rule
From BG-Wiki: you can learn a spell once your blue magic skill (natural skill, merits and gear) is at least **skill cap at the spell's level − 31**. You must have BLU as your main job, and you can't learn spells during Call for Help, Campaign battles or Walk of Echoes.
The app's "Extra skill" box lets you test a gear set you plan to swap into before the kill.

## Data
`app/data/spells.json` is built by `app/build_data.py` from Windower's `res/spells.lua` and the BG-Wiki API. To refresh it, use **Update wiki data** in the app, or run `python app/build_data.py`.

## Privacy and source code
All of BluHunter's code is in this repository: the addon (`BluHunter.lua`), the app (`app/bluhunter.pyw`) and its data builder (`app/build_data.py`). `BluHunter.exe` is those two Python files packaged with PyInstaller so you don't need Python installed. If you'd rather not run an exe, run the `.pyw` instead.

**What BluHunter reads and writes:**
* **The addon** saves one file per character in `BluHunter/data/<character>.json`. It holds the character's name, main and sub job, BLU level, blue magic skill and gear bonus, current zone, and learned blue spells. It also saves `data/settings.xml` (box positions and options). Apart from `//bh open` starting the app, the only command it sends to the game is the spell you set for `//bh dia`, and only while that's on.
* **The app** reads those files, `app/data/`, and Windower's `res/spells.lua`. It writes its map cache and preferences (window size, hunt list) to `app/cache/`, or to `%LOCALAPPDATA%\BluHunter\cache` if `app/` isn't writable. **Update wiki data** rewrites the files in `app/data/`.

**What goes over the internet:** only requests to BG-Wiki (`www.bg-wiki.com`), to download a zone map the first time you view it and when you click **Update wiki data**. Nothing about you or your characters is sent anywhere: no accounts, analytics or telemetry. Clicking a wiki or map link opens it in your browser.

**Building the exe yourself:**
```
pip install -r app/requirements-build.txt
pyinstaller app/BluHunter.spec
```
The exe appears in `dist/`. Copy it into `app/`. The spec and the pinned tool versions are the ones used for each release. PyInstaller doesn't produce byte-identical builds, so your exe's checksum won't match the release. Each release lists its files' SHA-256 checksums so you can confirm a download wasn't altered.
