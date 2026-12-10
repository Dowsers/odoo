# -*- coding: utf-8 -*-
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools.safe_eval import safe_eval


@tagged('post_install', '-at_install')
class TestAppraisalAccessRules(TransactionCase):
    """An appraisal is confidential: only the employee, the manager and the evaluator named on it,
    the manager of the employee, and the members of the two manager groups (HR managers and
    appraisal managers) may open it. The record rules that enforce it are part of the module data
    (security/hr_appraisal_custom_security.xml)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        def employee(login, groups='base.group_user', **values):
            user = new_test_user(cls.env, login=login, groups=groups)
            return cls.env['hr.employee'].create({'name': login, 'user_id': user.id, **values})

        cls.line_manager = employee('appraisal_line_manager')
        cls.employee = employee('appraisal_employee', parent_id=cls.line_manager.id)
        cls.manager = employee('appraisal_manager')
        cls.evaluator = employee('appraisal_evaluator')
        cls.colleague = employee('appraisal_colleague', parent_id=cls.line_manager.id)
        cls.hr_manager = employee('appraisal_hr_manager', groups='base.group_user,hr.group_hr_manager')
        cls.appraisal_manager = employee(
            'appraisal_appraisal_manager',
            groups='base.group_user,hr_appraisal_custom.group_hr_appraisal_manager',
        )
        cls.hr_officer = employee('appraisal_hr_officer', groups='base.group_user,hr.group_hr_user')
        cls.manager_groups = (
            ('HR manager', cls.hr_manager.user_id),
            ('appraisal manager', cls.appraisal_manager.user_id),
        )

        cls.appraisal = cls.env['hr.appraisal.custom'].create({
            'employee_id': cls.employee.id,
            'manager_id': cls.manager.id,
            'evaluator_id': cls.evaluator.id,
            'criteria_ids': [(0, 0, {'name': 'Quality of work'})],
            'goal_ids': [(0, 0, {'name': 'Finish the migration'})],
            'objective_future_ids': [(0, 0, {'name': 'Lead a project', 'objective_type': 'future'})],
            'key_competency_ids': [(0, 0, {'name': 'Teamwork'})],
            'training_need_ids': [(0, 0, {'name': 'Formal methods'})],
        })
        cls.lines = [
            cls.appraisal.criteria_ids,
            cls.appraisal.goal_ids,
            cls.appraisal.objective_future_ids,
            cls.appraisal.key_competency_ids,
            cls.appraisal.training_need_ids,
        ]

    def test_colleague_cannot_read_appraisal(self):
        user = self.colleague.user_id
        appraisal = self.appraisal.with_user(user)

        self.assertFalse(appraisal.has_access('read'), "a colleague must not read the appraisal")
        with self.assertRaises(AccessError):
            appraisal.check_access('read')
        self.assertFalse(
            self.env['hr.appraisal.custom'].with_user(user).search([('id', '=', self.appraisal.id)]),
            "the appraisal must not show up in the lists of a colleague",
        )

    def test_colleague_cannot_modify_appraisal(self):
        appraisal = self.appraisal.with_user(self.colleague.user_id)

        self.assertFalse(appraisal.has_access('write'))
        with self.assertRaises(AccessError):
            appraisal.write({'notes': 'read by a colleague'})

    def test_colleague_cannot_read_appraisal_lines(self):
        user = self.colleague.user_id
        for lines in self.lines:
            with self.subTest(model=lines._name):
                self.assertTrue(lines, "the test appraisal must have a line of this kind")
                self.assertFalse(lines.with_user(user).has_access('read'))
                self.assertFalse(lines.with_user(user).search([('id', 'in', lines.ids)]))

    def test_people_named_on_the_appraisal_can_read_it(self):
        for role, employee in (
            ('employee', self.employee),
            ('manager', self.manager),
            ('evaluator', self.evaluator),
            ('manager of the employee', self.line_manager),
        ):
            user = employee.user_id
            with self.subTest(role=role):
                self.assertTrue(self.appraisal.with_user(user).has_access('read'))
                self.assertEqual(
                    self.env['hr.appraisal.custom'].with_user(user).search([('id', '=', self.appraisal.id)]),
                    self.appraisal,
                )
                for lines in self.lines:
                    self.assertTrue(lines.with_user(user).has_access('read'), lines._name)

    def test_people_named_on_the_appraisal_can_modify_it(self):
        for role, employee in (
            ('employee', self.employee),
            ('manager', self.manager),
            ('evaluator', self.evaluator),
            ('manager of the employee', self.line_manager),
        ):
            user = employee.user_id
            with self.subTest(role=role):
                self.assertTrue(self.appraisal.with_user(user).has_access('write'))
                for lines in self.lines:
                    self.assertTrue(lines.with_user(user).has_access('write'), lines._name)

    def test_manager_groups_read_every_appraisal(self):
        """The members of the two manager groups read every appraisal and its lines, including the
        ones that do not name them."""
        other = self.env['hr.appraisal.custom'].create({'employee_id': self.colleague.id})
        appraisals = self.appraisal + other
        for group, user in self.manager_groups:
            with self.subTest(group=group):
                self.assertTrue(self.appraisal.with_user(user).has_access('read'))
                self.assertEqual(
                    self.env['hr.appraisal.custom'].with_user(user).search([('id', 'in', appraisals.ids)]),
                    appraisals,
                )
                for lines in self.lines:
                    self.assertTrue(lines.with_user(user).has_access('read'), lines._name)
                    self.assertEqual(lines.with_user(user).search([('id', 'in', lines.ids)]), lines)

    def test_manager_groups_modify_every_appraisal(self):
        for group, user in self.manager_groups:
            with self.subTest(group=group):
                appraisal = self.appraisal.with_user(user)
                self.assertTrue(appraisal.has_access('write'))
                appraisal.write({'notes': 'Reviewed by the %s' % group})
                self.assertEqual(self.appraisal.notes, 'Reviewed by the %s' % group)
                for lines in self.lines:
                    self.assertTrue(lines.with_user(user).has_access('write'), lines._name)

    def test_other_hr_groups_read_only_the_appraisals_naming_them(self):
        """Only the two manager groups see every appraisal: an HR officer who is not named on an
        appraisal does not open it."""
        user = self.hr_officer.user_id

        self.assertFalse(self.appraisal.with_user(user).has_access('read'))
        for lines in self.lines:
            self.assertFalse(lines.with_user(user).has_access('read'), lines._name)

    def test_my_appraisals_menu_lists_the_appraisals_naming_the_user(self):
        """The members of the manager groups read every appraisal from the "All Appraisals" menu;
        "My Appraisals" keeps showing everybody the appraisals they are named on."""
        Appraisal = self.env['hr.appraisal.custom']
        other = Appraisal.create({'employee_id': self.colleague.id, 'evaluator_id': self.appraisal_manager.id})
        own = Appraisal.create({'employee_id': self.hr_manager.id})
        appraisals = self.appraisal + other + own
        action = self.env.ref('hr_appraisal_custom.menu_hr_appraisal_my').action

        for user, expected in (
            (self.hr_manager.user_id, own),
            (self.appraisal_manager.user_id, other),
            (self.employee.user_id, self.appraisal),
            (self.line_manager.user_id, self.appraisal + other),
        ):
            with self.subTest(user=user.login):
                domain = safe_eval(action.domain or '[]', {'uid': user.id})
                listed = Appraisal.with_user(user).search(domain + [('id', 'in', appraisals.ids)])
                self.assertEqual(listed, expected)

    def test_employee_reads_only_their_own_appraisal(self):
        other = self.env['hr.appraisal.custom'].create({'employee_id': self.colleague.id})
        visible = self.env['hr.appraisal.custom'].with_user(self.employee.user_id).search(
            [('id', 'in', (self.appraisal + other).ids)])

        self.assertEqual(visible, self.appraisal)

    def test_templates_are_read_only_for_employees(self):
        template = self.env.ref('hr_appraisal_custom.appraisal_template_default')
        template.competency_ids = [(0, 0, {'name': 'Teamwork', 'competency_type': 'key'})]
        template = template.with_user(self.employee.user_id)

        self.assertTrue(template.has_access('read'))
        self.assertTrue(template.criteria_ids.has_access('read'))
        self.assertTrue(template.competency_ids.has_access('read'))
        self.assertFalse(template.has_access('write'))
        self.assertFalse(template.criteria_ids.has_access('write'))
        self.assertFalse(template.competency_ids.has_access('write'))
