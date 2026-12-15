from unittest import TestCase

import tuf
from packaging.version import Version


class PackageTests(TestCase):
    def test_tuf_version(self):
        # quick & dirty regression test for issue 44
        self.assertGreaterEqual(Version(tuf.__version__), Version('2'))
