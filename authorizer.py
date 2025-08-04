import os
import hmac
import hashlib
import logging
import time

logger = logging.getLogger()
logger.setLevel(logging.INFO)

SECRET = os.environ.get("SHARED_SECRET").encode()  # need to put SHARED_SECRET in env
SKEW_ALLOWANCE = 120


def handler(event, context):
    logger.info(f"Authorizer invoked. Headers: {event.get('headers')}")
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    ts = headers.get("x-timestamp", "")
    sig = headers.get("x-signature", "")
    body_hash = headers.get("x-body-hash", "")

    if not sig:
        logger.info("Missing signature.")
        return {"isAuthorized": False}

    if not body_hash:
        logger.info("Missing body hash.")
        return {"isAuthorized": False}

    if not ts:
        logger.info("Missing timestamp.")
        return {"isAuthorized": False}
    try:
        req_ts = int(ts)
    except ValueError:
        logger.info(f"Invalid timestamp: {ts}")
        return {"isAuthorized": False}

    now = int(time.time())
    if abs(now - req_ts) > SKEW_ALLOWANCE:
        logger.info(f"Timestamp skew too large: now={now}, req_ts={req_ts}")
        return {"isAuthorized": False}

    msg = (ts + "\n" + body_hash).encode()
    expected = hmac.new(SECRET, msg, hashlib.sha256).hexdigest()

    logger.info(f"Computed signature: {expected}, Provided signature: {sig}")
    if not hmac.compare_digest(expected, sig):
        logger.info("Signature mismatch.")
        return {"isAuthorized": False}

    logger.info("Authorization succeeded.")
    return {"isAuthorized": True, "context": {"user": "signed-client"}}
