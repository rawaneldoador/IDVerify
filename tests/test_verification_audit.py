import json
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import cv2
import numpy as np

from app.infrastructure.verification_audit import LocalVerificationAudit
from scripts.review_verification_audit import summarize


class VerificationAuditTest(TestCase):
    def test_capture_checks_store_metrics_separately_from_comparisons(self):
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            store = LocalVerificationAudit(directory, "detector", "recognizer")
            result = {"valid": False, "quality": {}, "reasons": ["id_card_not_found"]}

            audit_id = store.write_capture("id", result, 14.2)
            self.assertIsNotNone(audit_id)
            self.assertTrue(audit_id.startswith("capture-"))
            case = directory / audit_id
            metadata = json.loads((case / "result.json").read_text())
            self.assertEqual(metadata["event"], "capture_check")
            self.assertEqual(metadata["capture_kind"], "id")
            self.assertEqual(metadata["processing_ms"], 14.2)
            self.assertEqual(metadata["result"], result)
            self.assertEqual(list(case.iterdir()), [case / "result.json"])

            store.write({"decision": "unable_to_verify", "reasons": []}, None, None, 40.0)
            summary = summarize(directory)
            self.assertEqual(summary["cases"], 1)
            self.assertEqual(summary["capture_checks"], 1)
            self.assertEqual(summary["capture_outcomes"], {"id_invalid": 1})
            self.assertEqual(summary["capture_reasons"], {"id_card_not_found": 1})
            self.assertEqual(summary["unreadable_records"], 0)

    def test_records_only_processed_crops_and_diagnostics(self):
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            store = LocalVerificationAudit(directory, "det_10g.onnx", "w600k_r50.onnx")
            face = np.full((112, 112, 3), 120, dtype=np.uint8)
            result = {"decision": "unable_to_verify", "similarity": None, "reasons": ["selfie_no_face"]}

            audit_id = store.write(result, face, None, 25.53)
            self.assertIsNotNone(audit_id)
            case = directory / audit_id
            metadata = json.loads((case / "result.json").read_text())
            self.assertEqual(metadata["crops"], {"id": "id_face.png"})
            self.assertEqual(metadata["result"], result)
            self.assertEqual(metadata["verification_ms"], 25.53)
            self.assertEqual(cv2.imread(str(case / "id_face.png")).shape, (112, 112, 3))
            self.assertEqual({file.name for file in case.iterdir()}, {"id_face.png", "result.json"})
            self.assertEqual(case.stat().st_mode & 0o777, 0o700)
            self.assertEqual((case / "id_face.png").stat().st_mode & 0o777, 0o600)

    def test_pairs_in_the_same_second_have_distinct_dated_directories(self):
        instant = datetime(2026, 12, 12, 0, 10, 5, tzinfo=timezone.utc)
        expected_prefix = instant.astimezone().strftime("%Y-%m-%d_%H-%M-%S_")
        face = np.full((112, 112, 3), 120, dtype=np.uint8)
        result = {"decision": "match", "similarity": 0.82, "reasons": []}
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            store = LocalVerificationAudit(directory, "detector", "recognizer")
            with patch("app.infrastructure.verification_audit.datetime") as clock:
                clock.now.return_value = instant
                first = store.write(result, face, face, 12.1)
                second = store.write(result, face, face, 12.5)

            self.assertNotEqual(first, second)
            for audit_id in (first, second):
                self.assertTrue(audit_id.startswith(expected_prefix))
                case = directory / audit_id
                metadata = json.loads((case / "result.json").read_text())
                self.assertEqual(metadata["audit_id"], audit_id)
                self.assertEqual(metadata["created_at"], instant.isoformat())
                self.assertEqual(
                    {file.name for file in case.iterdir()},
                    {"id_face.png", "selfie_face.png", "result.json"},
                )

    def test_failed_write_leaves_no_partial_case(self):
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            store = LocalVerificationAudit(directory, "detector", "recognizer")
            with patch("app.infrastructure.verification_audit.cv2.imencode", return_value=(False, None)):
                with self.assertLogs("app.infrastructure.verification_audit", "WARNING"):
                    self.assertIsNone(store.write({}, np.zeros((112, 112, 3), dtype=np.uint8), None, 10))
            self.assertEqual(list(directory.iterdir()), [])
