import hashlib
import re

from folio_server.auth.tokens import generate_token, hash_token, token_prefix


def test_generate_token_shape():
    t = generate_token()
    assert re.fullmatch(r"folio_[A-Za-z0-9]{43}", t)
    assert generate_token() != t


def test_hash_is_sha256_hex_and_strips_whitespace():
    assert hash_token("folio_abc") == hashlib.sha256(b"folio_abc").hexdigest()
    assert re.fullmatch(r"[0-9a-f]{64}", hash_token("folio_abc"))
    assert hash_token(" folio_abc\n") == hash_token("folio_abc")


def test_prefix_is_first_ten_chars():
    assert token_prefix("folio_ABCDEFGHIJ") == "folio_ABCD"


def test_prefix_strips_whitespace_like_hash():
    assert token_prefix(" folio_ABCDEFGHIJ\n") == "folio_ABCD"


def test_a_scope_this_version_does_not_know_grants_nothing():
    """A token a newer version made for something else must never become a memory token here."""
    from folio_server.auth.tokens import DEFAULT_SCOPES, normalize_scopes

    assert normalize_scopes(None) == DEFAULT_SCOPES  # made before scopes existed
    assert normalize_scopes("memory") == DEFAULT_SCOPES  # not a list at all
    assert normalize_scopes(["memory", "sessions:write"]) == ("memory",)  # the old upload scope grants nothing now
    assert normalize_scopes(["sessions:write"]) == ()
    assert normalize_scopes(["jobs:report"]) == ("jobs:report",)
    assert normalize_scopes(["jobs:report", "something:new"]) == ("jobs:report",)
    assert normalize_scopes(["something:new"]) == ()
    assert normalize_scopes([]) == ()
