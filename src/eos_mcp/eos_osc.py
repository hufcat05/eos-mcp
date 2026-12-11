"""Low-level async OSC client for ETC Eos consoles.

Wraps `python-osc`'s `AsyncSimpleTCPClient` with Eos-specific niceties:

- Default port 9000 (Eos's native protocol holds 3032 on most installs) and
  OSC 1.0 4-byte packet-length-prefix framing. Use `mode="1.1"` for SLIP
  framing on port 3037 if Eos has "Use TCP SLIP" checked.
- A background receive loop that dispatches inbound messages to
  request/reply Futures (keyed by exact OSC address) and to pattern
  `on()` subscribers.
- A minimal `ping()` handshake that proves the console is alive.
- `subscribe()` to enable async push notifications via `/eos/subscribe 1`.

Higher-level concerns (show model, sandbox cue list, command-line builders)
live in sibling modules and use this client as the transport.
"""

from __future__ import annotations

import asyncio
import logging
import secrets
from collections import defaultdict, deque
from collections.abc import Callable
from typing import Any

from pythonosc.osc_message import OscMessage
from pythonosc.tcp_client import AsyncSimpleTCPClient

logger = logging.getLogger(__name__)

Handler = Callable[[OscMessage], Any]

# Prefix for the active-cue emissions. Three shapes (re-verified 2026-07-09,
# scripts/probe_active_cue4/5 — the first model was wrong and broke the
# 2026-07-09 owner manual test): `/eos/out/active/cue/<list>/<num>` (a cue is
# active), bare `/eos/out/active/cue <pct>` (a completion-percent tick — NOT
# "no cue"; the on-connect dump sends it right after the numeric form even
# while parked on a cue), and `/eos/out/active/cue/text` ('<list>/<num>
# <label> ...' — an EMPTY list/num head, ' 0.0 100%', is the real "no cue
# active" signal). See docs/eos-osc-findings.md.
_ACTIVE_CUE_PREFIX = "/eos/out/active/cue"


class EosNotConnectedError(RuntimeError):
    """Raised when an operation requires an open connection."""


class EosQueryTimeoutError(TimeoutError):
    """Raised when a query waits longer than `timeout` for a matching reply."""


class EosCommandError(RuntimeError):
    """Raised when the console REJECTS a command line (it echoes the rejection
    on /eos/out/cmd as a string containing 'Error'). Without this, a typo'd
    keyword, a bad library/cue/sub number, or a wrong-display command would
    silently do nothing and be reported as success."""


# The command-line displays reachable by a single named key, with the echo
# prefix each announces on the acting user's cmd address WHEN THE DISPLAY
# CHANGES (idempotent presses echo nothing) — captured live 2026-08-02
# (scripts/probe_key_display2.py / 4 / 5, Nomad 3.3.8). Deliberately the
# ONLY key names the display API will press: playback keys (GO acts on the
# CONSOLE user's playback — verified hazard) can never be reached through it.
DISPLAY_PREFIXES: dict[str, str] = {
    "live": "LIVE:",
    "blind": "BLIND:",
    "patch": "Patch Channel:",
}


