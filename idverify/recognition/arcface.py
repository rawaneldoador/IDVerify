
"""ArcFace (w600k_r50.onnx) embedding extractor."""
import cv2
import numpy as np
import onnxruntime as ort


class ArcFace:
    def __init__(self, model_path, providers=("CPUExecutionProvider",)):
        self.session = ort.InferenceSession(model_path, providers=list(providers))
        self.input_name = self.session.get_inputs()[0].name

    def embed(self, aligned_bgr):
        x = cv2.cvtColor(aligned_bgr, cv2.COLOR_BGR2RGB).astype(np.float32)
        x = (x - 127.5) / 127.5
        x = x.transpose(2, 0, 1)[None]
        e = self.session.run(None, {self.input_name: x})[0][0]
        return e / np.linalg.norm(e)


def cosine(a, b):
    return float(np.dot(a, b))
