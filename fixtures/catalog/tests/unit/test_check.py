import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "scripts"))

from check_catalog import check  # noqa: E402


class CheckTest(unittest.TestCase):
    def test_a_repeated_id_is_found(self) -> None:
        with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as f:
            f.write("rules:\n  - id: A\n  - id: A\n")
        self.assertEqual(check(f.name), ["A repeats"])


if __name__ == "__main__":
    unittest.main()
