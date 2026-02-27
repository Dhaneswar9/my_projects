import os
import os
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"
try:
    from ultralytics import YOLO
    from PIL import Image
    import easyocr
    import numpy as np
    DETECTION_AVAILABLE = True
except ImportError:
    DETECTION_AVAILABLE = False
    print("Warning: YOLO/EasyOCR not installed. Running in simulation mode.")

# YOLO vehicle class IDs (COCO dataset)
VEHICLE_CLASSES = {
    2: 'car',
    3: 'motorcycle',
    5: 'bus',
    7: 'truck',
}

VEHICLE_TYPE_MAP = {
    'car': '4-wheeler',
    'motorcycle': '2-wheeler',
    'bus': '4-wheeler',
    'truck': '4-wheeler',
}


class ParkingDetector:
    def __init__(self):
        self.model = None
        self.reader = None
        if DETECTION_AVAILABLE:
            try:
                self.model = YOLO('yolov8n.pt')
                self.reader = easyocr.Reader(['en'], gpu=False)
                print("YOLO and EasyOCR loaded successfully.")
            except Exception as e:
                print(f"Warning: Could not load models: {e}")
                print("Running in simulation mode.")

    def detect_vehicles(self, image_path):
        """Detect vehicles in an image using YOLOv8."""
        if not DETECTION_AVAILABLE or not self.model:
            return self._simulate_detection(image_path)

        try:
            results = self.model(image_path, conf=0.5)
            detections = []

            for result in results:
                boxes = result.boxes
                for box in boxes:
                    cls_id = int(box.cls[0])
                    if cls_id in VEHICLE_CLASSES:
                        x1, y1, x2, y2 = box.xyxy[0].tolist()
                        detections.append({
                            'class': VEHICLE_CLASSES[cls_id],
                            'type': VEHICLE_TYPE_MAP[VEHICLE_CLASSES[cls_id]],
                            'confidence': float(box.conf[0]),
                            'bbox': [x1, y1, x2, y2],
                        })

            return detections
        except Exception as e:
            print(f"Detection error: {e}")
            return self._simulate_detection(image_path)

    def read_plate(self, image_path, bbox=None):
        """Read license plate text from image region using EasyOCR."""
        if not DETECTION_AVAILABLE or not self.reader:
            return self._simulate_plate_read()

        try:
            img = Image.open(image_path)

            if bbox:
                x1, y1, x2, y2 = [int(v) for v in bbox]
                h = y2 - y1
                # Crop lower portion of vehicle bbox (where plates usually are)
                plate_region = img.crop((x1, y1 + int(h * 0.6), x2, y2))
            else:
                plate_region = img

            plate_np = np.array(plate_region)
            results = self.reader.readtext(plate_np)

            if results:
                plate_text = ' '.join([r[1] for r in results])
                plate_text = ''.join(c for c in plate_text if c.isalnum()).upper()
                return plate_text if plate_text else None
            return None
        except Exception as e:
            print(f"Plate reading error: {e}")
            return None

    def analyze_parking(self, image_path, slot_assignments):
        """
        Analyze a parking image for violations.

        Args:
            image_path: Path to the parking lot image
            slot_assignments: dict of slot_number -> {vehicle_no, registration_id, phone_no, assigned_slot}

        Returns:
            dict with 'detections' and 'violations' lists
        """
        detections = self.detect_vehicles(image_path)
        violations = []

        for det in detections:
            plate = self.read_plate(image_path, det.get('bbox'))
            det['plate'] = plate

            if plate:
                for slot_num, assignment in slot_assignments.items():
                    if self._plates_match(plate, assignment['vehicle_no']):
                        det['matched_registration'] = assignment

                        # Wrong slot check
                        if assignment.get('assigned_slot') != slot_num:
                            violations.append({
                                'type': 'wrong_slot',
                                'vehicle_no': assignment['vehicle_no'],
                                'registration_id': assignment['registration_id'],
                                'phone_no': assignment['phone_no'],
                                'expected_slot': assignment['assigned_slot'],
                                'actual_slot': slot_num,
                            })

            # Wrong parking heuristic (unusual bounding box ratio)
            if det.get('bbox'):
                is_wrong = self._check_wrong_parking(det['bbox'])
                if is_wrong and det.get('matched_registration'):
                    reg = det['matched_registration']
                    violations.append({
                        'type': 'wrong_parking',
                        'vehicle_no': reg['vehicle_no'],
                        'registration_id': reg['registration_id'],
                        'phone_no': reg['phone_no'],
                    })

        return {'detections': detections, 'violations': violations}

    def _plates_match(self, detected_plate, registered_plate):
        """Fuzzy match between detected and registered plate numbers."""
        if not detected_plate or not registered_plate:
            return False
        clean_det = ''.join(c for c in detected_plate if c.isalnum()).upper()
        clean_reg = ''.join(c for c in registered_plate if c.isalnum()).upper()
        return (clean_det == clean_reg or
                clean_det in clean_reg or
                clean_reg in clean_det)

    def _check_wrong_parking(self, bbox):
        """Simple heuristic: unusual aspect ratio means bad parking angle."""
        x1, y1, x2, y2 = bbox
        width = x2 - x1
        height = y2 - y1
        ratio = width / max(height, 1)
        return ratio > 3.0 or ratio < 0.3

    def _simulate_detection(self, image_path):
        """Return simulated detection when YOLO is not available."""
        return [{
            'class': 'car',
            'type': '4-wheeler',
            'confidence': 0.92,
            'bbox': [100, 150, 400, 350],
            'simulated': True
        }]

    def _simulate_plate_read(self):
        """Return None for simulated plate reading."""
        return None


# Global singleton
detector = ParkingDetector()
