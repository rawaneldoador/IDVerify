# Verification API

`GET /health` returns `{"status":"ok"}` when the verification model is ready.

`POST /verify` compares the face in an ID card photo with a selfie. Send a
`multipart/form-data` request with two file fields, `id_image` and
`selfie_image`. Both accept JPEG and PNG uploads up to 10 MiB each. The
response includes the model's decision, similarity, thresholds, quality
metrics, and reasons.

A completed comparison returns HTTP 200 for all three model decisions
(`match`, `no_match`, and `unable_to_verify`). A missing required field
returns 422, an empty upload returns 400, an oversized upload returns 413,
and an unsupported media type returns 415. Both endpoints return 503 when
the model weights are missing. Restart the service after installing the
weights so it can load the models.

## Run locally

Run these commands from the repository root.

```bash
python -m pip install -r requirements.txt
python weights/download_weights.py
python -m uvicorn app.main:app
```

Open `http://127.0.0.1:8000/test` to upload both images and view the verification
result. Use `/docs` for Swagger UI, or send a request from the terminal.

The test page can capture either image with **صوّر البطاقة** or **التقط سيلفي**.
Grant camera access in the browser, frame the image, and press **التقط الصورة**.
The page previews the JPEG and sends it when you press **قارن الصورتين**.
The camera needs localhost or HTTPS. The upload fields provide another way
to choose each image. [Camera permissions and secure contexts](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia)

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
