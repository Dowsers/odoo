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


FOLLOW_SCRIPT = 'hr_appraisal_custom/migrations/19.0.1.2.0/pre-follow-redeclared-values.py'
TRANSLATE_SCRIPT = 'hr_appraisal_custom/migrations/19.0.1.2.0/post-translate-stock-criteria.py'
REPLACED_SCRIPT = 'hr_appraisal_custom/migrations/19.0.1.2.0/pre-keep-replaced-levels.py'


@tagged('post_install', '-at_install')
class TestFollowRedeclaredValues(TransactionCase):
    """Selection values that the code declares again must follow the code again: the script takes
    back the ``noupdate`` flag that the 19.0.1.1.0 script put on their XML ids."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.script = load_script(FOLLOW_SCRIPT, 'pre_follow_redeclared_values')
        cls.keep_script = load_script(SCRIPT, 'pre_keep_legacy_fields')

    def test_redeclared_values_are_no_longer_flagged_noupdate(self):
        IrModelData = self.env['ir.model.data']
        redeclared = IrModelData.search([
            ('module', '=', 'hr_appraisal_custom'),
            ('model', '=', 'ir.model.fields.selection'),
            ('name', 'in', self.script.REDECLARED_SELECTION_VALUES),
        ])
        self.assertEqual(sorted(redeclared.mapped('name')), sorted(self.script.REDECLARED_SELECTION_VALUES),
                         "every listed value must be declared by the code")
        still_legacy = IrModelData.create({
            'module': 'hr_appraisal_custom',
            'name': 'selection__hr_employee__appraisal_frequency__annual',
            'model': 'ir.model.fields.selection',
            'res_id': redeclared[0].res_id,
        })
        (redeclared | still_legacy).noupdate = True
        IrModelData.flush_model()

        self.script.migrate(self.env.cr, '19.0.1.1.0')
        IrModelData.invalidate_model()

        self.assertFalse(any(redeclared.mapped('noupdate')), "the labels of these values must follow the code")
        self.assertTrue(still_legacy.noupdate, "a value the code does not declare must stay protected")

    def test_no_value_is_both_kept_as_legacy_and_redeclared(self):
        both = set(self.keep_script.LEGACY_SELECTION_VALUES) & set(self.script.REDECLARED_SELECTION_VALUES)
        self.assertFalse(both)


@tagged('post_install', '-at_install')
class TestKeepReplacedLevels(TransactionCase):
    """This version replaces the four mastery levels '1' to '4' with the levels of the appraisal
    form. The script keeps an upgrade from deleting the description of the former levels, and gives
    the competencies evaluated on the former scale the closest level of the new one."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.script = load_script(REPLACED_SCRIPT, 'pre_keep_replaced_levels')

    def test_former_levels_are_flagged_noupdate(self):
        IrModelData = self.env['ir.model.data']
        # the state of a database that went through the earlier version: XML ids of the module, not
        # flagged noupdate, for the former levels (what they point to does not matter to the script)
        current = self.env.ref('hr_appraisal_custom.selection__hr_appraisal_competency__mastery_level__expert')
        declared = IrModelData.search([
            ('module', '=', 'hr_appraisal_custom'),
            ('name', '=', 'selection__hr_appraisal_competency__mastery_level__expert'),
        ])
        former = IrModelData.create([
            {'module': 'hr_appraisal_custom', 'name': name, 'model': current._name, 'res_id': current.id}
            for name in self.script.REPLACED_SELECTION_VALUES
        ])
        self.assertEqual(len(former), 4)
        self.assertFalse(any(former.mapped('noupdate')))
        IrModelData.flush_model()

        self.script.migrate(self.env.cr, '19.0.1.1.0')
        IrModelData.invalidate_model()

        self.assertTrue(all(former.mapped('noupdate')), "an upgrade must keep the former levels")
        self.assertFalse(declared.noupdate, "the label of a declared level must follow the code")

    def test_former_levels_are_not_declared(self):
        declared = [key for key, _label in self.env['hr.appraisal.competency']._fields['mastery_level'].selection]
        for xmlid in self.script.REPLACED_SELECTION_VALUES:
            with self.subTest(xmlid=xmlid):
                self.assertNotIn(xmlid.rsplit('__', 1)[1], declared)

    def test_competencies_get_the_closest_level(self):
        employee = self.env['hr.employee'].create({'name': 'Former Levels Employee'})
        appraisal = self.env['hr.appraisal.custom'].create({
            'employee_id': employee.id,
            'key_competency_ids': [(0, 0, {'sequence': index, 'name': 'Competency %s' % index})
                                   for index in range(1, 6)],
        })
        competencies = appraisal.key_competency_ids.sorted('sequence')
        competencies[4].mastery_level = 'not_applicable'
        self.env.flush_all()
        # the former levels are no longer accepted by the field: written the way the earlier version left them
        for competency, former in zip(competencies[:4], ('1', '2', '3', '4')):
            self.env.cr.execute("UPDATE hr_appraisal_competency SET mastery_level = %s WHERE id = %s",
                                [former, competency.id])

        self.script.migrate(self.env.cr, '19.0.1.1.0')
        self.env.invalidate_all()

        self.assertEqual(competencies.mapped('mastery_level'),
                         ['in_progress', 'acquired', 'acquired', 'expert', 'not_applicable'])


