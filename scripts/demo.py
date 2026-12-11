"""Usage: python scripts/demo.py id.jpg selfie.jpg"""
import sys, json, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from app.infrastructure.verification import create_verifier

v = create_verifier()
res = v.verify(open(sys.argv[1], "rb").read(), open(sys.argv[2], "rb").read())
print(json.dumps(res, indent=2))
