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


OBSOLETE_SCRIPT = 'hr_appraisal_custom/migrations/19.0.1.2.1/pre-remove-obsolete-choices.py'
REWORDED_SCRIPT = 'hr_appraisal_custom/migrations/19.0.1.3.0/pre-forget-reworded-help.py'
MIGRATION_LOGGER = 'odoo.addons.hr_appraisal_custom.migrations'


@tagged('post_install', '-at_install')
class TestRemoveObsoleteChoices(TransactionCase):
    """For a user with a language, Odoo builds a selection list from the choices described in the
    database, not from the code: a choice that the code no longer declares is still offered as long
    as the database describes it, and it is refused when the record is saved. The script removes
    the choices that the earlier versions kept, once no record holds them."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.script = load_script(OBSOLETE_SCRIPT, 'pre_remove_obsolete_choices')
        cls.env['res.lang']._activate_lang('fr_FR')

    def describe(self, xmlid):
        """Describe a choice the way the earlier versions left it: a choice that the code does not
        declare, under an XML id of the module flagged noupdate."""
        model, field_name, value = xmlid.removeprefix('selection__').split('__')
        field = self.env['ir.model.fields']._get(model.replace('_', '.'), field_name)
        self.env.cr.execute(
            """
            INSERT INTO ir_model_fields_selection (field_id, value, name, sequence)
                 VALUES (%s, %s, jsonb_build_object('en_US', %s::text), 100)
              RETURNING id
            """,
            [field.id, value, 'Former choice %s' % value],
        )
        choice = self.env['ir.model.fields.selection'].browse(self.env.cr.fetchone()[0])
        self.env['ir.model.data'].create({
            'module': 'hr_appraisal_custom',
            'name': xmlid,
            'model': choice._name,
            'res_id': choice.id,
            'noupdate': True,
        })
        return choice

    def migrate(self):
        self.env.flush_all()
        self.script.migrate(self.env.cr, '19.0.1.2.0')
        self.env.invalidate_all()
        self.forget_described_choices()

    def forget_described_choices(self):
        # Odoo caches the choices it reads from the database; an upgrade ends with a new registry
        self.registry.clear_cache('stable')

    def offered(self, model, field_name):
        """The choices that a French-speaking user gets in the list of the field."""
        description = self.env[model].with_context(lang='fr_FR').fields_get([field_name])[field_name]
        return [value for value, _label in description['selection']]

    def declared(self, model, field_name):
        return [value for value, _label in self.env[model]._fields[field_name].selection]

    def test_lists_offer_the_declared_choices_only(self):
        lists = (
            ('hr.appraisal.competency', 'mastery_level'),
            ('hr.appraisal.goal', 'state'),
            ('hr.employee', 'appraisal_frequency'),
        )
        choices = self.env['ir.model.fields.selection']
        for xmlid in self.script.OBSOLETE_CHOICES:
            choices |= self.describe(xmlid)
        self.forget_described_choices()
        for model, field_name in lists:
            with self.subTest(before=True, model=model, field=field_name):
                self.assertGreater(len(self.offered(model, field_name)), len(self.declared(model, field_name)),
                                   "the former choices must be offered before the script runs")

        self.migrate()

        for model, field_name in lists:
            with self.subTest(model=model, field=field_name):
                self.assertEqual(self.offered(model, field_name), self.declared(model, field_name))
        self.assertFalse(choices.exists(), "the database must no longer describe the former choices")
        self.assertFalse(self.env['ir.model.data'].search([
            ('module', '=', 'hr_appraisal_custom'),
            ('name', 'in', self.script.OBSOLETE_CHOICES),
        ]))

    def test_records_get_the_choice_that_replaced_theirs(self):
        employees = self.env['hr.employee'].create([{'name': 'Yearly Employee'}, {'name': 'Twice A Year Employee'}])
        appraisal = self.env['hr.appraisal.custom'].create({
            'employee_id': employees[0].id,
            'key_competency_ids': [(0, 0, {'name': 'Competency'})],
            'goal_ids': [(0, 0, {'name': 'Goal %s' % index}) for index in range(2)],
        })
        competency = appraisal.key_competency_ids
        goals = appraisal.goal_ids.sorted('id')
        self.env.flush_all()
        # the former choices are no longer accepted by the fields: written the way the earlier versions left them
        former = (
            ('hr_employee', 'appraisal_frequency', 'annual', employees[0]),
            ('hr_employee', 'appraisal_frequency', 'biannual', employees[1]),
            ('hr_appraisal_competency', 'mastery_level', 'not_relevant', competency),
            ('hr_appraisal_goal', 'state', 'draft', goals[0]),
            ('hr_appraisal_goal', 'state', 'done', goals[1]),
        )
        for table, column, value, record in former:
            self.env.cr.execute('UPDATE "%s" SET "%s" = %%s WHERE id = %%s' % (table, column), [value, record.id])

        self.migrate()

        self.assertEqual(employees.mapped('appraisal_frequency'), ['annually', 'semi_annually'])
        self.assertEqual(competency.mastery_level, 'not_applicable')
        self.assertEqual(goals.mapped('state'), ['not_started', 'achieved'])

    def test_choice_that_a_record_still_holds_is_kept(self):
        """A cancelled goal has no equivalent among the current states: its former state stays
        described, or the record would hold a value that nothing describes."""
        xmlid = 'selection__hr_appraisal_goal__state__cancelled'
        employee = self.env['hr.employee'].create({'name': 'Cancelled Goal Employee'})
        goal = self.env['hr.appraisal.custom'].create({
            'employee_id': employee.id,
            'goal_ids': [(0, 0, {'name': 'Cancelled goal'})],
        }).goal_ids
        self.env.flush_all()
        self.env.cr.execute("UPDATE hr_appraisal_goal SET state = 'cancelled' WHERE id = %s", [goal.id])
        kept = self.describe(xmlid)
        removed = self.describe('selection__hr_appraisal_goal__state__draft')

        with self.assertLogs(MIGRATION_LOGGER, 'WARNING') as logs:
            self.migrate()

        self.assertTrue(kept.exists())
        self.assertTrue(self.env['ir.model.data'].search([
            ('module', '=', 'hr_appraisal_custom'), ('name', '=', xmlid),
        ]).noupdate, "a choice that is kept must stay protected from the upgrade")
        self.assertFalse(removed.exists())
        self.assertEqual(len(logs.output), 1)
        self.assertIn(xmlid, logs.output[0])

    def test_listed_choices_are_not_declared(self):
        """A choice that the code declares must not be listed: the script would remove it."""
        self.assertEqual(len(set(self.script.OBSOLETE_CHOICES)), len(self.script.OBSOLETE_CHOICES))
        for xmlid in self.script.OBSOLETE_CHOICES:
            model, field_name, value = xmlid.removeprefix('selection__').split('__')
            field = self.env[model.replace('_', '.')]._fields[field_name]
            declared = [key for key, _label in field.selection] if field.type == 'selection' else []
            with self.subTest(xmlid=xmlid):
                self.assertNotIn(value, declared)

    def test_replacing_choices_are_declared(self):
        for (table, column), replacements in self.script.REPLACED_BY.items():
            model = next(model for model in self.env.values() if model._table == table and not model._abstract)
            declared = self.declared(model._name, column)
            for former, current in replacements.items():
                with self.subTest(table=table, column=column, former=former):
                    self.assertNotIn(former, declared)
                    self.assertIn(current, declared)
                    self.assertIn('selection__%s__%s__%s' % (table, column, former), self.script.OBSOLETE_CHOICES)


@tagged('post_install', '-at_install')
class TestForgetRewordedHelp(TransactionCase):
    """An upgrade keeps the translation that the database already has for the help of a field, even
    when the module rewords this help: the French text would go on describing the former behaviour.
    The pre-migration script removes the translations of the help texts that version 19.0.1.3.0
    rewords, and the upgrade then loads the new ones."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.script = load_script(REWORDED_SCRIPT, 'pre_forget_reworded_help')
        cls.env['res.lang']._activate_lang('fr_FR')
        cls.module = cls.env.ref('base.module_hr_appraisal_custom')
        cls.module._update_translations('fr_FR')

    def help_of(self, model, field_name, lang):
        field = self.env['ir.model.fields']._get(model, field_name)
        field.invalidate_recordset(['help'])
        return field.with_context(lang=lang).help

    def test_reworded_help_gets_its_new_translation(self):
        self.assertTrue(self.script.REWORDED_HELP)
        for model, field_name in self.script.REWORDED_HELP:
            with self.subTest(model=model, field=field_name):
                shipped = self.help_of(model, field_name, 'fr_FR')
                self.assertNotEqual(shipped, self.help_of(model, field_name, 'en_US'),
                                    "the module must ship a French translation of this help")
                # the state of a database that the previous version translated
                self.env.cr.execute(
                    "UPDATE ir_model_fields SET help = help || jsonb_build_object('fr_FR', %s::text) "
                    "WHERE model = %s AND name = %s",
                    ['Aide de la version précédente', model, field_name],
                )
                self.module._update_translations('fr_FR')
                self.assertEqual(self.help_of(model, field_name, 'fr_FR'), 'Aide de la version précédente',
                                 "an upgrade alone keeps the translation of the database")

                self.script.migrate(self.env.cr, '19.0.1.2.1')
                self.module._update_translations('fr_FR')

                self.assertEqual(self.help_of(model, field_name, 'fr_FR'), shipped)
