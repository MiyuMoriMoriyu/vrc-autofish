Fish Bot for Linux (VRChat world "FISH!", desktop mode)

Before you start
- Set up VRChat like the pictures in the "Must Follow" folder: graphics settings (1-3) and where to fish (4).
- Use the default rod look, the Midas line and the default bobber (transmog).
- Fish in the pyramid area (Pyramid, Luxian Dunes). Other spots may not work.
- Use an avatar that doesn't block the skillcheck: no hair, hats, props or effects in front of your view.
- Play VRChat through Steam (Proton) in desktop mode, windowed (Alt+Enter if it is fullscreen).
- X11 and Wayland desktops both work. Don't run VRChat inside gamescope, and leave Proton's Wayland mode (PROTON_ENABLE_WAYLAND) off.
- Put VRChat on a normal (non-OLED) monitor. The picture stays the same for hours, which can burn in an OLED screen.

Starting it
1. Open a terminal in this folder and run:  ./start.sh
   The first time, it installs the bot's packages. This takes a minute.
   If something is missing, it prints the command that installs it.
2. Type your rod's Attraction rate (0-100) into the box on the Fish Bot panel. It decides how long the bot waits for a bite before it resets: 30 s below 20, 20 s from 20 to 49, 12 s from 50.
3. Stand at the water with your rod in hand.
4. Click into VRChat, then F8 = start / pause.  F9 = quit.

If your desktop asks whether to allow an app to control your mouse and keyboard, allow it.
VRChat has to stay in front. Clicking another window pauses the bot.
The bot resizes the VRChat window to 700x620. If something is wrong, the Fish Bot panel says what.

Using a bot may break VRChat's Terms of Service. Use it at your own risk.

Help, updates and source: https://github.com/MiyuMoriMoriyu/vrc-autofish
