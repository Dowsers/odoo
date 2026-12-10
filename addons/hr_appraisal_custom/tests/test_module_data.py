# -*- coding: utf-8 -*-
from odoo import fields
from odoo.tests import TransactionCase, tagged

# The records the production database holds under an XML id of this module (models, fields and
# their selection values excepted: those follow the Python code). The data files must keep
# declaring every one of them: at the end of an upgrade, Odoo deletes the records of a module
# whose XML id is no longer provided by its files.
DECLARED_RECORDS = {
    'res.groups': [
        'group_hr_appraisal_user',
        'group_hr_appraisal_manager',
    ],
    'ir.rule': [
        'hr_appraisal_rule_global',
        'hr_appraisal_rule_hr_manager',
        'hr_appraisal_rule_appraisal_manager',
        'hr_appraisal_objective_rule_global',
        'hr_appraisal_objective_rule_hr_manager',
        'hr_appraisal_competency_rule_global',
        'hr_appraisal_competency_rule_hr_manager',
        'hr_appraisal_criteria_line_rule_global',
        'hr_appraisal_criteria_line_rule_hr_manager',
        'hr_appraisal_goal_rule_global',
        'hr_appraisal_goal_rule_hr_manager',
        'hr_appraisal_template_rule_read',
        'hr_appraisal_template_rule_manager',
        'hr_appraisal_template_criteria_rule_read',
        'hr_appraisal_template_criteria_rule_manager',
    ],
    'ir.model.access': [
        'access_hr_appraisal_custom_user',
        'access_hr_appraisal_custom_hr_user',
        'access_hr_appraisal_custom_manager',
        'access_hr_appraisal_custom_hr_manager',
        'access_hr_appraisal_template_user',
        'access_hr_appraisal_template_manager',
        'access_hr_appraisal_template_hr_manager',
        'access_hr_appraisal_template_criteria_user',
        'access_hr_appraisal_template_criteria_manager',
        'access_hr_appraisal_template_criteria_hr_manager',
        'access_hr_appraisal_criteria_line_user',
        'access_hr_appraisal_criteria_line_hr_user',
        'access_hr_appraisal_goal_user',
        'access_hr_appraisal_goal_hr_user',
        'access_hr_appraisal_objective_user',
        'access_hr_appraisal_objective_hr_user',
        'access_hr_appraisal_objective_manager',
        'access_hr_appraisal_objective_hr_manager',
        'access_hr_appraisal_competency_user',
        'access_hr_appraisal_competency_hr_user',
        'access_hr_appraisal_competency_manager',
        'access_hr_appraisal_competency_hr_manager',
        'access_hr_appraisal_request_wizard_user',
        'access_hr_appraisal_request_wizard_hr_user',
    ],
    'ir.ui.menu': [
        'menu_hr_appraisal_root',
        'menu_hr_appraisal_my',
        'menu_hr_appraisal_team',
        'menu_hr_appraisal_all',
        'menu_hr_appraisal_configuration',
        'menu_hr_appraisal_templates',
    ],
    'ir.actions.act_window': [
        'hr_appraisal_custom_action',
        'hr_appraisal_custom_action_my',
        'hr_appraisal_custom_action_team',
        'hr_appraisal_custom_team_action',
        'hr_appraisal_template_action',
        'action_hr_appraisal_from_employee',
        'hr_appraisal_request_wizard_action',
        'hr_employee_request_appraisal_action',
    ],
    'ir.ui.view': [
        'hr_appraisal_custom_view_list',
        'hr_appraisal_custom_view_tree',
        'hr_appraisal_custom_view_form',
        'hr_appraisal_custom_view_search',
        'hr_appraisal_custom_view_kanban',
        'hr_appraisal_custom_view_calendar',
        'hr_appraisal_objective_view_form',
        'hr_appraisal_competency_view_form',
        'hr_appraisal_template_view_list',
        'hr_appraisal_template_view_tree',
        'hr_appraisal_template_view_form',
        'hr_appraisal_template_view_search',
        'hr_employee_view_form_inherit_appraisal',
        'hr_employee_view_list_inherit_appraisal',
        'hr_employee_view_form_inherit',
        'hr_appraisal_request_wizard_view_form',
    ],
    'ir.cron': [
        'ir_cron_schedule_appraisals',
    ],
    'ir.actions.server': [
        # created with the scheduled action, which delegates to it
        'ir_cron_schedule_appraisals_ir_actions_server',
    ],
    'mail.template': [
        'email_template_appraisal_start',
        'email_template_appraisal_manager_review',
        'email_template_appraisal_complete',
    ],
    'hr.appraisal.template': [
        'appraisal_template_default',
    ],
    'hr.appraisal.template.criteria': [
        'appraisal_criteria_job_knowledge',
        'appraisal_criteria_quality_work',
        'appraisal_criteria_productivity',
        'appraisal_criteria_communication',
        'appraisal_criteria_problem_solving',
        'appraisal_criteria_teamwork',
        'appraisal_criteria_initiative',
        'appraisal_criteria_attendance',
    ],
}


