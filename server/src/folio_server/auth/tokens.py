import hashlib
import secrets
import string

_ALPHABET = string.ascii_letters + string.digits
_BODY_LENGTH = 43
_PREFIX_LENGTH = 10


def generate_token() -> str:
    return "folio_" + "".join(secrets.choice(_ALPHABET) for _ in range(_BODY_LENGTH))


def hash_token(token: str) -> str:
    """sha256 hex of the stripped token: the same scheme as the old Supabase rows, so they keep working."""
    return hashlib.sha256(token.strip().encode()).hexdigest()


def token_prefix(token: str) -> str:
    return token.strip()[:_PREFIX_LENGTH]


# What a token may do. Every token made before scopes existed has only "memory".
SCOPE_MEMORY = "memory"
SCOPE_JOBS_REPORT = "jobs:report"  # scheduled jobs report their runs; only admins may use it
# "sessions:write" (the old session upload) is gone: old tokens may still carry it, and it grants nothing.
TOKEN_SCOPES = (SCOPE_MEMORY, SCOPE_JOBS_REPORT)
DEFAULT_SCOPES = (SCOPE_MEMORY,)


def normalize_scopes(value) -> tuple[str, ...]:
    """Known scopes in a fixed order.

    A token made before scopes existed has no list and gets the default. A list is taken as
    it is: a scope this version does not know grants nothing.
    """
    if not isinstance(value, list | tuple):
        return DEFAULT_SCOPES
    return tuple(s for s in TOKEN_SCOPES if s in value)
