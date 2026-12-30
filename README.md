# Rosenau Games Installer and Updater

Installs the Rosenau Productions games and keeps them at their newest build, on Batocera, Windows and Mac. The games are private: the first start asks for a key.

## Install

**Windows** (10 or 11, 64-bit): download [RosenauUpdater-Windows.zip](https://github.com/rosenauproductions/updater/raw/downloads/RosenauUpdater-Windows.zip), right-click it, choose **Extract All**, and start **Rosenau Games Installer** in the new folder. If Windows shows a blue warning, choose **More info**, then **Run anyway**.

**Mac** (Apple silicon): open **Terminal**, paste this line and press Enter:

```
curl -L https://github.com/rosenauproductions/updater/raw/main/install-mac | bash
```

It goes into Applications as **Rosenau Games Installer**.

**Batocera**: on the box press **F1**, open **Applications > xterm** (or connect with SSH), type this line and press Enter:

```
curl -L https://github.com/rosenauproductions/updater/raw/main/install | bash
```

On Batocera, then start **Rosenau Games Installer and Updater** from **Ports**. The first time it shows a square code: scan it with your phone and follow the page to give the box its key.

## Use

It lists every game with a screenshot and one line about it, and Install or Update beside each one. Saves and settings stay.
A game that was never on the machine starts with the settings Rosenau Productions uses on its own arcade. Settings that are already there are never touched.

- **A** is yes: it installs, updates or repairs the chosen game, and answers questions
- **Start** (the + button on a Wii U, the Menu button or `P` on a computer) opens a menu for the chosen game:
  - **Check files** reads every file again and finds damaged or missing ones; **Repair** then downloads only those
  - **Go back a build** brings back the build before
  - **Move to Dev / Release**: on Batocera, Release is the system Ports and Dev is the system Dev. The game moves there with its saves, on every machine, and new builds follow it
  - **Uninstall** removes only what can be downloaded again; saves and changed settings stay for the next time
- **RB** (R on a Wii U, `I` or a click on the picture on a computer) opens the page of the chosen game: **About** has a big screenshot, what the game is and for how many players, **Details** what every update brought, newest first. RB, left or right switches between the two, B goes back
- **X** updates everything that has a newer build, or looks again when there is nothing to update
- **Left / right** switches between the tabs: **Release** (good to play), **Dev** (still in the works), and **This computer**, which shows what the computer is made of (processor, graphics, OpenGL, memory, screen, free space) and which games should run well on it, which might be slow and which are not recommended, each with the reason. A game that is not recommended for this computer has a triangle with a **!** next to its name everywhere. A game that has been played here is judged by the speed in its own log; the rest is an estimate. Nothing about the machine is sent anywhere
- **Y** switches what a tab shows: all games (updates first), only the installed ones, or only those that are not installed
- **B** closes

On Windows and Mac you use the mouse, the keyboard or a gamepad, and installed games also get a **Play** button.

**Launcher** (Windows and Mac): the first tab, **Play**, shows the installed games as big pictures, the one played last in front. A, Enter or a second click starts the game; an update can wait. It is there at once, also without internet. While a game runs the window waits behind it and ignores the gamepad; when the game closes, it comes back. It remembers when and how long each game was played, only on this computer.

`RosenauUpdater.sh --auto` updates every installed game without a window. The log is `/userdata/system/logs/rosenau-updater.log`.
