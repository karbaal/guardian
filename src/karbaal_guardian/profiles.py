# SPDX-License-Identifier: GPL-3.0-or-later
"""Selectable, in-memory previews for the Protection page."""

import logging
from dataclasses import replace
from gettext import gettext as _
from pathlib import Path
from uuid import uuid4

from gi.repository import Adw, GObject, Gtk

from .profile_store import ProfileConflict, load_profiles, save_profiles
from .protection import PROFILE_ICONS, AcknowledgmentMode, PowerAction, Profile, ProfileLibrary
from .warning import ACKNOWLEDGMENTS

LOG = logging.getLogger(__name__)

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


def _threshold_text(maximum: int, warning: int) -> str:
    return _("%(maximum)s%% max · %(warning)s%% warning") % {
        "maximum": maximum,
        "warning": warning,
    }


class ProfilePicker(Adw.PreferencesGroup):
    __gsignals__ = {"profile-changed": (GObject.SignalFlags.RUN_FIRST, None, ())}

    def __init__(self, path: Path | None) -> None:
        super().__init__(
            title=_("Protection profiles"),
            description=_("Saved profiles are for simulation only.")
            if path
            else _("Preview only. Open the simulator to edit profiles."),
        )
        self.path = path
        self.library = ProfileLibrary()
        self.editor: ProfileEditor | None = None
        self.cards: list[Gtk.CheckButton] = []
        self.editable = path is not None
        if path is not None:
            try:
                self.library = load_profiles(path)
            except (OSError, ValueError):
                LOG.warning("preview_profiles_unreadable", exc_info=True)
                self.editable = False
        self.flow = Gtk.FlowBox(
            selection_mode=Gtk.SelectionMode.NONE,
            min_children_per_line=1,
            max_children_per_line=2,
            homogeneous=True,
            column_spacing=10,
            row_spacing=10,
        )
        self.add(self.flow)
        self.message = Gtk.Label(wrap=True, xalign=0, css_classes=["error"])
        self.message.set_visible(path is not None and not self.editable)
        self.message.set_label(_("Could not load preview profiles. The saved file was preserved."))
        self.add(self.message)
        if self.editable:
            manage = Adw.PreferencesGroup()
            for title, callback in (
                (_("Edit Selected Profile"), self._edit),
                (_("New Profile"), self._new),
                (_("Restore Built-in Defaults"), self._restore),
            ):
                row = Adw.ButtonRow(title=title)
                row.connect("activated", callback)
                manage.add(row)
            self.add(manage)
        self._build_cards()

    @property
    def selected(self) -> Profile:
        return self.library.active

    def _build_cards(self) -> None:
        while (child := self.flow.get_first_child()) is not None:
            self.flow.remove(child)
        self.cards.clear()
        for profile in self.library.profiles:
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
                (_(profile.name), ["heading"]),
                (_(profile.description), ["dim-label", "caption"]),
                (_threshold_text(profile.maximum, profile.warning), ["caption", "numeric"]),
            ):
                label = Gtk.Label(label=value, xalign=0, wrap=True, css_classes=classes)
                label.set_max_width_chars(23)
                labels.append(label)
            content.append(labels)
            card.set_child(content)
            card.update_property(
                [Gtk.AccessibleProperty.LABEL, Gtk.AccessibleProperty.DESCRIPTION],
                [_(profile.name), _threshold_text(profile.maximum, profile.warning)],
            )
            child = Gtk.FlowBoxChild(child=card, focusable=False)
            self.flow.append(child)
            card.set_active(profile.id == self.library.active_id)
            card.connect("toggled", self._select, profile.id)

    def _update(self, library: ProfileLibrary, *, rebuild: bool = True) -> bool:
        if self.path is not None:
            if not self.editable:
                return False
            try:
                save_profiles(self.path, library, expected=self.library)
            except ProfileConflict:
                self._save_failed(_("Preview profiles changed elsewhere. Reopen this window."))
                return False
            except OSError:
                LOG.warning("preview_profiles_save_failed", exc_info=True)
                self._save_failed(_("Could not save preview profiles. Try again."))
                return False
            self.message.set_visible(False)
        self.library = library
        if rebuild:
            self._build_cards()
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

    def _edit(self, _row) -> None:
        self._open_editor(self.selected, existing=True)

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

    def _restore(self, _row) -> None:
        dialog = Adw.AlertDialog(
            heading=_("Restore built-in profiles?"),
            body=_(
                "Desk, Balanced, Travel, and Custom return to their original settings. "
                "Profiles you created are kept."
            ),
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
            subtitle=_("Simulated actions and confirmation settings"),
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
        self._set_action_sensitivity()

        if existing:
            operations = Adw.PreferencesGroup()
            duplicate = Adw.ButtonRow(title=_("Duplicate Profile"))
            duplicate.connect("activated", self._duplicate)
            operations.add(duplicate)
            delete = Adw.ButtonRow(
                title=_("Delete Profile"),
                sensitive=len(picker.library.profiles) > 1,
                css_classes=["destructive-action"],
            )
            delete.connect("activated", self._delete)
            operations.add(delete)
            page.add(operations)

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
            and mode is not AcknowledgmentMode.STANDARD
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
            self._commit(self.picker.library.save(draft))

    def _duplicate(self, _row) -> None:
        duplicate = replace(
            self._draft(),
            id=uuid4().hex,
            name=_("Copy of %s") % (self.name.get_text().strip() or self.profile.name),
            automatic_fallback=False,
        )
        self._commit(self.picker.library.save(duplicate))

    def _commit(self, library: ProfileLibrary) -> None:
        if self.picker._update(library):
            self.close()
        else:
            self.error.set_title(self.picker.message.get_label())
            self.error.set_visible(True)

    def _delete(self, _row) -> None:
        dialog = Adw.AlertDialog(heading=_("Delete this profile?"))
        dialog.add_response("cancel", _("Cancel"))
        dialog.add_response("delete", _("Delete"))
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_close_response("cancel")
        dialog.connect(
            "response::delete", lambda *_: self._commit(self.picker.library.delete(self.profile.id))
        )
        dialog.present(self)
