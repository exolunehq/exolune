"""Cloud settings opened by the cockpit. Only the public profile goes to disk."""

import ctypes
import sys
import tkinter as tk
from ctypes import wintypes
from dataclasses import fields
from tkinter import ttk

from cloud import LABELS, Profile, RoomProfile, configuration, presets, save_profile


def settings(owner=0):
    root = tk.Tk()
    root.withdraw()
    root.title("Exolune · Services IA")
    root.resizable(False, False)
    warning = ""
    try:
        active, choices = configuration()
    except (ValueError, OSError) as error:
        active, choices = "livekit", presets()
        warning = str(error)

    panel = ttk.Frame(root, padding=18)
    panel.grid(sticky="nsew")
    ttk.Label(panel, text="Service cloud").grid(row=0, column=0, sticky="w")
    service = ttk.Combobox(panel, values=list(LABELS.values()), state="readonly", width=39)
    service.grid(row=0, column=1, sticky="ew", padx=(12, 0), pady=4)
    secret = tk.StringVar()
    key_label = ttk.Label(panel, text="Clé API")
    key_label.grid(row=1, column=0, sticky="w")
    key_entry = ttk.Entry(panel, textvariable=secret, show="•", width=48)
    key_entry.grid(row=1, column=1, sticky="ew", padx=(12, 0), pady=4)
    hint = tk.StringVar()
    ttk.Label(panel, textvariable=hint, wraplength=460).grid(row=2, columnspan=2, sticky="w", pady=4)

    advanced = tk.BooleanVar()
    detail = ttk.Frame(panel)
    values = {f.name: tk.StringVar() for f in fields(Profile)}
    labels = {
        "base_url": "Adresse de base",
        "model": "Modèle de pilotage",
        "transcription": "Transcription",
        "speech": "Synthèse vocale",
        "voice": "Voix",
        "protocol": "API de dialogue",
        "audio_format": "Audio reçu",
    }
    inputs = {}
    captions = {}
    for row, (name, label) in enumerate(labels.items()):
        captions[name] = ttk.Label(detail, text=label)
        captions[name].grid(row=row, column=0, sticky="w")
        options = {"protocol": ("chat", "responses"), "audio_format": ("wav", "pcm")}.get(name)
        if options:
            widget = ttk.Combobox(detail, values=options, textvariable=values[name], state="readonly")
        else:
            widget = ttk.Entry(detail, textvariable=values[name], width=50)
        widget.grid(row=row, column=1, sticky="ew", padx=(12, 0), pady=3)
        inputs[name] = widget
    detail.columnconfigure(1, weight=1)

    def show_details():
        if advanced.get():
            detail.grid(row=4, columnspan=2, sticky="ew")
        else:
            detail.grid_remove()

    def destination_changed(*_):
        secret.set("")
        if service.get() == LABELS["livekit"]:
            hint.set(
                "Adresse HTTPS du service de jetons, ou adresse wss du projet sur un poste relié avec la CLI LiveKit. Les modèles se règlent sur le serveur."
            )
        else:
            hint.set("La clé est liée à cette adresse. Laissez le champ vide pour réutiliser sa clé.")

    values["base_url"].trace_add("write", destination_changed)

    def choose(_event=None):
        name = list(LABELS)[service.current()]
        profile = choices[name]
        hosted = name == "livekit"
        for field, value in values.items():
            value.set(getattr(profile, field, ""))
            for widget in (inputs[field], captions[field]):
                if hosted and field != "base_url":
                    widget.grid_remove()
                else:
                    widget.grid()
        inputs["base_url"].configure(state="normal" if hosted or name == "custom" else "readonly")
        captions["base_url"].configure(text="Adresse de connexion" if hosted else "Adresse de base")
        key_label.configure(text="Jeton (facultatif)" if hosted else "Clé API")
        if hosted:
            details_toggle.grid_remove()
        else:
            details_toggle.grid()
        advanced.set(hosted or name == "custom")
        show_details()
        if hosted:
            inputs["base_url"].focus_set()
        else:
            if profile.base_url and profile.key():
                hint.set("Une clé est disponible pour ce service. Laissez le champ vide pour la conserver.")
            key_entry.focus_set()

    service.bind("<<ComboboxSelected>>", choose)
    details_toggle = ttk.Checkbutton(
        panel, text="Adresse, modèles et voix", variable=advanced, command=show_details
    )
    details_toggle.grid(row=3, columnspan=2, sticky="w", pady=6)
    message = tk.StringVar(value=warning)
    ttk.Label(panel, textvariable=message, foreground="#9d3527", wraplength=440).grid(
        row=5, columnspan=2, sticky="w"
    )

    def save(_event=None):
        try:
            name = list(LABELS)[service.current()]
            profile = (
                RoomProfile(values["base_url"].get())
                if name == "livekit"
                else Profile(**{k: v.get().strip() for k, v in values.items()})
            )
            save_profile(name, choices, profile, secret.get())
        except (ValueError, OSError) as error:
            message.set(str(error))
            return
        root.destroy()

    buttons = ttk.Frame(panel)
    buttons.grid(row=6, columnspan=2, sticky="e", pady=(12, 0))
    ttk.Button(buttons, text="Annuler", command=root.destroy).pack(side="left", padx=6)
    ttk.Button(buttons, text="Enregistrer", command=save).pack(side="left")
    root.bind("<Escape>", lambda _: root.destroy())
    root.bind("<Return>", save)
    service.current(list(LABELS).index(active))
    choose()
    root.update_idletasks()
    if owner:
        user = ctypes.WinDLL("user32")
        bounds = wintypes.RECT()
        if user.GetWindowRect(wintypes.HWND(owner), ctypes.byref(bounds)):
            x = max(bounds.left, (bounds.left + bounds.right - root.winfo_reqwidth()) // 2)
            y = max(bounds.top, (bounds.top + bounds.bottom - root.winfo_reqheight()) // 2)
            root.geometry(f"{x:+d}{y:+d}")
        setter = getattr(user, "SetWindowLongPtrW", None) or user.SetWindowLongW
        setter.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        setter(int(root.frame(), 0), -8, owner)
    root.deiconify()
    root.lift()
    root.attributes("-topmost", True)
    root.after(250, lambda: root.attributes("-topmost", False))
    (inputs["base_url"] if active == "livekit" else key_entry).focus_force()
    root.mainloop()


if __name__ == "__main__":
    settings(int(sys.argv[1]) if len(sys.argv) > 1 else 0)
