import hmac
import io
import os

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from PIL import Image
from rembg import new_session, remove

MODEL_NAME = "isnet-general-use"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_DIMENSION = 2000

API_KEY = os.environ.get("API_KEY")
if not API_KEY:
    raise RuntimeError("API_KEY environment variable is not set")

SESSION = new_session(MODEL_NAME)

app = FastAPI()


@app.get("/health")
def health():
    return JSONResponse({"status": "ok", "model": MODEL_NAME})


@app.post("/v1/remove-background")
async def remove_background(request: Request, x_api_key: str = Header(default="")):
    if not hmac.compare_digest(x_api_key, API_KEY):
        raise HTTPException(status_code=401, detail="invalid API key")

    form = await request.form()
    upload = form.get("file")
    if upload is None:
        raise HTTPException(status_code=400, detail="missing file field")

    chunks = []
    total = 0
    while True:
        chunk = await upload.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="file exceeds 10 MB limit")
        chunks.append(chunk)

    image = Image.open(io.BytesIO(b"".join(chunks)))
    image.load()
    if image.width > MAX_DIMENSION or image.height > MAX_DIMENSION:
        image.thumbnail((MAX_DIMENSION, MAX_DIMENSION))

    result = remove(image, session=SESSION, alpha_matting=False)

    buffer = io.BytesIO()
    result.save(buffer, format="PNG")
    return Response(content=buffer.getvalue(), media_type="image/png")
