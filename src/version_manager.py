"""Version parsing and comparison used by the update checker."""

import re
from functools import total_ordering

_PRE_RELEASE_RANKS = {
    "a": 0,
    "alpha": 0,
    "b": 1,
    "beta": 1,
    "rc": 2,
    "r": 3,
}
_FINAL_RANK = 4

_VERSION_RE = re.compile(
    r"^(?P<release>\d+(?:\.\d+)*)"
    r"(?:[-_.]?(?P<label>alpha|beta|rc|a|b|r)[-_.]?(?P<number>\d+)?)?$",
    re.IGNORECASE,
)


@total_ordering
class Version:
    """A parsed, comparable version number.

    Supports ``1.2.3``, ``1.2``, ``v1.2.3``, ``1.2.3+build`` and
    pre-release labels such as ``1.2.3-alpha1``, ``1.2.3-beta2`` and
    ``1.2.3-rc1``.  A final release sorts after any pre-release of the
    same numeric version.
    """

    def __init__(self, version):
        self.raw = str(version).strip()
        normalized = self.raw.removeprefix("v").removeprefix("V")
        normalized = normalized.split("+", 1)[0]
        match = _VERSION_RE.match(normalized)
        if match is None:
            raise ValueError(f"Invalid version: {version!r}")

        self.release = tuple(int(part) for part in match.group("release").split("."))
        self.parts = self.release + (0,) * max(0, 3 - len(self.release))
        self.pre_label = (match.group("label") or "").lower() or None
        self.pre_number = int(match.group("number") or 0)

    def _release_key(self):
        parts = list(self.release)
        while len(parts) > 1 and parts[-1] == 0:
            parts.pop()
        return tuple(parts)

    def _key(self):
        if self.pre_label is None:
            return self._release_key(), _FINAL_RANK, 0
        return (
            self._release_key(),
            _PRE_RELEASE_RANKS[self.pre_label],
            self.pre_number,
        )

    def __iter__(self):
        return iter(self.parts)

    def __eq__(self, other):
        if not isinstance(other, Version):
            return NotImplemented
        return self._key() == other._key()

    def __lt__(self, other):
        if not isinstance(other, Version):
            return NotImplemented
        return self._key() < other._key()

    def __repr__(self):
        return f"Version({self.raw!r})"
