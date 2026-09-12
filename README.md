# rembg-api

Self-hosted background removal for Gabinete IA. A minimal FastAPI wrapper around
[`rembg`](https://github.com/danielgatis/rembg), built to run on a shared 4 vCPU / 8 GB
production box next to other services.

## Contract

- `POST /v1/remove-background` — multipart field `file`, header `X-API-Key`.
  - `200 image/png` — cutout with alpha channel (colour type 6).
  - `401` — missing or wrong `X-API-Key`.
  - `413` — upload larger than 10 MB.
- `GET /health` — `{"status": "ok", "model": "isnet-general-use"}`, no auth.

## Environment variables

- `API_KEY` (required) — the app refuses to boot if unset. Compared with
  `hmac.compare_digest` to avoid timing attacks.

## Why `isnet-general-use`

Three model options were on the table:

- `u2netp` (4.7 MB) — fast and tiny, but visibly ragged edges. Not good enough for a
  public Instagram post.
- `u2net` (176 MB) — same footprint as isnet, worse edge quality.
- `isnet-general-use` (179 MB, **chosen**) — DIS-trained, holds thin strokes (logo
  lettering) and hair, which is the actual failure mode we're fixing.
- `birefnet-lite` (~224 MB, 1024² input) — better edges still, but 3-5x the CPU time and
  over 1 GB peak RSS. Not viable on a box that also runs production.

**Do not upgrade to birefnet or any larger model on this box** without also giving the
service its own dedicated host — see the memory numbers below.

## Why the limits are set this way

- `OMP_NUM_THREADS=2` in the Dockerfile — left unset, onnxruntime grabs all available
  cores and starves production during a cutout.
- Images are downscaled to 2000 px on the longest side before `remove()` — a 10 MB JPEG
  can decode to an 8000x6000 RGBA array (~190 MB), far outside what the model needs.
- `alpha_matting=False` (the rembg default, kept explicit in code) — alpha matting is
  slow and memory-hungry for a marginal quality gain here.
- `uvicorn --workers 1` — a second worker means a second 179 MB model resident in RAM.

## Measured memory

Tested locally with `docker run --rm -m 1g -e API_KEY=test -p 8000:8000 rembg-api`:

- Idle after boot, before any request: model already loaded into the container's page
  cache from disk (baked into the image), cgroup memory usage sits close to the 1 GiB
  limit almost immediately.
- Under load (2400x2400 JPEG, downscaled to 2000 px, one cutout): cgroup
  `memory.current` measured at **~1.07 GB, i.e. pegged at the 1 GiB limit** in this test.
  The container did not get OOM-killed and `/health` kept responding, but there is very
  little headroom left — most of the usage is the 179 MB ONNX model plus the
  numpy/onnxruntime/opencv stack held resident, not a leak per request.
- **Recommendation:** deploy with `limits_memory: "1g"` as the floor, not a comfortable
  ceiling. If this pegs the limit in production under concurrent requests, raise to
  `1.5g`-`2g` rather than trying to shrink further — the model and runtime footprint is
  largely fixed at this quality tier.

## Local test

```sh
docker build -t rembg-api .
docker run --rm -m 1g -e API_KEY=test -p 8000:8000 rembg-api
curl -f localhost:8000/health
curl -f -H "X-API-Key: test" -F file=@sample.jpg localhost:8000/v1/remove-background -o out.png
```
