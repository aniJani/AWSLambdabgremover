import base64
from rembg import remove


def handler(event, context):
    body = event.get("body", "")
    is_b64 = event.get("isBase64Encoded", False)
    if is_b64:
        import base64 as b

        image_bytes = b.b64decode(body)
    else:
        image_bytes = body.encode("latin1")

    try:
        output_bytes = remove(image_bytes)
    except Exception as e:
        return {"statusCode": 500, "body": f"Processing error: {str(e)}"}

    return {
        "statusCode": 200,
        "isBase64Encoded": True,
        "headers": {"Content-Type": "image/png"},
        "body": base64.b64encode(output_bytes).decode(),
    }
