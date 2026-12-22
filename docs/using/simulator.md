# Simulator

The simulator runs the panel's firmware on the PC and shows the panel in the browser: click its keys, turn
its knobs with the mouse wheel. On Windows the buttons go to two virtual joysticks, which MobiFlight reads
like the panel's two joysticks, with the same button numbers. Use it to fly with the panel's controls before
the hardware exists, to get used to SHIFT, UNIT and the knob modes ([Controls](controls.md)), and to try
bindings in MobiFlight. The firmware is the same as on the board, not a copy of its logic: what the simulator
sends is what the panel will send.

To only try the controls, nothing needs installing: the [3D view](https://saschagrunert.de/avionics-panel/)
plays the panel in the browser too ([In the browser alone](#in-the-browser-alone)).

## Windows

The simulator is one zip with everything it needs, Python included. The virtual joysticks come from
[vJoy](https://github.com/BrunnerInnovation/vJoy), a signed driver that is installed separately.

1. Install vJoy 2.2.2.0: `vJoySetup_v2.2.2.0_Win10_Win11.exe` from its
   [release page](https://github.com/BrunnerInnovation/vJoy/releases/tag/v2.2.2.0). It is the build signed for
   Windows 10 and 11; older vJoy builds often fail to install there.
2. Download [avionics-panel-sim-windows.zip][sim-zip], built from the commit on main that the
   [release][sim-release]'s tag marks. Right-click it, Properties, tick Unblock, OK, or Windows warns before
   each batch file. Then right-click it, Extract All. The files are in the `avionics-panel-sim` folder inside
   the extracted one.
3. Right-click `vjoy-setup.bat` in that folder, Run as administrator. It sets up vJoy devices 1 and 2 with 128
   and 64 buttons and no axes, and replaces whatever these two devices were before. It also removes vJoy's
   force feedback registration, which all vJoy devices share: if another vJoy device uses force feedback, set
   it up again afterwards. Once is enough.
4. Double-click `start.bat`. A command window opens, then the panel opens in the default browser
   (`http://127.0.0.1:8000/?sim`). Keep the command window open while you fly: closing it ends the
   simulator, closing the browser tab does not. If something is wrong, the window says what and stays open.
5. In MobiFlight, bind the buttons of the two "vJoy Device" joysticks as for the panel: the button numbers
   are in [BUTTONS.md](../../firmware/BUTTONS.md), how to map them in [Mapping](mapping.md); or generate the
   profile of your family with the folder's `profile.bat` and `--from` ([Mapping](mapping.md#generated-profiles)).
   If MobiFlight lists no vJoy Device, turn on joystick support and tick both under Extras, Settings,
   Peripherals.

To try the page before vJoy is installed, open a command prompt in the `avionics-panel-sim` folder (type
`cmd` in Explorer's address bar, Enter) and run `python\python.exe -m sim.page --open`. MobiFlight then sees
no joysticks.

[The page](#the-page) says how to play the panel in the browser.

## The page

The page shows the panel from above and keeps the view still. The mouse pointer turns into a hand over
everything that can be operated:

- Keys: press with the mouse or a finger; a key stays pressed as long as you hold it.
- Knobs: the pointer's distance from the knob's middle picks the inner knob or the outer ring round it. The
  mouse wheel turns that ring, one detent per notch, so a fast spin is a fast turn, and the left mouse button
  pushes the knob as long as it is down. On a touch screen, a finger moved round the knob turns the ring it
  touched, one detent per 12 degrees as on the panel. A finger that stays still on the knob, on its outer ring
  or close round it pushes the knob: a quick tap for a moment, and a finger that stays longer than 1 s for as
  long as it stays, so a held push works by touch too: the FREQ push for COM takes a finger of about 2 s. A
  finger that moves round the knob, even by a fraction of a detent, never pushes it, and one that holds the
  push turns the ring if it then moves round the knob, as a push and turn on the panel.
- RANGE turns and pushes like the other knobs; holding one of the four arrows round it tilts it that way.
- A key or push clicks as it goes down and as it comes up, and a knob ticks at each detent. "sound on" beside
  the lines at the bottom left turns the sounds off and on again; the browser remembers it. The browser plays
  them from the first click, or the first finger lifted off a key or knob; until then the page is silent.
  After two minutes without a sound the page lets go of the audio, to save a tablet's battery, and takes it
  again with the next. An iPhone or iPad with its silent switch on plays none.
- The SHIFT, UNIT and FREQ lights follow the firmware, the FREQ light's ADF blink and its short counts of the
  FREQ mode and the squawk digit included ([Controls](controls.md)). The lines at the bottom left say the same
  in words (the unit and the FREQ mode, not the counts) and show the buttons each joystick reports, J1 and J2,
  by their [BUTTONS.md](../../firmware/BUTTONS.md) names; a button that went off stays there dimmed for a
  second. With a [legend](#legend), one more line says what the button pressed last does. The last line,
  dimmed, names the build: the date and short hash of the commit the zip was built from, as in
  `firmware\version.py` in its folder, which the release names too. Run from a git checkout, the page has no
  such line (git log names the commit there). In a low window, as a phone turned sideways, they are one line
  across the bottom. A firmware error shows its message; when the program stops, the page says it is
  disconnected and reconnects once it runs again. If the program then serves another version of the page, as a
  newer zip can, the page reloads.

The page is played with a mouse or a touch screen only: the keyboard does not operate it, and a screen reader
does not announce the lines at the bottom left.

Clicking the page takes the keyboard focus from the sim, so run the sim in a window or borderless, not in
exclusive full screen.

For a tablet or a phone in landscape beside the sim, serve the page to the network. On Windows,
close the `start.bat` window, open a command prompt in the folder (type `cmd` in Explorer's address bar,
Enter) and run `start.bat --host 0.0.0.0`; on Linux, add `--host 0.0.0.0` to the command in [Linux](#linux).
Open the address it prints on the tablet, by its IP address, not a host name. If that is 127.0.0.1 or a VPN
address, use the computer's Wi-Fi address with the same port instead. Anyone on that network can then press the
panel's keys. A page that goes, also one that drops off the network, lets go of what it holds within a few
seconds.

On Windows the firewall lets the tablet in only once it allows the simulator's Python. Whatever was chosen
when Windows asked about Python, right-click `firewall.bat` in the folder and choose Run as administrator,
once: it removes the rules Windows made for that `python.exe` (Cancel there blocks it), allows it on private
networks only, for devices on the PC's own subnet (a tablet on the same Wi-Fi, not one over a VPN), and lists
the PC's networks with their category. If the network says Public and is your own, open it in Settings,
Network & internet, and choose Private network; a DomainAuthenticated one, a company's, stays closed. Run it
again after moving the folder. To take the rule out again, in a command prompt run as administrator:
`netsh advfirewall firewall delete rule name="Avionics Panel simulator"`.

### Legend

`--family` with the name of a [generated profile](mapping.md#generated-profiles) (`g1000`, `g3x`, `gns`,
`gtn`, `black-square-bonanza`, `cows-da40` or `carenado-c182t`, as for `python -m mobiflight`) adds a line at
the bottom left that says what the button pressed last does in that profile, as "HDG_SYNC: HEADING_BUG_SET" (a
button of joystick 2 with "(J2)"): the events and variables it sets as MobiFlight's list names them, or
"nothing" and why for a button the profile leaves unmapped ([Mapping](mapping.md#generated-profiles)). It
stays until the next button goes down; a long one ends in an ellipsis, and in a low window, where the lines
are one, it is cut to 48 characters. On Windows, close the `start.bat` window, open a command prompt in the
folder and run `start.bat --family g1000`; on Linux, add `--family g1000` to the command in [Linux](#linux).
Without `--family` the page shows no legend. The legend is for the joysticks only: the [keyboard
mode](#keyboard-mode) shows shortcuts, not joystick buttons, and refuses `--family`.

### In the browser alone

"Play the panel" at the top of the [3D view](https://saschagrunert.de/avionics-panel/) (or `?play` after its
address) opens the same page without the simulator: the browser runs the firmware's own `panel.py` and
`buttonmap.py` itself, in [MicroPython](https://micropython.org/) compiled to WebAssembly, which comes with the
page (about 0.5 MB, loaded only then). It is played as [the page](#the-page) says, and the lights and the
lines at the bottom left follow the firmware the same way; their last line names the commit the view was
published from. What differs:

- Nothing leaves the browser: no vJoy, MobiFlight, uhid or keystrokes, so it is for getting to know the
  controls, not for flying. There is no [legend](#legend) and no [keyboard mode](#keyboard-mode).
- It runs `panel.py`, the panel's logic, but not `code.py`, the loop round it on the board: a small bridge,
  `viewer/play.py`, does what that loop does (a pass every 3 ms that hands the panel the keys and knobs, ticks
  it and reads the lights and both joysticks' buttons), and the tests check it against `code.py` on the
  simulator. The key scans and USB of the board are not modelled: keys and knobs that change in the same
  millisecond go to the panel in the order they came, where the board's scan takes SHIFT first and the keys
  before the FREQ push.
- A firmware error starts the panel again at once, with the message at the top, where the board waits 2 s.
  If the new panel fails too, the page says that the panel stopped; switching to another tab and back, or
  reloading the page, starts it anew.
- While the page is hidden the panel stops, and it goes on where it was when the page shows again.

The page served from a copy of the repository plays the same way, opened as `viewer/?play` from any static
server started in the repository's folder (`python3 -m http.server`, then
`http://localhost:8000/viewer/?play`): at an address that ends in `/viewer/` the page takes the firmware's
files from `firmware/` beside `viewer/`. `python3 -m sim.page` sends `?play` to its own panel page.

## What MobiFlight shows

- Two joysticks named "vJoy Device", without axes: device 1 has 128 buttons, device 2 has 64. Tell them apart
  by their button count, or with MobiFlight's input scan: a plain AP press comes from device 1.
- The button numbers are the panel's, as [BUTTONS.md](../../firmware/BUTTONS.md) lists them: AP is button 1
  of device 1 here too. vJoy's JoyMonitor shows them as well; Windows' game controller settings (`joy.cpl`)
  show only the first 32 buttons of each.
- MSFS sees the two joysticks too. Leave their bindings in the sim's controls settings empty, or its own
  bindings act on the same buttons.
- One program at a time can feed a vJoy device. A MobiFlight profile with vJoy outputs takes them from the
  simulator (or the simulator from it): use other vJoy devices for those.

## From the simulator to the panel

MobiFlight keys each joystick by its DirectInput instance GUID (the ID Windows gives each game controller),
not by its name or buttons, so bindings made on the vJoy devices do not attach to the panel. When the panel
is plugged in, MobiFlight lists the vJoy devices of the profile as missing: bind them to the panel's devices
under Extras, Controller Bindings, vJoy device 1 (128 buttons) to one and device 2 to the other. Both of the
panel's devices are named "Avionics Panel", and the dialog does not show which is device 1, so check with the
heading bug before you save the profile ([Mapping](mapping.md#generated-profiles), step 4): if it does not
move, open the profile again without saving and bind them the other way. Every binding keeps its button
number, so nothing else changes.

## Linux

MobiFlight and MSFS do not run on Linux, but the simulator does, from a copy of this repository with Python
3.10 or newer:

```sh
python3 -m sim.page --open   # the panel in the browser, http://127.0.0.1:8000/?sim
sudo python3 -m sim.page --uhid
```

With `--uhid` the reports also go to a HID device that Linux sees with the panel's own report descriptor, name
and USB IDs, so programs that read joysticks see the panel's two joysticks. It needs write access to
`/dev/uhid` (root, or a udev rule).
[The simulator in real time](../architecture/firmware.md#the-simulator-in-real-time) has the details, and
[Mapping](mapping.md#linux) what Linux makes of the two joysticks.

## Keyboard mode

`--keyboard` runs the panel in its [keyboard mode](keyboard.md), for example to bind and try its shortcuts in
the sim before the panel exists: the lights take turns at the start, and the lines at the bottom left show the
function whose shortcut is down, with the shortcut. Its keystrokes reach the sim this way:

- Windows: `--sendinput` types them into the window in front, as a keyboard would. Clicking the page brings
  the browser to the front instead, so play the page from a tablet beside the PC ([The page](#the-page)):
  close the `start.bat` window, open a command prompt in the folder and run
  `python\python.exe -m sim.page --keyboard --sendinput --host 0.0.0.0`, open the address it prints on the
  tablet, and bring the sim to the front. When the command prompt's window closes, the keystrokes stop and the
  keys held are let go. Windows takes no keystrokes while a UAC prompt or the lock screen is up: the command
  prompt says so once, and the panel's next keys arrive when Windows takes them again. A sim that runs as
  administrator takes no keystrokes from a program that does not, and Windows says nothing about it: then
  run the command prompt as administrator too. Bindings made this way are the keyboard's, so they should work
  with the panel later, unlike vJoy's.
- Linux: `sudo python3 -m sim.page --keyboard --uhid` makes a keyboard with the panel's descriptor, name and
  USB IDs, which the desktop takes like any keyboard, in the window in front. The desktop can act on some of
  the shortcuts itself, window shortcuts with Alt and an F-key for example.

vJoy takes only the joysticks: `--vjoy` refuses the keyboard mode, and `--sendinput` the joysticks. The
[legend](#legend) is for the joysticks only: `--keyboard` refuses `--family`.

## Limits

- On Windows the joysticks are vJoy's, not the panel's: their name is "vJoy Device", their USB IDs and GUIDs
  are vJoy's, and the panel's [device name](mapping.md#device-name) and
  [update mode](mapping.md#update-mode-and-guids) do not come up. Only `--uhid` on Linux shows the panel's
  name and IDs, and nothing shows its USB layer.
- The firmware is the panel's, but the PC runs it on stand-ins for the hardware, so its timing is modelled: a
  key scan every 19.5 ms and a USB report every 8 ms, as on the board, and a loop pass of 3 ms; the board's
  own pass time is measured on the board ([Loop pass time](../architecture/firmware.md#loop-pass-time)). The
  PC's own load can delay a step slightly.
- A mouse is not the panel: the feel of the keys and knobs, their reach and the legends' legibility are for
  the real panel to show.

[sim-zip]: https://github.com/saschagrunert/avionics-panel/releases/download/rolling/avionics-panel-sim-windows.zip
[sim-release]: https://github.com/saschagrunert/avionics-panel/releases/tag/rolling
