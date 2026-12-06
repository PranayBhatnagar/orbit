"""
System-level controls: GNOME notification banner suppression.
Runs gsettings commands on behalf of the logged-in user.
"""
import os
import subprocess
from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/system", tags=["system"])

# On systemd user sessions, DBUS_SESSION_BUS_ADDRESS may not be set.
# Fall back to the standard runtime path.
def _dbus_env() -> dict:
    env = dict(os.environ)
    if "DBUS_SESSION_BUS_ADDRESS" not in env:
        uid = os.getuid()
        env["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path=/run/user/{uid}/bus"
    return env


def _gsettings_get(schema: str, key: str) -> str:
    r = subprocess.run(
        ["gsettings", "get", schema, key],
        capture_output=True, text=True, env=_dbus_env(), timeout=5,
    )
    return r.stdout.strip().strip("'")


def _gsettings_set(schema: str, key: str, value: str) -> None:
    r = subprocess.run(
        ["gsettings", "set", schema, key, value],
        capture_output=True, text=True, env=_dbus_env(), timeout=5,
    )
    if r.returncode != 0:
        raise HTTPException(500, f"gsettings failed: {r.stderr.strip()}")


@router.get("/notifications")
def get_notification_settings():
    """Returns current GNOME notification banner state."""
    banners = _gsettings_get("org.gnome.desktop.notifications", "show-banners")
    return {
        "gnome_banners": banners == "true",
        "notifi_only": banners != "true",
    }


@router.post("/notifications/notifi-only")
def enable_notifi_only():
    """Suppress GNOME popup banners. Notifi becomes the only visual display."""
    _gsettings_set("org.gnome.desktop.notifications", "show-banners", "false")
    return {"gnome_banners": False, "notifi_only": True}


@router.post("/notifications/restore-gnome")
def restore_gnome_banners():
    """Re-enable GNOME popup banners alongside Notifi."""
    _gsettings_set("org.gnome.desktop.notifications", "show-banners", "true")
    return {"gnome_banners": True, "notifi_only": False}
