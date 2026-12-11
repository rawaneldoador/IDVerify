
"""Downloads buffalo_l (det_10g.onnx + w600k_r50.onnx) into weights/."""
import urllib.request, zipfile, pathlib
URL = "https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip"
d = pathlib.Path(__file__).parent
z = d / "buffalo_l.zip"
if not (d / "det_10g.onnx").exists():
    print("downloading..."); urllib.request.urlretrieve(URL, z)
    zipfile.ZipFile(z).extractall(d); z.unlink()
print("done:", [p.name for p in d.glob("*.onnx")])
