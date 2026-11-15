import customtkinter as ctk

class BusySpinner(ctk.CTkLabel):
    FRAMES = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")

    def __init__(self, master, **kwargs):
        super().__init__(master, text="", width=20, **kwargs)
        self._running = False
        self._idx = 0

    def start(self):
        if not self._running:
            self._running = True
            self._animate()

    def stop(self):
        self._running = False
        self.configure(text="")

    def _animate(self):
        if not self._running:
            return
        self.configure(text=self.FRAMES[self._idx % len(self.FRAMES)])
        self._idx += 1
        self.after(80, self._animate)
