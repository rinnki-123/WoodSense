# -*- coding: utf-8 -*-
"""
WoodSense - Transparent Wood Cadmium Color Screening
Desktop GUI for paired-image color comparison.

Workflow:
1. Open one photograph containing a 0 uM uninduced control and an unknown sample.
2. Select the 0 uM control ROI.
3. Select the unknown-sample ROI.
4. Analyze the CIEDE2000 color difference (Delta E 00).
5. The GUI displays:
   - CADMIUM DETECTED
   - CADMIUM NOT DETECTED

The default threshold (19.6) is provisional and must be independently validated.
This program performs color-response screening; it does not quantify Cd concentration.
All user-interface text and result messages are in English.
"""

import csv
import math
import sys
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

try:
    import cv2
    import numpy as np
    from PIL import Image, ImageTk, ImageDraw
except ImportError as exc:
    print("Missing package:", exc)
    print("Run: python -m pip install -r requirements.txt")
    input("Press Enter to exit...")
    sys.exit(1)


APP_TITLE = "WoodSense | Transparent Wood Cadmium Detection System"
DEFAULT_THRESHOLD = 19.6
CANVAS_WIDTH = 760
CANVAS_HEIGHT = 570
FONT = "Segoe UI"


def roi_lab_median(bgr_image, roi):
    """Extract median CIELAB color from the central 70% of an ROI."""
    x, y, w, h = [int(v) for v in roi]
    if w < 12 or h < 12:
        raise ValueError("The selected region is too small. Please select the wood sample only.")

    crop = bgr_image[y:y + h, x:x + w]
    if crop.size == 0:
        raise ValueError("Invalid selection. Please select the region again.")

    mx, my = int(w * 0.15), int(h * 0.15)
    if w - 2 * mx >= 5 and h - 2 * my >= 5:
        crop = crop[my:h - my, mx:w - mx]

    lab = cv2.cvtColor(crop, cv2.COLOR_BGR2LAB).astype(np.float32)
    lab[:, :, 0] *= 100.0 / 255.0
    lab[:, :, 1] -= 128.0
    lab[:, :, 2] -= 128.0
    return np.median(lab.reshape(-1, 3), axis=0)


def delta_e_2000(lab1, lab2):
    """CIEDE2000 color difference."""
    L1, a1, b1 = map(float, lab1)
    L2, a2, b2 = map(float, lab2)

    C1 = math.sqrt(a1 * a1 + b1 * b1)
    C2 = math.sqrt(a2 * a2 + b2 * b2)
    C_bar = (C1 + C2) / 2.0
    G = 0.5 * (1.0 - math.sqrt(C_bar**7 / (C_bar**7 + 25.0**7))) if C_bar else 0.0

    a1p = (1.0 + G) * a1
    a2p = (1.0 + G) * a2
    C1p = math.sqrt(a1p * a1p + b1 * b1)
    C2p = math.sqrt(a2p * a2p + b2 * b2)

    def hue(a, b):
        if a == 0 and b == 0:
            return 0.0
        return math.degrees(math.atan2(b, a)) % 360.0

    h1p, h2p = hue(a1p, b1), hue(a2p, b2)
    dLp = L2 - L1
    dCp = C2p - C1p

    if C1p * C2p == 0:
        dhp = 0.0
    else:
        diff = h2p - h1p
        if abs(diff) <= 180:
            dhp = diff
        elif diff > 180:
            dhp = diff - 360
        else:
            dhp = diff + 360

    dHp = 2.0 * math.sqrt(C1p * C2p) * math.sin(math.radians(dhp / 2.0))
    Lbarp = (L1 + L2) / 2.0
    Cbarp = (C1p + C2p) / 2.0

    if C1p * C2p == 0:
        hbarp = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        hbarp = (h1p + h2p) / 2.0
    elif h1p + h2p < 360:
        hbarp = (h1p + h2p + 360.0) / 2.0
    else:
        hbarp = (h1p + h2p - 360.0) / 2.0

    T = (
        1.0
        - 0.17 * math.cos(math.radians(hbarp - 30.0))
        + 0.24 * math.cos(math.radians(2.0 * hbarp))
        + 0.32 * math.cos(math.radians(3.0 * hbarp + 6.0))
        - 0.20 * math.cos(math.radians(4.0 * hbarp - 63.0))
    )
    delta_theta = 30.0 * math.exp(-(((hbarp - 275.0) / 25.0) ** 2))
    R_C = 2.0 * math.sqrt(Cbarp**7 / (Cbarp**7 + 25.0**7)) if Cbarp else 0.0
    S_L = 1.0 + (0.015 * ((Lbarp - 50.0) ** 2)) / math.sqrt(
        20.0 + (Lbarp - 50.0) ** 2
    )
    S_C = 1.0 + 0.045 * Cbarp
    S_H = 1.0 + 0.015 * Cbarp * T
    R_T = -math.sin(math.radians(2.0 * delta_theta)) * R_C

    vL = dLp / S_L
    vC = dCp / S_C
    vH = dHp / S_H
    value = vL*vL + vC*vC + vH*vH + R_T*vC*vH
    return math.sqrt(max(value, 0.0))


