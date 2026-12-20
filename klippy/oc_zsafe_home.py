# oc_zsafe_home - skip the blind safe_z_home z_hop when the bed was left low
#
# safe_z_home, with Z not homed, assumes Z=0 and lowers the bed by z_hop.
# If the bed is already near the bottom it crashes into the frame.
# This module saves the last Z (file next to printer.cfg) and, on G28 with
# Z not homed, if the saved Z >= skip_above (default position_max - z_hop
# - margin, e.g. 260-10-10 = 240) it sets Z to the saved value marking ONLY
# Z as homed: safe_z_home then skips the z_hop and homes X/Y/Z normally.
# Z is saved on every motor off (M84, idle timeout, end/cancel print), on
# Klipper shutdown/restart, and every `interval` s as a blackout backup.
#
# [oc_zsafe_home]
# margin: 10        # mm
# skip_above: 240   # optional, overrides the computed threshold
# interval: 5       # s, save check period
# step_idle: 0.5    # mm, save if Z changed this much while not printing
# step_print: 5     # mm, same while printing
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
        self.interval = config.getfloat('interval', 5., minval=1.)
        self.step_idle = config.getfloat('step_idle', .5, minval=0.)
        self.step_print = config.getfloat('step_print', 5., minval=0.)

        self.last_z = self._load()
        self.z_known = False   # Z homed and position trustworthy
        self.toolhead = None
        self.print_stats = None

        # wrap safe_z_home's G28 (safe_z_home is loaded earlier in config)
        self.prev_G28 = self.gcode.register_command('G28', None)
        if self.prev_G28 is None:
            raise config.error(
                "oc_zsafe_home: G28 not registered, [safe_z_home] missing?")
        self.gcode.register_command('G28', self.cmd_G28)
        self.gcode.register_command(
            'ZSAFE_STATUS', self.cmd_ZSAFE_STATUS,
            desc="Show saved Z and skip threshold")
        self.gcode.register_command(
            'ZSAFE_CLEAR', self.cmd_ZSAFE_CLEAR,
            desc="Forget saved Z (next G28 does the normal z_hop)")

        self.printer.register_event_handler('klippy:ready', self._ready)
        self.printer.register_event_handler(
            'klippy:disconnect', self._final_save)
        self.printer.register_event_handler(
            'stepper_enable:motor_off', self._motor_off)

    # ---- storage ----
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

    # ---- helpers ----
    def _z_homed(self, eventtime):
        th = self.printer.lookup_object('toolhead')
        return 'z' in th.get_kinematics().get_status(eventtime)['homed_axes']

    def _ready(self):
        self.toolhead = self.printer.lookup_object('toolhead')
        self.print_stats = self.printer.lookup_object('print_stats', None)
        self.reactor.register_timer(
            self._tick, self.reactor.monotonic() + self.interval)

    def _tick(self, eventtime):
        try:
            homed = self._z_homed(eventtime)
            if homed:
                self.z_known = True
            if homed:
                z = round(self.toolhead.get_position()[2], 2)
                printing = False
                if self.print_stats is not None:
                    st = self.print_stats.get_status(eventtime)['state']
                    printing = (st == 'printing')
                step = self.step_print if printing else self.step_idle
                if self.last_z is None or abs(z - self.last_z) >= step:
                    self._save(z)
        except Exception:
            logging.exception("oc_zsafe_home: tick failed")
        return eventtime + self.interval

    def _motor_off(self):
        # M84 / idle timeout / any motor off: kinematics may already have
        # cleared the homed state, so rely on our own z_known flag
        try:
            if self.toolhead is not None and self.z_known:
                z = round(self.toolhead.get_position()[2], 2)
                self._save(z)
                logging.info("oc_zsafe_home: motor off, saved Z %.2f", z)
        except Exception:
            logging.exception("oc_zsafe_home: motor off save failed")
        self.z_known = False

    def _final_save(self):
        try:
            if self.toolhead is not None and \
                    self._z_homed(self.reactor.monotonic()):
                z = round(self.toolhead.get_position()[2], 2)
                if self.last_z is None or z != self.last_z:
                    self._save(z)
        except Exception:
            logging.exception("oc_zsafe_home: final save failed")

    # ---- commands ----
    def cmd_G28(self, gcmd):
        toolhead = self.printer.lookup_object('toolhead')
        faked = False
        if (self.z_hop and self.last_z is not None
                and self.last_z >= self.skip_above
                and not self._z_homed(self.reactor.monotonic())):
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
        if faked and not need_z:
            # G28 X / G28 Y only: Z was not really homed, drop the fake
            toolhead.get_kinematics().clear_homing_state("z")
        elif need_z:
            self.z_known = True

    def cmd_ZSAFE_STATUS(self, gcmd):
        gcmd.respond_info(
            "zsafe: saved Z=%s  skip_above=%.2f  z_hop=%.1f  file=%s"
            % ("none" if self.last_z is None else "%.2f" % self.last_z,
               self.skip_above, self.z_hop, self.path))

    def cmd_ZSAFE_CLEAR(self, gcmd):
        try:
            os.remove(self.path)
        except OSError:
            pass
        self.last_z = None
        gcmd.respond_info("zsafe: saved Z cleared")


def load_config(config):
    return ZSafeHome(config)
