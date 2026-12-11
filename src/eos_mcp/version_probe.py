"""Probe which `/eos/get/*` query families the connected console answers.

The result is a `Capabilities` snapshot that higher-level loaders consult
before issuing a query that might never get a reply. Probing is cheap and
runs once after `connect_console`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .eos_osc import EosClient


PROBE_QUERIES: tuple[tuple[str, str, str], ...] = (
    # (capability flag, send address, expected reply address)
    ("patch_count", "/eos/get/patch/count", "/eos/out/get/patch/count"),
    ("group_count", "/eos/get/group/count", "/eos/out/get/group/count"),
    ("cuelist_count", "/eos/get/cuelist/count", "/eos/out/get/cuelist/count"),
    ("color_palette_count", "/eos/get/cp/count", "/eos/out/get/cp/count"),
    ("focus_palette_count", "/eos/get/fp/count", "/eos/out/get/fp/count"),
    ("intensity_palette_count", "/eos/get/ip/count", "/eos/out/get/ip/count"),
    ("beam_palette_count", "/eos/get/bp/count", "/eos/out/get/bp/count"),
    ("preset_count", "/eos/get/preset/count", "/eos/out/get/preset/count"),
    ("sub_count", "/eos/get/sub/count", "/eos/out/get/sub/count"),
    ("magic_sheet_count", "/eos/get/ms/count", "/eos/out/get/ms/count"),
)


@dataclass
class Capabilities:
    """Boolean flags for each probed query family + raw counts where available."""

    flags: dict[str, bool] = field(default_factory=dict)
    counts: dict[str, int] = field(default_factory=dict)

    @property
    def supported(self) -> list[str]:
        return sorted(k for k, v in self.flags.items() if v)

    @property
    def unsupported(self) -> list[str]:
        return sorted(k for k, v in self.flags.items() if not v)


async def probe(client: EosClient, *, per_query_timeout: float = 1.5) -> Capabilities:
    """Probe each query family. Capabilities for which no reply arrives in
    `per_query_timeout` are marked unsupported.

    The reply for a count query is expected to carry a single integer.
    """
    caps = Capabilities()
    for flag, send_addr, expect_addr in PROBE_QUERIES:
        try:
            msg = await client.query(
                send_addr, expect=expect_addr, timeout=per_query_timeout
            )
        except TimeoutError:
            caps.flags[flag] = False
            continue
        caps.flags[flag] = True
        params = list(msg.params)
        if params:
            try:
                caps.counts[flag] = int(params[0])
            except (TypeError, ValueError):
                pass
    return caps


__all__ = ["Capabilities", "probe", "PROBE_QUERIES"]
