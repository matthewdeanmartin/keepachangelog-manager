# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.

"""JSON as UTF-8 bytes, on the standard library.

This used to prefer ``orjson``, which was dropped in December 2026: its published
memory-safety and data-forgery flaws have no fixed release.
"""

import json
from typing import Any

# Passed as ``option`` to pretty-print with two spaces.
OPT_INDENT_2 = 1


def dumps(obj: Any, option: int = 0) -> bytes:
    """Serialize ``obj`` to UTF-8 JSON."""
    indent = 2 if option & OPT_INDENT_2 else None
    return json.dumps(obj, indent=indent, ensure_ascii=False).encode("utf-8")


def loads(data: str | bytes) -> Any:
    """Deserialize JSON text or UTF-8 bytes."""
    return json.loads(data)


__all__ = ["OPT_INDENT_2", "dumps", "loads"]
