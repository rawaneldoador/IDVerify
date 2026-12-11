
"""SCRFD face detector (det_10g.onnx) - custom preprocess / decode / NMS."""
from dataclasses import dataclass
import cv2
import numpy as np
import onnxruntime as ort


@dataclass
class Face:
    bbox: np.ndarray       # [x1, y1, x2, y2]
    score: float
    landmarks: np.ndarray  # (5, 2): left eye, right eye, nose, left mouth, right mouth


class SCRFD:
    STRIDES = (8, 16, 32)
    NUM_ANCHORS = 2

    def __init__(self, model_path, input_size=(640, 640), det_thresh=0.5,
                 nms_thresh=0.4, providers=("CPUExecutionProvider",)):
        self.session = ort.InferenceSession(model_path, providers=list(providers))
        self.input_name = self.session.get_inputs()[0].name
        self.input_size = input_size
        self.det_thresh = det_thresh
        self.nms_thresh = nms_thresh
        self._anchor_cache = {}

    def _anchors(self, h, w, stride):
        key = (h, w, stride)
        if key not in self._anchor_cache:
            ys, xs = np.mgrid[:h, :w]
            centers = np.stack([xs, ys], axis=-1).astype(np.float32).reshape(-1, 2) * stride
            centers = np.repeat(centers, self.NUM_ANCHORS, axis=0)
            self._anchor_cache[key] = centers
        return self._anchor_cache[key]

    @staticmethod
    def _distance2bbox(points, d):
        return np.stack([points[:, 0] - d[:, 0], points[:, 1] - d[:, 1],
                         points[:, 0] + d[:, 2], points[:, 1] + d[:, 3]], axis=-1)

    @staticmethod
    def _distance2kps(points, d):
        out = []
        for i in range(0, d.shape[1], 2):
            out.append(points[:, 0] + d[:, i])
            out.append(points[:, 1] + d[:, i + 1])
        return np.stack(out, axis=-1)

    def _preprocess(self, img_bgr):
        iw, ih = self.input_size
        h, w = img_bgr.shape[:2]
        scale = min(iw / w, ih / h)
        nw, nh = int(w * scale), int(h * scale)
        resized = cv2.resize(img_bgr, (nw, nh))
        canvas = np.zeros((ih, iw, 3), dtype=np.uint8)
        canvas[:nh, :nw] = resized
        blob = cv2.dnn.blobFromImage(canvas, 1.0 / 128, (iw, ih),
                                     (127.5, 127.5, 127.5), swapRB=True)
        return blob, scale

    def detect(self, img_bgr, max_faces=0):
        blob, scale = self._preprocess(img_bgr)
        outs = self.session.run(None, {self.input_name: blob})
        n = len(self.STRIDES)
        iw, ih = self.input_size
        boxes_all, kps_all, scores_all = [], [], []
        for idx, stride in enumerate(self.STRIDES):
            scores = outs[idx].reshape(-1)
            bbox_d = outs[idx + n].reshape(-1, 4) * stride
            kps_d = outs[idx + 2 * n].reshape(-1, 10) * stride
            anchors = self._anchors(ih // stride, iw // stride, stride)
            keep = np.where(scores >= self.det_thresh)[0]
            if keep.size == 0:
                continue
            boxes_all.append(self._distance2bbox(anchors, bbox_d)[keep])
            kps_all.append(self._distance2kps(anchors, kps_d)[keep])
            scores_all.append(scores[keep])
        if not scores_all:
            return []
        boxes = np.concatenate(boxes_all) / scale
        kps = np.concatenate(kps_all) / scale
        scores = np.concatenate(scores_all)
        order = scores.argsort()[::-1]
        boxes, kps, scores = boxes[order], kps[order], scores[order]
        keep = self._nms(boxes, scores)
        faces = [Face(boxes[i], float(scores[i]), kps[i].reshape(5, 2)) for i in keep]
        return faces[:max_faces] if max_faces else faces

    def _nms(self, boxes, scores):
        x1, y1, x2, y2 = boxes.T
        areas = (x2 - x1 + 1) * (y2 - y1 + 1)
        order = scores.argsort()[::-1]
        keep = []
        while order.size > 0:
            i = order[0]
            keep.append(i)
            xx1 = np.maximum(x1[i], x1[order[1:]])
            yy1 = np.maximum(y1[i], y1[order[1:]])
            xx2 = np.minimum(x2[i], x2[order[1:]])
            yy2 = np.minimum(y2[i], y2[order[1:]])
            inter = np.maximum(0, xx2 - xx1 + 1) * np.maximum(0, yy2 - yy1 + 1)
            iou = inter / (areas[i] + areas[order[1:]] - inter)
            order = order[1:][iou <= self.nms_thresh]
        return keep
