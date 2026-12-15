# SPDX-License-Identifier: GPL-3.0-or-later
"""Selectable, in-memory previews for the Protection page."""

from dataclasses import dataclass
from gettext import gettext as _

from gi.repository import Adw, GObject, Gtk

PROFILE_CSS = """
.guardian-profile-card {
  padding: 10px 12px;
  border: 1px solid transparent;
  border-radius: 12px;
}
.guardian-profile-card check {
  margin-right: 6px;
}
.guardian-profile-card:checked {
  border-color: @accent_color;
}
"""


@dataclass(frozen=True)
class Profile:
    name: str
    description: str
    icon: str
    maximum: int
    warning: int


PROFILES = (
    Profile(_("Desk Mode"), _("Mostly plugged in"), "video-display-symbolic", 60, 20),
    Profile(_("Balanced Mode"), _("Everyday use"), "guardian-laptop-symbolic", 80, 20),
    Profile(_("Travel Mode"), _("More time unplugged"), "guardian-travel-bag-symbolic", 100, 15),
    Profile(_("Custom Mode"), _("Set your own thresholds"), "preferences-system-symbolic", 60, 20),
)


def _threshold_text(maximum: int, warning: int) -> str:
    return _("%(maximum)s%% max · %(warning)s%% warning") % {
        "maximum": maximum,
        "warning": warning,
    }


class ProfilePicker(Adw.PreferencesGroup):
    __gsignals__ = {"profile-changed": (GObject.SignalFlags.RUN_FIRST, None, ())}

    def __init__(self) -> None:
        super().__init__(
            title=_("Protection profiles"),
            description=_("Preview only. Profile selection changes no system settings."),
        )
        self.selected = PROFILES[0]
        self.cards: list[Gtk.CheckButton] = []
        flow = Gtk.FlowBox(
            selection_mode=Gtk.SelectionMode.NONE,
            min_children_per_line=1,
            max_children_per_line=2,
            homogeneous=True,
            column_spacing=10,
            row_spacing=10,
        )
        for profile in PROFILES:
            card = Gtk.CheckButton(css_classes=["card", "guardian-profile-card"])
            if self.cards:
                card.set_group(self.cards[0])
            self.cards.append(card)
            content = Gtk.Box(spacing=10)
            icon = Gtk.Image.new_from_icon_name(profile.icon)
            icon.set_pixel_size(22)
            content.append(icon)
            labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            for value, classes in (
                (profile.name, ["heading"]),
                (profile.description, ["dim-label", "caption"]),
                (_threshold_text(profile.maximum, profile.warning), ["caption", "numeric"]),
            ):
                label = Gtk.Label(label=value, xalign=0, wrap=True, css_classes=classes)
                label.set_max_width_chars(23)
                labels.append(label)
            content.append(labels)
            card.set_child(content)
            card.update_property(
                [Gtk.AccessibleProperty.LABEL, Gtk.AccessibleProperty.DESCRIPTION],
                [profile.name, _threshold_text(profile.maximum, profile.warning)],
            )
            child = Gtk.FlowBoxChild(child=card, focusable=False)
            flow.append(child)
            card.connect("toggled", self._select, profile)
        self.custom_label = label
        self.add(flow)

        self.custom = Adw.PreferencesGroup()
        self.maximum = Adw.SpinRow.new_with_range(1, 100, 1)
        self.maximum.set_title(_("Maximum charge (%)"))
        self.maximum.set_value(PROFILES[-1].maximum)
        self.warning = Adw.SpinRow.new_with_range(1, 100, 1)
        self.warning.set_title(_("Low battery warning (%)"))
        self.warning.set_value(PROFILES[-1].warning)
        for row in (self.maximum, self.warning):
            row.set_snap_to_ticks(True)
            row.connect("notify::value", self._update_custom)
            self.custom.add(row)
        self.add(self.custom)
        self.cards[0].set_active(True)

    def _select(self, card: Gtk.CheckButton, profile: Profile) -> None:
        if not card.get_active():
            return
        self.selected = profile
        self.custom.set_visible(profile is PROFILES[-1])
        if profile is PROFILES[-1]:
            self._update_custom()
        else:
            self.emit("profile-changed")

    def _update_custom(self, *_args) -> None:
        custom = PROFILES[-1]
        self.selected = Profile(
            custom.name,
            custom.description,
            custom.icon,
            round(self.maximum.get_value()),
            round(self.warning.get_value()),
        )
        text = _threshold_text(self.selected.maximum, self.selected.warning)
        self.custom_label.set_label(text)
        self.cards[-1].update_property([Gtk.AccessibleProperty.DESCRIPTION], [text])
        self.emit("profile-changed")
