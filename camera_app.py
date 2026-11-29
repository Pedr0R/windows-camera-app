import ctypes
import math
import os
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path
import tkinter as tk

import cv2
from PIL import Image, ImageDraw, ImageFont, ImageTk


class CameraWidgetApp:
    RESOLUTIONS = [
        ("4K (3840x2160)", (3840, 2160)),
        ("Full HD (1920x1080)", (1920, 1080)),
        ("HD (1280x720)", (1280, 720)),
        ("Máxima (Auto)", None),
    ]

    WIDGET_SIZES = [
        ("Pequeno (420x260)", (420, 260)),
        ("Médio (560x350)", (560, 350)),
        ("Grande (760x475)", (760, 475)),
    ]

    BOTTOM_BAR_H = 56
    RESIZE_EDGE_MARGIN = 8
    RESIZE_CORNER_MARGIN = 14
    MIN_WIDTH = 320
    MIN_HEIGHT = 200
    RESIZE_CURSORS = {
        "n": "size_ns",
        "s": "size_ns",
        "e": "size_we",
        "w": "size_we",
        "nw": "size_nw_se",
        "se": "size_nw_se",
        "ne": "size_ne_sw",
        "sw": "size_ne_sw",
    }

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Câmera Widget")
        self.root.configure(bg="#111114")
        self.root.overrideredirect(True)

        self.widget_w = 560
        self.widget_h = 350
        screen_w = self.root.winfo_screenwidth()
        start_x = max(20, (screen_w - self.widget_w) // 2)
        start_y = 24
        self.root.geometry(f"{self.widget_w}x{self.widget_h}+{start_x}+{start_y}")

        self.photos_dir = Path.home() / "Pictures" / "CameraApp"
        self.photos_dir.mkdir(parents=True, exist_ok=True)
        self.photo_count = self._count_saved_photos()

        # Estado de captura
        self.cap = None
        self.capture_thread = None
        self.capture_stop = threading.Event()
        self.frame_lock = threading.Lock()
        self.latest_frame = None
        self.frame_id = 0
        self.last_rendered_id = -1

        self.available_cameras = []
        self.current_camera_index = None
        self.selected_res_index = 0  # 4K padrão
        self.current_fps = 0.0
        self.current_res = (0, 0)

        # Estado visual e interações
        self.running = True
        self.is_pinned = True
        self.is_mirrored = True
        self.is_hovering = False
        self._was_hovering = False
        self.menu_open = False
        self.hover_button = None
        self.flash_until = 0.0
        self.toast_text = ""
        self.toast_until = 0.0

        # Arrastar / redimensionar
        self._drag_mode = None  # "move" | "resize" | None
        self._resize_edge = None
        self._drag_start_x = 0
        self._drag_start_y = 0
        self._win_start_x = 0
        self._win_start_y = 0
        self._win_start_w = self.widget_w
        self._win_start_h = self.widget_h

        # Cache de overlays e fontes
        self._overlay_cache_key = None
        self._overlay_cache_rgba = None
        self._hitboxes = {}
        self.photo_image = None
        self._font_btn = self._load_font(13, bold=True)
        self._font_small = self._load_font(11, bold=False)
        self._font_badge = self._load_font(10, bold=True)

        # Variáveis de menu
        self.pin_var = tk.BooleanVar(value=self.is_pinned)
        self.mirror_var = tk.BooleanVar(value=self.is_mirrored)
        self.res_var = tk.IntVar(value=self.selected_res_index)
        self.cam_var = tk.IntVar(value=0)

        self.canvas = tk.Label(self.root, bg="#111114", bd=0, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        self._apply_topmost()
        self.root.after(20, self._apply_windows_rounded_corners)

        self._bind_events()

        self.available_cameras = self._detect_cameras()
        if self.available_cameras:
            self.cam_var.set(self.available_cameras[0])
            self._open_camera(self.available_cameras[0])
        else:
            self._show_toast("Nenhuma câmera encontrada", duration=6.0)

        self._render_loop()

    @staticmethod
    def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
        candidates = (
            ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"]
            if bold
            else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"]
        )
        for path in candidates:
            if os.path.exists(path):
                try:
                    return ImageFont.truetype(path, size)
                except OSError:
                    pass
        return ImageFont.load_default()

    def _count_saved_photos(self) -> int:
        try:
            return sum(1 for p in self.photos_dir.iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg"))
        except OSError:
            return 0

    def _apply_topmost(self) -> None:
        self.root.attributes("-topmost", self.is_pinned)
        self.pin_var.set(self.is_pinned)

    def _apply_windows_rounded_corners(self) -> None:
        if os.name != "nt":
            return
        try:
            self.root.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
            if not hwnd:
                hwnd = self.root.winfo_id()

            # Windows 11: cantos arredondados nativos com anti-aliasing e sombra
            DWMWA_WINDOW_CORNER_PREFERENCE = 33
            DWMWCP_ROUND = 2
            preference = ctypes.c_int(DWMWCP_ROUND)
            hr = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd,
                DWMWA_WINDOW_CORNER_PREFERENCE,
                ctypes.byref(preference),
                ctypes.sizeof(preference),
            )
            if hr != 0:
                # Fallback Windows 10
                rgn = ctypes.windll.gdi32.CreateRoundRectRgn(
                    0, 0, self.widget_w + 1, self.widget_h + 1, 22, 22
                )
                ctypes.windll.user32.SetWindowRgn(hwnd, rgn, True)
        except Exception:
            pass

    def _bind_events(self) -> None:
        self.canvas.bind("<Motion>", self._on_mouse_move)
        self.canvas.bind("<ButtonPress-1>", self._on_mouse_down)
        self.canvas.bind("<B1-Motion>", self._on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_mouse_up)
        self.canvas.bind("<Button-3>", self._on_right_click)
        self.canvas.bind("<Double-Button-1>", lambda e: self.toggle_pin())

        self.root.bind("<space>", lambda e: self.capture_photo())
        self.root.bind("<Return>", lambda e: self.capture_photo())
        self.root.bind("<Escape>", lambda e: self.on_close())
        self.root.bind("<Control-t>", lambda e: self.toggle_pin())
        self.root.bind("<Control-T>", lambda e: self.toggle_pin())
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _get_resize_edge(self, x: int, y: int) -> str | None:
        w, h = self.widget_w, self.widget_h
        cm = self.RESIZE_CORNER_MARGIN
        em = self.RESIZE_EDGE_MARGIN

        if x <= cm and y <= cm:
            return "nw"
        if x >= w - cm and y <= cm:
            return "ne"
        if x <= cm and y >= h - cm:
            return "sw"
        if x >= w - cm and y >= h - cm:
            return "se"

        if y <= em:
            return "n"
        if y >= h - em:
            return "s"
        if x <= em:
            return "w"
        if x >= w - em:
            return "e"
        return None

    def _hit_test(self, x: int, y: int) -> str | None:
        if not self.is_hovering and not self.menu_open:
            return None
        for name, (x1, y1, x2, y2) in self._hitboxes.items():
            if x1 <= x <= x2 and y1 <= y <= y2:
                return name
        return None

    def _on_mouse_move(self, event: tk.Event) -> None:
        self.is_hovering = True
        hit = self._hit_test(event.x, event.y)
        self.hover_button = hit

        if hit is not None:
            self.canvas.configure(cursor="hand2")
            return

        edge = self._get_resize_edge(event.x, event.y)
        if edge is not None:
            self.canvas.configure(cursor=self.RESIZE_CURSORS[edge])
        else:
            self.canvas.configure(cursor="fleur")

    def _on_mouse_down(self, event: tk.Event) -> None:
        hit = self._hit_test(event.x, event.y)
        if hit is not None:
            self._drag_mode = None
            self._resize_edge = None
            self._handle_button_click(hit, event)
            return

        self._drag_start_x = event.x_root
        self._drag_start_y = event.y_root
        self._win_start_x = self.root.winfo_x()
        self._win_start_y = self.root.winfo_y()
        self._win_start_w = self.widget_w
        self._win_start_h = self.widget_h

        edge = self._get_resize_edge(event.x, event.y)
        if edge is not None:
            self._drag_mode = "resize"
            self._resize_edge = edge
        else:
            self._drag_mode = "move"
            self._resize_edge = None

    def _on_mouse_drag(self, event: tk.Event) -> None:
        dx = event.x_root - self._drag_start_x
        dy = event.y_root - self._drag_start_y

        if self._drag_mode == "move":
            self.root.geometry(f"+{self._win_start_x + dx}+{self._win_start_y + dy}")
        elif self._drag_mode == "resize" and self._resize_edge:
            edge = self._resize_edge
            new_x = self._win_start_x
            new_y = self._win_start_y
            new_w = self._win_start_w
            new_h = self._win_start_h

            if "e" in edge:
                new_w = max(self.MIN_WIDTH, self._win_start_w + dx)
            elif "w" in edge:
                new_w = max(self.MIN_WIDTH, self._win_start_w - dx)
                new_x = self._win_start_x + (self._win_start_w - new_w)

            if "s" in edge:
                new_h = max(self.MIN_HEIGHT, self._win_start_h + dy)
            elif "n" in edge:
                new_h = max(self.MIN_HEIGHT, self._win_start_h - dy)
                new_y = self._win_start_y + (self._win_start_h - new_h)

            if (
                new_w != self.widget_w
                or new_h != self.widget_h
                or new_x != self.root.winfo_x()
                or new_y != self.root.winfo_y()
            ):
                self.widget_w = new_w
                self.widget_h = new_h
                self.root.geometry(f"{new_w}x{new_h}+{new_x}+{new_y}")
                self._overlay_cache_key = None

    def _on_mouse_up(self, _event: tk.Event) -> None:
        if self._drag_mode == "resize":
            self._apply_windows_rounded_corners()
        self._drag_mode = None
        self._resize_edge = None

    def _on_right_click(self, event: tk.Event) -> None:
        self._show_settings_menu(event.x_root, event.y_root)

    def _handle_button_click(self, name: str, event: tk.Event) -> None:
        if name == "capture":
            self.capture_photo()
        elif name == "gallery":
            self.open_photos_folder()
        elif name == "camera":
            self._show_camera_menu(event.x_root, event.y_root)
        elif name == "settings":
            self._show_settings_menu(event.x_root, event.y_root)
        elif name == "pin":
            self.toggle_pin()
        elif name == "close":
            self.on_close()

    def _create_dark_menu(self) -> tk.Menu:
        return tk.Menu(
            self.root,
            tearoff=0,
            bg="#1f2026",
            fg="#f1f5f9",
            activebackground="#2f3240",
            activeforeground="#ffffff",
            bd=0,
            font=("Segoe UI", 9),
        )

    def _popup_menu(self, menu: tk.Menu, x: int, y: int) -> None:
        self.menu_open = True
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()
            self.menu_open = False

    def _show_camera_menu(self, x: int, y: int) -> None:
        menu = self._create_dark_menu()
        if not self.available_cameras:
            menu.add_command(label="Nenhuma câmera detectada", state="disabled")
        else:
            for idx in self.available_cameras:
                menu.add_radiobutton(
                    label=f"Câmera {idx}",
                    variable=self.cam_var,
                    value=idx,
                    command=lambda i=idx: self._open_camera(i),
                )
        menu.add_separator()
        menu.add_command(label="Atualizar câmeras", command=self._refresh_cameras)
        self._popup_menu(menu, x, y)

    def _show_settings_menu(self, x: int, y: int) -> None:
        menu = self._create_dark_menu()
        menu.add_checkbutton(
            label="Fixar no topo (Ctrl+T)",
            variable=self.pin_var,
            command=self.toggle_pin,
        )
        menu.add_checkbutton(
            label="Espelhar câmera",
            variable=self.mirror_var,
            command=self.toggle_mirror,
        )
        menu.add_separator()

        res_menu = self._create_dark_menu()
        for idx, (label, _) in enumerate(self.RESOLUTIONS):
            res_menu.add_radiobutton(
                label=label,
                variable=self.res_var,
                value=idx,
                command=lambda i=idx: self._set_resolution(i),
            )
        menu.add_cascade(label="Qualidade", menu=res_menu)

        size_menu = self._create_dark_menu()
        for label, (w, h) in self.WIDGET_SIZES:
            size_menu.add_command(
                label=label,
                command=lambda ww=w, hh=h: self._set_widget_size(ww, hh),
            )
        menu.add_cascade(label="Tamanho do widget", menu=size_menu)

        menu.add_separator()
        menu.add_command(label="Abrir pasta de fotos", command=self.open_photos_folder)
        menu.add_command(label="Fechar (Esc)", command=self.on_close)

        self._popup_menu(menu, x, y)

    def _set_widget_size(self, w: int, h: int) -> None:
        self.widget_w = w
        self.widget_h = h
        self.root.geometry(f"{w}x{h}")
        self._overlay_cache_key = None
        self._apply_windows_rounded_corners()

    def _set_resolution(self, res_idx: int) -> None:
        self.selected_res_index = res_idx
        self.res_var.set(res_idx)
        if self.current_camera_index is not None:
            self._open_camera(self.current_camera_index)

    def _refresh_cameras(self) -> None:
        self.available_cameras = self._detect_cameras()
        if self.available_cameras:
            self.cam_var.set(self.available_cameras[0])
            self._open_camera(self.available_cameras[0])
        else:
            self._stop_capture_thread()
            self._show_toast("Nenhuma câmera encontrada", duration=4.0)

    def _detect_cameras(self, max_index: int = 4) -> list[int]:
        found = []
        for idx in range(max_index):
            cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
            if cap.isOpened():
                ret, _ = cap.read()
                if ret:
                    found.append(idx)
            cap.release()
        return found

    def _configure_camera_stream(self, cap: cv2.VideoCapture, target_res: tuple[int, int] | None) -> None:
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        if target_res is not None:
            w, h = target_res
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, w)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
            cap.set(cv2.CAP_PROP_FPS, 60)
            return

        for w, h in ((3840, 2160), (1920, 1080), (1280, 720)):
            cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, w)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
            cap.set(cv2.CAP_PROP_FPS, 60)

            actual_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            actual_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            reported_fps = cap.get(cv2.CAP_PROP_FPS)
            if actual_w >= w and actual_h >= h and (reported_fps == 0 or reported_fps >= 25):
                break

    def _stop_capture_thread(self) -> None:
        self.capture_stop.set()
        if self.capture_thread is not None and self.capture_thread.is_alive():
            self.capture_thread.join(timeout=1.5)
        self.capture_thread = None
        if self.cap is not None:
            self.cap.release()
            self.cap = None

    def _open_camera(self, index: int) -> None:
        self._stop_capture_thread()

        cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
        if not cap.isOpened():
            self._show_toast(f"Erro ao abrir Câmera {index}", duration=4.0)
            return

        target_res = self.RESOLUTIONS[self.selected_res_index][1]
        self._configure_camera_stream(cap, target_res)

        actual_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        actual_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self.current_res = (actual_w, actual_h)
        self.current_camera_index = index
        self.cap = cap

        with self.frame_lock:
            self.latest_frame = None
            self.frame_id = 0
            self.last_rendered_id = -1

        self.capture_stop.clear()
        self.capture_thread = threading.Thread(target=self._capture_loop, daemon=True)
        self.capture_thread.start()

    def _capture_loop(self) -> None:
        frames_count = 0
        fps_start = time.perf_counter()

        while not self.capture_stop.is_set() and self.running:
            cap = self.cap
            if cap is None or not cap.isOpened():
                time.sleep(0.01)
                continue

            ret, frame = cap.read()
            if not ret:
                time.sleep(0.005)
                continue

            if self.is_mirrored:
                frame = cv2.flip(frame, 1)

            with self.frame_lock:
                self.latest_frame = frame
                self.frame_id += 1

            frames_count += 1
            now = time.perf_counter()
            elapsed = now - fps_start
            if elapsed >= 0.5:
                self.current_fps = frames_count / elapsed
                self.current_res = (frame.shape[1], frame.shape[0])
                frames_count = 0
                fps_start = now

    def toggle_pin(self) -> None:
        self.is_pinned = not self.is_pinned
        self._apply_topmost()
        self._overlay_cache_key = None
        self._show_toast("Fixado no topo" if self.is_pinned else "Desfixado", duration=1.6)

    def toggle_mirror(self) -> None:
        self.is_mirrored = not self.is_mirrored
        self.mirror_var.set(self.is_mirrored)

    def _show_toast(self, text: str, duration: float = 2.0) -> None:
        self.toast_text = text
        self.toast_until = time.perf_counter() + duration

    def capture_photo(self) -> None:
        with self.frame_lock:
            frame = None if self.latest_frame is None else self.latest_frame.copy()

        if frame is None:
            self._show_toast("Sem imagem da câmera", duration=2.0)
            return

        filename = f"foto_{datetime.now():%Y%m%d_%H%M%S}.png"
        filepath = self.photos_dir / filename
        ok = cv2.imwrite(str(filepath), frame, [cv2.IMWRITE_PNG_COMPRESSION, 1])

        if ok:
            self.photo_count = self._count_saved_photos()
            self.flash_until = time.perf_counter() + 0.14
            self._overlay_cache_key = None
            self._show_toast(f"Foto salva ({frame.shape[1]}x{frame.shape[0]})", duration=1.8)
        else:
            self._show_toast("Erro ao salvar foto", duration=2.2)

    def open_photos_folder(self) -> None:
        self.photos_dir.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            os.startfile(str(self.photos_dir))
        else:
            subprocess.Popen(["xdg-open", str(self.photos_dir)])

    def _update_hover_state(self) -> None:
        if self.menu_open or self._drag_mode is not None:
            self.is_hovering = True
            return

        px, py = self.root.winfo_pointerxy()
        wx = self.root.winfo_rootx()
        wy = self.root.winfo_rooty()
        inside = wx <= px <= wx + self.widget_w and wy <= py <= wy + self.widget_h
        if not inside:
            self.is_hovering = False
            self.hover_button = None
        else:
            self.is_hovering = True

    def _fit_cover_bgr(self, frame, target_w: int, target_h: int):
        src_h, src_w = frame.shape[:2]
        scale = max(target_w / src_w, target_h / src_h)
        resized_w = max(target_w, int(round(src_w * scale)))
        resized_h = max(target_h, int(round(src_h * scale)))
        interp = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LINEAR
        resized = cv2.resize(frame, (resized_w, resized_h), interpolation=interp)

        x0 = (resized_w - target_w) // 2
        y0 = (resized_h - target_h) // 2
        return resized[y0 : y0 + target_h, x0 : x0 + target_w]

    def _get_hover_overlay(self, w: int, h: int) -> Image.Image:
        fps_int = int(round(self.current_fps))
        res_label = f"{self.current_res[0]}x{self.current_res[1]} • {fps_int} FPS" if self.current_res[0] else ""
        key = (w, h, self.hover_button, self.is_pinned, self.photo_count, res_label)
        if self._overlay_cache_key == key and self._overlay_cache_rgba is not None:
            return self._overlay_cache_rgba

        overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        self._hitboxes = {}

        # 1. Barra inferior translúcida (estilo referência)
        bar_h = self.BOTTOM_BAR_H
        bar_y = h - bar_h
        draw.rectangle([0, bar_y, w, h], fill=(24, 24, 28, 212))
        draw.line([(0, bar_y), (w, bar_y)], fill=(255, 255, 255, 26), width=1)

        cy = bar_y + bar_h // 2

        # Botão Câmera (esquerda 1)
        cam_cx = 28
        self._hitboxes["camera"] = (cam_cx - 18, cy - 18, cam_cx + 18, cy + 18)
        if self.hover_button == "camera":
            draw.rounded_rectangle(self._hitboxes["camera"], radius=8, fill=(255, 255, 255, 28))
        self._draw_camera_icon(draw, cam_cx, cy, (235, 238, 245, 235))

        # Botão Configurações / Engrenagem (esquerda 2)
        gear_cx = 68
        self._hitboxes["settings"] = (gear_cx - 18, cy - 18, gear_cx + 18, cy + 18)
        if self.hover_button == "settings":
            draw.rounded_rectangle(self._hitboxes["settings"], radius=8, fill=(255, 255, 255, 28))
        self._draw_gear_icon(draw, gear_cx, cy, (235, 238, 245, 235))

        # Botão central "Tirar Foto" (pílula com borda clara)
        btn_w = min(132, max(96, w - 210))
        btn_h = 34
        bx1 = (w - btn_w) // 2
        by1 = cy - btn_h // 2
        bx2 = bx1 + btn_w
        by2 = by1 + btn_h
        self._hitboxes["capture"] = (bx1, by1, bx2, by2)
        btn_fill = (255, 255, 255, 36) if self.hover_button == "capture" else (34, 34, 40, 210)
        btn_outline = (255, 255, 255, 230) if self.hover_button == "capture" else (212, 214, 222, 195)
        draw.rounded_rectangle([bx1, by1, bx2, by2], radius=10, fill=btn_fill, outline=btn_outline, width=2)
        draw.text((w // 2, cy), "Tirar Foto", fill=(255, 255, 255, 248), font=self._font_btn, anchor="mm")

        # Botão Galeria / Fotos (direita) com badge contador
        gal_cx = w - 34
        self._hitboxes["gallery"] = (gal_cx - 18, cy - 18, gal_cx + 18, cy + 18)
        if self.hover_button == "gallery":
            draw.rounded_rectangle(self._hitboxes["gallery"], radius=8, fill=(255, 255, 255, 28))
        self._draw_gallery_icon(draw, gal_cx, cy, (235, 238, 245, 235))
        if self.photo_count > 0:
            badge_text = str(self.photo_count) if self.photo_count < 100 else "99+"
            bx = gal_cx + 10
            by = cy + 8
            r = 8 if len(badge_text) <= 2 else 10
            draw.ellipse([bx - r, by - r, bx + r, by + r], fill=(64, 68, 82, 245), outline=(24, 24, 28, 255), width=1)
            draw.text((bx, by), badge_text, fill=(255, 255, 255, 255), font=self._font_badge, anchor="mm")

        # 2. Controles sutis no topo (só aparecem no hover)
        if res_label and w >= 380:
            pill_w = min(150, len(res_label) * 7 + 16)
            draw.rounded_rectangle([12, 10, 12 + pill_w, 32], radius=8, fill=(18, 18, 22, 175))
            draw.text((12 + pill_w // 2, 21), res_label, fill=(210, 216, 228, 230), font=self._font_small, anchor="mm")

        # Botão Fechar (canto superior direito)
        close_box = (w - 36, 10, w - 10, 34)
        self._hitboxes["close"] = close_box
        close_bg = (220, 38, 38, 220) if self.hover_button == "close" else (18, 18, 22, 175)
        draw.rounded_rectangle(close_box, radius=7, fill=close_bg)
        ccx, ccy = (close_box[0] + close_box[2]) // 2, (close_box[1] + close_box[3]) // 2
        draw.line([(ccx - 4, ccy - 4), (ccx + 4, ccy + 4)], fill=(255, 255, 255, 240), width=2)
        draw.line([(ccx + 4, ccy - 4), (ccx - 4, ccy + 4)], fill=(255, 255, 255, 240), width=2)

        # Botão Fixar no topo (ao lado do fechar)
        pin_box = (w - 68, 10, w - 42, 34)
        self._hitboxes["pin"] = pin_box
        if self.is_pinned:
            pin_bg = (217, 119, 6, 230) if self.hover_button != "pin" else (245, 158, 11, 240)
        else:
            pin_bg = (55, 58, 72, 210) if self.hover_button == "pin" else (18, 18, 22, 175)
        draw.rounded_rectangle(pin_box, radius=7, fill=pin_bg)
        pcx, pcy = (pin_box[0] + pin_box[2]) // 2, (pin_box[1] + pin_box[3]) // 2
        self._draw_pin_icon(draw, pcx, pcy, (255, 255, 255, 245))

        self._overlay_cache_key = key
        self._overlay_cache_rgba = overlay
        return overlay

    @staticmethod
    def _draw_camera_icon(draw: ImageDraw.ImageDraw, cx: int, cy: int, color: tuple) -> None:
        draw.rounded_rectangle([cx - 10, cy - 6, cx + 10, cy + 7], radius=3, outline=color, width=2)
        draw.line([(cx - 5, cy - 6), (cx - 3, cy - 9), (cx + 3, cy - 9), (cx + 5, cy - 6)], fill=color, width=2)
        draw.ellipse([cx - 4, cy - 3, cx + 4, cy + 5], outline=color, width=2)

    @staticmethod
    def _draw_gear_icon(draw: ImageDraw.ImageDraw, cx: int, cy: int, color: tuple) -> None:
        draw.ellipse([cx - 6, cy - 6, cx + 6, cy + 6], outline=color, width=2)
        draw.ellipse([cx - 2, cy - 2, cx + 2, cy + 2], outline=color, width=2)
        for angle_deg in range(0, 360, 45):
            rad = math.radians(angle_deg)
            x1 = cx + int(round(math.cos(rad) * 6.5))
            y1 = cy + int(round(math.sin(rad) * 6.5))
            x2 = cx + int(round(math.cos(rad) * 9.5))
            y2 = cy + int(round(math.sin(rad) * 9.5))
            draw.line([(x1, y1), (x2, y2)], fill=color, width=2)

    @staticmethod
    def _draw_gallery_icon(draw: ImageDraw.ImageDraw, cx: int, cy: int, color: tuple) -> None:
        draw.rounded_rectangle([cx - 10, cy - 8, cx + 10, cy + 8], radius=3, outline=color, width=2)
        draw.ellipse([cx - 6, cy - 5, cx - 3, cy - 2], fill=color)
        draw.line([(cx - 8, cy + 5), (cx - 2, cy - 1), (cx + 2, cy + 3), (cx + 5, cy), (cx + 8, cy + 5)], fill=color, width=2)

    @staticmethod
    def _draw_pin_icon(draw: ImageDraw.ImageDraw, cx: int, cy: int, color: tuple) -> None:
        draw.line([(cx - 4, cy - 5), (cx + 4, cy - 5)], fill=color, width=2)
        draw.polygon([(cx - 3, cy - 4), (cx + 3, cy - 4), (cx + 4, cy + 1), (cx - 4, cy + 1)], outline=color)
        draw.line([(cx, cy + 1), (cx, cy + 6)], fill=color, width=2)

    def _render_loop(self) -> None:
        if not self.running:
            return

        self._update_hover_state()
        now = time.perf_counter()

        frame_to_show = None
        with self.frame_lock:
            if self.latest_frame is not None:
                frame_to_show = self.latest_frame
                new_frame = self.frame_id != self.last_rendered_id
                self.last_rendered_id = self.frame_id
            else:
                new_frame = False

        w, h = self.widget_w, self.widget_h
        hover_changed = self.is_hovering != self._was_hovering
        self._was_hovering = self.is_hovering
        need_redraw = (
            new_frame
            or hover_changed
            or self.is_hovering
            or self.menu_open
            or now < self.toast_until
            or now < self.flash_until
        )

        if need_redraw:
            if frame_to_show is not None:
                bgr = self._fit_cover_bgr(frame_to_show, w, h)
                rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                base_img = Image.fromarray(rgb)
            else:
                base_img = Image.new("RGB", (w, h), (18, 18, 22))

            if now < self.flash_until:
                white = Image.new("RGB", (w, h), (255, 255, 255))
                base_img = Image.blend(base_img, white, 0.45)

            if self.is_hovering or self.menu_open:
                overlay = self._get_hover_overlay(w, h)
                base_img = Image.alpha_composite(base_img.convert("RGBA"), overlay).convert("RGB")

            if now < self.toast_until and self.toast_text:
                rgba = base_img.convert("RGBA")
                tdraw = ImageDraw.Draw(rgba)
                tw = min(w - 40, len(self.toast_text) * 7 + 26)
                ty = 46 if (self.is_hovering or self.menu_open) else 16
                tdraw.rounded_rectangle([(w - tw) // 2, ty, (w + tw) // 2, ty + 28], radius=9, fill=(18, 18, 22, 215))
                tdraw.text((w // 2, ty + 14), self.toast_text, fill=(255, 255, 255, 245), font=self._font_small, anchor="mm")
                base_img = rgba.convert("RGB")

            self.photo_image = ImageTk.PhotoImage(image=base_img)
            self.canvas.configure(image=self.photo_image)

        self.root.after(10, self._render_loop)

    def on_close(self) -> None:
        self.running = False
        self._stop_capture_thread()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    CameraWidgetApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
