"""Controlled target window that logs received keys and clicks."""

from __future__ import annotations

import tkinter as tk


def main() -> None:
    root = tk.Tk()
    root.title("Framepilot target")
    log = tk.Text(root, width=60, height=20)
    log.pack()

    def write(message: str) -> None:
        log.insert("end", message + "\n")
        log.see("end")

    root.bind("<KeyPress>", lambda event: write(f"down {event.keysym}"))
    root.bind("<KeyRelease>", lambda event: write(f"up {event.keysym}"))
    root.bind("<ButtonPress>", lambda event: write(f"click {event.x},{event.y}"))
    root.mainloop()


if __name__ == "__main__":
    main()
