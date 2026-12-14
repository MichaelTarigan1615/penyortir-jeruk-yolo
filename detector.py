import cv2
import numpy as np
from ultralytics import YOLO
from config import AppConfig


class OrangeDetector:
    COLORS = {
        0: (74, 163, 22),
        1: (8, 179, 234),
        2: (22, 115, 249),
    }

    LABELS = {
        0: "Mentah",
        1: "Setengah Matang",
        2: "Matang",
    }

    SHORT_LABELS = {
        0: "Mentah",
        1: "Setengah",
        2: "Matang",
    }

    def __init__(self, config: AppConfig):
        self.config = config
        self.model = YOLO(config.model_path)

    def _extract_rgb(self, frame: np.ndarray, mask: np.ndarray, coords):
        x1, y1, x2, y2 = coords
        roi = frame[max(0, y1):max(1, y2), max(0, x1):max(1, x2)]
        if roi.size == 0:
            return 0, 0, 0

        if mask is not None:
            roi_mask = mask[max(0, y1):max(1, y2), max(0, x1):max(1, x2)]
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
            eroded = cv2.erode(roi_mask, kernel, iterations=1)
            active_mask = eroded if cv2.countNonZero(eroded) > 30 else roi_mask
        else:
            active_mask = np.full(roi.shape[:2], 255, dtype=np.uint8)

        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        valid_color = cv2.inRange(hsv, np.array([0, 40, 35]), np.array([179, 255, 248]))
        combined = cv2.bitwise_and(active_mask, valid_color)

        if cv2.countNonZero(combined) > 20:
            mean_bgr = cv2.mean(roi, mask=combined)
        elif cv2.countNonZero(active_mask) > 0:
            mean_bgr = cv2.mean(roi, mask=active_mask)
        else:
            mean_bgr = cv2.mean(roi)

        return int(mean_bgr[2]), int(mean_bgr[1]), int(mean_bgr[0])

    def _classify_fruit(self, r_val: int, g_val: int, b_val: int, diameter: float):
        if diameter < self.config.batas_sedang:
            ukuran = "Kecil"
        elif diameter <= self.config.batas_besar:
            ukuran = "Sedang"
        else:
            ukuran = "Besar"

        rg_ratio = r_val / float(max(1, g_val))

        if r_val >= self.config.r_min_matang and rg_ratio >= self.config.rg_ratio_matang and r_val > b_val:
            kategori = 2
            if ukuran == "Besar":
                grade = "Grade A"
                status_sortir = "Wadah 3 · Grade A"
            elif ukuran == "Sedang":
                grade = "Grade B"
                status_sortir = "Wadah 3 · Grade B"
            else:
                grade = "Grade C"
                status_sortir = "Wadah 3 · Grade C"
        elif r_val >= self.config.r_min_setengah and rg_ratio >= self.config.rg_ratio_setengah and r_val > b_val:
            kategori = 1
            grade = "Tunda"
            status_sortir = "Wadah 2 · Pematangan"
        else:
            kategori = 0
            grade = "Reject"
            status_sortir = "Wadah 1 · Reject"

        return kategori, self.LABELS[kategori], self.SHORT_LABELS[kategori], ukuran, grade, status_sortir

    def _extract_polygon(self, mask: np.ndarray):
        if mask is None:
            return []
        cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not cnts:
            return []
        largest = max(cnts, key=cv2.contourArea)
        epsilon = 0.012 * cv2.arcLength(largest, True)
        approx = cv2.approxPolyDP(largest, epsilon, True)
        return [[int(pt[0][0]), int(pt[0][1])] for pt in approx]

    def _filter_items(self, raw_items):
        if len(raw_items) <= 1:
            return raw_items

        filtered = []
        for i, item_a in enumerate(raw_items):
            ax1, ay1, ax2, ay2 = item_a["coords"]
            area_a = max(1, (ax2 - ax1) * (ay2 - ay1))
            contained_smaller = 0
            duplicate_of_better = False

            for j, item_b in enumerate(raw_items):
                if i == j:
                    continue
                bx1, by1, bx2, by2 = item_b["coords"]
                area_b = max(1, (bx2 - bx1) * (by2 - by1))

                ix1 = max(ax1, bx1)
                iy1 = max(ay1, by1)
                ix2 = min(ax2, bx2)
                iy2 = min(ay2, by2)
                inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
                union = area_a + area_b - inter
                iou = inter / float(max(1, union))

                if iou > 0.65 and (
                    item_b["conf"] > item_a["conf"]
                    or (item_b["conf"] == item_a["conf"] and j < i)
                ):
                    duplicate_of_better = True
                    break

                cx_b = (bx1 + bx2) / 2.0
                cy_b = (by1 + by2) / 2.0
                if area_b < area_a * 0.65 and ax1 <= cx_b <= ax2 and ay1 <= cy_b <= ay2:
                    contained_smaller += 1

            if not duplicate_of_better and contained_smaller < 2:
                filtered.append(item_a)

        return filtered if filtered else raw_items

    def _find_contour_item(self, color_mask: np.ndarray, frame_shape):
        h_img, w_img = frame_shape[:2]
        min_area = max(1200.0, h_img * w_img * 0.01)
        k_size = max(7, int(min(h_img, w_img) * 0.025) | 1)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k_size, k_size))
        cleaned = cv2.morphologyEx(color_mask, cv2.MORPH_CLOSE, kernel)
        cleaned = cv2.morphologyEx(cleaned, cv2.MORPH_OPEN, kernel)
        contours, _ = cv2.findContours(cleaned, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        best_cnt = None
        best_area = 0.0
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < min_area:
                continue
            x, y, w, h = cv2.boundingRect(cnt)
            ratio = w / float(max(1, h))
            if ratio < 0.35 or ratio > 2.8:
                continue
            if area > best_area:
                best_area = area
                best_cnt = cnt
        if best_cnt is None:
            return None
        x, y, w, h = cv2.boundingRect(best_cnt)
        seg_mask = np.zeros((h_img, w_img), dtype=np.uint8)
        cv2.drawContours(seg_mask, [best_cnt], -1, 255, -1)
        return {"coords": (x, y, x + w, y + h), "conf": 0.50, "mask": seg_mask}

    def _fallback_item(self, frame: np.ndarray):
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        orange_mask = cv2.inRange(hsv, np.array([5, 70, 60]), np.array([35, 255, 255]))
        item = self._find_contour_item(orange_mask, frame.shape)
        if item is not None:
            return item
        green_mask = cv2.inRange(hsv, np.array([36, 60, 40]), np.array([88, 255, 255]))
        return self._find_contour_item(green_mask, frame.shape)

    def _build_detection(self, frame: np.ndarray, annotated: np.ndarray, item: dict, draw: bool):
        x1, y1, x2, y2 = item["coords"]
        mask = item["mask"]
        conf = item["conf"]

        r_val, g_val, b_val = self._extract_rgb(frame, mask, item["coords"])

        mask_area = cv2.countNonZero(mask) if mask is not None else 0
        if mask_area > 0:
            px_diameter = 2.0 * np.sqrt(mask_area / np.pi)
        else:
            px_diameter = ((x2 - x1) + (y2 - y1)) / 2.0

        diameter = round(float(px_diameter) / max(1.0, self.config.px_per_cm), 2)
        kategori, kematangan, short_label, ukuran, grade, status_sortir = self._classify_fruit(
            r_val, g_val, b_val, diameter
        )
        color = self.COLORS[kategori]
        caption = f"{short_label} {diameter:.1f}cm"
        if kategori == 2:
            caption = f"{short_label} ({grade[-1]}) {diameter:.1f}cm"

        if draw and annotated is not None:
            if mask is not None:
                roi_ann = annotated[max(0, y1):max(1, y2), max(0, x1):max(1, x2)]
                roi_m = mask[max(0, y1):max(1, y2), max(0, x1):max(1, x2)] > 0
                if roi_ann.size > 0 and np.any(roi_m):
                    tinted = roi_ann.copy()
                    tinted[roi_m] = (
                        tinted[roi_m].astype(np.float32) * 0.72
                        + np.array(color, dtype=np.float32) * 0.28
                    ).astype(np.uint8)
                    annotated[max(0, y1):max(1, y2), max(0, x1):max(1, x2)] = tinted
                cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                cv2.drawContours(annotated, cnts, -1, color, 2)
            else:
                cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)

            (tw, th), _ = cv2.getTextSize(caption, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 2)
            cv2.rectangle(annotated, (x1, max(0, y1 - th - 8)), (x1 + tw + 8, y1), color, -1)
            cv2.putText(
                annotated,
                caption,
                (x1 + 4, max(th + 2, y1 - 4)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (255, 255, 255),
                1,
                cv2.LINE_AA,
            )

        return {
            "r": r_val,
            "g": g_val,
            "b": b_val,
            "diameter": diameter,
            "ukuran": ukuran,
            "kategori": kategori,
            "kematangan": kematangan,
            "short_label": short_label,
            "grade": grade,
            "status_sortir": status_sortir,
            "caption": caption,
            "confidence": round(conf, 2),
            "area": mask_area if mask_area > 0 else (x2 - x1) * (y2 - y1),
            "box": [x1, y1, x2, y2],
            "polygon": self._extract_polygon(mask) if not draw else [],
        }

    def process_frame(self, frame: np.ndarray, draw: bool = True):
        annotated = frame.copy() if draw else None
        h_img, w_img = frame.shape[:2]
        results = self.model.predict(
            frame,
            conf=self.config.conf_threshold,
            classes=self.config.target_classes,
            agnostic_nms=True,
            iou=0.45,
            retina_masks=True,
            verbose=False,
        )

        raw_items = []
        for result in results:
            masks_tensor = result.masks.data if result.masks is not None else None
            for idx, box in enumerate(result.boxes):
                coords = tuple(map(int, box.xyxy[0].tolist()))
                conf = float(box.conf[0])
                seg_mask = None
                if masks_tensor is not None and idx < len(masks_tensor):
                    m = masks_tensor[idx].cpu().numpy()
                    if m.shape[0] != h_img or m.shape[1] != w_img:
                        m = cv2.resize(m, (w_img, h_img), interpolation=cv2.INTER_NEAREST)
                    seg_mask = (m > 0.5).astype(np.uint8) * 255
                raw_items.append({"coords": coords, "conf": conf, "mask": seg_mask})

        kept_items = self._filter_items(raw_items)

        if not kept_items:
            fb = self._fallback_item(frame)
            if fb is not None:
                kept_items.append(fb)

        detections = []
        for item in kept_items:
            detections.append(self._build_detection(frame, annotated, item, draw))

        detections.sort(key=lambda d: d["confidence"], reverse=True)
        return annotated, detections