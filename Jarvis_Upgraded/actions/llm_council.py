"""Ask the LLM Council (core/council.py): several models answer, review each other anonymously, and a chairman writes
one cross-checked answer. Typed "ask the council: …" reaches this through core/command_router.py; voice through TOOL."""


def council_action(parameters: dict, player=None) -> str:
    parameters = parameters or {}
    question = str(parameters.get("question") or "").strip()
    quick = str(parameters.get("quick", "")).strip().lower() in ("true", "1", "yes")
    if not question:
        return "What should the council answer?"
    from core import council
    from core.operation_guard import stop_event
    try:
        result = council.run(question, quick=quick, cancel=stop_event())    # Stop in chat or voice ends the council
    except council.CouncilError as exc:
        return str(exc)
    return council.format_text(result)


TOOL = {
    "name": "llm_council",
    "description": ("Asks the LLM Council: several AI models answer the question on their own, review each other's "
                    "answers anonymously, and a chairman model writes one cross-checked answer. Use ONLY when the user "
                    "explicitly asks for the council, several models' opinions, or a cross-checked answer: it takes a "
                    "minute or two and makes several model calls. Pass the question in the user's own words and add "
                    "nothing you know about the user. Read the council answer to the user."),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "question": {"type": "STRING", "description": "The user's question, in full and in their words"},
            "quick": {"type": "BOOLEAN", "description": "true to skip the peer review (faster, fewer calls)"},
        },
        "required": ["question"],
    },
    "handler": council_action,
}
