import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from app.infrastructure.verification import load_verifier
from app.main import app
from app.settings import DEFAULT_AUDIT_DIR, HOSTED_MAX_IMAGE_BYTES, MAX_IMAGE_BYTES, max_request_bytes


VERIFICATION_RESULT = {
    "decision": "match",
    "similarity": 0.82,
    "thresholds": {"match": 0.4, "no_match": 0.25},
    "quality": {"id": {"face_width": 112}, "selfie": {"face_width": 240}},
    "reasons": [],
}


class VerificationAPITest(TestCase):
    def setUp(self):
        self.verifier = Mock()
        self.verifier.verify.return_value = VERIFICATION_RESULT
        self.loader = self.enterContext(patch("app.main.load_verifier", return_value=self.verifier))
        self.files = {
            "id_image": ("id.jpg", b"id image", "image/jpeg"),
            "selfie_image": ("selfie.png", b"selfie image", "image/png"),
        }

    def test_health_reports_ready(self):
        with TestClient(app) as client:
            response = client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_capture_check_reports_invalid_input_without_comparing(self):
        self.verifier.check_capture.return_value = {
            "valid": False, "quality": {}, "reasons": ["id_card_not_found"],
            "audit_id": "capture-demo",
        }
        with TestClient(app) as client:
            response = client.post("/capture-check/id", files={"image": self.files["id_image"]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["reasons"], ["id_card_not_found"])
        self.assertEqual(response.json()["audit_id"], "capture-demo")
        self.verifier.check_capture.assert_called_once_with(b"id image", "id")
        self.verifier.verify.assert_not_called()

    def test_web_interface_serves_the_upload_form_and_assets(self):
        with TestClient(app) as client:
            page = client.get("/test")
            self.assertEqual(page.status_code, 200)
            self.assertEqual(client.get("/").content, page.content)
            self.assertIn('action="/verify"', page.text)
            self.assertIn('name="id_image"', page.text)
            self.assertIn('name="selfie_image"', page.text)
            self.assertIn('data-camera="id_image"', page.text)
            self.assertIn('data-camera="selfie_image"', page.text)
            self.assertNotIn('class="brand-mark"', page.text)
            self.assertNotIn('id="switch-camera"', page.text)
            self.assertIn('rel="icon"', page.text)
            for asset in ("test.js", "test.css", "camera.js", "favicon.png", "apple-touch-icon.png"):
                self.assertEqual(client.get(f"/test-assets/{asset}").status_code, 200)
            self.assertNotIn("/test", client.get("/openapi.json").json()["paths"])

    def test_page_config_reports_local_limits_and_audit_preferences(self):
        with patch.dict(os.environ, {"VERCEL": "", "IDVERIFY_AUDIT_DIR": ""}), TestClient(app) as client:
            response = client.get("/test-config")
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(response.json(), {
            "max_image_bytes": MAX_IMAGE_BYTES,
            "hosted": False,
            "audit_enabled": False,
        })

    def test_hosted_limits_fit_a_pair_and_reject_oversized_files(self):
        image = b"x" * HOSTED_MAX_IMAGE_BYTES
        files = {
            "id_image": ("id.png", image, "image/png"),
            "selfie_image": ("selfie.png", image, "image/png"),
        }
        with patch.dict(os.environ, {"VERCEL": "1", "VERCEL_ENV": "preview"}), TestClient(app) as client:
            self.assertEqual(client.get("/test-config").json(), {
                "max_image_bytes": HOSTED_MAX_IMAGE_BYTES,
                "hosted": True,
                "audit_enabled": False,
            })
            self.assertLess(max_request_bytes(), 4_500_000)
            self.assertEqual(client.post("/verify", files=files).status_code, 200)
            files["selfie_image"] = ("selfie.png", image + b"x", "image/png")
            response = client.post("/verify", files=files)
            self.assertEqual(response.status_code, 413)
            self.assertIn("2 MiB", response.json()["detail"])
        self.verifier.verify.assert_called_once_with(image, image)

    def test_verify_passes_both_images_to_the_model(self):
        with TestClient(app) as client:
            response = client.post("/verify", files=self.files)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), VERIFICATION_RESULT)
        self.verifier.verify.assert_called_once_with(b"id image", b"selfie image")

    def test_verify_requires_both_images(self):
        del self.files["selfie_image"]
        with TestClient(app) as client:
            response = client.post("/verify", files=self.files)
        self.assertEqual(response.status_code, 422)
        self.verifier.verify.assert_not_called()

    def test_verify_rejects_empty_unsupported_and_oversized_uploads(self):
        cases = [
            ("empty", b"", "image/png", 400),
            ("unsupported", b"plain text", "text/plain", 415),
            ("oversized", b"x" * (MAX_IMAGE_BYTES + 1), "image/png", 413),
        ]
        with TestClient(app) as client:
            for name, data, content_type, expected in cases:
                with self.subTest(name=name):
                    self.files["selfie_image"] = ("upload", data, content_type)
                    response = client.post("/verify", files=self.files)
                    self.assertEqual(response.status_code, expected)
        self.verifier.verify.assert_not_called()

    def test_routes_report_unavailable_when_weights_are_missing(self):
        self.loader.side_effect = load_verifier
        with TemporaryDirectory() as empty_weights:
            with patch("app.infrastructure.verification.WEIGHTS", Path(empty_weights)), TestClient(app) as client:
                self.assertEqual(client.get("/health").status_code, 503)
                self.assertEqual(client.post("/verify", files=self.files).status_code, 503)

    def test_verifier_uses_local_logs_unless_a_directory_is_configured(self):
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            (directory / "det_10g.onnx").touch()
            (directory / "w600k_r50.onnx").touch()
            with (
                patch("app.infrastructure.verification.WEIGHTS", directory),
                patch("app.infrastructure.verification.load_models", return_value=(Mock(), Mock())),
                patch.dict(os.environ),
            ):
                os.environ.pop("IDVERIFY_AUDIT_DIR", None)
                self.assertEqual(load_verifier().audit.directory, DEFAULT_AUDIT_DIR)
                custom = directory / "custom-logs"
                os.environ["IDVERIFY_AUDIT_DIR"] = str(custom)
                self.assertEqual(load_verifier().audit.directory, custom)
                os.environ["IDVERIFY_AUDIT_DIR"] = ""
                self.assertIsNone(load_verifier().audit)

    def test_deploy_marker_disables_audit_even_with_a_custom_log_directory(self):
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            marker = directory / "vercel-runtime"
            for name in ("det_10g.onnx", "w600k_r50.onnx"):
                (directory / name).touch()
            marker.touch()
            with (
                patch("app.infrastructure.verification.WEIGHTS", directory),
                patch("app.infrastructure.verification.load_models", return_value=(Mock(), Mock())),
                patch("app.settings.HOSTED_MARKER", marker),
                patch.dict(os.environ, {"VERCEL": "", "IDVERIFY_AUDIT_DIR": str(directory / "logs")}),
            ):
                self.assertIsNone(load_verifier().audit)
                self.assertEqual(max_request_bytes(), 2 * HOSTED_MAX_IMAGE_BYTES + 64 * 1024)

    def test_verify_limits_the_total_multipart_body(self):
        image = b"x" * MAX_IMAGE_BYTES
        files = {
            "id_image": ("id.png", image, "image/png"),
            "selfie_image": ("selfie.png", image, "image/png"),
        }
        with TestClient(app) as client:
            self.assertEqual(client.post("/verify", files=files).status_code, 200)
            response = client.post("/verify", files=files, data={"extra": b"x" * 65536})
            self.assertEqual(response.status_code, 413)
        self.verifier.verify.assert_called_once_with(image, image)
