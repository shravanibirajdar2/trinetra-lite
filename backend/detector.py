
import cv2
from pathlib import Path
from collections import Counter
from ultralytics import YOLO

# ==========================================
# 1. PROJECT CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

MODEL_PATH = BASE_DIR / "yolov8n.pt"

UPLOAD_DIR = BASE_DIR / "uploads"
PROCESSED_DIR = BASE_DIR / "processed"

UPLOAD_DIR.mkdir(exist_ok=True)
PROCESSED_DIR.mkdir(exist_ok=True)

CONFIDENCE = 0.45

TARGET_CLASSES = {
    0: "Person",
    1: "Bicycle",
    2: "Car",
    3: "Motorcycle",
    5: "Bus",
    7: "Truck",
    39: "Bottle",
    66: "Keyboard",
    67: "Cell Phone"
}

ALERT_THRESHOLDS = {
    "Person": 3,
    "Bicycle": 3,
    "Car": 5,
    "Motorcycle": 3,
    "Bus": 2,
    "Truck": 3,
    "Bottle": 5,
    "Keyboard": 3,
    "Cell Phone": 3
}

# Load model once when backend starts
model = YOLO(str(MODEL_PATH))


# ==========================================
# 2. SEVERITY CLASSIFICATION
# ==========================================

def get_severity(count, threshold):

    if count >= threshold * 3:
        return "HIGH"

    elif count >= threshold * 2:
        return "MEDIUM"

    return "LOW"


# ==========================================
# 3. PROCESS UPLOADED VIDEO
# ==========================================

def process_video(video_path, output_path):

    video_path = Path(video_path)
    output_path = Path(output_path)

    cap = cv2.VideoCapture(str(video_path))

    if not cap.isOpened():
        raise ValueError("Could not open uploaded video.")

    fps = cap.get(cv2.CAP_PROP_FPS)

    if not fps or fps <= 0:
        fps = 25.0

    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    if width <= 0 or height <= 0:
        cap.release()
        raise ValueError("Invalid video dimensions.")

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")

    writer = cv2.VideoWriter(
        str(output_path),
        fourcc,
        fps,
        (width, height)
    )

    if not writer.isOpened():
        cap.release()
        raise ValueError("Could not create processed video.")

    maximum_counts = Counter()
    total_observations = Counter()
    tracked_ids = set()
    alert_records = []

    frames_processed = 0

    try:

        while True:

            success, frame = cap.read()

            if not success:
                break

            frames_processed += 1

            # Object detection and tracking
            results = model.track(
                frame,
                persist=True,
                tracker="bytetrack.yaml",
                conf=CONFIDENCE,
                classes=list(TARGET_CLASSES.keys()),
                verbose=False
            )

            result = results[0]
            frame_counts = Counter()

            if result.boxes is not None:

                for box in result.boxes:

                    class_id = int(box.cls[0])

                    if class_id not in TARGET_CLASSES:
                        continue

                    object_name = TARGET_CLASSES[class_id]

                    frame_counts[object_name] += 1

                    # Collect unique tracker IDs
                    if box.id is not None:

                        track_id = int(box.id[0])

                        tracked_ids.add(
                            (class_id, track_id)
                        )

            # Update frame-wise and total counts
            for obj in TARGET_CLASSES.values():

                count = frame_counts.get(obj, 0)

                maximum_counts[obj] = max(
                    maximum_counts[obj],
                    count
                )

                total_observations[obj] += count

                threshold = ALERT_THRESHOLDS[obj]

                if count >= threshold:

                    already_alerted = any(
                        alert["object_name"] == obj
                        for alert in alert_records
                    )

                    if not already_alerted:

                        alert_records.append({
                            "object_name": obj,
                            "detected_count": count,
                            "threshold": threshold,
                            "severity": get_severity(
                                count,
                                threshold
                            ),
                            "event": "Threshold Reached"
                        })

            # Annotate output video
            annotated_frame = result.plot()

            cv2.putText(
                annotated_frame,
                "AI AERIAL SURVEILLANCE",
                (20, 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0, 255, 0),
                2
            )

            y_position = 65

            for obj in TARGET_CLASSES.values():

                count = frame_counts.get(obj, 0)

                cv2.putText(
                    annotated_frame,
                    f"{obj}: {count}",
                    (20, y_position),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    (255, 255, 255),
                    1
                )

                y_position += 22

            writer.write(annotated_frame)

    finally:

        cap.release()
        writer.release()

    if frames_processed == 0:
        raise ValueError("No video frames could be processed.")

    if not output_path.exists() or output_path.stat().st_size == 0:
        raise ValueError("Processed video could not be saved.")

    return {
        "frames_processed": frames_processed,
        "maximum_counts": dict(maximum_counts),
        "total_observations": dict(total_observations),
        "unique_tracked_objects": len(tracked_ids),
        "alerts": alert_records,
        "processed_video": output_path.name
    }


# ==========================================
# 4. DETECT OBJECTS IN A LIVE CAMERA FRAME
# ==========================================

def detect_frame(frame):

    results = model.predict(
        frame,
        conf=CONFIDENCE,
        classes=list(TARGET_CLASSES.keys()),
        verbose=False
    )

    result = results[0]

    counts = Counter()

    if result.boxes is not None:

        for box in result.boxes:

            class_id = int(box.cls[0])

            if class_id in TARGET_CLASSES:

                object_name = TARGET_CLASSES[class_id]
                counts[object_name] += 1

    return {
        "counts": {
            obj: counts.get(obj, 0)
            for obj in TARGET_CLASSES.values()
        },
        "annotated_frame": result.plot()
    }
