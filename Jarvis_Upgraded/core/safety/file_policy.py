"""
core/safety/file_policy.py — files and folders an AI model must never read or change on its own.

Adapted from OpenJarvis (https://github.com/open-jarvis/OpenJarvis), src/openjarvis/security/file_policy.py,
Apache License 2.0 (see THIRD_PARTY_NOTICES.md). Changes for JARVIS:
  * folders as well as file names: everything inside ~/.ssh, ~/.aws, browser profiles and similar stores is sensitive,
    not only files whose own name looks secret;
  * Windows credential stores and registry hives, and JARVIS's own key and vault files;
  * the "allowed folders" setting, so a user can confine every file tool to a few folders.
"""
from __future__ import annotations

import fnmatch
import os
from pathlib import Path, PureWindowsPath

# File names that hold secrets wherever they are (OpenJarvis DEFAULT_SENSITIVE_PATTERNS + a few more).
SENSITIVE_NAMES: frozenset[str] = frozenset({
    ".env", ".env.*", "*.env", ".secret", "*.secrets", "credentials", "credentials.*", "*credentials*.json",
    "*.pem", "*.key", "*.p12", "*.pfx", "*.jks", "*.kdbx", "*.ppk", "*.gpg", "*.asc",
    "id_rsa", "id_rsa.*", "id_ed25519", "id_ed25519.*", "id_ecdsa", "id_ecdsa.*", "id_dsa", "id_dsa.*",
    "id_ecdsa_sk", "id_ed25519_sk", "known_hosts", "authorized_keys",
    ".npmrc", ".pypirc", ".htpasswd", ".pgpass", ".netrc", "_netrc", ".git-credentials", ".dockercfg",
    "client_secret*.json", "token.json", "tokens.json", "token_*.json", "*_token.json", "service-account*.json", "*.tfstate",
    "shadow", "gshadow", "passwd", "master.passwd",
    "pass.txt", "password.txt", "passwords.txt",
    "api_keys.json",                         # JARVIS's own key file (config/api_keys.json)
    "login data", "cookies", "web data", "key3.db", "key4.db", "logins.json", "cert9.db",   # browser stores
})

# Folders whose whole contents are sensitive. Matched as a path segment (case-insensitive), so "C:\\Users\\me\\.ssh\\x"
# and "/home/me/.ssh/x" both match ".ssh".
SENSITIVE_DIRS: frozenset[str] = frozenset({
    ".ssh", ".gnupg", ".aws", ".azure", ".kube", ".docker", ".config/gcloud", ".password-store",
    "appdata/local/google/chrome/user data", "appdata/local/microsoft/edge/user data",
    "appdata/local/bravesoftware/brave-browser/user data", "appdata/roaming/mozilla/firefox/profiles",
    "appdata/roaming/opera software", "library/application support/google/chrome", ".mozilla/firefox",
    ".config/google-chrome", ".config/chromium", ".config/microsoft-edge", ".config/bravesoftware",
    "appdata/roaming/microsoft/credentials", "appdata/local/microsoft/credentials", "appdata/roaming/microsoft/protect",
    "appdata/local/microsoft/vault", "windows/system32/config", "library/keychains",
    "jarvis/vault", "jarvis_vault",          # JARVIS's DPAPI connector vault (integrations/credential_vault.py)
})


def _norm(path: str) -> str:
    """Lower-case, forward slashes, home and environment variables expanded, Windows stream/trailing-dot tricks removed."""
    p = os.path.expandvars(os.path.expanduser(str(path).strip().strip('"').strip("'")))
    p = p.replace("\\", "/").lower()
    parts = [seg.partition(":")[0].rstrip(" .") if i else seg for i, seg in enumerate(p.split("/"))]
    return "/".join(parts)


def _candidates(path: str) -> list[str]:
    """The path as given, and resolved (symlinks, '..'), so neither spelling hides a secret."""
    out = [_norm(path)]
    try:
        out.append(_norm(str(Path(os.path.expanduser(path)).resolve(strict=False))))
    except (OSError, RuntimeError, ValueError):
        pass
    return out


def sensitive_reason(path: str) -> str | None:
    """Why `path` is off limits to an AI model, or None when it is an ordinary path."""
    if not path or not isinstance(path, str):
        return None
    for cand in _candidates(path):
        name = cand.rstrip("/").rsplit("/", 1)[-1]
        for pattern in SENSITIVE_NAMES:
            if fnmatch.fnmatchcase(name, pattern):
                return f"'{name}' is a file that usually holds passwords, keys or tokens"
        padded = "/" + cand.strip("/") + "/"
        for d in SENSITIVE_DIRS:
            if f"/{d}/" in padded:
                return f"it is inside a protected folder ({d})"
    return None


def is_sensitive(path: str) -> bool:
    return sensitive_reason(path) is not None


def allowed_folders() -> list[str]:
    """The user's "safety_allowed_folders" setting. Empty (the default) means every non-sensitive folder is usable."""
    try:
        from memory.config_manager import get_pref
        raw = get_pref("safety_allowed_folders", []) or []
    except Exception:
        raw = []
    if isinstance(raw, str):
        raw = [p for p in raw.replace(";", "\n").splitlines() if p.strip()]
    return [str(p) for p in raw if str(p).strip()]


def outside_allowed(path: str, folders: list[str] | None = None) -> bool:
    """True when allowed folders are set and `path` is in none of them. Relative names and JARVIS shortcuts
    ("desktop", "downloads") are left to the tool, which resolves them inside the user's own folders."""
    folders = allowed_folders() if folders is None else folders
    if not folders or not path:
        return False
    raw = str(path).strip()
    # Python 3.13 on Windows no longer considers a single leading slash
    # absolute. A rooted path still resolves from the current drive's root.
    if not (os.path.isabs(os.path.expanduser(raw)) or PureWindowsPath(raw).root or raw.startswith("~")):
        return False
    cand = _candidates(raw)
    for f in folders:
        base = _norm(f).rstrip("/")
        if any(c == base or c.startswith(base + "/") for c in cand):
            return False
    return True
