"""Run the temporary backup relay with single-use four-digit enrollment."""
from __future__ import annotations

import secrets

from . import live_server


class NumericPairSlot(live_server.DeviceSlot):
    """Accept at most five guesses for the currently issued numeric code."""

    def issue_code(self) -> str:
        code = f"{secrets.randbelow(10_000):04d}"
        self._pair = (code, self._clock() + live_server.PAIR_SECONDS)
        self._remaining_attempts = 5
        return code

    def connect(
        self,
        code: str,
        name: str,
        folders: tuple[str, ...] = (),
        *,
        verified_key: bool = False,
        bridge_id: str = "",
        takeover_handle: str = "",
    ) -> str:
        try:
            return super().connect(
                code, name, folders, verified_key=verified_key,
                bridge_id=bridge_id, takeover_handle=takeover_handle,
            )
        except live_server.LiveError as error:
            if (
                error.status == 401 and self._pair is not None
                and len(code) == 4 and code.isascii() and code.isdecimal()
            ):
                self._remaining_attempts -= 1
                if self._remaining_attempts <= 0:
                    self._pair = None
            raise


def main() -> int:
    # This standalone process selects the backup pairing policy before startup.
    live_server.DeviceSlot = NumericPairSlot
    return live_server.main()


if __name__ == "__main__":
    raise SystemExit(main())
