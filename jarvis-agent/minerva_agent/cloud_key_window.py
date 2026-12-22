"""A window to paste a free cloud key (Gemini or OpenRouter). The key goes only to the
keys file on drive D; it is never shown, logged or sent anywhere but its provider.

Run: Chave-nuvem.cmd (or python -m minerva_agent.cloud_key_window).
"""

import os
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from dotenv import load_dotenv

from minerva_agent.infrastructure.cloud_model import PROVIDERS, CloudKeys

KEYS_FILE = "cloud-keys.json"
WHERE = {
    "gemini": "aistudio.google.com → Get API key",
    "openrouter": "openrouter.ai → Keys → Create Key (modelos :free não custam nada)",
}


def keys_path() -> Path:
    return Path(os.environ["APPS_FILE"]).with_name(KEYS_FILE)


def main() -> None:
    load_dotenv()
    keys = CloudKeys(keys_path())
    root = tk.Tk()
    root.title("Minerva — chave da nuvem grátis")
    root.resizable(False, False)
    frame = ttk.Frame(root, padding=16)
    frame.grid()
    provider = tk.StringVar(value="gemini")
    hint = tk.StringVar(value=WHERE["gemini"])
    ttk.Label(frame, text="Provedor").grid(row=0, column=0, sticky="w")
    choice = ttk.Combobox(
        frame, textvariable=provider, values=list(PROVIDERS), state="readonly", width=40
    )
    choice.grid(row=0, column=1, sticky="w")
    choice.bind("<<ComboboxSelected>>", lambda _: hint.set(WHERE[provider.get()]))
    ttk.Label(frame, textvariable=hint).grid(row=1, column=1, sticky="w", pady=(2, 10))
    ttk.Label(frame, text="Chave").grid(row=2, column=0, sticky="w")
    entry = ttk.Entry(frame, show="•", width=43)
    entry.grid(row=2, column=1, sticky="w")
    entry.focus()

    def save() -> None:
        value = entry.get().strip()
        if not value:
            messagebox.showwarning("Minerva", "Cole a chave primeiro.", parent=root)
            return
        keys.save(PROVIDERS[provider.get()][1], value)
        entry.delete(0, tk.END)
        messagebox.showinfo("Minerva", "Chave salva no D. A nuvem já vale.", parent=root)
        root.destroy()

    ttk.Button(frame, text="Salvar", command=save).grid(row=3, column=1, sticky="e", pady=(12, 0))
    root.bind("<Return>", lambda _: save())
    root.mainloop()


if __name__ == "__main__":
    main()
