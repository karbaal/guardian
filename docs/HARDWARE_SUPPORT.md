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
The Fedora package enables live Pause and Resume only when the driver exposes
both `auto` and `inhibit-charge`. Temporary full charging uses a separate
end-limit control and requires a verified restoration target. The Linux ABI
uses percentages, and some drivers round to supported hardware values.
Guardian verifies the observed setting and reports effective ranges or steps
as unknown when the driver does not expose them. A later change may come from
the driver, firmware, or another manager. Guardian reports the observed drift
and offers an explicit Reapply operation.

- [Linux power supply sysfs ABI](https://github.com/torvalds/linux/blob/master/Documentation/ABI/testing/sysfs-class-power)
- [UPower Device API](https://upower.freedesktop.org/docs/Device.html)

### Threshold-based interruption investigation

An end threshold controls charging relative to battery percentage. Unlike
native inhibit, it can allow charging again if the battery falls far enough.
The [upstream ASUS WMI driver](https://github.com/torvalds/linux/blob/master/drivers/platform/x86/asus-wmi.c)
caches the accepted request in `charge_end_threshold`. Its sysfs readback
cannot independently establish the effective firmware cutoff, rounding or
restart point. No start threshold is exposed here. A high-to-low step above
the limit tests interruption. Raising it again tests resumption. Neither
measures hysteresis at an unchanged limit.

For a supervised test, verify a single battery, online AC, rising energy,
active charging and agreement between the saved profile and driver. Use only
previously demonstrated limits. Record the original setting before requesting
one lower threshold through the installed service. Leave time for telemetry
to settle. Check AC, status and stored energy together. Restore once through
the same service and check both the driver and renewed energy gain. Leave
profile preferences untouched. Do not chase falling capacity with new writes.

**Release conditions for a separate temporary threshold control**

- Verify the effective cutoff and restart behavior on natural charge cycles.
  Require adequate margin above a demonstrated limit. Decline the operation
  if no verified lower limit exists.
- Journal the original and temporary values, device, boot, owner and deadline
  before changing anything. The current temporary full-charge record only
  permits an end target of 100% and cannot represent this operation.
- On Resume, expiry or unplug, restore once if ownership and the temporary
  value still match. Preserve the restoration request through reconnect and
  service restart. Never reapply the lower threshold on reconnect.
- After reboot, ambiguous identity, unexpected readback or a failed restore,
  retain visible recovery state. Require revalidation and explicit authorization
  before recovery. Never overwrite another controller's change. Verify these
  paths independently before offering this control.

## Hibernation on Fedora

Kernel sleep state `disk` indicates a kernel interface. Usable hibernation
also requires an eligible disk-backed swap target, room for the image, and an
early boot resume path. RAM-backed zram can coexist with persistent swap.
Its presence alone cannot store an image across power-off.

For a swap partition, confirm stable device identification and that the
initramfs can reach it. A swapfile requires the backing device and resume
offset. On Btrfs, validate the swapfile’s extent restrictions and obtain the
offset with Btrfs tooling. On UEFI systems, systemd can pass the location via
`HibernateLocation` when the installed boot and resume stack supports it.
Secure Boot and kernel lockdown can restrict hibernation. Check how a saved
image is protected, including encrypted storage availability during early
boot. Firmware, drivers, memory pressure, and inhibitors can still prevent a
successful round trip.

[Linux hibernation](https://docs.kernel.org/power/swsusp.html),
[Fedora zram notes](https://fedoraproject.org/wiki/Changes/SwapOnZRAM),
[Btrfs swapfile requirements](https://btrfs.readthedocs.io/en/latest/Swapfile.html),
[systemd resume generator](https://www.freedesktop.org/software/systemd/man/latest/systemd-hibernate-resume-generator.html),
[logind authorization and inhibitors](https://www.freedesktop.org/software/systemd/man/latest/org.freedesktop.login1.html).

Keep host diagnostics private. An approved real hibernate-and-resume round
trip is the acceptance test for a new hardware configuration. Obtain that
approval immediately before running the test.

## Current verification matrix

| Capability | end-threshold test laptop on Fedora 45 |
|---|---|
| End threshold | Verified write and kernel readback through Guardian |
| Charging response on AC | With charge above 80%, raising the end limit from 60% to 100% resumed charging and stored energy increased. Lowering it to 80% stopped charging. Energy stayed flat during separate 15-second samples at 80% and after restoring 60%. |
| Start threshold | Unsupported by the observed driver interface |
| Manual pause and resume | Unsupported by the observed driver interface |
| Temporary full charge and restoration | Supported end-limit interface. Round trip verified on synthetic devices. The live request from a remote GNOME session was denied by Polkit before a write |
| UPower and udev defaults | Different configured values. UPower threshold activation is disabled and the active kernel end limit is reported separately |
| Threshold across charger reconnect | The kernel retained the 60% end limit. Above the limit it reported discharging initially and then not charging |
| Threshold across sleep and reboot | Unknown. The charger reconnect and RPM upgrade were verified within one boot |
| Hibernation and resume | Unavailable in the existing configuration. Logind reports unavailable, persistent swap is absent, and the running kernel's initramfs lacks resume support |
