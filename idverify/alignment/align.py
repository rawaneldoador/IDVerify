
"""Face alignment: similarity transform from 5 landmarks to the ArcFace template."""
import cv2
import numpy as np

ARCFACE_TEMPLATE = np.array([
    [38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366],
    [41.5493, 92.3655], [70.7299, 92.2041]], dtype=np.float32)


def align_face(img_bgr, landmarks, size=112):
    M, _ = cv2.estimateAffinePartial2D(landmarks.astype(np.float32),
                                       ARCFACE_TEMPLATE, method=cv2.LMEDS)
    if M is None:
        raise ValueError("Could not estimate alignment transform")
    return cv2.warpAffine(img_bgr, M, (size, size), borderValue=0)
