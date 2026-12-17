# Kahaani-Kaal 🪔

A grandparent records a ~2-minute winter story (English / Hindi). Kahaani-Kaal turns it into a
**branching "choose your own adventure"** with illustrations and narration for their grandchild —
and the child hears the **grandparent's real voice** open and close every story.

Built for Winter Hacks 2026 on AWS: Transcribe · Bedrock · Strands Agents · Polly · Step Functions ·
Lambda · API Gateway · S3 · DynamoDB (Amplify frontend to come).

## Architecture
```
Browser ──PUT audio (presigned)──► S3
   │  POST /stories/{id}/start
   ▼
API Gateway ► Lambda ► Step Functions
  SetStatus ► Transcribe (en-IN/hi-IN auto-detect, polled) ► PrepareTranscript (parse + pick voice clips)
  ► GenerateStory (Strands agent ⇄ Bedrock; validates graph via submit_story tool, retries on errors)
  ► Map(scenes, 3 at a time) ► Parallel[ Polly narration | Nova Canvas illustration ]
  ► Finalize (DynamoDB READY)
Browser polls GET /stories/{id} ► player (presigned S3 URLs)
```
Key reliability choices: story tree is **pre-generated** (instant playback), image failures are
**non-fatal** (placeholder), the agent can only finish through a **validating tool**, Step Functions
handles the >29s work so API Gateway never times out.

## API
| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/stories` | `{content_type, grandparent_name?, grandchild_name?}` | `{story_id, upload_url, upload_headers}` |
| PUT | `upload_url` | raw audio, header `Content-Type` **must match** `upload_headers` | 200 |
| POST | `/stories/{id}/start` | – | `202 {status:"QUEUED"}` |
| GET | `/stories/{id}` | – | `{status, progress, approved, error, story?}` |
| POST | `/stories/{id}/approve` | `{approved?: bool}` | grandparent approves for the child |
| POST | `/stories/{id}/finish` | `{path:[scene ids]}` | records the play (server re-validates the path) and emails the grandparent via SNS |

Status flow: `UPLOAD_PENDING → QUEUED → TRANSCRIBING → WRITING → RENDERING → READY` (or `FAILED` with a friendly `error`).
When `READY`, `story.scenes[]` has `text, image_url, audio_url, choices[{label,next}], is_ending`, and
`story.grandparent` has `audio_url` + `opening/closing {start,end}` (seek the original recording to those offsets).

## The loop that makes it special
Child finishes the story -> `finish` stores the path in DynamoDB -> SNS emails the grandparent
("Aarav chose: follow the bell -> ask the banyan tree... Moral: ..."). Each grandparent email is one SNS
subscription with a `recipient` filter policy, so people only ever get their own notes.
AWS sends a one-time confirmation email on first use: **confirm it before your demo.**

## Run it LIVE on your laptop (no deploy, no fixed data)
Everything below is a real AWS call: Transcribe, Bedrock (Strands), Polly, Nova Canvas, SNS.

```bash
# 1) one-time setup
python -m venv .venv
source .venv/bin/activate              # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
aws configure                          # your Access Key + Secret, region ap-south-1
# 2) start (checks your AWS setup, tells you exactly what's missing)
python scripts/dev_server.py
# 3) open http://localhost:8000 -> record a story -> watch it become an adventure
```
On startup it verifies credentials, creates a small S3 bucket for Transcribe, **auto-finds a Bedrock text
model that works in your account**, checks Polly, and sets up an SNS topic. Stories are saved in `.devdata/`.
To open it on your phone (same Wi-Fi): `python scripts/dev_server.py --host 0.0.0.0`, then use your PC's IP.
Microphone access needs `localhost` or https.

Enable model access first: AWS console -> Bedrock -> Model access (Anthropic Claude or Amazon Nova in
ap-south-1, and Amazon Nova Canvas in us-east-1 for pictures; without it you get animated placeholders).

## Frontend (web/) - single file, no build step
Warm, light, hand-made "sticker" UI: festival bunting, drifting snow, voice-waveform recorder, live
pipeline stepper, parent dashboard with activity feed, full-screen kid player, and an end-of-story branch
map. It always talks to a live API: the local dev server, or your deployed one (`web/config.js`).

## Deploy (Day 2)
```
sam build --use-container
sam deploy --guided   # set TextModelId; note the ApiUrl output
```
Smoke test:
```
curl -X POST $API/stories -d '{"content_type":"audio/mp4"}'          # -> story_id, upload_url
curl -X PUT -H 'Content-Type: audio/mp4' --data-binary @story.m4a "<upload_url>"
curl -X POST $API/stories/<id>/start
curl $API/stories/<id>                                               # poll until READY
```

## Known limitations / next steps
- Browser recordings: Chrome gives `audio/webm`, Safari gives `audio/mp4`; Safari may not *play* webm
  for the grandparent-voice clips. Prefer recording as mp4/m4a on iOS, or add an ffmpeg conversion step.
- Transcribe uses single-language ID (dominant of en-IN/hi-IN). Heavily code-switched recordings may
  need `IdentifyMultipleLanguages`.
- CORS is `*` and the API is unauthenticated (story IDs are unguessable). Tighten `AllowedOrigin` after Amplify.
- Child-safety = prompt rules + validator blocklist + grandparent approval. Consider Bedrock Guardrails.
- `Resource: '*'` on Bedrock IAM — scope it down after the hackathon.
