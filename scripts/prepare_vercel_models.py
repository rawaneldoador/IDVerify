"""Install the exact IDVerify ONNX weights into the Vercel function at build time."""

from hashlib import file_digest
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile

RELEASE = "https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip"
MODELS = {
    "det_10g.onnx": "5838f7fe053675b1c7a08b633df49e7af5495cee0493c7dcf6697200b85b5b91",
    "w600k_r50.onnx": "4c06341c33c2ca1f86781dab0e829f88ad5b64be9fba56e56bc9ebdefc619e43",
}
WEIGHTS = Path(__file__).resolve().parents[1] / "weights"


def sha256(path: Path) -> str:
    with path.open("rb") as model:
        return file_digest(model, "sha256").hexdigest()


def prepare_models() -> None:
    WEIGHTS.mkdir(exist_ok=True)
    if all((path := WEIGHTS / name).is_file() and sha256(path) == digest for name, digest in MODELS.items()):
        print("Verified both IDVerify ONNX weights")
        return

    with TemporaryDirectory(dir=WEIGHTS) as temp_dir:
        temp = Path(temp_dir)
        archive_path = temp / "buffalo_l.zip"
        with urlopen(RELEASE, timeout=60) as response, archive_path.open("wb") as archive_file:
            copyfileobj(response, archive_file, length=1024 * 1024)

        with ZipFile(archive_path) as archive:
            for name, digest in MODELS.items():
                path = temp / name
                with archive.open(name) as model, path.open("wb") as destination:
                    copyfileobj(model, destination, length=1024 * 1024)
                if sha256(path) != digest:
                    raise ValueError(f"SHA-256 mismatch for {name}")

        for name in MODELS:
            (temp / name).replace(WEIGHTS / name)
    print("Installed both verified IDVerify ONNX weights")


if __name__ == "__main__":
    prepare_models()
    (WEIGHTS / "vercel-runtime").touch()
