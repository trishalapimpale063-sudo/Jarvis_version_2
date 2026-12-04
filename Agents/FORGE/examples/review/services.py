import controllers


def label():
    return "ready"


def _retired_label():
    return "legacy"


def render_event():
    return "event"


EVENTS = {"on_ready": "render_event"}
