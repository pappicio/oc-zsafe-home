# OC Z Safe Home

OpenCreator plugin for the Flashforge Creator 5 / 5 Pro.

`safe_z_home`, when Z is not homed, assumes Z=0 and lowers the bed by `z_hop`
(10 mm). If the bed was left near the bottom (end of a tall print, cancel),
it crashes into the frame.

This plugin saves the last Z (`zsafe_last_z.json` next to `printer.cfg`,
on every motor off (M84, idle timeout, end/cancel), on Klipper shutdown/restart and every 5 s as blackout backup). On `G28` with Z not
homed, if the saved Z is >= `skip_above` (default `position_max - z_hop -
margin`, i.e. 260 - 10 - 10 = 240) it sets Z to the saved value marking only
Z as homed: `safe_z_home` skips the z_hop and homes X, Y, then Z as usual.
Below the threshold the normal homing is used.

## Install

    oc-plugin install https://github.com/pappicio/oc-zsafe-home.git

## Commands

- `ZSAFE_STATUS`: saved Z, threshold, file
- `ZSAFE_CLEAR`: forget the saved Z (next G28 does the normal z_hop)

## Options (`[oc_zsafe_home]`)

| option | default | |
|---|---|---|
| margin | 10 | mm subtracted from position_max - z_hop |
| skip_above | computed | fixed threshold |
| interval | 5 | s between save checks |
| step_idle | 0.5 | mm change to save when not printing |
| step_print | 5 | mm change to save while printing |
| file | next to printer.cfg | saved Z file |
