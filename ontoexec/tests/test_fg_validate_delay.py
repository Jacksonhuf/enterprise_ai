"""optional_validate_delay honors DE_FG_VALIDATE_DELAY_MS."""
from __future__ import annotations

import os
import unittest
import unittest.mock
from unittest.mock import patch

from app.fg_support import optional_validate_delay


class ValidateDelayTests(unittest.TestCase):
    def test_optional_validate_delay_calls_sleep(self):
        seen = []

        def fake_sleep(seconds):
            seen.append(seconds)

        with unittest.mock.patch.dict(os.environ, {"DE_FG_VALIDATE_DELAY_MS": "250"}, clear=False):
            with patch("time.sleep", side_effect=fake_sleep):
                optional_validate_delay()
        self.assertEqual(seen, [0.25])


if __name__ == "__main__":
    unittest.main()