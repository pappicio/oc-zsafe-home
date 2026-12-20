# OC Z Safe Home

OpenCreator plugin for the Flashforge Creator 5 / 5 Pro.

> **Disclaimer:** use this plugin at your own risk. The author takes no
> responsibility for any damage to the printer, the bed, the frame or
> anything else caused by using it. Be careful, keep an eye on the printer
> (and a hand near the power switch) the first times you home with it.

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
