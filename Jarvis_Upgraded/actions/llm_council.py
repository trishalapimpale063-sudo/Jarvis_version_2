"""Ask the LLM Council (core/council.py): every model with a key answers, they debate each other's answers, review the
improved answers anonymously, and a chairman writes the best overall answer. Typed "#council …", "Make LLM council …"
or "ask the council: …" reaches this through core/command_router.py; voice through TOOL."""


def council_action(parameters: dict, player=None) -> str:
    parameters = parameters or {}
    question = str(parameters.get("question") or "").strip()
    quick = str(parameters.get("quick", "")).strip().lower() in ("true", "1", "yes")
    if not question:
        return "What should the council answer?"
    from core import council
    from core.operation_guard import stop_event
    try:
        result = council.run(question, quick=quick, debate=not quick,
                             cancel=stop_event())    # Stop in chat or voice ends the council
    except council.CouncilError as exc:
        return str(exc)
    return council.format_text(result)


TOOL = {
    "name": "llm_council",
    "description": ("Runs the LLM Council: every AI model the user has a key for answers on its own, the models debate "
                    "and improve their answers, rank each other anonymously, and a chairman writes the best overall "
                    "answer with a comparison of the models. Use ONLY when the user explicitly asks for it: 'make LLM "
                    "council', 'LLM council', 'ask the council', '#council', several models' opinions, or a "
                    "cross-checked answer. It takes two to five minutes and makes several model calls. Pass the "
                    "question in the user's own words and add nothing you know about the user. Read the council's "
                    "answer and which model was best to the user."),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "question": {"type": "STRING", "description": "The user's question, in full and in their words"},
            "quick": {"type": "BOOLEAN", "description": "true to skip the debate and peer review (faster, fewer calls)"},
        },
        "required": ["question"],
    },
    "handler": council_action,
}