class EosClient:
    """Async OSC TCP client for an Eos console.

    Typical use:

        client = EosClient("127.0.0.1")
        await client.connect()
        await client.ping()
        await client.subscribe()
        ...
        await client.close()
    """

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 9000,
        *,
        mode: str = "1.0",
        connect_timeout: float = 5.0,
        default_query_timeout: float = 3.0,
        user: int | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.mode = mode
        self.connect_timeout = connect_timeout
        self.default_query_timeout = default_query_timeout
        # Dedicated Eos user for ALL command-line traffic (verified live,
        # 3.3.8): commands sent to /eos/user/<n>/newcmd run on user <n>'s OWN
        # command line, isolated from the human operator at the desk, with a
        # per-user echo on /eos/out/user/<n>/cmd. The display context
        # (Live/Blind/Patch) is also per-user, so our key presses don't yank
        # the operator's screen. None = legacy un-prefixed addressing.
        # NOTE the OSC user is STICKY per connection: one user-prefixed
        # message makes subsequent UN-prefixed commands run as that user too
        # (verified live) — so command/key traffic must be consistently
        # routed through newcmd()/press_key(), never raw "/eos/newcmd" sends.
        self.user = user

        self._client: AsyncSimpleTCPClient | None = None
        self._waiters: dict[str, deque[asyncio.Future[OscMessage]]] = defaultdict(deque)
        self._subscribers: list[tuple[str, Handler]] = []
        self._dispatcher_task: asyncio.Task[None] | None = None
        self._closing = False
        # Resilience: track real liveness (not just "a task exists") so the
        # next operation can transparently reconnect. A lost connection that
        # goes unnoticed is exactly what made tools report phantom successes.
        self._healthy = False
        self._subscribed = False
        self._reconnect_lock = asyncio.Lock()
        self.max_reconnect_attempts = 4
        # Recently sent command lines, used by verify to classify STALE
        # echoes: an echo can arrive after its sender's verify window closed
        # (observed live), and the next verify must not attribute it to the
        # wrong command. Sized for a scene build's burst of unverified sets
        # before the verified Record.
        self._recent_cmds: deque[str] = deque(maxlen=16)
        # Serializes verified sends so two concurrent verifies can't consume
        # each other's echoes.
        self._cmd_lock = asyncio.Lock()
        # Currently-live cue as (list, number), cached from the console's
        # active-cue emissions. The console sends a full state dump (including
        # the active cue) on TCP CONNECT — before any subscribe; /eos/subscribe
        # re-emits NOTHING (re-verified 2026-07-09, probe_active_cue4) — and
        # pushes on every playback move, so this persistent handler keeps the
        # cache current with no polling. The "why is this light on?" diagnostic
        # reads it as the start point of a tracking-origin walk and the cue to
        # restore after. Registered here (before connect) so the connect dump
        # is caught; _subscribers survives reconnect, so a re-connect's dump
        # re-warms it.
        self._active_cue: tuple[int, float] | None = None
        self.on(_ACTIVE_CUE_PREFIX, self._note_active_cue)

    # ------------------------------------------------------------------ lifecycle

    @property
    def connected(self) -> bool:
        """True only when the link is believed live. The receive loop flips
        this to False the instant it sees the socket drop, so callers don't
        mistake a dead connection for a working one."""
        return (
            self._healthy
            and self._client is not None
            and self._dispatcher_task is not None
        )

    async def _open(self) -> None:
        """Open the TCP socket and start the receive loop (no liveness/ping)."""
        client = AsyncSimpleTCPClient(self.host, self.port, mode=self.mode)
        await asyncio.wait_for(client.__aenter__(), timeout=self.connect_timeout)
        self._client = client
        self._dispatcher_task = asyncio.create_task(
            self._receive_loop(), name="eos-osc-receive"
        )

    async def connect(self) -> None:
        """Open the TCP connection and start the background receive loop.

        Serialized on the reconnect lock and preceded by a teardown of any
        stale half-open client: without these, two concurrent connect() calls
        could race past the `connected` check and leak a live socket +
        receive loop, and a re-connect after a peer drop overwrote the dead
        client without closing its socket (fd leak)."""
        async with self._reconnect_lock:
            if self.connected:
                return
            self._closing = False
            await self._teardown(closing=False)
            await self._open()
            self._healthy = True

    async def ensure_connected(self) -> None:
        """Guarantee a live link before an operation, reconnecting if needed.

        Cheap when healthy (a flag check); otherwise drives a backoff
        reconnect. Every send/query funnels through this, so a dropped board
        connection heals automatically on the next call rather than silently
        swallowing commands."""
        if self.connected:
            return
        await self._reconnect()

    async def _reconnect(self) -> None:
        async with self._reconnect_lock:
            if self.connected:  # another waiter already healed it
                return
            await self._teardown(closing=False)
            last_exc: BaseException | None = None
            for attempt in range(self.max_reconnect_attempts):
                if self._closing:
                    raise EosNotConnectedError("client is closing")
                if attempt:
                    await asyncio.sleep(min(0.3 * (2 ** (attempt - 1)), 2.0))
                try:
                    await self._open()
                    if self._subscribed:
                        await self._raw_send("/eos/subscribe", 1)
                    await self._raw_ping(timeout=self.default_query_timeout)
                    if self._closing:
                        # close() was called while this attempt was opening —
                        # don't resurrect a connection the caller is shutting
                        # down (the old code could leave a zombie link live
                        # after close() returned).
                        await self._teardown(closing=True)
                        raise EosNotConnectedError("client is closing")
                    self._healthy = True
                    logger.info(
                        "eos-osc reconnected to %s:%s (attempt %d)",
                        self.host, self.port, attempt + 1,
                    )
                    return
                except Exception as exc:  # noqa: BLE001
                    last_exc = exc
                    logger.warning(
                        "eos-osc reconnect attempt %d failed: %s", attempt + 1, exc
                    )
                    await self._teardown(closing=False)
            raise EosNotConnectedError(
                f"could not reconnect to {self.host}:{self.port} after "
                f"{self.max_reconnect_attempts} attempts: {last_exc}"
            )

    async def _teardown(self, *, closing: bool) -> None:
        """Tear down the current socket + receive loop and fail waiters."""
        self._healthy = False
        task = self._dispatcher_task
        client = self._client
        self._dispatcher_task = None
        self._client = None
        for q in self._waiters.values():
            while q:
                fut = q.popleft()
                if not fut.done():
                    fut.set_exception(EosNotConnectedError("connection reset"))
        self._waiters.clear()
        if task is not None and task is not asyncio.current_task():
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
        if client is not None:
            try:
                await client.close()
            except Exception:  # noqa: BLE001
                logger.debug("error closing OSC client", exc_info=True)

    async def close(self) -> None:
        """Cancel the receive loop and close the TCP connection (no reconnect).

        Sets `_closing` BEFORE taking the reconnect lock so an in-flight
        reconnect aborts instead of completing, then tears down under the
        lock so close() can't interleave with a reconnect's _open()."""
        self._closing = True
        async with self._reconnect_lock:
            await self._teardown(closing=True)

    async def __aenter__(self) -> EosClient:
        await self.connect()
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self.close()

    # ------------------------------------------------------------------ send

    async def _raw_send(self, address: str, *args: Any) -> None:
        """Write to the socket with no liveness check (used during reconnect)."""
        if self._client is None:
            raise EosNotConnectedError("no open socket")
        await self._client.send_message(address, _normalize_args(args))

    async def send(self, address: str, *args: Any) -> None:
        """Send an OSC message with no expected reply.

        Ensures a live connection first (reconnecting if the board dropped),
        and retries once across a fresh reconnect if the write itself fails —
        so a transient drop doesn't silently swallow the command.

        `args` may be int, float, str, bool, bytes, or a single iterable of those.
        """
        await self.ensure_connected()
        try:
            await self._raw_send(address, *args)
        except (OSError, EosNotConnectedError):
            # socket died between the check and the write — heal and retry once
            self._healthy = False
            await self.ensure_connected()
            await self._raw_send(address, *args)

    @property
    def newcmd_address(self) -> str:
        """The command-line input address, user-prefixed when a dedicated
        user is configured (`/eos/user/<n>/newcmd`)."""
        return f"/eos/user/{self.user}/newcmd" if self.user else "/eos/newcmd"

    @property
    def cmd_echo_address(self) -> str:
        """The command-line echo address that mirrors OUR commands. With a
        dedicated user this is `/eos/out/user/<n>/cmd`, which carries only
        that user's command line — the operator's keystrokes echo elsewhere,
        which is what makes echo-verification race-free."""
        return f"/eos/out/user/{self.user}/cmd" if self.user else "/eos/out/cmd"

    def key_address(self, name: str) -> str:
        """A key-press address, user-prefixed when a dedicated user is
        configured — the display context (Live/Blind/Patch) is per-user
        (verified live), so our key presses don't move the operator's screen."""
        return f"/eos/user/{self.user}/key/{name}" if self.user else f"/eos/key/{name}"

    async def newcmd(self, cmd: str, *, verify: bool = False, timeout: float = 1.0) -> None:
        """Send a command line to the console (user-prefixed when configured).

        With verify=True, wait for an echo on the per-user echo address that
        is CONCLUSIVE for THIS command, and raise EosCommandError when:
        - the echo reports a rejection ('Error'), or
        - the echo shows a pending 'Please Confirm' (the command did NOT
          commit — it needed a `# #` confirm), or
        - an echo arrives that matches NEITHER this command nor any recently
          sent one (Eos silently REINTERPRETS unknown keywords as different
          valid commands — verified live: 'Frobnicate 12 #' executed as
          'Chan 12 #' with no error) and no matching echo ever follows.

        Echo classification matters because echoes can arrive LATE (observed
        live: a previous command's echo landing after its verify window
        closed). Echoes matching a recently sent command are STALE and
        skipped; empty display-state echoes (key presses, cleared lines) are
        ignored; an unmatched echo only becomes a reinterpretation verdict if
        this command's own echo never shows up (with a grace extension for
        latency). If nothing conclusive arrives, the send is left unverified
        (no raise) rather than failing a command that may have worked."""
        if not verify:
            await self.send(self.newcmd_address, cmd)
            self._recent_cmds.append(cmd)
            return
        async with self._cmd_lock:
            queue: asyncio.Queue[str] = asyncio.Queue()

            def _on_cmd(msg: OscMessage) -> None:
                params = list(msg.params)
                if params:
                    queue.put_nowait(str(params[0]))

            echo_addr = self.cmd_echo_address
            self.on(echo_addr, _on_cmd)
            try:
                await self.send(self.newcmd_address, cmd)
                self._recent_cmds.append(cmd)
                loop = asyncio.get_running_loop()
                deadline = loop.time() + timeout
                suspicious: str | None = None
                grace_used = False
                while True:
                    remaining = deadline - loop.time()
                    if remaining <= 0:
                        if suspicious is not None and not grace_used:
                            # An unmatched echo arrived but ours didn't yet —
                            # extend once so a merely-late genuine echo can
                            # clear the suspicion before we call it a
                            # reinterpretation.
                            grace_used = True
                            deadline = loop.time() + min(0.6, timeout)
                            continue
                        if suspicious is not None:
                            raise EosCommandError(
                                f"console reinterpreted '{cmd}' as something "
                                f"else (echo: {suspicious.strip()!r}) — the "
                                f"intended command did not run"
                            )
                        return  # no conclusive echo — don't claim failure
                    try:
                        echo = await asyncio.wait_for(queue.get(), timeout=remaining)
                    except TimeoutError:
                        continue  # loop re-evaluates deadline / suspicion
                    # Display-state echoes (key presses, cleared lines) carry
                    # no command text — never conclusive, never suspicious.
                    if not echo.rsplit(": ", 1)[-1].strip():
                        continue
                    if _echo_matches_command(echo, cmd):
                        lowered = echo.lower()
                        if "error" in lowered:
                            raise EosCommandError(
                                f"console rejected '{cmd}': {echo.strip()}"
                            )
                        if "please confirm" in lowered:
                            raise EosCommandError(
                                f"'{cmd}' left a pending confirm prompt (it "
                                f"did NOT commit; an overwrite needs the "
                                f"'# #' double-Enter): {echo.strip()}"
                            )
                        return  # verified: our command echoed clean
                    if any(
                        _echo_matches_command(echo, recent)
                        for recent in self._recent_cmds
                    ):
                        continue  # a late echo of an earlier command — skip
                    # Matches nothing we sent: likely Eos's reinterpretation
                    # of THIS command. Hold it; only a genuine matching echo
                    # can clear it before the deadline verdict.
                    suspicious = echo
            finally:
                self.off(echo_addr, _on_cmd)

    # ------------------------------------------------------------------ query / reply

    async def query(
        self,
        address: str,
        *args: Any,
        expect: str,
        timeout: float | None = None,
    ) -> OscMessage:
        """Send `address args...` and await one inbound message whose address equals `expect`.

        Replies are matched FIFO per `expect` address. If multiple queries
        target the same reply address concurrently, replies are handed out
        in the order the queries were registered.

        Raises EosQueryTimeoutError if no matching reply arrives in time.
        """
        await self.ensure_connected()
        return await self._raw_query(address, *args, expect=expect, timeout=timeout)

    async def _raw_query(
        self,
        address: str,
        *args: Any,
        expect: str,
        timeout: float | None = None,
    ) -> OscMessage:
        """query() without the ensure_connected guard (safe to call during a
        reconnect handshake, which must not recurse into ensure_connected)."""
        if self._client is None:
            raise EosNotConnectedError("no open socket")
        effective_timeout = timeout if timeout is not None else self.default_query_timeout
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[OscMessage] = loop.create_future()
        self._waiters[expect].append(fut)
        try:
            await self._raw_send(address, *args)
            return await asyncio.wait_for(fut, timeout=effective_timeout)
        except TimeoutError as exc:
            # Remove our future if still queued; another reply might still
            # arrive but it won't have a waiter.
            queue = self._waiters.get(expect)
            if queue is not None:
                try:
                    queue.remove(fut)
                except ValueError:
                    pass
            raise EosQueryTimeoutError(
                f"no reply on {expect} within {effective_timeout:.2f}s"
            ) from exc

    # ------------------------------------------------------------------ subscribe / push

    async def subscribe(self, enable: bool = True) -> None:
        """Enable or disable async push notifications from the console.

        The choice is remembered so a reconnect re-subscribes automatically —
        otherwise the push stream would silently stop after a blip."""
        self._subscribed = enable
        await self.send("/eos/subscribe", 1 if enable else 0)

    def on(self, pattern: str, handler: Handler) -> None:
        """Register a handler called for every inbound message whose address
        starts with `pattern`. Pattern matching is a simple prefix match
        (e.g. `/eos/out/notify/`); routing is performed in addition to any
        Future-based waiter for the exact address.
        """
        self._subscribers.append((pattern, handler))

    def off(self, pattern: str, handler: Handler) -> None:
        try:
            self._subscribers.remove((pattern, handler))
        except ValueError:
            pass

    def _note_active_cue(self, msg: OscMessage) -> None:
        """Cache the live cue from the console's active-cue emissions.

        Shapes as actually emitted by Nomad 3.3.8 (re-probed 2026-07-09,
        scripts/probe_active_cue4/5, after the first model failed the owner
        manual test):

        - `/eos/out/active/cue/<list>/<num>` — a cue is active; list/number
          live in the ADDRESS, not the params. Sets the cache.
        - bare `/eos/out/active/cue <pct>` — a completion-percent tick, NOT
          "no cue": the on-connect dump sends it ~15ms AFTER the numeric form
          even while parked on a cue, and Go_To_Cue Out sends it too — it
          carries no cue information either way, so it must NEVER touch the
          cache (treating it as "none active" cached the right cue and then
          immediately clobbered it to None — the 2026-07-09 failure).
        - `/eos/out/active/cue/text` — authoritative and present in every
          scenario: '99/2 Move10 # 5.0 100%' when a cue is active,
          ' 0.0 100%' (EMPTY list/num head) when none is. This is the only
          shape that may CLEAR the cache."""
        tail = msg.address[len(_ACTIVE_CUE_PREFIX):].strip("/")
        if not tail:
            return  # completion-percent tick — no cue information
        parts = tail.split("/")
        if len(parts) == 2:
            try:
                self._active_cue = (int(parts[0]), float(parts[1]))
            except ValueError:
                pass  # non-numeric tail — not a cue address
            return
        if parts == ["text"]:
            params = list(msg.params)
            if not params:
                return  # malformed (never observed) — leave the cache alone
            head = str(params[0]).split(" ", 1)[0]
            if not head:
                # ' 0.0 100%' — empty list/num field = no active cue
                self._active_cue = None
                return
            list_s, sep, num_s = head.partition("/")
            if sep:
                try:
                    self._active_cue = (int(list_s), float(num_s))
                except ValueError:
                    pass  # unrecognized head — leave the cache alone

    @property
    def active_cue(self) -> tuple[int, float] | None:
        """Last active cue seen ON THIS CONNECTION as (list, number), or None.

        CAVEAT (verified 2026-07-09, probe_active_cue6): the active-cue stream
        is per-OSC-USER-context. A fresh connection reports the CONSOLE user's
        playback (the desk), but the moment this client sends a user-prefixed
        command (our normal newcmd routing), the console re-emits the cue
        block for THAT user's own playback context — usually "no active cue"
        — and stops relaying the desk's playback moves (only global
        /eos/out/event/cue/.../fire events still arrive). So this cache
        answers "what did MY user last fire?", NOT "which cue is the desk
        on?". For the desk's state use `read_console_active_cue()`."""
        return self._active_cue

    async def read_console_active_cue(
        self, *, timeout: float = 3.0
    ) -> tuple[int, float] | None:
        """On-demand read of the CONSOLE user's active cue — the playback
        state the human sees on the desk's PSD.

        No OSC query exists for this, and this connection's own stream can't
        answer it either once we've spoken as a dedicated OSC user (see
        `active_cue`). But the console sends a full state dump — reflecting
        the CONSOLE user's context — to every NEW TCP connection, before any
        subscribe (verified 2026-07-09, probe_active_cue4/6). So: open a
        throwaway listen-only connection, parse the authoritative
        `/eos/out/active/cue/text` from its dump, and close. Returns
        (list, number), or None when no cue is active on the desk. Raises
        EosQueryTimeoutError if the dump never arrives (do NOT read a raised
        timeout as "no cue" — silence is not data)."""
        loop = asyncio.get_running_loop()
        result: asyncio.Future[tuple[int, float] | None] = loop.create_future()
        probe = EosClient(
            self.host,
            port=self.port,
            mode=self.mode,
            connect_timeout=self.connect_timeout,
            default_query_timeout=self.default_query_timeout,
        )

        def _on_text(m: OscMessage) -> None:
            if m.address != _ACTIVE_CUE_PREFIX + "/text":
                return
            params = list(m.params)
            if not params or result.done():
                return
            head = str(params[0]).split(" ", 1)[0]
            if not head:
                result.set_result(None)
                return
            list_s, sep, num_s = head.partition("/")
            if sep:
                try:
                    result.set_result((int(list_s), float(num_s)))
                except ValueError:
                    pass

        probe.on(_ACTIVE_CUE_PREFIX, _on_text)
        await probe.connect()
        try:
            return await asyncio.wait_for(result, timeout)
        except TimeoutError as exc:
            raise EosQueryTimeoutError(
                f"no active-cue dump within {timeout:.1f}s of a fresh connect"
            ) from exc
        finally:
            await probe.close()

    # ------------------------------------------------------------------ live

    async def press_key(self, name: str, *, settle: float = 0.12) -> None:
        """Press and release a console key (user-prefixed when configured).
        Every press (1.0) is paired with its release (0.0) — an unreleased
        key leaves sticky modifier state that makes later, unrelated
        commands fail erratically."""
        addr = self.key_address(name)
        await self.send(addr, 1.0)
        await asyncio.sleep(0.03)
        await self.send(addr, 0.0)
        await asyncio.sleep(settle)

    async def go_live(self) -> None:
        """Press the Live key so subsequent channel sets affect the live
        rig and cue Record captures the live look. Recording from Blind
        fails (errors on 3.3.8; silently no-op'd on earlier builds), so
        live-control operations call this first. With a dedicated user the
        display context is per-user, so this never moves the operator's
        screen. Idempotent (pressing Live while already in Live is harmless).
        """
        await self.press_key("live")

    # ------------------------------------------------------- displays / tabs

    async def _console_key(self, name: str, *, settle: float = 0.12) -> None:
        """Press+release a key as /eos/user/-1 — ETC's console-user alias:
        the key acts on the OPERATOR's display. Explicit prefixing keeps the
        connection's sticky-user state untouched (all our other traffic is
        prefixed too; verified live in the phase-14 and key-display probes)."""
        addr = f"/eos/user/-1/key/{name}"
        await self.send(addr, 1.0)
        await asyncio.sleep(0.03)
        await self.send(addr, 0.0)
        await asyncio.sleep(settle)

    async def set_display(
        self, display: str, *, console_screen: bool = False, timeout: float = 1.5
    ) -> str | None:
        """Navigate a command-line display: 'live', 'blind', or 'patch'.

        By default this moves OUR OSC user's display context only — the
        display context is per-user (verified live), so the human operator's
        screen never moves. With console_screen=True the key is pressed as
        /eos/user/-1 (the console-user alias) and the DESK's display changes
        — an operator-visible act, to be done only on the human's request.
        (Legacy mode with no dedicated user always acts as the console user.)

        Verification is echo-based, from the key-display probes (2026-08-02):
        a display CHANGE echoes the new command-line prefix ('LIVE: ' /
        'BLIND: ' / 'Patch Channel: ') on the acting user's cmd address; an
        idempotent press echoes NOTHING, and no passive "which display" query
        has been found yet. So the return value is the observed echo line on
        a verified change, or None meaning "no change observed" — the display
        was most likely already there. Never treat None as failure.

        Playback keys are deliberately NOT reachable here: `display` is
        validated against the three known display keys, so GO (which acts on
        the CONSOLE user's playback — a live hazard) can never be sent.
        """
        display = display.lower().strip()
        try:
            prefix = DISPLAY_PREFIXES[display]
        except KeyError:
            raise ValueError(
                f"unknown display {display!r}: expected one of "
                f"{sorted(DISPLAY_PREFIXES)}"
            ) from None
        echo_addr = "/eos/out/cmd" if console_screen else self.cmd_echo_address
        loop = asyncio.get_running_loop()
        observed: asyncio.Future[str] = loop.create_future()

        def _watch(msg: OscMessage) -> None:
            params = list(msg.params)
            text = str(params[0]) if params else ""
            if text.startswith(prefix) and not observed.done():
                observed.set_result(text)

        self.on(echo_addr, _watch)
        try:
            # Patch opens on the SECOND press (the first only puts the Patch
            # keyword on the command line) — verified live.
            for _ in range(2 if display == "patch" else 1):
                if console_screen:
                    await self._console_key(display)
                else:
                    await self.press_key(display)
            try:
                return await asyncio.wait_for(observed, timeout)
            except TimeoutError:
                return None
        finally:
            self.off(echo_addr, _watch)

    async def open_tab(self, tab: int, *, timeout: float = 1.5) -> str | None:
        """Focus a numbered tab on the console's VISIBLE screen via the
        held-[Tab]+digits gesture (hold tab at 1.0, tap each digit, release).

        Tab focus is bound to the operator's physical display no matter which
        OSC user sends the gesture (verified live from user 2 AND user -1;
        the background user's own command-line context does NOT change), so
        this is inherently an operator-screen operation. NOTE `Tab N #` as a
        command line does NOT work — Eos silently reinterprets it as
        `Chan N #` (verified live); only the key gesture opens tabs.

        Returns the console command-line echo when the focused tab announces
        itself there (Patch / tab 12 echoes 'Patch Channel: '); most tabs
        (e.g. 27, the color picker) emit NOTHING over OSC. None therefore
        means "gesture sent, not confirmable over OSC" — the human at the
        desk is the only sensor. Never treat None as failure.
        """
        if tab <= 0:
            raise ValueError("tab must be a positive tab number")
        digits = str(int(tab))
        loop = asyncio.get_running_loop()
        observed: asyncio.Future[str] = loop.create_future()

        def _watch(msg: OscMessage) -> None:
            params = list(msg.params)
            text = str(params[0]) if params else ""
            if text.strip() and not observed.done():
                observed.set_result(text)

        self.on("/eos/out/cmd", _watch)
        try:
            tab_addr = "/eos/user/-1/key/tab"
            await self.send(tab_addr, 1.0)  # hold [Tab]
            await asyncio.sleep(0.1)
            for d in digits:
                await self._console_key(d, settle=0.1)
            await self.send(tab_addr, 0.0)  # release
            try:
                return await asyncio.wait_for(observed, timeout)
            except TimeoutError:
                return None
        finally:
            self.off("/eos/out/cmd", _watch)

    # ------------------------------------------------------------------ ping

    async def ping(self, timeout: float | None = None) -> str:
        """Round-trip a ping with a random token. Returns the echoed token.

        Eos replies to `/eos/ping <token>` with `/eos/out/ping <token>`.
        Ensures/heals the connection first, so a ping is also the honest way
        to confirm the board is actually reachable right now.
        """
        await self.ensure_connected()
        return await self._raw_ping(timeout=timeout)

    async def _raw_ping(self, timeout: float | None = None) -> str:
        """Ping without the ensure_connected guard — used by the reconnect
        handshake to verify a freshly-opened socket before declaring health."""
        token = secrets.token_hex(4)
        reply = await self._raw_query(
            "/eos/ping", token, expect="/eos/out/ping", timeout=timeout
        )
        params = list(reply.params)
        if not params or str(params[0]) != token:
            raise RuntimeError(
                f"ping token mismatch: sent {token!r}, received {params!r}"
            )
        return token

    # ------------------------------------------------------------------ receive loop

    async def _receive_loop(self) -> None:
        assert self._client is not None
        client = self._client
        try:
            async for msg in client.get_messages(timeout=None):
                self._dispatch(msg)
            # get_messages returning = the peer closed the socket cleanly.
            if not self._closing:
                self._healthy = False
                logger.warning("eos-osc connection closed by peer")
                self._fail_all_waiters(EosNotConnectedError("connection closed by peer"))
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            if not self._closing:
                # The link dropped. Mark unhealthy so the next send/query
                # transparently reconnects rather than reporting false success.
                self._healthy = False
                logger.warning("eos-osc receive loop lost connection", exc_info=True)
                self._fail_all_waiters(EosNotConnectedError("connection lost"))

    def _dispatch(self, msg: OscMessage) -> None:
        # 1) FIFO reply waiters for the exact address.
        queue = self._waiters.get(msg.address)
        if queue:
            while queue:
                fut = queue.popleft()
                if not fut.done():
                    fut.set_result(msg)
                    break
        # 2) Prefix-pattern subscribers.
        for pattern, handler in list(self._subscribers):
            if msg.address.startswith(pattern):
                try:
                    handler(msg)
                except Exception:  # noqa: BLE001
                    logger.exception("subscriber raised for %s", msg.address)

    def _fail_all_waiters(self, exc: BaseException) -> None:
        for q in self._waiters.values():
            while q:
                fut = q.popleft()
                if not fut.done():
                    fut.set_exception(exc)
        self._waiters.clear()


