# API integration

IDVerify runs as one FastAPI application. Each layer owns a specific part
of verification.

- `app/main.py` registers the routers and uses the FastAPI lifespan to load
  one verifier per server process. [FastAPI lifespan](https://fastapi.tiangolo.com/advanced/lifespan/)
- `app/api/` validates HTTP uploads and exposes the verifier to the routes.
  `app/schemas/` defines the HTTP response models.
  [FastAPI application structure](https://fastapi.tiangolo.com/tutorial/bigger-applications/)
- `app/services/verification.py` selects the faces, applies the quality
  gate, and returns the comparison decision. It receives the detector and
  recognizer through the contracts in `app/vision/contracts.py`.
- `app/vision/` owns face detection (`scrfd.py`), alignment
  (`alignment.py`), quality assessment (`quality.py`), and embeddings
  (`arcface.py`). [ONNX Runtime Python API](https://onnxruntime.ai/docs/api/python/api_summary.html)
- `app/infrastructure/verification.py` assembles the verifier from the
  weights in `weights/`. The CLI uses the same verifier factory.
  Evaluation uses the same model loader with its existing detector settings.
- `static/test/` holds the browser test page and its assets.

The HTTP routes call the verification service, which depends on the
vision contracts and image operations. Infrastructure creates the ONNX
models and injects them into the service. Architecture tests enforce
the import boundaries for both the service and vision modules.

`app.main:app` is the application entry point. The HTTP routes are
`/health` and `/verify`, and the browser test page is at `/test`.

See the [verification API contract](../../features/verification-api/api.md)
for the request fields, responses, and local run commands.
