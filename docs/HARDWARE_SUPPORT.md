# Hardware support

Guardian reads present system batteries via UPower and the Linux power supply
class. The kernel driver determines which properties are exposed. A missing
threshold file alone leaves support unknown. UPower's supported settings mask
can identify start and end support separately.

## end-threshold test laptop

Read-only Fedora 45 observations found a kernel end threshold of 60%, followed
by 100% in a later observation. No kernel start attribute was exposed. udev
reported a configured 75% start and 80% end through the generic UPower hardware
database. UPower reported those same values, disabled activation, and a mask
indicating end-only support during the later observation. The reason for the
kernel reading change is unknown. The two observations are covered by synthetic
regression fixtures.

Guardian presents the kernel reading, UPower settings and activation, and udev
defaults. A disagreement can be present while UPower thresholds are disabled.
Firmware enforcement remains unknown.

- [Linux power supply class](https://docs.kernel.org/power/power_supply_class.html)
- [UPower Device API](https://upower.freedesktop.org/docs/Device.html)

## Manual charging controls

A read-only check on Fedora 45 found no `charge_behaviour` or start-threshold
attribute on the ASUS battery. The end threshold read 100%, and UPower
reported disabled threshold activation and an end-only capability mask.
Neither interface provided evidence of manual pause/resume on this system.

The Linux ABI distinguishes normal threshold-controlled charging, inhibit
while on AC, and forced discharge. UPower documents a toggle for its
configured thresholds. These interfaces describe different capabilities.
Guardian exposes pause, resume and temporary full charging in simulation.
Live controls remain disabled until a supported write and readback path is
validated and authorized.

- [Linux power supply sysfs ABI](https://github.com/torvalds/linux/blob/master/Documentation/ABI/testing/sysfs-class-power)
- [UPower Device API](https://upower.freedesktop.org/docs/Device.html)
