# API integration

IDVerify runs as one FastAPI application with modules organized by layer.

- `app/main.py` sets up the application, its lifespan, and router registration.
- `app/api/v1/` holds routes for health and verification. The routers use the shared upload validation and verifier dependency in `app/api/`.
- `app/schemas/` defines the HTTP response models.
- `app/infrastructure/verification.py` loads the model weights. The verification pipeline in `idverify/` also serves the CLI and evaluation scripts.

`app.main:app` is the application entry point. The HTTP routes are
`/health` and `/verify`, and the browser test page is at `/test`.

See the [verification API contract](../../features/verification-api/api.md)
for the request fields, responses, and local run commands.