@tagged('post_install', '-at_install')
class TestTranslateStockCriteria(TransactionCase):
    """The criteria of the default template, and their copies on the appraisals, were created in
    English. Where French is installed, the script gives them their French name; what was renamed
    or added by hand is left as it is."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.script = load_script(TRANSLATE_SCRIPT, 'post_translate_stock_criteria')
        cls.template = cls.env.ref('hr_appraisal_custom.appraisal_template_default')
        employee = cls.env['hr.employee'].create({'name': 'Stock Criteria Employee'})
        cls.appraisal = cls.env['hr.appraisal.custom'].create({
            'employee_id': employee.id,
            'criteria_ids': [
                (0, 0, {'sequence': 1, 'name': 'Job Knowledge', 'category': 'performance',
                        'description': 'Understanding of job duties, responsibilities, and required skills'}),
                (0, 0, {'sequence': 2, 'name': 'Attendance & Punctuality', 'category': 'behavior'}),
                (0, 0, {'sequence': 3, 'name': 'Job Knowledge of the team', 'category': 'Team',
                        'description': 'Added by hand'}),
            ],
        })

    def migrate(self):
        self.env.flush_all()
        self.script.migrate(self.env.cr, '19.0.1.1.0')
        self.env.invalidate_all()

    def test_stock_criteria_are_translated_where_french_is_installed(self):
        self.env['res.lang']._activate_lang('fr_FR')
        self.migrate()

        self.assertEqual(self.appraisal.criteria_ids.mapped('name'),
                         ['Connaissance du poste', 'Assiduité et ponctualité', 'Job Knowledge of the team'])
        self.assertEqual(self.appraisal.criteria_ids[0].description,
                         'Compréhension des missions, des responsabilités et des compétences requises pour le poste')
        self.assertEqual(self.appraisal.criteria_ids[2].description, 'Added by hand')
        self.assertEqual(self.appraisal.criteria_ids.mapped('category'), ['Performance', 'Comportement', 'Team'])
        self.assertEqual(set(self.template.criteria_ids.mapped('category')),
                         {'Performance', 'Compétences', 'Comportement'})
        self.assertEqual(self.template.name, 'Évaluation standard de la performance')
        self.assertEqual(self.template.criteria_ids.mapped('name'), [
            'Connaissance du poste',
            'Qualité du travail',
            'Productivité',
            'Communication',
            'Résolution de problèmes',
            'Travail en équipe',
            "Esprit d'initiative",
            'Assiduité et ponctualité',
        ])

    def test_nothing_changes_where_french_is_not_installed(self):
        french = self.env['res.lang'].with_context(active_test=False).search([('code', '=', 'fr_FR')])
        if french.active:
            self.skipTest("French is installed in this database")
        self.migrate()

        self.assertEqual(self.appraisal.criteria_ids.mapped('name'),
                         ['Job Knowledge', 'Attendance & Punctuality', 'Job Knowledge of the team'])
        self.assertEqual(self.template.name, 'Standard Performance Review')
        self.assertEqual(self.appraisal.criteria_ids.mapped('category'), ['performance', 'behavior', 'Team'])
