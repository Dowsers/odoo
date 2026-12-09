# -*- coding: utf-8 -*-
import os
import sys

from odoo.tests import BaseCase, tagged


@tagged('post_install', '-at_install')
class TestSuiteImports(BaseCase):

    def test_every_test_file_is_imported(self):
        """The test loader only runs the test modules that ``tests/__init__.py`` imports: a test
        file left out of it is silently skipped."""
        package = sys.modules[__package__]
        test_files = sorted(
            name[:-3] for name in os.listdir(os.path.dirname(__file__))
            if name.startswith('test_') and name.endswith('.py')
        )
        missing = [name for name in test_files if not hasattr(package, name)]
        self.assertFalse(missing, "test files not imported by tests/__init__.py: %s" % ', '.join(missing))