class WoodSenseApp:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("1180x790")
        self.root.minsize(1020, 700)
        self.root.configure(bg="#F3F5F7")

        self.image_path = None
        self.original_bgr = None
        self.original_pil = None
        self.preview_photo = None
        self.scale = 1.0
        self.offset_x = 0
        self.offset_y = 0
        self.control_roi = None
        self.sample_roi = None
        self.selection_mode = None
        self.drag_start = None
        self.current_rect_id = None
        self.result_data = None
        self.displayed_rects = {}

        self.threshold_var = tk.StringVar(value=str(DEFAULT_THRESHOLD))
        self.status_var = tk.StringVar(value="Open a photo containing both the 0 µM control and the unknown sample.")
        self.control_var = tk.StringVar(value="Not selected")
        self.sample_var = tk.StringVar(value="Not selected")

        self._setup_style()
        self._build_ui()
        self._bind_canvas()

    def _setup_style(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TButton", font=(FONT, 10), padding=(12, 8))
        style.configure("Accent.TButton", font=(FONT, 10, "bold"),
                        padding=(14, 9), background="#245B8F", foreground="white")
        style.map("Accent.TButton",
                  background=[("active", "#19466F"), ("disabled", "#AAB5BF")],
                  foreground=[("disabled", "#F4F4F4")])
        style.configure("TLabel", font=(FONT, 10), background="#F3F5F7",
                        foreground="#263445")
        style.configure("Card.TLabelframe", background="white", padding=12)
        style.configure("Card.TLabelframe.Label", font=(FONT, 11, "bold"),
                        background="white", foreground="#263445")

    def _build_ui(self):
        header = tk.Frame(self.root, bg="#17324D", height=78)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="WoodSense", bg="#17324D", fg="white",
                 font=(FONT, 21, "bold")).pack(anchor="w", padx=24, pady=(12, 0))
        tk.Label(header, text="Transparent Wood Cadmium Detection  |  Digital Colorimetric Screening",
                 bg="#17324D", fg="#D7E3EF", font=(FONT, 9)).pack(anchor="w", padx=26)

        main = tk.Frame(self.root, bg="#F3F5F7")
        main.pack(fill="both", expand=True, padx=18, pady=16)

        left = tk.Frame(main, bg="#F3F5F7")
        left.pack(side="left", fill="both", expand=True, padx=(0, 12))

        right = tk.Frame(main, bg="#F3F5F7", width=330)
        right.pack(side="right", fill="y")
        right.pack_propagate(False)

        image_card = tk.LabelFrame(left, text="  Image Import & ROI Selection  ",
                                   bg="white", fg="#263445",
                                   font=(FONT, 11, "bold"), bd=1, relief="solid",
                                   padx=12, pady=10)
        image_card.pack(fill="both", expand=True)

        toolbar = tk.Frame(image_card, bg="white")
        toolbar.pack(fill="x", pady=(0, 8))
        ttk.Button(toolbar, text="Open Image", command=self.open_image).pack(side="left")
        ttk.Button(toolbar, text="Clear Selections", command=self.clear_rois).pack(side="left", padx=8)
        self.file_label = tk.Label(toolbar, text="No image loaded", bg="white",
                                   fg="#718096", font=(FONT, 9))
        self.file_label.pack(side="left", padx=10)

        self.canvas = tk.Canvas(image_card, bg="#E9EDF1", highlightthickness=0,
                                width=CANVAS_WIDTH, height=CANVAS_HEIGHT,
                                cursor="crosshair")
        self.canvas.pack(fill="both", expand=True)

        hint = tk.Label(image_card,
                        text="Instructions: Select the 0 µM control first, then select the unknown sample by dragging on the image.",
                        bg="white", fg="#64748B", font=(FONT, 9), anchor="w")
        hint.pack(fill="x", pady=(8, 0))

        select_card = tk.LabelFrame(right, text="  Analysis Settings  ",
                                    bg="white", fg="#263445",
                                    font=(FONT, 11, "bold"), bd=1, relief="solid",
                                    padx=12, pady=12)
        select_card.pack(fill="x", pady=(0, 12))

        ttk.Button(select_card, text="1. Select 0 µM Control",
                   command=lambda: self.set_selection_mode("control")).pack(fill="x")
        tk.Label(select_card, textvariable=self.control_var, bg="white",
                 fg="#17804A", font=(FONT, 9), anchor="w").pack(fill="x", pady=(4, 10))

        ttk.Button(select_card, text="2. Select Unknown Sample",
                   command=lambda: self.set_selection_mode("sample")).pack(fill="x")
        tk.Label(select_card, textvariable=self.sample_var, bg="white",
                 fg="#B45309", font=(FONT, 9), anchor="w").pack(fill="x", pady=(4, 12))

        tk.Label(select_card, text="Decision Threshold (ΔE00)", bg="white",
                 fg="#475569", font=(FONT, 9)).pack(anchor="w")
        threshold_row = tk.Frame(select_card, bg="white")
        threshold_row.pack(fill="x", pady=(4, 10))
        self.threshold_entry = ttk.Entry(threshold_row, textvariable=self.threshold_var, width=10)
        self.threshold_entry.pack(side="left")
        tk.Label(threshold_row, text="Default: 19.6 (provisional)", bg="white",
                 fg="#94A3B8", font=(FONT, 8)).pack(side="left", padx=8)

        ttk.Button(select_card, text="Start Analysis", style="Accent.TButton",
                   command=self.analyze).pack(fill="x", pady=(2, 0))

        result_card = tk.LabelFrame(right, text="  Detection Result  ",
                                    bg="white", fg="#263445",
                                    font=(FONT, 11, "bold"), bd=1, relief="solid",
                                    padx=14, pady=14)
        result_card.pack(fill="x", pady=(0, 12))

        self.result_title = tk.Label(result_card, text="Awaiting analysis",
                                     bg="#EEF2F6", fg="#64748B",
                                     font=(FONT, 18, "bold"), pady=18,
                                     wraplength=275)
        self.result_title.pack(fill="x", pady=(0, 12))

        metrics = tk.Frame(result_card, bg="white")
        metrics.pack(fill="x")
        self.delta_label = tk.Label(metrics, text="Delta E 00\n—",
                                    bg="#F1F5F9", fg="#1E293B",
                                    font=(FONT, 13, "bold"), padx=10, pady=10)
        self.delta_label.pack(side="left", fill="both", expand=True, padx=(0, 5))
        self.cutoff_label = tk.Label(metrics, text="Threshold\n19.6",
                                     bg="#F1F5F9", fg="#1E293B",
                                     font=(FONT, 13, "bold"), padx=10, pady=10)
        self.cutoff_label.pack(side="left", fill="both", expand=True, padx=(5, 0))

        self.result_note = tk.Label(
            result_card,
            text="This is a color-response screening result, not a quantitative measurement of cadmium concentration.",
            bg="white", fg="#64748B", font=(FONT, 8), wraplength=280,
            justify="left"
        )
        self.result_note.pack(fill="x", pady=(12, 0))

        export_card = tk.LabelFrame(right, text="  Export & Records  ",
                                    bg="white", fg="#263445",
                                    font=(FONT, 11, "bold"), bd=1, relief="solid",
                                    padx=12, pady=12)
        export_card.pack(fill="x")
        ttk.Button(export_card, text="Save Annotated Image", command=self.save_marked_image).pack(fill="x")
        ttk.Button(export_card, text="Export Results to CSV", command=self.export_csv).pack(fill="x", pady=(8, 0))

        footer = tk.Frame(self.root, bg="#E7ECF1", height=34)
        footer.pack(fill="x", side="bottom")
        footer.pack_propagate(False)
        tk.Label(footer, textvariable=self.status_var, bg="#E7ECF1",
                 fg="#526173", font=(FONT, 9), anchor="w").pack(fill="both", padx=18)

    def _bind_canvas(self):
        self.canvas.bind("<ButtonPress-1>", self.on_mouse_down)
        self.canvas.bind("<B1-Motion>", self.on_mouse_move)
        self.canvas.bind("<ButtonRelease-1>", self.on_mouse_up)

    def open_image(self):
        path = filedialog.askopenfilename(
            title="Select Detection Image",
            filetypes=[("Image files", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff"),
                       ("All files", "*.*")]
        )
        if not path:
            return
        try:
            pil = Image.open(path).convert("RGB")
            self.original_pil = pil
            self.original_bgr = cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)
            self.image_path = Path(path)
            self.control_roi = None
            self.sample_roi = None
            self.result_data = None
            self.control_var.set("Not selected")
            self.sample_var.set("Not selected")
            self._reset_result()
            self.file_label.config(text=self.image_path.name)
            self.render_image()
            self.status_var.set("Image loaded. Select the 0 µM control first, then select the unknown sample.")
        except Exception as exc:
            messagebox.showerror("Image Load Error", str(exc))

    def render_image(self):
        if self.original_pil is None:
            return
        self.canvas.delete("all")
        cw = max(self.canvas.winfo_width(), CANVAS_WIDTH)
        ch = max(self.canvas.winfo_height(), CANVAS_HEIGHT)
        iw, ih = self.original_pil.size
        self.scale = min((cw - 24) / iw, (ch - 24) / ih, 1.0)
        disp_w = max(1, int(iw * self.scale))
        disp_h = max(1, int(ih * self.scale))
        self.offset_x = (cw - disp_w) // 2
        self.offset_y = (ch - disp_h) // 2
        resized = self.original_pil.resize((disp_w, disp_h), Image.Resampling.LANCZOS)
        self.preview_photo = ImageTk.PhotoImage(resized)
        self.canvas.create_image(self.offset_x, self.offset_y,
                                 image=self.preview_photo, anchor="nw", tags="photo")
        self._redraw_rois()

    def _redraw_rois(self):
        self.canvas.delete("roi")
        for roi, color, label in [
            (self.control_roi, "#16A34A", "0 µM CONTROL"),
            (self.sample_roi, "#EA580C", "UNKNOWN SAMPLE")
        ]:
            if roi is None:
                continue
            x, y, w, h = roi
            x1 = self.offset_x + x * self.scale
            y1 = self.offset_y + y * self.scale
            x2 = self.offset_x + (x + w) * self.scale
            y2 = self.offset_y + (y + h) * self.scale
            self.canvas.create_rectangle(x1, y1, x2, y2, outline=color,
                                         width=3, tags="roi")
            self.canvas.create_text(x1 + 4, max(self.offset_y + 10, y1 - 10),
                                    text=label, fill=color, anchor="sw",
                                    font=(FONT, 9, "bold"), tags="roi")

    def set_selection_mode(self, mode):
        if self.original_pil is None:
            messagebox.showinfo("Notice", "Please open an image first.")
            return
        self.selection_mode = mode
        if mode == "control":
            self.status_var.set("Select the 0 µM control: click and drag over the control wood sample.")
        else:
            self.status_var.set("Select the unknown sample: click and drag over the sample.")

    def _canvas_to_image(self, cx, cy):
        x = (cx - self.offset_x) / self.scale
        y = (cy - self.offset_y) / self.scale
        iw, ih = self.original_pil.size
        return min(max(x, 0), iw), min(max(y, 0), ih)

    def on_mouse_down(self, event):
        if self.selection_mode is None or self.original_pil is None:
            return
        image_w, image_h = self.original_pil.size
        right_edge = self.offset_x + image_w * self.scale
        bottom_edge = self.offset_y + image_h * self.scale
        if not (self.offset_x <= event.x <= right_edge and
                self.offset_y <= event.y <= bottom_edge):
            self.status_var.set("Please select the wood within the photo, not the surrounding background.")
            return
        ix, iy = self._canvas_to_image(event.x, event.y)
        self.drag_start = (ix, iy)
        if self.current_rect_id:
            self.canvas.delete(self.current_rect_id)
        self.current_rect_id = self.canvas.create_rectangle(
            event.x, event.y, event.x, event.y,
            outline="#2563EB", width=2, dash=(5, 3)
        )

    def on_mouse_move(self, event):
        if self.drag_start is None or self.current_rect_id is None:
            return
        sx = self.offset_x + self.drag_start[0] * self.scale
        sy = self.offset_y + self.drag_start[1] * self.scale
        self.canvas.coords(self.current_rect_id, sx, sy, event.x, event.y)

    def on_mouse_up(self, event):
        if self.drag_start is None or self.selection_mode is None:
            return
        x0, y0 = self.drag_start
        x1, y1 = self._canvas_to_image(event.x, event.y)
        self.drag_start = None
        if self.current_rect_id:
            self.canvas.delete(self.current_rect_id)
            self.current_rect_id = None

        left, right = sorted((int(round(x0)), int(round(x1))))
        top, bottom = sorted((int(round(y0)), int(round(y1))))
        w, h = right - left, bottom - top
        if w < 12 or h < 12:
            self.status_var.set("The selection is too small. Please select the main body of the wood sample.")
            return

        roi = (left, top, w, h)
        if self.selection_mode == "control":
            self.control_roi = roi
            self.control_var.set(f"Selected: {w} × {h} px")
        else:
            self.sample_roi = roi
            self.sample_var.set(f"Selected: {w} × {h} px")

        self.selection_mode = None
        self._redraw_rois()
        self.status_var.set("Selection saved. After selecting both regions, click Start Analysis.")

    def clear_rois(self):
        self.control_roi = None
        self.sample_roi = None
        self.control_var.set("Not selected")
        self.sample_var.set("Not selected")
        self.selection_mode = None
        self.result_data = None
        self._reset_result()
        self._redraw_rois()
        self.status_var.set("Selections cleared. Select the control and unknown sample again.")

    def _reset_result(self):
        self.result_title.config(text="Awaiting analysis", bg="#EEF2F6", fg="#64748B")
        self.delta_label.config(text="Delta E 00\n—")
        try:
            threshold = float(self.threshold_var.get())
        except ValueError:
            threshold = DEFAULT_THRESHOLD
        self.cutoff_label.config(text=f"Threshold\n{threshold:g}")

    def analyze(self):
        if self.original_bgr is None:
            messagebox.showinfo("Notice", "Please open an image first.")
            return
        if self.control_roi is None or self.sample_roi is None:
            messagebox.showinfo("Notice", "Please select both the 0 µM control and the unknown sample.")
            return
        try:
            threshold = float(self.threshold_var.get())
            if threshold < 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Invalid Threshold", "Please enter a number greater than or equal to 0.")
            return

        try:
            control_lab = roi_lab_median(self.original_bgr, self.control_roi)
            sample_lab = roi_lab_median(self.original_bgr, self.sample_roi)
            de00 = delta_e_2000(control_lab, sample_lab)
            positive = de00 >= threshold

            if positive:
                title = "CADMIUM DETECTED"
                bg, fg = "#E5F5EC", "#147A43"
            else:
                title = "CADMIUM NOT DETECTED"
                bg, fg = "#EEF2F6", "#475569"

            self.result_title.config(text=title, bg=bg, fg=fg)
            self.delta_label.config(text=f"ΔE00\n{de00:.1f}")
            self.cutoff_label.config(text=f"Threshold\n{threshold:g}")
            self.result_data = {
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "image": str(self.image_path),
                "delta_e00": de00,
                "threshold": threshold,
                "result": title,
                "control_roi": self.control_roi,
                "sample_roi": self.sample_roi,
            }
            self.status_var.set(f"Analysis complete: {title}. Delta E 00 = {de00:.1f}")
            messagebox.showinfo("Detection Result", f"{title}\n\nDelta E 00: {de00:.1f}\nDecision threshold: {threshold:g}")
        except Exception as exc:
            messagebox.showerror("Analysis Error", str(exc))

    def _annotated_bgr(self):
        if self.original_bgr is None:
            return None
        marked = self.original_bgr.copy()
        if self.control_roi:
            x, y, w, h = self.control_roi
            cv2.rectangle(marked, (x, y), (x+w, y+h), (60, 180, 75), 4)
            cv2.putText(marked, "0 uM CONTROL", (x, max(28, y-10)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (60, 180, 75), 2)
        if self.sample_roi:
            x, y, w, h = self.sample_roi
            cv2.rectangle(marked, (x, y), (x+w, y+h), (0, 130, 255), 4)
            cv2.putText(marked, "UNKNOWN SAMPLE", (x, max(28, y-10)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 130, 255), 2)
        return marked

    def save_marked_image(self):
        if self.original_bgr is None:
            messagebox.showinfo("Notice", "Please open an image first.")
            return
        default_name = "wood_sample_annotated.jpg"
        if self.image_path:
            default_name = self.image_path.stem + "_annotated.jpg"
        path = filedialog.asksaveasfilename(
            title="Save Annotated Image",
            initialfile=default_name,
            defaultextension=".jpg",
            filetypes=[("JPEG", "*.jpg"), ("PNG", "*.png")]
        )
        if not path:
            return
        marked = self._annotated_bgr()
        ext = Path(path).suffix.lower()
        if ext not in (".jpg", ".jpeg", ".png"):
            ext = ".jpg"
            path += ext
        ok, encoded = cv2.imencode(ext, marked)
        if ok:
            encoded.tofile(path)
            messagebox.showinfo("Saved", f"Annotated image saved to:\n{path}")

    def export_csv(self):
        if self.result_data is None:
            messagebox.showinfo("Notice", "Please complete an analysis before exporting results.")
            return
        path = filedialog.asksaveasfilename(
            title="Export Detection Record",
            initialfile="woodsense_detection_results.csv",
            defaultextension=".csv",
            filetypes=[("CSV", "*.csv")]
        )
        if not path:
            return
        row = self.result_data
        file_exists = Path(path).exists()
        with open(path, "a", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            if not file_exists:
                writer.writerow(["Timestamp", "Image Path", "Delta E 00", "Decision Threshold", "Detection Result"])
            writer.writerow([row["timestamp"], row["image"],
                             f'{row["delta_e00"]:.2f}', row["threshold"], row["result"]])
        messagebox.showinfo("Export Complete", f"Detection record exported to:\n{path}")


def main():
    root = tk.Tk()
    app = WoodSenseApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
