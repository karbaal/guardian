# SPDX-License-Identifier: GPL-3.0-or-later
"""Native editor for live and simulation protection profiles."""

import logging
from collections.abc import Callable
from dataclasses import replace
from gettext import gettext as _
from pathlib import Path
from uuid import uuid4

from gi.repository import Adw, Gio, GObject, Gtk, Pango

from .profile_store import ProfileConflict, load_profiles, save_profiles
from .protection import PROFILE_ICONS, AcknowledgmentMode, PowerAction, Profile, ProfileLibrary
from .warning import ACKNOWLEDGMENTS

LOG = logging.getLogger(__name__)

PROFILE_CSS = """
.guardian-profile-card {
  border: 1px solid transparent;
  border-radius: 12px;
}
.guardian-profile-card.active {
  border-color: @accent_color;
}
.guardian-profile-select {
  padding: 8px 10px;
}
.guardian-profile-select check,
.guardian-profile-select radio {
  opacity: 0;
  min-width: 0;
  min-height: 0;
  margin: 0;
  padding: 0;
  border: 0;
  -gtk-icon-size: 0;
}
.guardian-profile-badge {
  background: @accent_bg_color;
  color: @accent_fg_color;
  border-radius: 6px;
  padding: 1px 5px;
}
"""


def _threshold_text(maximum: int, warning: int) -> str:
    return _("%(maximum)s%% max · %(warning)s%% warning") % {
        "maximum": maximum,
        "warning": warning,
    }


