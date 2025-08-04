```markdown
# Background Removal Microservice (AWS Lambda + HTTP API + HMAC Authorizer)

This project provides a **serverless background removal** service using `rembg` inside a containerized AWS Lambda, protected by a lightweight **HMAC+timestamp+body-hash authorizer**. The design aims to be low-cost / free-tier friendly while delivering authenticity and freshness guarantees.

## Architecture Overview

1. **Client** signs an image upload by computing:

   * A current Unix timestamp.
   * SHA256 hash of the raw image bytes.
   * An HMAC-SHA256 signature over `"{timestamp}\n{body_hash}"` using a shared secret.

2. **API Gateway (HTTP API v2)** exposes a `POST /remove` endpoint. Requests flow through:

   * **Lambda Authorizer**, which validates signature, timestamp freshness, and body hash.
   * **Processor Lambda**, which strips the image background and returns a PNG.

3. **Security controls**:

   * Timestamp skew enforcement (±120 seconds) to limit replay.
   * HMAC for integrity/authenticity.
   * Support for future enhancements: nonces, per-client keys, secret rotation, rate limiting.

---

## Prerequisites

* AWS account with permissions for ECR, Lambda, and API Gateway HTTP APIs.
* Docker (with buildx) installed locally.
* Python 3.11 for the test client (`requests` library).
* VSCode + AWS Toolkit for GUI workflows.

---

## Local Preparation

1. Clone this repository and `cd` into it.
2. Install any Python client dependencies:

   ```
   pip install requests python-dotenv
   ```
3. (Optional) Define `SHARED_SECRET` locally for testing:

   ```
   $env:SHARED_SECRET="supersecretkey"
   ```
4. Sync your system clock if timestamp checks are active:

   ```
   w32tm /resync
   ```

---

## Processor Lambda (Container)

### 1. requirements.txt

```
numpy==1.25.2
rembg==2.0.67
pillow
onnxruntime==1.15.1
```

### 2. Dockerfile

```dockerfile
FROM public.ecr.aws/lambda/python:3.11

RUN pip install --upgrade pip setuptools wheel

COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.txt

RUN mkdir -p /var/task/.u2net \
&& curl -L https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2net.onnx \
-o /var/task/.u2net/u2net.onnx \
&& chmod -R a+r /var/task/.u2net

COPY processor.py ${LAMBDA_TASK_ROOT}/processor.py

ENV NUMBA_DISABLE_JIT=1
ENV U2NET_HOME=/var/task/.u2net
ENV XDG_CACHE_HOME=/tmp/.cache

CMD ["processor.handler"]
```

### 3. Build & Push

Replace `<account>`:

```bash
docker buildx create --use --name mybuilder
docker buildx inspect --bootstrap
docker buildx build --platform=linux/amd64 --load -t bgremover:latest .

aws ecr get-login-password --region us-east-1 \
  | docker login --username AWS --password-stdin <account>.dkr.ecr.us-east-1.amazonaws.com

aws ecr create-repository --repository-name bgremover --region us-east-1 || echo "Repo exists"

