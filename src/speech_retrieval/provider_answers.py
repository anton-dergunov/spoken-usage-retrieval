"""What an error message from yt-dlp says: slow down, this video is gone, or only a failed request."""

from __future__ import annotations

import re

#: YouTube asks us to stop. Going on would make it worse, so the whole update ends.
REFUSAL_RE = re.compile(
    r"http error 429|too many requests|confirm you.re not a bot|rate.limited"
    r"|content isn.t available, try again later",
    re.IGNORECASE,
)

#: Clear answers that nobody can play the video in an embedded player. First match wins.
UNAVAILABLE = (
    ("members_only", re.compile(r"members.only|available to this channel.s members", re.I)),
    ("age_restricted", re.compile(r"confirm your age|age.restricted", re.I)),
    ("private", re.compile(r"private video|video is private", re.I)),
    ("not_in_this_country", re.compile(r"not (made this video )?available in your country", re.I)),
    ("removed", re.compile(r"has been removed|been terminated|no longer available", re.I)),
)
#: YouTube also answers this way for a while when nothing is wrong with the video.
UNCONFIRMED_RE = re.compile(r"video unavailable|video is (not available|unavailable)", re.I)


def is_refusal(message: str) -> bool:
    return REFUSAL_RE.search(message) is not None


def unavailable_reason(message: str) -> tuple[str, bool] | None:
    """Why a video cannot be played, and whether one such answer is enough. None: not known."""
    for reason, pattern in UNAVAILABLE:
        if pattern.search(message):
            return reason, True
    return ("removed", False) if UNCONFIRMED_RE.search(message) else None
