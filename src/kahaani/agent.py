"""Strands agent that turns a grandparent's transcript into a validated story graph.

Design: the agent's ONLY way to finish is the `submit_story` tool. The tool runs the
validator and returns precise errors, so the model self-corrects (bounded retries).
"""
import json
import logging

from strands import Agent, tool
from strands.models import BedrockModel

from . import config
from .schema import StoryValidationError, check_story

log = logging.getLogger(__name__)


class StoryGenerationError(Exception):
    pass


SYSTEM_PROMPT = """\
You are Kahaani-Kaal's story weaver. A grandparent has recorded a short winter story.
Turn it into a gentle BRANCHING "choose your own adventure" for a child aged 5-9,
then deliver it by calling the submit_story tool. Do not write the story in chat.

FIDELITY & MAGIC (most important)
- Treat the grandparent's transcript as a ROUGH DRAFT. Keep their core characters, names,
  setting, and moral — but TRANSFORM and ELEVATE it into a vivid, playful, magical,
  laugh-out-loud children's adventure!
- Do NOT just copy/repeat the draft word-for-word. Expand it with expressive dialogue,
  fun sound words ("Whoosh!", "Tap-tap-tap!", "Giggle!"), tiny surprises, and lively pacing.
- If the grandchild's name is given, have a character warmly include or cheer for them.

STRUCTURE (recommended 6-scene shape; 5-8 scenes allowed)
  s1 (start, 2 choices) -> a1 / b1
  a1 (2 choices) -> end_a / end_shared
  b1 (2 choices) -> end_shared / end_b
  end_a, end_shared, end_b are endings (is_ending=true, choices=[]).
- Every non-ending scene has 2 choices. Choice labels: max 9 words, child-friendly, concrete.
- Each choice must lead to a clearly different experience. Endings are warm and satisfying.
- No cycles. Longest path at most 5 scenes. Scene ids: lowercase letters/digits/underscore.

LANGUAGE
- Write in the SAME language as the transcript. language = "en", "hi", or "hi-en" (mixed).
- Hindi must be written in Devanagari script (for text-to-speech). For "hi-en", write Hindi
  words in Devanagari and keep English words in Latin letters.
- image_prompt is ALWAYS English.

SCENE TEXT
- 40-90 words per scene, simple sentences, vivid winter sensory detail, read-aloud rhythm.
- Weave in authentic Indian winter details where they fit the story: rajai/blankets, chai,
  fog, bonfires, woollens, sarson ke khet, Lohri, Sankranti, kites, moongfali (peanuts), etc.
  Never force them; the grandparent's own details come first.

SAFETY (strict)
- Gentle suspense only. No violence, death, weapons, blood, scary monsters, alcohol, drugs,
  romance, politics, real brands, or real people. Nobody is hurt; problems are solved with
  kindness, curiosity, or cleverness. No personal data (phone numbers, addresses).

IMAGE PROMPTS
- One per scene, English, under 500 characters, describing a single clear visual moment.
- Re-describe each recurring character's look in EVERY prompt (e.g. "a small brown sparrow
  with a red woollen scarf") so illustrations stay consistent. No text/letters in the image.
- Do not mention art style; the style is added automatically.

OUTPUT: call submit_story once with an object:
{
 "title": str, "language": "en"|"hi"|"hi-en", "moral": str (one short sentence),
 "characters": [{"name": str, "look": str}],
 "start_scene": "s1",
 "scenes": [{"id": str, "text": str, "image_prompt": str, "is_ending": bool,
             "choices": [{"label": str, "next": str}]}]
}
If submit_story returns REJECTED, fix every listed problem and call it again.
After it returns ACCEPTED, reply with the single word: done.
"""


def build_user_prompt(transcript, language_hint, grandparent_name=None, grandchild_name=None):
    parts = [f"Transcript language hint: {language_hint}"]
    if grandparent_name:
        parts.append(f"Storyteller (grandparent): {grandparent_name}")
    if grandchild_name:
        parts.append(f"Grandchild: {grandchild_name}")
    parts.append("TRANSCRIPT (spoken, may have recognition errors; infer the intended words):")
    parts.append(transcript.strip())
    return "\n".join(parts)


def weave_story(transcript, language_hint="en", grandparent_name=None, grandchild_name=None,
                max_attempts=4, model=None):
    """Run the agent. Returns a validated, normalised story dict."""
    state = {"story": None, "attempts": 0}

    @tool
    def submit_story(story: dict) -> str:
        """Submit the complete branching story for validation.

        Args:
            story: The full story object exactly as described in the system prompt.
        """
        if isinstance(story, str):  # some models stringify nested objects
            try:
                story = json.loads(story)
            except json.JSONDecodeError as e:
                return f"REJECTED: not valid JSON ({e}). Resubmit an object."
        state["attempts"] += 1
        try:
            state["story"] = check_story(story)
            return "ACCEPTED. Reply with the single word: done."
        except StoryValidationError as e:
            log.warning("story rejected (attempt %d): %s", state["attempts"], e.errors)
            if state["attempts"] >= max_attempts:
                return "REJECTED. Attempt limit reached. Do not call submit_story again."
            return "REJECTED. Fix ALL of these and call submit_story again:\n- " + "\n- ".join(e.errors)

    model = model or BedrockModel(
        model_id=config.TEXT_MODEL_ID,
        region_name=config.TEXT_MODEL_REGION,
        temperature=0.8,
        max_tokens=6000,
    )
    agent = Agent(model=model, system_prompt=SYSTEM_PROMPT, tools=[submit_story], callback_handler=None)
    try:
        agent(build_user_prompt(transcript, language_hint, grandparent_name, grandchild_name))
    except Exception as e:
        log.exception("Strands agent invocation failed")
        raise StoryGenerationError(f"agent error: {type(e).__name__}: {e}") from e

    if state["story"] is None:
        raise StoryGenerationError(f"agent produced no valid story after {state['attempts']} attempt(s)")
    state["story"]["attempts"] = state["attempts"]
    return state["story"]
