# Rosenau Productions Updater

Brings the Rosenau Productions games on a Batocera box to their newest build, straight from the internet.

## Install

On the box press **F1**, open **Applications > xterm** (or connect with SSH), type this line and press Enter:

```
curl -L https://github.com/rosenauproductions/updater/raw/main/install | bash
```

Then start **Rosenau Productions Updater** from **Ports**. The first time it shows a square code: scan it with your phone and follow the page to give the box its key.

## Use

It lists every game, with Install or Update beside each one. Saves and settings stay.

- **A** installs or updates the chosen game
- **X** updates everything on the box that has a newer build, or looks again when there is nothing to update
- **Y** goes back to the build before
- **B** closes

`RosenauUpdater.sh --auto` updates every installed game without a window. The log is `/userdata/system/logs/rosenau-updater.log`.
