import hmac
import hashlib
import time
import requests
import base64
import sys
import os

SECRET = os.environ.get("SHARED_SECRET", "secretkey").encode()
URL = "https://your-api-id.execute-api.us-east-1.amazonaws.com/remove"


def sign(image_bytes):
    timestamp = str(int(time.time()))
    body_hash = hashlib.sha256(image_bytes).hexdigest()
    msg = (timestamp + "\n" + body_hash).encode()
    signature = hmac.new(SECRET, msg, hashlib.sha256).hexdigest()
    return timestamp, signature, body_hash


def send(image_path):
    try:
        with open(image_path, "rb") as f:
            img = f.read()
    except FileNotFoundError:
        print(f"Image not found: {image_path}")
        return

    ts, sig, body_hash = sign(img)
    print(f"[DEBUG] Local unix time: {int(time.time())}")
    print(f"[DEBUG] Timestamp: {ts}")
    print(f"[DEBUG] Body SHA256: {body_hash}")
    print(f"[DEBUG] Signature: {sig}")

    headers = {
        "X-Timestamp": ts,
        "X-Signature": sig,
        "X-Body-Hash": body_hash,
        "Content-Type": "application/octet-stream",
    }

    try:
        resp = requests.post(URL, headers=headers, data=img, timeout=60)
    except requests.exceptions.RequestException as e:
        print("Request error:", e)
        return

    print(
        f"[RESULT] HTTP {resp.status_code} Content-Type: {resp.headers.get('Content-Type')}"
    )
    if resp.status_code != 200:
        print("Failed:", resp.status_code, resp.text[:1000])
        return

    ct = resp.headers.get("Content-Type", "")
    if ct.startswith("image/"):
        out_path = "out.png"
        with open(out_path, "wb") as out:
            out.write(resp.content)
        print("Saved", out_path)
    else:
        try:
            data = resp.json()
            body = data.get("body")
            if body:
                out_path = "out.png"
                with open(out_path, "wb") as out:
                    out.write(base64.b64decode(body))
                print("Saved", out_path)
            else:
                print("No body in JSON response:", data)
        except Exception as e:
            print("Failed to parse response as JSON:", e)
            print("Raw response:", resp.text[:500])


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "test.jpg"
    send(path)
