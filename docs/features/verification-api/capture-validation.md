# Capture validation and local audit

## Capture requirements

Provide a clear selfie and a photo of the portrait side of one card.
Keep all four edges visible when taking a new photo. A tight card crop
can also pass if the portrait and separated rows of printed details are
clear. Both files must be single-frame JPEG or PNG
images, at least 96 pixels on each side, at most 8192 pixels on any edge,
and at most 24 megapixels. HTTP uploads also have a 10 MiB limit per file.

The ID path looks for a card-shaped outline and rectifies its perspective.
If the frame is already cropped, it checks card-like proportions, the
position and size of the portrait, and rows of printed details. It checks
the card's size, details outside the portrait, portrait resolution, and
face quality. When the detected landmarks lack an upright layout, the
verifier tries the other landscape orientation.

The selfie requires one visible face with enough size, detail, and
frontal pose. The verifier checks face position, tilt, lighting, focus,
and signs of glare. A card-shaped image containing a small portrait
is rejected in the selfie slot. The test page shows a retake instruction
next to the field that failed. [NIST face image quality](https://pages.nist.gov/frvt/html/frvt_quality.html)

The checks are capture heuristics. A pass indicates the images satisfy
the capture checks and can be compared. Document authenticity, liveness,
and security-feature verification need separate checks.

## Local review

Set `IDVERIFY_AUDIT_DIR` to a directory outside the checkout and restart
the server to enable review records.

```bash
IDVERIFY_AUDIT_DIR="$HOME/.local/state/idverify/verification-audit" \
  python -m uvicorn app.main:app --host 127.0.0.1 --port 8011
python scripts/review_verification_audit.py "$HOME/.local/state/idverify/verification-audit"
```

Use the `audit_id` shown beside a photo or a comparison result to open
its case directory. A capture check writes `result.json` with the
capture role, validity, quality measurements, retake reasons, and
processing time. A comparison writes the model names, decision,
similarity, thresholds, quality measurements, and verification time.
`id_face.png` and `selfie_face.png` store the 112×112 aligned crops
when available from a comparison. A capture check writes metadata only.
Uploads stopped by file validation before any processing are outside
this audit.

The audit keeps only processed crops and diagnostics. The original
uploads, card text, filenames, and embeddings are not written. The
application writes private case directories and does not serve them
over HTTP. Records remain until you remove them. The summary command
counts decisions and rejection reasons and reports p50/p95 times
separately for capture checks and comparisons. Measuring accuracy
still requires labeled ID and selfie pairs.
