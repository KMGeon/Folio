from folio_server.auth.deps import parse_tailnet_signal_map


def test_parses_single_entry():
    assert parse_tailnet_signal_map("100.64.0.1=acc-1:muse") == {"100.64.0.1": ("acc-1", "muse")}


def test_parses_several_and_trims_spaces():
    out = parse_tailnet_signal_map(" 100.64.0.1 = acc-1 : muse , 100.64.0.2=acc-2:hermes ")
    assert out == {"100.64.0.1": ("acc-1", "muse"), "100.64.0.2": ("acc-2", "hermes")}


def test_empty_is_off():
    assert parse_tailnet_signal_map("") == {}
    assert parse_tailnet_signal_map("   ") == {}


def test_drops_malformed_items():
    # missing '=', missing ':', blank agent, blank account — all dropped, good ones kept.
    out = parse_tailnet_signal_map("noeq,100.64.0.11=onlyaccount,100.64.0.12=:muse,100.64.0.13=acc:,10.0.0.4=acc:muse")
    assert out == {"10.0.0.4": ("acc", "muse")}
