# Verification quality and CPU performance

## Detection and inference

- SCRFD maps detections using the actual horizontal and vertical resize
  ratios and clips boxes to the visible image. It decodes anchors only
  for proposals that pass the score threshold.
- If the full-frame pass finds no face in a large ID image, the detector
  checks up to four overlapping crops with the same ONNX session and
  compares visible face sizes in original-image coordinates. A crop that
  cuts a face at an internal tile edge is skipped. The quality checks
  still apply to the selected face.
- A low-confidence ID detection gets one focused retry. A replacement
  must score higher and overlap the original box by at least 50% IoU.
- A tight crop up to 512 pixels on its longest edge gets one retry with
  padding if the first pass finds no face. The selfie still requires
  a single face. The retry maps boxes and landmarks back to the input.
- The verifier collects quality diagnostics from both inputs. It runs
  ArcFace only when both faces can be aligned for comparison. A failed
  transform returns `unable_to_verify` with an `*_alignment_failed`
  reason, and a non-finite score returns `invalid_similarity`.
  The similarity thresholds remain 0.40 and 0.25.
- ONNX Runtime uses up to eight intra-op CPU threads per session by
  default, with idle spinning disabled. Set `IDVERIFY_ORT_THREADS` to
  tune a deployment. A value of `0` restores ONNX Runtime's default
  thread and idle behavior. Measure with the intended worker count.
  [ONNX Runtime threading](https://onnxruntime.ai/docs/performance/tune-performance/threading.html)

## Camera

The browser requests video access when the user selects a camera button.
It prefers the rear camera for the ID and the front camera for the selfie.
The captured JPEG stays in the browser until the user requests a
comparison. Camera tracks stop after capture, cancel, or page exit.
[MediaStreamTrack.stop](https://developer.mozilla.org/en-US/docs/Web/API/MediaStreamTrack/stop)

## Reproduce the evaluation

Use a CSV with `id_image,selfie_image,same_person` columns. File paths
can be relative to the CSV directory, and labels are `1` for genuine pairs
and `0` for impostor pairs. The benchmark reports all three decisions,
including abstentions, along with false-accept rate, true-accept rate, and
latency. It preloads the files into memory to measure inference separately
from disk reads.

To recreate the small-face smoke test, download the ZIP from the
[AT&T Database of Faces](https://www.cl.cam.ac.uk/research/dtg/attarchive/facedatabase.html)
from AT&T Laboratories Cambridge. Run these commands after installing
dependencies and model weights.

```bash
python evaluation/prepare_att_benchmark.py /path/to/att_faces.zip /tmp/idverify-att
python evaluation/benchmark_verification.py /tmp/idverify-att/portrait.csv --workers 4 --face-only
python evaluation/benchmark_verification.py /tmp/idverify-att/close.csv --workers 4 --face-only
python evaluation/benchmark_verification.py /tmp/idverify-att/small.csv --workers 4 --face-only
```

Each manifest has 32 genuine and 32 impostor pairs from subjects 9–40.
Subjects 1–8 were used to explore crop sizing. The portrait case uses
184×224 portraits with margins inside a 512×512 frame, and the close
case uses the portraits directly. The small-face variant places a
115×140 portrait inside a 3840×2400 ID frame and uses a framed selfie.
Production thresholds require a separate evaluation on representative
ID and selfie pairs.

Use the default benchmark mode for real card and selfie pairs. The
`--face-only` option exercises face processing independently of the
document and selfie capture checks.

## Local CPU results

Measured on a Ryzen 7 5800H with ONNX Runtime 1.31.0. The latency fixture
repeated one ordinary portrait pair 28 times after four warm-up
comparisons. Baseline was `8753349` with default ONNX Runtime scheduling.
The updated build used eight intra-op threads and disabled idle spinning.

| Workers | Before p50 / p95 | After p50 / p95 | Before / after pairs per second |
| --- | --- | --- | --- |
| 1 | 500.7 / 642.7 ms | 230.4 / 293.5 ms | 1.94 / 4.14 |
| 4 | 1423.9 / 1603.4 ms | 780.6 / 842.6 ms | 2.82 / 5.19 |

These figures measure warmed inference on this machine. Upload and
browser time are outside the benchmark.

## Labeled smoke-test results

Each row used the same 32 genuine pairs and 32 impostor pairs before and
after the change. An impostor rejected with `no_match` counts as a
correct rejection. An `unable_to_verify` decision counts as an
abstention.

| Image condition | Genuine matches | Correct impostor rejections | Abstentions, out of 64 |
| --- | --- | --- | --- |
| Framed portraits | 32 → 32 | 32 → 32 | 0 → 0 |
| Tight crops | 0 → 32 | 0 → 32 | 64 → 0 |
| Small portrait in a large ID frame | 0 → 32 | 0 → 32 | 64 → 0 |

The benchmark observed zero false accepts in each condition. The same
identities are reused across conditions, and the ID layouts are
synthetic. These counts describe recovery on the smoke suite. Estimate
production false-accept rates and calibrate thresholds separately with
representative ID and selfie pairs.

The retries add model work on difficult images. For example, the tight
crop run with four workers had a p95 of 1630.5 ms while completing the
comparisons. The baseline p95 of 783.5 ms was for abstentions after
detecting no face.