# Eos rewrites some keywords in its echo; the first-token check must accept
# the rewritten form (underscores->spaces is handled by normalization).
_ECHO_TOKEN_ALIASES: dict[str, tuple[str, ...]] = {
    "at": ("@",),
}


def _echo_matches_command(echo: str, cmd: str) -> bool:
    """Conservative check that the console's echo is an echo of OUR command,
    not a silent reinterpretation (verified live: 'Frobnicate 12 #' runs as
    'Chan 12 #' with NO error echo — the only tell is that the echo text
    doesn't contain the sent keyword).

    The echo is `<DISPLAY>: [<context> : ]<rewritten command>` where Eos
    rewrites tokens (underscores->spaces, At->@, times to 0:00 form), so we
    only test that the FIRST keyword of the sent command starts some
    ': '-delimited segment of the echo. Returns True (no raise) for anything
    we can't judge confidently — e.g. a numeric first token."""
    first = cmd.strip().split(" ", 1)[0] if cmd.strip() else ""
    token = first.replace("_", " ").lower()
    if not token or token[0].isdigit() or token == "#":
        return True  # not confidently checkable
    accepted = (token, *_ECHO_TOKEN_ALIASES.get(token, ()))
    # Real consoles rewrite underscores to spaces in the echo; normalize the
    # echo the same way as the token so both raw and rewritten forms match.
    lowered = echo.lower().replace("_", " ")
    candidates = [lowered]
    start = 0
    while (idx := lowered.find(": ", start)) != -1:
        candidates.append(lowered[idx + 2 :])
        start = idx + 1
    return any(
        c.lstrip().startswith(a) for c in candidates for a in accepted
    )


def _normalize_args(args: tuple[Any, ...]) -> Any:
    """Normalize the variadic args tuple for python-osc.

    python-osc's `send_message(addr, value)` accepts either a single value or
    an iterable. We unwrap a single-arg tuple to its element so callers can
    write `await send("/eos/ping", token)` ergonomically.
    """
    if len(args) == 0:
        return ""
    if len(args) == 1:
        return args[0]
    return list(args)


def parse_inbound(payload: bytes | OscMessage) -> OscMessage:
    """Coerce raw OSC bytes (e.g. captured fixtures) to an `OscMessage`."""
    if isinstance(payload, OscMessage):
        return payload
    return OscMessage(payload)


__all__ = [
    "EosClient",
    "EosCommandError",
    "EosNotConnectedError",
    "EosQueryTimeoutError",
    "Handler",
    "parse_inbound",
]
