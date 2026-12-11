"""
Live demo: capture the ID card and the selfie from the webcam, then verify.
Usage (project root):  python scripts/camera_demo.py
Keys: SPACE = capture, Q = quit
"""
import sys, json, os, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import cv2
import onnxruntime as ort
ort.set_default_logger_severity(3)
from app.infrastructure.verification import create_verifier
from app.vision.quality import assess_face

HINTS = {
    "face_too_small": "Move closer", "blurry": "Hold still / focus",
    "too_dark": "More light", "too_bright": "Too much light / glare",
    "low_contrast": "Improve lighting", "face_not_frontal": "Look straight at the camera",
    "low_face_confidence": "Face not clear",
}


def open_camera():
    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW) if os.name == "nt" else cv2.VideoCapture(0)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    if not cap.isOpened():
        sys.exit("Could not open the camera")
    return cap


def capture(cap, verifier, title, prompt):
    """Shows a live preview with quality hints. Returns the captured frame (BGR) or None."""
    hint, n = "", 0
    while True:
        ok, frame = cap.read()
        if not ok:
            return None
        n += 1
        if n % 6 == 0:                                   # check quality every few frames
            faces = verifier.det.detect(frame)
            if len(faces) == 0:
                hint = "No face found"
            elif title == "selfie" and len(faces) > 1:
                hint = "Only one person please"
            else:
                f = max(faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
                r = assess_face(frame, f)["reasons"]
                hint = HINTS[r[0]] if r else "OK - press SPACE"
        view = cv2.flip(frame, 1) if title == "selfie" else frame.copy()   # mirror only the selfie preview
        cv2.putText(view, prompt, (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2)
        color = (0, 200, 0) if hint.startswith("OK") else (0, 165, 255)
        cv2.putText(view, hint, (20, 80), cv2.FONT_HERSHEY_SIMPLEX, 0.9, color, 2)
        cv2.imshow("IDVerify", view)
        key = cv2.waitKey(1) & 0xFF
        if key == ord(" "):
            return frame
        if key in (ord("q"), 27):
            return None


def to_jpeg(frame):
    return cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 95])[1].tobytes()


if __name__ == "__main__":
    verifier = create_verifier()
    cap = open_camera()
    id_frame = capture(cap, verifier, "id", "1/2: Show the ID card (photo side) - SPACE to capture")
    selfie = capture(cap, verifier, "selfie", "2/2: Look at the camera - SPACE to capture") if id_frame is not None else None
    cap.release(); cv2.destroyAllWindows()
    if id_frame is None or selfie is None:
        sys.exit("Cancelled")
    result = verifier.verify(to_jpeg(id_frame), to_jpeg(selfie))   # same call the API will make
    print(json.dumps(result, indent=2))
    cv2.imwrite("data/last_id.jpg", id_frame); cv2.imwrite("data/last_selfie.jpg", selfie)
