# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.

"""Modal configuration editor.

Edits the active component and shared versioning and validation settings.
Uses the CLI configuration writer to preserve sibling components.
"""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

import tomlkit

from changelogmanager.config import (
    VERSIONING_SCHEMES,
    config_format_from_path,
    default_config_path_for_format,
    get_effective_configuration,
    toml_scalar,
    write_configuration,
)
from changelogmanager.services import build_updated_config

if TYPE_CHECKING:  # pragma: no cover - typing only
    from changelogmanager.gui.app import AppController


def open_config_window(controller: AppController) -> None:
    """Opens the modal config editor against the controller's current config."""

    ConfigWindow(controller)


class ConfigWindow(tk.Toplevel):  # pylint: disable=too-many-instance-attributes
    """Toplevel form for editing changelogmanager configuration."""

    def __init__(self, controller: AppController) -> None:
        super().__init__(controller.root)
        self.controller = controller
        self.title("Configuration")
        self.transient(controller.root)
        self.grab_set()
        self.resizable(False, False)

        existing_path = controller.state.config_path
        if existing_path and not Path(existing_path).is_file():
            existing_path = None
        self.existing_path = existing_path
        config = get_effective_configuration(existing_path)
        components = config["project"]["components"]
        self.index = next(
            (
                i
                for i, item in enumerate(components)
                if item["name"] == controller.state.component
            ),
            0,
        )
        active = components[self.index]
        name, changelog = active["name"], active["changelog"]

        scheme = str(
            config.get("project", {}).get("versioning", {}).get("scheme", "semver")
        )
        enforce = bool(
            config.get("project", {})
            .get("validation", {})
            .get("enforce_preamble", False)
        )

        labels = {data["label"]: key for key, data in VERSIONING_SCHEMES.items()}
        self.label_to_scheme = labels

        body = ttk.Frame(self, padding=10)
        body.pack(fill=tk.BOTH, expand=True)

        self.format_var = tk.StringVar(
            value=(
                "pyproject.toml"
                if (
                    existing_path
                    and config_format_from_path(existing_path) == "pyproject"
                )
                else "changelogmanager.toml"
            )
        )
        self.scheme_var = tk.StringVar(
            value=VERSIONING_SCHEMES.get(scheme, VERSIONING_SCHEMES["semver"])["label"]
        )
        self.enforce_var = tk.BooleanVar(value=enforce)
        self.name_var = tk.StringVar(value=name)
        self.changelog_var = tk.StringVar(value=changelog)

        self.row(
            body,
            "Config file:",
            ttk.Combobox(
                body,
                textvariable=self.format_var,
                state="readonly",
                values=["pyproject.toml", "changelogmanager.toml"],
                width=28,
            ),
        )
        self.row(
            body,
            "Versioning scheme:",
            ttk.Combobox(
                body,
                textvariable=self.scheme_var,
                state="readonly",
                values=list(labels.keys()),
                width=28,
            ),
        )
        self.row(
            body, "Enforce preamble:", ttk.Checkbutton(body, variable=self.enforce_var)
        )
        self.row(
            body,
            "Active component:",
            ttk.Entry(body, textvariable=self.name_var, width=30),
        )
        self.row(
            body,
            "Changelog:",
            ttk.Entry(body, textvariable=self.changelog_var, width=30),
        )

        self.tag_var = tk.StringVar(value=active.get("tag_template", ""))
        self.row(
            body, "Tag template:", ttk.Entry(body, textvariable=self.tag_var, width=46)
        )
        self.versions = tk.Text(body, width=48, height=5, wrap=tk.NONE)
        self.artifacts = tk.Text(body, width=48, height=3, wrap=tk.NONE)
        self.row(body, "Version files:", self.versions)
        self.row(body, "Artifact globs:", self.artifacts)
        self.versions.insert(
            "1.0",
            "\n".join(
                item if isinstance(item, str) else toml_scalar(item)
                for item in active.get("version_files", [])
            ),
        )
        self.artifacts.insert("1.0", "\n".join(active.get("artifacts", [])))
        ttk.Label(
            body,
            text="One path or glob per line, relative to the config file.\n"
            "List manifests only. Companion lockfiles update automatically.\n"
            'Custom file example   {path="app.iss", pattern="AppVersion={version}"}',
            justify=tk.LEFT,
        ).grid(row=self.next_row, column=0, columnspan=2, sticky="w", pady=5)
        buttons = ttk.Frame(body)
        buttons.grid(row=99, column=0, columnspan=2, pady=(10, 0), sticky="e")
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(
            side=tk.RIGHT, padx=4
        )
        ttk.Button(buttons, text="Save", command=self.save).pack(side=tk.RIGHT)

        self.base_config = config

    def row(self, parent, label, widget) -> None:  # type: ignore[no-untyped-def]
        index = getattr(self, "next_row", 0)
        ttk.Label(parent, text=label).grid(
            row=index, column=0, sticky="w", pady=3, padx=(0, 8)
        )
        widget.grid(row=index, column=1, sticky="w", pady=3)
        self.next_row = index + 1

    def save(self) -> None:
        config_format = (
            "pyproject" if self.format_var.get() == "pyproject.toml" else "toml"
        )
        answers: dict[str, object] = {
            "config_format": config_format,
            "versioning_scheme": self.label_to_scheme[self.scheme_var.get()],
            "enforce_preamble": bool(self.enforce_var.get()),
            "prompted_components": False,
        }
        updated = build_updated_config(self.base_config, answers)

        if (
            self.existing_path
            and config_format_from_path(self.existing_path) == config_format
        ):
            target = self.existing_path
        else:
            target = default_config_path_for_format(config_format)

        try:
            active = updated["project"]["components"][self.index]
            active["name"] = self.name_var.get().strip() or "default"
            active["changelog"] = self.changelog_var.get().strip() or "CHANGELOG.md"
            for key in ("version_files", "artifacts", "tag_template"):
                active.pop(key, None)
            if self.tag_var.get().strip():
                active["tag_template"] = self.tag_var.get().strip()
            for key, widget in (
                ("version_files", self.versions),
                ("artifacts", self.artifacts),
            ):
                for raw in widget.get("1.0", "end-1c").splitlines():
                    line = raw.strip()
                    if line:
                        value = (
                            tomlkit.parse("item = " + line).unwrap()["item"]
                            if key == "version_files" and line.startswith("{")
                            else line
                        )
                        active.setdefault(key, []).append(value)
            write_configuration(str(target), updated)
        except Exception as exc:  # pylint: disable=broad-exception-caught
            messagebox.showerror(
                "Config save failed", str(getattr(exc, "message", exc))
            )
            return

        self.controller.config_var.set(str(target))
        self.controller.component_var.set(active["name"])
        self.controller.on_component_selected()
        self.controller.set_status(f"Saved config: {target}")
        self.destroy()