@tagged('post_install', '-at_install')
class TestAppraisalModuleData(TransactionCase):

    def ref(self, name):
        return self.env.ref('hr_appraisal_custom.' + name)

    def test_production_records_are_declared(self):
        for model, names in DECLARED_RECORDS.items():
            for name in names:
                with self.subTest(xmlid=name):
                    record = self.env.ref('hr_appraisal_custom.' + name, raise_if_not_found=False)
                    self.assertTrue(record, "no record for this XML id: an upgrade would delete it in production")
                    self.assertEqual(record._name, model)

    def test_menus(self):
        root = self.ref('menu_hr_appraisal_root')
        configuration = self.ref('menu_hr_appraisal_configuration')
        appraisals = self.ref('hr_appraisal_custom_action')
        my_appraisals = self.ref('hr_appraisal_custom_action_my')
        hr_user = self.env.ref('hr.group_hr_user')
        hr_manager = self.env.ref('hr.group_hr_manager')
        appraisal_manager = self.ref('group_hr_appraisal_manager')
        no_group = self.env['res.groups']

        self.assertFalse(root.parent_id, "the appraisals have their own application menu")
        for name, parent, action, groups in (
            ('menu_hr_appraisal_my', root, my_appraisals, no_group),
            ('menu_hr_appraisal_team', root, self.ref('hr_appraisal_custom_team_action'), hr_user),
            ('menu_hr_appraisal_all', root, appraisals, hr_manager | appraisal_manager),
            ('menu_hr_appraisal_configuration', root, None, hr_manager),
            ('menu_hr_appraisal_templates', configuration, self.ref('hr_appraisal_template_action'), no_group),
        ):
            menu = self.ref(name)
            with self.subTest(menu=name):
                self.assertTrue(menu.active)
                self.assertEqual(menu.parent_id, parent)
                self.assertEqual(menu.action or None, action)
                self.assertEqual(menu.group_ids, groups)

    def test_scheduled_action(self):
        cron = self.ref('ir_cron_schedule_appraisals')

        self.assertEqual(cron.model_id.model, 'hr.employee')
        self.assertEqual(cron.state, 'code')
        self.assertEqual(cron.code, 'model._cron_schedule_appraisals()')
        self.assertEqual((cron.interval_number, cron.interval_type), (1, 'days'))
        self.assertEqual(cron.user_id, self.env.ref('base.user_root'))

    def test_scheduled_action_creates_due_appraisals(self):
        today = fields.Date.today()
        due = self.env['hr.employee'].create({'name': 'Due', 'next_appraisal_date': today})
        not_due = self.env['hr.employee'].create({'name': 'Not due'})

        # the code of the scheduled action, run in this transaction
        self.ref('ir_cron_schedule_appraisals').ir_actions_server_id.run()

        appraisal = self.env['hr.appraisal.custom'].search([('employee_id', '=', due.id)])
        self.assertEqual(len(appraisal), 1)
        self.assertEqual(appraisal.state, 'draft')
        self.assertGreater(due.next_appraisal_date, today)
        self.assertFalse(self.env['hr.appraisal.custom'].search([('employee_id', '=', not_due.id)]))

    def test_rules_of_appraisals(self):
        """Every employee reads the appraisals they are named on; the members of the two manager
        groups read all of them. The rules that restrict an appraisal and its lines are attached to
        the employees' group, not global: Odoo applies a global rule to every user, the members of
        the manager groups included, and adds the rules of the user's groups to it with OR, which
        cannot widen what a global rule allows."""
        employees = self.env.ref('base.group_user')
        hr_managers = self.env.ref('hr.group_hr_manager')
        appraisal_managers = self.ref('group_hr_appraisal_manager')
        models = (
            'hr.appraisal.custom',
            'hr.appraisal.criteria.line',
            'hr.appraisal.goal',
            'hr.appraisal.objective',
            'hr.appraisal.competency',
            'hr.appraisal.training.need',
        )

        self.assertFalse(
            self.env['ir.rule'].search([('model_id.model', 'in', models), ('global', '=', True)]),
            "a global rule on an appraisal or its lines would also restrict the manager groups",
        )
        for name in (
            'hr_appraisal_rule_global',
            'hr_appraisal_criteria_line_rule_global',
            'hr_appraisal_goal_rule_global',
            'hr_appraisal_objective_rule_global',
            'hr_appraisal_competency_rule_global',
            'hr_appraisal_training_need_rule_global',
        ):
            rule = self.ref(name)
            with self.subTest(rule=name):
                self.assertTrue(rule.active)
                self.assertEqual(rule.groups, employees)
                self.assertTrue(rule.perm_read and rule.perm_write and rule.perm_create and rule.perm_unlink)
                self.assertIn('user.id', rule.domain_force)
        for name, groups in (
            ('hr_appraisal_rule_hr_manager', hr_managers),
            ('hr_appraisal_rule_appraisal_manager', appraisal_managers),
            ('hr_appraisal_criteria_line_rule_hr_manager', hr_managers | appraisal_managers),
            ('hr_appraisal_goal_rule_hr_manager', hr_managers | appraisal_managers),
            ('hr_appraisal_objective_rule_hr_manager', hr_managers | appraisal_managers),
            ('hr_appraisal_competency_rule_hr_manager', hr_managers | appraisal_managers),
            ('hr_appraisal_training_need_rule_hr_manager', hr_managers | appraisal_managers),
        ):
            rule = self.ref(name)
            with self.subTest(rule=name):
                self.assertTrue(rule.active)
                self.assertEqual(rule.groups, groups)
                self.assertTrue(rule.perm_read and rule.perm_write and rule.perm_create and rule.perm_unlink)
                self.assertEqual(rule.domain_force, "[(1, '=', 1)]")

    def test_groups(self):
        user = self.ref('group_hr_appraisal_user')
        manager = self.ref('group_hr_appraisal_manager')

        self.assertIn(self.env.ref('base.group_user'), user.implied_ids)
        self.assertIn(user, manager.implied_ids)

    def test_default_template(self):
        template = self.ref('appraisal_template_default')

        self.assertTrue(template.active)
        self.assertEqual(len(template.criteria_ids), 8)
        self.assertEqual(template.criteria_ids.mapped('sequence'), [10, 20, 30, 40, 50, 60, 70, 80])

    def test_mail_templates_apply_to_appraisals(self):
        for name in DECLARED_RECORDS['mail.template']:
            with self.subTest(template=name):
                self.assertEqual(self.ref(name).model, 'hr.appraisal.custom')
