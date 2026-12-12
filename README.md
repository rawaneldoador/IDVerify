# IDVerify

IDVerify is a Python prototype for comparing the portrait on an ID card with a
selfie. It runs face detection and recognition on the CPU with ONNX Runtime and
exposes the same verification flow through a FastAPI API, a bilingual browser
interface, and a local command-line demo. Its scope is face comparison and
capture quality. Document authenticity, security-feature verification, and
liveness require separate checks.

Try the [hosted interface](https://idverify.fekraa.tech/) or run the project locally.

## Run locally

Use Python 3.12. From the repository root, create a clean virtual environment,
install the runtime dependencies, download the model weights, and start the API.
The first model download needs internet access.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -c "from scripts.prepare_vercel_models import prepare_models; prepare_models()"
python -m uvicorn app.main:app
```

Open [the verification page](http://127.0.0.1:8000/). `/test` serves the same page,
and `/docs` opens Swagger UI. The interface starts in Arabic and offers an English
toggle. It remembers the selected language when browser storage is available.

The model setup call verifies both required files by checksum and downloads
missing or mismatched weights. Importing this function keeps the local runtime
settings active.

Upload or capture a photo of the portrait side of the card and a clear selfie
with one face. The browser checks each image on selection or capture, shows
retake guidance when needed, and enables comparison once both images pass. The
card camera button prefers the rear camera (`environment`) and the selfie
camera button prefers the front camera (`user`). The browser selects an
available camera when each capture opens. If it picks an unsuitable one, use
a saved photo instead.
Camera access requires permission and a secure context such as HTTPS or
localhost. [Browser camera requirements](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia)

## How verification works

1. Validate both images. The ID path looks for a card outline and corrects
   perspective when possible. Tight crops can pass with card-like
   proportions and visible printed details. The selfie path requires one
   visible face and checks framing, pose, lighting, and focus.
2. Use SCRFD (`det_10g.onnx`) to detect faces and landmarks. The verifier
   checks the selected faces for quality and uses their landmarks to align them
   into 112 × 112 crops.
3. Use ArcFace (`w600k_r50.onnx`) to compute unit-normalized embeddings for
   both faces. Their dot product gives the cosine similarity.

| Decision | Condition |
| --- | --- |
| `match` | Similarity is at least `0.40`. |
| `no_match` | Similarity is below `0.25`. |
| `unable_to_verify` | Similarity is in `[0.25, 0.40)`, a capture fails validation, or the verifier cannot compute a valid score. |

The two cutoffs are placeholders. Calibrate them on representative labeled ID
and selfie pairs before using the decisions in a production workflow.

## HTTP API

| Endpoint | Request and response |
| --- | --- |
| `GET /health` | Returns `{"status":"ok"}` when the models are ready. |
| `POST /capture-check/id` | Accepts a multipart file named `image`. Returns `valid`, `quality`, and `reasons` for the card photo. |
| `POST /capture-check/selfie` | Accepts a multipart file named `image`. Returns `valid`, `quality`, and `reasons` for the selfie. |
| `POST /verify` | Accepts multipart files named `id_image` and `selfie_image`. Returns `decision`, `similarity`, `thresholds`, `quality`, and `reasons`. |
| `GET /test-config` | Returns `max_image_bytes`, `hosted`, and `audit_enabled` for the browser UI. |

```bash
curl -F 'id_image=@id.jpg;type=image/jpeg' \
     -F 'selfie_image=@selfie.png;type=image/png' \
     http://127.0.0.1:8000/verify
```

Upload single-frame JPEG or PNG images. Each side must be at least 96 pixels
and at most 8192 pixels, with at most 24 megapixels total. The file size limit
is 10 MiB per image locally and 2 MiB per image on Vercel. The multipart body
limit is twice the per-image limit plus 64 KiB. The API repeats capture
validation on `/verify`, so clients can call it directly.

The verifier returns HTTP 200 for all three decisions. A failed capture returns
`unable_to_verify` with a null similarity. The API returns 400 for empty
uploads, 413 for oversized requests or files, 415 for unsupported upload media
types, and 422 for missing required fields. Model-dependent routes return 503
if the weights are missing. Restart the API after installing them.

See the [API contract](docs/features/verification-api/api.md) and
[capture validation rules](docs/features/verification-api/capture-validation.md).

## Local audit and configuration

The local API writes review records to `logs/` by default. Each record has a UTC
`created_at` timestamp in `result.json` and a case directory named with the
server's local time and a unique suffix. Capture checks save diagnostics only.
Comparison records also save any available 112 × 112 aligned face crops as
`id_face.png` and `selfie_face.png`. Audit files contain only metadata and those
crops. If a record is saved, the API returns its `audit_id`. Git ignores
`logs/`, and Vercel disables audit storage.

| Environment variable | Behavior |
| --- | --- |
| `IDVERIFY_AUDIT_DIR` | Choose a different local audit directory or set an empty value to disable local auditing. |
| `IDVERIFY_ORT_THREADS` | Set the number of intra-op CPU threads per ONNX session. The default is up to eight, with idle spinning disabled. Set `0` to use ONNX Runtime defaults. |

Review saved decisions, retake reasons, and processing times with
`python scripts/review_verification_audit.py logs`.

## Project layout

| Path | Responsibility |
| --- | --- |
| `app/main.py`, `app/settings.py` | FastAPI startup, model lifespan, and runtime settings. |
| `app/api/`, `app/schemas/` | HTTP routes, multipart validation, and response models. |
| `app/services/verification.py` | Capture preparation, quality gate, and comparison decision. |
| `app/vision/` | Vision contracts and operations for card framing, detection, tiling, alignment, quality, and embeddings. |
| `app/infrastructure/` | ONNX model loading and local audit writing. |
| `static/test/` | Browser interface, translations, and camera capture. |
| `weights/`, `scripts/` | Model setup, local demos, deployment preparation, and audit review. |
| `tests/`, `evaluation/`, `docs/` | Automated tests, benchmarks and reports, and feature documentation. |

See the [API integration overview](docs/phases/api-integration/overview.md) for
the dependency boundaries.

## Tests and evaluation

Run the Python unit and API tests in the virtual environment. Use Node.js 22
for the browser camera lifecycle tests.

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
node --test tests/test_camera.mjs
```

For one pair, run the local demo with the downloaded model weights.

```bash
python scripts/demo.py id.jpg selfie.png
```

### LFW face-pair evaluation

The script uses scikit-learn to fetch Labeled Faces in the Wild (LFW) and
compares clean portraits and pairs with synthetic degradation on one portrait.
It runs detection, alignment, and embedding scoring. Results are written to
`evaluation/reports/`, replacing the existing tracked report files.
[scikit-learn LFW dataset loader](https://scikit-learn.org/stable/modules/generated/sklearn.datasets.fetch_lfw_pairs.html)

```bash
python -m pip install matplotlib scikit-learn
python evaluation/evaluate.py --n_pairs 1000
```

The [checked-in historical run](evaluation/reports/results.json) scored 500
genuine and 500 impostor pairs with zero detection skips. ROC AUC and estimated
equal error rate were `0.999268` and `0.10%` for clean pairs and `0.998892` and
`0.30%` for degraded pairs. These measurements describe the sampled face pairs
and synthetic degradation. Production accuracy and thresholds require labeled
card and selfie captures from the intended environment.

### Verification benchmark

Use a CSV with `id_image,selfie_image,same_person` columns. Image paths may be
relative to the manifest. Use `1` for genuine pairs and `0` for impostor pairs.
The benchmark reports decisions, abstentions, acceptance rates, and warmed
latency for the verifier. The default mode includes card and selfie validation.

```bash
python evaluation/benchmark_verification.py /path/to/pairs.csv --workers 4
```

To reproduce the face-only smoke test, download the
[AT&T Database of Faces ZIP](https://www.cl.cam.ac.uk/research/dtg/attarchive/facedatabase.html).

```bash
python evaluation/prepare_att_benchmark.py /path/to/att_faces.zip /tmp/idverify-att
python evaluation/benchmark_verification.py /tmp/idverify-att/portrait.csv --workers 4 --face-only
python evaluation/benchmark_verification.py /tmp/idverify-att/close.csv --workers 4 --face-only
python evaluation/benchmark_verification.py /tmp/idverify-att/small.csv --workers 4 --face-only
```

Each fixture contains 32 genuine and 32 impostor pairs, with subjects reused
across conditions. In the documented smoke test the verifier matched all 32
genuine pairs and returned `no_match` for all 32 impostor pairs in each
condition. The small-portrait case uses synthetic ID frames. See
[quality and performance](docs/features/verification-api/quality-and-performance.md)
for the fixture details, hardware, and historical latency measurements.

## Deploy on Vercel

Import the repository and set its root as the Vercel project root.
`vercel.json` configures FastAPI with Fluid compute. The Python runtime uses
the version in `.python-version` and dependencies in `pyproject.toml` and
`uv.lock`. The configured build command runs `scripts/prepare_vercel_models.py`
to download the source archive, verify the SHA-256 of both required ONNX files,
and package them with the function. [Vercel Python runtime](https://vercel.com/docs/functions/runtimes/python)

A previous local Vercel build measured about 567 MB. Use a project with Large
Functions support, Fluid compute, and Active CPU for the model bundle. After
deployment, check `/health` for model readiness and `/test-config` for the 2 MiB
upload limit and disabled audits. [Vercel Functions limits](https://vercel.com/docs/functions/limitations#large-functions-beta)

## Model weights and licensing

The two ONNX files come from InsightFace's `buffalo_l` release package and are
downloaded separately from this repository. [InsightFace v0.7 release](https://github.com/deepinsight/insightface/releases/tag/v0.7)

InsightFace provides its public pretrained weights for non-commercial
research. Commercial use requires a
separate license from InsightFace. [InsightFace model license](https://github.com/deepinsight/insightface#license)
