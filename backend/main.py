
import uuid
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

from fastapi import (
    FastAPI,
    UploadFile,
    File,
    Depends,
    HTTPException,
    WebSocket,
    WebSocketDisconnect
)

from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from backend.database import Base, engine, get_db
from backend.models import AnalysisSession, Detection, Alert
from backend.detector import (
    process_video,
    detect_frame,
    TARGET_CLASSES
)


# ==========================================
# 1. PROJECT PATHS
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

UPLOAD_DIR = BASE_DIR / "uploads"
PROCESSED_DIR = BASE_DIR / "processed"

UPLOAD_DIR.mkdir(exist_ok=True)
PROCESSED_DIR.mkdir(exist_ok=True)

MAX_UPLOAD_SIZE = 500 * 1024 * 1024

ALLOWED_EXTENSIONS = {
    ".mp4",
    ".avi",
    ".mov",
    ".mkv"
}


# ==========================================
# 2. INITIALIZE DATABASE
# ==========================================

Base.metadata.create_all(bind=engine)


# ==========================================
# 3. CREATE FASTAPI APPLICATION
# ==========================================

app = FastAPI(
    title="AI-Based Aerial Surveillance API",
    description="YOLOv8-based object detection and monitoring",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5500",
        "http://127.0.0.1:5500",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
        "https://trinetra-lite-frontend.onrender.com"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

app.mount(
    "/uploads",
    StaticFiles(directory=str(UPLOAD_DIR)),
    name="uploads"
)

app.mount(
    "/processed",
    StaticFiles(directory=str(PROCESSED_DIR)),
    name="processed"
)


# ==========================================
# 4. HOME AND HEALTH ENDPOINTS
# ==========================================

@app.get("/")
def home():

    return {
        "message": "AI-Based Aerial Surveillance API",
        "status": "Running",
        "documentation": "/docs"
    }


@app.get("/api/health")
def health():

    return {
        "status": "healthy",
        "model": "YOLOv8n",
        "database": "connected"
    }


# ==========================================
# 5. VIDEO UPLOAD AND ANALYSIS
# ==========================================

@app.post("/api/upload-video")
async def upload_video(
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):

    extension = Path(file.filename or "").suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:

        raise HTTPException(
            status_code=400,
            detail="Unsupported video format."
        )

    session_id = str(uuid.uuid4())

    safe_filename = session_id + extension

    upload_path = UPLOAD_DIR / safe_filename

    output_filename = session_id + "_processed.mp4"

    output_path = PROCESSED_DIR / output_filename

    session_record = AnalysisSession(
        input_type="VIDEO",
        filename=safe_filename,
        status="Processing"
    )

    db.add(session_record)
    db.commit()
    db.refresh(session_record)

    total_size = 0

    try:

        # Save uploaded video in chunks
        with open(upload_path, "wb") as destination:

            while True:

                chunk = await file.read(1024 * 1024)

                if not chunk:
                    break

                total_size += len(chunk)

                if total_size > MAX_UPLOAD_SIZE:

                    raise HTTPException(
                        status_code=413,
                        detail="Video exceeds the 500 MB upload limit."
                    )

                destination.write(chunk)

        if total_size == 0:

            raise HTTPException(
                status_code=400,
                detail="Uploaded video is empty."
            )

        # Process video without blocking the async event loop
        result = await run_in_threadpool(
            process_video,
            upload_path,
            output_path
        )

        # Save maximum frame-wise counts
        for object_name, count in result["maximum_counts"].items():

            db.add(
                Detection(
                    session_id=session_record.id,
                    object_name=object_name,
                    count=count
                )
            )

        # Save generated alerts
        for alert_data in result["alerts"]:

            db.add(
                Alert(
                    session_id=session_record.id,
                    object_name=alert_data["object_name"],
                    detected_count=alert_data["detected_count"],
                    threshold=alert_data["threshold"],
                    severity=alert_data["severity"],
                    event=alert_data["event"]
                )
            )

        session_record.status = "Completed"
        session_record.completed_at = datetime.now()

        db.commit()

        return {
            "message": "Video analysis completed successfully",
            "session_id": session_record.id,
            "status": session_record.status,
            "filename": file.filename,
            "frames_processed": result["frames_processed"],
            "maximum_counts": result["maximum_counts"],
            "total_observations": result["total_observations"],
            "unique_tracked_objects": result["unique_tracked_objects"],
            "alerts": result["alerts"],
            "processed_video_url": f"/processed/{output_filename}"
        }

    except HTTPException:

        session_record.status = "Failed"
        session_record.completed_at = datetime.now()
        db.commit()

        if upload_path.exists():
            upload_path.unlink()

        if output_path.exists():
            output_path.unlink()

        raise

    except Exception as error:

        db.rollback()

        session_record.status = "Failed"
        session_record.completed_at = datetime.now()
        db.commit()

        if output_path.exists():
            output_path.unlink()

        raise HTTPException(
            status_code=500,
            detail=f"Video analysis failed: {str(error)}"
        )

    finally:

        await file.close()


# ==========================================
# 6. GET ALL ANALYSIS SESSIONS
# ==========================================

@app.get("/api/sessions")
def get_sessions(db: Session = Depends(get_db)):

    sessions = (
        db.query(AnalysisSession)
        .order_by(AnalysisSession.id.desc())
        .all()
    )

    return [
        {
            "id": item.id,
            "input_type": item.input_type,
            "filename": item.filename,
            "status": item.status,
            "started_at": item.started_at,
            "completed_at": item.completed_at
        }
        for item in sessions
    ]


# ==========================================
# 7. GET SESSION DETAILS
# ==========================================

@app.get("/api/sessions/{session_id}")
def get_session(
    session_id: int,
    db: Session = Depends(get_db)
):

    session_record = (
        db.query(AnalysisSession)
        .filter(AnalysisSession.id == session_id)
        .first()
    )

    if not session_record:

        raise HTTPException(
            status_code=404,
            detail="Analysis session not found."
        )

    detections = (
        db.query(Detection)
        .filter(Detection.session_id == session_id)
        .all()
    )

    alerts = (
        db.query(Alert)
        .filter(Alert.session_id == session_id)
        .all()
    )

    return {
        "session_id": session_record.id,
        "input_type": session_record.input_type,
        "filename": session_record.filename,
        "status": session_record.status,
        "started_at": session_record.started_at,
        "completed_at": session_record.completed_at,
        "detections": [
            {
                "object_name": item.object_name,
                "count": item.count,
                "timestamp": item.timestamp
            }
            for item in detections
        ],
        "alerts": [
            {
                "object_name": item.object_name,
                "detected_count": item.detected_count,
                "threshold": item.threshold,
                "severity": item.severity,
                "event": item.event,
                "timestamp": item.timestamp
            }
            for item in alerts
        ]
    }


# ==========================================
# 8. GET ALL ALERTS
# ==========================================

@app.get("/api/alerts")
def get_alerts(db: Session = Depends(get_db)):

    alerts = (
        db.query(Alert)
        .order_by(Alert.id.desc())
        .all()
    )

    return [
        {
            "id": item.id,
            "session_id": item.session_id,
            "object_name": item.object_name,
            "detected_count": item.detected_count,
            "threshold": item.threshold,
            "severity": item.severity,
            "event": item.event,
            "timestamp": item.timestamp
        }
        for item in alerts
    ]


# ==========================================
# 9. LIVE CAMERA FRAME DETECTION
# ==========================================


@app.websocket("/ws/live-detection")
async def live_detection(websocket: WebSocket):

    await websocket.accept()

    try:
        while True:

            image_bytes = await websocket.receive_bytes()

            image_array = np.frombuffer(
                image_bytes,
                dtype=np.uint8
            )

            frame = cv2.imdecode(
                image_array,
                cv2.IMREAD_COLOR
            )

            if frame is None:
                await websocket.send_json({
                    "error": "Invalid camera frame"
                })
                continue

            # Run YOLO detection
            result = await run_in_threadpool(
                detect_frame,
                frame
            )

            counts = result["counts"]
            annotated_frame = result["annotated_frame"]

            # Convert annotated frame into JPEG
            success, encoded_frame = cv2.imencode(
                ".jpg",
                annotated_frame
            )

            if not success:
                continue

            # Convert image to Base64 for WebSocket JSON
            import base64

            frame_base64 = base64.b64encode(
                encoded_frame.tobytes()
            ).decode("utf-8")

            # Generate threshold alerts
            thresholds = {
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

            alerts = [
                {
                    "object_name": obj,
                    "count": count,
                    "threshold": thresholds[obj]
                }
                for obj, count in counts.items()
                if count >= thresholds[obj]
            ]

            await websocket.send_json({
                "counts": counts,
                "alerts": alerts,
                "annotated_frame": frame_base64
            })

    except WebSocketDisconnect:
        print("Live camera disconnected.")

    except Exception as error:
        print("Live detection error:", error)

        try:
            await websocket.close()
        except Exception:
            pass



# ==========================================
# 10. RUNNING INSTRUCTIONS
# ==========================================

if __name__ == "__main__":

    import uvicorn

    uvicorn.run(
        "backend.main:app",
        host="127.0.0.1",
        port=8000,
        reload=False
    )