docker tag bgremover:latest <account>.dkr.ecr.us-east-1.amazonaws.com/bgremover:latest
docker push <account>.dkr.ecr.us-east-1.amazonaws.com/bgremover:latest
```

### 4. Lambda Configuration

* **Function**: Container image → your repo image.
* **Architecture**: x86_64
* **Memory**: 1024 MB (or more)
* **Timeout**: 30 seconds (or more)
* **Env Vars**:

  * `NUMBA_DISABLE_JIT=1`
  * `U2NET_HOME=/var/task/.u2net`
  * `XDG_CACHE_HOME=/tmp/.cache`

What they do:

* `NUMBA_DISABLE_JIT=1`: Disables problematic JIT/caching from numba/pymatting.
* `U2NET_HOME=/var/task/.u2net`: Points `rembg` to the baked model so it doesn't download.
* `XDG_CACHE_HOME=/tmp/.cache`: Writable cache location.

Note: Do not override `HOME` to an unwritable path.

---

## Authorizer Lambda

### Purpose

Validates each incoming request's authenticity and freshness before allowing the processor to run by checking:

* Required headers (`x-timestamp`, `x-body-hash`, `x-signature`).
* Timestamp skew within ±120 seconds.
* HMAC signature over `"{timestamp}\n{body_hash}"`.

### Deployment

* Create a separate Python Lambda for the authorizer.
* Set environment variable: `SHARED_SECRET` (e.g., `supersecretkey`).
* Handler should implement the signature + timestamp logic.

---

## HTTP API v2 Setup

1. Create or use an existing HTTP API.
2. Add route: `POST /remove`.
3. Create a Lambda authorizer:

   * Identity sources:

     * `$request.header.x-timestamp`
     * `$request.header.x-body-hash`
     * `$request.header.x-signature`
4. Attach the authorizer to the `POST /remove` route.
5. Enable auto-deploy or manually deploy to the `$default` stage.

---

## Client Test

Example usage:

1. Compute current Unix timestamp.
2. Compute SHA256 of the image.
3. Create message: `"{timestamp}\n{body_hash}"`.
4. HMAC-SHA256 sign with shared secret.
5. POST the image to the endpoint with headers:

   * `X-Timestamp`
   * `X-Body-Hash`
   * `X-Signature`
   * `Content-Type: application/octet-stream`
6. You can test this with python test.py test.jpg

On success, you receive the background-removed PNG. On errors, check status and returned JSON.

---

## Environment Variables Summary

### Authorizer Lambda

* `SHARED_SECRET`: Secret for HMAC signing/verification.

### Processor Lambda

* `NUMBA_DISABLE_JIT=1`: Prevents numba caching issues.
* `U2NET_HOME=/var/task/.u2net`: Pre-baked model location.
* `XDG_CACHE_HOME=/tmp/.cache`: Writable cache directory.

---

## Security Considerations

* **Replay Protection**: Timestamp skew (±120s) limits replays. Stronger approach: add a nonce and reject duplicates.
* **Secret Management**: Protect `SHARED_SECRET` (use Secrets Manager / KMS encryption). Rotate periodically.
* **Rate Limiting**: Use API Gateway throttling or WAF to block abusive patterns.
* **Signature Scope**: Currently covers timestamp & body hash; consider adding method/path/client ID for expanded security.
* **Logging**: Monitor signature mismatches and authorization failures.

---

## Troubleshooting

* **403 Forbidden**: Authorizer rejected the request. Common causes:

  * Missing headers.
  * Signature mismatch.
  * Timestamp skew too large.
* **Cold Start Delay**: Ensure the model is baked in and sufficient memory is allocated.
* **Numba Errors**: Confirm `NUMBA_DISABLE_JIT=1` is set.
* **Unexpected Model Download**: Verify `U2NET_HOME` is pointing to baked path and file permissions allow read.

---

## Optional Enhancements

* Per-client secrets with `X-Client-ID` for revocation.
* Nonce tracking to eliminate even short-window replay.
* Infrastructure-as-Code (AWS SAM/CDK) for reproducibility.
* Metrics/alerts on auth failures.
* Public frontends or pre-signed access proxies.

---

## Deployment Summary

1. Build and push container image to ECR.
2. Deploy processor Lambda (with env vars).
3. Deploy authorizer Lambda (with shared secret).
4. Configure HTTP API and attach authorizer.
5. Sync clocks if timestamp checking is on.
6. Run client to test image upload & receive output.

---

## Free / Cost Notes

* Lambda free tier covers significant usage; small workloads likely stay free.
* Authorization avoids wasted invocations from unauthorized callers.
* HTTP API v2 is cost-efficient compared to REST APIs.

---

## License

Specify your license here (e.g., MIT).
```