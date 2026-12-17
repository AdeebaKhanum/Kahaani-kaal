"""Grandparent notifications via Amazon SNS (one email subscription per grandparent, filtered)."""
import json
import re

import boto3

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def valid_email(e):
    return bool(e) and len(e) <= 120 and bool(_EMAIL.match(e))


def subscribe(topic_arn, email):
    """Idempotent per email. AWS sends a one-time confirmation email."""
    boto3.client("sns").subscribe(
        TopicArn=topic_arn, Protocol="email", Endpoint=email,
        Attributes={"FilterPolicy": json.dumps({"recipient": [email]})})


def compose(kid, title, labels, ending_line, moral):
    lines = [f'{kid} just finished your story "{title}"! \U0001FA94', ""]
    lines += [f"  {i}. chose: {l}" for i, l in enumerate(labels, 1)]
    lines += ["", f"How it ended: {ending_line}", "", f"Moral: {moral}"]
    return f"{kid} finished your story!"[:99], "\n".join(lines)


def publish(topic_arn, email, subject, message):
    boto3.client("sns").publish(
        TopicArn=topic_arn, Subject=subject, Message=message,
        MessageAttributes={"recipient": {"DataType": "String", "StringValue": email}})
