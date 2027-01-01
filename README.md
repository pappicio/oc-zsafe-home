# OC Z Safe Home

OpenCreator plugin for the Flashforge Creator 5 / 5 Pro.

> **Disclaimer:** use this plugin at your own risk. The author takes no
> responsibility for any damage to the printer, the bed, the frame or
> anything else caused by using it. Be careful, keep an eye on the printer
> (and a hand near the power switch) the first times you home with it.
>
> This plugin is provided "as is", without warranty of any kind, express or implied. Whoever installs or uses it does so entirely at
> their own risk and under their own full responsibility. To the maximum extent permitted by law, the author accepts no
> liability of any kind for any damage, loss or injury, direct or indirect, to the printer, to prints, to property, to data or
> to people, arising from installing it, using it or not being able to use it. By installing it you accept these terms.

## The problem

`safe_z_home`, when Z is not homed, assumes Z=0 and lowers the bed by
`z_hop` (10 mm). If the bed was left near the bottom (end of a tall print,
cancel, manual move), it crashes into the bottom of the frame.

## What it does

- When the motors are released (M84, idle timeout, end/cancel print) or
  Klipper restarts/shuts down, and only if Z was really homed, it saves the
  last Z to `zsafe_last_z.json` next to `printer.cfg`. Nothing is saved
  at any other time (no periodic save, nothing on pause/resume).
- On the first `G28` with Z not homed, even after a reboot: if the saved Z
  is >= `skip_above` (default `position_max - z_hop - margin`, i.e.
  260 - 10 - 10 = 240) it sets Z to the saved value marking only Z as
  homed, so `safe_z_home` skips the z_hop and homes X, Y, then Z.
  Below the threshold, normal homing.
- The saved Z is a one-shot flag: it is deleted after the first `G28` that
  homes Z. `G28 X` / `G28 Y` alone do not consume it.
- If `power_loss_recovery` has an interrupted print to recover, the plugin
  does nothing: recovery uses its own saved state.
- No power loss handling: after a blackout nothing new was saved, so the
  normal homing (or the print recovery) applies.

## Install

    oc-plugin install https://github.com/pappicio/oc-zsafe-home.git

## Commands

- `ZSAFE_STATUS`: saved Z, threshold, file
- `ZSAFE_CLEAR`: delete the saved Z (next G28 does the normal z_hop)

## Options (`[oc_zsafe_home]`)

| option | default | |
|---|---|---|
| margin | 10 | mm subtracted from position_max - z_hop |
| skip_above | computed | fixed threshold |
| file | next to printer.cfg | saved Z file |

## What it installs or checks

The OpenCreator plugins work together, so installing or updating any of them checks that these are present on both
machines, and installs the missing ones:

| Machine | Plugin | What it is for |
|---|---|---|
| Creator 5 (SoC) | [api-server](https://github.com/pappicio/api-server) | dashboard of the Creator, SoC / tunneled switch, sync with the SBC |
| SBC | [oc-plugin manager for SBC](https://github.com/pappicio/oc-plugin-manager-for-SBC-) | `oc-plugin` on the SBC: installs and starts its plugins |
| SBC | [oc-tunneled-mode-monitor](https://github.com/pappicio/oc-tunneled-mode-monitor) | dashboard of the SBC, SoC / tunneled switch, sync with the Creator |

The two machines find each other with OpenCreator's own link ([oc-plugin link](https://opencreatorcfw.github.io/cfw/rpi-klipper/link/)): mDNS is not needed any more. The plugins opencreator-mdns and oc-tunneled-mdns are removed when all the plugins on both machines are up to date.

- **On the Creator** it asks if an SBC is connected. If yes, it asks IP address (suggested when the two are linked), user `[pi]`,
  SSH port `[22]` and password. Without an SBC, only the Creator side is installed.
- **On the SBC** it asks the IP address of the Creator (suggested when the two are linked), user `[opencreator]`,
  SSH port `[22]` and password.
- What is already there is updated only when its repository has a newer version; its settings stay. The password goes to `ssh` only and is not stored.
- **An update** asks for the other machine only if something is missing there or too old.
- If the other machine is off or the password is wrong, this plugin is installed all the same.
- During a print nothing of this is installed. To run the check later, from the plugin folder: `sh scripts/oc-peer.sh`
- **Uninstalling** removes only this plugin, never the ones in the table.
