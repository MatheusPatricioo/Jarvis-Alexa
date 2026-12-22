"""A window to paste the free Spotify app keys (Client ID and Client secret), so Minerva
finds the exact song in Spotify's own catalog. They go only to the keys file on drive D;
never shown, logged or sent anywhere but Spotify.

Run: Chave-spotify.cmd (or python -m minerva_agent.spotify_key_window).
"""

import os
import tkinter as tk
from tkinter import messagebox, ttk

from dotenv import load_dotenv

from minerva_agent.areas.spotify import keys_file
from minerva_agent.infrastructure.cloud_model import CloudKeys
from minerva_agent.infrastructure.spotify_catalog import CLIENT_ID, CLIENT_SECRET

WHERE = (
    "developer.spotify.com/dashboard → Create app (Web API; redirect URI\n"
    "http://127.0.0.1:8888/callback) → Settings: Client ID e Client secret"
)


def main() -> None:
    load_dotenv()
    keys = CloudKeys(keys_file(os.environ))
    root = tk.Tk()
    root.title("Minerva — chaves do Spotify")
    root.resizable(False, False)
    frame = ttk.Frame(root, padding=16)
    frame.grid()
    ttk.Label(frame, text=WHERE).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))
    entries = {}
    for row, (label, name) in enumerate((("Client ID", CLIENT_ID), ("Client secret", CLIENT_SECRET)), 1):
        ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w")
        entry = ttk.Entry(frame, show="•", width=43)
        entry.grid(row=row, column=1, sticky="w", pady=2)
        entries[name] = entry
    entries[CLIENT_ID].focus()

    def save() -> None:
        values = {name: entry.get().strip() for name, entry in entries.items()}
        if not all(values.values()):
            messagebox.showwarning("Minerva", "Cole as duas chaves primeiro.", parent=root)
            return
        for name, value in values.items():
            keys.save(name, value)
        messagebox.showinfo("Minerva", "Chaves salvas no D. O Spotify já vale.", parent=root)
        root.destroy()

    ttk.Button(frame, text="Salvar", command=save).grid(row=3, column=1, sticky="e", pady=(12, 0))
    root.bind("<Return>", lambda _: save())
    root.mainloop()


if __name__ == "__main__":
    main()
