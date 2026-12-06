"""Office mode exists only on the office Wi-Fi (set in ORBIT_OFFICE_SSID). Everywhere else it is Home."""
import asyncio

import pytest

from services import mode_service as M

HQ, OTHER = "ACME_OFFICE", "HomeWifi"


@pytest.fixture(autouse=True)
def _office_network(monkeypatch):
    monkeypatch.setenv("ORBIT_OFFICE_SSID", HQ)


@pytest.mark.parametrize("ssid", ["ACME_OFFICE", "Acme-Office", "acme office", "  Acme Office ", "AcmeOffice"])
def test_the_office_network_matches_however_it_is_spelled(ssid):
    assert M.is_office_ssid(ssid)


@pytest.mark.parametrize("ssid", ["HomeWifi", "ACME_OFFICE_GUEST", "Acme", "Office", "", None])
def test_no_other_network_counts_as_the_office(ssid):
    assert not M.is_office_ssid(ssid)


@pytest.fixture
def svc(monkeypatch):
    """A ModeService with the database and side effects stubbed out, and a controllable Wi-Fi."""
    s = M.ModeService()
    wifi = {"ssid": OTHER}
    saved = []

    async def noop_save():
        saved.append((s._pref, s._active))

    async def noop_apply(active, previous):
        return None

    monkeypatch.setattr(M, "_wifi_ssid", lambda: wifi["ssid"])
    monkeypatch.setattr(s, "_save", noop_save)
    monkeypatch.setattr(s, "_apply", noop_apply)
    s.wifi, s.saved = wifi, saved
    return s


@pytest.mark.parametrize("pref,ssid,expected", [
    ("auto", HQ, "office"), ("auto", OTHER, "home"), ("auto", None, "home"),
    ("office", HQ, "office"), ("office", OTHER, "home"),       # a pinned Office can no longer leak onto other networks
    ("home", HQ, "home"), ("home", OTHER, "home"),
])
def test_resolution_matrix(svc, pref, ssid, expected):
    svc._pref, svc.wifi["ssid"] = pref, ssid
    assert svc._resolve() == expected


def test_office_cannot_be_chosen_away_from_the_office_wifi(svc):
    svc.wifi["ssid"] = OTHER
    with pytest.raises(ValueError, match="office Wi-Fi"):
        asyncio.run(svc.set_pref("office"))
    assert svc._pref == "auto"
    svc.wifi["ssid"] = HQ
    out = asyncio.run(svc.set_pref("office"))
    assert out["active"] == "office" and out["on_office_wifi"] is True


def test_home_pin_is_still_allowed_at_the_office(svc):
    svc.wifi["ssid"] = HQ
    assert asyncio.run(svc.set_pref("home"))["active"] == "home"


def _one_loop_pass(svc, monkeypatch):
    async def stop(_):
        raise asyncio.CancelledError
    monkeypatch.setattr(M.asyncio, "sleep", stop)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(svc._loop())


def test_a_pinned_office_falls_back_to_home_and_auto_when_you_are_not_at_the_office(svc, monkeypatch):
    """The situation in the bug report: Office pinned, connected to a home network."""
    svc._pref, svc._active, svc.wifi["ssid"] = "office", "office", OTHER
    _one_loop_pass(svc, monkeypatch)
    assert (svc._pref, svc._active) == ("auto", "home")


def test_arriving_at_the_office_switches_to_office_and_leaving_switches_back(svc, monkeypatch):
    svc._pref, svc._active, svc.wifi["ssid"] = "auto", "home", HQ
    _one_loop_pass(svc, monkeypatch)
    assert svc._active == "office"
    svc.wifi["ssid"] = OTHER
    _one_loop_pass(svc, monkeypatch)
    assert svc._active == "home"


def test_a_home_pin_is_not_overridden_by_the_loop(svc, monkeypatch):
    svc._pref, svc._active, svc.wifi["ssid"] = "home", "home", HQ
    _one_loop_pass(svc, monkeypatch)
    assert (svc._pref, svc._active) == ("home", "home")


def test_nothing_is_the_office_when_no_network_is_configured(monkeypatch):
    monkeypatch.delenv("ORBIT_OFFICE_SSID", raising=False)
    assert not M.is_office_ssid(HQ) and not M.is_office_ssid("") and not M.is_office_ssid(None)
