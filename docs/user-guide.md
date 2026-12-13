# Using Refine

Refine gives each of your games its own graphics settings: sharpening, anti-aliasing,
colour, texture filtering and frame pacing. It never touches the graphics driver or the
game's files. It only adds itself to a game's launch options in Steam, and puts them back
the way they were when you turn the game off. This guide goes through it page by page.

On a computer set up with [Respec](https://nulls0x0.github.io/respec/), Refine is
already installed. Respec's **Respec update** page keeps it up to date. Anywhere else,
see [Installing](../README.md#installing).

**Contents**

1. [Opening Refine](#1-opening-refine)
2. [Turning a game on](#2-turning-a-game-on)
3. [The first launch](#3-the-first-launch)
4. [Choosing settings](#4-choosing-settings)
5. [What each setting does](#5-what-each-setting-does)
6. [Checking the result](#6-checking-the-result)
7. [When Steam is open](#7-when-steam-is-open)
8. [In Big Picture](#8-in-big-picture)
9. [Games from Epic's launcher](#9-games-from-epics-launcher)
10. [When something goes wrong](#10-when-something-goes-wrong)
11. [Editing the settings files by hand](#11-editing-the-settings-files-by-hand)
12. [From a terminal](#12-from-a-terminal)

The screenshots were taken in Respec's test computer, a virtual machine, in Respec Dark.
Its Steam library is a stand-in: the games are listed without their files. **vkcube**, a
small Vulkan demo added to Steam as a non-Steam game, plays a game that has been
launched, so its launches, reports and effects are real.

## 1. Opening Refine

Open the Start menu, type `Refine`, and press **Enter** (or click **Refine**). Refine
runs as you and only changes your own files, so it doesn't ask for a password.

Its pages are down the left:

- **Steam games** and **Epic games**: your games, to turn on and off and open.
- **Steam defaults** and **Epic defaults**: the settings every game from that launcher
  uses, unless the game has its own.
- **About**: Refine's version, licence and source.

Refine opens on **Steam games**:

![Refine's Steam games: six games, each with a checkbox and the status off](screenshots/guide/01-games.png)

The line above the list names your Steam account and the two keys that matter here:
**Space** turns the selected game on or off, and **Enter** opens its settings. To find a
game in a long list, press **/** and type part of its name. **Escape** clears the filter.

## 2. Turning a game on

Tick a game's box, or select it and press **Space**. Refine adds its launcher in front
of the game's launch options in Steam (`/opt/refine/refine-run %command%`) and changes
nothing else. The game's own options stay as they are, after it.

If a game's launch options already set something Refine manages, such as vkBasalt's
variables, Refine asks first:

![Turn on Hades? Hades's launch options set ENABLE_VKBASALT, VKBASALT_CONFIG_FILE. While Refine applies settings for that layer, its own values replace these at launch, and the launch report says so. Your launch options stay as they are, so turning the game off in Refine brings your own setup back. Turn on, Cancel](screenshots/guide/02-turn-on-question.png)

**Turn on** keeps your options in place and lets Refine's values take over at launch.
Turning the game off later brings your own setup back.

Turning a game off takes Refine's launcher out again. The launch options go back exactly
as Refine found them.

Refine can change launch options only while Steam is closed. If Steam is open, the change
waits: see [When Steam is open](#7-when-steam-is-open).

## 3. The first launch

A game that's just been turned on says **launch once to detect**:

![Deep Rock Galactic, Hades and vkcube ticked, each with an amber mark and launch once to detect](screenshots/guide/03-launch-once.png)

Each setting works through one graphics layer, and each layer handles certain graphics
APIs (the "language" a game draws with: Direct3D 8 to 12, Vulkan or OpenGL). Many games
load several APIs' files just to see what's there, so Refine doesn't guess. On the first
launch it watches which API the game really uses. That launch runs without Refine's
settings.

Launch the game from Steam as usual, play for a moment, and quit. The list then says what
was found:

![vkcube: detected Vulkan: settings apply from the next launch](screenshots/guide/05-detected.png)

From the next launch on, Refine applies your settings. You can launch from the desktop or
from Big Picture.

**Compare in the game.** Press **Home** to turn Refine's effects off and on while you
play. Here vkcube runs with a warm colour grade and more vibrance; Home turns them off
(left) and on (right):

![vkcube with Refine's effects off, a grey cube on a grey background, and on, the same cube warmer and browner](screenshots/guide/08-effects-off-on.png)

Home works for the effects: sharpening, anti-aliasing and colour. If a game uses Home
for something, pick another key under **Effects on/off key**.

## 4. Choosing settings

### Your defaults

**Steam defaults** holds the settings every Steam game uses, unless the game has its own
value. Set what you like for most games here, once.

![Your Steam defaults: Texture filtering, Frame pacing, Sharpening set to CAS with set beside it, and the help for Sharpening on the right](screenshots/guide/04-steam-defaults.png)

- Each change is saved at once. It applies from the game's next launch.
- The right side explains the setting you're on: what it does, what values to try, what
  it costs, Refine's default, and which games it works for.
- **set** marks a value you've chosen. The arrow beside it (or **U**) goes back to
  Refine's default.
- Greyed rows only matter when a choice above them is made. For example, **CAS strength**
  is used when **Sharpening** is **CAS**.

**Epic defaults** does the same for games from Epic's launcher.

### A game's own settings

On the game list, select a game and press **Enter**, or click **Settings**. The page
starts with what Refine knows about the game:

![vkcube's settings: Detected Vulkan, settings apply from the next launch. APIs: Vulkan, detected. Last launch: desktop, detected its APIs. Texture filtering and frame pacing greyed, and the help explains: Greyed: Vulkan: this setting is for Direct3D 8, 9, 10, 11](screenshots/guide/06-game-settings.png)

- Its status, the APIs it uses, and how its last launch went.
- Settings that can't reach this game are greyed, and the help says why. Here vkcube
  draws with Vulkan, so the texture filtering and frame pacing settings, which work
  through DXVK for Direct3D 8 to 11, can't apply.

Change a setting here and it's the game's own value, marked **own**. Every other setting
still follows your defaults:

![vkcube's Colour settings: Vibrance 0.50 and Colour grade Warm, each marked own, and the help: This game's own value. Press U to use the default instead](screenshots/guide/07-own-values.png)

The arrow beside an **own** value, or **U**, puts the game back on your default. The
buttons along the top are **Back** (or **Escape**), **APIs** (**P**), **Reports**
(**R**) and **Allowances** (**L**), described in [Checking the result](#6-checking-the-result).

## 5. What each setting does

The help beside each setting says the same in more detail. **Where** says which games a
setting can reach:

- **Proton**: every game run with Proton, and native Linux games that use Vulkan
  (through vkBasalt).
- **D3D 8–11**: Windows games using Direct3D 8 to 11 (through DXVK).
- **D3D 12**: Windows games using Direct3D 12 (through vkd3d-proton).

### Texture filtering

| Setting | What it does | Try | Where |
| --- | --- | --- | --- |
| Anisotropic filtering | Keeps textures seen at an angle, like floors and roads, sharp instead of blurred | 16x: sharp to the horizon, almost free | D3D 8–11 |
| Texture LOD bias | Shifts which detail level textures use: negative is sharper, positive softer | −0.5 to −1.0 for crisper textures; below −1.5 shimmers | D3D 8–11 |
| Clamp negative LOD bias | Stops the game itself from picking sharper-than-normal textures, a cause of shimmer | On, if textures shimmer | D3D 8–11 |

### Frame pacing

| Setting | What it does | Try | Where |
| --- | --- | --- | --- |
| Frame cap | Limits the frames drawn each second | The display's refresh rate: smooth, nothing wasted. **A number**, such as 60: quieter and cooler | D3D 8–12 |
| VSync | Waits for the display before each frame, so the picture never tears | On: no tearing, a little more lag. Off: lowest lag | D3D 8–12 |
| Low latency | How many frames may wait to be shown | One frame queued: the picture follows your input sooner | D3D 8–12 |

### Sharpening

| Setting | What it does | Try | Where |
| --- | --- | --- | --- |
| Sharpening | Brings back detail that the game's anti-aliasing or upscaling softens | CAS: clean and even. DLS: a little stronger, with a denoise control | Proton |
| CAS strength | How strongly CAS sharpens | 0.3: subtle, removes the soft look of TAA. 0.8 and up: crisp, may add halos | Proton |
| DLS strength, DLS denoise | How strongly DLS sharpens, and how much grain it leaves alone | vkBasalt's defaults, 0.5 and 0.17, to start | Proton |

### Anti-aliasing

| Setting | What it does | Try | Where |
| --- | --- | --- | --- |
| Anti-aliasing | Smooths jagged edges, for games with poor or no anti-aliasing of their own | FXAA: soft, catches everything. SMAA: sharper edges, misses some | Proton |
| FXAA sub-pixel smoothing | How much FXAA smooths detail smaller than a pixel | 0.25: sharper. 1.0: softest | Proton |
| SMAA edge detection, threshold, search steps | How SMAA finds and follows edges | The defaults suit most games | Proton |

### Colour

| Setting | What it does | Try | Where |
| --- | --- | --- | --- |
| Vibrance | Strengthens dull colours more than bright ones, so skin tones stay natural | 0.15–0.3: livelier | Proton |
| Contrast curve | Deepens shadows and brightens highlights without clipping them | 0.2–0.4: punchier | Proton |
| Lift, Gamma, Gain | Brighten or darken the shadows, midtones and highlights | 0.9 or 1.1: a gentle shift | Proton |
| Colour grade | A ready-made look: Warm, Cool, High contrast, Faded or Vivid | Whichever suits the game | Proton |

### Effects

| Setting | What it does |
| --- | --- |
| Effects on/off key | The key that turns sharpening, anti-aliasing and colour off and on in the game: Home, End, F10, F12 or Scroll Lock |

**Where to start:**
- For a game that looks soft (most modern games, with TAA): CAS at 0.3 to 0.5.
- For an older game with jagged edges: SMAA, and anisotropic filtering at 16x.
- For smooth play with less heat: a frame cap at the display's refresh rate.

Then compare with **Home**.

## 6. Checking the result

### The marks on the list

After each launch, the list says how it went:

![vkcube: a green tick and applied](screenshots/guide/09-applied.png)

| Mark | Means |
| --- | --- |
| Green tick, **applied** | Everything that can reach the game was applied. |
| Amber **!** | Something was skipped, or there's something to do, such as **launch once to detect**. The text says what. |
| Red **!** | Refine couldn't apply its settings to the last launch, or its launcher was taken out of the game's launch options. The text says why. |
| No mark, **off** | Refine is off for this game. |

### Launch reports (R)

On a game's page, **Reports** (or **R**) shows its last 10 launches:

![vkcube: launch reports. Three launches: applied, applied, detected its APIs. The newest: Proton: none (a native game). APIs: Vulkan. vkBasalt planned: Ubuntu's vkbasalt. Applied (5): sharpen.kind = cas, sharpen.cas = 0.4, colour.vibrance = 0.5, colour.lut = warm, effects.toggle_key = Home](screenshots/guide/10-reports.png)

Each report shows:
- When the game ran, and whether on the desktop or in Big Picture.
- Which Proton it used, and the release of each graphics layer.
- The APIs found, and how they were found.
- Every setting applied, and every setting skipped with the reason.

If something didn't work, the report says why, and it's what to send with a bug report.

### APIs (P)

If Refine detects the wrong API, or a game switches API between launches, set the APIs
by hand with **APIs** (or **P**):

![vkcube: the APIs it uses. Detected: Vulkan. APIs set here replace detection until you go back to it. Settings apply only to the APIs listed. Direct3D 8 to 12, Vulkan (ticked), OpenGL. Use detection, Set by hand, Cancel](screenshots/guide/11-apis.png)

Tick the APIs and choose **Set by hand**. **Use detection** goes back to detecting them.
Settings apply only to the APIs listed.

### Allowances (L)

Each setting has been checked against particular releases of its graphics layer (DXVK,
vkd3d-proton or vkBasalt). When a Proton update brings a release outside those, Refine
skips that layer's settings for the game, and the game turns red. Its page says, for
example, "DXVK isn't a checked release: L to allow it for this game".

A newer release may have renamed or changed an option, so a setting might then do nothing,
or something different. To apply the settings anyway, choose **Allowances** (or **L**) on
the game's page. Refine asks first, and allows that release for that game only. **L**
again stops allowing it. A later Refine update may add the release to the checked ones,
so waiting is also an option.

## 7. When Steam is open

Steam rewrites its own files when it closes, so Refine changes launch options only while
Steam is closed. If Steam is open, turning a game on or off waits, and the list says so:

![Steam is open: turning games on or off waits until it closes. Cyberpunk 2077: Turning off. Steam is open: changes wait until it closes. Apply now](screenshots/guide/12-steam-open.png)

Close Steam (**Steam** → **Exit** in its menu, not just its window), then choose
**Apply now** (or **A**). Waiting changes are also made the next time Refine opens.

Settings themselves don't wait: they're Refine's own files, and they apply at the game's
next launch, whether Steam is open or not.

## 8. In Big Picture

Turned-on games get Refine's settings in Big Picture too, with two exceptions:

- **Sharpening** and **Frame pacing** are skipped. Steam's quick menu (the **…** button)
  and gamescope handle them there.
- Everything else applies: texture filtering, anti-aliasing, colour and the effects key.

The launch report says **Big Picture** for those launches, and lists the skipped settings
with the reason.

## 9. Games from Epic's launcher

Windows games installed with Epic's launcher have their own list (**Epic games**) and
their own defaults (**Epic defaults**), with the same settings as Steam's. They have no
launch options. Instead, Refine adds a small hook to GE-Proton's fixes
(`~/.config/protonfixes/localfixes/default.py`), and removes it when the last Epic game is
turned off. That works while Steam or Epic's launcher is open.

- **Anti-cheats:** Refine warns before turning on a game it knows has one. It can't know
  every anti-cheat. An anti-cheat may not allow vkBasalt's effects, and that could cost
  you your account. Fortnite's Easy Anti-Cheat allowed them when tested. If a game ever
  complains, turn it off in Refine.
- **Frame cap:** if a game has its own limit, set it above Refine's: the lower one wins.
- If no Epic games are found, install one with Epic's launcher, then come back.

## 10. When something goes wrong

**Refine never stops a game from starting.** If anything goes wrong in Refine's launcher,
the game starts as it would without Refine, and turns red in the list with the reason.

**A game is red: "refine-run was removed from the launch options in Steam".** The launch
options were changed in Steam (in the game's **Properties**), and Refine's launcher went
with them. So Refine's settings no longer reach the game:

![Deep Rock Galactic, unticked, with a red mark: refine-run was removed from the launch options in Steam](screenshots/guide/13-refine-run-removed.png)

Press **Space** on it. Refine asks whether to put it back:

![Add refine-run back to Deep Rock Galactic? Refine's launcher was taken out of this game's launch options in Steam, so Refine's settings no longer reach it. Add it back, or leave the game off in Refine. Add it back, Leave it off](screenshots/guide/14-add-it-back.png)

**A setting seems to do nothing.**
- Check the game's last report (**R**): it lists each skipped setting and why.
- Settings apply from the launch after you change them. A game that's still running keeps
  the settings it started with.
- A greyed setting can't reach the game's API: the help says why.

**The effects don't show.**
- Press **Home**: they may be toggled off.
- vkBasalt works on Proton games and native Vulkan games only. A native Linux game that
  uses OpenGL gets no effects.

**A game misbehaves with Refine on.** Turn it off in Refine (Steam closed): its launch
options go back to exactly what they were. Then send its newest report with your bug
report: **R** on its page shows it, and the files are in `~/.local/state/refine/reports/`.

## 11. Editing the settings files by hand

Your settings are plain text files that you can edit:

| File | Holds |
| --- | --- |
| `~/.config/refine/defaults.toml` | Your Steam defaults |
| `~/.config/refine/epic-defaults.toml` | Your Epic defaults |
| `~/.config/refine/games/<id>.toml` | A game's own values, hand-set APIs and allowances |

Refine checks every value it reads. A value it can't accept is shown as **invalid**, with
what's allowed, and skipped at launch until you change it. A name it doesn't know is
listed above the settings:

![Your Steam defaults: The file holds settings Refine doesn't know: sharpen.strength. Press X to remove them. CAS strength marked invalid, and the help: The file holds 1.5, which isn't allowed (0.00 to 1.00, two decimal places). It's ignored until you change it; press U to use the default](screenshots/guide/15-invalid-value.png)

- Change the setting, or press **U** (or the arrow), to replace an invalid value.
- **Remove unknown settings** (or **X**) takes out the names Refine doesn't know, after
  asking:

![Remove settings Refine doesn't know? These names in the file aren't settings Refine knows, so they do nothing: sharpen.strength. Remove, Cancel](screenshots/guide/16-remove-unknown.png)

Refine never rewrites a file it can't read. It says what's wrong instead, and leaves the
file for you to fix.

## 12. From a terminal

Refine is also a terminal app, with the same pages and keys. Run `/opt/refine/refine`:

![Refine in Konsole: the pages on the left, and the Steam games with ! for launch once to detect and a tick for vkcube's applied](screenshots/guide/17-terminal-app.png)

The Start menu opens the terminal app on a computer without the KDE app's packages.

| Key | Where | Does |
| --- | --- | --- |
| Space | Game list | Turn the selected game on or off |
| Enter | Game list | Open the game's settings |
| / | Game list | Filter by name |
| A | Game list | Apply now |
| Escape | Anywhere | Back to the list (and clear its filter) |
| U | Settings | Use the default for the selected setting |
| P | A game's settings | Set its APIs by hand, or go back to detection |
| R | A game's settings | Its launch reports |
| L | A game's settings | Allow a layer's unchecked release for this game, or stop allowing it |
| X | Settings | Remove names Refine doesn't know from the file |
| ← → | A slider | Less, more |
| Ctrl+Q | Anywhere | Quit |

To remove Refine, and for the files it keeps, see the [README](../README.md#removing-refine).
