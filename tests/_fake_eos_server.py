"""Test double for an Eos console speaking OSC over TCP with 1.0 framing.

Just enough behavior to exercise `EosClient`: accepts framed OSC messages,
routes them to per-address handlers, and writes any replies the handler
returns back on the same connection.
"""

from __future__ import annotations

import asyncio
import re
import struct
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from pythonosc.osc_message import OscMessage
from pythonosc.osc_message_builder import build_msg

Reply = tuple[str, Any]  # (osc_address, args)
Handler = Callable[[OscMessage], list[Reply] | Awaitable[list[Reply]] | None]

# Command-line input addresses: plain or user-prefixed (/eos/user/<n>/newcmd —
# the production default routes through a dedicated OSC user; -1 is ETC's
# "console user" alias used by the step-effect path).
_NEWCMD_ADDR = re.compile(r"^/eos(?:/user/(-?\d+))?/newcmd$")

# Key-press addresses, plain or user-prefixed (value 1.0 = press, 0.0 =
# release). Used by the opt-in display emulation.
_KEY_ADDR = re.compile(r"^/eos(?:/user/(-?\d+))?/key/([\w.]+)$")

# Echo lines the display emulation replays — VERBATIM captures from the live
# key-display probes (scripts/probe_key_display{2,4,5}.py, Nomad 3.3.8,
# 2026-08-02), per rule 5: fixtures are captured, not crafted. The cue text
# after the prefix is the console's playback context from the capture session;
# clients must match on the PREFIX only.
_DISPLAY_ECHOES = {
    "live": "LIVE: Cue  94 / 1 : ",
    "blind": "BLIND: Cue  94 / 1 : ",
    "patch": "Patch Channel: ",
}
_PATCH_KEYWORD_ECHO = "LIVE: Cue  94 / 1 : Patch "  # first Patch press


