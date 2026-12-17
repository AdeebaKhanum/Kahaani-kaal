"""POST /stories/{id}/start -> verifies the upload exists, starts the Step Functions run."""
import json

import boto3
from botocore.exceptions import ClientError

from kahaani import config, store
from ._http import resp, story_id_of

_sfn = boto3.client("stepfunctions")


def handler(event, _ctx):
    story_id = story_id_of(event)
    item = store.get_item(story_id) if story_id else None
    if not item:
        return resp(404, {"error": "story not found"})

    try:
        head = store.s3().head_object(Bucket=config.BUCKET_NAME, Key=item["audio_key"])
    except ClientError:
        return resp(409, {"error": "audio not uploaded yet"})
    size = head["ContentLength"]
    if size == 0 or size > config.MAX_AUDIO_BYTES:
        return resp(400, {"error": "audio file empty or too large (max 50 MB)"})

    try:  # atomic UPLOAD_PENDING -> QUEUED guard prevents double starts
        store.table().update_item(
            Key={"story_id": story_id},
            UpdateExpression="SET #s = :q, progress = :p",
            ConditionExpression="#s = :u",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":q": store.QUEUED, ":u": store.UPLOAD_PENDING, ":p": "Starting…"},
        )
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return resp(200, {"story_id": story_id, "status": item["status"], "already_started": True})
        raise

    _sfn.start_execution(
        stateMachineArn=config.STATE_MACHINE_ARN,
        input=json.dumps({"story_id": story_id, "audio_key": item["audio_key"]}),
    )
    return resp(202, {"story_id": story_id, "status": store.QUEUED})
