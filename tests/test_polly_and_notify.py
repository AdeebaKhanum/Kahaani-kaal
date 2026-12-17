from kahaani import notify, polly


def test_polly_language_code_mapping():
    assert polly.language_code_for("en") == "en-IN"
    assert polly.language_code_for("hi") == "hi-IN"
    assert polly.language_code_for("hi-en") == "hi-IN"


def test_polly_ssml_escapes_and_strips_control_chars():
    ssml = polly.build_ssml("Dadi & Aarav <went>\x00\x07 home.")
    assert "&amp;" in ssml and "&lt;went&gt;" in ssml
    assert "\x00" not in ssml and "\x07" not in ssml
    assert ssml.startswith("<speak><prosody") and ssml.endswith("</prosody></speak>")


def test_notify_valid_email():
    assert notify.valid_email("dadi@example.com")
    assert not notify.valid_email("")
    assert not notify.valid_email("not-an-email")
    assert not notify.valid_email("a" * 120 + "@b.com")


def test_notify_compose():
    subject, msg = notify.compose(
        "Aarav", "The Foggy Morning", ["Follow the bell", "Drink chai"], "Chintu smiled.", "Kindness wins."
    )
    assert "Aarav" in subject and len(subject) <= 99
    assert "1. chose: Follow the bell" in msg
    assert "2. chose: Drink chai" in msg
    assert "Moral: Kindness wins." in msg