@dataclass
class FakeEosServer:
    host: str = "127.0.0.1"
    routes: dict[str, Handler] = field(default_factory=dict)
    received: list[OscMessage] = field(default_factory=list)
    push_messages: list[Reply] = field(default_factory=list)
    # Called with no args when a client CONNECTS; its replies are sent to that
    # client immediately, before any request. Models the real console's
    # on-connect state dump (user, previous/active/pending cue, softkeys, ...)
    # — verified 2026-07-09 (probe_active_cue4): the dump arrives on TCP
    # connect, unsubscribed, and /eos/subscribe re-emits NOTHING.
    on_connect: Callable[[], list[Reply]] | None = None
    _server: asyncio.base_events.Server | None = None
    _writers: list[asyncio.StreamWriter] = field(default_factory=list)
    port: int = 0

    def on(self, address: str, handler: Handler) -> None:
        self.routes[address] = handler

    def emulate_displays(self, *, console_user: int = 1) -> None:
        """Opt-in display/tab emulation replaying CAPTURED Nomad behavior
        (probe_key_display2-5, 2026-08-02):

        - display context is PER-USER; /eos/user/-1 aliases the console user
        - a display CHANGE echoes its prefix on /eos/out/user/<n>/cmd AND
          /eos/out/cmd; an idempotent press echoes NOTHING
        - Patch opens on the SECOND press (first puts 'Patch ' on the line)
        - held-[Tab]+digits focuses a tab for the CONSOLE user regardless of
          which user sends the gesture; only Patch (tab 12) announces itself
          ('Patch Channel: '); other tabs (e.g. 27) emit nothing

        State is exposed as `self.displays` (user -> display) and
        `self.focused_tab` for assertions.
        """
        self.displays: dict[int, str] = {}
        self.focused_tab: int | None = None
        self._tab_digits: dict[int, list[str] | None] = {}
        self._patch_armed: dict[int, bool] = {}
        self._console_user = console_user

    def _display_of(self, user: int) -> str:
        return self.displays.get(user, "live")

    def _change_display(self, user: int, display: str) -> list[Reply]:
        if self._display_of(user) == display:
            return []  # captured: idempotent presses are SILENT
        self.displays[user] = display
        echo = [_DISPLAY_ECHOES[display], 0]
        return [(f"/eos/out/user/{user}/cmd", echo), ("/eos/out/cmd", echo)]

    def emulate_multicell(
        self,
        chan: int = 96,
        cells: int = 18,
        base_addr: int = 8607,
        footprint: int = 4,
        master_addr: int = 8601,
    ) -> None:
        """Opt-in multicell emulation replaying CAPTURED Nomad traffic
        (probe_multicell{,2,3}.py, 2026-08-02, Showline SL Bar 660 18-cell):

        - `Chan N Cell k #` selects a cell and streams ITS params on the
          implicit-output wheels + /eos/out/color/hs; the active/chan text
          switches personality to 'Fixture_Internal_Parts ..._Pixel @ addr'
        - a nonexistent cell — including Cell 1 on any non-multicell
          channel — is REJECTED: '... Error : Channel List is Empty'
        - cells home at Intens 100; the MASTER's Intens is an independent
          param (reads its own value — 0 by default — regardless of cells)
        - the wheel stream emits CHANGES only, keyed by wheel slot; slots a
          new selection lacks are blanked explicitly ('  [0]', 0, 0.0)
        - multi-channel Cell clauses land on every selected bar

        Call repeatedly to emulate several bars. State: `self.bars[chan]` =
        {"master": {...}, "cells": {k: {param: value}}} for assertions.
        """
        if not hasattr(self, "bars"):
            self.bars: dict[int, dict] = {}
            self._mc_wheels: dict[str, tuple[str, int, float]] = {}
            self._mc_geometry: dict[int, tuple[int, int, int, int]] = {}
            prev = self.routes.get("/eos/newcmd")

            def route(msg: OscMessage) -> list[Reply] | None:
                params = list(msg.params)
                cmd = str(params[0]) if params else ""
                replies = self._handle_mc_cmd(cmd)
                if replies is None and prev is not None:
                    return prev(msg)  # type: ignore[return-value]
                return replies

            self.routes["/eos/newcmd"] = route
        cell_params = {"Intens": 100.0, "Red": 100.0, "Green": 100.0,
                       "Blue": 100.0, "White": 100.0, "Hue": 0.0,
                       "Saturation": 0.0}
        self.bars[chan] = {
            "master": {**cell_params, "Intens": 0.0, "Color Mix": 0.0,
                       "Int&Color MSpeed": 311.0, "Shutter Strobe": 0.0,
                       "Strobe Duration": 0.0},
            "cells": {k: dict(cell_params) for k in range(1, cells + 1)},
        }
        self._mc_geometry[chan] = (cells, base_addr, footprint, master_addr)

    # Wheel slot layout captured live: cells expose 7 wheels, masters 11.
    _MC_SLOTS = ["Intens", "Red", "Green", "Blue", "White", "Hue",
                 "Saturation", "Color Mix", "Int&Color MSpeed",
                 "Shutter Strobe", "Strobe Duration"]
    _MC_CATS = {"Intens": 1, "Shutter Strobe": 5, "Strobe Duration": 5}

    def _mc_emit_selection(self, text: str, values: dict[str, float]) -> list[Reply]:
        """Emit active/chan + only the CHANGED wheel slots (captured
        change-only behavior), blanking slots the selection lacks."""
        out: list[Reply] = [("/eos/out/active/chan", [text])]
        for i, name in enumerate(self._MC_SLOTS, start=1):
            slot = str(i)
            if name in values:
                cat = self._MC_CATS.get(name, 3)
                entry = (f"{name}  [{values[name]:g}]", cat, float(values[name]))
            else:
                entry = ("  [0]", 0, 0.0)
            if self._mc_wheels.get(slot) != entry:
                self._mc_wheels[slot] = entry
                out.append((f"/eos/out/active/wheel/{slot}", list(entry)))
        hue, sat = values.get("Hue"), values.get("Saturation")
        if hue is not None and sat is not None:
            out.append(("/eos/out/color/hs", [float(hue), float(sat)]))
        return out

    def _handle_mc_cmd(self, cmd: str) -> list[Reply] | None:
        """Parse the command forms the builders/probes use against the
        emulated bars; None = not multicell-related (fall through)."""
        m = re.match(
            r"^Chan ([\d +Thru]+?)(?: Cell ([\d +Thru]+?))?"
            r"(?: At ([\d.]+)| Hue ([\d.]+) Saturation ([\d.]+))?"
            r"(?: Time [\d.]+)? #$",
            cmd,
        )
        if m is None:
            return None
        chans = _expand_selection(m.group(1))
        cellsel = m.group(2)
        if cellsel is None:
            if len(chans) == 1 and chans[0] in getattr(self, "bars", {}):
                bar = self.bars[chans[0]]
                if m.group(3) is not None:  # master At — its own param only
                    bar["master"]["Intens"] = float(m.group(3))
                _, _, _, master_addr = self._mc_geometry[chans[0]]
                text = (f"{chans[0]}  [{bar['master']['Intens']:g}] Showline "
                        f"SL_Bar_660_RGBW_8B_18_Grp_MC @ {master_addr}")
                return self._mc_emit_selection(text, bar["master"])
            # selection moved off the bars (incl. the Chan 9997 scratch
            # select samplers use to prime a full re-stream): the console
            # re-streams everything on the next bar selection — model that
            # by forgetting the last-emitted wheel state.
            self._mc_wheels.clear()
            return None  # plain channels: default echo behavior
        cell_nums = _expand_selection(cellsel)
        for ch in chans:
            geometry = self._mc_geometry.get(ch)
            if geometry is None or any(k < 1 or k > geometry[0] for k in cell_nums):
                # captured rejection shape (mirrored to the per-user echo)
                return [("/eos/out/cmd",
                         [f"LIVE: Cue  94 / 1 : {cmd[:-2]}  Error : "
                          f"Channel List is Empty#", 1])]
        for ch in chans:
            for k in cell_nums:
                cell = self.bars[ch]["cells"][k]
                if m.group(3) is not None:
                    cell["Intens"] = float(m.group(3))
                elif m.group(4) is not None:
                    cell["Hue"] = float(m.group(4))
                    cell["Saturation"] = float(m.group(5))
        first_ch, first_cell = chans[0], cell_nums[0]
        cells_n, base, footprint, _ = self._mc_geometry[first_ch]
        addr = base + footprint * (first_cell - 1)
        chs = f"{chans[0]}-{chans[-1]}" if len(chans) > 1 else str(chans[0])
        values = self.bars[first_ch]["cells"][first_cell]
        text = (f"{chs}  [{values['Intens']:g}] Fixture_Internal_Parts "
                f"SL_Bar_660_RGBW_8B_18_Grp_Pixel @ {addr}")
        return self._mc_emit_selection(text, values)

    def _handle_key(self, user_s: str | None, name: str, pressed: bool) -> list[Reply]:
        # No dedicated user on the connection = acting as the console user;
        # -1 is the console-user alias (both verified live).
        user = self._console_user if user_s in (None, "-1") else int(user_s)
        held = self._tab_digits.get(user)
        if name == "tab":
            if pressed:
                self._tab_digits[user] = []
                return []
            digits = "".join(held or [])
            self._tab_digits[user] = None
            if not digits:
                return []
            # Tab focus lands on the CONSOLE user's screen no matter who
            # sent the gesture (verified: user 2 and user -1 behave the same)
            self.focused_tab = int(digits)
            if self.focused_tab == 12:  # Patch is the tab that announces itself
                return self._change_display(self._console_user, "patch")
            return []
        if pressed and held is not None and name.isdigit():
            held.append(name)
            return []
        if not pressed:
            return []
        if name in ("live", "blind"):
            self._patch_armed[user] = False
            return self._change_display(user, name)
        if name == "patch":
            if self._patch_armed.get(user):
                self._patch_armed[user] = False
                return self._change_display(user, "patch")
            self._patch_armed[user] = True
            echo = [_PATCH_KEYWORD_ECHO, 0]
            return [(f"/eos/out/user/{user}/cmd", echo), ("/eos/out/cmd", echo)]
        return []

    def on_ping_echo(self) -> None:
        """Default `/eos/ping <token>` → `/eos/out/ping <token>`."""
        self.on("/eos/ping", lambda msg: [("/eos/out/ping", list(msg.params)[0] if list(msg.params) else "")])

    def newcmds(self) -> list[str]:
        """Every command-line string received so far, regardless of whether it
        arrived on /eos/newcmd or a user-prefixed /eos/user/<n>/newcmd. Use
        this in assertions instead of filtering on a literal address."""
        out: list[str] = []
        for m in self.received:
            if _NEWCMD_ADDR.match(m.address):
                params = list(m.params)
                if params:
                    out.append(str(params[0]))
        return out

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._handle, self.host, 0)
        self.port = self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        # All wait_closed() calls are BOUNDED: on Windows proactor (Python
        # 3.12) they can hang indefinitely in teardown — observed live as a
        # pytest finalizer deadlock (pre-existing on main; reproduced with
        # tests/test_mcp_server.py -k "apply_effect_tool or
        # create_effect_cue_tool"). A capped wait keeps teardown deterministic;
        # the sockets are closed either way.
        for w in list(self._writers):
            try:
                w.close()
                await asyncio.wait_for(w.wait_closed(), timeout=1.0)
            except Exception:  # noqa: BLE001
                pass
        self._writers.clear()
        if self._server is not None:
            self._server.close()
            try:
                await asyncio.wait_for(self._server.wait_closed(), timeout=1.0)
            except TimeoutError:
                pass
            self._server = None

    async def __aenter__(self) -> FakeEosServer:
        await self.start()
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self.stop()

    async def drop_connections(self) -> None:
        """Close current client connections but keep listening — simulates the
        board dropping the TCP link (network blip / OSC restart) while still
        being reachable, so the client can reconnect."""
        for w in list(self._writers):
            try:
                w.close()
                await asyncio.wait_for(w.wait_closed(), timeout=1.0)
            except Exception:  # noqa: BLE001
                pass
        self._writers.clear()

    async def push(self, address: str, args: Any = "") -> None:
        """Send an unsolicited message to every connected client (simulates a
        `/eos/out/notify/...` push or async parameter change)."""
        if not self._writers:
            return
        msg = build_msg(address, args)
        framed = _frame(msg.dgram)
        for w in list(self._writers):
            try:
                w.write(framed)
                await w.drain()
            except Exception:  # noqa: BLE001
                continue

    async def _handle(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        self._writers.append(writer)
        try:
            if self.on_connect is not None:
                for address, args in self.on_connect():
                    writer.write(_frame(build_msg(address, args).dgram))
                await writer.drain()
            while True:
                try:
                    length_bytes = await reader.readexactly(4)
                except asyncio.IncompleteReadError:
                    return
                (length,) = struct.unpack("!I", length_bytes)
                if length == 0:
                    continue
                try:
                    payload = await reader.readexactly(length)
                except asyncio.IncompleteReadError:
                    return
                msg = OscMessage(payload)
                self.received.append(msg)
                await self._maybe_reply(msg, writer)
        finally:
            if writer in self._writers:
                self._writers.remove(writer)
            try:
                writer.close()
                await asyncio.wait_for(writer.wait_closed(), timeout=1.0)
            except Exception:  # noqa: BLE001
                pass

    async def _maybe_reply(
        self, msg: OscMessage, writer: asyncio.StreamWriter
    ) -> None:
        km = _KEY_ADDR.match(msg.address)
        if (
            km is not None
            and getattr(self, "_tab_digits", None) is not None
            # explicit routes for a key address still take precedence
            and msg.address not in self.routes
        ):
            params = list(msg.params)
            pressed = bool(params) and float(params[0]) == 1.0
            for addr, args in self._handle_key(km.group(1), km.group(2), pressed):
                writer.write(_frame(build_msg(addr, args).dgram))
            await writer.drain()
            return
        nm = _NEWCMD_ADDR.match(msg.address)
        # Routes registered on "/eos/newcmd" also fire for the user-prefixed
        # form, so tests don't need to know which addressing mode is in play.
        handler = self.routes.get(msg.address)
        if handler is None and nm is not None:
            handler = self.routes.get("/eos/newcmd")
        replies: list[Reply] = []
        if handler is not None:
            result = handler(msg)
            if asyncio.iscoroutine(result):
                result = await result
            replies = list(result or [])
        # A real console always echoes the command line: on /eos/out/cmd, and
        # ALSO on /eos/out/user/<n>/cmd for the sending user (verified live).
        # Add the echo IF the route didn't already provide one, so
        # EosClient.newcmd(verify=True) resolves immediately instead of waiting
        # the full verify timeout. A route that returns its own echo (e.g.
        # simulating a console rejection) is respected as-is.
        if nm is not None:
            user = nm.group(1)
            plain = [args for a, args in replies if a == "/eos/out/cmd"]
            if not plain:
                params = list(msg.params)
                cmd = str(params[0]) if params else ""
                replies.append(("/eos/out/cmd", [f"LIVE: {cmd}", 0]))
                plain = [replies[-1][1]]
            if user is not None and not any(
                a == f"/eos/out/user/{user}/cmd" for a, _ in replies
            ):
                # Mirror to the per-user echo (where a user-routed client's
                # verify listens) — incl. route-provided rejection echoes.
                replies.append((f"/eos/out/user/{user}/cmd", plain[0]))
        if not replies:
            return
        for addr, args in replies:
            writer.write(_frame(build_msg(addr, args).dgram))
        await writer.drain()


def _frame(payload: bytes) -> bytes:
    return struct.pack("!I", len(payload)) + payload


def _expand_selection(sel: str) -> list[int]:
    """'96 + 97' / '1 Thru 3' / '2' -> the selected numbers."""
    out: list[int] = []
    for raw in sel.split("+"):
        part = raw.strip()
        if "Thru" in part:
            lo, hi = (int(x) for x in part.split("Thru"))
            out.extend(range(lo, hi + 1))
        elif part:
            out.append(int(part))
    return out
