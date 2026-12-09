# -*- coding: utf-8 -*-
from datetime import date

from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestCarryOver(TransactionCase):
    """From one year to the next, an annual appraisal starts with what the previous one decided:
    the objectives set for the coming year become the objectives to review, and the competencies
    are listed again, to be evaluated again."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Appraisal = cls.env['hr.appraisal.custom']
        cls.employee = cls.env['hr.employee'].create({'name': 'Carry Over Employee'})
        cls.previous = cls.Appraisal.create({
            'employee_id': cls.employee.id,
            'interview_date': date(2025, 12, 18),
            'state': 'done',
            'objective_past_ids': [(0, 0, {'name': 'Objective of the year before', 'achievement': 'met'})],
            'objective_future_ids': [
                (0, 0, {
                    'sequence': 1,
                    'name': 'Ship the reporting tool',
                    'success_conditions': 'Used by the whole team',
                    'deadline': date(2026, 12, 31),
                    'is_main_objective': True,
                }),
                (0, 0, {'sequence': 2, 'name': 'Improve quality'}),
            ],
            'key_competency_ids': [(0, 0, {'name': 'Decide', 'mastery_level': 'acquired', 'comment': 'Reliable'})],
            'technical_competency_ids': [(0, 0, {'name': 'Write test plans', 'mastery_level': 'in_progress'})],
        })

    def new_appraisal(self, **values):
        return self.Appraisal.create({
            'employee_id': self.employee.id,
            'interview_date': date(2026, 12, 10),
            **values,
        })

    def test_future_objectives_become_the_objectives_to_review(self):
        appraisal = self.new_appraisal()

        self.assertEqual(appraisal.previous_appraisal_id, self.previous)
        self.assertEqual(appraisal.objective_past_ids.mapped('name'), ['Ship the reporting tool', 'Improve quality'])
        self.assertFalse(appraisal.objective_future_ids, "the objectives of the coming year are still to be set")
        first = appraisal.objective_past_ids[0]
        self.assertEqual(first.objective_type, 'past')
        self.assertEqual(first.success_conditions, 'Used by the whole team')
        self.assertEqual(first.deadline, date(2026, 12, 31))
        self.assertTrue(first.is_main_objective)
        self.assertFalse(first.achievement, "the achievement is what the new appraisal has to tell")
        self.assertFalse(first.manager_comment)
        self.assertEqual(first.origin_objective_id, self.previous.objective_future_ids[0])

    def test_previous_appraisal_is_left_untouched(self):
        self.new_appraisal()

        self.assertEqual(self.previous.objective_future_ids.mapped('name'), ['Ship the reporting tool', 'Improve quality'])
        self.assertEqual(self.previous.objective_past_ids.mapped('name'), ['Objective of the year before'])
        self.assertEqual(self.previous.key_competency_ids.mastery_level, 'acquired')

    def test_competencies_are_listed_again_without_their_evaluation(self):
        appraisal = self.new_appraisal()

        self.assertEqual(appraisal.key_competency_ids.mapped('name'), ['Decide'])
        self.assertEqual(appraisal.technical_competency_ids.mapped('name'), ['Write test plans'])
        key = appraisal.key_competency_ids
        self.assertFalse(key.mastery_level)
        self.assertFalse(key.comment)
        self.assertEqual(key.previous_mastery_level, 'acquired', "the level of the year before stays visible")

    def test_prefill_twice_adds_nothing(self):
        appraisal = self.new_appraisal()
        appraisal.action_prefill()
        appraisal.action_prefill()

        self.assertEqual(len(appraisal.objective_past_ids), 2)
        self.assertEqual(len(appraisal.competency_ids), 2)

    def test_prefill_keeps_what_was_typed(self):
        appraisal = self.new_appraisal()
        appraisal.objective_past_ids[0].write({'achievement': 'met', 'manager_comment': 'Done in June'})
        appraisal.key_competency_ids.mastery_level = 'expert'
        appraisal.action_prefill()

        self.assertEqual(appraisal.objective_past_ids[0].achievement, 'met')
        self.assertEqual(appraisal.objective_past_ids[0].manager_comment, 'Done in June')
        self.assertEqual(appraisal.key_competency_ids.mastery_level, 'expert')

    def test_prefill_an_appraisal_created_before_the_previous_one_was_recorded(self):
        employee = self.env['hr.employee'].create({'name': 'Late Employee'})
        current = self.Appraisal.create({'employee_id': employee.id, 'interview_date': date(2026, 12, 10)})
        self.assertFalse(current.objective_past_ids)

        earlier = self.Appraisal.create({
            'employee_id': employee.id,
            'interview_date': date(2025, 12, 18),
            'objective_future_ids': [(0, 0, {'name': 'Objective set in 2025'})],
            'key_competency_ids': [(0, 0, {'name': 'Decide'})],
        })
        self.assertFalse(earlier.previous_appraisal_id, "an appraisal held later is not a previous appraisal")
        self.assertFalse(earlier.objective_past_ids)

        current.invalidate_recordset(['previous_appraisal_id'])
        current.action_prefill()

        self.assertEqual(current.previous_appraisal_id, earlier)
        self.assertEqual(current.objective_past_ids.mapped('name'), ['Objective set in 2025'])
        self.assertEqual(current.key_competency_ids.mapped('name'), ['Decide'])

    def test_cancelled_appraisal_is_not_a_previous_appraisal(self):
        self.previous.state = 'cancel'
        appraisal = self.new_appraisal()

        self.assertFalse(appraisal.previous_appraisal_id)
        self.assertFalse(appraisal.objective_past_ids)
        self.assertFalse(appraisal.competency_ids)

    def test_professional_interview_takes_nothing_from_an_annual_appraisal(self):
        interview = self.new_appraisal(appraisal_type='professional')

        self.assertFalse(interview.previous_appraisal_id)
        self.assertFalse(interview.objective_past_ids)
        self.assertFalse(interview.competency_ids)

    def test_new_manager_gets_the_objectives_of_an_appraisal_they_cannot_read(self):
        def employee(login):
            user = new_test_user(self.env, login=login, groups='base.group_user')
            return self.env['hr.employee'].create({'name': login, 'user_id': user.id})

        self.previous.manager_id = employee('carry_over_former_manager')
        manager = employee('carry_over_new_manager')
        self.assertFalse(self.previous.with_user(manager.user_id).has_access('read'))

        appraisal = self.Appraisal.with_user(manager.user_id).create({
            'employee_id': self.employee.id,
            'manager_id': manager.id,
            'interview_date': date(2026, 12, 10),
        })

        self.assertEqual(appraisal.objective_past_ids.mapped('name'), ['Ship the reporting tool', 'Improve quality'])
        self.assertEqual(appraisal.key_competency_ids.mapped('name'), ['Decide'])
        self.assertFalse(self.previous.with_user(manager.user_id).has_access('read'),
                         "carrying the objectives over gives no access to the previous appraisal")

    def test_template_gives_criteria_and_competencies_to_a_first_appraisal(self):
        template = self.env['hr.appraisal.template'].create({
            'name': 'First appraisal',
            'criteria_ids': [(0, 0, {'name': 'Quality', 'category': 'performance', 'weight': 2.0})],
            'competency_ids': [
                (0, 0, {'name': 'Decide', 'competency_type': 'key'}),
                (0, 0, {'name': 'Write test plans', 'competency_type': 'technical'}),
            ],
        })
        employee = self.env['hr.employee'].create({'name': 'First Appraisal Employee'})
        appraisal = self.Appraisal.create({'employee_id': employee.id, 'template_id': template.id})

        self.assertEqual(appraisal.criteria_ids.mapped('name'), ['Quality'])
        self.assertEqual(appraisal.criteria_ids.weight, 2.0)
        self.assertEqual(appraisal.key_competency_ids.mapped('name'), ['Decide'])
        self.assertEqual(appraisal.technical_competency_ids.mapped('name'), ['Write test plans'])

    def test_previous_appraisal_wins_over_the_template_for_competencies(self):
        template = self.env['hr.appraisal.template'].create({
            'name': 'With competencies',
            'competency_ids': [(0, 0, {'name': 'From the template', 'competency_type': 'key'})],
        })
        appraisal = self.new_appraisal(template_id=template.id)

        self.assertEqual(appraisal.key_competency_ids.mapped('name'), ['Decide'])
