"""
Serverless image moderation Lambda.
Triggered by API Gateway; stores image in S3, calls Rekognition DetectModerationLabels,
writes result to DynamoDB, returns JSON to client.
"""
import base64
import json
import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import boto3

s3 = boto3.client("s3")
rekognition = boto3.client("rekognition")
dynamodb = boto3.resource("dynamodb")

BUCKET = os.environ["BUCKET_NAME"]
TABLE_NAME = os.environ["TABLE_NAME"]
# Rekognition confidence 0-100; labels below this are ignored for rejection decision
MIN_CONFIDENCE = float(os.environ.get("MIN_CONFIDENCE", "50"))
# If True, any moderation label with confidence >= MIN_CONFIDENCE rejects the image
STRICT_MODE = os.environ.get("STRICT_MODE", "true").lower() == "true"


def _is_options(event):
    m = event.get("httpMethod") or event.get("requestContext", {}).get("http", {}).get("method")
    return m == "OPTIONS"


def _floats_to_decimal(obj):
    if isinstance(obj, list):
        return [_floats_to_decimal(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _floats_to_decimal(v) for k, v in obj.items()}
    if isinstance(obj, float):
        return Decimal(str(obj))
    return obj


def _json_default(obj):
    if isinstance(obj, Decimal):
        return float(obj)
    raise TypeError


def lambda_handler(event, context):
    if _is_options(event):
        return _response(200, {})

    try:
        body = _parse_body(event)
        image_bytes = _get_image_bytes(body)

        image_id = str(uuid.uuid4())
        ext = _guess_extension(body)
        s3_key = f"uploads/{image_id}{ext}"

        s3.put_object(
            Bucket=BUCKET,
            Key=s3_key,
            Body=image_bytes,
            ContentType=body.get("contentType", "application/octet-stream"),
        )

        rek_response = rekognition.detect_moderation_labels(
            Image={"Bytes": image_bytes},
            MinConfidence=MIN_CONFIDENCE,
        )

        labels = _normalize_labels(rek_response.get("ModerationLabels", []))
        is_unsafe = _is_unsafe(labels)

        status = "Rejected" if is_unsafe else "Approved"
        now = datetime.now(timezone.utc).isoformat()

        table = dynamodb.Table(TABLE_NAME)
        item = {
            "imageId": image_id,
            "s3Key": s3_key,
            "s3Bucket": BUCKET,
            "status": status,
            "moderationLabels": _floats_to_decimal(labels),
            "createdAt": now,
            "rekognitionModelVersion": rek_response.get("ModerationModelVersion", ""),
        }
        table.put_item(Item=item)

        return _response(
            200,
            {
                "imageId": image_id,
                "status": status,
                "s3Key": s3_key,
                "moderationLabels": labels,
                "message": (
                    "Image passed moderation checks."
                    if status == "Approved"
                    else "Image flagged by content moderation."
                ),
            },
        )
    except ValueError as e:
        return _response(400, {"error": str(e)})
    except Exception as e:
        print(f"Error: {e}")
        return _response(500, {"error": "Internal server error", "detail": str(e)})


def _parse_body(event):
    if not event.get("body"):
        raise ValueError("Missing request body")
    body = event["body"]
    if event.get("isBase64Encoded"):
        body = base64.b64decode(body).decode("utf-8")
    return json.loads(body)


def _get_image_bytes(body):
    b64 = body.get("imageBase64")
    if not b64:
        raise ValueError("Missing imageBase64 field")
    if "," in b64 and b64.strip().startswith("data:"):
        b64 = b64.split(",", 1)[1]
    return base64.b64decode(b64)


def _guess_extension(body):
    ct = (body.get("contentType") or "").lower()
    if "png" in ct:
        return ".png"
    if "gif" in ct:
        return ".gif"
    if "webp" in ct:
        return ".webp"
    return ".jpg"


def _normalize_labels(moderation_labels):
    out = []
    for label in moderation_labels:
        out.append(
            {
                "Name": label.get("Name"),
                "ParentName": label.get("ParentName"),
                "Confidence": round(float(label.get("Confidence", 0)), 2),
            }
        )
    return out


def _is_unsafe(labels):
    if not labels:
        return False
    if STRICT_MODE:
        return True
    # Non-strict: reject only if a high-confidence label matches these categories
    unsafe_names = {
        "Explicit Nudity",
        "Nudity",
        "Graphic Male Nudity",
        "Graphic Female Nudity",
        "Sexual Activity",
        "Violence",
        "Visually Disturbing",
        "Weapons",
        "Drugs",
        "Tobacco",
        "Alcohol",
        "Gambling",
        "Hate Symbols",
    }
    for lab in labels:
        name = lab.get("Name") or ""
        parent = lab.get("ParentName") or ""
        if name in unsafe_names or parent in unsafe_names:
            return True
    return False


def _response(status_code, payload):
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Content-Type",
            "Access-Control-Allow-Methods": "OPTIONS,POST,GET",
        },
        "body": json.dumps(payload, default=_json_default),
    }
