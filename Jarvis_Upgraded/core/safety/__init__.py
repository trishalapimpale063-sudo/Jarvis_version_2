"""
core/safety — what an AI model may do with files, web addresses and the text it reads.

Ported from the OpenJarvis security layer (https://github.com/open-jarvis/OpenJarvis, Apache License 2.0; see
THIRD_PARTY_NOTICES.md) and wired into JARVIS's single tool doorway, core/tool_runtime.invoke:

    file_policy  protected files and folders, allowed folders       (openjarvis/security/file_policy.py)
    injection    text in tool output that tries to give orders      (openjarvis/security/injection_scanner.py)
    redaction    keys and tokens removed from tool output           (openjarvis/security/credential_stripper.py)
    ssrf         metadata and local-network addresses               (openjarvis/security/ssrf.py)
    turn         the user's own words this turn, and taint          (openjarvis/security/taint.py)
    guard        the decision: allow, ask or refuse

Settings (config/api_keys.json): "safety_allowed_folders" (list of folders; empty = no limit) and
"safety_bulk_threshold" (files per call before JARVIS asks; default 5).
"""
from core.safety.guard import Verdict, check, filter_output
from core.safety.turn import current as current_turn, end as end_turn, note_user, trusted

__all__ = ["Verdict", "check", "filter_output", "note_user", "current_turn", "end_turn", "trusted"]
