# vrc-autofish

<img src="docs/panel.png" alt="The Fish Bot panel" align="right" width="255">

**An auto-fishing bot for the VRChat world FISH!** (desktop mode).

It watches the VRChat window, casts, hooks the fish when the **"!"** shows up, plays the skillcheck for you, collects the catch and casts again. It can sell your fish on its own and stop after a set number of catches.

On a 4-hour test run it caught **729 fish and lost 1**.

Works on **Windows** and **Linux** (Linux is new, see [Limits](#limits)).

<br clear="right">

## Download

| System | File |
|---|---|
| Windows 10 / 11 | [**Fish-Bot-Windows.zip**](../../releases/latest/download/Fish-Bot-Windows.zip) |
| Linux (Steam + Proton) | [**Fish-Bot-Linux.tar.gz**](../../releases/latest/download/Fish-Bot-Linux.tar.gz) |

All versions are on the [Releases](../../releases) page.

## Before you start

The bot reads the screen, so the game has to look the way it was tuned for.

- **Graphics settings:** set VRChat up like the pictures below (also in the `Must Follow` folder).
- **Rod look (transmog):** default rod, **Midas line**, default bobber.
- **Where:** the pyramid area (**Pyramid, Luxian Dunes**), at the dock edge by the glowing tree. Other spots may not work.
- **Avatar:** one that doesn't block the skillcheck: no hair, hats, props or effects in front of your view.
- **Window:** VRChat in desktop mode, **windowed** (Alt+Enter if it is fullscreen). The bot resizes it to 700 x 620 and docks it under its panel.
- **Not as admin:** start VRChat and Steam normally. VRChat running as admin ignores the bot's input.
- **No OLED:** put VRChat on a normal monitor. The picture stays the same for hours, which can burn in an OLED screen.

<details>
<summary><b>The settings and spot pictures</b></summary>

| | |
|---|---|
| **1. Graphics: Advanced** | <img src="Must%20Follow/1%20Graphics%20-%20Advanced.png" width="420"> |
| **2. Graphics: Quality** | <img src="Must%20Follow/2%20Graphics%20-%20Quality.png" width="420"> |
| **3. Camera and FPS** | <img src="Must%20Follow/3%20Graphics%20-%20Camera%20and%20FPS.png" width="420"> |
| **4. Where to fish** | <img src="Must%20Follow/4%20Where%20to%20fish.jpg" width="420"> |

</details>

## Starting it

### Windows

1. Unzip **Fish-Bot-Windows.zip** anywhere.
2. Double-click **Start Fish Bot.vbs**. If Windows asks "Do you want to open this file?", click **Open**.
   The first time it installs Python 3.13 (if you don't have it) and the bot's packages. This takes a minute.
3. Type your rod's **Attraction rate** into the box on the panel.
4. Stand at the water with your rod in hand, click into VRChat and press **F8**.

### Linux

1. Unpack **Fish-Bot-Linux.tar.gz** anywhere.
2. Open a terminal in the folder and run `./start.sh`.
   The first time it installs the bot's packages. If something is missing (Python 3.10+, Tk, venv, X11 libraries), it prints the command for your distro.
3. Type your rod's **Attraction rate** into the box on the panel.
4. Stand at the water with your rod in hand, click into VRChat and press **F8**.

If your desktop asks whether to allow an app to control your mouse and keyboard, allow it.

## Controls

| Key | |
|---|---|
| **F8** | start / pause |
| **F9** | quit |

VRChat has to stay in front. **Clicking another window pauses the bot**: click back into VRChat and press F8.

## The panel

| | |
|---|---|
| **Caught / Missed** | fish caught and fish that got away |
| **FPS** | how many times a second the bot reads the skillcheck while reeling |
| **No bite** | casts where nothing bit in time (the bot resets the rod and casts again) |
| **No game** | bites where the skillcheck didn't show up |
| **Hold** | how much of the time the mouse is held down while reeling |
| **Stop at 1000 caught** | pauses after that many fish |
| **Auto sell every 900 caught** | opens the backpack and sells your fish, then goes back to fishing |
| **Attraction rate** | your rod's Attraction rate (0-100). It sets how long the bot waits for a bite: 30 s below 20, 20 s from 20 to 49, 12 s from 50 |

The numbers 1000 and 900 can be changed in `config.json` (`max_catches` and `every`), along with the reset limit (`max_resets_in_row`, 0 = off) and the hotkeys.

## If something goes wrong

The panel says what is wrong under the switches.

| The panel says | Do this |
|---|---|
| VRChat window not found | Start VRChat in desktop mode first. |
| VRChat is running as admin... | Close VRChat and Steam, start them normally. |
| Couldn't resize VRChat... | Make VRChat windowed (Alt+Enter), then press F8. |
| F8 / F9 is used by another program | Close the program that uses that key, then reopen Fish Bot. |
| Nothing found 3 times in a row | Check the settings pictures, your rod look and your spot. |
| Rod left lying with its line out | Pick the rod back up, then press F8. |
| Rod reset 15 times in a row, so the bot stopped... | Something keeps going wrong (rod, spot, menu open, game frozen). Look at VRChat, fix it, then press F8. |
| VRChat lost focus | Click into VRChat, then press F8. |

If the bot itself crashes, a message shows the error. Please [open an issue](../../issues) with a screenshot of it and your `logs` folder.

## How it works

- It only **looks at the VRChat window** (screenshots, read with OpenCV colour and shape rules) and **sends normal mouse clicks and key presses**, the same as you would. No mods, no memory reading, nothing injected into the game.
- Each round: cast, wait for the **"!"**, hook, find the skillcheck, then hold and release the mouse to keep the fish inside the bar until the meter fills.
- **Failsafes:** no bite in time resets the rod, a line that never went out gets recast, a missing rod gets summoned again, a round that runs over 90 s is ended, and it pauses as soon as VRChat loses focus.
- **Stops when stuck:** if the rod has to be reset 15 times in a row without a single finished round, the bot stops instead of looping forever.

## Limits

- Tuned for **one rod look** (default rod, Midas line, default bobber) and the **pyramid spot**.
- Tuned on a **100-Expertise rod**. Lower-Expertise rods have smaller bars; the bot allows for that, but they have had less testing.
- Avatars of a very different height can move the rod on screen.
- It can't recover from a VRChat crash, disconnect or world kick (it just stays paused).
- **Linux:** tested on a simulated desktop, not yet with VRChat itself. Works on X11 and Wayland while VRChat runs through XWayland (Proton's default). Not inside gamescope, and not with `PROTON_ENABLE_WAYLAND`. Reports are welcome.

## Running from source

The releases hold the same code as this repo, so a clone works the same way: `Start Fish Bot.vbs` on Windows, `./start.sh` on Linux.

## Disclaimer

**Using a bot may break VRChat's Terms of Service. Use it at your own risk.** A private or invite-only instance keeps it out of other players' way.

This project is not made by or affiliated with VRChat or the creators of FISH!.

## License

[MIT](LICENSE)
