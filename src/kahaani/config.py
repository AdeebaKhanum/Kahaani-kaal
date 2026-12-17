"""Central configuration, read from environment (set by template.yaml)."""
import os

REGION = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "ap-south-1"

TABLE_NAME = os.environ.get("TABLE_NAME", "")
BUCKET_NAME = os.environ.get("BUCKET_NAME", "")
STATE_MACHINE_ARN = os.environ.get("STATE_MACHINE_ARN", "")
TOPIC_ARN = os.environ.get("TOPIC_ARN", "")

# Text model: use a cross-region inference profile ID that is enabled in YOUR account.
# Verify with: aws bedrock list-inference-profiles --region <region>
TEXT_MODEL_ID = os.environ.get("TEXT_MODEL_ID", "apac.anthropic.claude-sonnet-4-20250514-v1:0")
TEXT_MODEL_REGION = os.environ.get("TEXT_MODEL_REGION", REGION)

# Nova Canvas is not offered in every region (us-east-1 is the safe choice).
IMAGE_MODEL_ID = os.environ.get("IMAGE_MODEL_ID", "amazon.nova-canvas-v1:0")
IMAGE_MODEL_REGION = os.environ.get("IMAGE_MODEL_REGION", "us-east-1")

POLLY_VOICE = os.environ.get("POLLY_VOICE", "Kajal")
POLLY_RATE = os.environ.get("POLLY_RATE", "92%")  # slightly slow = bedtime pace

URL_EXPIRY_SECONDS = 3 * 60 * 60
MAX_AUDIO_BYTES = 50 * 1024 * 1024
MIN_TRANSCRIPT_WORDS = 20

AUDIO_EXT = {
    "audio/webm": "webm", "audio/mp4": "m4a", "audio/m4a": "m4a", "audio/x-m4a": "m4a",
    "audio/mpeg": "mp3", "audio/mp3": "mp3", "audio/wav": "wav", "audio/x-wav": "wav",
    "audio/wave": "wav", "audio/ogg": "ogg", "audio/flac": "flac",
}
