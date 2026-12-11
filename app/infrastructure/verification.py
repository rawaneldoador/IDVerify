from idverify.pipeline import IDVerifier, WEIGHTS


def load_verifier() -> IDVerifier | None:
    if not all((WEIGHTS / name).is_file() for name in ("det_10g.onnx", "w600k_r50.onnx")):
        return None
    return IDVerifier()
