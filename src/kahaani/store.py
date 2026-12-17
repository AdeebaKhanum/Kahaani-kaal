"""DynamoDB + S3 helpers."""
import json
import secrets
import time
from decimal import Decimal

import boto3
from botocore.config import Config

from . import config

# Status values the frontend can poll on.
UPLOAD_PENDING, QUEUED, TRANSCRIBING = "UPLOAD_PENDING", "QUEUED", "TRANSCRIBING"
WRITING, RENDERING, READY, FAILED = "WRITING", "RENDERING", "READY", "FAILED"

_table = _s3 = None


def table():
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb", region_name=config.REGION).Table(config.TABLE_NAME)
    return _table


def s3():
    """Regional endpoint + SigV4 so presigned URLs work from browsers (no 307 redirects)."""
    global _s3
    if _s3 is None:
        _s3 = boto3.client(
            "s3", region_name=config.REGION,
            endpoint_url=f"https://s3.{config.REGION}.amazonaws.com",
            config=Config(signature_version="s3v4"),
        )
    return _s3


def new_story_id():
    return secrets.token_urlsafe(9)  # 72 bits, unguessable


def get_item(story_id):
    return table().get_item(Key={"story_id": story_id}).get("Item")


def update(story_id, **fields):
    fields["updated_at"] = int(time.time())
    names = {f"#f{i}": k for i, k in enumerate(fields)}
    values = {f":v{i}": v for i, v in enumerate(fields.values())}
    expr = "SET " + ", ".join(f"#f{i} = :v{i}" for i in range(len(fields)))
    table().update_item(
        Key={"story_id": story_id}, UpdateExpression=expr,
        ExpressionAttributeNames=names, ExpressionAttributeValues=values,
    )


def load_story(item):
    return json.loads(item["story"]) if item.get("story") else None


def presign_get(key, expires=config.URL_EXPIRY_SECONDS):
    return s3().generate_presigned_url(
        "get_object", Params={"Bucket": config.BUCKET_NAME, "Key": key}, ExpiresIn=expires)


def presign_put(key, content_type, expires=900):
    return s3().generate_presigned_url(
        "put_object",
        Params={"Bucket": config.BUCKET_NAME, "Key": key, "ContentType": content_type},
        ExpiresIn=expires)


def put_bytes(key, data, content_type):
    s3().put_object(Bucket=config.BUCKET_NAME, Key=key, Body=data, ContentType=content_type)


def json_default(o):
    if isinstance(o, Decimal):
        return int(o) if o % 1 == 0 else float(o)
    raise TypeError
