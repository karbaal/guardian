# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared session bus interface for the monitor and native desktop."""

from gi.repository import GLib

from .identity import APPLICATION_ID

MONITOR_BUS = f"{APPLICATION_ID}.Monitor"
MONITOR_UNIT = "karbaal-guardian-monitor.service"
MONITOR_PATH = "/" + MONITOR_BUS.replace(".", "/")
NOTIFICATIONS = "org.freedesktop.Notifications"
INTERFACE_XML = f"""
<node>
  <interface name="{MONITOR_BUS}">
    <method name="GetStatus"><arg type="a{{sv}}" direction="out"/></method>
    <method name="Respond">
      <arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="in"/>
    </method>
    <signal name="Changed"><arg type="a{{sv}}"/></signal>
  </interface>
</node>
"""


def variants(values):
    types = {str: "s", bool: "b", int: "i", float: "d"}
    return {key: GLib.Variant(types[type(value)], value) for key, value in values.items()}
