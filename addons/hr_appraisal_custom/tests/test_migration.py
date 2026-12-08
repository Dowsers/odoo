# -*- coding: utf-8 -*-
from odoo.modules.module import load_script
from odoo.tests import TransactionCase, tagged

SCRIPT = 'hr_appraisal_custom/migrations/19.0.1.1.0/pre-keep-legacy-fields.py'


@tagged('post_install', '-at_install')
class TestKeepLegacyFields(TransactionCase):
    """The pre-migration script keeps an upgrade from deleting the description of the fields and
    selection values that only the database still knows: it flags their XML ids ``noupdate``."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.script = load_script(SCRIPT, 'pre_keep_legacy_fields')

    def test_legacy_xmlids_are_flagged_noupdate(self):
        IrModelData = self.env['ir.model.data']
        # the state of a database that went through the earlier version of the module: XML ids of
        # the module, not flagged noupdate, for a field and a selection value that the code does
        # not declare (what they point to does not matter to the script)
        current_field = self.env.ref('hr_appraisal_custom.field_hr_employee__appraisal_frequency')
        current_value = self.env.ref('hr_appraisal_custom.selection__hr_employee__appraisal_frequency__annually')
        targets = {
            'field_hr_employee__last_appraisal_id': current_field,
            'selection__hr_employee__appraisal_frequency__annual': current_value,
        }
        legacy = IrModelData.search([('module', '=', 'hr_appraisal_custom'), ('name', 'in', list(targets))])
        legacy |= IrModelData.create([
            {'module': 'hr_appraisal_custom', 'name': name, 'model': record._name, 'res_id': record.id}
            for name, record in targets.items()
            if name not in legacy.mapped('name')
        ])
        legacy.noupdate = False
        declared = IrModelData.search([
            ('module', '=', 'hr_appraisal_custom'),
            ('name', 'in', ('field_hr_employee__appraisal_frequency',
                            'selection__hr_employee__appraisal_frequency__annually')),
        ])
        self.assertEqual(len(legacy), 2)
        self.assertEqual(len(declared), 2)
        IrModelData.flush_model()

        self.script.migrate(self.env.cr, '19.0.1.0.0')
        IrModelData.invalidate_model()

        self.assertTrue(all(legacy.mapped('noupdate')), "an upgrade must keep the legacy XML ids")
        self.assertFalse(any(declared.mapped('noupdate')), "the XML ids of declared fields must not change")

    def test_listed_fields_and_values_are_not_declared(self):
        """A field or a selection value that the code declares again must leave the lists of the
        script: flagged noupdate, its description would no longer follow the code."""
        listed = self.script.LEGACY_FIELDS + self.script.LEGACY_SELECTION_VALUES
        self.assertEqual(len(set(listed)), len(listed))

        for xmlid in self.script.LEGACY_FIELDS:
            model, field_name = xmlid.removeprefix('field_').split('__')
            with self.subTest(xmlid=xmlid):
                self.assertNotIn(field_name, self.env[model.replace('_', '.')]._fields)

        for xmlid in self.script.LEGACY_SELECTION_VALUES:
            model, field_name, value = xmlid.removeprefix('selection__').split('__')
            field = self.env[model.replace('_', '.')]._fields[field_name]
            declared_values = [key for key, _label in field.selection] if field.type == 'selection' else []
            with self.subTest(xmlid=xmlid):
                self.assertNotIn(value, declared_values)
