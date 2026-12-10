import settings
from Button import Button
from label import Label
from screen import Screen
from TextBox import TextBox
from udpPeer import local_ip


class OnlineScreen(Screen):
    """P2P UDP lobby: host a room or join by IP and optional port."""

    def __init__(self, flow):
        super().__init__()
        self.flow = flow
        self.mode = "idle"
        self.title = Label("Online P2P", font_size=settings.MENU_TITLE_SIZE)
        self.info_label = Label("", font_size=settings.SMALL_FONT_SIZE, unicode=True)
        self.ip_box = TextBox(
            "",
            caption="Host IP (or IP:Port)",
            width=settings.ONLINE_IP_WIDTH,
            max_length=settings.MAX_IP_LENGTH,
        )
        self.port_box = TextBox(
            "",
            caption=f"Port (default {settings.UDP_DEFAULT_PORT})",
            width=settings.ONLINE_PORT_WIDTH,
            max_length=settings.MAX_PORT_LENGTH,
        )
        self.host_button = Button("Host Room", self._on_host, color="green")
        self.join_button = Button("Join Room", self._on_join, color="blue")
        self.back_button = Button("Back", self._on_back, color="grey")
        self.sprites.add(
            self.title,
            self.info_label,
            self.ip_box,
            self.port_box,
            self.host_button,
            self.join_button,
            self.back_button,
        )
        self.set_idle()

    def configure(self):
        self.ip_box.focused = False
        self.port_box.focused = False
        self.set_idle()
        self._laid_out_size = None

    def set_idle(self, message=""):
        self.mode = "idle"
        self.host_button.set_text("Host Room")
        self.host_button.set_enabled(True)
        self.join_button.set_text("Join Room")
        self.join_button.set_enabled(True)
        self.ip_box.set_editable(True)
        self.port_box.set_editable(True)
        text = message or f"Your IP: {local_ip()}  |  UDP"
        self.info_label.set_text(text, anchor="center")

    def set_hosting(self, ip, port):
        self.mode = "hosting"
        self.host_button.set_text("Cancel Host")
        self.host_button.set_enabled(True)
        self.join_button.set_enabled(False)
        self.ip_box.set_editable(False)
        self.port_box.set_editable(False)
        self.info_label.set_text(
            f"Hosting at {ip}:{port} - Waiting for opponent...",
            anchor="center",
        )

    def set_connecting(self, host, port):
        self.mode = "connecting"
        self.join_button.set_text("Cancel Join")
        self.join_button.set_enabled(True)
        self.host_button.set_enabled(False)
        self.ip_box.set_editable(False)
        self.port_box.set_editable(False)
        self.info_label.set_text(
            f"Connecting to {host}:{port}...",
            anchor="center",
        )

    def set_error(self, message):
        self.set_idle(message)

    def _on_host(self):
        if self.mode == "hosting":
            self.flow.cancel_online()
        elif self.mode == "idle":
            self.flow.host_online(self.port_box.text)

    def _on_join(self):
        if self.mode == "connecting":
            self.flow.cancel_online()
        elif self.mode == "idle":
            self.flow.join_online(self.ip_box.text, self.port_box.text)

    def _on_back(self):
        self.flow.leave_online()

    def arrange(self, surface):
        center_x = surface.get_width() // 2
        center_y = surface.get_height() // 2
        gap = settings.BUTTON_GAP
        title_h = self.title.rect.height
        info_h = self.info_label.rect.height
        total = (
            title_h
            + settings.SAVE_GAP
            + info_h
            + gap
            + settings.TEXTBOX_HEIGHT
            + gap
            + settings.BUTTON_HEIGHT
            + gap
            + settings.BUTTON_HEIGHT
        )
        y = center_y - total // 2
        self.title.rect.midtop = (center_x, y)
        y += title_h + settings.SAVE_GAP
        self.info_label.rect.midtop = (center_x, y)
        y += info_h + gap

        row_width = settings.ONLINE_IP_WIDTH + gap + settings.ONLINE_PORT_WIDTH
        row_left = center_x - row_width // 2
        self.ip_box.rect.topleft = (row_left, y)
        self.port_box.rect.topleft = (row_left + settings.ONLINE_IP_WIDTH + gap, y)
        y += settings.TEXTBOX_HEIGHT + gap + settings.BUTTON_HEIGHT // 2

        offset = (settings.BUTTON_WIDTH + gap) // 2
        self.host_button.rect.center = (center_x - offset, y)
        self.join_button.rect.center = (center_x + offset, y)
        y += settings.BUTTON_HEIGHT + gap
        self.back_button.rect.center = (center_x, y)
