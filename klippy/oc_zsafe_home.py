# oc_zsafe_home - skip the blind safe_z_home z_hop when the bed was left low
#
# safe_z_home, with Z not homed, assumes Z=0 and lowers the bed by z_hop.
# If the bed is already near the bottom it crashes into the frame.
#
# This module saves the last Z (a one-shot flag file next to printer.cfg)
# ONLY when the motors are released (M84, idle timeout, end/cancel print)
# or Klipper restarts/shuts down, and only if Z was really homed.
# On the next G28 with Z not homed, if the saved Z >= skip_above (default
# position_max - z_hop - margin, e.g. 260-10-10 = 240) it sets Z to the
# saved value marking ONLY Z as homed: safe_z_home then skips the z_hop.
# The flag is deleted after the first successful G28 that homes Z.
# If power_loss_recovery has a print to recover, the module does nothing.
#
# [oc_zsafe_home]
# margin: 10        # mm
# skip_above: 240   # optional, overrides the computed threshold
# file: /path/zsafe_last_z.json   # optional

import os
import json
import logging


class ZSafeHome:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')

        self.z_hop = config.getsection('safe_z_home').getfloat('z_hop', 0.)
        self.zmax = config.getsection('stepper_z').getfloat('position_max')
        self.margin = config.getfloat('margin', 10., minval=0.)
        self.skip_above = config.getfloat(
            'skip_above', self.zmax - self.z_hop - self.margin)
        cfgdir = os.path.dirname(
            self.printer.get_start_args()['config_file'])
        self.path = config.get(
            'file', os.path.join(cfgdir, 'zsafe_last_z.json'))

        self.last_z = self._load()
        self.z_known = False   # Z really homed since last motor off
        self.toolhead = None

        # wrap safe_z_home's G28 (safe_z_home is loaded earlier in config)
        self.prev_G28 = self.gcode.register_command('G28', None)
        if self.prev_G28 is None:
            raise config.error(
                "oc_zsafe_home: G28 not registered, [safe_z_home] missing?")
        self.gcode.register_command('G28', self.cmd_G28)
        self.gcode.register_command(
            'ZSAFE_STATUS', self.cmd_ZSAFE_STATUS,
            desc="Show saved Z flag and skip threshold")
        self.gcode.register_command(
            'ZSAFE_CLEAR', self.cmd_ZSAFE_CLEAR,
            desc="Delete the saved Z flag (next G28 does the normal z_hop)")

        self.printer.register_event_handler('klippy:ready', self._ready)
        self.printer.register_event_handler(
            'stepper_enable:motor_off', self._motor_off)
        self.printer.register_event_handler(
            'klippy:disconnect', self._motor_off)

    # ---- flag file ----
    def _load(self):
        try:
            with open(self.path) as f:
                return float(json.load(f)['z'])
        except Exception:
            return None

    def _save(self, z):
        tmp = self.path + '.tmp'
        try:
            with open(tmp, 'w') as f:
                json.dump({'z': z}, f)
                f.flush()
                os.fsync(f.fileno())
            os.rename(tmp, self.path)
            self.last_z = z
        except Exception:
            logging.exception("oc_zsafe_home: save failed")

    def _clear(self):
        try:
            os.remove(self.path)
        except OSError:
            pass
        self.last_z = None

    # ---- helpers ----
    def _ready(self):
        self.toolhead = self.printer.lookup_object('toolhead')

    def _z_homed(self):
        th = self.printer.lookup_object('toolhead')
        st = th.get_kinematics().get_status(self.reactor.monotonic())
        return 'z' in st['homed_axes']

    def _recovery_pending(self):
        plr = self.printer.lookup_object('power_loss_recovery', None)
        if plr is None:
            return False
        try:
            st = plr.get_status(self.reactor.monotonic())
            return bool(st.get('recovery_available', False))
        except Exception:
            logging.exception("oc_zsafe_home: power_loss_recovery status")
            return True   # unsure: stay out of the way

    def _motor_off(self, *args):
        # M84 / idle timeout / end-cancel print / Klipper restart.
        # Kinematics may already have cleared the homed state, so rely on
        # our own z_known flag.
        try:
            if self.toolhead is not None and self.z_known:
                z = round(self.toolhead.get_position()[2], 2)
                self._save(z)
                logging.info("oc_zsafe_home: motors off, saved Z %.2f", z)
        except Exception:
            logging.exception("oc_zsafe_home: motor off save failed")
        self.z_known = False

    # ---- commands ----
    def cmd_G28(self, gcmd):
        toolhead = self.printer.lookup_object('toolhead')
        faked = False
        if (self.z_hop and self.last_z is not None
                and self.last_z >= self.skip_above
                and not self._z_homed()):
            if self._recovery_pending():
                gcmd.respond_info(
                    "zsafe: power loss recovery pending, not touching Z")
            else:
                pos = toolhead.get_position()
                pos[2] = min(self.last_z, self.zmax)
                toolhead.set_position(pos, homing_axes="z")
                faked = True
                gcmd.respond_info(
                    "zsafe: saved Z %.2f >= %.2f, skipping z_hop %.1f"
                    % (self.last_z, self.skip_above, self.z_hop))

        need = [gcmd.get(a, None) is not None for a in "XYZ"]
        need_z = need[2] or not any(need)
        try:
            self.prev_G28(gcmd)
        except Exception:
            if faked:
                toolhead.get_kinematics().clear_homing_state("z")
            raise
        if need_z:
            # Z really homed: one-shot flag consumed
            self.z_known = True
            if self.last_z is not None:
                self._clear()
        elif faked:
            # G28 X / G28 Y only: Z was not really homed, drop the fake
            toolhead.get_kinematics().clear_homing_state("z")

    def cmd_ZSAFE_STATUS(self, gcmd):
        gcmd.respond_info(
            "zsafe: saved Z=%s  skip_above=%.2f  z_hop=%.1f  file=%s"
            % ("none" if self.last_z is None else "%.2f" % self.last_z,
               self.skip_above, self.z_hop, self.path))

    def cmd_ZSAFE_CLEAR(self, gcmd):
        self._clear()
        gcmd.respond_info("zsafe: saved Z cleared")


def load_config(config):
    return ZSafeHome(config)
