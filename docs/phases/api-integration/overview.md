# API integration

This phase exposes the face verification pipeline through FastAPI.
`api/` handles HTTP requests and response schemas. `idverify/` remains the
entry point for model inference, and `weights/` supplies its model files.
Install project dependencies from the root requirements files and run the
API tests from `tests/`.

See the [verification API contract](../../features/verification-api/api.md)
for the routes, request fields, and local run commands.
