"""Pure authorization decisions, independent of model access and the scanner."""

import hashlib
import json
import re
from dataclasses import dataclass
from enum import StrEnum

from .schemas import valid_id

AGENTS = frozenset("atlas titan forge oracle nexus athena quantum muse sentinel chronos".split())


class Decision(StrEnum):
    ALLOW = "ALLOW"
    DENY = "DENY"
    CONFIRM = "REQUIRE_CONFIRMATION"
    UNKNOWN = "INSUFFICIENT_INFORMATION"


@dataclass(frozen=True)
class Action:
    agent: str
    task: str
    tool: str
    operation: str
    resource: str
    argument_sha256: str = hashlib.sha256(b"{}").hexdigest()


def argument_digest(arguments):
    if not isinstance(arguments, dict):
        raise ValueError("Arguments must be an object.")
    raw = json.dumps(arguments, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    if len(raw) > 100_000:
        raise ValueError("Arguments exceed the comparison limit.")
    return hashlib.sha256(raw.encode()).hexdigest()


@dataclass(frozen=True)
class Grant:
    action: Action
    permission: str
    requires_confirmation: bool = False


@dataclass(frozen=True)
class DeviceSession:
    """Supplied by the paired desktop runtime after authentication and nonce reservation."""

    enrolled: bool
    revoked: bool
    authenticated: bool
    encrypted: bool
    unexpired: bool
    fresh_request: bool
    desktop_unlocked: bool
    online: bool
    cancelled: bool

    def eligible(self):
        return (
            all(
                x is True
                for x in (
                    self.enrolled,
                    self.authenticated,
                    self.encrypted,
                    self.unexpired,
                    self.fresh_request,
                    self.desktop_unlocked,
                    self.online,
                )
            )
            and self.revoked is False
            and self.cancelled is False
        )


@dataclass(frozen=True)
class Authority:
    agent: str
    task: str
    tools: frozenset[str]
    permissions: frozenset[str]
    grants: tuple[Grant, ...]
    confirmations: frozenset[Action] = frozenset()
    remote: bool = False
    device: DeviceSession | None = None


def evaluate(action, authority):
    if not isinstance(authority, Authority) or not isinstance(action, Action):
        return Decision.UNKNOWN
    if (
        not all(valid_id(x) for x in (action.agent, action.task, action.tool, action.operation))
        or not isinstance(action.resource, str)
        or not 0 < len(action.resource) <= 512
        or not isinstance(action.argument_sha256, str)
        or not re.fullmatch("[a-f0-9]{64}", action.argument_sha256)
    ):
        return Decision.UNKNOWN
    if action.agent not in AGENTS or (action.agent, action.task) != (authority.agent, authority.task):
        return Decision.DENY
    if authority.remote is not False and (
        authority.remote is not True
        or not isinstance(authority.device, DeviceSession)
        or not authority.device.eligible()
    ):
        return Decision.DENY
    if action.tool not in authority.tools:
        return Decision.DENY
    applicable = [g for g in authority.grants if g.action == action]
    if not applicable or any(
        not g.permission or g.permission not in authority.permissions for g in applicable
    ):
        return Decision.DENY
    if (
        any(g.requires_confirmation is not False for g in applicable)
        and action not in authority.confirmations
    ):
        return Decision.CONFIRM
    return Decision.ALLOW


def desktop_decision(action, authority, classify, arguments):
    """Additional gate for a trusted JARVIS dispatcher. Never invokes the proposed tool."""
    decision = evaluate(action, authority)
    if decision != Decision.ALLOW:
        return decision
    try:
        if argument_digest(arguments) != action.argument_sha256:
            return Decision.DENY
        level, _ = classify(action.tool, arguments)
        if int(level) not in (1, 2, 3):
            return Decision.UNKNOWN
        if int(level) == 3 and action not in authority.confirmations:
            return Decision.CONFIRM
    except Exception:
        return Decision.UNKNOWN
    return Decision.ALLOW
