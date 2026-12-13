"""Websocket-API für das Panel."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN


def async_register(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, ws_subscribe)
    websocket_api.async_register_command(hass, ws_history)


def _engine(hass: HomeAssistant):
    return hass.data.get(DOMAIN)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/subscribe"})
@callback
def ws_subscribe(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Schickt sofort und bei jeder Änderung den aktuellen Stand."""
    engine = _engine(hass)
    if engine is None:
        connection.send_error(msg["id"], "not_ready", "Solix View ist nicht eingerichtet")
        return

    @callback
    def _send() -> None:
        connection.send_message(websocket_api.event_message(msg["id"], engine.snapshot_cached()))

    connection.subscriptions[msg["id"]] = engine.add_listener(_send)
    connection.send_result(msg["id"])
    _send()


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/history"})
@callback
def ws_history(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    engine = _engine(hass)
    if engine is None:
        connection.send_error(msg["id"], "not_ready", "Solix View ist nicht eingerichtet")
        return
    connection.send_result(msg["id"], engine.history())
