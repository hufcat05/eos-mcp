"""stdio transport entry point.

Used by Claude Code (local). Invoked via the console script
`eos-mcp-stdio` defined in pyproject.toml.
"""

from __future__ import annotations

import logging

from ..mcp_server import autoload_area_map, create_app


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = create_app()
    autoload_area_map()  # load default/configured area map so area queries work
    app.run("stdio")


if __name__ == "__main__":
    main()
