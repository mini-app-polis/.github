import os
import sys
import unittest

here = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(here, "..", "..", "scripts"))

from check_catalog import check  # noqa: E402


class CatalogTest(unittest.TestCase):
    def test_the_catalog_passes_its_own_checks(self) -> None:
        self.assertEqual(check(os.path.join(here, "..", "..", "catalog", "rules.yaml")), [])


if __name__ == "__main__":
    unittest.main()
