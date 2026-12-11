"""Build private local smoke-test manifests from the AT&T Database of Faces ZIP."""
import argparse
import csv
from pathlib import Path
from zipfile import ZipFile

import cv2
import numpy as np


# Subjects 1–8 were used for exploratory sizing. Report only on the others.
SUBJECTS = tuple(range(9, 41))


def read_photo(source: ZipFile, subject: int, number: int) -> np.ndarray:
    data = source.read(f"s{subject}/{number}.pgm")
    return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)


def framed(photo: np.ndarray) -> np.ndarray:
    return cv2.copyMakeBorder(photo, 144, 144, 164, 164, cv2.BORDER_CONSTANT, value=(182, 182, 182))


def prepare(archive: Path, output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive) as source:
        for subject in SUBJECTS:
            id_photo = read_photo(source, subject, 1)
            selfie = cv2.resize(read_photo(source, subject, 2), (184, 224), interpolation=cv2.INTER_CUBIC)
            portrait = cv2.resize(id_photo, (184, 224), interpolation=cv2.INTER_CUBIC)
            save(output / f"close-selfie-{subject}.png", selfie)
            save(output / f"close-{subject}.png", portrait)
            save(output / f"selfie-{subject}.png", framed(selfie))
            save(output / f"portrait-{subject}.png", framed(portrait))
            card = np.full((2400, 3840, 3), 182, dtype=np.uint8)
            small = cv2.resize(id_photo, (115, 140), interpolation=cv2.INTER_CUBIC)
            card[600:740, 650:765] = small
            save(output / f"small-{subject}.jpg", card)

    for name, extension in (("portrait", "png"), ("close", "png"), ("small", "jpg")):
        with (output / f"{name}.csv").open("w", newline="", encoding="utf-8") as file:
            rows = csv.writer(file)
            rows.writerow(("id_image", "selfie_image", "same_person"))
            for index, subject in enumerate(SUBJECTS):
                impostor = SUBJECTS[(index + 1) % len(SUBJECTS)]
                id_name = f"{name}-{subject}.{extension}"
                selfie_prefix = "close-selfie" if name == "close" else "selfie"
                rows.writerow((id_name, f"{selfie_prefix}-{subject}.png", 1))
                rows.writerow((id_name, f"{selfie_prefix}-{impostor}.png", 0))


def save(path: Path, image: np.ndarray) -> None:
    if not cv2.imwrite(str(path), image):
        raise OSError(f"Could not write {path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    prepare(args.archive, args.output)
