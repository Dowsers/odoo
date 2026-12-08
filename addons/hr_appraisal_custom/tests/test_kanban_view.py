# -*- coding: utf-8 -*-
from lxml import etree

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestAppraisalKanbanView(TransactionCase):

    def test_kanban_declares_card_template(self):
        """The web client no longer reads the legacy "kanban-box" template: it
        refuses to open a kanban view that has no "card" template ("Missing
        'card' template."). The server stores such a view without complaint,
        so only a check on the arch catches it before a user opens the view."""
        view = self.env.ref('hr_appraisal_custom.hr_appraisal_custom_view_kanban')
        arch = etree.fromstring(view.arch)

        self.assertFalse(
            arch.xpath("/kanban/templates/t[@t-name='kanban-box']"),
            "legacy kanban-box template found in the appraisal kanban view",
        )
        self.assertEqual(
            len(arch.xpath("/kanban/templates/t[@t-name='card']")), 1,
            "the appraisal kanban view must declare exactly one 'card' template",
        )
