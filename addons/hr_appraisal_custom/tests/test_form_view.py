# -*- coding: utf-8 -*-
from lxml import etree

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestAppraisalFormView(TransactionCase):

    def test_form_uses_chatter_tag(self):
        """The legacy <div class="oe_chatter"> is no longer turned into the
        chatter: its fields are rendered as plain lists that squeeze the form
        sheet on wide screens. The appraisal form must declare <chatter/>."""
        view = self.env.ref('hr_appraisal_custom.hr_appraisal_custom_view_form')
        arch = etree.fromstring(view.arch)

        self.assertFalse(
            arch.xpath("//*[contains(concat(' ', normalize-space(@class), ' '), ' oe_chatter ')]"),
            "legacy oe_chatter container found in the appraisal form",
        )
        self.assertEqual(
            len(arch.xpath('/form/chatter')), 1,
            "the appraisal form must contain exactly one <chatter/> after the sheet",
        )
