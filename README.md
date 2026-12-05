# BluHunter

*By Taink from Asura*

A Windower addon and a desktop companion app for hunting Blue Magic.

* The **addon** (`BluHunter.lua`) reads which blue magic spells you have learned, your blue magic skill, the skill+ on your equipped gear, and your current zone. It writes them to `data/<Character>.json` whenever they change.
* The **app** (`app/bluhunter.pyw`) runs in its own window. Pick a spell and it shows:
  * where to hunt it: monster, level, zone, and spawn conditions;
  * the zone map from BG-Wiki, cached locally after the first view;
  * whether you can learn it now with your actual skill, and how short you are if not.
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

To rebuild the exe after editing the code:
`pyinstaller --onefile --windowed --name BluHunter --icon app/bluhunter.ico --add-data "app/bluhunter.ico;." --paths app --hidden-import build_data app/bluhunter.pyw`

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

## In-game alerts
* **Mob notice:** on BLU main, as soon as you target a monster (on other jobs, while you're engaged), a box lists the spells your target can teach you that you haven't learned. Green spells you can learn now; red spells need more skill, and the box says how much.
* **Flash:** when your target, or a monster your party has claimed, starts readying a TP move that is a blue spell you don't know, a banner flashes for 4 seconds, a chime plays, and a line goes to the chat log. Starting to ready the move is enough for it to count toward learning.
* Box positions are saved when you unload the addon or log out.

## Learn rule
From BG-Wiki: you can learn a spell once your blue magic skill (natural skill, merits and gear) is at least **skill cap at the spell's level − 31**. You must have BLU as your main job, and you can't learn spells during Call for Help, Campaign battles or Walk of Echoes.
The app's "Extra skill" box lets you test a gear set you plan to swap into before the kill.

## Data
`app/data/spells.json` is built by `app/build_data.py` from Windower's `res/spells.lua` and the BG-Wiki API. To refresh it, use **Update wiki data** in the app, or run `python app/build_data.py`.