class ProfilePicker(Adw.PreferencesGroup):
    __gsignals__ = {"profile-changed": (GObject.SignalFlags.RUN_FIRST, None, ())}

    def __init__(
        self,
        path: Path | None,
        *,
        simulation: bool = True,
        defaults: ProfileLibrary | None = None,
    ) -> None:
        super().__init__(
            title=_("Protection profiles"),
            description=(
                _("Saved profiles are for simulation only.")
                if simulation
                else _(
                    "Select a profile to apply its charge limit. Authentication may be required."
                )
            ),
        )
        self.path = path
        self.library = defaults or ProfileLibrary()
        self.defaults = defaults
        self.simulation = simulation
        self.check_change: Callable[[ProfileLibrary], str] | None = None
        self.editor: ProfileEditor | None = None
        self.cards: list[Gtk.CheckButton] = []
        self.editable = path is not None
        if path is not None:
            try:
                self.library = load_profiles(path, defaults=defaults)
            except (OSError, ValueError):
                LOG.warning("preview_profiles_unreadable", exc_info=True)
                self.editable = False
        self.flow = Gtk.FlowBox(
            selection_mode=Gtk.SelectionMode.NONE,
            min_children_per_line=1,
            max_children_per_line=2,
            homogeneous=True,
            column_spacing=8,
            row_spacing=8,
        )
        self.add(self.flow)
        self.message = Gtk.Label(wrap=True, xalign=0, css_classes=["error"])
        self.message.set_visible(path is not None and not self.editable)
        self.message.set_label(_("Could not load profiles. The saved file was preserved."))
        self.add(self.message)
        if self.editable:
            new_profile = Gtk.Button(label=_("New Profile"), valign=Gtk.Align.CENTER)
            new_profile.connect("clicked", self._new)
            self.set_header_suffix(new_profile)
        self._build_cards()

    @property
    def selected(self) -> Profile:
        return self.library.active

    def _build_cards(self) -> None:
        while (child := self.flow.get_first_child()) is not None:
            self.flow.remove(child)
        self.cards.clear()
        for profile in self.library.profiles:
            self._add_card(profile)

    def _add_card(self, profile: Profile) -> None:
        shell = Gtk.Box(css_classes=["card", "guardian-profile-card"])
        card = Gtk.CheckButton(css_classes=["guardian-profile-select"], hexpand=True)
        if self.cards:
            card.set_group(self.cards[0])
        self.cards.append(card)
        shell.append(card)

        content = Gtk.Box(spacing=8)
        icon = Gtk.Image.new_from_icon_name(profile.icon)
        icon.set_pixel_size(32)
        content.append(icon)
        labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        heading = Gtk.Box(spacing=5)
        name = Gtk.Label(
            label=_(profile.name),
            xalign=0,
            ellipsize=Pango.EllipsizeMode.END,
            max_width_chars=24,
            css_classes=["heading"],
        )
        badge = Gtk.Label(
            label=_("Active") if self.simulation else _("Selected"),
            css_classes=["caption", "guardian-profile-badge"],
        )
        heading.append(name)
        heading.append(badge)
        labels.append(heading)
        for value, classes in (
            (_(profile.description), ["dim-label", "caption"]),
            (_threshold_text(profile.maximum, profile.warning), ["caption", "numeric"]),
        ):
            label = Gtk.Label(label=value, xalign=0, wrap=True, css_classes=classes)
            label.set_max_width_chars(24)
            labels.append(label)
        content.append(labels)
        card.set_child(content)
        card.update_property(
            [Gtk.AccessibleProperty.LABEL, Gtk.AccessibleProperty.DESCRIPTION],
            [_(profile.name), _threshold_text(profile.maximum, profile.warning)],
        )
        if self.editable:
            shell.append(self._profile_menu(profile))
        self.flow.append(Gtk.FlowBoxChild(child=shell, focusable=False))
        card.connect("toggled", self._style_card, shell, badge)
        card.set_active(profile.id == self.library.active_id)
        self._style_card(card, shell, badge)
        card.connect("toggled", self._select, profile.id)

    @staticmethod
    def _style_card(card: Gtk.CheckButton, shell: Gtk.Box, badge: Gtk.Label) -> None:
        badge.set_visible(card.get_active())
        if card.get_active():
            shell.add_css_class("active")
        else:
            shell.remove_css_class("active")

    def _profile_menu(self, profile: Profile) -> Gtk.MenuButton:
        menu = Gio.Menu()
        actions = Gio.SimpleActionGroup()
        for name, title, callback, enabled in (
            ("edit", _("Edit"), self._edit, True),
            ("duplicate", _("Duplicate"), self._duplicate, True),
            ("delete", _("Delete"), self._delete, len(self.library.profiles) > 1),
            ("restore", _("Restore Built-in Defaults"), self._restore, True),
        ):
            action = Gio.SimpleAction.new(name, None)
            action.set_enabled(enabled)
            action.connect("activate", callback, profile)
            actions.add_action(action)
            menu.append(title, f"profile.{name}")
        label = _("Actions for %(profile)s") % {"profile": _(profile.name)}
        button = Gtk.MenuButton(
            icon_name="view-more-symbolic",
            tooltip_text=label,
            menu_model=menu,
            valign=Gtk.Align.CENTER,
            css_classes=["flat"],
        )
        button.update_property([Gtk.AccessibleProperty.LABEL], [label])
        button.insert_action_group("profile", actions)
        return button

    def _update(self, library: ProfileLibrary, *, rebuild: bool = True, focus: bool = True) -> bool:
        if self.check_change is not None and (message := self.check_change(library)):
            self._save_failed(message)
            return False
        if self.path is not None:
            if not self.editable:
                return False
            try:
                save_profiles(self.path, library, expected=self.library, defaults=self.defaults)
            except ProfileConflict:
                self._save_failed(_("Profiles changed elsewhere. Reopen this window."))
                return False
            except OSError:
                LOG.warning("preview_profiles_save_failed", exc_info=True)
                self._save_failed(_("Could not save profiles. Try again."))
                return False
            self.message.set_visible(False)
        self.library = library
        if rebuild:
            self._build_cards()
            if focus and self.get_mapped():
                active_index = next(
                    index
                    for index, profile in enumerate(library.profiles)
                    if profile.id == library.active_id
                )
                self.cards[active_index].grab_focus()
        self.emit("profile-changed")
        return True

    def _save_failed(self, message: str) -> None:
        self.message.set_label(message)
        self.message.set_visible(True)
        self._build_cards()

    def _select(self, card: Gtk.CheckButton, profile_id: str) -> None:
        if card.get_active() and profile_id != self.library.active_id:
            if self.path is None or self.editable:
                self._update(replace(self.library, active_id=profile_id), rebuild=False)
            else:
                self._build_cards()

    def _edit(self, _action, _parameter, profile: Profile) -> None:
        self._open_editor(profile, existing=True)

    def _duplicate(self, _action, _parameter, profile: Profile) -> None:
        duplicate = replace(
            profile,
            id=uuid4().hex,
            name=_("Copy of %s") % _(profile.name),
            automatic_fallback=False,
        )
        library = self.library.save(duplicate)
        if not self.simulation:
            library = replace(library, active_id=self.library.active_id)
        self._update(library)

    def _delete(self, _action, _parameter, profile: Profile) -> None:
        body = _(profile.name)
        if not self.simulation and profile.id == self.library.active_id:
            body += "\n" + _("Guardian will select and apply the first remaining profile.")
        dialog = Adw.AlertDialog(
            heading=_("Delete this profile?"),
            body=body,
        )
        dialog.add_response("cancel", _("Cancel"))
        dialog.add_response("delete", _("Delete"))
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_close_response("cancel")
        dialog.connect("response::delete", lambda *_: self._update(self.library.delete(profile.id)))
        dialog.present(self)

    def _new(self, _row) -> None:
        self._open_editor(
            Profile(uuid4().hex, "", _("Personal profile"), "preferences-system-symbolic", 60, 20),
            existing=False,
        )

    def _open_editor(self, profile: Profile, *, existing: bool) -> None:
        if self.editor is not None:
            return
        parent = self.get_root()
        if not isinstance(parent, Gtk.Window):
            return
        self.editor = ProfileEditor(self, parent, profile, existing)
        self.editor.connect("close-request", self._editor_closed)
        self.editor.present()

    def _editor_closed(self, _editor) -> bool:
        self.editor = None
        return False

    def _restore(self, _action, _parameter, _profile) -> None:
        body = _(
            "Desk, Balanced, Travel, and Custom return to their original settings. "
            "Profiles you created are kept."
        )
        if not self.simulation:
            body += "\n" + _("If the selected limit changes, Guardian applies the restored limit.")
        dialog = Adw.AlertDialog(
            heading=_("Restore built-in profiles?"),
            body=body,
        )
        dialog.add_response("cancel", _("Cancel"))
        dialog.add_response("restore", _("Restore Defaults"))
        dialog.set_response_appearance("restore", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_close_response("cancel")
        dialog.connect(
            "response::restore", lambda *_: self._update(self.library.restore_defaults())
        )
        dialog.present(self)


class ProfileEditor(Adw.Window):
    ACTIONS = {
        PowerAction.NOTIFY: _("Notification only"),
        PowerAction.HIBERNATE: _("Hibernate"),
        PowerAction.SUSPEND: _("Suspend"),
        PowerAction.SHUTDOWN: _("Shutdown"),
    }

    def __init__(
        self, picker: ProfilePicker, parent: Gtk.Window, profile: Profile, existing: bool
    ) -> None:
        super().__init__(
            title=_("Edit Profile") if existing else _("New Profile"),
            default_width=min(520, parent.get_width()),
            default_height=min(620, parent.get_height()),
            transient_for=parent,
            modal=True,
            destroy_with_parent=True,
        )
        self.picker = picker
        self.profile = profile
        self.existing = existing
        bar = Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False)
        cancel = Gtk.Button(label=_("Cancel"))
        cancel.connect("clicked", lambda *_: self.close())
        bar.pack_start(cancel)
        self.save = Gtk.Button(label=_("Save"), css_classes=["suggested-action"])
        self.save.connect("clicked", self._save)
        bar.pack_end(self.save)
        page = Adw.PreferencesPage()
        toolbar = Adw.ToolbarView(content=page)
        toolbar.add_top_bar(bar)
        self.set_content(toolbar)

        basics = Adw.PreferencesGroup()
        self.name = Adw.EntryRow(title=_("Profile name"), text=_(profile.name))
        self.name.connect(
            "changed", lambda row: self.save.set_sensitive(bool(row.get_text().strip()))
        )
        self.save.set_sensitive(bool(profile.name.strip()))
        basics.add(self.name)
        icons = Gtk.StringList.new(
            [
                _("Monitor"),
                _("Laptop"),
                _("Travel bag"),
                _("Settings"),
                _("Battery"),
                _("Sun"),
                _("Shield"),
            ]
        )
        self.icon = Adw.ComboRow(
            title=_("Icon"),
            model=icons,
            selected=PROFILE_ICONS.index(profile.icon),
        )
        self.icon_image = Gtk.Image.new_from_icon_name(profile.icon)
        self.icon.add_prefix(self.icon_image)
        self.icon.connect(
            "notify::selected",
            lambda row, _: self.icon_image.set_from_icon_name(PROFILE_ICONS[row.get_selected()]),
        )
        basics.add(self.icon)
        self.maximum = self._spin(basics, _("Maximum charge (%)"), profile.maximum, 1, 100)
        if not picker.simulation and profile.id == picker.selected.id:
            self.maximum.set_subtitle(_("Saving a new limit applies it to the battery."))
        self.warning = self._spin(basics, _("Low battery warning (%)"), profile.warning, 1, 100)
        self.notify = Adw.SwitchRow(
            title=_("Low-battery notifications"), active=profile.notifications
        )
        basics.add(self.notify)
        self.acknowledgment = Adw.ComboRow(
            title=_("Acknowledgment"),
            model=Gtk.StringList.new(list(ACKNOWLEDGMENTS.values())),
            selected=list(ACKNOWLEDGMENTS).index(profile.acknowledgment),
        )
        basics.add(self.acknowledgment)
        self.error = Adw.ActionRow(visible=False, use_markup=False)
        basics.add(self.error)
        page.add(basics)

        advanced_group = Adw.PreferencesGroup()
        advanced = Adw.ExpanderRow(
            title=_("Protective action"),
            subtitle=_("Simulated actions and confirmation settings")
            if picker.simulation
            else _("Real power actions require background monitoring and authorization."),
        )
        self.action = Adw.ComboRow(
            title=_("Action"),
            model=Gtk.StringList.new(list(self.ACTIONS.values())),
            selected=list(self.ACTIONS).index(profile.action),
        )
        advanced.add_row(self.action)
        self.timeout = self._spin(
            advanced, _("Confirmation timeout (seconds)"), profile.timeout, 5, 600
        )
        self.fallback = Adw.SwitchRow(
            title=_("Allow action after timeout"),
            subtitle=_("Explicit opt-in for this profile"),
            active=profile.automatic_fallback,
        )
        advanced.add_row(self.fallback)
        advanced_group.add(advanced)
        page.add(advanced_group)
        self.action.connect("notify::selected", self._action_changed)
        self.acknowledgment.connect("notify::selected", self._action_changed)
        self.notify.connect("notify::active", self._action_changed)
        if not picker.simulation:
            self.warning.connect("notify::value", self._action_changed)
            self.timeout.connect("notify::value", self._action_changed)
        self._set_action_sensitivity()

    @staticmethod
    def _spin(group, title: str, value: int, minimum: int, maximum: int) -> Adw.SpinRow:
        row = Adw.SpinRow.new_with_range(minimum, maximum, 1)
        row.set_title(title)
        row.set_snap_to_ticks(True)
        row.set_value(value)
        if isinstance(group, Adw.ExpanderRow):
            group.add_row(row)
        else:
            group.add(row)
        return row

    def _set_action_sensitivity(self) -> None:
        mode = list(ACKNOWLEDGMENTS)[self.acknowledgment.get_selected()]
        available = (
            self.notify.get_active()
            and self.action.get_selected() != 0
            and (not self.picker.simulation or mode is not AcknowledgmentMode.STANDARD)
        )
        if not available:
            self.fallback.set_active(False)
        self.timeout.set_sensitive(available)
        self.fallback.set_sensitive(available)

    def _action_changed(self, *_args) -> None:
        self.fallback.set_active(False)
        self._set_action_sensitivity()

    def _draft(self) -> Profile:
        action = list(self.ACTIONS)[self.action.get_selected()]
        return replace(
            self.profile,
            name=self.name.get_text().strip(),
            icon=PROFILE_ICONS[self.icon.get_selected()],
            maximum=round(self.maximum.get_value()),
            warning=round(self.warning.get_value()),
            notifications=self.notify.get_active(),
            action=action,
            timeout=round(self.timeout.get_value()),
            automatic_fallback=self.fallback.get_sensitive() and self.fallback.get_active(),
            acknowledgment=list(ACKNOWLEDGMENTS)[self.acknowledgment.get_selected()],
        )

    def _save(self, _button) -> None:
        draft = self._draft()
        if draft.name:
            library = self.picker.library
            updated = library.save(draft)
            if self.existing or not self.picker.simulation:
                updated = replace(updated, active_id=library.active_id)
            self._commit(updated)

    def _commit(self, library: ProfileLibrary) -> None:
        if self.picker._update(library):
            self.close()
        else:
            self.error.set_title(self.picker.message.get_label())
            self.error.set_visible(True)
