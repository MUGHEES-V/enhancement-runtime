# enhancement-runtime

[![tests](https://github.com/MUGHEES-V/enhancement-runtime/actions/workflows/test.yml/badge.svg)](https://github.com/MUGHEES-V/enhancement-runtime/actions/workflows/test.yml)

A template for running several image enhancements behind one runtime. The request validation, the runner, the error handling, the API server and the deployment shapes are written once, and each enhancement plugs in as one small class. The point is that when something breaks in deployment, I fix it once for every enhancement.

The three enhancements here (contrast, white balance, straightening) are **stand-ins**. They use NumPy and Pillow only, no model, and exist to exercise the runtime. They are not product-quality enhancements. This repo is a template distilled from the pattern of a shared runtime. It is not production code. I worked on a platform where eight enhancements shared one runtime this way; that code belongs to the client and none of it is here.

![Before and after strips for the three stand-in enhancements](media/demo.png)

## The runner contract

Every enhancement is a class with two steps. The runner calls them in this order:

1. **The request is validated.** The image (base64, or a local path for the CLI), the enhancement name and its typed parameters are checked with Pydantic. A bad request is refused here and the enhancement never runs.
2. **`compute(image, params) -> Plan`.** The cheap step. It decides what would change and sets `unchanged` when the photo needs nothing.
3. **Unchanged returns early.** If `plan.unchanged` is true, or the request says `plan_only`, `apply` is not called. A plan-only answer carries the plan and no image.
4. **`apply(image, plan) -> image`.** The expensive step. It renders the output.

The response says which enhancement ran, whether the photo was changed, the plan, the timings and the output image.

## Add an enhancement

One file, one registration line. A file such as `src/enhancement_runtime/enhancements/invert.py` would hold this:

```python
from PIL import ImageOps
from enhancement_runtime import Enhancement, Params, Plan


class Invert(Enhancement):
    name = "invert"
    description = "Invert the colours."
    Params = Params  # or a subclass with typed, ranged fields

    def compute(self, image, params):
        return Plan(unchanged=False, reason="Invert every channel.")

    def apply(self, image, plan):
        return ImageOps.invert(image)
```

And one line in `register_builtins` in `src/enhancement_runtime/enhancements/__init__.py`:

```python
registry.register(Invert)
```

Nothing else changes. The runner, the HTTP app, the SageMaker-style app, the Lambda handler and the CLI pick it up, with the same validation and the same errors. `tests/test_registry.py` proves this by defining an enhancement inside the test, registering it, and running it through all three server shapes.

Parameters are a Pydantic model with ranges, for example `low_percentile: float = Field(1.0, ge=0, le=20)`. An out-of-range value comes back as a 422 that names the field. `GET /enhancements` lists every name with its parameter schema.

## Serving shapes

All of them call one `Service` object, which owns the API key check, the JSON parsing and the error bodies.

**FastAPI** (`/health`, `/enhancements`, `POST /enhance`):

```
pip install -e ".[server]"
uvicorn --factory enhancement_runtime.http_app:create_app --port 8080

curl -s localhost:8080/enhance -H "content-type: application/json" \
  -d "{\"enhancement\": \"contrast\", \"image_base64\": \"$(base64 -w0 photo.jpg)\"}"
```

**SageMaker-style** (`GET /ping`, `POST /invocations`), the same runner behind the two routes that container contract uses:

```
uvicorn --factory enhancement_runtime.sagemaker_app:create_app --port 8080

curl -s localhost:8080/invocations -H "content-type: application/json" \
  -d "{\"enhancement\": \"white_balance\", \"image_base64\": \"$(base64 -w0 photo.jpg)\", \"plan_only\": true}"
```

**AWS Lambda-style** (`handler(event, context)`, an API-gateway-like event with a JSON body, no AWS library needed):

```python
from enhancement_runtime.lambda_handler import handler

event = {
    "httpMethod": "POST",
    "path": "/enhance",
    "headers": {},
    "body": '{"enhancement": "straighten", "image_base64": "...", "params": {"angle_degrees": 3.5}}',
}
handler(event, None)   # {"statusCode": 200, "headers": {...}, "body": "{...}", "isBase64Encoded": False}
```

**Command line**:

```
enhance photo.jpg --enhancement contrast --out out.jpg
enhance photo.jpg --enhancement contrast --plan-only
enhance photo.jpg -e straighten -o out.png -p angle_degrees=3.5
enhance --list
```

It prints the plan and timings as JSON and writes the image to `--out`. It exits 1 with the error body on stderr if the request fails.

**Request body** (HTTP, SageMaker-style and Lambda): `enhancement`, `image_base64`, optional `params`, `plan_only` and `output_format` (`png` or `jpeg`). The servers refuse `image_path`. Only the CLI reads local paths.

**API key.** Set `ENHANCE_API_KEY` and every route except `/health` and `/ping` needs a matching `x-api-key` header, or the answer is 401. Leave it unset and the servers are open. Other settings: `ENHANCE_MAX_PIXELS` (default 25,000,000) and `ENHANCE_TIME_BUDGET_S` (default 30).

## What the runtime handles once, for every enhancement

| Case | Answer | Code |
|---|---|---|
| Not valid JSON, or not a JSON object | 400 | `invalid_json` |
| Image that cannot be decoded, or bad base64 | 400 | `undecodable_image` |
| Image over the pixel limit | 413 | `image_too_large` |
| Unknown enhancement | 404 | `unknown_enhancement` |
| Bad request or bad parameters | 422, with the field named | `invalid_request` |
| Missing or wrong API key, when one is set | 401 | `unauthorised` |
| The enhancement raises | 500, with a request id and no stack trace in the body | `internal_error` |
| Over the time budget | 504 | `timeout` |

Every error body has the same shape: `{"error": {"code", "message", "request_id", "field"?}}`. The stack trace of a failure goes to the log, with the request id, and not to the client. The error tests are parametrised over every registered enhancement and every serving shape. A separate test counts calls to `apply` to show it is skipped for an unchanged photo and for a plan-only request, on each shape.

## Demo

`python tools/demo.py` draws a small grey picture, makes a degraded copy for each enhancement (flattened, tinted, rotated), runs both copies through the runner, writes the strip above to `media/demo.png` and prints the plans and timings. The clean copy goes through too, to show the early return. The block below is written into this file by `python tools/demo.py --update-readme`, not typed.

<!-- demo-output:start -->
```
Python 3.12.10 on Windows 11. Timings are from one run on this machine and are not a benchmark.
contrast / degraded photo: changed=True
  plan: Stretch brightness 100..160 to 0..255. (low=100.0, high=160.0)
  compute 6.43 ms, apply 0.44 ms, total 8.37 ms
contrast / clean photo: changed=False
  plan: The photo already spans the brightness range. (low=0.0, high=255.0)
  compute 0.25 ms, apply not called, total 0.95 ms
white_balance / degraded photo: changed=True
  plan: Scale the channels so their averages match. (gains=[0.772, 0.9959, 1.4274], cast=0.4274)
  compute 0.51 ms, apply 0.31 ms, total 1.46 ms
white_balance / clean photo: changed=False
  plan: The colour cast is under the threshold. (gains=[1.0, 1.0, 1.0], cast=0.0)
  compute 0.45 ms, apply not called, total 1.1 ms
straighten / degraded photo: changed=True
  plan: Rotate by -4 degrees (estimated). (angle_degrees=-4.0, source=estimated)
  compute 7.95 ms, apply 1.09 ms, total 10.68 ms
straighten / clean photo: changed=False
  plan: The estimated angle is under the 1 degree limit. (angle_degrees=0.0, source=estimated)
  compute 7.95 ms, apply not called, total 8.55 ms
```
<!-- demo-output:end -->

The timings come from one run on one machine. They are not a benchmark.

## Tests

```
pip install -e ".[dev]"
pytest
```

They run offline in a few seconds. Pictures are drawn in the tests, the HTTP shapes use the in-process test client, and nothing opens a port.

## Docker and CI

`Dockerfile` builds the HTTP server on a slim Python image: no GUI libraries, a non-root user, a health check. `Dockerfile.lambda` puts the same runner in a Lambda container image.

`.github/workflows/test.yml` runs on every push to `main` and every pull request, with `contents: read` only. It has two jobs:

- **test**: Python 3.11 and 3.13, `pip install -e ".[dev]"`, `pytest`. This job calls the reusable workflow `.github/workflows/reusable-test.yml`.
- **docker image**: `docker build`, `docker run`, wait for `/health`, send one real `POST /enhance` with a tiny picture made on the fly by `tools/smoke_test.py`, and fail if the answer is wrong. It also checks the container is not running as root.

`reusable-test.yml` is the shared test step (`on: workflow_call`) that a repo holding one enhancement could call. It has only been exercised from this repo, through `test.yml`.

The Docker image is built and smoke-tested in CI only. I have not built it on my own machine.

## What was run

On 8 December 2026, on Windows 11, with Python 3.12.10:

- `pytest`: 275 passed, with one deprecation warning from the test client library. The last line of output is `275 passed, 1 warning in 2.88s`.
- `python tools/demo.py --update-readme`: wrote `media/demo.png` and the output block above.
- `enhance` from the command line on a picture drawn by the demo: plan-only, a full run to JPEG and PNG, an unknown enhancement, a bad parameter and `--list`. The same cases are in `tests/test_cli.py`.
- `tools/smoke_test.py`, the script the Docker job uses, against the HTTP app run with `uvicorn` on a spare port for a few seconds and then stopped. It printed that the smoke test passed. This is the script, not the container.
- I broke the runner by hand twice, once to call `apply` on an unchanged photo and once to call it on a plan-only request. The call-count tests failed both times, and I put the file back.
- On GitHub Actions, the first push ran all three jobs and they passed: the tests on Python 3.11 and on 3.13 through the reusable workflow, and the Docker job, which built the image, started the container, checked it does not run as root and got a correct answer to one real `POST /enhance`.

Not run:

- No cloud deployment of any kind: no AWS Lambda, no SageMaker, no API gateway. The Lambda and SageMaker-style shapes have only seen fake events and the in-process client.
- `Dockerfile.lambda`, which is built nowhere. The HTTP image is built in CI only, not on my machine.
- The reusable workflow from any other repo. It has only been called from this one.
- Python 3.11 and 3.13 on my machine. They run in CI.
- Any load, concurrent requests or large pictures.

## Limits

- **The enhancements are stand-ins.** The contrast stretch is a linear map between two percentiles. The white balance assumes the scene averages to grey, which is wrong for a scene that is mostly one colour. The straightening estimate looks for horizontal edges only and can be fooled by a picture without any, and it fills the corners with the average colour of the photo.
- **A timeout answers the client but cannot kill the work.** The request thread is abandoned. It is not stopped, and `apply` is skipped only if the budget ran out before it started. Real isolation would need a process per request.
- **The pixel limit is checked from the image header.** The size of the request body is not limited here. Set that at the gateway or the server.
- **Pictures are converted to RGB.** Transparency is dropped, EXIF rotation is ignored, and the output is PNG or JPEG only.
- **Base64 in a JSON body** suits small pictures. Lambda and API gateways cap the request size.
- **The SageMaker-style shape follows the container contract as I understand it** (`/ping` and `/invocations`). I have not run it on SageMaker.
- **One static API key** and no rate limiting.
- **The dependencies have lower bounds and no pinned versions.**

## Licence

[MIT](LICENSE). Made by Muhammad Mughees Ul Haq.
