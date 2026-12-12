# Verification API

`GET /health` returns `{"status":"ok"}` when the verification model is ready.

`POST /verify` compares the face in an ID card photo with a selfie. Send a
`multipart/form-data` request with two file fields, `id_image` and
`selfie_image`. Both accept JPEG and PNG uploads up to 10 MiB each locally
and 2 MiB each on Vercel. The
response includes the model's decision, similarity, thresholds, quality
metrics, and reasons.

`POST /capture-check/id` and `POST /capture-check/selfie` each accept a single
multipart file named `image`. They return `valid`, `quality`, and `reasons`
after image validation without calculating an embedding. With local
auditing enabled, they also return the `audit_id` for a metadata-only
record. The test page calls these routes as soon as a file is
chosen and enables the comparison when both pass. `/verify` repeats
validation so direct API callers follow the same rules.

A completed comparison returns HTTP 200 for all three model decisions
(`match`, `no_match`, and `unable_to_verify`). A missing required field
returns 422, an empty upload returns 400, an oversized upload returns 413,
and an unsupported media type returns 415. Both endpoints return 503 when
the model weights are missing. Restart the service after installing the
weights so it can load the models.

If a capture fails the quality checks, `POST /verify` returns
`unable_to_verify`, a null similarity, and reasons prefixed with the
input name (`id_` or `selfie_`). When audit storage is enabled and a
record is saved successfully, the response includes `audit_id`.

## Run locally

Run these commands from the repository root.

```bash
python -m pip install -r requirements.txt
python weights/download_weights.py
python -m uvicorn app.main:app
```

Open `http://127.0.0.1:8000/` for the verification interface. The existing
`/test` URL opens the same page. Arabic is the default. Use **English** or
**العربية** in the header to switch languages during a verification. The
browser remembers the choice when local storage is available. Swagger UI
is available at `/docs`.

For each field, upload a picture or open the camera. The page requests the
rear camera for the card and the front camera for the selfie when the device
offers them. The shutter becomes available once the preview has a live frame.
Use **Switch front / back camera** in the camera dialog to change the lens.
The previous stream is released before the other camera is requested.
If the other lens is unavailable, the dialog restores the previous camera
and shows a message. Switching can be retried from the same dialog.
Capturing, closing the camera, or leaving the page releases the stream.
If camera access fails, close the dialog and choose a saved JPEG or PNG.
When testing on a phone, open the site over HTTPS. Localhost also works for
a browser running on the server's machine. [Browser camera permissions](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia)

Selecting or capturing a photo sends it to its capture-check endpoint.
After both photos pass, press **قارن الصورتين** to send the pair to
`/verify`. The result shows the decision and provides expandable
diagnostics. See [local audit storage](capture-validation.md#local-review)
for the records and face crops the API saves.

```bash
curl -F 'id_image=@id.jpg;type=image/jpeg' \
     -F 'selfie_image=@selfie.png;type=image/png' \
     http://127.0.0.1:8000/verify
```

## Run the API tests

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

The camera lifecycle tests use the built-in test runner in Node.js 22.

```bash
node --test tests/test_camera.mjs
```

## Run the local tools

`scripts/demo.py` uses the same verifier as the HTTP API.

```bash
python scripts/demo.py id.jpg selfie.png
```

Install Matplotlib and scikit-learn alongside the project dependencies
for the LFW evaluation tools. The full benchmark also needs the LFW
dataset. Run the script with `--help` to see its dataset and sampling options.

```bash
python -m pip install -r requirements.txt matplotlib scikit-learn
python evaluation/evaluate.py --help
```

See the [quality and performance measurements](quality-and-performance.md)
for the full-verifier benchmark and the CPU thread setting.

See [capture validation and local audit](capture-validation.md) for the
document checks, retake guidance, and report commands.

## Deploy on Vercel

Import the existing GitHub repository `rawaneldoador/IDVerify` and select
`dev` as the production branch. Set the root directory to the repository root.
The repository's Vercel configuration targets FastAPI. Its build step fetches
the inference weights from the upstream release and verifies their SHA-256
hashes before packaging them with the function.

The model bundle requires Fluid compute with Large Functions support. The
local Vercel Python build produced a function of approximately 567 MB.
For an existing project, check its Large Functions setting before deploying.
[Vercel function limits](https://vercel.com/docs/functions/limitations#large-functions-beta)

After deployment, open `/health` to check that the two models loaded and
`/test-config` to confirm the 2 MiB upload limit and disabled audit storage.
Use the HTTPS homepage to test an ID photo and selfie together.
