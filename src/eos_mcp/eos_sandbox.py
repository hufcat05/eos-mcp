"""Sandbox cue list lifecycle.

AI-generated cues are recorded into a **sandbox cue list** (default 99),
never the show's main list. The designer previews them live, then issues
an explicit `promote` to copy chosen cues into the main list. This is the
safety boundary: nothing the AI does touches the real show until promote.

The Sandbox sends Eos command-line strings (built by `eos_cmd`) over the
`EosClient`, and reads cues back via `/eos/get/cue/<list>/*`.
"""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

from . import eos_cmd
from .eos_osc import EosQueryTimeoutError
from .eos_show import CUE_CHUNKS_PER_INDEX, Cue, parse_cue_messages

if TYPE_CHECKING:
    from .eos_osc import EosClient

logger = logging.getLogger(__name__)


class Sandbox:
    """Manage a sandbox cue list on the console."""

    def __init__(self, client: EosClient, list_num: int = 99) -> None:
        self.client = client
        self.list_num = list_num

    # ------------------------------------------------------------------ record

    async def record_current(
        self,
        num: float | None = None,
        *,
        label: str | None = None,
        up: float | None = None,
        down: float | None = None,
        follow: float | None = None,
        record_only: bool = False,
    ) -> float:
        """Record the current live state into the sandbox list as one cue.

        If `num` is None, append after the highest existing cue. Label and
        times are set as separate commands (Eos drops trailing clauses when
        too much is combined). Returns the cue number used.

        `record_only=True` captures MANUAL data only (verified live: playback-
        and submaster-sourced levels are excluded; manual from ALL users incl.
        the desk is kept). Default False — the stage AS-IS — because the skill's
        fire-a-cue-then-tweak loop relies on the fired cue's background being
        part of what "record this" stores.
        """
        if num is None:
            num = await self.next_cue_number()
        # Record captures the LIVE look; recording from Blind silently does
        # nothing, so ensure we're in Live first.
        await self.client.go_live()
        await self._send(
            eos_cmd.record_cue(self.list_num, num, record_only=record_only)
        )
        if label:
            await self._send(eos_cmd.cue_label(self.list_num, num, label))
        if up is not None or down is not None:
            # down-only is a real request ("fades out over 4s") — cue_time
            # handles all three shapes (up / up+down / down-only). The old
            # `if up is not None` guard silently dropped a down-only time.
            await self._send(eos_cmd.cue_time(self.list_num, num, up, down))
        if follow is not None:
            await self._send(eos_cmd.cue_follow(self.list_num, num, follow))
        return num

    async def update_attributes(
        self,
        num: float,
        *,
        label: str | None = None,
        up: float | None = None,
        down: float | None = None,
        follow: float | None = None,
        hang: float | None = None,
        up_delay: float | None = None,
        category_times: dict[str, float | None] | None = None,
        category_delays: dict[str, float | None] | None = None,
        link: float | None = None,
        loop: int | None = None,
        allfade: bool | None = None,
        mark: bool | None = None,
        scene: str | None = None,
        notes: str | None = None,
    ) -> Cue:
        """Change an EXISTING cue's properties WITHOUT re-recording its
        contents ("make that fade 1 second", "the color should lag by 2").
        The cue's stored look is untouched — these are property edits
        (`Cue <l>/<n> Time/Label/... #`), the same separate-command shapes
        Record uses.

        `category_times` / `category_delays` map a category (intensity /
        focus / color / beam) to seconds — or to None to RESET that category
        to the cue default (verified live: the bare `<Cat> Time #` form).
        `allfade` and `mark` are target STATES: both console keywords are
        TOGGLES (verified live — AllFade arg 22, Mark arg 16), so we read the
        current flag, press only when it differs, and verify on the readback —
        a blind toggle could silently invert the user's intent.

        Returns the cue read back from the console so the caller can see the
        change actually landed; raises ValueError if the cue doesn't exist in
        the sandbox."""
        requested: dict[str, object | None] = {
            "label": label, "up": up, "down": down, "follow": follow,
            "hang": hang, "up_delay": up_delay,
            "category_times": category_times,
            "category_delays": category_delays,
            "link": link, "loop": loop, "allfade": allfade, "mark": mark,
            "scene": scene, "notes": notes,
        }
        if all(v is None for v in requested.values()):
            raise ValueError(
                "nothing to update (give one of: " + ", ".join(requested) + ")"
            )
        # Refuse BEFORE sending: a property command aimed at a nonexistent
        # cue could create an empty one rather than erroring.
        existing = next((c for c in await self.list_cues() if c.num == num), None)
        if existing is None:
            raise ValueError(
                f"cue {num:g} not found in sandbox list {self.list_num} — "
                f"record it first"
            )
        # Property edits don't capture the stage, but the command line still
        # needs to be in a display where cue keywords parse — stay consistent
        # with the record path.
        await self.client.go_live()
        if label:
            await self._send(eos_cmd.cue_label(self.list_num, num, label))
        if up is not None or down is not None:
            await self._send(eos_cmd.cue_time(self.list_num, num, up, down))
        if follow is not None:
            await self._send(eos_cmd.cue_follow(self.list_num, num, follow))
        if hang is not None:
            await self._send(eos_cmd.cue_hang(self.list_num, num, hang))
        if up_delay is not None:
            # `Intensity Delay` sets ONLY the up delay (arg 4, verified live);
            # a bare whole-cue `Delay` would set both up AND down.
            await self._send(
                eos_cmd.cue_category_delay(self.list_num, num, "intensity", up_delay)
            )
        for cat, secs in (category_times or {}).items():
            await self._send(eos_cmd.cue_category_time(self.list_num, num, cat, secs))
        for cat, secs in (category_delays or {}).items():
            await self._send(eos_cmd.cue_category_delay(self.list_num, num, cat, secs))
        if link is not None:
            await self._send(eos_cmd.cue_link(self.list_num, num, link))
        if loop is not None:
            await self._send(eos_cmd.cue_loop(self.list_num, num, loop))
        if allfade is not None and existing.allfade != allfade:
            await self._send(eos_cmd.cue_allfade_toggle(self.list_num, num))
        if mark is not None and existing.mark != mark:
            await self._send(eos_cmd.cue_mark_toggle(self.list_num, num))
        if scene is not None:
            await self._send(eos_cmd.cue_scene(self.list_num, num, scene))
        if notes is not None:
            await self._send(eos_cmd.cue_notes(self.list_num, num, notes))
        for cue in await self.list_cues():
            if cue.num == num:
                if allfade is not None and cue.allfade != allfade:
                    raise ValueError(
                        f"allfade did not land on cue {num:g}: wanted "
                        f"{allfade}, console reads {cue.allfade}"
                    )
                if mark is not None and cue.mark != mark:
                    raise ValueError(
                        f"mark did not land on cue {num:g}: wanted "
                        f"{mark}, console reads {cue.mark} "
                        f"(flag {cue.mark_flag!r})"
                    )
                return cue
        raise ValueError(
            f"cue {num:g} disappeared from sandbox list {self.list_num} "
            f"during the update"
        )

    # ------------------------------------------------------------------ read

    async def count(self, *, attempts: int = 3, timeout: float = 2.0) -> int:
        """Read how many cues are in the sandbox list.

        An empty list replies with 0, so a *timeout* means the read failed,
        not that the list is empty. We must NOT confuse the two: returning 0
        on a failed read makes next_cue_number pick cue 1 and OVERWRITE an
        existing cue. So we retry, and raise EosQueryTimeoutError if every
        attempt fails rather than reporting a false 0.
        """
        last_exc: Exception | None = None
        for _ in range(max(1, attempts)):
            try:
                msg = await self.client.query(
                    f"/eos/get/cue/{self.list_num}/count",
                    expect=f"/eos/out/get/cue/{self.list_num}/count",
                    timeout=timeout,
                )
            except TimeoutError as exc:  # includes EosQueryTimeoutError
                last_exc = exc
                continue
            params = list(msg.params)
            return int(params[0]) if params else 0
        raise EosQueryTimeoutError(
            f"could not read cue count for list {self.list_num} after "
            f"{attempts} attempts"
        ) from last_exc

    async def list_cues(self) -> list[Cue]:
        """Read the sandbox list's cues (label + times) over OSC.

        Raises EosQueryTimeoutError if fewer cues parse than `count()` reported
        — a partial read must NOT be returned as the full list, or
        next_cue_number would compute too low a number and overwrite an
        existing cue (the same false-data class as the count bug)."""
        n = await self.count()
        if n == 0:
            return []
        messages = []
        prefix = f"/eos/out/get/cue/{self.list_num}/"
        for i in range(n):
            chunks = await self._collect(
                f"/eos/get/cue/{self.list_num}/index",
                i,
                prefix=prefix,
                expected=CUE_CHUNKS_PER_INDEX,
                exclude=f"/eos/out/get/cue/{self.list_num}/count",
            )
            messages.extend(chunks)
        cues = parse_cue_messages(messages)
        if len(cues) < n:
            raise EosQueryTimeoutError(
                f"read only {len(cues)} of {n} cues in list {self.list_num} "
                f"(partial read); refusing to treat it as the full list"
            )
        return cues

    # ------------------------------------------------------------------ fire / clear

    async def fire(self, num: float) -> str:
        """Play a sandbox cue back at its RECORDED timing.

        Uses the `/eos/cue/<list>/<num>/fire` address — verified by live
        measurement to honor the cue's stored fade (1s and 3s cues measured
        correctly). The old `Go_To_Cue <l>/<n> #` path used the console's
        Go-To-Cue Setup time (default 5s) instead, so every preview ignored
        the cue's timing. The fire address produces no command echo to
        verify, so the cue's existence is checked first (a fire aimed at a
        missing cue is a silent no-op) and the link is pinged after.
        """
        if not any(c.num == num for c in await self.list_cues()):
            raise ValueError(
                f"cue {num:g} not found in sandbox list {self.list_num} — "
                f"nothing to fire"
            )
        addr = f"/eos/cue/{self.list_num}/{num:g}/fire"
        await self.client.send(addr)
        await self.client.ping()  # confirm the link was live for the fire
        return addr

    async def clear(self) -> str:
        """Delete every cue in the sandbox list. The delete command carries
        its own `# #` confirm (a separate `#` does not confirm)."""
        cmd = eos_cmd.cue_delete(self.list_num)
        await self.client.newcmd(cmd, verify=True)
        await asyncio.sleep(0.2)
        return cmd

    # ------------------------------------------------------------------ promote

    async def promote(
        self, mapping: dict[float, tuple[int, float]]
    ) -> list[str]:
        """Copy sandbox cues into target lists/numbers.

        `mapping` maps sandbox cue number -> (dest_list, dest_num). This is
        the only path by which AI cues reach the main show, and it requires
        the caller to specify exactly where each goes.
        """
        sent: list[str] = []
        for src_num, (dst_list, dst_num) in mapping.items():
            cmd = eos_cmd.cue_copy_to(self.list_num, src_num, dst_list, dst_num)
            # verify each Copy_To — this is the only path to the real show, so a
            # rejected promote must NOT report success.
            await self.client.newcmd(cmd, verify=True)
            await asyncio.sleep(0.1)
            sent.append(cmd)
        return sent

    # ------------------------------------------------------------------ internals

    async def next_cue_number(self) -> float:
        cues = await self.list_cues()
        if not cues:
            return 1.0
        highest = max(c.num for c in cues)
        return float(int(highest) + 1)

    async def _send(self, cmd: str, pause: float = 0.3) -> None:
        await self.client.newcmd(cmd, verify=True)
        await asyncio.sleep(pause)

    async def _collect(
        self, send_addr: str, index: int, *, prefix: str, expected: int, exclude: str
    ) -> list:
        loop = asyncio.get_running_loop()
        done = loop.create_future()
        collected: list = []

        def handler(msg) -> None:
            if msg.address == exclude:
                return
            collected.append(msg)
            if len(collected) >= expected and not done.done():
                done.set_result(None)

        self.client.on(prefix, handler)
        try:
            await self.client.send(send_addr, index)
            try:
                await asyncio.wait_for(done, timeout=2.0)
            except TimeoutError:
                pass
        finally:
            self.client.off(prefix, handler)
        return collected


__all__ = ["Sandbox"]
